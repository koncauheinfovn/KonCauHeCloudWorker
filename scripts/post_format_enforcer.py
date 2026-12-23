#!/usr/bin/env python3
"""KONCAUHE Strict 7-Part Post Format Enforcer (YouTube 16:9 & Facebook 9:16)."""
import re

BLESSING_LINE = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — "
    "Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

OFFICIAL_CHANNELS_BLOCK = (
    "🌐 Hệ thống kênh phát chính thức của KONCAUHE:\n"
    "• Website: https://koncauhe.info.vn\n"
    "• YouTube chính & YouTube Giữa Đại Ngàn: @koncauhechannel\n"
    "• Fanpage Facebook: Kon Cau He & DÀ DỜNG"
)

YT_HASHTAGS = (
    "#KonCauHe #VanHoaTayNguyen #NguoiKHo #SachNoiHay #SachNoiVanHoa "
    "#GiuGinBanSac #VanHoaVietNam #DaiNganTayNguyen #KeChuyenDemKhuya #AudioBookVN\n"
    "#IndigenousCulture #CentralHighlandsVietnam #KHoHeritage #VietnameseStorytelling "
    "#AudiobookSeries #CulturalHeritage #WorldCultures #Storytelling"
)

FB_HASHTAGS = (
    "#KonCauHe #DaDong #VanHoaKHo #TayNguyen #SachNoi #AudioStory "
    "#VanHoaBanDia #KyUcChaOng #VanHoaVietNam #KeChuyenVanHoa\n"
    "#IndigenousHeritage #CentralHighlands #VietnamCulture #Storytelling "
    "#AudioStorytelling #CulturalPreservation #WorldHeritage"
)

FORBIDDEN_REPLACEMENTS = [
    (re.compile(r"\b(dân tộc thiểu số|dân tộc ít người|người dân tộc)\b", re.IGNORECASE), "người bản địa"),
    (re.compile(r"\bđồng bào\b", re.IGNORECASE), "người bản xứ"),
    (re.compile(r"\bđộc giả\b", re.IGNORECASE), "quý khán thính giả"),
    (re.compile(r"\bthầy\b", re.IGNORECASE), "tác giả"),
]


def sanitize_forbidden(text: str) -> str:
    cleaned = text or ""
    for pattern, repl in FORBIDDEN_REPLACEMENTS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = re.sub(r"(?i)^\s*hashtag\s*đề\s*xuất\s*:\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"(?i)^\s*tiêu\s*đề\s*:\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"https?://(www\.)?google\.com/url\?[^\s]+", "https://koncauhe.info.vn", cleaned)
    return cleaned.strip()


def clean_youtube_title(raw_title: str, max_len: int = 98) -> str:
    title = sanitize_forbidden(raw_title or "")
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"\s*[\|\-—:]+\s*(KONCAUHE)?\s*$", "", title, flags=re.IGNORECASE).strip()
    if len(title) <= max_len:
        return title
    cut = title[:max_len].rsplit(" ", 1)[0].rstrip(" |—-:,;(")
    if "(" in cut and ")" not in cut:
        cut = cut.rsplit("(", 1)[0].rstrip(" |—-:,;")
    return cut


def is_complete_post(body: str) -> bool:
    if not body or len(body.strip()) < 400:
        return False
    checks = [
        "koncauhe.info.vn" in body.lower(),
        "@koncauhechannel" in body.lower(),
        "git kah tơngai" in body.lower(),
        "#" in body,
    ]
    return all(checks)


def enforce_post_content(
    title: str,
    description: str,
    platform: str = "youtube",
    prev_chapter: str = "",
    next_chapter: str = "",
    summary_hint: str = "",
) -> tuple:
    safe_title = clean_youtube_title(title, max_len=98 if platform == "youtube" else 140)
    body = sanitize_forbidden(description or "")

    if is_complete_post(body):
        return safe_title, body

    intro_extra = sanitize_forbidden(summary_hint) if summary_hint else (
        "Mời quý khán thính giả cùng lắng nghe trọn vẹn nội dung kỳ phát sóng lần này để cảm nhận "
        "chiều sâu văn hóa, ký ức cha ông và những giá trị tinh thần bền bỉ của người bản địa Tây Nguyên."
    )
    prev_line = f"Tiếp nối mạch nội dung từ kỳ trước ({sanitize_forbidden(prev_chapter)}), " if prev_chapter else ""
    next_line = (
        f"⏭️ Đón nghe kỳ tiếp theo: **{sanitize_forbidden(next_chapter)}** để tiếp tục hành trình khám phá."
        if next_chapter
        else "⏭️ Quý khán thính giả hãy đón chờ kỳ phát sóng tiếp theo trong chuỗi chương trình của KONCAUHE."
    )

    if platform.lower() == "facebook":
        rebuilt = (
            f"{safe_title}\n\n"
            f"{prev_line}{intro_extra}\n\n"
            f"✨ {next_line}\n\n"
            "💬 Quý khán thính giả ấn tượng nhất với chi tiết nào trong kỳ này? Hãy bình luận cảm nhận bên dưới, "
            "nhấn Thích, Chia sẻ và Theo dõi Fanpage để đồng hành cùng các số phát sóng mới nhất!\n\n"
            f"{OFFICIAL_CHANNELS_BLOCK}\n\n"
            f"{BLESSING_LINE}\n\n"
            f"{FB_HASHTAGS}"
        )
    else:
        rebuilt = (
            f"{safe_title}\n\n"
            f"{prev_line}{intro_extra}\n\n"
            f"{next_line}\n\n"
            "💬 Mời quý khán thính giả để lại bình luận chia sẻ cảm nhận, nhấn Thích (Like), Chia sẻ (Share) "
            "và Đăng ký kênh (Subscribe) kèm chuông thông báo để không bỏ lỡ những kỳ tiếp theo.\n\n"
            f"{OFFICIAL_CHANNELS_BLOCK}\n\n"
            f"{BLESSING_LINE}\n\n"
            f"{YT_HASHTAGS}"
        )

    return safe_title, sanitize_forbidden(rebuilt)
