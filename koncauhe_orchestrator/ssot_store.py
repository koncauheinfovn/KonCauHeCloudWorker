"""Versioned SSOT Store with V5->V6 non-destructive migration, locking, backup, rollback, and offline durability."""

from __future__ import annotations

import copy
import fcntl
import json
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .models import AuditEntry, utc_now_iso

SCHEMA_VERSION_V6 = "KONCAUHE_PIPELINE_SSOT_V6"
PIPELINE_VERSION_V6 = "6.0.0"

_SECRET_PATTERN = re.compile(
    r"(token|secret|password|api_key|apikey|access_key|private_key|credential)",
    re.IGNORECASE,
)


def redact_secrets(obj: Any) -> Any:
    """Recursively mask any credential-like key so tokens/passwords never leak into audit logs."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_PATTERN.search(str(k)):
                out[k] = "***REDACTED***"
            else:
                out[k] = redact_secrets(v)
        return out
    if isinstance(obj, list):
        return [redact_secrets(i) for i in obj]
    return obj


def default_v6_orchestrator_block() -> dict[str, Any]:
    """Default V6 Universal Purpose-Based Orchestrator section with Karaoke & AudioStory registered."""
    now = utc_now_iso()
    return {
        "schema_version": SCHEMA_VERSION_V6,
        "timezone": "Asia/Ho_Chi_Minh",
        "state_revision": 1,
        "purpose_registry": {
            "PURPOSE_KARAOKE": {
                "purpose_id": "PURPOSE_KARAOKE",
                "purpose_name": "Karaoke Thánh Ca Tiếng K'Ho",
                "description": "Sản xuất đủ 5 phiên bản Karaoke độc lập (Tone Gốc, Tone Nam, Tone Nữ, Song Ca Nam & Nữ, Nhạc Không Lời) chuẩn Dual-Engine V2026 + SFZ Tây Nguyên và chữ 2 hàng cân đối.",
                "enabled": True,
                "pipeline_id": "PIPELINE_KARAOKE_5V",
                "schedule_id": "SCHED_KARAOKE_4X",
                "queue_id": "QUEUE_KARAOKE",
                "priority": 80,
                "resource_profile": {
                    "cpu_cores": 2.0,
                    "ram_gb": 4.0,
                    "gpu_required": False,
                    "vram_gb": 0.0,
                    "disk_gb": 6.0,
                    "network_mbps": 25.0,
                    "max_concurrent_jobs": 2,
                    "max_worker_share_ratio": 0.6,
                    "capabilities": ["ffmpeg", "fluidsynth", "sfz", "ass_2row"],
                },
                "rendering_profile": {
                    "formats": ["16:9", "9:16"],
                    "audio_bitrate": "384k",
                    "sample_rate_hz": 48000,
                    "ass_max_rows": 2,
                    "use_shared_intro_outro": False,
                    "mandatory_versions": ["K01", "K02", "K03", "K04", "K05"],
                },
                "quality_profile": {
                    "require_omr_musicxml_verified": True,
                    "require_all_5_versions": True,
                    "target_lufs": -16.0,
                    "true_peak_dbtp_max": -1.0,
                },
                "publishing_profile": {
                    "platforms": ["youtube", "facebook"],
                    "channels": {
                        "youtube": ["yt_main", "yt_ch2_giua_dai_ngan"],
                        "facebook": ["fb_koncauhe", "fb_dadong"],
                    },
                    "default_cycle_days": {
                        "K01": 0,
                        "K02": 1,
                        "K03": 2,
                        "K04": 3,
                        "K05": 4,
                    },
                    "k05_youtube_only": True,
                },
                "storage_profile": {
                    "drive_root": "KONCAUHE_KARAOKE",
                    "retain_archive_after_publish": True,
                },
                "retry_policy": {"max_retries": 3, "backoff_seconds": 120},
                "dependencies": [],
                "created_at": now,
                "updated_at": now,
            },
            "PURPOSE_AUDIOSTORY": {
                "purpose_id": "PURPOSE_AUDIOSTORY",
                "purpose_name": "AudioStory Sách Nói & Truyện Kể K'Ho",
                "description": "Đọc sách nguyên văn OCR + chuẩn hóa phát âm K'Ho khomain/SIL, tách biệt tuyệt đối nhạc nền khỏi Karaoke, ghép Intro/Outro chung và xuất bản đa kênh.",
                "enabled": True,
                "pipeline_id": "PIPELINE_AUDIOSTORY_V5",
                "schedule_id": "SCHED_AUDIOSTORY_4X",
                "queue_id": "QUEUE_AUDIOSTORY",
                "priority": 80,
                "resource_profile": {
                    "cpu_cores": 2.0,
                    "ram_gb": 4.0,
                    "gpu_required": False,
                    "vram_gb": 0.0,
                    "disk_gb": 6.0,
                    "network_mbps": 25.0,
                    "max_concurrent_jobs": 2,
                    "max_worker_share_ratio": 0.6,
                    "capabilities": ["ffmpeg", "ocr", "tts_khomain"],
                },
                "rendering_profile": {
                    "formats": ["16:9", "9:16"],
                    "audio_bitrate": "256k",
                    "sample_rate_hz": 48000,
                    "use_shared_intro_outro": True,
                    "block_karaoke_bgm_bleed": True,
                },
                "quality_profile": {
                    "require_ocr_verified": True,
                    "preserve_book_state": True,
                    "target_lufs": -16.0,
                    "true_peak_dbtp_max": -1.5,
                },
                "publishing_profile": {
                    "platforms": ["youtube", "facebook"],
                    "channels": {
                        "youtube": ["yt_main", "yt_shorts"],
                        "facebook": ["fb_koncauhe", "fb_dadong"],
                    },
                },
                "storage_profile": {
                    "drive_queue_folder_id": "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH",
                    "retain_archive_after_publish": True,
                },
                "retry_policy": {"max_retries": 3, "backoff_seconds": 120},
                "dependencies": [],
                "created_at": now,
                "updated_at": now,
            },
        },
        "pipelines": {
            "PIPELINE_KARAOKE_5V": {
                "pipeline_id": "PIPELINE_KARAOKE_5V",
                "adapter_name": "karaoke",
                "stages": [
                    "01_READ_SHEET_MUSIC",
                    "02_OMR_MUSICXML",
                    "03_DUAL_ENGINE_AUDIO_5V",
                    "04_VISUALS_AND_ASS_2ROW",
                    "05_FFMPEG_RENDER_5V",
                    "06_QUALITY_GATE_5V",
                ],
                "timeout_seconds": 5400,
                "config": {"mandatory_versions": ["K01", "K02", "K03", "K04", "K05"]},
            },
            "PIPELINE_AUDIOSTORY_V5": {
                "pipeline_id": "PIPELINE_AUDIOSTORY_V5",
                "adapter_name": "audiostory",
                "stages": [
                    "01_BOOK_SOURCE_AND_OCR",
                    "02_KHOMAIN_NORMALIZATION",
                    "03_TTS_AND_CLEAN_AUDIO",
                    "04_VISUALS_16x9_9x16",
                    "05_FFMPEG_RENDER",
                    "06_QUALITY_GATE",
                ],
                "timeout_seconds": 5400,
                "config": {"preserve_existing_ocr_and_khomain": True},
            },
        },
        "schedules": {
            "SCHED_KARAOKE_4X": {
                "schedule_id": "SCHED_KARAOKE_4X",
                "purpose_id": "PURPOSE_KARAOKE",
                "schedule_type": "daily",
                "timezone": "Asia/Ho_Chi_Minh",
                "slots": ["06:30", "11:45", "19:00", "21:30"],
                "days_of_week": [0, 1, 2, 3, 4, 5, 6],
                "specific_dates": [],
                "interval_minutes": 0,
                "event_triggers": [],
                "enabled": True,
                "locked": True,
                "allow_parallel": True,
                "valid_from": "",
                "valid_until": "",
            },
            "SCHED_AUDIOSTORY_4X": {
                "schedule_id": "SCHED_AUDIOSTORY_4X",
                "purpose_id": "PURPOSE_AUDIOSTORY",
                "schedule_type": "daily",
                "timezone": "Asia/Ho_Chi_Minh",
                "slots": ["08:00", "13:15", "20:15", "23:00"],
                "days_of_week": [0, 1, 2, 3, 4, 5, 6],
                "specific_dates": [],
                "interval_minutes": 0,
                "event_triggers": [],
                "enabled": True,
                "locked": True,
                "allow_parallel": True,
                "valid_from": "",
                "valid_until": "",
            },
        },
        "job_registry": {},
        "queue_state": {"lanes": {"QUEUE_KARAOKE": [], "QUEUE_AUDIOSTORY": []}, "fair_cursor": 0},
        "resource_state": {"workers": {}, "drive_connected": True, "drive_free_gb": 100.0},
        "pipeline_state": {"karaoke_songs": {}, "audiostory_books": {}},
        "asset_registry": {},
        "publishing_calendar": {},
        "publishing_state": {"platform_rate_limits": {}, "published_keys": []},
        "analytics": {"records": [], "recommendations": []},
        "error_logs": [],
        "recovery_state": {"pending_drive_sync": False, "last_reconciled_at": "", "last_backup_path": ""},
        "audit_log": [],
    }


class SSOTStore:
    """Thread/process-safe versioned SSOT manager with backup, rollback, and Drive offline resilience."""

    def __init__(
        self,
        ssot_path: str | Path,
        backup_dir: str | Path | None = None,
        drive_sync_fn: Callable[[dict[str, Any]], bool] | None = None,
    ) -> None:
        self.ssot_path = Path(ssot_path)
        self.ssot_path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir = Path(backup_dir) if backup_dir else self.ssot_path.parent / "ssot_backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.ssot_path.with_suffix(".lock")
        self.drive_sync_fn = drive_sync_fn
        self._state: dict[str, Any] = {}
        self.load_or_migrate()

    @contextmanager
    def _file_lock(self):
        with open(self.lock_path, "a+", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def load_or_migrate(self) -> dict[str, Any]:
        with self._file_lock():
            if self.ssot_path.exists():
                raw = json.loads(self.ssot_path.read_text(encoding="utf-8"))
            else:
                raw = {}
            migrated = self._migrate_v5_to_v6(raw)
            self._state = migrated
            self._atomic_write_unlocked(migrated)
            return copy.deepcopy(self._state)

    def _migrate_v5_to_v6(self, data: dict[str, Any]) -> dict[str, Any]:
        """Non-destructively migrate V5 SSOT into V6 while preserving 100% of existing keys."""
        out = copy.deepcopy(data) if isinstance(data, dict) else {}
        prev_schema = out.get("schema_version", "")
        if prev_schema and prev_schema != SCHEMA_VERSION_V6:
            out.setdefault("migrated_from_schema", prev_schema)
            out.setdefault("migrated_at_utc", utc_now_iso())
            self._write_backup_unlocked(data, tag=f"pre_migrate_{prev_schema}")

        out["schema_version"] = SCHEMA_VERSION_V6
        out["pipeline_version"] = PIPELINE_VERSION_V6
        out["updated_at_vn"] = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S%z")

        if "universal_orchestrator" not in out or not isinstance(out["universal_orchestrator"], dict):
            out["universal_orchestrator"] = default_v6_orchestrator_block()
        else:
            defaults = default_v6_orchestrator_block()
            for k, v in defaults.items():
                out["universal_orchestrator"].setdefault(k, v)
        return out

    def _write_backup_unlocked(self, snapshot: dict[str, Any], tag: str = "snap") -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        bpath = self.backup_dir / f"ssot_{tag}_{ts}.json"
        bpath.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        return bpath

    def _atomic_write_unlocked(self, data: dict[str, Any]) -> None:
        tmp = self.ssot_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.ssot_path)

    def create_backup(self, tag: str = "manual") -> Path:
        with self._file_lock():
            bpath = self._write_backup_unlocked(self._state, tag=tag)
            self._state["universal_orchestrator"]["recovery_state"]["last_backup_path"] = str(bpath)
            self._atomic_write_unlocked(self._state)
            return bpath

    def rollback(self, backup_path: str | Path, actor: str = "admin") -> dict[str, Any]:
        bp = Path(backup_path)
        if not bp.exists():
            raise FileNotFoundError(f"Backup not found: {bp}")
        with self._file_lock():
            restored = json.loads(bp.read_text(encoding="utf-8"))
            self._state = restored
            if "universal_orchestrator" in self._state:
                self._state["universal_orchestrator"].setdefault("audit_log", []).append(
                    AuditEntry(
                        timestamp=utc_now_iso(),
                        actor=actor,
                        action="ROLLBACK_SSOT",
                        target=str(bp.name),
                        details={"restored_schema": self._state.get("schema_version", "")},
                    ).to_dict()
                )
            self._atomic_write_unlocked(self._state)
            return copy.deepcopy(self._state)

    @property
    def state(self) -> dict[str, Any]:
        return self._state

    @property
    def orch(self) -> dict[str, Any]:
        return self._state["universal_orchestrator"]

    def save(self, actor: str = "system", action: str = "UPDATE", target: str = "SSOT", details: dict[str, Any] | None = None) -> bool:
        """Persist state locally with atomic write + audit log, then attempt Drive sync with offline fallback."""
        with self._file_lock():
            orch = self._state["universal_orchestrator"]
            orch["state_revision"] = int(orch.get("state_revision", 0)) + 1
            orch["audit_log"].append(
                AuditEntry(
                    timestamp=utc_now_iso(),
                    actor=actor,
                    action=action,
                    target=target,
                    details=redact_secrets(details or {}),
                ).to_dict()
            )
            self._atomic_write_unlocked(self._state)

            if self.drive_sync_fn is not None:
                try:
                    ok = bool(self.drive_sync_fn(copy.deepcopy(self._state)))
                    orch["resource_state"]["drive_connected"] = ok
                    orch["recovery_state"]["pending_drive_sync"] = not ok
                    self._atomic_write_unlocked(self._state)
                    return ok
                except Exception as exc:
                    orch["resource_state"]["drive_connected"] = False
                    orch["recovery_state"]["pending_drive_sync"] = True
                    orch["error_logs"].append(
                        {"timestamp": utc_now_iso(), "component": "SSOTStore.drive_sync", "error": str(exc)}
                    )
                    self._atomic_write_unlocked(self._state)
                    return False
            return True

    def flush_pending_drive_sync(self) -> bool:
        if not self.orch["recovery_state"].get("pending_drive_sync"):
            return True
        return self.save(actor="recovery", action="DRIVE_RESYNC", target="SSOT")
