#!/usr/bin/env python3
"""KONCAUHE Text & K'Ho Quality Guard v5 — Chốt kiểm duyệt 7 trạng thái trước TTS & Render (không tự sửa K'Ho)."""
import re, unicodedata
from kho_orthography_validator import validate_text_kho_sil, classify_line_language

OCR_STATES = (
    "OCR_PENDING",
    "OCR_COMPLETED",
    "OCR_VALIDATING",
    "NEEDS_HUMAN_REVIEW",
    "TEXT_APPROVED",
    "TTS_ALLOWED",
    "RENDER_ALLOWED",
)
TTS_ALLOWED_STATES = {"TEXT_APPROVED", "TTS_ALLOWED", "RENDER_ALLOWED"}

def is_koho_line(line: str) -> bool:
    return classify_line_language(line) in ("kho_sil", "bilingual_vi_kho")

def normalize_koho_context(text: str) -> str:
    """v5: Bảo toàn nguyên trạng NFC — tuyệt đối không tự sửa ký tự K'Ho chưa được xác nhận."""
    return unicodedata.normalize("NFC", text or "")

def clean_for_tts(text: str) -> str:
    """Chỉ dọn khoảng trắng/số trang đứng riêng cho TTS, giữ nguyên 100% chính tả K'Ho & tiếng Việt."""
    t = normalize_koho_context(text)
    lines = []
    for ln in t.split("\n"):
        s = re.sub(r"[ \t]+", " ", ln).strip()
        if not s or re.fullmatch(r"[-—–\s]*\d{1,4}[-—–\s]*", s):
            continue
        lines.append(s)
    return "\n".join(lines).strip()

def audit_before_tts(text: str, doc_state: str = "TEXT_APPROVED", require_approved: bool = True) -> dict:
    """Chốt kiểm duyệt bắt buộc trước khi tạo Audio TTS hoặc Render Video."""
    cleaned = clean_for_tts(text)
    val = validate_text_kho_sil(cleaned)
    words = cleaned.split()
    state_ok = (doc_state in TTS_ALLOWED_STATES) if require_approved else True
    text_ok = len(words) >= 10 and val["valid_without_flags"]
    ok = bool(state_ok and text_ok)

    if not state_ok:
        reason = f"CHẶN TTS/RENDER: Trạng thái hiện tại là {doc_state} (bắt buộc TEXT_APPROVED / TTS_ALLOWED / RENDER_ALLOWED)"
        next_state = doc_state if doc_state in OCR_STATES else "NEEDS_HUMAN_REVIEW"
    elif not text_ok:
        reason = f"CHẶN TTS/RENDER: Phát hiện {val['flagged_count']} đoạn lỗi/nghi ngờ K'Ho SIL hoặc thiếu nội dung"
        next_state = "NEEDS_HUMAN_REVIEW"
    else:
        reason = "PASS"
        next_state = "RENDER_ALLOWED"

    return {
        "ok": ok,
        "state": next_state,
        "input_state": doc_state,
        "word_count": len(words),
        "koho_lines": val["stats"]["kho_lines"],
        "flagged_count": val["flagged_count"],
        "flagged_spans": val["flagged_spans"][:10],
        "cleaned_text": cleaned,
        "reason": reason,
    }
