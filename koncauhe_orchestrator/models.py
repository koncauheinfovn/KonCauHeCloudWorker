"""Domain models for KONCAUHE Universal Purpose-Based Scheduler & Production Orchestrator.

Strictly separates:
- PURPOSE (production goal)
- PIPELINE (execution workflow for a purpose)
- SCHEDULE (activation rules)
- JOB (concrete unit of work)
- ASSET (produced artifact)
- PUBLISHING (distribution of verified assets)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    QUEUED = "QUEUED"
    READY = "READY"
    PROCESSING = "PROCESSING"
    RENDERING = "RENDERING"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    READY_TO_PUBLISH = "READY_TO_PUBLISH"
    PUBLISHING = "PUBLISHING"
    PUBLISHED = "PUBLISHED"
    RETRY_PENDING = "RETRY_PENDING"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    PAUSED = "PAUSED"


@dataclass
class ResourceProfile:
    cpu_cores: float = 2.0
    ram_gb: float = 4.0
    gpu_required: bool = False
    vram_gb: float = 0.0
    disk_gb: float = 5.0
    network_mbps: float = 20.0
    max_concurrent_jobs: int = 2
    max_worker_share_ratio: float = 0.75
    capabilities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ResourceProfile":
        if not isinstance(d, dict):
            return cls()
        return cls(
            cpu_cores=float(d.get("cpu_cores", 2.0)),
            ram_gb=float(d.get("ram_gb", 4.0)),
            gpu_required=bool(d.get("gpu_required", False)),
            vram_gb=float(d.get("vram_gb", 0.0)),
            disk_gb=float(d.get("disk_gb", 5.0)),
            network_mbps=float(d.get("network_mbps", 20.0)),
            max_concurrent_jobs=int(d.get("max_concurrent_jobs", 2)),
            max_worker_share_ratio=float(d.get("max_worker_share_ratio", 0.75)),
            capabilities=list(d.get("capabilities", [])),
        )


@dataclass
class ScheduleConfig:
    schedule_id: str
    purpose_id: str
    schedule_type: str = "daily"  # daily|weekly|specific_date|interval|event|manual|periodic|paused|long_term
    timezone: str = "Asia/Ho_Chi_Minh"
    slots: list[str] = field(default_factory=list)  # ["06:30", "11:45", ...]
    days_of_week: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])  # 0=Mon..6=Sun
    specific_dates: list[str] = field(default_factory=list)  # ["2026-12-31"]
    interval_minutes: int = 0
    event_triggers: list[str] = field(default_factory=list)
    enabled: bool = True
    locked: bool = False
    allow_parallel: bool = True
    valid_from: str = ""
    valid_until: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ScheduleConfig":
        return cls(
            schedule_id=str(d["schedule_id"]),
            purpose_id=str(d["purpose_id"]),
            schedule_type=str(d.get("schedule_type", "daily")),
            timezone=str(d.get("timezone", "Asia/Ho_Chi_Minh")),
            slots=list(d.get("slots", [])),
            days_of_week=list(d.get("days_of_week", [0, 1, 2, 3, 4, 5, 6])),
            specific_dates=list(d.get("specific_dates", [])),
            interval_minutes=int(d.get("interval_minutes", 0)),
            event_triggers=list(d.get("event_triggers", [])),
            enabled=bool(d.get("enabled", True)),
            locked=bool(d.get("locked", False)),
            allow_parallel=bool(d.get("allow_parallel", True)),
            valid_from=str(d.get("valid_from", "")),
            valid_until=str(d.get("valid_until", "")),
        )


@dataclass
class PipelineSpec:
    pipeline_id: str
    adapter_name: str
    stages: list[str] = field(default_factory=list)
    timeout_seconds: int = 3600
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PipelineSpec":
        return cls(
            pipeline_id=str(d["pipeline_id"]),
            adapter_name=str(d["adapter_name"]),
            stages=list(d.get("stages", [])),
            timeout_seconds=int(d.get("timeout_seconds", 3600)),
            config=dict(d.get("config", {})),
        )


@dataclass
class PurposeDefinition:
    """All 17 mandatory fields defined in PART II of KONCAUHE Universal Orchestrator."""

    purpose_id: str
    purpose_name: str
    description: str
    enabled: bool
    pipeline_id: str
    schedule_id: str
    queue_id: str
    priority: int
    resource_profile: ResourceProfile
    rendering_profile: dict[str, Any]
    quality_profile: dict[str, Any]
    publishing_profile: dict[str, Any]
    storage_profile: dict[str, Any]
    retry_policy: dict[str, Any]
    dependencies: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["resource_profile"] = self.resource_profile.to_dict()
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PurposeDefinition":
        return cls(
            purpose_id=str(d["purpose_id"]),
            purpose_name=str(d.get("purpose_name", "")),
            description=str(d.get("description", "")),
            enabled=bool(d.get("enabled", False)),
            pipeline_id=str(d.get("pipeline_id", "")),
            schedule_id=str(d.get("schedule_id", "")),
            queue_id=str(d.get("queue_id", "")),
            priority=int(d.get("priority", 50)),
            resource_profile=ResourceProfile.from_dict(d.get("resource_profile", {})),
            rendering_profile=dict(d.get("rendering_profile", {})),
            quality_profile=dict(d.get("quality_profile", {})),
            publishing_profile=dict(d.get("publishing_profile", {})),
            storage_profile=dict(d.get("storage_profile", {})),
            retry_policy=dict(d.get("retry_policy", {"max_retries": 3, "backoff_seconds": 60})),
            dependencies=list(d.get("dependencies", [])),
            created_at=str(d.get("created_at") or utc_now_iso()),
            updated_at=str(d.get("updated_at") or utc_now_iso()),
        )


@dataclass
class JobRecord:
    """All 16 mandatory fields defined in PART VI of KONCAUHE Central Queue Manager."""

    job_id: str
    purpose_id: str
    pipeline_id: str
    content_id: str
    schedule_id: str
    priority: int
    resource_requirement: dict[str, Any]
    status: str
    retry_count: int
    idempotency_key: str
    created_at: str
    scheduled_at: str
    started_at: str = ""
    completed_at: str = ""
    output_location: str = ""
    error_log: str = ""
    assigned_worker_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JobRecord":
        return cls(
            job_id=str(d["job_id"]),
            purpose_id=str(d["purpose_id"]),
            pipeline_id=str(d["pipeline_id"]),
            content_id=str(d.get("content_id", "")),
            schedule_id=str(d.get("schedule_id", "")),
            priority=int(d.get("priority", 50)),
            resource_requirement=dict(d.get("resource_requirement", {})),
            status=str(d.get("status", JobStatus.QUEUED.value)),
            retry_count=int(d.get("retry_count", 0)),
            idempotency_key=str(d["idempotency_key"]),
            created_at=str(d.get("created_at") or utc_now_iso()),
            scheduled_at=str(d.get("scheduled_at") or utc_now_iso()),
            started_at=str(d.get("started_at", "")),
            completed_at=str(d.get("completed_at", "")),
            output_location=str(d.get("output_location", "")),
            error_log=str(d.get("error_log", "")),
            assigned_worker_id=str(d.get("assigned_worker_id", "")),
            metadata=dict(d.get("metadata", {})),
        )


@dataclass
class AssetRecord:
    asset_id: str
    purpose_id: str
    content_id: str
    version_id: str
    quality_status: str  # PENDING | PASSED | FAILED
    storage_location: str
    sha256: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AssetRecord":
        return cls(**d)


@dataclass
class PublishItem:
    publish_id: str
    asset_id: str
    purpose_id: str
    content_id: str
    version_id: str
    quality_status: str
    storage_location: str
    publishing_status: str  # SCHEDULED | PUBLISHING | PUBLISHED | RETRY_PENDING | FAILED | BLOCKED
    planned_publish_at: str
    platform: str
    channel_id: str
    published_at: str = ""
    external_post_id: str = ""
    retry_count: int = 0
    error_log: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PublishItem":
        return cls(**d)


@dataclass
class WorkerNode:
    worker_id: str
    name: str
    cpu_cores: float
    ram_gb: float
    gpu_available: bool = False
    vram_gb: float = 0.0
    disk_free_gb: float = 50.0
    network_mbps: float = 100.0
    capabilities: list[str] = field(default_factory=list)
    status: str = "ONLINE"  # ONLINE | OFFLINE | DEGRADED
    last_heartbeat: str = field(default_factory=utc_now_iso)
    active_jobs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "WorkerNode":
        return cls(**d)


@dataclass
class ConflictReport:
    conflict_type: str  # trigger_time | resource | publishing | content | dependency
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    purpose_ids: list[str]
    slot: str
    message: str
    can_run_parallel: bool = False
    suggested_slots: list[str] = field(default_factory=list)
    requires_admin_approval: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuditEntry:
    timestamp: str
    actor: str
    action: str
    target: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
