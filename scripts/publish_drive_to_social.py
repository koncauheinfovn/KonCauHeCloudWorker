#!/usr/bin/env python3
"""Tự động tải video Kỳ 1 từ Google Drive, đăng YouTube 16:9 (kèm Thumbnail + tự tạo/gắn
Danh sách phát 'Tiểu thuyết Điều Cha ông không thể ngờ tới') và đăng 9:16 lên 2 Trang Facebook
(Kon Cau He & DÀ DỜNG) theo chuẩn Resumable Chunked Upload."""
import io, json, os, re, tempfile, requests
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

BASE = Path("/home/its/KonCauHeAuto")
FOLDERS = {
    "yt": "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB",
    "fb": "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD",
    "thumb": "1ONF7bAYFTeBVRN2DPK4CzhEVvql0Cc0q",
    "post": "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT",
}
FB_PAGES = [
    ("Kon Cau He", "1316484128206807", "FB_TOKEN_KONCAUHE"),
    ("DÀ DỜNG", "1206117449254754", "FB_TOKEN_DADONG"),
]
PLAYLIST_TITLE = "Tiểu thuyết Điều Cha ông không thể ngờ tới"
TARGET_KEY = "Dieu_Cha_Ong_Khong_The_Ngo_Toi_Ky1"


def load_creds(env_key: str, fallback_file: Path):
    if os.environ.get(env_key):
        creds = Credentials.from_authorized_user_info(json.loads(os.environ[env_key]))
    else:
        creds = Credentials.from_authorized_user_file(str(fallback_file))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def find_latest_file(drive, folder_id: str, keyword: str):
    q = f"'{folder_id}' in parents and name contains '{keyword}' and trashed=false"
    res = drive.files().list(q=q, orderBy="modifiedTime desc", pageSize=5, fields="files(id,name,mimeType)").execute()
    files = res.get("files", [])
    return files[0] if files else None


def download_drive_file(drive, file_meta, dest_path: Path):
    if file_meta["mimeType"] == "application/vnd.google-apps.document":
        req = drive.files().export_media(fileId=file_meta["id"], mimeType="text/plain")
    else:
        req = drive.files().get_media(fileId=file_meta["id"])
    with open(dest_path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = dl.next_chunk()
    return dest_path


def parse_posts(post_text: str):
    parts = re.split(r"={20,}\s*\[FACEBOOK 9:16[^\]]*\]\s*={20,}", post_text)
    yt_raw = re.sub(r"={20,}\s*\[YOUTUBE 16:9[^\]]*\]\s*={20,}", "", parts[0]).strip()
    fb_raw = parts[1].strip() if len(parts) > 1 else yt_raw
    yt_lines = [l.strip() for l in yt_raw.splitlines() if l.strip()]
    yt_title = yt_lines[0][:98]
    yt_desc = "\n".join(yt_lines[1:])
    return yt_title, yt_desc, fb_raw


def get_or_create_playlist(yt, title: str) -> str:
  #   req = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute()
  #   for item in req.get("items", []):
  #       if item["snippet"]["title"].strip().lower() == title.strip().lower():
  #           return item["id"] 
    target_key = _kch_norm_pl_key(title)
    best_id, best_count = "", -1
    page_token = None
    try:
        while True:
            req = yt.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50, pageToken=page_token).execute()
            for item in req.get("items", []):
                if _kch_norm_pl_key((item.get("snippet") or {}).get("title", "")) == target_key:
                    cnt = int((item.get("contentDetails") or {}).get("itemCount") or 0)
                    if cnt > best_count:
                        best_id, best_count = item["id"], cnt
            page_token = req.get("nextPageToken")
            if not page_token:
                break
    except Exception as e:
        print(f"[WARN] Could not list YouTube playlists: {e}")
        return ""
    if best_id:
        return best_id
    created = yt.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {"title": title, "description": f"Danh sách phát {title} — KONCAUHE.INFO.VN"},
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    return created["id"]


def publish_youtube(yt, video_path: Path, thumb_path: Path, title: str, desc: str):
    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": ["DieuChaOngKhongTheNgoToi", "KonCauHe", "VanHoaTayNguyen", "NguoiKHo", "AudioStory"],
            "categoryId": "22",
            "defaultLanguage": "vi",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  [YouTube] Đang tải lên: {int(status.progress() * 100)}%", flush=True)
    vid_id = resp["id"]
    print(f"  [YouTube OK] https://youtu.be/{vid_id}")

    if thumb_path and thumb_path.exists():
        yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(str(thumb_path), mimetype="image/jpeg")).execute()
        print("  [YouTube] Đã gắn Thumbnail 16:9 thành công.")

    pl_id = get_or_create_playlist(yt, PLAYLIST_TITLE)
    yt.playlistItems().insert(
        part="snippet",
        body={"snippet": {"playlistId": pl_id, "resourceId": {"kind": "youtube#video", "videoId": vid_id}}},
    ).execute()
    print(f"  [YouTube] Đã gắn vào danh sách phát: {PLAYLIST_TITLE} ({pl_id})")
    return vid_id


def publish_facebook_resumable(page_name: str, page_id: str, token: str, video_path: Path, description: str):
    file_size = video_path.stat().st_size
    url = f"https://graph-video.facebook.com/v20.0/{page_id}/videos"

    r1 = requests.post(url, data={"upload_phase": "start", "access_token": token, "file_size": file_size}, timeout=60).json()
    if "upload_session_id" not in r1:
        raise RuntimeError(f"FB start failed ({page_name}): {r1}")
    session_id = r1["upload_session_id"]
    start_offset = int(r1["start_offset"])
    end_offset = int(r1["end_offset"])

    with open(video_path, "rb") as f:
        while start_offset < file_size:
            f.seek(start_offset)
            chunk = f.read(end_offset - start_offset)
            r2 = requests.post(
                url,
                data={"upload_phase": "transfer", "access_token": token, "upload_session_id": session_id, "start_offset": start_offset},
                files={"video_file_chunk": ("chunk.mp4", chunk, "application/octet-stream")},
                timeout=180,
            ).json()
            if "start_offset" not in r2:
                raise RuntimeError(f"FB transfer failed ({page_name}): {r2}")
            start_offset = int(r2["start_offset"])
            end_offset = int(r2["end_offset"])
            print(f"  [FB {page_name}] {min(100, int(start_offset * 100 / file_size))}%", flush=True)

    title_line = description.splitlines()[0][:95]
    r3 = requests.post(
        url,
        data={"upload_phase": "finish", "access_token": token, "upload_session_id": session_id, "title": title_line, "description": description},
        timeout=60,
    ).json()
    print(f"  [FB {page_name} OK] {r3}")
    return r3



# === KCH_YT_UNIQUE_PLAYLIST_AND_PAIRED_SHORTS ===
def _kch_norm_pl_key(s: str) -> str:
    import unicodedata as _ud, re as _re
    s = _ud.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "D").encode("ascii", "ignore").decode("ascii")
    s = _re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


def _kch_detect_book_title(yt_title: str) -> str:
    import json as _json, os as _os, re as _re
    explicit_pl = (_os.environ.get("KCH_PLAYLIST_TITLE") or "").strip()
    raw = str(yt_title or "").strip()
    low = f"{raw} {explicit_pl}".lower()
    if any(k in low for k in ("hòa tấu", "hoa tau", "không lời", "khong loi", "instrumental")):
        return "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"
    if any(k in low for k in ("karaoke", "thánh ca", "thanh ca", "jongro", "jơngrơ")):
        return "Karaoke Thánh Ca K'Ho — KONCAUHE"
    if explicit_pl:
        return explicit_pl[:95]
    low = raw.lower()
    if any(k in low for k in ("hòa tấu", "hoa tau", "không lời", "khong loi", "instrumental")):
        return "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"
    if any(k in low for k in ("yalyau", "truyện cổ", "truyen co")):
        return "Yalyau — Truyện Cổ K'Ho & Tây Nguyên — KONCAUHE"
    is_book_ep = bool(_re.match(r"^(?:kỳ|ky|tập|tap)\s*\d+", raw, flags=_re.I)) or ("điều cha ông" in low) or ("dieu cha ong" in low)
    if is_book_ep:
        for fp in (BASE / "active_book_state.json", BASE / "data" / "active_book_state.json"):
            if fp.exists():
                try:
                    d = _json.loads(fp.read_text(encoding="utf-8"))
                    bt = (d.get("book_title") or d.get("title") or d.get("active_book_name") or "").strip()
                    if bt:
                        return bt[:95]
                except Exception:
                    pass
        t = _re.sub(r"^(?:kỳ|ky|tập|tap)\s*\d+\s*[:•\-—|]*\s*", "", raw, flags=_re.I)
        parts = _re.split(r"\s*[—|]\s*", t)
        return (parts[0] if parts and parts[0] else "KONCAUHE AudioStory").strip()[:95]
    return "Tản Văn & Văn Hóa Bản Địa — KONCAUHE"


def ensure_single_book_playlist(yt, book_title: str) -> str:
    """Tìm đúng 1 playlist đầu tiên & duy nhất cho nguồn sách; chưa có mới tạo 1 lần."""
    want_key = _kch_norm_pl_key(book_title)
    page_token = None
    while True:
        resp = yt.playlists().list(
            part="snippet",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        for pl in resp.get("items", []):
            pl_title = pl.get("snippet", {}).get("title", "")
            pl_key = _kch_norm_pl_key(pl_title)
            if pl_key == want_key or (len(want_key) >= 10 and (want_key in pl_key or pl_key in want_key)):
                print(f"  [YT Playlist REUSE] '{pl_title}' ({pl['id']})")
                return pl["id"]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    created = yt.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": book_title[:140],
                "description": f"Danh sách phát trọn bộ các kỳ xuất bản từ nguồn sách: {book_title} — KONCAUHE.INFO.VN",
            },
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    pl_id = created["id"]
    print(f"  [YT Playlist CREATED UNIQUE] '{book_title}' ({pl_id})")
    return pl_id


def add_video_to_playlist_once(yt, playlist_id: str, video_id: str):
    if not playlist_id or not video_id:
        return
    try:
        existing = yt.playlistItems().list(
            part="snippet",
            playlistId=playlist_id,
            videoId=video_id,
            maxResults=1,
        ).execute().get("items", [])
        if existing:
            return
        yt.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        print(f"  [YT Playlist ADD OK] video={video_id} -> playlist={playlist_id}")
    except Exception as e:
        print(f"  [YT Playlist ADD WARN] {e}")


def _kch_prepare_short_clip(src_9x16: Path, out_short: Path) -> Path:
    import subprocess as _sp
    try:
        pr = _sp.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(src_9x16)],
            capture_output=True, text=True, timeout=15,
        )
        dur = float((pr.stdout or "0").strip() or 0)
    except Exception:
        dur = 0.0
    if dur > 59.0:
        r = _sp.run(
            ["ffmpeg", "-y", "-i", str(src_9x16), "-t", "58", "-c", "copy", str(out_short)],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode == 0 and out_short.exists() and out_short.stat().st_size > 1024:
            return out_short
    return src_9x16


def _kch_build_short_metadata(yt_title: str, yt_desc: str, book_title: str, full_vid_id: str, playlist_id: str):
    base_title = str(yt_title or book_title).strip()
    # Bắt buộc tiêu đề Short có emoji nổi bật (không trùng nếu đã có emoji ở đầu)
    clean_base = re.sub(r"\s*#shorts\b", "", base_title, flags=re.I).strip()
    has_lead_emoji = bool(clean_base) and ord(clean_base[0]) > 0x2000
    prefix = "" if has_lead_emoji else "🎧🔥 "
    suffix = " #Shorts"
    max_core = max(10, 100 - len(prefix) - len(suffix))
    short_title = f"{prefix}{clean_base[:max_core].rstrip()}{suffix}"

    full_url = f"https://youtu.be/{full_vid_id}" if full_vid_id else ""
    pl_url = f"https://www.youtube.com/playlist?list={playlist_id}" if playlist_id else ""
    intro_body = str(yt_desc or "").strip()
    if len(intro_body) > 2500:
        intro_body = intro_body[:2500].rstrip() + "..."

    viral_hashtags = (
        "#Shorts #YouTubeShorts #SachNoi #AudioBook #AudioStory "
        "#VanHoaTayNguyen #KonCauHe #KhamPha #TriThuc #Trending #Viral"
    )
    parts = [f"🎧 {base_title}"]
    if full_url:
        parts.append(f"▶️ Xem trọn vẹn video đầy đủ 16:9 tại đây: {full_url}")
    if pl_url:
        parts.append(f"📚 Danh sách phát trọn bộ [{book_title}]: {pl_url}")
    parts.append(f"\n📖 Giới thiệu nguồn video & nội dung:\nNguồn tác phẩm: {book_title}\n{intro_body}")
    parts.append(f"\n🌐 Hệ thống xuất bản: https://koncauhe.info.vn\n\n{viral_hashtags}")
    return short_title, "\n".join(parts)


def publish_youtube_full_and_short(yt, ch_label: str, yt_vid: Path, fb_vid, th_img, yt_title: str, yt_desc: str, tmp_dir: Path):
    book_title = _kch_detect_book_title(yt_title)
    playlist_id = ""
    try:
        playlist_id = ensure_single_book_playlist(yt, book_title)
    except Exception as pe:
        print(f"  [{ch_label} Playlist WARN] {pe}")

    # 1. Xuất bản bản Full HD 16:9
    full_res = publish_youtube(yt, yt_vid, th_img, yt_title, yt_desc)
    full_vid_id = ""
    if isinstance(full_res, dict):
        full_vid_id = full_res.get("id", "")
    elif isinstance(full_res, str):
        full_vid_id = full_res
    if playlist_id and full_vid_id:
        add_video_to_playlist_once(yt, playlist_id, full_vid_id)

    # 2. Xuất bản kèm YouTube Short 9:16 gắn đủ link bản 16:9 + playlist + giới thiệu nguồn + hashtags viral
    if fb_vid and Path(fb_vid).exists():
        try:
            short_clip = _kch_prepare_short_clip(Path(fb_vid), tmp_dir / f"short_{ch_label}.mp4")
            s_title, s_desc = _kch_build_short_metadata(yt_title, yt_desc, book_title, full_vid_id, playlist_id)
            short_res = publish_youtube(yt, short_clip, None, s_title, s_desc)
            short_id = short_res.get("id", "") if isinstance(short_res, dict) else (short_res if isinstance(short_res, str) else "")
            print(f"  [{ch_label} SHORT 9:16 OK] id={short_id} -> linked full={full_vid_id}")
            if playlist_id and short_id:
                add_video_to_playlist_once(yt, playlist_id, short_id)
        except Exception as se:
            print(f"  [{ch_label} SHORT 9:16 WARN] {se}")
    else:
        print(f"  [{ch_label} SHORT 9:16 SKIP] Chưa có tệp 9:16 đi kèm.")


def main():
    drive = build("drive", "v3", credentials=load_creds("GDRIVE_TOKEN_JSON", BASE / "gdrive_token.json"))
    yt = build("youtube", "v3", credentials=load_creds("YOUTUBE_TOKEN_JSON", BASE / "youtube_token.json"))

    yt_meta = find_latest_file(drive, FOLDERS["yt"], TARGET_KEY)
    fb_meta = find_latest_file(drive, FOLDERS["fb"], TARGET_KEY)
    th_meta = find_latest_file(drive, FOLDERS["thumb"], TARGET_KEY)
    po_meta = find_latest_file(drive, FOLDERS["post"], TARGET_KEY)

    if not po_meta:
        raise RuntimeError("Không tìm thấy bài đăng Kỳ 1 trong 04_Posts_Descriptions.")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        post_txt = download_drive_file(drive, po_meta, tmp_dir / "post.txt").read_text(encoding="utf-8")
        yt_title, yt_desc, fb_desc = parse_posts(post_txt)

        fb_vid_shared = download_drive_file(drive, fb_meta, tmp_dir / fb_meta["name"]) if fb_meta else None
        if yt_meta:
            yt_vid = download_drive_file(drive, yt_meta, tmp_dir / yt_meta["name"])
            th_img = download_drive_file(drive, th_meta, tmp_dir / "thumb.jpg") if th_meta else None
            publish_youtube_full_and_short(yt, "YT1_TruyenCo", yt_vid, fb_vid_shared, th_img, yt_title, yt_desc, tmp_dir)
            try:
                if os.environ.get("YOUTUBE_TOKEN_2_JSON", "").strip() or (BASE / "token_youtube_2.json").exists():
                    yt2 = build("youtube", "v3", credentials=load_creds("YOUTUBE_TOKEN_2_JSON", BASE / "token_youtube_2.json"))
                    publish_youtube_full_and_short(yt2, "YT2_GiuaDaiNgan", yt_vid, fb_vid_shared, th_img, yt_title, yt_desc, tmp_dir)
            except Exception as _yt2_e:
                print(f"  [YT2 GiuaDaiNgan WARN] {_yt2_e}")
        else:
            print("Chưa có video 16:9 trên 01_YouTube_16x9 (hãy chạy push_to_drive_resumable.py trước).")

        if fb_meta:
            fb_vid = download_drive_file(drive, fb_meta, tmp_dir / fb_meta["name"])
            for page_name, page_id, env_name in FB_PAGES:
                token = os.environ.get(env_name, "").strip()
                if not token:
                    print(f"Bỏ qua {page_name}: thiếu biến môi trường {env_name}")
                    continue
                publish_facebook_resumable(page_name, page_id, token, fb_vid, fb_desc)
        else:
            print("Chưa có video 9:16 trên 02_Facebook_9x16.")


if __name__ == "__main__":
    main()
