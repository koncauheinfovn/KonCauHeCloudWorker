
KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import json, os, re, sys, unicodedata
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

TARGET_BOOK_TITLE = "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"
EXCLUDE_KW = ("karaoke", "hoa tau", "khong loi", "instrumental", "#shorts", "9x16")

def norm(s: str) -> str:
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()

def parse_iso_duration(dur: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)

def extract_ep_num(title: str):
    nt = norm(title)
    for pat in (
        r"\b(?:ky|tap|chuong|bai|so)\s*0*(\d{1,3})\b",
        r"(?:^|[\s\|\[\(\-])0*(\d{1,3})\s*[\.\-\|\)\:]",
        r"#0*(\d{1,3})\b",
    ):
        m = re.search(pat, nt)
        if m:
            return int(m.group(1))
    return None

def is_excluded(title: str, duration_sec: int) -> bool:
    nt = norm(title)
    if any(k in nt for k in EXCLUDE_KW):
        return True
    if duration_sec and duration_sec <= 65:
        return True
    return False

def is_dieu_cha_ong(title: str, desc: str) -> bool:
    nt, nd = norm(title), norm(desc)
    return (
        "dieu cha ong" in nt
        or "kien toan niem tin" in nt
        or "dieu cha ong" in nd
        or "dieuchaong" in nt
    )

def build_yt(token_json: str):
    data = json.loads(token_json)
    creds = Credentials.from_authorized_user_info(data)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)

def list_all_playlists(yt):
    pls, token = [], None
    while True:
        resp = yt.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50, pageToken=token).execute()
        pls.extend(resp.get("items", []))
        token = resp.get("nextPageToken")
        if not token:
            break
    return pls

def list_playlist_items(yt, pl_id: str):
    items, token = [], None
    while True:
        resp = yt.playlistItems().list(part="snippet,contentDetails", playlistId=pl_id, maxResults=50, pageToken=token).execute()
        for it in resp.get("items", []):
            sn = it.get("snippet", {})
            vid = sn.get("resourceId", {}).get("videoId") or it.get("contentDetails", {}).get("videoId")
            if not vid:
                continue
            items.append({
                "item_id": it["id"],
                "video_id": vid,
                "title": sn.get("title", ""),
                "publishedAt": sn.get("publishedAt", ""),
                "position": sn.get("position", 0),
            })
        token = resp.get("nextPageToken")
        if not token:
            break
    return items

def fetch_channel_uploads(yt):
    ch = yt.channels().list(part="snippet,contentDetails", mine=True).execute()["items"][0]
    ch_title = ch["snippet"]["title"]
    uploads_id = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    raw_items = list_playlist_items(yt, uploads_id)
    vids = {}
    vid_ids = [x["video_id"] for x in raw_items]
    for i in range(0, len(vid_ids), 50):
        resp = yt.videos().list(part="snippet,contentDetails,status", id=",".join(vid_ids[i:i+50])).execute()
        for v in resp.get("items", []):
            sn = v.get("snippet", {})
            vids[v["id"]] = {
                "video_id": v["id"],
                "title": sn.get("title", ""),
                "description": _kch_with_ai_disclosure(sn.get("description") or ""),
                "publishedAt": sn.get("publishedAt", ""),
                "duration": parse_iso_duration(v.get("contentDetails", {}).get("duration", "")),
                "privacy": v.get("status", {}).get("privacyStatus", ""),
            }
    return ch_title, vids

def dedupe_and_sort_playlist(yt, pl_id: str, pl_title: str, video_meta: dict, remove_dead: bool = False):
    items = list_playlist_items(yt, pl_id)
    seen, clean_items, dup_removed, dead_removed = set(), [], 0, 0
    for it in items:
        vid = it["video_id"]
        if remove_dead and it["title"] in ("Deleted video", "Private video"):
            try:
                yt.playlistItems().delete(id=it["item_id"]).execute()
                dead_removed += 1
            except HttpError as e:
                print(f"  [WARN] Delete dead {vid} failed: {e}")
            continue
        if vid in seen:
            try:
                yt.playlistItems().delete(id=it["item_id"]).execute()
                dup_removed += 1
            except HttpError as e:
                print(f"  [WARN] Delete dup {vid} failed: {e}")
            continue
        seen.add(vid)
        meta = video_meta.get(vid, {})
        it["title"] = meta.get("title") or it["title"]
        it["ep"] = extract_ep_num(it["title"])
        it["vid_publishedAt"] = meta.get("publishedAt") or it["publishedAt"]
        clean_items.append(it)

    numbered = [x for x in clean_items if x["ep"] is not None]
    if len(numbered) < 2:
        print(f"  [SKIP SORT] '{pl_title}' ({len(clean_items)} items, {len(numbered)} numbered)")
        return

    desired = sorted(
        clean_items,
        key=lambda x: (
            0 if x["ep"] is not None else 1,
            x["ep"] if x["ep"] is not None else 999999,
            x["vid_publishedAt"],
        ),
    )

    cur = list(clean_items)
    moves = 0
    for target_pos, want in enumerate(desired):
        cur_pos = next(idx for idx, x in enumerate(cur) if x["item_id"] == want["item_id"])
        if cur_pos != target_pos:
            try:
                yt.playlistItems().update(
                    part="snippet",
                    body={
                        "id": want["item_id"],
                        "snippet": {
                            "playlistId": pl_id,
                            "resourceId": {"kind": "youtube#video", "videoId": want["video_id"]},
                            "position": target_pos,
                        },
                    },
                ).execute()
                moved = cur.pop(cur_pos)
                cur.insert(target_pos, moved)
                moves += 1
            except HttpError as e:
                if "manualSortRequired" in str(e):
                    print(f"  [SKIP MANUAL_SORT_REQUIRED] '{pl_title}' (set playlist to Manual in YouTube Studio to sort)")
                    return
                print(f"  [WARN] Move {want['video_id']} in '{pl_title}' failed: {e}")
                return

    print(f"  [SORTED] '{pl_title}' | total={len(cur)} | dup_removed={dup_removed} | dead_removed={dead_removed} | moves={moves}")
    for idx, it in enumerate(cur, 1):
        print(f"    #{idx:02d} | Ky={str(it['ep']):>4} | {it['video_id']} | {it['title'][:75]}")

    ep_nums = sorted({it["ep"] for it in cur if it["ep"] is not None and it["ep"] >= 1})
    if ep_nums:
        missing_kys = [k for k in range(1, max(ep_nums) + 1) if k not in ep_nums]
        print(f"  [AUDIT] Range 1..{max(ep_nums)} | Missing Kys on channel/playlist: {missing_kys}")

def process_channel(label: str, token_json: str):
    print(f"\n==================== {label} ====================")
    yt = build_yt(token_json)
    ch_title, vids = fetch_channel_uploads(yt)
    print(f"Channel: {ch_title} | Total uploads scanned: {len(vids)}")

    pls = list_all_playlists(yt)
    book_pls = [p for p in pls if "dieu cha ong" in norm(p["snippet"]["title"])]
    if book_pls:
        book_pls.sort(key=lambda p: -int(p.get("contentDetails", {}).get("itemCount", 0)))
        target_pl = book_pls[0]
        target_pl_id = target_pl["id"]
        target_pl_title = target_pl["snippet"]["title"]
    else:
        created = yt.playlists().insert(
            part="snippet,status",
            body={"snippet": {"title": TARGET_BOOK_TITLE, "description": _kch_with_ai_disclosure(TARGET_BOOK_TITLE)}, "status": {"privacyStatus": "public"}},
        ).execute()
        target_pl_id = created["id"]
        target_pl_title = TARGET_BOOK_TITLE
        pls.append(created)
    print(f"Target AudioStory Playlist: '{target_pl_title}' ({target_pl_id})")

    existing_vids = {x["video_id"] for x in list_playlist_items(yt, target_pl_id)}
    candidates = []
    for v in vids.values():
        if v["privacy"] not in ("public", "unlisted"):
            continue
        if is_excluded(v["title"], v["duration"]):
            continue
        ep = extract_ep_num(v["title"])
        if ep is not None and is_dieu_cha_ong(v["title"], v["description"]):
            candidates.append((ep, v))

    candidates.sort(key=lambda x: (x[0], x[1]["publishedAt"]))
    added = 0
    for ep, v in candidates:
        if v["video_id"] not in existing_vids:
            try:
                yt.playlistItems().insert(
                    part="snippet",
                    body={"snippet": {"playlistId": target_pl_id, "resourceId": {"kind": "youtube#video", "videoId": v["video_id"]}}},
                ).execute()
                existing_vids.add(v["video_id"])
                added += 1
                print(f"  [ADDED MISSING] Ky={ep} | {v['video_id']} | {v['title'][:75]}")
            except HttpError as e:
                print(f"  [WARN] Add {v['video_id']} failed: {e}")
    print(f"Added missing AudioStory videos to '{target_pl_title}': {added}")

    dedupe_and_sort_playlist(yt, target_pl_id, target_pl_title, vids, remove_dead=True)
    for p in pls:
        if p["id"] == target_pl_id:
            continue
        p_title = p["snippet"]["title"]
        if any(k in norm(p_title) for k in ("karaoke", "hoa tau", "khong loi", "instrumental")):
            continue
        dedupe_and_sort_playlist(yt, p["id"], p_title, vids, remove_dead=False)

def main():
    ran = 0
    for label, env_key in (
        ("YouTube Channel 1 (YOUTUBE_TOKEN_JSON)", "YOUTUBE_TOKEN_JSON"),
        ("YouTube Channel 2 (YOUTUBE_TOKEN_2_JSON)", "YOUTUBE_TOKEN_2_JSON"),
    ):
        tok = os.environ.get(env_key, "").strip()
        if not tok:
            print(f"[SKIP] {env_key} not set")
            continue
        try:
            process_channel(label, tok)
            ran += 1
        except Exception as e:
            print(f"[ERROR] {label}: {e}")
    if ran == 0:
        sys.exit("No YouTube channel processed!")

if __name__ == "__main__":
    main()
