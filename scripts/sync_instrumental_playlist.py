
KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import os
import sys
import time
import unicodedata
from googleapiclient.discovery import build

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import github_drive_to_social as gds

PLAYLIST_TITLE = "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"
PLAYLIST_DESC = (
    "Tuyển tập những bản hòa tấu nhạc cụ Tây Nguyên không lời độc bản từ KONCAUHE.INFO.VN. "
    "Mỗi tác phẩm là một giai điệu riêng biệt, không trùng lặp."
)


def strip_accents(text):
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def is_valid_instrumental_16x9(title):
    low = (title or "").lower()
    norm = strip_accents(title)
    if "#shorts" in low or "shorts" in norm:
        return False
    has_inst = ("không lời" in low) or ("hòa tấu" in low) or ("instrumental" in low)
    if not has_inst:
        return False
    if "dam bo" in norm or "ky " in norm:
        return False
    return True


def track_signature(title):
    norm = strip_accents(title)
    for key in [
        "ai ton minh len",
        "am vang cong chieng",
        "binh minh dai ngan",
        "buoc chan nguoi gieo giong",
        "ai la anh em toi",
        "ai muon theo ta",
        "bep lua cao nguyen",
    ]:
        if key in norm:
            return key
    tokens = [w for w in "".join(c if c.isalnum() else " " for c in norm).split() if len(w) > 2]
    stop = {"nhac", "khong", "loi", "hoa", "tau", "tay", "nguyen", "koncauhe", "info", "konc", "koncau", "cu", "dieu", "cha", "ong", "the", "ngo", "toi", "bai"}
    core = [w for w in tokens if w not in stop]
    return " ".join(core[:5]) or norm[:40]


def list_all_playlist_items(yt, playlist_id):
    items = []
    page_token = None
    while True:
        resp = yt.playlistItems().list(
            part="id,snippet",
            playlistId=playlist_id,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        items.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items



def get_or_create_playlist(yt, title, desc):
    page_token = None
    while True:
        resp = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page_token).execute()
        for item in resp.get("items", []):
            if (item.get("snippet", {}).get("title") or "").strip() == title.strip():
                return item["id"]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    created = yt.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {"title": title, "description": _kch_with_ai_disclosure(desc), "defaultLanguage": "vi"},
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    return created["id"]

def sync_channel(yt, label):
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    uploads_id = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    all_uploads = list_all_playlist_items(yt, uploads_id)

    pl_id = get_or_create_playlist(yt, PLAYLIST_TITLE, PLAYLIST_DESC)
    time.sleep(3)

    chosen_by_sig = {}
    for it in all_uploads:
        sn = it.get("snippet", {})
        title = sn.get("title", "")
        vid = sn.get("resourceId", {}).get("videoId", "")
        if not vid or not is_valid_instrumental_16x9(title):
            continue
        sig = track_signature(title)
        if sig not in chosen_by_sig:
            chosen_by_sig[sig] = (vid, title)

    keep_ids = {v for v, _ in chosen_by_sig.values()}

    existing_items = list_all_playlist_items(yt, pl_id)
    existing_vids = set()
    for it in existing_items:
        item_id = it.get("id")
        sn = it.get("snippet", {})
        vid = sn.get("resourceId", {}).get("videoId", "")
        title = sn.get("title", "")
        if vid not in keep_ids or vid in existing_vids:
            yt.playlistItems().delete(id=item_id).execute()
            print(f"[{label}] Removed invalid/duplicate: {title} ({vid})")
        else:
            existing_vids.add(vid)

    for sig, (vid, title) in chosen_by_sig.items():
        if vid not in existing_vids:
            try:
                gds.add_to_playlist(yt, pl_id, vid)
                print(f"[{label}] Added unique 16:9 [{sig}]: {title} ({vid})")
            except Exception as err:
                print(f"[{label}] Skip {vid}: {err}")

    print(f"[{label}] Done: {len(keep_ids)} unique 16:9 tracks in {PLAYLIST_TITLE} ({pl_id})")


def main():
    c1 = gds.load_creds("token_youtube.json", "YOUTUBE_TOKEN_JSON")
    if c1:
        sync_channel(build("youtube", "v3", credentials=c1), "YT1")
    c2 = gds.load_creds("token_youtube_2.json", "YOUTUBE_TOKEN_2_JSON")
    if c2:
        sync_channel(build("youtube", "v3", credentials=c2), "YT2")


if __name__ == "__main__":
    main()
