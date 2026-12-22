#!/usr/bin/env python3
"""
KONCAUHE Mandatory K'Ho TTS Preprocessor (khomain / khomain-m / SIL / hytrong / quocte)
- Lop 1 (Hien thi): Giu nguyen chu viet K'Ho chuan SIL goc.
- Lop 2 (Audio TTS): Chuan hoa OCR, loc so trang, doi tu cam/xung ho, va chuyen phien am K'Ho
  sang am doc chuan khomain cho giong mien Bac (Ha Noi) ma KHONG lam hong tu tieng Viet.
"""
import re
import unicodedata

# 1. Tu cam & quy tac xung ho bat buoc trong Audio
FORBIDDEN_AUDIO_MAP = [
    (r"\bđộc\s+giả\b", "khán thính giả"),
    (r"\bdân\s+tộc\s+thiểu\s+số\b", "người bản địa"),
    (r"\bdân\s+tộc\s+ít\s+người\b", "người bản địa"),
    (r"\bngười\s+dân\s+tộc\b", "người bản địa"),
    (r"\bđồng\s+bào\b", "cộng đồng"),
]

# 2. Tu dien phien am khomain/SIL uu tien cao (khop cum dai truoc, cum ngan sau)
EXACT_KHOMAIN_MAP = [
    (r"koncauhe\.info\.vn", "Con Chau He, chấm in phô, chấm vê en"),
    (r"Git\s+kah\s+tơngai\s*,\s*git\s+kis\s+sơnrài", "Ghit ca tơ ngai, ghit kis sơn rài"),
    (r"Git\s+kah\s+tơngai", "Ghit ca tơ ngai"),
    (r"git\s+kis\s+sơnrài", "ghit kis sơn rài"),
    (r"Kòn\s+Cau\s+He", "Còn Chau He"),
    (r"Kòn\s+Cau", "Còn Chau"),
    (r"Kon\s+Cau", "Còn Chau"),
    (r"K['’]\s*Kồng\s+Dam\s+Jăk", "Cơ Cồng Đam Giắc"),
    (r"K['’]\s*Kồng", "Cơ Cồng"),
    (r"K['’]\s*Sồng", "Cơ Sồng"),
    (r"K['’]\s*Ho\b", "Cơ Ho"),
    (r"K['’]\s*Minh\b", "Cơ Minh"),
    (r"Dăm\s+Bò", "Đăm Vò"),
    (r"Dam\s+Bò", "Đăm Vò"),
    (r"Dam\s+Jăk", "Đam Giắc"),
    (r"Jơnau\s+Yau", "Giơ-nau Yau"),
    (r"Sre\b", "Sơ-re"),
    (r"\bEmmanuel\b", "Em-ma-nu-en"),
    (r"\bKitô\b", "Ki-tô"),
    (r"\bGiêsu\b", "Giê-su"),
]

# Dau hieu nhan dien 1 tu don la tieng K'Ho SIL (khong trung tu tieng Viet thuong)
KOHO_TOKEN_RE = re.compile(
    r"(?:[ƀɃñÑŏŎĕĔĭĬŭŬjJwW]"
    r"|^(?:bl|br|cr|dr|gl|gr|jr|kl|kr|mb|mh|mp|mr|nd|nđ|nr|ñc|ñh|pl|pr|sr|mbl|mpr|ndr|ngk|ngg|ñch|ñjr)"
    r"|[aăâeêioôơuưy]\u0306)",
    re.IGNORECASE,
)

def ascii_slug(title: str, maxlen: int = 44) -> str:
    s = (title or "KONCAUHE_Book").replace("Đ", "D").replace("đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_")
    return s[:maxlen] or "active_book"

def _convert_koho_token_khomain(token: str) -> str:
    """Chuyen 1 tu tieng K'Ho SIL sang phien am chuan khomain cho TTS mien Bac."""
    t = unicodedata.normalize("NFC", token)
    # 1. Am ba (7 am)
    t = re.sub(r"ñch", "nhchx", t, flags=re.I)
    t = re.sub(r"ñjr", "nhgiơr", t, flags=re.I)
    t = re.sub(r"mbl", "mvl", t, flags=re.I)
    t = re.sub(r"ndr", "nđr", t, flags=re.I)
    t = re.sub(r"ngk", "ngc", t, flags=re.I)
    # 2. Am hai & phu am dac biet K'Ho
    # Giu nguyen ƀ/Ƀ -> b/B (dung ky tu tam tranh xung dot voi B->V)
    t = t.replace("Ƀ", "\x01").replace("ƀ", "\x02")
    # B -> V
    t = t.replace("B", "V").replace("b", "v")
    # Phuc hoi ƀ -> b
    t = t.replace("\x01", "B").replace("\x02", "b")
    # Ñ -> Nh
    t = t.replace("Ñ", "Nh").replace("ñ", "nh")
    # C (khong phai ch) -> Ch
    t = re.sub(r"C(?![hH])", "Ch", t)
    t = re.sub(r"c(?![hH])", "ch", t)
    # K (khong phai kh) -> C (truoc a, o, u, ơ, ư, l, r)
    t = re.sub(r"K(?![hHeEêÊiI])", "C", t)
    t = re.sub(r"k(?![hHeEêÊiI])", "c", t)
    # J -> Gi
    t = re.sub(r"J", "Gi", t)
    t = re.sub(r"j", "gi", t)
    # g truoc e/ê/i -> gh
    t = re.sub(r"G(?=[eêiEÊI])", "Gh", t)
    t = re.sub(r"g(?=[eêiEÊI])", "gh", t)
    # Sr -> Sơ-r (giu ro am s + r)
    t = re.sub(r"^Sr", "Sơ-r", t)
    t = re.sub(r"^sr", "sơ-r", t)
    # Chuan hoa dau Kle bo (ngan ngat) thanh ky tu de doc hon cho TTS Viet
    t = t.replace("ŏ", "o").replace("Ŏ", "O").replace("ĕ", "e").replace("Ĕ", "E")
    t = t.replace("ĭ", "i").replace("Ĭ", "I").replace("ŭ", "u").replace("Ŭ", "U")
    t = t.replace("\u0306", "")
    return t

def _convert_koho_phrase(phrase: str) -> str:
    return re.sub(r"[A-Za-zÀ-ỹƀɃñÑŏŎĕĔĭĬŭŬ\u0306]+", lambda m: _convert_koho_token_khomain(m.group(0)), phrase)

def clean_ocr_noise(text: str) -> str:
    """Loc so trang PDF, ky tu vo OCR, dau ngoac kep hong, chu so La Ma."""
    s = unicodedata.normalize("NFC", text or "")
    # Xoa dong chi chua so trang hoac "Trang 17"
    s = re.sub(r"(?m)^\s*(?:Trang|Tr\.|Page)?\s*[\-–—]?\s*\d{1,4}\s*[\-–—]?\s*$", "", s)
    # Xoa so trang dinh vao cuoi cau (vd: "...khong chi la 17.")
    s = re.sub(r"([a-zA-ZÀ-ỹ])\s+\d{1,3}\s*([\.\!\?])", r"\1\2", s)
    # Chuan hoa ngoac kep & gach noi
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    # Chuyen chu so La Ma sau Phan/Chuong/Tap
    roman_map = [("V", "Năm"), ("IV", "Bốn"), ("III", "Ba"), ("II", "Hai"), ("I", "Một")]
    for r_num, vn_num in roman_map:
        s = re.sub(rf"\b(Phần|Chương|Tập)\s+{r_num}\b", rf"\1 {vn_num}", s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def preprocess_koho_tts(text: str) -> str:
    """Bo loc tien xu ly TTS tieng K'Ho bat buoc cho moi luong AudioStory/Yalyau/ThuyetMinh."""
    s = clean_ocr_noise(text)
    # 1. Xu ly tu cam & xung ho
    for pat, rep in FORBIDDEN_AUDIO_MAP:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    # 2. Xu ly cum tu gan the [KHO: ...] tu buoc OCR
    s = re.sub(r"\[KHO:\s*([^\]]+)\]", lambda m: _convert_koho_phrase(m.group(1)), s, flags=re.IGNORECASE)
    # 3. Tu dien phien am khomain uu tien cao
    for pat, rep in EXACT_KHOMAIN_MAP:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    # 4. Tien to K' truoc ten rieng K'Ho bat ky -> Co ...
    s = re.sub(r"\bK['’]\s*([A-ZÀ-Ỹ][A-Za-zÀ-ỹƀɃñÑŏŎĕĔĭĬŭŬ]*)", lambda m: "Cơ " + m.group(1), s)
    # 5. Chuyen tu don mang dau hieu dac trung K'Ho SIL (tranh dung tu tieng Viet)
    def _maybe_koho(m):
        tok = m.group(0)
        if KOHO_TOKEN_RE.search(tok):
            return _convert_koho_token_khomain(tok)
        return tok
    s = re.sub(r"\b[A-Za-zÀ-ỹƀɃñÑŏŎĕĔĭĬŭŬ\u0306]+\b", _maybe_koho, s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

if __name__ == "__main__":
    tests = [
        "Phần I: K' Kồng Dam Jăk và K' Sồng của bộ tộc Kòn Cau gặp Dăm Bò. Kính chào độc giả.\n17\nkoncauhe.info.vn",
        "Người dân tộc ở [KHO: ƀòn yồ, ñchờ, Bơ̆ dà, Kòn cau] hát bài Jơnau Yau.",
        "Git kah tơngai, git kis sơnrài — Yàng ban bình an cho buôn làng K'Ho.",
    ]
    for i, t in enumerate(tests, 1):
        print(f"[TEST {i}] => {preprocess_koho_tts(t)}")
