#!/usr/bin/env python3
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
        "description": new_desc,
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
        playlists = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])
    except Exception as e:
        print(f"  [WARN] Cannot list playlists: {e}")

    print(f"  [YT-PLAYLISTS] Found {len(playlists)} playlists")
    playlist_data = []
    karaoke_pl_vids = set()

    for pl in playlists:
        pl_id = pl["id"]
        pl_title = pl.get("snippet", {}).get("title", pl_id)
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
                print(f"  [WARN] Cannot list playlistItems for '{pl_title}': {e}")
                break
        playlist_data.append((pl_id, pl_title, items))
        is_karaoke_pl = bool(re.search(r"karaoke", pl_title, re.IGNORECASE))
        for it in items:
            vid = it.get("contentDetails", {}).get("videoId") or it.get("snippet", {}).get("resourceId", {}).get("videoId")
            if vid:
                if is_karaoke_pl:
                    karaoke_pl_vids.add(vid)
                if vid not in target_vids:
                    target_vids.append(vid)

    video_map = {}
    for i in range(0, len(target_vids), 50):
        batch = target_vids[i:i + 50]
        try:
            v_res = yt.videos().list(part="snippet", id=",".join(batch)).execute()
            for v in v_res.get("items", []):
                video_map[v["id"]] = v
        except Exception as e:
            print(f"  [WARN] videos.list batch error: {e}")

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

    # 4. Book playlists only: normalize episode titles and reorder ascending
    for pl_id, pl_title, items in playlist_data:
        if not items:
            continue
        if IGNORE_PLAYLIST_RE.search(pl_title):
            print(f"  [YT-PLAYLIST-SKIP] '{pl_title}' ({pl_id}) - ignored (Karaoke/Font/Hướng dẫn)")
            continue

        is_book_pl = bool(BOOK_PLAYLIST_RE.search(pl_title)) or (pl_id == "PLZ7KsLwdktwE")
        ep_entries = []
        for idx, it in enumerate(items):
            sn_it = it.get("snippet", {})
            vid = it.get("contentDetails", {}).get("videoId") or sn_it.get("resourceId", {}).get("videoId")
            v = video_map.get(vid)
            v_title = (v.get("snippet", {}).get("title", "") if v else sn_it.get("title", ""))
            v_desc = (v.get("snippet", {}).get("description", "") if v else sn_it.get("description", ""))

            if vid in STRIP_EP_PREFIX_IDS or vid in karaoke_pl_vids or ("karaoke" in v_title.lower()):
                continue

            if vid in FORCE_EP_NUM_MAP:
                ep_num = FORCE_EP_NUM_MAP[vid]
            elif is_book_pl:
                ep_num = extract_episode_num(v_title, v_desc)
            else:
                # For non-book playlists, only touch videos that already have "Kỳ \d+" in their own title
                ep_num = extract_title_ky_num(v_title)

            if ep_num is not None:
                if v and v.get("snippet", {}).get("channelId") == ch["channel_id"]:
                    new_title = normalize_episode_title(v_title, ep_num)
                    new_desc = strip_author_info(v_desc)
                    if new_title != v_title or new_desc != v_desc:
                        print(f"  [YT-EP-FIX] {vid} | '{v_title}' -> '{new_title}' (desc_changed={new_desc != v_desc})")
                        if update_yt_video_snippet(yt, v, new_title, new_desc, f"renumber_K{ep_num:02d}"):
                            v["snippet"]["title"] = new_title
                            v["snippet"]["description"] = new_desc
                ep_entries.append((ep_num, idx, it))

        if len(ep_entries) >= 2:
            sorted_entries = sorted(ep_entries, key=lambda x: (x[0], x[1]))
            current_order = [x[2]["id"] for x in ep_entries]
            desired_order = [x[2]["id"] for x in sorted_entries]
            if current_order != desired_order or pl_id == "PLZ7KsLwdktwE":
                if current_order != desired_order:
                    print(f"  [YT-PLAYLIST-REORDER] '{pl_title}' ({pl_id}) - {len(sorted_entries)} episode videos")
                    for new_pos, (ep_num, _, it) in enumerate(sorted_entries):
                        item_id = it["id"]
                        resource_id = it.get("snippet", {}).get("resourceId", {})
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
                            print(f"    pos {new_pos}: K{ep_num:02d} ({resource_id.get('videoId')}) OK")
                        except Exception as e:
                            print(f"    pos {new_pos}: K{ep_num:02d} ({resource_id.get('videoId')}) ERROR: {e}")
                else:
                    order_str = ", ".join(f"K{ep:02d}:{it.get('snippet', {}).get('resourceId', {}).get('videoId')}" for ep, _, it in sorted_entries)
                    print(f"  [YT-PLAYLIST-OK] '{pl_title}' ({pl_id}) already sorted ({len(sorted_entries)} eps): [{order_str}]")
        else:
            print(f"  [YT-PLAYLIST-INFO] '{pl_title}' ({pl_id}) - {len(ep_entries)} episode videos (no reorder needed)")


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
                data={"description": new_desc, "access_token": token},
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
