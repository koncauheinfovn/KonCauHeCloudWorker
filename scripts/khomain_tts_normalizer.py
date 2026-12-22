# -*- coding: utf-8 -*-
import re

FIXED_KHOMAIN_RULES = [
    (r"(?i)koncauhe\s*\.\s*info\s*\.\s*vn", "Con chau he, chấm in phô, chấm vê en"),
    (r"(?i)git\s+kah\s+tơngai\s*,?\s*git\s+kis\s+sơnrài", "Ghit ca tơ ngai, ghit kis sơn rài"),
    (r"(?i)\b(?:k[oòóỏõọôồốổỗộ]n)\s*[- ]?\s*cau\s*[- ]?\s*he\b", "Con Chau He"),
    (r"(?i)\bkoncauhe\b", "Con Chau He"),
    (r"(?i)\b(?:k[oòóỏõọôồốổỗộ]n)\s*[- ]?\s*cau\b", "Con Chau"),
    (r"(?i)\bđộc\s+giả\b", "khán thính giả"),
]

def _transcribe_kho_segment(seg: str) -> str:
    s = seg
    for pat, rep in FIXED_KHOMAIN_RULES:
        s = re.sub(pat, rep, s)
    s = re.sub(r"Ñch", "Nhchx", s)
    s = re.sub(r"ñch", "nhchx", s)
    s = re.sub(r"Ñ", "Nh", s)
    s = re.sub(r"ñ", "nh", s)
    s = s.replace("Ƀ", "__B_HARD_U__").replace("ƀ", "__B_HARD_L__")
    s = re.sub(r"\bB", "V", s)
    s = re.sub(r"\bb", "v", s)
    s = s.replace("__B_HARD_U__", "B").replace("__B_HARD_L__", "b")
    s = re.sub(r"\bC(?!h|H)", "Ch", s)
    s = re.sub(r"\bc(?!h|H)", "ch", s)
    s = re.sub(r"\bK(?!h|H|')", "C", s)
    s = re.sub(r"\bk(?!h|H|')", "c", s)
    s = re.sub(r"\bG(?=[eêiEÊI])", "Gh", s)
    s = re.sub(r"\bg(?=[eêiEÊI])", "gh", s)
    return s

def apply_khomain_tts(text: str) -> str:
    if not text or not isinstance(text, str):
        return text
    out = re.sub(r"\[KHO\s*:\s*([^\]]+)\]", lambda m: _transcribe_kho_segment(m.group(1).strip()), text)
    for pat, rep in FIXED_KHOMAIN_RULES:
        out = re.sub(pat, rep, out)
    return out
