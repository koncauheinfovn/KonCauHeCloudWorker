#!/usr/bin/env python3
"""KONCAUHE K'Ho SIL Text Preserver — Bảo toàn nguyên trạng văn bản gốc & lịch sử truy nguyên."""
import hashlib, json, unicodedata
from datetime import datetime, timezone
from pathlib import Path

OCR_STATES = (
    "OCR_PENDING",
    "OCR_COMPLETED",
    "OCR_VALIDATING",
    "NEEDS_HUMAN_REVIEW",
    "TEXT_APPROVED",
    "TTS_ALLOWED",
    "RENDER_ALLOWED",
)
LOCKED_APPROVED_STATES = {"TEXT_APPROVED", "TTS_ALLOWED", "RENDER_ALLOWED"}

def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()

def preserve_nfc_without_stripping(text: str) -> str:
    """Chuẩn hóa NFC an toàn mà tuyệt đối không xóa dấu tổ hợp K'Ho (ơ̆, ê̆, ư̆, à...)."""
    return unicodedata.normalize("NFC", text or "")

def build_document_record(
    doc_id: str,
    title: str,
    doc_type: str,
    language_profile: str,
    ocr_engine: str,
    raw_text: str,
    pages: list,
    state: str = "OCR_COMPLETED",
    source_meta: dict = None,
) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    preserved = preserve_nfc_without_stripping(raw_text)
    return {
        "doc_id": doc_id,
        "title": title,
        "doc_type": doc_type,
        "language_profile": language_profile,
        "ocr_engine": ocr_engine,
        "state": state if state in OCR_STATES else "OCR_COMPLETED",
        "approved_by": None,
        "approved_at": None,
        "raw_sha256": sha256_text(preserved),
        "raw_text_immutable": preserved,
        "approved_text": None,
        "pages_processed": len(pages),
        "pages": pages,
        "source_meta": source_meta or {},
        "processing_history": [
            {
                "timestamp": now,
                "action": "ocr_ingest",
                "engine": ocr_engine,
                "state": state,
                "sha256": sha256_text(preserved),
            }
        ],
    }

def can_overwrite_record(existing_path: Path, force_override_approved: bool = False) -> bool:
    if not existing_path.is_file():
        return True
    try:
        data = json.loads(existing_path.read_text(encoding="utf-8"))
        if data.get("state") in LOCKED_APPROVED_STATES and not force_override_approved:
            return False
    except Exception:
        return True
    return True

def save_preserved_outputs(record: dict, out_dir: Path, force_override_approved: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc_id = record["doc_id"]
    json_path = out_dir / f"{doc_id}.json"
    txt_path = out_dir / f"{doc_id}.txt"
    if not can_overwrite_record(json_path, force_override_approved=force_override_approved):
        return {"saved": False, "reason": "LOCKED_APPROVED_DOCUMENT", "json_path": str(json_path)}
    json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_body = record.get("approved_text") or record.get("raw_text_immutable") or ""
    txt_path.write_text(txt_body, encoding="utf-8")
    return {"saved": True, "json_path": str(json_path), "txt_path": str(txt_path)}
