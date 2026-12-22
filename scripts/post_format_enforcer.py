# -*- coding: utf-8 -*-
"""KONCAUHE STUDIO — Standard 6-Part Post Enforcer (Facebook Post & YouTube Post)."""
from __future__ import annotations
import re
import unicodedata
from typing import List, Tuple

MOJIBAKE_RE = re.compile(r"(?:ðŸ|Ã[\x80-\xbf]|Â[\x80-\xbf]|â€|ï¸|\ufffd)")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B50\u2728\u2764]")
HASHTAG_RE = re.compile(r"#[^\s#]{2,}")

FORBIDDEN_REPLACEMENTS = [
    (re.compile(r"\bđộc giả\b", re.IGNORECASE), "quý khán thính giả"),
    (re.compile(r"\bđồng bào\b", re.IGNORECASE), "người bản địa"),
    (re.compile(r"\bdân tộc thiểu số\b", re.IGNORECASE), "người bản địa"),
]

DEFAULT_OPENING_HASHTAGS = ["#KonCauHe", "#AudioStory", "#VanHoaTayNguyen"]
DEFAULT_VIRAL_HASHTAGS = [
    "#KonCauHeInfoVN", "#SachNoiVanHoa", "#KHoTayNguyen",
    "#KeChuyenDaiNgan", "#DiSanVanHoa", "#PodcastVietNam", "#NgheSachMoiNgay",
]


def sanitize_utf8_emoji(text: str) -> str:
    if not text:
        return ""
    s = str(text)
    if MOJIBAKE_RE.search(s):
        try:
            repaired = s.encode("latin1").decode("utf-8")
            if not MOJIBAKE_RE.search(repaired):
                s = repaired
        except Exception:
            pass
    return unicodedata.normalize("NFC", s).strip()


def enforce_channel_vocabulary(text: str) -> str:
    s = sanitize_utf8_emoji(text)
    for pat, repl in FORBIDDEN_REPLACEMENTS:
        s = pat.sub(repl, s)
    return s


def _normalize_tags(tags: List[str], fallback: List[str], limit: int = 8) -> str:
    out, seen = [], set()
    for t in (tags or fallback):
        t = sanitize_utf8_emoji(t).replace(" ", "")
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + t
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
        if len(out) >= limit:
            break
    return " ".join(out)


def ensure_emoji_title(title: str, episode_label: str = "") -> str:
    t = enforce_channel_vocabulary(title)
    if episode_label:
        ep = sanitize_utf8_emoji(episode_label)
        if ep.lower() not in t.lower():
            t = f"{ep} | {t}"
    if not EMOJI_RE.search(t):
        t = f"📖✨ {t}"
    return t


def build_standard_post(
    platform: str,
    title: str,
    summary: str,
    cta: str = "",
    next_episode: str = "",
    opening_hashtags: List[str] | None = None,
    viral_hashtags: List[str] | None = None,
    episode_label: str = "",
) -> str:
    p = (platform or "facebook").strip().lower()
    open_tags = _normalize_tags(opening_hashtags or [], DEFAULT_OPENING_HASHTAGS, limit=5)
    viral_tags = _normalize_tags(viral_hashtags or [], DEFAULT_VIRAL_HASHTAGS, limit=10)
    clean_title = ensure_emoji_title(title, episode_label=episode_label)
    clean_summary = enforce_channel_vocabulary(summary)
    clean_cta = enforce_channel_vocabulary(
        cta or "👉 Quý khán thính giả hãy nhấn Đăng ký kênh, Thích, Chia sẻ và để lại cảm nhận bên dưới để cùng lan tỏa giá trị văn hóa cùng KONCAUHE.INFO.VN!"
    )
    clean_next = enforce_channel_vocabulary(
        next_episode or "⏭️ Đón nghe kỳ tiếp theo để tiếp tục hành trình khám phá những trang tư liệu quý giá!"
    )
    if not clean_summary:
        raise ValueError("Thieu noi dung tom tat gioi thieu.")
    core = (
        f"{open_tags}\n\n"
        f"{clean_title}\n\n"
        f"📌 Giới thiệu nội dung:\n{clean_summary}\n\n"
        f"💬 Lời mời gọi:\n{clean_cta}\n\n"
        f"🔔 Đón xem kỳ sau:\n{clean_next}\n\n"
        f"{viral_tags}"
    )
    body = f"{clean_title}\n\n{core}" if p in ("youtube", "yt") else core
    ok, errs = validate_post_structure(body, platform=p)
    if not ok:
        raise ValueError("Post khong dat chuan 6 phan: " + "; ".join(errs))
    return body


def validate_post_structure(text: str, platform: str = "facebook") -> Tuple[bool, List[str]]:
    errors: List[str] = []
    if not text or not text.strip():
        return False, ["Noi dung rong"]
    if MOJIBAKE_RE.search(text):
        errors.append("Phat hien loi font mojibake (UTF-8 hong)")
    for pat, repl in FORBIDDEN_REPLACEMENTS:
        if pat.search(text):
            errors.append(f"Chua tu cam '{pat.pattern}' -> '{repl}'")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    if len(blocks) < 6:
        errors.append(f"Thieu cau truc 6 phan ({len(blocks)}/6)")
    p = (platform or "facebook").strip().lower()
    open_block = blocks[1] if (p in ("youtube", "yt") and len(blocks) >= 2) else (blocks[0] if blocks else "")
    title_block = blocks[0] if p in ("youtube", "yt") else (blocks[1] if len(blocks) >= 2 else "")
    viral_block = blocks[-1] if blocks else ""
    if not HASHTAG_RE.search(open_block):
        errors.append("Thieu Hashtags mo dau")
    if not EMOJI_RE.search(title_block):
        errors.append("Tieu de chua co Emoji UTF-8 sach")
    if not HASHTAG_RE.search(viral_block):
        errors.append("Thieu Hashtags viral cuoi bai")
    if not any(k in text.lower() for k in ("kỳ", "tập", "tiếp theo")):
        errors.append("Thieu muc gioi thieu ky sau")
    return (len(errors) == 0), errors


if __name__ == "__main__":
    yt = build_standard_post("youtube", "Điều Cha Ông Không Thể Ngờ Tới (Phần I) — Lời ngỏ", "Tóm tắt mở đầu tác phẩm.", episode_label="Kỳ 1")
    fb = build_standard_post("facebook", "Điều Cha Ông Không Thể Ngờ Tới (Phần I) — Lời ngỏ", "Tóm tắt mở đầu tác phẩm.", episode_label="Kỳ 1")
    assert validate_post_structure(yt, "youtube")[0]
    assert validate_post_structure(fb, "facebook")[0]
    print("SELF_TEST_OK")
