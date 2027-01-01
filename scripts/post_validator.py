#!/usr/bin/env python3
"""KONCAUHE Mandatory 7-Part Social Post Validator (Recovery V2)."""
from __future__ import annotations
import re
from typing import Any

FIXED_BLESSING = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

FORBIDDEN_TERMS = (
    "độc giả",
    "dân tộc thiểu số",
    "dân tộc ít người",
    "người dân tộc",
    "đồng bào",
)

FORBIDDEN_TECH_LEAKS = (
    "ffmpeg",
    "lufs",
    "github actions",
    "render_now_",
    "schema_version",
    "clean_voice",
    "hashtag đề xuất:",
)

FORBIDDEN_AUTHOR_TOKENS = (
    "gioan k' minh",
    "gioan k’ minh",
    "c.ss.r",
    "tác giả:",
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def validate_post_7_parts(
    post_text: str,
    *,
    platform: str = "youtube",
    expected_ky: int | None = None,
    book_title: str = "",
    require_next_ky: bool = True,
) -> tuple[bool, list[str]]:
    """Validate all 7 mandatory KONCAUHE AudioStory post parts."""
    errors: list[str] = []
    raw = (post_text or "").strip()
    if not raw:
        return False, [f"[{platform}] Post rỗng hoàn toàn."]

    if "ðŸ" in raw or "Ã" in raw:
        errors.append(f"[{platform}] Phát hiện lỗi mã hóa UTF-8 (mojibake).")

    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 6:
        errors.append(f"[{platform}] Bài đăng bị rút gọn ({len(lines)} dòng), không đủ cấu trúc 7 phần.")

    # 1. TIÊU ĐỀ
    title_line = lines[0] if lines else ""
    if not title_line or len(title_line) > 120:
        errors.append(f"[{platform}] Phần 1 (Tiêu đề) trống hoặc quá dài ({len(title_line)} ký tự).")
    if expected_ky is not None:
        ky_pat = rf"(?:kỳ\s*0?{expected_ky}\b|\b0?{expected_ky}\.)"
        if not re.search(ky_pat, title_line, flags=re.I):
            errors.append(f"[{platform}] Phần 1 (Tiêu đề) thiếu hoặc sai số Kỳ {expected_ky}: '{title_line}'.")
        if re.search(rf"kỳ\s*0?{expected_ky}\s*[:\-|]\s*kỳ\s*0?{expected_ky}", title_line, flags=re.I):
            errors.append(f"[{platform}] Phần 1 (Tiêu đề) bị lặp tiền tố Kỳ {expected_ky}.")

    lower_full = raw.lower()
    for tok in FORBIDDEN_AUTHOR_TOKENS:
        if tok in lower_full:
            errors.append(f"[{platform}] Phát hiện thông tin tác giả bị cấm trong AudioStory: '{tok}'.")
    for tok in FORBIDDEN_TERMS:
        if tok in lower_full:
            errors.append(f"[{platform}] Phát hiện từ cấm cộng đồng: '{tok}'.")
    if re.search(r"\bthầy\b", lower_full):
        errors.append(f"[{platform}] Phát hiện từ cấm xưng hô: 'thầy'.")
    for tok in FORBIDDEN_TECH_LEAKS:
        if tok in lower_full:
            errors.append(f"[{platform}] Phát hiện thông số kỹ thuật / nhãn thừa bị cấm: '{tok}'.")
    if "sản xuất bởi koncauhe.info.vn." in lower_full and len(raw) < 350:
        errors.append(f"[{platform}] Phát hiện bài đăng fallback 2 dòng bị cấm.")

    # 2 & 3. NỘI DUNG DẪN NHẬP + THÔNG TIN TÁC PHẨM
    body_without_title = "\n".join(lines[1:])
    if len(body_without_title) < 280:
        errors.append(f"[{platform}] Phần 2-3 (Nội dung & Dẫn nhập) quá ngắn ({len(body_without_title)} ký tự, yêu cầu >= 280).")
    if book_title:
        short_book = book_title.split("(")[0].strip().lower()
        if short_book and short_book not in lower_full:
            errors.append(f"[{platform}] Phần 3 (Thông tin tác phẩm) thiếu tên tác phẩm '{book_title}'.")

    # 4. GIỚI THIỆU KỲ KẾ TIẾP
    if require_next_ky and expected_ky is not None:
        next_ky = expected_ky + 1
        if not re.search(rf"(?:(?:đón\s*(?:nghe|chờ|xem)|kỳ\s*tới|kỳ\s*kế\s*tiếp|kỳ\s*tiếp\s*theo).*?kỳ\s*0?{next_ky}\b|kỳ\s*0?{next_ky}\s*[:\-—–])", raw, flags=re.I | re.S):
            errors.append(f"[{platform}] Phần 4 thiếu lời giới thiệu Kỳ kế tiếp (Kỳ {next_ky}).")

    # 5. CTA & HỆ THỐNG KÊNH PHÁT CHÍNH THỨC
    if "koncauhe.info.vn" not in lower_full:
        errors.append(f"[{platform}] Phần 5 thiếu Website chính thức koncauhe.info.vn.")
    if "koncauhechannel" not in lower_full and "youtube" not in lower_full:
        errors.append(f"[{platform}] Phần 5 thiếu thông tin kênh YouTube chính thức.")
    if "kon cau he" not in lower_full or "dà dờng" not in lower_full:
        errors.append(f"[{platform}] Phần 5 thiếu đủ 2 Fanpage Facebook (Kon Cau He & DÀ DỜNG).")

    # 6. CÂU CHÚC CỐ ĐỊNH
    if _norm(FIXED_BLESSING).lower() not in _norm(raw).lower():
        errors.append(f"[{platform}] Phần 6 thiếu hoặc sai nguyên văn câu chúc cố định KONCAUHE.")

    # 7. HASHTAGS (Việt + Quốc tế)
    tags = re.findall(r"#[A-Za-z0-9_À-ỹà-ỹ]+", raw)
    if len(tags) < 6:
        errors.append(f"[{platform}] Phần 7 thiếu bộ Hashtag đầy đủ (chỉ có {len(tags)}, yêu cầu >= 6).")

    return (len(errors) == 0), errors


def validate_job_posts(job: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate both YouTube and Facebook posts inside a job JSON."""
    sp = job.get("social_posts") or {}
    expected_ky = job.get("ky") or job.get("episode_number")
    if expected_ky is not None:
        try:
            expected_ky = int(expected_ky)
        except Exception:
            expected_ky = None
    book_title = str(job.get("book_title") or job.get("series_title") or "").strip()
    is_series = bool(job.get("is_series", True))

    yt_post = str(sp.get("youtube_post") or sp.get("youtube_description") or "").strip()
    fb_post = str(sp.get("facebook_post") or sp.get("facebook_description") or "").strip()

    all_errors: list[str] = []
    ok_yt, err_yt = validate_post_7_parts(
        yt_post, platform="youtube", expected_ky=expected_ky, book_title=book_title, require_next_ky=is_series
    )
    ok_fb, err_fb = validate_post_7_parts(
        fb_post, platform="facebook", expected_ky=expected_ky, book_title=book_title, require_next_ky=is_series
    )
    all_errors.extend(err_yt)
    all_errors.extend(err_fb)
    return (ok_yt and ok_fb), all_errors
