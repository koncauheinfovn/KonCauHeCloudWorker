import time
#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

"""
Bộ định tuyến Danh sách phát YouTube cho KONCAUHE_YT_FB:
- CHỈ áp dụng cho video do hệ thống tự động đăng lên (tuyệt đối KHÔNG quét hay đụng vào video cũ/cá nhân trên kênh).
- Loạt 'Điều Cha Ông Không Thể Ngờ Tới' -> luôn vào danh sách 'Tiểu thuyết Điều Cha ông không thể ngờ tới'.
- Loạt video / tác phẩm mới khác -> tự động tạo 1 danh sách phát riêng mới cho loạt đó.
"""
import json
import os
import re
from pathlib import Path
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

BASE_DIR = Path("/home/its/KonCauHeAuto")
SPREADSHEET_ID = "1cthpnbwCyec_bkC38hxTWcnYpLgnJLdxV6S8io-cY0M"
DEFAULT_SERIES_TITLE = "Tiểu thuyết Điều Cha ông không thể ngờ tới"


def get_creds(filename: str) -> Credentials:
    p = BASE_DIR / filename
    creds = Credentials.from_authorized_user_file(str(p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        p.write_text(creds.to_json(), encoding="utf-8")
    return creds


def get_yt_service():
    for name in ("token_youtube_playlist.json", "token_youtube.json"):
        if (BASE_DIR / name).exists():
            return build("youtube", "v3", credentials=get_creds(name))
    raise FileNotFoundError("Thiếu token_youtube_playlist.json hoặc token_youtube.json")


def list_all_playlists(yt) -> list[dict]:
    items, token = [], None
    while True:
        res = yt.playlists().list(part="snippet,status", mine=True, maxResults=50, pageToken=token).execute()
        items.extend(res.get("items", []))
        token = res.get("nextPageToken")
        if not token:
            break
    return items


def infer_playlist_for_uploaded_video(video_title: str, video_desc: str, existing_titles: list[str]) -> tuple[str, str]:
    joined = f"{video_title} {video_desc}".lower()
    if "điều cha ông" in joined or "dieu_cha_ong" in joined or "dieu cha ong" in joined:
        return (
            DEFAULT_SERIES_TITLE,
            "Trọn bộ AudioStory tiểu thuyết Điều Cha Ông Không Thể Ngờ Tới trên KONCAUHE.INFO.VN — "
            "Git kah tơngai, git kis sơnrài (Biết nhớ thời gian, biết sống với hoài niệm).\n\n"
            "Mời quý khán thính giả đăng ký kênh và truy cập https://koncauhe.info.vn để đón nghe trọn bộ.\n\n"
            "#DieuChaOngKhongTheNgoToi #KonCauHe #AudioStory #TieuThuyetTayNguyen #VanHoaBanDia #NguoiKHo",
        )

    # Với loạt video / tác phẩm mới khác: dùng AI phân tích để ghép đúng danh sách loạt đó hoặc tạo danh sách riêng mới
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key and (BASE_DIR / ".env").exists():
        for ln in (BASE_DIR / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.strip().startswith("GEMINI_API_KEY="):
                api_key = ln.split("=", 1)[1].strip().strip('"').strip("'")
                break

    if api_key:
        prompt = (
            f"Các danh sách phát hiện có trên kênh: {json.dumps(existing_titles, ensure_ascii=False)}\n"
            f"Tiêu đề video hệ thống vừa đăng: {video_title}\n"
            f"Mô tả: {video_desc[:400]}\n\n"
            "Nếu video thuộc cùng một loạt sách/chủ đề với 1 danh sách hiện có, chọn ĐÚNG tên danh sách đó. "
            "Nếu đây là một loạt sách/chủ đề MỚI KHÁC, hãy tạo tên danh sách phát riêng mới bằng tiếng Việt (tối đa 75 ký tự) "
            "và mô tả công khai kèm hashtags cho KONCAUHE.INFO.VN (không dùng 'độc giả' hay 'dân tộc thiểu số').\n"
            'Chỉ trả về JSON: {"title": "...", "description": _kch_with_ai_disclosure("...")}'
        )
        for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.5-flash-lite"):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json={"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                    timeout=20,
                )
                if r.status_code == 200:
                    raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
                    d = json.loads(raw)
                    if d.get("title"):
                        return d["title"].strip()[:95], d.get("description", "").strip()
            except Exception:
                continue

    # Fallback tách tên loạt/sách từ tiêu đề mới (không bao giờ gộp bừa vào Điều Cha Ông)
    clean = re.sub(r"^\s*\d+[\.\-\)]\s*", "", video_title).strip()
    series = re.split(r"\s*[–—\-:|]\s*(?:Kỳ|Tập|Phần|Chương|Truyện)\b", clean, maxsplit=1, flags=re.I)[0].strip()
    pl_title = series[:85] if len(series) >= 5 else f"KONCAUHE • {clean[:65]}"
    pl_desc = (
        f"Danh sách phát {pl_title} trên KONCAUHE.INFO.VN.\n\n"
        "Mời quý khán thính giả đăng ký kênh và truy cập https://koncauhe.info.vn để đón nghe trọn bộ.\n\n"
        "#KonCauHe #AudioStory #VanHoaBanDia #NguoiKHo #TayNguyen"
    )
    return pl_title, pl_desc


def route_video_to_playlist(yt, video_id: str, video_title: str, video_desc: str = "") -> str:
    playlists = list_all_playlists(yt)
    by_lower = {p["snippet"]["title"].strip().lower(): p["id"] for p in playlists}
    existing_titles = [p["snippet"]["title"].strip() for p in playlists]

    pl_title, pl_desc = infer_playlist_for_uploaded_video(video_title, video_desc, existing_titles)
    pl_id = by_lower.get(pl_title.lower())

    if not pl_id:
        created = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {"title": pl_title, "description": _kch_with_ai_disclosure(pl_desc), "defaultLanguage": "vi"},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        pl_id = created["id"]
        print(f"[TẠO DANH SÁCH PHÁT MỚI] {pl_title} ({pl_id})")
        time.sleep(3.5)  # KCH_V82_PL_PROPAGATION_WAIT

    # KCH_V82_PL_RETRY_START
    exists = None
    for _attempt in range(4):
        try:
            exists = yt.playlistItems().list(part="snippet", playlistId=pl_id, videoId=video_id, maxResults=5).execute().get("items")
            break
        except Exception as _pl_err:
            if _attempt < 3 and ('404' in str(_pl_err) or 'playlistNotFound' in str(_pl_err)):
                time.sleep(3.0)
            else:
                print(f'[PLAYLIST WARN] Bo qua gan playlist sau {_attempt+1} lan thu: {_pl_err}')
                return pl_id
    # KCH_V82_PL_RETRY_END
    if not exists:
        yt.playlistItems().insert(
            part="snippet",
            body={"snippet": {"playlistId": pl_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
        ).execute()
        print(f"[ĐÃ ĐƯA VÀO DANH SÁCH] {video_id} -> {pl_title}")
    else:
        print(f"[ĐÃ NẰM SẴN TRONG DANH SÁCH] {video_id} -> {pl_title}")
    return pl_id


def fix_only_dieu_cha_ong_from_queue():
    """CHỈ kiểm tra các video Điều Cha Ông đã đăng trong VIDEO_QUEUE, không đụng video nào khác trên kênh."""
    yt = get_yt_service()
    sheets = build("sheets", "v4", credentials=get_creds("token_drive_sheets.json"))
    rows = sheets.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range="VIDEO_QUEUE!A2:M200").execute().get("values", [])
    found = 0
    for row in rows:
        line = " ".join(row)
        if not any(k in line.lower() for k in ("dieu_cha_ong", "điều cha ông")):
            continue
        m = re.search(r"(?:youtu\.be/|youtube\.com/watch\?v=)([A-Za-z0-9_\-]{11})", line)
        if not m:
            continue
        vid = m.group(1)
        found += 1
        route_video_to_playlist(yt, vid, "Điều Cha Ông Không Thể Ngờ Tới", line)
    print(f"Hoàn tất: đã kiểm tra & xếp đúng {found} video thuộc loạt Điều Cha Ông từ VIDEO_QUEUE (không đụng video khác).")


if __name__ == "__main__":
    fix_only_dieu_cha_ong_from_queue()
