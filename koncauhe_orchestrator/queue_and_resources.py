"""Central Queue Manager (Fair Scheduling + Idempotency) and Universal Resource Manager."""

from __future__ import annotations

import os
import shutil
from datetime import datetime, timedelta, timezone
from typing import Any

from .models import JobRecord, JobStatus, PurposeDefinition, WorkerNode, utc_now_iso
from .purpose_registry import PurposeRegistry
from .ssot_store import SSOTStore


class CentralQueueManager:
    """Single centralized queue with logical per-PURPOSE lanes, idempotency, retry, resume, and fair scheduling."""

    def __init__(self, registry: PurposeRegistry, store: SSOTStore) -> None:
        self.registry = registry
        self.store = store

    def _jobs(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["job_registry"]

    def _lanes(self) -> dict[str, list[str]]:
        return self.store.orch["queue_state"]["lanes"]

    def enqueue(self, job: JobRecord, actor: str = "scheduler") -> tuple[JobRecord, bool]:
        """Enqueue a job with strict PURPOSE verification and duplicate/idempotency prevention.

        Returns (job_record, created_bool).
        """
        purpose = self.registry.assert_registered_and_enabled(job.purpose_id)

        # Idempotency & duplicate job_id prevention
        for existing_raw in self._jobs().values():
            if existing_raw.get("idempotency_key") == job.idempotency_key or existing_raw.get("job_id") == job.job_id:
                return JobRecord.from_dict(existing_raw), False

        job.status = JobStatus.QUEUED.value
        self._jobs()[job.job_id] = job.to_dict()
        lane = self._lanes().setdefault(purpose.queue_id, [])
        if job.job_id not in lane:
            lane.append(job.job_id)

        self.store.save(
            actor=actor,
            action="ENQUEUE_JOB",
            target=job.job_id,
            details={"purpose_id": job.purpose_id, "idempotency_key": job.idempotency_key},
        )
        return job, True

    def get_job(self, job_id: str) -> JobRecord | None:
        raw = self._jobs().get(job_id)
        return JobRecord.from_dict(raw) if raw else None

    def list_jobs(self, purpose_id: str | None = None, status: str | None = None) -> list[JobRecord]:
        out: list[JobRecord] = []
        for raw in self._jobs().values():
            if purpose_id and raw.get("purpose_id") != purpose_id:
                continue
            if status and raw.get("status") != status:
                continue
            out.append(JobRecord.from_dict(raw))
        out.sort(key=lambda j: (-j.priority, j.created_at))
        return out

    def update_status(
        self,
        job_id: str,
        status: JobStatus,
        *,
        worker_id: str | None = None,
        output_location: str | None = None,
        error_log: str | None = None,
        actor: str = "orchestrator",
    ) -> JobRecord:
        raw = self._jobs().get(job_id)
        if not raw:
            raise KeyError(f"Job not found: {job_id}")
        job = JobRecord.from_dict(raw)
        job.status = status.value
        if worker_id is not None:
            job.assigned_worker_id = worker_id
        if status in (JobStatus.PROCESSING, JobStatus.RENDERING) and not job.started_at:
            job.started_at = utc_now_iso()
        if status in (JobStatus.COMPLETED, JobStatus.READY_TO_PUBLISH, JobStatus.PUBLISHED, JobStatus.FAILED, JobStatus.CANCELLED):
            job.completed_at = utc_now_iso()
        if output_location is not None:
            job.output_location = output_location
        if error_log is not None:
            job.error_log = error_log
        self._jobs()[job_id] = job.to_dict()
        self.store.save(actor=actor, action="JOB_STATUS", target=job_id, details={"status": job.status})
        return job

    def mark_retry_or_fail(self, job_id: str, error_message: str, actor: str = "orchestrator") -> JobRecord:
        raw = self._jobs().get(job_id)
        if not raw:
            raise KeyError(f"Job not found: {job_id}")
        job = JobRecord.from_dict(raw)
        purpose = self.registry.get(job.purpose_id)
        max_retries = int((purpose.retry_policy if purpose else {}).get("max_retries", 3))
        job.retry_count += 1
        job.error_log = error_message
        job.assigned_worker_id = ""
        if job.retry_count <= max_retries:
            job.status = JobStatus.RETRY_PENDING.value
            if purpose:
                lane = self._lanes().setdefault(purpose.queue_id, [])
                if job.job_id not in lane:
                    lane.append(job.job_id)
        else:
            job.status = JobStatus.FAILED.value
            job.completed_at = utc_now_iso()
        self._jobs()[job_id] = job.to_dict()
        self.store.save(
            actor=actor,
            action="JOB_RETRY_OR_FAIL",
            target=job_id,
            details={"status": job.status, "retry_count": job.retry_count},
        )
        return job

    def pause_job(self, job_id: str, actor: str = "admin") -> JobRecord:
        return self.update_status(job_id, JobStatus.PAUSED, actor=actor)

    def resume_job(self, job_id: str, actor: str = "admin") -> JobRecord:
        job = self.update_status(job_id, JobStatus.QUEUED, actor=actor)
        purpose = self.registry.get(job.purpose_id)
        if purpose:
            lane = self._lanes().setdefault(purpose.queue_id, [])
            if job.job_id not in lane:
                lane.append(job.job_id)
            self.store.save(actor=actor, action="RESUME_JOB", target=job_id)
        return job

    def next_fair_candidates(self) -> list[JobRecord]:
        """Return runnable jobs in Fair-Scheduling round-robin order across PURPOSE lanes, weighted by priority."""
        lanes = self._lanes()
        lane_names = sorted(lanes.keys())
        if not lane_names:
            return []
        cursor = int(self.store.orch["queue_state"].get("fair_cursor", 0)) % len(lane_names)
        ordered_lanes = lane_names[cursor:] + lane_names[:cursor]
        runnable_states = {JobStatus.QUEUED.value, JobStatus.READY.value, JobStatus.RETRY_PENDING.value}

        candidates: list[JobRecord] = []
        max_depth = max((len(lanes[ln]) for ln in ordered_lanes), default=0)
        for depth in range(max_depth):
            for ln in ordered_lanes:
                ids = lanes[ln]
                if depth < len(ids):
                    raw = self._jobs().get(ids[depth])
                    if raw and raw.get("status") in runnable_states:
                        candidates.append(JobRecord.from_dict(raw))

        self.store.orch["queue_state"]["fair_cursor"] = (cursor + 1) % len(lane_names)
        return candidates


class UniversalResourceManager:
    """Monitors cluster & host resources, enforces fair worker caps, and recovers jobs from disconnected workers."""

    def __init__(self, registry: PurposeRegistry, store: SSOTStore) -> None:
        self.registry = registry
        self.store = store

    def _workers(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["resource_state"]["workers"]

    @staticmethod
    def measure_local_host_resources() -> dict[str, Any]:
        """Measure actual host CPU, RAM, and Disk without hard-coding limits."""
        cpu_count = float(os.cpu_count() or 2)
        disk = shutil.disk_usage("/")
        disk_free_gb = round(disk.free / (1024 ** 3), 2)
        ram_gb = 4.0
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        ram_gb = round(int(line.split()[1]) / (1024 * 1024), 2)
                        break
        except Exception:
            pass
        return {
            "cpu_cores": cpu_count,
            "ram_gb": ram_gb,
            "disk_free_gb": disk_free_gb,
        }

    def register_worker(self, worker: WorkerNode, actor: str = "system") -> WorkerNode:
        worker.last_heartbeat = utc_now_iso()
        self._workers()[worker.worker_id] = worker.to_dict()
        self.store.save(actor=actor, action="REGISTER_WORKER", target=worker.worker_id)
        return worker

    def heartbeat(self, worker_id: str, status: str = "ONLINE", disk_free_gb: float | None = None) -> WorkerNode:
        raw = self._workers().get(worker_id)
        if not raw:
            raise KeyError(f"Unknown worker: {worker_id}")
        w = WorkerNode.from_dict(raw)
        w.status = status
        w.last_heartbeat = utc_now_iso()
        if disk_free_gb is not None:
            w.disk_free_gb = float(disk_free_gb)
        self._workers()[worker_id] = w.to_dict()
        return w

    def list_workers(self) -> list[WorkerNode]:
        return [WorkerNode.from_dict(v) for v in self._workers().values()]

    def _worker_used_resources(self, w: WorkerNode) -> tuple[float, float, float]:
        used_cpu = 0.0
        used_ram = 0.0
        used_disk = 0.0
        jobs = self.store.orch["job_registry"]
        for jid in w.active_jobs:
            j = jobs.get(jid)
            if j and j.get("status") in (JobStatus.PROCESSING.value, JobStatus.RENDERING.value, JobStatus.VALIDATING.value):
                req = j.get("resource_requirement") or {}
                used_cpu += float(req.get("cpu_cores", 1.0))
                used_ram += float(req.get("ram_gb", 2.0))
                used_disk += float(req.get("disk_gb", 2.0))
        return used_cpu, used_ram, used_disk

    def _active_jobs_for_purpose(self, purpose_id: str) -> int:
        active_states = {JobStatus.PROCESSING.value, JobStatus.RENDERING.value, JobStatus.VALIDATING.value}
        return sum(
            1
            for j in self.store.orch["job_registry"].values()
            if j.get("purpose_id") == purpose_id and j.get("status") in active_states
        )

    def allocate_worker(self, job: JobRecord) -> WorkerNode | None:
        """Select an eligible ONLINE worker respecting real resource capacity & per-PURPOSE concurrency cap."""
        purpose = self.registry.get(job.purpose_id)
        if purpose is None or not purpose.enabled:
            return None

        rp = purpose.resource_profile
        if self._active_jobs_for_purpose(job.purpose_id) >= rp.max_concurrent_jobs:
            return None

        req = job.resource_requirement or rp.to_dict()
        need_cpu = float(req.get("cpu_cores", rp.cpu_cores))
        need_ram = float(req.get("ram_gb", rp.ram_gb))
        need_disk = float(req.get("disk_gb", rp.disk_gb))
        need_gpu = bool(req.get("gpu_required", rp.gpu_required))
        need_vram = float(req.get("vram_gb", rp.vram_gb))
        need_caps = set(req.get("capabilities", rp.capabilities))

        online_workers = [w for w in self.list_workers() if w.status == "ONLINE"]
        if not online_workers:
            return None

        # Prevent a single PURPOSE from monopolizing 100% of workers when multiple workers exist
        if len(online_workers) > 1:
            workers_running_this_purpose = sum(
                1
                for w in online_workers
                if any(
                    self.store.orch["job_registry"].get(jid, {}).get("purpose_id") == job.purpose_id
                    for jid in w.active_jobs
                )
            )
            max_workers_for_purpose = max(1, int(len(online_workers) * rp.max_worker_share_ratio))
            if workers_running_this_purpose >= max_workers_for_purpose:
                return None

        best_worker: WorkerNode | None = None
        best_free_cpu = -1.0
        for w in online_workers:
            if need_gpu and (not w.gpu_available or w.vram_gb < need_vram):
                continue
            if need_caps and not need_caps.issubset(set(w.capabilities)):
                continue
            u_cpu, u_ram, u_disk = self._worker_used_resources(w)
            free_cpu = w.cpu_cores - u_cpu
            free_ram = w.ram_gb - u_ram
            free_disk = w.disk_free_gb - u_disk
            if free_cpu >= need_cpu and free_ram >= need_ram and free_disk >= need_disk:
                if free_cpu > best_free_cpu:
                    best_free_cpu = free_cpu
                    best_worker = w

        if best_worker is not None:
            if job.job_id not in best_worker.active_jobs:
                best_worker.active_jobs.append(job.job_id)
            self._workers()[best_worker.worker_id] = best_worker.to_dict()
            self.store.save(
                actor="resource_manager",
                action="ALLOCATE_WORKER",
                target=best_worker.worker_id,
                details={"job_id": job.job_id, "purpose_id": job.purpose_id},
            )
        return best_worker

    def release_worker(self, worker_id: str, job_id: str) -> None:
        raw = self._workers().get(worker_id)
        if not raw:
            return
        w = WorkerNode.from_dict(raw)
        if job_id in w.active_jobs:
            w.active_jobs.remove(job_id)
        self._workers()[worker_id] = w.to_dict()

    def detect_and_recover_stale_workers(
        self,
        queue: CentralQueueManager,
        timeout_seconds: int = 180,
        now_utc: datetime | None = None,
    ) -> list[str]:
        """Mark silent workers OFFLINE and automatically re-queue their interrupted jobs."""
        now = now_utc or datetime.now(timezone.utc)
        recovered_jobs: list[str] = []
        for wid, raw in list(self._workers().items()):
            w = WorkerNode.from_dict(raw)
            if w.status == "OFFLINE" and not w.active_jobs:
                continue
            hb = datetime.fromisoformat(w.last_heartbeat)
            if (now - hb) > timedelta(seconds=timeout_seconds) or w.status == "OFFLINE":
                w.status = "OFFLINE"
                orphaned = list(w.active_jobs)
                w.active_jobs = []
                self._workers()[wid] = w.to_dict()
                for jid in orphaned:
                    job = queue.get_job(jid)
                    if job and job.status in (JobStatus.PROCESSING.value, JobStatus.RENDERING.value, JobStatus.VALIDATING.value):
                        queue.mark_retry_or_fail(jid, f"Worker '{wid}' disconnected/timed out -> auto-recovered", actor="recovery")
                        recovered_jobs.append(jid)
        if recovered_jobs:
            self.store.save(
                actor="recovery",
                action="RECOVER_STALE_WORKERS",
                target="cluster",
                details={"recovered_jobs": recovered_jobs},
            )
        return recovered_jobs
