#!/usr/bin/env python3
"""KONCAUHE K'Ho SIL OCR Evaluator — Tính CER, WER, tỷ lệ mất dấu, sai ký tự, sai tổ hợp, thiếu nội dung & đảo dòng."""
import unicodedata

def _levenshtein(seq_a, seq_b) -> int:
    n, m = len(seq_a), len(seq_b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        ai = seq_a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ai == seq_b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[m]

def _strip_marks(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")

def _combining_marks(s: str) -> list:
    return [ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) == "Mn"]

def evaluate_ocr_pair(reference: str, hypothesis: str, slice_name: str = "general") -> dict:
    ref = unicodedata.normalize("NFC", (reference or "").strip())
    hyp = unicodedata.normalize("NFC", (hypothesis or "").strip())
    if not ref:
        return {"slice": slice_name, "status": "GROUND_TRUTH_REQUIRED", "cer": None, "wer": None}

    cer = _levenshtein(list(ref), list(hyp)) / max(1, len(ref))
    ref_w, hyp_w = ref.split(), hyp.split()
    wer = _levenshtein(ref_w, hyp_w) / max(1, len(ref_w))

    ref_marks, hyp_marks = _combining_marks(ref), _combining_marks(hyp)
    diacritic_loss = max(0, len(ref_marks) - len(hyp_marks)) / max(1, len(ref_marks))
    combining_err = _levenshtein(ref_marks, hyp_marks) / max(1, len(ref_marks))

    base_ref, base_hyp = _strip_marks(ref), _strip_marks(hyp)
    char_base_err = _levenshtein(list(base_ref), list(base_hyp)) / max(1, len(base_ref))
    missing_content = max(0, len(ref) - len(hyp)) / max(1, len(ref))

    ref_lines = [ln.strip() for ln in ref.splitlines() if ln.strip()]
    hyp_lines = [ln.strip() for ln in hyp.splitlines() if ln.strip()]
    inversions = 0
    if len(ref_lines) >= 2 and len(hyp_lines) >= 2:
        pos = {ln: i for i, ln in enumerate(ref_lines)}
        seq = [pos[ln] for ln in hyp_lines if ln in pos]
        for i in range(len(seq)):
            for j in range(i + 1, len(seq)):
                if seq[i] > seq[j]:
                    inversions += 1
        line_order_err = inversions / max(1, len(seq) * (len(seq) - 1) / 2)
    else:
        line_order_err = 0.0

    return {
        "slice": slice_name,
        "status": "EVALUATED",
        "ref_chars": len(ref),
        "hyp_chars": len(hyp),
        "cer": round(cer, 4),
        "wer": round(wer, 4),
        "diacritic_loss_rate": round(diacritic_loss, 4),
        "char_error_rate_base": round(char_base_err, 4),
        "combining_mark_error_rate": round(combining_err, 4),
        "missing_content_rate": round(missing_content, 4),
        "line_order_inversion_rate": round(line_order_err, 4),
    }
