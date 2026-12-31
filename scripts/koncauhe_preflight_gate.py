#!/usr/bin/env python3
"""KONCAUHE Dual-End Preflight Gate (Pre-Render & Pre-Publish — Recovery V2)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

from post_validator import validate_job_posts

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_PATH = ROOT_DIR / "config" / "purpose_bgm_catalog.json"

FORBIDDEN_AUDIOSTORY_BGM_TOKENS = (
    "BINHCA",
    "KARAOKE",
    "TONE_NAM",
    "TONE_NU",
    "TONE_GOC",
    "SONG_CA",
    "SFZ_",
    "LITURGY",
)


def load_44_bgm_catalog(catalog_path: Path = DEFAULT_CATALOG_PATH) -> dict[str, Any]:
    if not catalog_path.exists():
        raise FileNotFoundError(f"Thiếu danh mục 44 BGM: {catalog_path}")
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    by_bgm = data.get("by_bgm_id") or {}
    if len(by_bgm) < 44:
        raise ValueError(f"Danh mục BGM không đủ 44 mục đích (chỉ có {len(by_bgm)}).")
    return data


def validate_audiostory_44_bgm(
    job: dict[str, Any],
    catalog: dict[str, Any],
) -> tuple[bool, list[str], dict[str, Any] | None]:
    errors: list[str] = []
    ac = job.get("audio_config") or {}
    bgm_mode = str(ac.get("bgm_mode") or job.get("bgm_mode") or "").strip().lower()
    if "clean_voice" in bgm_mode or bgm_mode in ("none", "off", "disabled"):
        errors.append(f"Cấm chế độ clean_voice / tắt BGM cho AudioStory (bgm_mode='{bgm_mode}').")

    req_bgm_id = str(ac.get("bgm_id") or job.get("bgm_id") or "").strip().upper()
    req_purpose = str(
        ac.get("purpose_id") or ac.get("purpose_code") or job.get("purpose_id") or job.get("purpose_code") or ""
    ).strip().upper()

    if not req_purpose:
        errors.append("Thiếu purpose_id / purpose_code hợp lệ theo 44 Mục đích.")
    if not req_bgm_id:
        errors.append("Thiếu bgm_id hợp lệ theo kho 44 BGM (cấm tự suy đoán hoặc fallback).")

    by_bgm = catalog.get("by_bgm_id") or {}
    entry = by_bgm.get(req_bgm_id) if req_bgm_id else None
    if req_bgm_id and not entry:
        errors.append(f"bgm_id '{req_bgm_id}' không tồn tại trong danh mục 44 BGM gốc.")

    if entry:
        fname = str(entry.get("filename") or "").upper()
        drive_id = str(entry.get("drive_file_id") or "").strip()
        if not drive_id:
            errors.append(f"Mục '{req_bgm_id}' thiếu drive_file_id thực trên Google Drive.")
        if any(tok in fname for tok in FORBIDDEN_AUDIOSTORY_BGM_TOKENS):
            errors.append(f"Tệp BGM '{fname}' chứa token bị cấm cho AudioStory.")
        entry_code = str(entry.get("purpose_code") or "").strip().upper()
        if req_purpose and entry_code and req_purpose not in (entry_code, str(entry.get("bgm_id") or "").upper()):
            errors.append(f"Xung đột purpose_code '{req_purpose}' với bgm_id '{req_bgm_id}' (thuộc '{entry_code}').")

    explicit_file = str(ac.get("bgm_filename") or ac.get("bgm_path") or "").upper()
    if explicit_file and any(tok in explicit_file for tok in FORBIDDEN_AUDIOSTORY_BGM_TOKENS):
        errors.append(f"Đường dẫn BGM '{explicit_file}' vi phạm lệnh cấm fallback BINHCA/Karaoke.")

    return (len(errors) == 0), errors, entry


def run_preflight_gate(
    job: dict[str, Any],
    *,
    stage: str = "pre_render",
    ssot: dict[str, Any] | None = None,
    emergency_stop_active: bool = False,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Run mandatory gate checks before Render or before Publish."""
    errors: list[str] = []
    stage = stage.strip().lower()
    is_dry_run = bool(job.get("dry_run", False)) and (job.get("auto_publish", True) is False)

    # 1. Khóa an toàn & EMERGENCY_STOP
    if stage == "pre_publish":
        if emergency_stop_active:
            errors.append("[PRE_PUBLISH BLOCK] Đang có cờ EMERGENCY_STOP_ALL_RENDER_AND_PUBLISH.json.")
        if job.get("auto_publish", False) is not True:
            errors.append("[PRE_PUBLISH BLOCK] job.auto_publish != True (đang ở chế độ cấm đăng MXH).")
        if ssot and (ssot.get("recovery_v2_lock") or {}).get("auto_publish_allowed") is False:
            errors.append("[PRE_PUBLISH BLOCK] SSOT đang khóa cứng auto_publish_allowed=false.")
    elif stage == "pre_render":
        if emergency_stop_active:
            allowed_ky = (ssot or {}).get("recovery_v2_lock", {}).get("dry_run_only_ky")
            job_ky = job.get("ky") or job.get("episode_number")
            if not (is_dry_run and allowed_ky is not None and int(job_ky or -1) == int(allowed_ky)):
                errors.append(
                    "[PRE_RENDER BLOCK] Đang có cờ EMERGENCY_STOP; chỉ cho phép duy nhất Dry-Run đúng Kỳ được cấp phép."
                )

    # 2. Kiểm tra thứ tự Kỳ so với SSOT
    if ssot:
        lock = ssot.get("recovery_v2_lock") or {}
        last_pub = lock.get("last_verified_published_ky")
        job_ky = job.get("ky") or job.get("episode_number")
        if last_pub is not None and job_ky is not None:
            try:
                if int(job_ky) <= int(last_pub):
                    errors.append(f"[SSOT KY BLOCK] Không được lùi Kỳ ({job_ky} <= last_verified_published_ky={last_pub}).")
            except Exception:
                errors.append(f"[SSOT KY BLOCK] Giá trị Kỳ không hợp lệ: {job_ky}.")

    # 3. Xác thực 44 BGM bắt buộc cho AudioStory
    bgm_entry = None
    job_type = str(job.get("content_type") or job.get("type") or "AUDIOSTORY").upper()
    if "KARAOKE" not in job_type:
        try:
            catalog = load_44_bgm_catalog(catalog_path)
            ok_bgm, bgm_errs, bgm_entry = validate_audiostory_44_bgm(job, catalog)
            if not ok_bgm:
                errors.extend(bgm_errs)
        except Exception as exc:
            errors.append(f"[44 BGM CATALOG ERROR] {exc}")

    # 4. Xác thực Post 7 phần bắt buộc
    if "KARAOKE" not in job_type:
        ok_post, post_errs = validate_job_posts(job)
        if not ok_post:
            errors.extend(post_errs)

    return (len(errors) == 0), errors, bgm_entry
