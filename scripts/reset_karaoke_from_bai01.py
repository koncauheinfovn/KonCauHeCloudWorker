import base64
import json
import os
import re
import unicodedata
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


def fold(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", s).strip().lower()


def load_creds(raw_val: str):
    raw_val = (raw_val or "").strip()
    if not raw_val:
        return None
    try:
        data = json.loads(raw_val)
    except Exception:
        try:
            data = json.loads(base64.b64decode(raw_val).decode("utf-8"))
        except Exception:
            return None
    if not isinstance(data, dict):
        return None
    creds = Credentials.from_authorized_user_info(data)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def is_karaoke_title(t: str) -> bool:
    f = fold(t)
    return any(k in f for k in ("karaoke", "jongro yang", "ca tung chua"))


def reset_channel_karaoke(env_name: str):
    creds = load_creds(os.environ.get(env_name, ""))
    if not creds:
        print(f"[{env_name}] Skip (no token).")
        return
    yt = build("youtube", "v3", credentials=creds)

    # 1. Tim tat ca playlist Karaoke / Jongro Yang
    playlists = []
    pt = None
    while True:
        resp = yt.playlists().list(part="snippet,contentDetails,status", mine=True, maxResults=50, pageToken=pt).execute()
        playlists.extend(resp.get("items", []))
        pt = resp.get("nextPageToken")
        if not pt:
            break

    k_pls = [pl for pl in playlists if is_karaoke_title((pl.get("snippet") or {}).get("title", ""))]
    print(f"[{env_name}] Found {len(k_pls)} Karaoke playlist(s).")

    # 2. Xoa cac video Karaoke cu ben trong cac playlist Karaoke (chi xoa video co tu khoa Karaoke/Jongro Yang)
    deleted_vids = set()
    for pl in k_pls:
        pl_id = pl["id"]
        vpt = None
        while True:
            resp = yt.playlistItems().list(part="snippet,contentDetails", playlistId=pl_id, maxResults=50, pageToken=vpt).execute()
            for it in resp.get("items", []):
                vid = (it.get("contentDetails") or {}).get("videoId")
                vtitle = (it.get("snippet") or {}).get("title", "")
                if vid and vid not in deleted_vids and is_karaoke_title(vtitle):
                    try:
                        yt.videos().delete(id=vid).execute()
                        deleted_vids.add(vid)
                        print(f"  x Deleted old Karaoke video {vid} | {vtitle}")
                    except Exception as e:
                        print(f"  ! Skip/already deleted {vid}: {e}")
            vpt = resp.get("nextPageToken")
            if not vpt:
                break

    # 3. Giu lai dung 1 playlist Karaoke chuan, xoa cac playlist Karaoke trung lap
    canonical_title = "JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 3) | Karaoke Thánh Ca K'Ho"
    canonical_desc = (
        "Trọn bộ Karaoke Thánh Ca tiếng K'Ho từ tuyển tập Jơngrơ Yàng – Ca Tụng Chúa (Tập 3) "
        "trên KONCAUHE.INFO.VN. Nhạc sống đa nhạc cụ kết hợp nhạc cụ Tây Nguyên, chữ chạy khớp từng nốt từ bản nhạc gốc."
    )
    if k_pls:
        master = k_pls[0]
        yt.playlists().update(
            part="snippet,status",
            body={
                "id": master["id"],
                "snippet": {"title": canonical_title, "description": canonical_desc},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        print(f"[{env_name}] MASTER KARAOKE PLAYLIST RESET: {master['id']} -> {canonical_title}")
        for dup in k_pls[1:]:
            yt.playlists().delete(id=dup["id"]).execute()
            print(f"  x Deleted extra Karaoke playlist {dup['id']}")
    else:
        created = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {"title": canonical_title, "description": canonical_desc},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        print(f"[{env_name}] CREATED FRESH KARAOKE PLAYLIST: {created['id']} -> {canonical_title}")


if __name__ == "__main__":
    for k in ("YOUTUBE_TOKEN_JSON", "YOUTUBE_TOKEN_2_JSON"):
        reset_channel_karaoke(k)
