import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import github_drive_to_social as gds

PL_TITLE = "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"

def is_instrumental(title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    if "karaoke" in title.lower():
        return False
    return any(k in blob for k in ("nhạc không lời", "hòa tấu", "hoa tau", "không lời", "instrumental"))

def norm_track_key(title: str) -> str:
    t = re.sub(r"[^a-zA-Z0-9\u00C0-\u1EF9]+", " ", (title or "").lower()).strip()
    t = re.sub(r"\b(tone\s*(goc|gốc|nam|nu|nữ)|\d+)\b", "", t).strip()
    return re.sub(r"\s+", " ", t)

def sync_channel(yt, label: str):
    if yt is None:
        return
    cache = {}
    pl_id, pl_title = gds.ensure_book_playlist(yt, "Hoa_Tau_Nhac_Khong_Loi", PL_TITLE, "", cache=cache)
    if not pl_id:
        print(f"[{label}] Không tạo/lấy được playlist {PL_TITLE}")
        return
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    up_pl = ((ch.get("items") or [{}])[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or "")
    if not up_pl:
        return
    seen_keys = set()
    added = 0
    page_token = None
    scanned = 0
    while scanned < 100:
        res = yt.playlistItems().list(part="snippet", playlistId=up_pl, maxResults=50, pageToken=page_token).execute()
        for it in res.get("items", []):
            scanned += 1
            sn = it.get("snippet") or {}
            vid = (sn.get("resourceId") or {}).get("videoId") or ""
            title = sn.get("title") or ""
            desc = sn.get("description") or ""
            if not vid or not is_instrumental(title, desc):
                continue
            tk = norm_track_key(title)
            if tk in seen_keys:
                print(f"[{label}] Bỏ qua bản trùng giai điệu/tên: {title} ({vid})")
                continue
            seen_keys.add(tk)
            try:
                gds.add_to_playlist(yt, pl_id, vid)
            except Exception as _err:
                print("Skip", vid, _err)
            added += 1
            print(f"[{label}] Đã đưa vào '{pl_title}': {title} ({vid})")
        page_token = res.get("nextPageToken")
        if not page_token:
            break
    print(f"[{label}] Hoàn tất đồng bộ {added} bài nhạc không lời độc bản vào '{pl_title}' ({pl_id}).")

def main():
    yt1 = None
    yt2 = None
    try:
        creds1 = gds.load_creds("token_youtube.json", "YOUTUBE_TOKEN_JSON")
        yt1 = gds.build("youtube", "v3", credentials=creds1)
    except Exception as e:
        print(f"[YT1 WARN] {e}")
    try:
        creds2 = gds.load_creds("token_youtube_2.json", "YOUTUBE_TOKEN_2_JSON")
        yt2 = gds.build("youtube", "v3", credentials=creds2)
    except Exception as e:
        print(f"[YT2 INFO] Không có kênh 2 hoặc chưa cấu hình: {e}")
    sync_channel(yt1, "YT1")
    sync_channel(yt2, "YT2")

if __name__ == "__main__":
    main()
