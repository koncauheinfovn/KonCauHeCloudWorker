import base64
import json
import os
import re
import unicodedata
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


def strip_accents(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", s).strip().lower()


def load_creds(raw_val: str):
    raw_val = (raw_val or "").strip()
    if not raw_val:
        return None
    data = None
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


def list_all_playlists(yt):
    items = []
    page_token = None
    while True:
        resp = yt.playlists().list(
            part="snippet,contentDetails,status",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        items.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items


def list_playlist_video_ids(yt, playlist_id: str):
    vids = []
    page_token = None
    while True:
        resp = yt.playlistItems().list(
            part="contentDetails,snippet",
            playlistId=playlist_id,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        for it in resp.get("items", []):
            vid = (it.get("contentDetails") or {}).get("videoId")
            if vid:
                vids.append(vid)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return vids


def merge_for_channel(env_name: str, target_phrase: str):
    raw = os.environ.get(env_name, "")
    creds = load_creds(raw)
    if not creds:
        print(f"[{env_name}] Skip (no valid token).")
        return

    yt = build("youtube", "v3", credentials=creds)
    playlists = list_all_playlists(yt)
    needle = strip_accents(target_phrase)

    matched = [
        pl for pl in playlists
        if needle in strip_accents((pl.get("snippet") or {}).get("title", ""))
    ]
    print(f"[{env_name}] Found {len(matched)} matching playlist(s) for '{target_phrase}'.")
    for pl in matched:
        sn = pl.get("snippet") or {}
        cnt = (pl.get("contentDetails") or {}).get("itemCount", 0)
        print(f"  - {pl['id']} | videos={cnt} | title={sn.get('title')}")

    if len(matched) < 2:
        print(f"[{env_name}] Nothing to merge.")
        return

    # Giu danh sach co nhieu video nhat lam danh sach goc
    matched.sort(
        key=lambda pl: (
            (pl.get("contentDetails") or {}).get("itemCount", 0),
            len((pl.get("snippet") or {}).get("description", "")),
        ),
        reverse=True,
    )
    master = matched[0]
    duplicates = matched[1:]
    master_id = master["id"]
    master_title = (master.get("snippet") or {}).get("title", "")
    master_vids = set(list_playlist_video_ids(yt, master_id))
    print(f"[{env_name}] MASTER KEPT: {master_id} ({master_title}) | existing videos={len(master_vids)}")

    for dup in duplicates:
        dup_id = dup["id"]
        dup_title = (dup.get("snippet") or {}).get("title", "")
        dup_vids = list_playlist_video_ids(yt, dup_id)
        moved = 0
        all_safe = True
        for vid in dup_vids:
            if vid in master_vids:
                continue
            try:
                yt.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": master_id,
                            "resourceId": {"kind": "youtube#video", "videoId": vid},
                        }
                    },
                ).execute()
                master_vids.add(vid)
                moved += 1
                print(f"  + Moved video {vid} -> master {master_id}")
            except Exception as e:
                print(f"  ! Failed moving {vid} from {dup_id}: {e}")
                all_safe = False

        if all_safe:
            yt.playlists().delete(id=dup_id).execute()
            print(f"  x Deleted duplicate playlist {dup_id} ({dup_title}) | moved={moved}")
        else:
            print(f"  ! Kept {dup_id} because at least one video failed to move.")

    print(f"[{env_name}] DONE. Master {master_id} now has {len(master_vids)} unique video(s).")


if __name__ == "__main__":
    phrase = os.environ.get("TARGET_PHRASE", "Điều Cha Ông Không Thể Ngờ Tới")
    for env_key in ("YOUTUBE_TOKEN_JSON", "YOUTUBE_TOKEN_2_JSON"):
        merge_for_channel(env_key, phrase)
