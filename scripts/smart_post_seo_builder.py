# -*- coding: utf-8 -*-
"""KONCAUHE Smart Post, Official Channels, YouTube Shorts 16:9 Link & SEO Builder."""
import re

BLESSING_OUTRO = (
    "🙏 Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — "
    "Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

OFFICIAL_CHANNELS_BLOCK = (
    "🌐 Các kênh phát hành chính thức của KONCAUHE:\n"
    "• Website: https://koncauhe.info.vn\n"
    "• YouTube: Kon Cau He & Giữa Đại Ngàn (@koncauhechannel)\n"
    "• Facebook: Kon Cau He & DÀ DỜNG"
)

VN_SEO_TAGS = [
    "#KonCauHe", "#VanHoaTayNguyen", "#KHo", "#AudioStory",
    "#TruyenKeAmThanh", "#GiuaDaiNgan", "#DaDong", "#DiSanVanHoa",
]

INTL_SEO_TAGS = [
    "#VietnameseCulture", "#CentralHighlands", "#IndigenousHeritage",
    "#AudioStorytelling", "#CulturalPreservation", "#SacredTraditions",
]

SHORTS_SEO_TAGS = ["#Shorts", "#YouTubeShorts"]

FORBIDDEN_PATTERNS = [
    (re.compile(r"\bđộc giả\b", re.IGNORECASE), "khán thính giả"),
    (re.compile(r"\(video dài 16:9\)", re.IGNORECASE), ""),
]


def _clean_text(text: str) -> str:
    s = (text or "").strip()
    for pat, repl in FORBIDDEN_PATTERNS:
        s = pat.sub(repl, s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _merge_hashtags(desc: str, is_shorts: bool = False, extra_tags=None) -> str:
    existing = re.findall(r"#[0-9A-Za-zÀ-ỹ_]+", desc)
    seen = {t.lower() for t in existing}
    wanted = []
    if is_shorts:
        wanted.extend(SHORTS_SEO_TAGS)
    wanted.extend(VN_SEO_TAGS)
    wanted.extend(INTL_SEO_TAGS)
    if extra_tags:
        wanted.extend(extra_tags)
    additions = []
    for tag in wanted:
        t = tag if tag.startswith("#") else f"#{tag}"
        if t.lower() not in seen:
            seen.add(t.lower())
            additions.append(t)
    if not additions:
        return desc
    return desc.rstrip() + "\n\n" + " ".join(additions)


def enhance_clean_post(
    title: str,
    desc: str,
    platform: str = "youtube",
    full_yt_url: str = "",
    playlist_url: str = "",
    published_links: dict = None,
    extra_tags=None,
    **kwargs,
):
    clean_title = _clean_text(title)
    clean_desc = _clean_text(desc)
    plat = (platform or "youtube").lower()
    is_shorts = "short" in plat

    # 1. Với YouTube Shorts: đảm bảo link video dài chính thức nổi bật ngay đầu mô tả
    if is_shorts and full_yt_url:
        if full_yt_url not in clean_desc:
            header_lines = [
                f"🎬 Xem trọn bộ bản đầy đủ chính thức tại đây: {full_yt_url}",
            ]
            if playlist_url and playlist_url not in full_yt_url and playlist_url not in clean_desc:
                header_lines.append(f"📚 Danh sách phát trọn bộ: {playlist_url}")
            clean_desc = "\n".join(header_lines) + "\n\n" + clean_desc

    # 2. Đảm bảo khối giới thiệu các trang chính thức đã đăng
    has_channels = ("koncauhe.info.vn" in clean_desc.lower()) and (
        "giữa đại ngàn" in clean_desc.lower() or "koncauhechannel" in clean_desc.lower()
    )
    if not has_channels:
        ch_lines = [OFFICIAL_CHANNELS_BLOCK]
        if isinstance(published_links, dict):
            for label, url in published_links.items():
                if url and url not in clean_desc:
                    ch_lines.append(f"• {label}: {url}")
        clean_desc = clean_desc.rstrip() + "\n\n" + "\n".join(ch_lines)

    # 3. Đảm bảo câu chúc lành cố định xuất hiện 1 lần chuẩn xác
    if "git kah tơngai" not in clean_desc.lower():
        clean_desc = clean_desc.rstrip() + "\n\n" + BLESSING_OUTRO

    # 4. Bổ sung Hashtags & SEO chuẩn VN + Quốc tế
    clean_desc = _merge_hashtags(clean_desc, is_shorts=is_shorts, extra_tags=extra_tags)

    # Giới hạn tiêu đề chuẩn YouTube SEO (<= 98 ký tự)
    if is_shorts and "#shorts" not in clean_title.lower():
        clean_title = (clean_title[:89].rstrip() + " #Shorts").strip()
    elif len(clean_title) > 98:
        clean_title = clean_title[:95].rstrip() + "..."

    return clean_title, clean_desc


def build_shorts_pinned_comment(full_video_url: str, title: str = "", channel_name: str = "Kon Cau He") -> str:
    if not full_video_url:
        return ""
    head = f"🎬 Mời quý khán thính giả xem bản đầy đủ chính thức trên kênh {channel_name}:"
    if title:
        clean_t = re.sub(r"\s*#Shorts\b", "", title, flags=re.IGNORECASE).strip()
        head = f"🎬 Mời quý khán thính giả xem bản đầy đủ chính thức của «{clean_t}»:"
    return (
        f"{head}\n👉 {full_video_url}\n\n"
        "🌐 Website: https://koncauhe.info.vn | Facebook: Kon Cau He & DÀ DỜNG"
    )


def post_shorts_full_link_comment(yt_service, short_video_id: str, full_video_url: str, title: str = "", channel_name: str = "Kon Cau He") -> bool:
    if not yt_service or not short_video_id or not full_video_url:
        return False
    text = build_shorts_pinned_comment(full_video_url, title=title, channel_name=channel_name)
    if not text:
        return False
    try:
        yt_service.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": short_video_id,
                    "topLevelComment": {"snippet": {"textOriginal": text}},
                }
            },
        ).execute()
        return True
    except Exception:
        return False
