"""Universal Scheduler Control Center API & Dynamic Registry-Driven UI Builder.

Mounts cleanly alongside existing KONCAUHE Studio APIs without modifying or deleting any legacy endpoint.
"""

from __future__ import annotations

from typing import Any

from .models import PipelineSpec, PurposeDefinition, ResourceProfile, ScheduleConfig
from .publishing_and_analytics import AnalyticsOptimizationEngine, LongTermPublishingManager
from .purpose_registry import PurposeRegistry
from .queue_and_resources import CentralQueueManager, UniversalResourceManager
from .scheduler import ScheduleConflictResolver, UniversalScheduler
from .ssot_store import SSOTStore


class UniversalControlCenterAPI:
    """Backend API layer for all 15 Universal Scheduler Control Center functions."""

    def __init__(
        self,
        store: SSOTStore,
        registry: PurposeRegistry,
        scheduler: UniversalScheduler,
        conflict_resolver: ScheduleConflictResolver,
        queue: CentralQueueManager,
        resources: UniversalResourceManager,
        publisher: LongTermPublishingManager,
        analytics: AnalyticsOptimizationEngine,
    ) -> None:
        self.store = store
        self.registry = registry
        self.scheduler = scheduler
        self.conflict_resolver = conflict_resolver
        self.queue = queue
        self.resources = resources
        self.publisher = publisher
        self.analytics = analytics

    def get_dashboard_snapshot(self) -> dict[str, Any]:
        """Single dynamic JSON payload powering all 15 Control Center panels directly from PURPOSE Registry."""
        purposes = [p.to_dict() for p in self.registry.list_all()]
        conflicts = [c.to_dict() for c in self.conflict_resolver.detect_conflicts()]
        return {
            "schema_version": self.store.state.get("schema_version"),
            "timezone": self.store.orch.get("timezone", "Asia/Ho_Chi_Minh"),
            "purposes": purposes,
            "pipelines": list(self.store.orch["pipelines"].values()),
            "schedules": list(self.store.orch["schedules"].values()),
            "unified_timeline": self.scheduler.get_daily_timeline(),
            "conflicts": conflicts,
            "queue_lanes": self.store.orch["queue_state"]["lanes"],
            "jobs": [j.to_dict() for j in self.queue.list_jobs()],
            "workers": [w.to_dict() for w in self.resources.list_workers()],
            "publishing_calendar": list(self.store.orch["publishing_calendar"].values()),
            "assets": list(self.store.orch["asset_registry"].values()),
            "analytics": self.store.orch["analytics"],
            "audit_log": self.store.orch["audit_log"][-50:],
            "error_logs": self.store.orch["error_logs"][-50:],
            "connectivity": {
                "drive_connected": self.store.orch["resource_state"].get("drive_connected", True),
                "pending_drive_sync": self.store.orch["recovery_state"].get("pending_drive_sync", False),
            },
        }

    def register_purpose_from_ui(self, payload: dict[str, Any], actor: str = "admin_ui") -> dict[str, Any]:
        """Allow registering any brand-new PURPOSE directly from the UI without editing code."""
        pid = str(payload["purpose_id"]).strip().upper()
        pipe_id = str(payload.get("pipeline_id") or f"PIPELINE_{pid}")
        sched_id = str(payload.get("schedule_id") or f"SCHED_{pid}")
        queue_id = str(payload.get("queue_id") or f"QUEUE_{pid}")

        if pipe_id not in self.store.orch["pipelines"]:
            self.registry.register_pipeline(
                PipelineSpec(
                    pipeline_id=pipe_id,
                    adapter_name=str(payload.get("adapter_name", "generic")),
                    stages=list(payload.get("stages", ["01_PREPARE", "02_RENDER", "03_QC", "04_PUBLISH"])),
                ),
                actor=actor,
            )

        sched = ScheduleConfig(
            schedule_id=sched_id,
            purpose_id=pid,
            schedule_type=str(payload.get("schedule_type", "daily")),
            timezone=str(payload.get("timezone", "Asia/Ho_Chi_Minh")),
            slots=list(payload.get("slots", [])),
            enabled=bool(payload.get("enabled", True)),
            locked=bool(payload.get("locked", False)),
            allow_parallel=bool(payload.get("allow_parallel", True)),
        )
        rp = ResourceProfile.from_dict(payload.get("resource_profile") or {"cpu_cores": 2.0, "ram_gb": 4.0})
        purpose = PurposeDefinition(
            purpose_id=pid,
            purpose_name=str(payload.get("purpose_name", pid)),
            description=str(payload.get("description", "")),
            enabled=bool(payload.get("enabled", True)),
            pipeline_id=pipe_id,
            schedule_id=sched_id,
            queue_id=queue_id,
            priority=int(payload.get("priority", 50)),
            resource_profile=rp,
            rendering_profile=dict(payload.get("rendering_profile", {})),
            quality_profile=dict(payload.get("quality_profile", {})),
            publishing_profile=dict(payload.get("publishing_profile", {})),
            storage_profile=dict(payload.get("storage_profile", {})),
            retry_policy=dict(payload.get("retry_policy", {"max_retries": 3, "backoff_seconds": 120})),
            dependencies=list(payload.get("dependencies", [])),
        )
        registered = self.registry.register_purpose(purpose, schedule=sched, actor=actor)
        conflicts = [c.to_dict() for c in self.conflict_resolver.detect_conflicts()]
        return {"purpose": registered.to_dict(), "conflicts": conflicts}
