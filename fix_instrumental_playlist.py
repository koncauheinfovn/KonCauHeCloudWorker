
KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import base64, json, os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

PLAYLIST_TITLE = "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"
PLAYLIST_DESC = (
    "Tuyển tập các bản Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời độc bản "
    "(đàn T'rưng, sáo trúc, đàn đá, cồng chiêng, trống Hơgơr) giúp quý khán thính giả "
    "lắng đọng tâm hồn, tĩnh tâm và cầu nguyện mỗi ngày."
)
EXPLICIT_IDS = ["HjcHUJG-s4U", "V47fnUpBSQU", "S1STkDLSw7U", "eqIAzYK4CQE"]
KEYWORDS = (
    "hòa tấu nhạc cụ tây nguyên không lời",
    "nhạc không lời hòa tấu tây nguyên",
    "hòa tấu cồng chiêng",
    "bình minh đại ngàn",
    "âm vang cồng chiêng",
)

def load_creds(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        info = json.loads(raw)
    except Exception:
        info = json.loads(base64.b64decode(raw).decode("utf-8"))
    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds

def sync_channel(label: str, env_key: str, include_explicit: bool):
    creds = load_creds(os.environ.get(env_key, ""))
    if not creds:
        print(f"[{label}] Khong co secret {env_key}, bo qua.")
        return
    yt = build("youtube", "v3", credentials=creds)

    pls = []
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req:
        res = req.execute()
        pls.extend(res.get("items", []))
        req = yt.playlists().list_next(req, res)

    target_pl = None
    for pl in pls:
        if pl["snippet"]["title"].strip().lower() == PLAYLIST_TITLE.lower():
            target_pl = pl["id"]
            break

    if not target_pl:
        created = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {"title": PLAYLIST_TITLE, "description": _kch_with_ai_disclosure(PLAYLIST_DESC)},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        target_pl = created["id"]
        print(f"[{label}] Da tao moi Playlist: {PLAYLIST_TITLE} ({target_pl})")
    else:
        print(f"[{label}] Da tim thay Playlist: {PLAYLIST_TITLE} ({target_pl})")

    existing = set()
    req = yt.playlistItems().list(part="snippet", playlistId=target_pl, maxResults=50)
    while req:
        res = req.execute()
        for it in res.get("items", []):
            existing.add(it["snippet"]["resourceId"]["videoId"])
        req = yt.playlistItems().list_next(req, res)

    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    uploads_pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    matched = {}
    res = yt.playlistItems().list(part="snippet", playlistId=uploads_pl, maxResults=50).execute()
    for it in res.get("items", []):
        vid = it["snippet"]["resourceId"]["videoId"]
        title = it["snippet"]["title"]
        if any(k in title.lower() for k in KEYWORDS):
            matched[vid] = title

    if include_explicit:
        for vid in EXPLICIT_IDS:
            matched.setdefault(vid, vid)

    added = 0
    for vid, title in matched.items():
        if vid in existing:
            continue
        try:
            yt.playlistItems().insert(
                part="snippet",
                body={
                    "snippet": {
                        "playlistId": target_pl,
                        "resourceId": {"kind": "youtube#video", "videoId": vid},
                    }
                },
            ).execute()
            added += 1
            print(f"[{label}] + Da them vao Playlist nhac khong loi: {vid} ({title})")
        except Exception as e:
            print(f"[{label}] WARN khong them duoc {vid}: {e}")

    removed = 0
    for pl in pls:
        pid = pl["id"]
        if pid == target_pl:
            continue
        res = yt.playlistItems().list(part="id,snippet", playlistId=pid, maxResults=50).execute()
        for it in res.get("items", []):
            vid = it["snippet"]["resourceId"]["videoId"]
            title = it["snippet"]["title"]
            if vid in matched or any(k in title.lower() for k in KEYWORDS):
                try:
                    yt.playlistItems().delete(id=it["id"]).execute()
                    removed += 1
                    print(f"[{label}] - Da go {vid} khoi Playlist nham: {pl['snippet']['title']}")
                except Exception as e:
                    print(f"[{label}] WARN khong go duoc {vid}: {e}")

    print(f"[{label}] HOAN TAT: +{added} video moi, -{removed} video gan nham. Link: https://www.youtube.com/playlist?list={target_pl}")

if __name__ == "__main__":
    sync_channel("Kenh 1 - Truyen co", "YOUTUBE_TOKEN_JSON", True)
    sync_channel("Kenh 2 - Giua Dai Ngan", "YOUTUBE_TOKEN_2_JSON", False)
