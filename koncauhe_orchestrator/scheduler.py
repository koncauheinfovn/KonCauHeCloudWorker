"""Universal Scheduler & Schedule Conflict Resolver (100% PURPOSE-agnostic)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .models import ConflictReport, JobRecord, JobStatus, PurposeDefinition, ScheduleConfig, utc_now_iso
from .purpose_registry import PurposeRegistry
from .ssot_store import SSOTStore


def _parse_hhmm(slot: str) -> tuple[int, int]:
    hh, mm = slot.strip().split(":")
    return int(hh), int(mm)


def _minutes_of_day(slot: str) -> int:
    hh, mm = _parse_hhmm(slot)
    return hh * 60 + mm


def _fmt_hhmm(total_min: int) -> str:
    total_min %= 1440
    return f"{total_min // 60:02d}:{total_min % 60:02d}"


class ScheduleConflictResolver:
    """Detects and resolves trigger_time, resource, publishing, content, and dependency conflicts."""

    def __init__(self, registry: PurposeRegistry, store: SSOTStore) -> None:
        self.registry = registry
        self.store = store

    def detect_conflicts(
        self,
        candidate_purpose: PurposeDefinition | None = None,
        candidate_schedule: ScheduleConfig | None = None,
        total_cluster_cpu: float = 8.0,
        total_cluster_ram_gb: float = 16.0,
    ) -> list[ConflictReport]:
        purposes = self.registry.list_all(enabled_only=True)
        sched_map: dict[str, ScheduleConfig] = {}
        for p in purposes:
            sc = self.registry.get_schedule(p.schedule_id)
            if sc and sc.enabled:
                sched_map[p.purpose_id] = sc

        if candidate_purpose and candidate_schedule:
            purposes = [p for p in purposes if p.purpose_id != candidate_purpose.purpose_id] + [candidate_purpose]
            sched_map[candidate_purpose.purpose_id] = candidate_schedule

        by_pid = {p.purpose_id: p for p in purposes}
        slot_owners: dict[str, list[str]] = {}
        for pid, sc in sched_map.items():
            for sl in sc.slots:
                slot_owners.setdefault(sl, []).append(pid)

        all_used_mins = {_minutes_of_day(s) for s in slot_owners}
        reports: list[ConflictReport] = []

        # 1 & 2. Trigger time + Resource conflicts
        for sl, pids in sorted(slot_owners.items()):
            if len(pids) <= 1:
                continue
            req_cpu = sum(by_pid[pid].resource_profile.cpu_cores for pid in pids)
            req_ram = sum(by_pid[pid].resource_profile.ram_gb for pid in pids)
            all_allow_parallel = all(sched_map[pid].allow_parallel for pid in pids)
            has_capacity = (req_cpu <= total_cluster_cpu) and (req_ram <= total_cluster_ram_gb)
            can_parallel = all_allow_parallel and has_capacity
            any_locked = any(sched_map[pid].locked for pid in pids)

            # Suggest 3 nearest non-conflicting slots (>=30m apart)
            base_m = _minutes_of_day(sl)
            suggestions: list[str] = []
            for delta in (30, 45, 60, -30, 90, -45, 120):
                cand_m = (base_m + delta) % 1440
                if all(abs(cand_m - um) >= 30 for um in all_used_mins):
                    suggestions.append(_fmt_hhmm(cand_m))
                if len(suggestions) >= 3:
                    break

            reports.append(
                ConflictReport(
                    conflict_type="trigger_time" if can_parallel else "resource",
                    severity="MEDIUM" if can_parallel else "HIGH",
                    purpose_ids=pids,
                    slot=sl,
                    message=(
                        f"Slot {sl} shared by {pids}: parallel execution allowed (CPU {req_cpu}/{total_cluster_cpu}, RAM {req_ram}/{total_cluster_ram_gb}GB)."
                        if can_parallel
                        else f"Slot {sl} resource contention for {pids} (need CPU {req_cpu}/{total_cluster_cpu}, RAM {req_ram}/{total_cluster_ram_gb}GB) -> must queue or reschedule."
                    ),
                    can_run_parallel=can_parallel,
                    suggested_slots=suggestions,
                    requires_admin_approval=any_locked,
                )
            )

        # 3. Dependency conflicts (purpose depends on disabled/missing purpose)
        for p in purposes:
            for dep in p.dependencies:
                dep_p = by_pid.get(dep)
                if dep_p is None or not dep_p.enabled:
                    reports.append(
                        ConflictReport(
                            conflict_type="dependency",
                            severity="CRITICAL",
                            purpose_ids=[p.purpose_id, dep],
                            slot="*",
                            message=f"{p.purpose_id} depends on inactive/missing PURPOSE '{dep}'.",
                            can_run_parallel=False,
                            requires_admin_approval=True,
                        )
                    )

        # 4. Publishing conflicts (same platform+channel+planned_publish_at)
        pub_seen: dict[tuple[str, str, str], list[str]] = {}
        for item in self.store.orch.get("publishing_calendar", {}).values():
            if item.get("publishing_status") in ("SCHEDULED", "PUBLISHING"):
                key = (item.get("platform", ""), item.get("channel_id", ""), item.get("planned_publish_at", ""))
                pub_seen.setdefault(key, []).append(item.get("purpose_id", ""))
        for (plat, ch, ts), pids in pub_seen.items():
            if len(pids) > 1:
                reports.append(
                    ConflictReport(
                        conflict_type="publishing",
                        severity="HIGH",
                        purpose_ids=pids,
                        slot=ts,
                        message=f"Publishing collision on {plat}/{ch} at {ts}.",
                        can_run_parallel=False,
                        requires_admin_approval=True,
                    )
                )

        return reports

    def update_schedule_guarded(
        self,
        schedule_id: str,
        new_slots: list[str],
        admin_approved: bool = False,
        actor: str = "system",
    ) -> ScheduleConfig:
        sc = self.registry.get_schedule(schedule_id)
        if sc is None:
            raise ValueError(f"Unknown schedule_id: {schedule_id}")
        if sc.locked and not admin_approved:
            raise PermissionError(
                f"Schedule '{schedule_id}' is locked by admin; cannot modify without explicit admin_approved=True."
            )
        sc.slots = list(new_slots)
        return self.registry.register_schedule(sc, actor=actor)


class UniversalScheduler:
    """Purpose-agnostic scheduler reading exclusively from PurposeRegistry & ScheduleConfig."""

    def __init__(self, registry: PurposeRegistry, store: SSOTStore) -> None:
        self.registry = registry
        self.store = store

    def _matches_schedule(self, sc: ScheduleConfig, local_dt: datetime, event_name: str = "") -> list[str]:
        """Return matching slot label(s) for local_dt without any PURPOSE hard-coding."""
        if not sc.enabled or sc.schedule_type == "paused":
            return []
        if sc.valid_from:
            vf = datetime.fromisoformat(sc.valid_from)
            if local_dt < vf:
                return []
        if sc.valid_until:
            vu = datetime.fromisoformat(sc.valid_until)
            if local_dt > vu:
                return []

        hhmm = local_dt.strftime("%H:%M")
        ymd = local_dt.strftime("%Y-%m-%d")

        if sc.schedule_type in ("daily", "periodic", "long_term"):
            return [hhmm] if hhmm in sc.slots else []
        if sc.schedule_type == "weekly":
            return [hhmm] if (local_dt.weekday() in sc.days_of_week and hhmm in sc.slots) else []
        if sc.schedule_type == "specific_date":
            return [hhmm] if (ymd in sc.specific_dates and hhmm in sc.slots) else []
        if sc.schedule_type == "interval":
            if sc.interval_minutes > 0 and ((local_dt.hour * 60 + local_dt.minute) % sc.interval_minutes == 0):
                return [hhmm]
            return []
        if sc.schedule_type == "event":
            return [f"event:{event_name}"] if (event_name and event_name in sc.event_triggers) else []
        if sc.schedule_type == "manual":
            return []
        return []

    @staticmethod
    def build_idempotency_key(purpose_id: str, schedule_id: str, date_str: str, slot_label: str) -> str:
        raw = f"{purpose_id}|{schedule_id}|{date_str}|{slot_label}"
        return "IDEM_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()

    def build_job_for_slot(
        self,
        purpose: PurposeDefinition,
        sc: ScheduleConfig,
        local_dt: datetime,
        slot_label: str,
        content_id: str = "",
    ) -> JobRecord:
        date_str = local_dt.strftime("%Y-%m-%d")
        idem = self.build_idempotency_key(purpose.purpose_id, sc.schedule_id, date_str, slot_label)
        job_id = f"JOB_{purpose.purpose_id}_{date_str.replace('-', '')}_{slot_label.replace(':', '')}_{idem[-6:]}"
        return JobRecord(
            job_id=job_id,
            purpose_id=purpose.purpose_id,
            pipeline_id=purpose.pipeline_id,
            content_id=content_id or f"AUTO_{purpose.purpose_id}_{date_str}_{slot_label}",
            schedule_id=sc.schedule_id,
            priority=purpose.priority,
            resource_requirement=purpose.resource_profile.to_dict(),
            status=JobStatus.SCHEDULED.value,
            retry_count=0,
            idempotency_key=idem,
            created_at=utc_now_iso(),
            scheduled_at=local_dt.isoformat(),
            metadata={"slot": slot_label, "timezone": sc.timezone},
        )

    def evaluate_tick(self, now_dt: datetime | None = None, event_name: str = "") -> list[JobRecord]:
        """Evaluate all enabled PURPOSEs for the current timestamp (zero hard-coded PURPOSE checks)."""
        base_now = now_dt or datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        due_jobs: list[JobRecord] = []
        for purpose in self.registry.list_all(enabled_only=True):
            sc = self.registry.get_schedule(purpose.schedule_id)
            if sc is None or not sc.enabled:
                continue
            tz = ZoneInfo(sc.timezone or "Asia/Ho_Chi_Minh")
            local_dt = base_now.astimezone(tz) if base_now.tzinfo else base_now.replace(tzinfo=tz)
            for slot_label in self._matches_schedule(sc, local_dt, event_name=event_name):
                due_jobs.append(self.build_job_for_slot(purpose, sc, local_dt, slot_label))
        return due_jobs

    def reconcile_missed_slots(
        self,
        now_dt: datetime,
        lookback_minutes: int = 180,
        existing_idempotency_keys: set[str] | None = None,
    ) -> list[JobRecord]:
        """Detect & recover any missed Cron triggers within lookback_minutes without creating duplicates."""
        seen = set(existing_idempotency_keys or set())
        for j in self.store.orch["job_registry"].values():
            seen.add(j.get("idempotency_key", ""))

        recovered: list[JobRecord] = []
        for purpose in self.registry.list_all(enabled_only=True):
            sc = self.registry.get_schedule(purpose.schedule_id)
            if sc is None or not sc.enabled or sc.schedule_type not in ("daily", "weekly", "periodic", "long_term"):
                continue
            tz = ZoneInfo(sc.timezone or "Asia/Ho_Chi_Minh")
            local_now = now_dt.astimezone(tz) if now_dt.tzinfo else now_dt.replace(tzinfo=tz)
            window_start = local_now - timedelta(minutes=lookback_minutes)

            for day_offset in (-1, 0):
                d = (local_now + timedelta(days=day_offset)).date()
                if sc.schedule_type == "weekly" and d.weekday() not in sc.days_of_week:
                    continue
                for sl in sc.slots:
                    hh, mm = _parse_hhmm(sl)
                    slot_dt = datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
                    if window_start <= slot_dt <= local_now:
                        idem = self.build_idempotency_key(purpose.purpose_id, sc.schedule_id, d.strftime("%Y-%m-%d"), sl)
                        if idem not in seen:
                            seen.add(idem)
                            job = self.build_job_for_slot(purpose, sc, slot_dt, sl)
                            job.metadata["recovered_missed_cron"] = True
                            recovered.append(job)
        self.store.orch["recovery_state"]["last_reconciled_at"] = utc_now_iso()
        return recovered

    def get_daily_timeline(self, date_str: str | None = None) -> list[dict[str, Any]]:
        """Unified timeline across all registered PURPOSEs sorted by HH:MM."""
        rows: list[dict[str, Any]] = []
        for p in self.registry.list_all(enabled_only=False):
            sc = self.registry.get_schedule(p.schedule_id)
            if not sc:
                continue
            for sl in sc.slots:
                rows.append(
                    {
                        "slot": sl,
                        "purpose_id": p.purpose_id,
                        "purpose_name": p.purpose_name,
                        "schedule_id": sc.schedule_id,
                        "timezone": sc.timezone,
                        "enabled": p.enabled and sc.enabled,
                        "locked": sc.locked,
                        "priority": p.priority,
                    }
                )
        rows.sort(key=lambda r: (_minutes_of_day(r["slot"]), -r["priority"], r["purpose_id"]))
        return rows
