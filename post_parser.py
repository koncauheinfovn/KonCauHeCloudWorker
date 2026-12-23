import re

PLAYLIST_RULES = {
    "điều cha ông không thể ngờ tới": "Tiểu thuyết Điều Cha ông không thể ngờ tới",
    "truyện cổ": "Truyện cổ K'Ho (Yalyau)",
    "yalyau": "Truyện cổ K'Ho (Yalyau)",
    "thuyết minh": "Thuyết minh Văn hóa Tây Nguyên",
    "media-social": "Media-Social KONCAUHE.INFO.VN",
}

def _is_decorative(line: str) -> bool:
    s = line.strip()
    return (
        not s
        or set(s) <= set("=-_*~•| ")
        or re.match(r"^(\[.*\]|PHẦN\s*\d+.*|TIÊU ĐỀ.*:|MÔ TẢ.*:)$", s, re.I) is not None
    )

def parse_post_text(raw_text: str, fallback_title: str = "") -> dict:
    text = (raw_text or "").replace("\r\n", "\n")

    fb_split = re.split(
        r"(?im)^(?:=+\s*FACEBOOK\s+POST\s*=+|\[FACEBOOK[^\]]*\]|PHẦN\s*2\s*:\s*BÀI ĐĂNG FACEBOOK.*)$",
        text,
        maxsplit=1,
    )
    yt_raw = fb_split[0]
    fb_raw = fb_split[1] if len(fb_split) > 1 else ""

    yt_raw = re.sub(
        r"(?im)^(?:=+\s*YOUTUBE\s+POST\s*=+|\[YOUTUBE[^\]]*\]|PHẦN\s*1\s*:\s*BÀI ĐĂNG YOUTUBE.*)$",
        "",
        yt_raw,
    )

    yt_clean = []
    for ln in [x.strip() for x in yt_raw.split("\n")]:
        if ln and set(ln) <= set("=-_*~ "):
            continue
        if re.match(r"^(TIÊU ĐỀ YOUTUBE:|MÔ TẢ YOUTUBE:|⏱️\s*Thời lượng:)", ln, re.I):
            continue
        yt_clean.append(ln)

    yt_title, desc_start = "", 0
    for idx, ln in enumerate(yt_clean):
        if not _is_decorative(ln):
            yt_title = ln[:100]
            desc_start = idx + 1
            break

    if not yt_title:
        yt_title = (fallback_title or "KONCAUHE.INFO.VN AudioStory")[:100]

    yt_desc = "\n".join(yt_clean[desc_start:]).strip()
    haystack = (yt_title + " " + yt_desc + " " + fallback_title).lower()
    yt_playlist = next(
        (pl for kw, pl in PLAYLIST_RULES.items() if kw in haystack),
        "KONCAUHE.INFO.VN — AudioStory",
    )

    fb_clean = [
        x.strip()
        for x in fb_raw.split("\n")
        if not (x.strip() and set(x.strip()) <= set("=-_*~ "))
    ]
    fb_text = "\n".join(fb_clean).strip() or f"{yt_title}\n\n{yt_desc}"

    return {
        "yt_title": yt_title,
        "yt_description": yt_desc,
        "yt_playlist": yt_playlist,
        "fb_text": fb_text,
    }

def ensure_youtube_playlist(youtube, playlist_title: str, video_id: str):
    if not youtube or not playlist_title or not video_id:
        return None
    pl_id = None
    resp = youtube.playlists().list(part="snippet", mine=True, maxResults=50).execute()
    for item in resp.get("items", []):
        if item.get("snippet", {}).get("title", "").strip().lower() == playlist_title.strip().lower():
            pl_id = item["id"]
            break
    if not pl_id:
        created = youtube.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": playlist_title,
                    "description": f"Danh sách phát tự động — {playlist_title} | koncauhe.info.vn",
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        pl_id = created["id"]

    youtube.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": pl_id,
                "resourceId": {"kind": "youtube#video", "videoId": video_id},
            }
        },
    ).execute()
    return pl_id


# KCH_STRICT_7PART_ENFORCER_HOOK
try:
    from scripts.post_format_enforcer import enforce_post_content as _kch_enforce_post
except Exception:
    _kch_enforce_post = None


def kch_finalize_social_post(title, description, platform="youtube", prev_chapter="", next_chapter="", summary_hint=""):
    if _kch_enforce_post is not None:
        return _kch_enforce_post(
            title=title,
            description=description,
            platform=platform,
            prev_chapter=prev_chapter,
            next_chapter=next_chapter,
            summary_hint=summary_hint,
        )
    return title, description
