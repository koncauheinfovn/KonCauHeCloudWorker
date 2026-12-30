"""PURPOSE Registry — Dynamic, zero-hardcode registration and validation of all production purposes."""

from __future__ import annotations

from typing import Any

from .models import JobStatus, PipelineSpec, PurposeDefinition, ScheduleConfig, utc_now_iso
from .ssot_store import SSOTStore


class PurposeRegistryError(ValueError):
    """Raised when a PURPOSE fails validation or lifecycle constraints."""


class PurposeRegistry:
    """Manages unlimited PURPOSE definitions without modifying scheduler core."""

    def __init__(self, store: SSOTStore) -> None:
        self.store = store

    def _reg(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["purpose_registry"]

    def _pipelines(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["pipelines"]

    def _schedules(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["schedules"]

    def register_pipeline(self, spec: PipelineSpec, actor: str = "admin") -> PipelineSpec:
        self._pipelines()[spec.pipeline_id] = spec.to_dict()
        self.store.save(actor=actor, action="REGISTER_PIPELINE", target=spec.pipeline_id)
        return spec

    def register_schedule(self, sched: ScheduleConfig, actor: str = "admin") -> ScheduleConfig:
        self._schedules()[sched.schedule_id] = sched.to_dict()
        self.store.save(actor=actor, action="REGISTER_SCHEDULE", target=sched.schedule_id)
        return sched

    def validate_for_activation(self, purpose: PurposeDefinition) -> list[str]:
        errors: list[str] = []
        if not purpose.purpose_id or not purpose.purpose_id.strip():
            errors.append("Missing purpose_id")
        if not purpose.pipeline_id or purpose.pipeline_id not in self._pipelines():
            errors.append(f"Missing or unregistered pipeline_id: {purpose.pipeline_id}")
        if not purpose.schedule_id or purpose.schedule_id not in self._schedules():
            errors.append(f"Missing or unregistered schedule_id: {purpose.schedule_id}")
        if not purpose.queue_id:
            errors.append("Missing queue_id")
        rp = purpose.resource_profile
        if rp is None or rp.cpu_cores <= 0 or rp.ram_gb <= 0:
            errors.append("Invalid or missing resource_profile (cpu_cores & ram_gb must be > 0)")
        return errors

    def register_purpose(
        self,
        purpose: PurposeDefinition,
        pipeline: PipelineSpec | None = None,
        schedule: ScheduleConfig | None = None,
        actor: str = "admin",
    ) -> PurposeDefinition:
        if pipeline is not None:
            self._pipelines()[pipeline.pipeline_id] = pipeline.to_dict()
        if schedule is not None:
            self._schedules()[schedule.schedule_id] = schedule.to_dict()

        if purpose.enabled:
            errs = self.validate_for_activation(purpose)
            if errs:
                raise PurposeRegistryError(
                    f"Cannot activate PURPOSE '{purpose.purpose_id}': {'; '.join(errs)}"
                )

        now = utc_now_iso()
        if purpose.purpose_id in self._reg():
            purpose.created_at = self._reg()[purpose.purpose_id].get("created_at", now)
        purpose.updated_at = now

        self._reg()[purpose.purpose_id] = purpose.to_dict()
        self.store.orch["queue_state"]["lanes"].setdefault(purpose.queue_id, [])
        self.store.save(
            actor=actor,
            action="REGISTER_PURPOSE",
            target=purpose.purpose_id,
            details={"enabled": purpose.enabled, "schedule_id": purpose.schedule_id},
        )
        return purpose

    def set_enabled(self, purpose_id: str, enabled: bool, actor: str = "admin") -> PurposeDefinition:
        p = self.get(purpose_id)
        if p is None:
            raise PurposeRegistryError(f"Unregistered PURPOSE: {purpose_id}")
        if enabled:
            errs = self.validate_for_activation(p)
            if errs:
                raise PurposeRegistryError(f"Cannot enable '{purpose_id}': {'; '.join(errs)}")
        p.enabled = enabled
        p.updated_at = utc_now_iso()
        self._reg()[purpose_id] = p.to_dict()
        self.store.save(actor=actor, action="TOGGLE_PURPOSE", target=purpose_id, details={"enabled": enabled})
        return p

    def update_purpose(self, purpose_id: str, updates: dict[str, Any], actor: str = "admin") -> PurposeDefinition:
        raw = self._reg().get(purpose_id)
        if not raw:
            raise PurposeRegistryError(f"Unregistered PURPOSE: {purpose_id}")
        merged = dict(raw)
        merged.update(updates)
        merged["purpose_id"] = purpose_id
        merged["updated_at"] = utc_now_iso()
        p = PurposeDefinition.from_dict(merged)
        if p.enabled:
            errs = self.validate_for_activation(p)
            if errs:
                raise PurposeRegistryError(f"Invalid update for active PURPOSE '{purpose_id}': {'; '.join(errs)}")
        self._reg()[purpose_id] = p.to_dict()
        self.store.save(actor=actor, action="UPDATE_PURPOSE", target=purpose_id, details={"fields": list(updates.keys())})
        return p

    def unregister_purpose(self, purpose_id: str, actor: str = "admin") -> bool:
        if purpose_id not in self._reg():
            return False
        active_states = {
            JobStatus.SCHEDULED.value,
            JobStatus.QUEUED.value,
            JobStatus.READY.value,
            JobStatus.PROCESSING.value,
            JobStatus.RENDERING.value,
            JobStatus.VALIDATING.value,
            JobStatus.PUBLISHING.value,
            JobStatus.RETRY_PENDING.value,
        }
        blocking = [
            jid
            for jid, j in self.store.orch["job_registry"].items()
            if j.get("purpose_id") == purpose_id and j.get("status") in active_states
        ]
        if blocking:
            raise PurposeRegistryError(
                f"Cannot unregister '{purpose_id}': {len(blocking)} active dependent job(s) exist."
            )
        del self._reg()[purpose_id]
        self.store.save(actor=actor, action="UNREGISTER_PURPOSE", target=purpose_id)
        return True

    def get(self, purpose_id: str) -> PurposeDefinition | None:
        raw = self._reg().get(purpose_id)
        return PurposeDefinition.from_dict(raw) if raw else None

    def get_schedule(self, schedule_id: str) -> ScheduleConfig | None:
        raw = self._schedules().get(schedule_id)
        return ScheduleConfig.from_dict(raw) if raw else None

    def get_pipeline(self, pipeline_id: str) -> PipelineSpec | None:
        raw = self._pipelines().get(pipeline_id)
        return PipelineSpec.from_dict(raw) if raw else None

    def list_all(self, enabled_only: bool = False) -> list[PurposeDefinition]:
        items = [PurposeDefinition.from_dict(v) for v in self._reg().values()]
        return [p for p in items if p.enabled] if enabled_only else items

    def assert_registered_and_enabled(self, purpose_id: str) -> PurposeDefinition:
        p = self.get(purpose_id)
        if p is None:
            raise PurposeRegistryError(f"Blocked unregistered PURPOSE: '{purpose_id}'")
        if not p.enabled:
            raise PurposeRegistryError(f"Blocked disabled/paused PURPOSE: '{purpose_id}'")
        return p
