#!/usr/bin/env python3
"""KONCAUHE K'Ho SIL Orthography Validator — Kiểm định chính tả SIL, Unicode, lỗi chuyển mã mà KHÔNG tự sửa."""
import re, unicodedata

# K'Ho SIL specific letters & breve vowels (combining breve U+0306 allowed on ơ, ê, ư)
KHO_SIL_SPECIAL_RE = re.compile(r"[ñÑƀɃăĂĕĔĭĬŏŎŭŬ]|(?:[ơƠêÊưƯ]̆)")
KHO_CORE_LEX_RE = re.compile(
    r"\b(?:kòn|bòn|lòt|geh|khai|tam|dà|yàng|jơnau|yau|kơ|mờ|ờ|pwăn|dùl|bol|lồc|gen|tus|ngai|brê|bài|lah|dơ̆|hơ̆|rài|bơklau|cau|k'\w+|srê|mạ|cil|làc|bàp|ndu|swàn)\b",
    re.IGNORECASE,
)
# Broken ToUnicode CMap (e.g., dropped vowels a/o/u in PDF)
BROKEN_CMAP_RE = re.compile(
    r"\b(?:củ|tr\s+ng|đ\s+ợc|ng\s+ời|nh\s+ng|c\s+ng|q\s+ý|b\s+ớc|t\s+à|c\s+n|ch\s+yện|v\s+ào)\b",
    re.IGNORECASE,
)
# Unconverted VNI / legacy mojibake markers
VNI_MOJIBAKE_RE = re.compile(
    r"(?:[aAeEoOuUyY][ùøûõïáàåãäéèúüëâ]|ô[ùøûõï]|ö[ùøûõï]|Ñ[a-zà-ỹ]|ñ[a-zà-ỹ])"
)
# Illegal Vietnamese tones on pure K'Ho SIL tokens (K'Ho SIL does not use sắc/hỏi/ngã/nặng)
VIET_NON_KHO_TONES_RE = re.compile(r"[áéíóúýắếốớứảẻỉỏủỷẳểổởửãẽĩõũỹẵễỗỡữạẹịọụỵặệộợự]", re.IGNORECASE)
VIET_COMMON_WORDS_RE = re.compile(
    r"\b(?:của|những|trong|được|người|không|rằng|nhưng|truyền|thống|chúng|hành|trình|thiên|chúa|niềm|văn|hóa|tác|phẩm|chương|lời|tựa|ngỏ)\b",
    re.IGNORECASE,
)

def classify_line_language(line: str) -> str:
    s = unicodedata.normalize("NFC", line or "").strip()
    if not s:
        return "empty"
    kho_hits = len(KHO_CORE_LEX_RE.findall(s)) + len(KHO_SIL_SPECIAL_RE.findall(s))
    vi_hits = len(VIET_COMMON_WORDS_RE.findall(s))
    if kho_hits >= 2 and vi_hits >= 2:
        return "bilingual_vi_kho"
    if kho_hits >= 2 or (kho_hits >= 1 and vi_hits == 0):
        return "kho_sil"
    if vi_hits >= 1 or VIET_NON_KHO_TONES_RE.search(s):
        return "vietnamese"
    return "neutral"

def validate_text_kho_sil(text: str, page_num: int = 1, language_profile: str = "auto") -> dict:
    """Kiểm định toàn diện mà TUYỆT ĐỐI KHÔNG tự sửa đổi nội dung gốc."""
    nfc = unicodedata.normalize("NFC", text or "")
    lines = nfc.splitlines()
    flagged_spans = []
    stats = {
        "total_lines": len(lines),
        "total_chars": len(nfc),
        "kho_lines": 0,
        "vi_lines": 0,
        "bilingual_lines": 0,
        "broken_cmap_hits": 0,
        "vni_mojibake_hits": 0,
        "suspicious_kho_tone_hits": 0,
        "replacement_char_hits": nfc.count("\ufffd"),
    }

    for idx, ln in enumerate(lines, 1):
        lang = classify_line_language(ln)
        if lang == "kho_sil":
            stats["kho_lines"] += 1
        elif lang == "vietnamese":
            stats["vi_lines"] += 1
        elif lang == "bilingual_vi_kho":
            stats["bilingual_lines"] += 1

        b_hits = BROKEN_CMAP_RE.findall(ln)
        if b_hits:
            stats["broken_cmap_hits"] += len(b_hits)
            flagged_spans.append({
                "page": page_num, "line": idx, "type": "BROKEN_CMAP",
                "tokens": b_hits[:5], "excerpt": ln[:140],
            })

        v_hits = VNI_MOJIBAKE_RE.findall(ln)
        if v_hits:
            stats["vni_mojibake_hits"] += len(v_hits)
            flagged_spans.append({
                "page": page_num, "line": idx, "type": "VNI_MOJIBAKE",
                "tokens": v_hits[:5], "excerpt": ln[:140],
            })

        if lang == "kho_sil" and language_profile in ("auto", "kho_sil", "bilingual_vi_kho"):
            # Flag K'Ho lines containing suspicious Vietnamese sắc/hỏi/ngã/nặng tones (often OCR vie-model leakage)
            susp = [w for w in ln.split() if VIET_NON_KHO_TONES_RE.search(w) and not VIET_COMMON_WORDS_RE.search(w)]
            if susp:
                stats["suspicious_kho_tone_hits"] += len(susp)
                flagged_spans.append({
                    "page": page_num, "line": idx, "type": "KHO_SIL_SUSPICIOUS_TONE",
                    "tokens": susp[:5], "excerpt": ln[:140],
                })

    if stats["replacement_char_hits"] > 0:
        flagged_spans.append({
            "page": page_num, "line": 0, "type": "UNICODE_REPLACEMENT_CHAR",
            "tokens": ["\ufffd"], "excerpt": f"{stats['replacement_char_hits']} ký tự lỗi Unicode",
        })

    words = nfc.split()
    severe = stats["broken_cmap_hits"] + stats["vni_mojibake_hits"] + stats["replacement_char_hits"]
    needs_review = (
        len(words) == 0
        or severe > 0
        or stats["suspicious_kho_tone_hits"] >= 2
    )
    recommended_state = "NEEDS_HUMAN_REVIEW" if needs_review else "OCR_VALIDATING"
    return {
        "valid_without_flags": not needs_review,
        "recommended_state": recommended_state,
        "stats": stats,
        "flagged_count": len(flagged_spans),
        "flagged_spans": flagged_spans[:50],
    }
