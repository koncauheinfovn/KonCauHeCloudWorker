#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import os
import re
import json
from pathlib import Path
import requests

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

BASE_DIR = Path(__file__).resolve().parent
GRAPH_BASE = "https://graph.facebook.com/v21.0"

PRIORITY_YT_IDS = ["DD1ct4doQPw", "o4NQGNWcZ6I"]
PRIORITY_FB_VIDEOS = {
    "1316484128206807": ["1216235124196972"],
    "1206117449254754": ["1593130282575929"],
}

STRIP_EP_PREFIX_IDS = {
    # Kênh 1 - Karaoke bị gắn nhầm Kỳ XX |
    "R1EnoKgatic", "8dojZYeaG5o", "qCpIoagjuH8", "n7JMzra3-Pk",
    # Kênh 2 - Karaoke bị gắn nhầm Kỳ XX |
    "fpJw4xQGFjQ", "amD4vAj7RiM", "YmhXdp3AKwY", "OSMDai3RH20",
    "xFBz_nEyhNQ", "VOgS6F-sQwU", "m7aJ2jeJJ5c", "fcNtVa8AH5o", "pdcZnUltRuo",
    # Video Chương 49 Sách Sáng thế bị gắn nhầm Kỳ XX |
    "O1fBf_ONaFg",
}

FORCE_EP_NUM_MAP = {
    "kmrBmgcDjSw": 9,
}

IGNORE_PLAYLIST_RE = re.compile(r"(Karaoke|Font|Hướng\s*dẫn)", re.IGNORECASE)
BOOK_PLAYLIST_RE = re.compile(r"(Điều\s*Cha\s*Ông|Tiểu\s*Thuyết)", re.IGNORECASE)
MAIN_BOOK_PLAYLIST_RE = re.compile(r"Điều\s*Cha\s*Ông\s*Không\s*Thể\s*Ngờ\s*Tới", re.IGNORECASE)
DUP_BOOK_PLAYLIST_RE = re.compile(
    r"(Điều\s*Cha\s*Ông|Đấng\s*Emmanuel|Đấng\s*từ\s*trời|Kỳ\s*0*27\b|(?:^|\b)KCH[\s_]+\d{8}.*BOOK|BOOK\s*0*1\b)",
    re.IGNORECASE,
)
KY27_RE = re.compile(r"(?:^|[\s\|\-–—:(\[])(?:Kỳ|Ky|KY|Tập|Tap)\s*0*27\b", re.IGNORECASE)
TITLE_EP_PREFIX_RE = re.compile(r"^Kỳ\s+\d+\s*\|\s*", re.IGNORECASE)

AUTHOR_CHECK_RE = re.compile(
    r"(Gioan\s+K['’']?\s*Minh|C\.Ss\.R\.?|Linh\s+mục\s+Gioan|Lm\.?\s*Gioan|Tác\s*giả|tác\s*giả|của\s+Gioan)",
    re.IGNORECASE,
)

FORBIDDEN_REPLACEMENTS = [
    (re.compile(r"\bđộc\s+giả\b", re.IGNORECASE), "quý vị"),
    (re.compile(r"\bdân\s+tộc\s+thiểu\s+số\b", re.IGNORECASE), "cộng đồng người K'Ho"),
    (re.compile(r"\bdân\s+tộc\s+ít\s+người\b", re.IGNORECASE), "cộng đồng người K'Ho"),
    (re.compile(r"\bngười\s+dân\s+tộc\b", re.IGNORECASE), "cộng đồng người K'Ho"),
    (re.compile(r"\bđồng\s+bào\b", re.IGNORECASE), "cộng đồng người K'Ho"),
]

EPISODE_RE = re.compile(r"(?:^|[\s\|\-–—:(\[])(?:Kỳ|Ky|KY|Tập|Tap)\s*0*(\d{1,3})\b", re.IGNORECASE)
TITLE_KY_ONLY_RE = re.compile(r"(?:^|[\s\|\-–—:(\[])Kỳ\s*0*(\d{1,3})\b", re.IGNORECASE)
EPISODE_STRIP_RE = re.compile(
    r"(?:[\|\-–—:,]\s*)?(?:Kỳ|Ky|KY|Tập|Tap)\s*0*\d{1,3}\s*(?:[\|\-–—:,]\s*)?",
    re.IGNORECASE,
)

DEAD_TITLES = {"deleted video", "private video"}


def _creds_from_json_str(raw: str):
    if not raw or not raw.strip():
        return None
    try:
        info = json.loads(raw)
        creds = Credentials.from_authorized_user_info(info)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        return creds
    except Exception as e:
        print(f"  [WARN] Token JSON parse/refresh error: {e}")
        return None


def _creds_from_file(path: Path):
    if not path.exists():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(path))
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            try:
                path.write_text(creds.to_json(), encoding="utf-8")
            except Exception:
                pass
        return creds
    except Exception as e:
        print(f"  [WARN] Token file {path.name} error: {e}")
        return None


def load_youtube_channels():
    candidates = []
    for label, env_key in (
        ("YT_CH1_ENV", "YOUTUBE_TOKEN_JSON"),
        ("YT_CH2_ENV", "YOUTUBE_TOKEN_2_JSON"),
    ):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            c = _creds_from_json_str(raw)
            if c:
                candidates.append((label, c))
    for fn in ("token_youtube.json", "token_youtube_playlist.json"):
        c = _creds_from_file(BASE_DIR / fn)
        if c:
            candidates.append((fn, c))

    seen_ids = set()
    channels = []
    for src, creds in candidates:
        try:
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            res = yt.channels().list(part="id,snippet,contentDetails", mine=True).execute()
            items = res.get("items", [])
            if not items:
                continue
            ch = items[0]
            cid = ch["id"]
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
            uploads_id = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
            channels.append({
                "service": yt,
                "channel_id": cid,
                "name": ch.get("snippet", {}).get("title", cid),
                "source": src,
                "uploads_id": uploads_id,
            })
            print(f"[YT-INIT] Loaded channel '{ch.get('snippet', {}).get('title', cid)}' ({cid}) from {src}")
        except Exception as e:
            print(f"[WARN] YouTube init ({src}) error: {e}")
    return channels


def strip_author_info(text: str) -> str:
    if not text:
        return text
    cleaned_lines = []
    for line in text.splitlines():
        if re.search(r"^\s*[-•*]?\s*(?:Tác\s*giả|Biên\s*soạn|Nguồn\s*tác\s*giả)\s*[:\-–—]", line, re.IGNORECASE):
            continue
        if re.search(r"^\s*[-•*]?\s*(?:Linh\s+mục\s+Gioan|Lm\.?\s*Gioan|Gioan\s+K['’']?\s*Minh)", line, re.IGNORECASE):
            if len(line.strip()) < 120:
                continue
        new_line = line
        new_line = re.sub(r"(?:của\s+)?(?:Linh\s+mục|Lm\.?)\s+Gioan\s+K['’']?\s*Minh(?:\s*,\s*C\.Ss\.R\.?)?", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"Gioan\s+K['’']?\s*Minh(?:\s*,\s*C\.Ss\.R\.?)?", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"\bC\.Ss\.R\.?\b", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"(?:Linh\s+mục|Lm\.?)\s+Gioan\b", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"Tác\s*giả\s*[:\-–—]?\s*[^\n\|,;.]*", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"\btác\s+giả\b[^\n\|,;.]*", "", new_line, flags=re.IGNORECASE)
        new_line = re.sub(r"\bcủa\s+Gioan\b[^\n\|,;.]*", "", new_line, flags=re.IGNORECASE)
        for pat, rep in FORBIDDEN_REPLACEMENTS:
            new_line = pat.sub(rep, new_line)
        new_line = re.sub(r"[ \t]{2,}", " ", new_line)
        new_line = re.sub(r"\s+([,.;:!?])", r"\1", new_line)
        new_line = re.sub(r"([,;:\-–—\|])\s*([,.;:\-–—\|])+", r"\1", new_line)
        new_line = new_line.strip()
        new_line = re.sub(r"^[\|\-–—,;:]+$", "", new_line).strip()
        cleaned_lines.append(new_line)
    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out


def strip_ep_prefix(title: str) -> str:
    return TITLE_EP_PREFIX_RE.sub("", (title or "").strip()).strip()


def extract_episode_num(title: str, desc: str = ""):
    for txt in (title or "", desc or ""):
        m = EPISODE_RE.search(txt)
        if m:
            try:
                num = int(m.group(1))
                if 1 <= num <= 999:
                    return num
            except ValueError:
                pass
    return None


def extract_title_ky_num(title: str):
    m = TITLE_KY_ONLY_RE.search(title or "")
    if m:
        try:
            num = int(m.group(1))
            if 1 <= num <= 999:
                return num
        except ValueError:
            pass
    return None


def normalize_episode_title(title: str, ep_num: int) -> str:
    prefix = f"Kỳ {ep_num:02d} | "
    rest = (title or "").strip()
    rest = re.sub(r",?\s*trích\s+trong\b.*$", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r",?\s*trích\s+tron.*$", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"Kính\s+mời\s+quý\s+khán\s+thính\s+giả\s+lắng\s+nghe\s+", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"^(?:Kỳ|Ky|KY|Tập|Tap)\s*0*\d{1,3}\s*[\|\-–—:]\s*", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(rf"^0*{ep_num}\s*[\.\-–—:]\s*", "", rest).strip()
    rest = EPISODE_STRIP_RE.sub(" ", rest)
    rest = re.sub(r"\s{2,}", " ", rest)
    rest = re.sub(r"^[\|\-–—:,;\s]+|[\|\-–—:,;\s]+$", "", rest).strip()
    for pat, rep in FORBIDDEN_REPLACEMENTS:
        rest = pat.sub(rep, rest)
    full = f"{prefix}{rest}" if rest else f"Kỳ {ep_num:02d}"
    if len(full) > 100:
        full = full[:97].rstrip() + "..."
    return full


def update_yt_video_snippet(yt, video_item: dict, new_title: str, new_desc: str, reason: str):
    vid = video_item["id"]
    sn = video_item.get("snippet", {})
    body_sn = {
        "title": new_title,
        "description": _kch_with_ai_disclosure(new_desc),
        "categoryId": sn.get("categoryId", "22"),
    }
    if sn.get("tags"):
        body_sn["tags"] = sn["tags"]
    if sn.get("defaultLanguage"):
        body_sn["defaultLanguage"] = sn["defaultLanguage"]
    if sn.get("defaultAudioLanguage"):
        body_sn["defaultAudioLanguage"] = sn["defaultAudioLanguage"]
    try:
        res = yt.videos().update(part="snippet", body={"id": vid, "snippet": body_sn}).execute()
        print(f"  [YT-UPDATED] {vid} ({reason}) -> OK | title='{res.get('snippet', {}).get('title', '')}'")
        return True
    except Exception as e:
        print(f"  [YT-ERROR] {vid} ({reason}) -> FAILED: {e}")
        return False


def _fetch_all_playlists(yt):
    playlists = []
    page_token = None
    while True:
        resp = yt.playlists().list(
            part="snippet,contentDetails",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        playlists.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return playlists


def _fetch_playlist_items(yt, pl_id: str, pl_title: str = ""):
    items = []
    page_token = None
    while True:
        try:
            resp = yt.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=pl_id,
                maxResults=50,
                pageToken=page_token,
            ).execute()
            items.extend(resp.get("items", []))
            page_token = resp.get("nextPageToken")
            if not page_token or len(items) >= 200:
                break
        except Exception as e:
            print(f"  [WARN] Cannot list playlistItems for '{pl_title}' ({pl_id}): {e}")
            break
    return items


def _fetch_video_map(yt, video_ids, part="status,snippet"):
    unique_ids = []
    seen = set()
    for vid in video_ids:
        if vid and vid not in seen:
            seen.add(vid)
            unique_ids.append(vid)
    vmap = {}
    for i in range(0, len(unique_ids), 50):
        batch = unique_ids[i:i + 50]
        try:
            v_res = yt.videos().list(part=part, id=",".join(batch)).execute()
            for v in v_res.get("items", []):
                vmap[v["id"]] = v
        except Exception as e:
            print(f"  [WARN] videos.list batch error: {e}")
    return vmap


def _is_dead_video(it_title: str, vid: str, v_obj):
    t_low = (it_title or "").strip().lower()
    if t_low in DEAD_TITLES:
        return True, f"playlistItem title='{it_title}'"
    if not vid or v_obj is None:
        return True, "video not found via videos.list"
    st = v_obj.get("status", {}) or {}
    privacy = (st.get("privacyStatus") or "").lower()
    upload_st = (st.get("uploadStatus") or "").lower()
    if upload_st in ("deleted", "rejected", "failed"):
        return True, f"uploadStatus={upload_st}"
    if privacy == "private":
        return True, "privacyStatus=private"
    return False, ""


def merge_and_clean_book_playlists(yt, channel_name: str, channel_id: str = None, karaoke_pl_vids=None):
    print(f"\n  [MERGE-CLEAN] === START merge_and_clean_book_playlists for '{channel_name}' ===")
    karaoke_pl_vids = set(karaoke_pl_vids or [])

    try:
        playlists = _fetch_all_playlists(yt)
    except Exception as e:
        print(f"  [MERGE-CLEAN] [ERROR] Cannot list playlists: {e}")
        return None

    print(f"  [MERGE-CLEAN] Total playlists on '{channel_name}': {len(playlists)}")
    pl_entries = []
    for pl in playlists:
        pl_id = pl["id"]
        pl_title = pl.get("snippet", {}).get("title", pl_id)
        item_count = pl.get("contentDetails", {}).get("itemCount", 0)
        items = _fetch_playlist_items(yt, pl_id, pl_title)
        print(f"    - Playlist: '{pl_title}' | ID={pl_id} | declared_count={item_count} | fetched={len(items)}")
        pl_entries.append({
            "id": pl_id,
            "title": pl_title,
            "declared_count": item_count,
            "items": items,
        })
        if re.search(r"karaoke", pl_title, re.IGNORECASE):
            for it in items:
                vid = it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
                if vid:
                    karaoke_pl_vids.add(vid)

    # Identify main book playlist containing "Điều Cha Ông Không Thể Ngờ Tới"
    candidates = [
        p for p in pl_entries
        if not IGNORE_PLAYLIST_RE.search(p["title"]) and MAIN_BOOK_PLAYLIST_RE.search(p["title"])
    ]
    if not candidates:
        candidates = [
            p for p in pl_entries
            if not IGNORE_PLAYLIST_RE.search(p["title"]) and BOOK_PLAYLIST_RE.search(p["title"])
        ]
    if not candidates:
        candidates = [
            p for p in pl_entries
            if p["id"].startswith("PLZ7KsLwdktwE") or p["id"].startswith("PLSJ3IQ5G5dPM")
        ]

    if not candidates:
        print(f"  [MERGE-CLEAN] [WARN] No main book playlist found on '{channel_name}'!")
        return None

    candidates.sort(key=lambda p: (len(p["items"]), p["declared_count"]), reverse=True)
    main_pl = candidates[0]
    main_pl_id = main_pl["id"]
    main_pl_title = main_pl["title"]
    print(f"  [MERGE-CLEAN] MAIN BOOK PLAYLIST: '{main_pl_title}' (ID={main_pl_id}, items={len(main_pl['items'])})")

    # Gather all video IDs across all non-ignored playlists
    all_vids = []
    for p in pl_entries:
        if IGNORE_PLAYLIST_RE.search(p["title"]) and p["id"] != main_pl_id:
            continue
        for it in p["items"]:
            vid = it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
            if vid:
                all_vids.append(vid)
    video_map = _fetch_video_map(yt, all_vids, part="status,snippet")

    # Track existing valid videoIds currently in main playlist
    main_existing_vids = set()
    for it in main_pl["items"]:
        sn_it = it.get("snippet", {})
        vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
        is_dead, _ = _is_dead_video(sn_it.get("title", ""), vid, video_map.get(vid))
        if vid and not is_dead:
            main_existing_vids.add(vid)

    # Find duplicate/new playlists containing Kỳ 27 or related book title
    dup_playlists = []
    for p in pl_entries:
        if p["id"] == main_pl_id:
            continue
        if IGNORE_PLAYLIST_RE.search(p["title"]):
            continue
        title_match = bool(DUP_BOOK_PLAYLIST_RE.search(p["title"]))
        has_ky27_video = False
        for it in p["items"]:
            sn_it = it.get("snippet", {})
            vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
            v_obj = video_map.get(vid)
            vt = v_obj.get("snippet", {}).get("title", "") if v_obj else sn_it.get("title", "")
            vd = v_obj.get("snippet", {}).get("description", "") if v_obj else sn_it.get("description", "")
            if KY27_RE.search(vt) or KY27_RE.search(vd):
                has_ky27_video = True
                break
        if title_match or has_ky27_video:
            dup_playlists.append((p, title_match, has_ky27_video))

    print(f"  [MERGE-CLEAN] Found {len(dup_playlists)} duplicate/secondary book playlist(s)")
    for p, t_match, k27_match in dup_playlists:
        dup_id = p["id"]
        dup_title = p["title"]
        dup_items = p["items"]
        print(
            f"  [MERGE-CLEAN] DUP PLAYLIST FOUND: '{dup_title}' | ID={dup_id} | "
            f"video_count={len(dup_items)} (title_match={t_match}, has_ky27={k27_match})"
        )
        all_valid_moved = True
        for it in dup_items:
            sn_it = it.get("snippet", {})
            vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
            it_title = sn_it.get("title", "")
            v_obj = video_map.get(vid)
            is_dead, dead_reason = _is_dead_video(it_title, vid, v_obj)
            if is_dead:
                print(f"    [DUP-SKIP-DEAD] item={it.get('id')} vid={vid} title='{it_title}' ({dead_reason})")
                continue

            v_sn = v_obj.get("snippet", {})
            v_title = v_sn.get("title", "")
            v_desc = v_sn.get("description", "")

            if vid not in main_existing_vids:
                try:
                    yt.playlistItems().insert(
                        part="snippet",
                        body={
                            "snippet": {
                                "playlistId": main_pl_id,
                                "resourceId": {
                                    "kind": "youtube#video",
                                    "videoId": vid,
                                },
                            }
                        },
                    ).execute()
                    main_existing_vids.add(vid)
                    print(f"    [DUP-MOVED] vid={vid} title='{v_title}' -> ADDED to main playlist {main_pl_id}")
                except Exception as e:
                    all_valid_moved = False
                    print(f"    [DUP-MOVE-ERROR] vid={vid} title='{v_title}' -> ERROR: {e}")
            else:
                print(f"    [DUP-ALREADY-IN-MAIN] vid={vid} title='{v_title}'")

            # Strip author info & normalize episode title
            if vid not in STRIP_EP_PREFIX_IDS and vid not in karaoke_pl_vids and "karaoke" not in v_title.lower():
                if not channel_id or v_sn.get("channelId") == channel_id:
                    ep_num = FORCE_EP_NUM_MAP.get(vid) or extract_episode_num(v_title, v_desc)
                    if ep_num is not None:
                        new_title = normalize_episode_title(v_title, ep_num)
                        new_desc = strip_author_info(v_desc)
                        if new_title != v_title or new_desc != v_desc:
                            print(f"    [DUP-FIX-META] vid={vid} | '{v_title}' -> '{new_title}' (desc_changed={new_desc != v_desc})")
                            if update_yt_video_snippet(yt, v_obj, new_title, new_desc, f"merge_K{ep_num:02d}"):
                                v_sn["title"] = new_title
                                v_sn["description"] = new_desc

        if all_valid_moved:
            print(f"  [MERGE-CLEAN] DELETING duplicate playlist: '{dup_title}' | ID={dup_id} | videos_before_delete={len(dup_items)}")
            try:
                yt.playlists().delete(id=dup_id).execute()
                print(f"  [MERGE-CLEAN] [DELETED-PLAYLIST-OK] '{dup_title}' (ID={dup_id})")
            except Exception as e:
                print(f"  [MERGE-CLEAN] [DELETED-PLAYLIST-ERROR] '{dup_title}' (ID={dup_id}): {e}")
        else:
            print(f"  [MERGE-CLEAN] [SKIP-DELETE-PLAYLIST] '{dup_title}' (ID={dup_id}) because some videos failed to move")

    # Reload main playlist from live API for complete dead/duplicate removal, normalization & sorting
    print(f"  [MERGE-CLEAN] Reloading main playlist '{main_pl_title}' ({main_pl_id})...")
    main_items = _fetch_playlist_items(yt, main_pl_id, main_pl_title)
    main_vids = [
        it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
        for it in main_items
    ]
    video_map = _fetch_video_map(yt, main_vids, part="status,snippet")

    surviving_items = []
    seen_main_vids = set()
    deleted_dead_count = 0
    deleted_dup_count = 0

    for idx, it in enumerate(main_items):
        item_id = it["id"]
        sn_it = it.get("snippet", {})
        vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
        it_title = sn_it.get("title", "")
        v_obj = video_map.get(vid)
        is_dead, dead_reason = _is_dead_video(it_title, vid, v_obj)

        if is_dead:
            print(f"  [MAIN-DEL-DEAD] item_id={item_id} | vid={vid} | title='{it_title}' | reason={dead_reason}")
            try:
                yt.playlistItems().delete(id=item_id).execute()
                deleted_dead_count += 1
                print(f"    -> DELETED OK")
            except Exception as e:
                print(f"    -> DELETE ERROR: {e}")
            continue

        if vid in seen_main_vids:
            v_title = v_obj.get("snippet", {}).get("title", it_title)
            print(f"  [MAIN-DEL-DUP] item_id={item_id} | vid={vid} | title='{v_title}' (duplicate videoId)")
            try:
                yt.playlistItems().delete(id=item_id).execute()
                deleted_dup_count += 1
                print(f"    -> DELETED OK")
            except Exception as e:
                print(f"    -> DELETE ERROR: {e}")
            continue

        seen_main_vids.add(vid)
        surviving_items.append((idx, it, v_obj))

    print(
        f"  [MERGE-CLEAN] Cleanup summary for '{main_pl_title}' ({main_pl_id}): "
        f"deleted_dead={deleted_dead_count}, deleted_dup={deleted_dup_count}, remaining={len(surviving_items)}"
    )

    # Normalize titles & descriptions of all remaining book videos, then collect for sorting
    ep_entries = []
    non_ep_entries = []
    for idx, it, v_obj in surviving_items:
        vid = v_obj["id"]
        v_sn = v_obj.get("snippet", {})
        v_title = v_sn.get("title", "")
        v_desc = v_sn.get("description", "")

        if vid in STRIP_EP_PREFIX_IDS or vid in karaoke_pl_vids or "karaoke" in v_title.lower():
            non_ep_entries.append((idx, it, v_obj))
            continue

        ep_num = FORCE_EP_NUM_MAP.get(vid) or extract_episode_num(v_title, v_desc)
        if ep_num is not None:
            if not channel_id or v_sn.get("channelId") == channel_id:
                new_title = normalize_episode_title(v_title, ep_num)
                new_desc = strip_author_info(v_desc)
                if new_title != v_title or new_desc != v_desc:
                    print(f"  [MAIN-EP-FIX] {vid} | '{v_title}' -> '{new_title}' (desc_changed={new_desc != v_desc})")
                    if update_yt_video_snippet(yt, v_obj, new_title, new_desc, f"main_K{ep_num:02d}"):
                        v_sn["title"] = new_title
                        v_sn["description"] = new_desc
            ep_entries.append((ep_num, idx, it, v_obj))
        else:
            non_ep_entries.append((idx, it, v_obj))

    if len(ep_entries) >= 2:
        sorted_entries = sorted(ep_entries, key=lambda x: (x[0], x[1]))
        current_order = [x[2]["id"] for x in ep_entries]
        desired_order = [x[2]["id"] for x in sorted_entries]
        if current_order != desired_order:
            print(f"  [MAIN-REORDER] Reordering '{main_pl_title}' ({main_pl_id}) - {len(sorted_entries)} episode videos")
            for new_pos, (ep_num, _, it, v_obj) in enumerate(sorted_entries):
                item_id = it["id"]
                resource_id = it.get("snippet", {}).get("resourceId", {})
                vid = resource_id.get("videoId") or v_obj["id"]
                v_title = v_obj.get("snippet", {}).get("title", "")
                try:
                    yt.playlistItems().update(
                        part="snippet",
                        body={
                            "id": item_id,
                            "snippet": {
                                "playlistId": main_pl_id,
                                "resourceId": resource_id,
                                "position": new_pos,
                            },
                        },
                    ).execute()
                    print(f"    pos {new_pos:02d}: K{ep_num:02d} ({vid}) | '{v_title}' OK")
                except Exception as e:
                    print(f"    pos {new_pos:02d}: K{ep_num:02d} ({vid}) | '{v_title}' ERROR: {e}")
        else:
            print(f"  [MAIN-ORDER-OK] '{main_pl_title}' ({main_pl_id}) already sorted ({len(sorted_entries)} eps):")

        # Print complete final order for verification
        print(f"  [MAIN-FINAL-ORDER] '{main_pl_title}' ({main_pl_id}) ({len(sorted_entries)} episodes):")
        for pos, (ep_num, _, it, v_obj) in enumerate(sorted_entries):
            print(f"    [{pos:02d}] K{ep_num:02d} | {v_obj['id']} | {v_obj.get('snippet', {}).get('title', '')}")

    print(f"  [MERGE-CLEAN] === END merge_and_clean_book_playlists for '{channel_name}' ===")
    return main_pl_id

def standardize_professional_playlists(yt, channel_name: str):
    print(f"\n  [STD-PL] === START standardize_professional_playlists for '{channel_name}' ===")
    playlists = _fetch_all_playlists(yt)
    title_to_id = {p.get("snippet", {}).get("title", "").strip(): p["id"] for p in playlists}
    for pl in playlists:
        pl_id = pl["id"]
        sn = pl.get("snippet", {})
        title = sn.get("title", "").strip()
        target = None
        if re.match(r"^RN\s+KONCAUHE\b", title, re.IGNORECASE):
            target = "Suy Niệm Lời Chúa & Hạnh Các Thánh"
        elif re.search(r"karaoke", title, re.IGNORECASE) and re.search(r"[\-–—]\s*KONCAUHE", title, re.IGNORECASE):
            target = "Karaoke Thánh Ca K'Ho"
        elif re.search(r"h[oò]a\s*t[aấ]u", title, re.IGNORECASE) and re.search(r"[\-–—]\s*KONCAUHE", title, re.IGNORECASE):
            target = "Hòa Tấu Nhạc Cụ Tây Nguyên"
        if not target or title == target:
            continue
        if target in title_to_id and title_to_id[target] != pl_id:
            target_id = title_to_id[target]
            src_items = _fetch_playlist_items(yt, pl_id, title)
            dst_items = _fetch_playlist_items(yt, target_id, target)
            dst_vids = {it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId") for it in dst_items}
            all_moved = True
            for it in src_items:
                vid = it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
                if not vid or vid in dst_vids:
                    continue
                try:
                    yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": target_id, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
                    dst_vids.add(vid)
                    print(f"  [STD-PL] Moved vid={vid} from '{title}' -> '{target}'")
                except Exception as e:
                    all_moved = False
                    print(f"  [STD-PL] [ERROR] Move vid={vid} failed: {e}")
            if all_moved:
                try:
                    yt.playlists().delete(id=pl_id).execute()
                    print(f"  [STD-PL] Deleted duplicate playlist '{title}' ({pl_id})")
                except Exception as e:
                    print(f"  [STD-PL] [ERROR] Delete '{title}' failed: {e}")
        else:
            try:
                yt.playlists().update(part="snippet", body={"id": pl_id, "snippet": {"title": target, "description": _kch_with_ai_disclosure(sn.get("description"), "")}}).execute()
                title_to_id[target] = pl_id
                print(f"  [STD-PL] Renamed '{title}' -> '{target}' ({pl_id})")
            except Exception as e:
                print(f"  [STD-PL] [ERROR] Rename '{title}' -> '{target}' failed: {e}")
    print(f"  [STD-PL] === END standardize_professional_playlists for '{channel_name}' ===")


KARAOKE_NUM_RE = re.compile(r"(?:^|[\s\|\-–—:(\[_\.])(?:Bài|Bai)\s*0*(\d{1,3})\b", re.IGNORECASE)


def extract_karaoke_num(title: str, desc: str = ""):
    for txt in (title or "", desc or ""):
        m = KARAOKE_NUM_RE.search(txt)
        if m:
            try:
                num = int(m.group(1))
                if 1 <= num <= 999:
                    return num
            except ValueError:
                pass
    return None


def normalize_karaoke_title(title: str, bai_num: int) -> str:
    prefix = f"Bài {bai_num:02d} | "
    rest = (title or "").strip()
    rest = strip_author_info(rest)
    rest = re.sub(r"^[^\wÀ-ỹĐđ\"'(\[ ]+", "", rest).strip()
    rest = re.sub(r"^(?:Kỳ|Ky|KY|Tập|Tap)\s*0*\d{1,3}\s*[\|\-–—:\.]\s*", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"^(?:Bài|Bai)\s*0*\d{1,3}\s*[\|\-–—:\.]?\s*", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"^[^\wÀ-ỹĐđ\"'(\[ ]+", "", rest).strip()
    rest = re.sub(r"^(?:Kỳ|Ky|KY|Tập|Tap)\s*0*\d{1,3}\s*[\|\-–—:\.]\s*", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"\s*[\|\-–—,]?\s*(?:Gioan\s+K['’']?\s*Minh|C\.Ss\.R\.?|tác\s*giả\b.*)", "", rest, flags=re.IGNORECASE).strip()
    rest = re.sub(r"\s{2,}", " ", rest)
    rest = re.sub(r"^[\|\-–—:,;\.\s]+|[\|\-–—:,;\s]+$", "", rest).strip()
    full = f"{prefix}{rest}" if rest else f"Bài {bai_num:02d}"
    if len(full) > 100:
        full = full[:97].rstrip() + "..."
    return full


def sort_and_number_karaoke_playlist(yt, channel_name: str, channel_id: str = None):
    print(f"\n  [KARAOKE-PL] === START sort_and_number_karaoke_playlist for '{channel_name}' ===")
    try:
        playlists = _fetch_all_playlists(yt)
    except Exception as e:
        print(f"  [KARAOKE-PL] [ERROR] Cannot list playlists: {e}")
        return

    k_pls = [
        p for p in playlists
        if re.search(r"Karaoke\s+Thánh\s+Ca\s+K['’']?Ho", p.get("snippet", {}).get("title", ""), re.IGNORECASE)
    ]
    if not k_pls:
        k_pls = [
            p for p in playlists
            if re.search(r"karaoke", p.get("snippet", {}).get("title", ""), re.IGNORECASE)
        ]
    if not k_pls:
        print(f"  [KARAOKE-PL] [WARN] No Karaoke playlist found on '{channel_name}'")
        return

    for pl in k_pls:
        pl_id = pl["id"]
        pl_title = pl.get("snippet", {}).get("title", pl_id)
        print(f"  [KARAOKE-PL] Processing playlist: '{pl_title}' (ID={pl_id})")
        items = _fetch_playlist_items(yt, pl_id, pl_title)
        if not items:
            continue
        vids = [
            it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
            for it in items
        ]
        video_map = _fetch_video_map(yt, vids, part="status,snippet")

        entries = []
        for idx, it in enumerate(items):
            sn_it = it.get("snippet", {})
            vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
            v_obj = video_map.get(vid)
            is_dead, _ = _is_dead_video(sn_it.get("title", ""), vid, v_obj)
            if is_dead:
                continue
            v_sn = v_obj.get("snippet", {})
            v_title = v_sn.get("title", "")
            v_desc = v_sn.get("description", "")
            bai_num = extract_karaoke_num(v_title, v_desc)
            if bai_num is not None:
                if not channel_id or v_sn.get("channelId") == channel_id:
                    new_title = normalize_karaoke_title(v_title, bai_num)
                    new_desc = strip_author_info(v_desc)
                    if new_title != v_title or new_desc != v_desc:
                        print(f"  [KARAOKE-FIX] {vid} | '{v_title}' -> '{new_title}' (desc_changed={new_desc != v_desc})")
                        if update_yt_video_snippet(yt, v_obj, new_title, new_desc, f"karaoke_B{bai_num:02d}"):
                            v_sn["title"] = new_title
                            v_sn["description"] = new_desc
                entries.append((bai_num, idx, it, v_obj))
            else:
                entries.append((9999, idx, it, v_obj))

        if len(entries) >= 2:
            sorted_entries = sorted(entries, key=lambda x: (x[0], x[1]))
            current_order = [x[2]["id"] for x in entries]
            desired_order = [x[2]["id"] for x in sorted_entries]
            if current_order != desired_order:
                print(f"  [KARAOKE-REORDER] Reordering '{pl_title}' ({pl_id}) - {len(sorted_entries)} videos")
                for new_pos, (bai_num, _, it, v_obj) in enumerate(sorted_entries):
                    item_id = it["id"]
                    resource_id = it.get("snippet", {}).get("resourceId", {})
                    vid = resource_id.get("videoId") or v_obj["id"]
                    v_title = v_obj.get("snippet", {}).get("title", "")
                    try:
                        yt.playlistItems().update(
                            part="snippet",
                            body={
                                "id": item_id,
                                "snippet": {
                                    "playlistId": pl_id,
                                    "resourceId": resource_id,
                                    "position": new_pos,
                                },
                            },
                        ).execute()
                        print(f"    pos {new_pos:02d}: B{bai_num:02d} ({vid}) | '{v_title}' OK")
                    except Exception as e:
                        print(f"    pos {new_pos:02d}: B{bai_num:02d} ({vid}) | '{v_title}' ERROR: {e}")
            else:
                print(f"  [KARAOKE-ORDER-OK] '{pl_title}' ({pl_id}) already sorted ({len(sorted_entries)} videos)")

            print(f"  [KARAOKE-FINAL-ORDER] '{pl_title}' ({pl_id}) ({len(sorted_entries)} videos):")
            for pos, (bai_num, _, it, v_obj) in enumerate(sorted_entries):
                label = f"B{bai_num:02d}" if bai_num < 9999 else "UNNUM"
                print(f"    [{pos:02d}] {label} | {v_obj['id']} | {v_obj.get('snippet', {}).get('title', '')}")
    print(f"  [KARAOKE-PL] === END sort_and_number_karaoke_playlist for '{channel_name}' ===")


def process_youtube_channel(ch: dict):
    yt = ch["service"]
    name = ch["name"]
    uploads_id = ch["uploads_id"]
    print(f"\n================ YOUTUBE CHANNEL: {name} ({ch['channel_id']}) ================")

    target_vids = list(PRIORITY_YT_IDS)
    for vid in list(STRIP_EP_PREFIX_IDS) + list(FORCE_EP_NUM_MAP.keys()):
        if vid not in target_vids:
            target_vids.append(vid)

    if uploads_id:
        try:
            pl_res = yt.playlistItems().list(part="contentDetails", playlistId=uploads_id, maxResults=50).execute()
            for it in pl_res.get("items", []):
                vid = it.get("contentDetails", {}).get("videoId")
                if vid and vid not in target_vids:
                    target_vids.append(vid)
        except Exception as e:
            print(f"  [WARN] Cannot list uploads playlist {uploads_id}: {e}")

    # Load all playlists first so Karaoke playlist items are also fetched and cleaned
    playlists = []
    try:
        playlists = _fetch_all_playlists(yt)
    except Exception as e:
        print(f"  [WARN] Cannot list playlists: {e}")

    print(f"  [YT-PLAYLISTS] Found {len(playlists)} playlists")
    playlist_data = []
    karaoke_pl_vids = set()

    for pl in playlists:
        pl_id = pl["id"]
        pl_title = pl.get("snippet", {}).get("title", pl_id)
        items = _fetch_playlist_items(yt, pl_id, pl_title)
        playlist_data.append((pl_id, pl_title, items))
        is_karaoke_pl = bool(re.search(r"karaoke", pl_title, re.IGNORECASE))
        for it in items:
            vid = it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
            if vid:
                if is_karaoke_pl:
                    karaoke_pl_vids.add(vid)
                if vid not in target_vids:
                    target_vids.append(vid)

    video_map = _fetch_video_map(yt, target_vids, part="snippet")

    # 1. Strip mistakenly added "Kỳ XX | " prefix from Karaoke videos and O1fBf_ONaFg
    for vid, v in video_map.items():
        sn = v.get("snippet", {})
        if sn.get("channelId") != ch["channel_id"]:
            continue
        old_title = sn.get("title", "")
        old_desc = sn.get("description", "")
        is_strip_target = (
            vid in STRIP_EP_PREFIX_IDS
            or vid in karaoke_pl_vids
            or ("karaoke" in old_title.lower())
        )
        if is_strip_target and TITLE_EP_PREFIX_RE.search(old_title):
            new_title = strip_ep_prefix(old_title)
            if new_title and new_title != old_title:
                print(f"  [YT-STRIP-EP] {vid} | '{old_title}' -> '{new_title}'")
                if update_yt_video_snippet(yt, v, new_title, old_desc, "strip_ep_prefix"):
                    sn["title"] = new_title
        elif is_strip_target:
            print(f"  [YT-STRIP-OK] {vid} | '{old_title}' (no Kỳ XX | prefix)")

    # 2. Force fix specific video episode numbers (e.g. kmrBmgcDjSw -> Kỳ 09 | ...)
    for vid, ep_num in FORCE_EP_NUM_MAP.items():
        v = video_map.get(vid)
        if not v:
            continue
        sn = v.get("snippet", {})
        if sn.get("channelId") != ch["channel_id"]:
            continue
        old_title = sn.get("title", "")
        old_desc = sn.get("description", "")
        new_title = re.sub(r"^Kỳ\s+08\s*\|\s*09\.\s*", f"Kỳ {ep_num:02d} | ", old_title, flags=re.IGNORECASE)
        if new_title == old_title:
            new_title = normalize_episode_title(old_title, ep_num)
        new_desc = strip_author_info(old_desc)
        if new_title != old_title or new_desc != old_desc:
            print(f"  [YT-FORCE-EP] {vid} | '{old_title}' -> '{new_title}' (desc_changed={new_desc != old_desc})")
            if update_yt_video_snippet(yt, v, new_title, new_desc, f"force_K{ep_num:02d}"):
                sn["title"] = new_title
                sn["description"] = new_desc
        else:
            print(f"  [YT-FORCE-OK] {vid} | '{old_title}'")

    # 3. Strip author info from descriptions
    for vid, v in video_map.items():
        sn = v.get("snippet", {})
        if sn.get("channelId") != ch["channel_id"]:
            continue
        old_title = sn.get("title", "")
        old_desc = sn.get("description", "")
        is_k26 = vid in PRIORITY_YT_IDS
        has_author = bool(AUTHOR_CHECK_RE.search(old_desc))
        if has_author or is_k26:
            new_desc = strip_author_info(old_desc)
            if new_desc != old_desc:
                print(f"  [YT-CHECK] {vid} (K26={is_k26}, has_author={has_author}) | DESC CHANGED")
                print(f"    BEFORE (first 200): {old_desc[:200]!r}")
                print(f"    AFTER  (first 200): {new_desc[:200]!r}")
                if update_yt_video_snippet(yt, v, old_title, new_desc, "strip_author"):
                    sn["description"] = new_desc
            else:
                print(f"  [YT-CHECK] {vid} (K26={is_k26}) | desc already clean")

    # 4. Merge & clean duplicate book playlists (Kỳ 27), remove dead/dup items, normalize & reorder main book playlist
    merge_and_clean_book_playlists(yt, name, ch["channel_id"], karaoke_pl_vids)
    # 5. Standardize professional playlist names (RN KONCAUHE, Karaoke, Hòa Tấu)
    standardize_professional_playlists(yt, name)
# 6. Normalize Karaoke titles (Bai XX | [Song]) and sort ascending
    sort_and_number_karaoke_playlist(yt, name, ch["channel_id"])

def process_facebook_page(page_name: str, page_id: str, token: str):
    print(f"\n================ FACEBOOK PAGE: {page_name} ({page_id}) ================")
    if not token:
        print(f"  [SKIP] No access token for {page_name}")
        return

    priority_vids = PRIORITY_FB_VIDEOS.get(page_id, [])
    checked_vids = set()

    def handle_fb_video(vid: str, desc: str, title: str = ""):
        if not vid or vid in checked_vids:
            return
        checked_vids.add(vid)
        has_author = bool(AUTHOR_CHECK_RE.search(desc or ""))
        is_prio = vid in priority_vids
        if not (has_author or is_prio):
            return
        new_desc = strip_author_info(desc or "")
        if new_desc != (desc or ""):
            print(f"  [FB-VIDEO-UPDATE] {vid} (prio={is_prio}, has_author={has_author}) | title='{title}'")
            print(f"    BEFORE (first 200): {(desc or '')[:200]!r}")
            print(f"    AFTER  (first 200): {new_desc[:200]!r}")
            r = requests.post(
                f"{GRAPH_BASE}/{vid}",
                data={"description": _kch_with_ai_disclosure(new_desc), "access_token": token},
                timeout=30,
            )
            print(f"    HTTP {r.status_code}: {r.text[:300]}")
        else:
            print(f"  [FB-VIDEO-OK] {vid} (prio={is_prio}) | already clean")

    for vid in priority_vids:
        try:
            r = requests.get(f"{GRAPH_BASE}/{vid}", params={"fields": "id,title,description", "access_token": token}, timeout=30)
            print(f"  [FB-PRIO-GET] {vid} HTTP {r.status_code}")
            if r.ok:
                data = r.json()
                handle_fb_video(data.get("id", vid), data.get("description", ""), data.get("title", ""))
            else:
                print(f"    ERROR: {r.text[:300]}")
        except Exception as e:
            print(f"  [FB-PRIO-ERR] {vid}: {e}")

    try:
        r = requests.get(
            f"{GRAPH_BASE}/{page_id}/videos",
            params={"fields": "id,title,description", "limit": 25, "access_token": token},
            timeout=30,
        )
        print(f"  [FB-VIDEOS-LIST] HTTP {r.status_code}")
        if r.ok:
            for item in r.json().get("data", []):
                handle_fb_video(item.get("id", ""), item.get("description", ""), item.get("title", ""))
        else:
            print(f"    ERROR: {r.text[:300]}")
    except Exception as e:
        print(f"  [FB-VIDEOS-ERR] {e}")

    try:
        r = requests.get(
            f"{GRAPH_BASE}/{page_id}/posts",
            params={"fields": "id,message", "limit": 25, "access_token": token},
            timeout=30,
        )
        print(f"  [FB-POSTS-LIST] HTTP {r.status_code}")
        if r.ok:
            for item in r.json().get("data", []):
                pid = item.get("id", "")
                msg = item.get("message", "") or ""
                if AUTHOR_CHECK_RE.search(msg):
                    new_msg = strip_author_info(msg)
                    if new_msg != msg:
                        print(f"  [FB-POST-UPDATE] {pid}")
                        print(f"    BEFORE (first 200): {msg[:200]!r}")
                        print(f"    AFTER  (first 200): {new_msg[:200]!r}")
                        pr = requests.post(
                            f"{GRAPH_BASE}/{pid}",
                            data={"message": new_msg, "access_token": token},
                            timeout=30,
                        )
                        print(f"    HTTP {pr.status_code}: {pr.text[:300]}")
        else:
            print(f"    ERROR: {r.text[:300]}")
    except Exception as e:
        print(f"  [FB-POSTS-ERR] {e}")


def main():
    print("=== START fix_social_posts_remove_author.py ===")
    channels = load_youtube_channels()
    if not channels:
        print("[WARN] No YouTube channels loaded!")
    for ch in channels:
        process_youtube_channel(ch)

    fb1_id = os.environ.get("FB_PAGE_ID", "").strip() or "1316484128206807"
    fb1_token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip() or os.environ.get("FB_TOKEN_KONCAUHE", "").strip()
    fb2_id = os.environ.get("FB_PAGE_2_ID", "").strip() or "1206117449254754"
    fb2_token = os.environ.get("FB_PAGE_2_ACCESS_TOKEN", "").strip() or os.environ.get("FB_TOKEN_DADONG", "").strip()

    process_facebook_page("Kon Cau He", fb1_id, fb1_token)
    process_facebook_page("DÀ DỜNG", fb2_id, fb2_token)
    print("\n=== DONE fix_social_posts_remove_author.py ===")


if __name__ == "__main__":
    main()
