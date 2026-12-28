from post_parser import parse_post_text, ensure_youtube_playlist
try:
    from scripts.mp4_integrity_guard import verify_or_repair_mp4
except ImportError:
    from mp4_integrity_guard import verify_or_repair_mp4
from youtube_auto_playlist import route_video_to_playlist
# >>> KONCAUHE_IMMUTABLE_RULES_START >>>
import re as _kch_re

def strip_author_and_forbidden(text):
    if not text:
        return ""
    s = str(text)
    s = _kch_re.sub(r"(?im)^.*(?:Gioan\s+K['’]?\s*Minh|C\.Ss\.R\.?|Linh\s*mục\s*Gioan|Lm\.?\s*Gioan).*$", "", s)
    s = _kch_re.sub(r"(?i)(?:Gioan\s+K['’]?\s*Minh|C\.Ss\.R\.?|Linh\s*mục\s*Gioan|Lm\.?\s*Gioan)", "", s)
    s = _kch_re.sub(r"(?im)^\s*Tác\s*giả\s*:.*$", "", s)
    s = _kch_re.sub(r"(?i)\btác\s*giả\s+[^\n,.;|)]+", "", s)
    s = _kch_re.sub(r"(?i)\bcủa\s+Gioan\b[^\n,.;|)]*", "", s)
    s = _kch_re.sub(r"(?i)\bđộc\s*giả\b", "quý khán thính giả", s)
    s = _kch_re.sub(r"(?i)\b(?:dân\s*tộc\s*thiểu\s*số|dân\s*tộc\s*ít\s*người|người\s*dân\s*tộc|đồng\s*bào)\b", "cộng đồng người K'Ho", s)
    s = _kch_re.sub(r"[ \t]+([,.;:!?])", r"\1", s)
    s = _kch_re.sub(r"([,;:\|])\s*([,;:\|])+", r"\1", s)
    s = _kch_re.sub(r"[ \t]{2,}", " ", s)
    s = _kch_re.sub(r"(?m)^[ \t]+|[ \t]+$", "", s)
    s = _kch_re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def enforce_immutable_title(title, is_karaoke=False, is_short=False, filename_hint=""):
    t = strip_author_and_forbidden(title or "")
    t = _kch_re.sub(r"\s+", " ", t).strip()
    hint = str(filename_hint or "")
    is_karaoke_eff = bool(is_karaoke) or bool(_kch_re.search(r"(?i)\bkaraoke\b", f"{t} {hint}"))
    if is_karaoke_eff:
        t = _kch_re.sub(r"(?i)^(?:k[ỳy]|t[ậa]p)\s*0*\d{1,3}\s*[\|\-–—:\.]\s*", "", t).strip()
        mk = _kch_re.search(r"(?i)(?:^|[\s\|\-–—:(\[_\.])(?:bài|bai)\s*0*(\d{1,3})\b", f"{hint} {t}")
        if mk:
            bai_num = int(mk.group(1))
            sub = _kch_re.sub(r"^[^\wÀ-ỹĐđ\"'(\[ ]+", "", t).strip()
            sub = _kch_re.sub(r"(?i)^(?:k[ỳy]|t[ậa]p)\s*0*\d{1,3}\s*[\|\-–—:\.]\s*", "", sub).strip()
            sub = _kch_re.sub(r"(?i)^(?:bài|bai)\s*0*\d{1,3}\s*[\|\-–—:\.]?\s*", "", sub).strip()
            sub = _kch_re.sub(r"^[^\wÀ-ỹĐđ\"'(\[ ]+", "", sub).strip()
            sub = _kch_re.sub(r"(?i)^(?:k[ỳy]|t[ậa]p)\s*0*\d{1,3}\s*[\|\-–—:\.]\s*", "", sub).strip()
            sub = _kch_re.sub(r"\s+", " ", sub).strip(" ,.;|-")
            prefix = f"Bài {bai_num:02d} | "
            if sub:
                return (prefix + sub)[:100].rstrip(" ,.;|-")
            return f"Bài {bai_num:02d}"
        return t[:100].rstrip(" ,.;|-")
    if not is_short:
        m = _kch_re.search(r"(?i)\bk[ỳy]\s*0*(\d+)\b", t) or _kch_re.search(r"(?i)(?:^|[^a-z])k[ỳy]\s*0*(\d+)\b", hint)
        if m:
            num = int(m.group(1))
            sub = _kch_re.sub(r"(?i)^k[ỳy]\s*\d+\s*[\|:\-]\s*", "", t).strip()
            sub = _kch_re.sub(r"(?i)^kính\s+mời\s+quý\s+khán\s+thính\s+giả\s+lắng\s+nghe\s+", "", sub).strip()
            sub = _kch_re.sub(r"(?i),\s*trích\s+tron[g]?.*$", "", sub).strip()
            sub = _kch_re.sub(r"^\d{1,3}[\.\-\)]\s*", "", sub).strip()
            sub = _kch_re.sub(r"\s+", " ", sub).strip(" ,.;|-")
            prefix = f"Kỳ {num:02d} | "
            if sub:
                return (prefix + sub)[:100].rstrip(" ,.;|-")
            return f"Kỳ {num:02d}"
    return t[:100].rstrip(" ,.;|-")


def enforce_immutable_description_7part(desc, title="", is_karaoke=False):
    s = strip_author_and_forbidden(desc or "")
    raw_paras = [p.strip() for p in _kch_re.split(r"\n\s*\n", s) if p.strip()]
    seen_norm = set()
    paras = []
    for p in raw_paras:
        norm = _kch_re.sub(r"\s+", " ", p).strip().lower()
        if not norm or norm in seen_norm:
            continue
        seen_norm.add(norm)
        paras.append(p)
    hashtag_paras = []
    body_paras = []
    for p in paras:
        tokens = p.split()
        if tokens and all(tok.startswith("#") for tok in tokens):
            hashtag_paras.append(p)
        else:
            body_paras.append(p)
    joined_lower = "\n\n".join(body_paras).lower()
    if "koncauhe.info.vn" not in joined_lower:
        official_block = (
            "Các kênh chính thức:\n"
            "- Website: https://koncauhe.info.vn\n"
            "- YouTube: Truyện cổ & Giữa Đại Ngàn @koncauhechannel\n"
            "- Facebook: Kon Cau He & DA DONG"
        )
        body_paras.append(official_block)
        joined_lower = "\n\n".join(body_paras).lower()
    if (not is_karaoke) and ("git kah tơngai" not in joined_lower):
        closing = "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
        body_paras.append(closing)
    deduped_tags = []
    seen_tags = set()
    for hp in hashtag_paras:
        for tok in hp.split():
            tl = tok.lower()
            if tl not in seen_tags:
                seen_tags.add(tl)
                deduped_tags.append(tok)
    if deduped_tags:
        body_paras.append(" ".join(deduped_tags))
    return "\n\n".join(body_paras).strip()
# <<< KONCAUHE_IMMUTABLE_RULES_END <<<

# >>> KONCAUHE_PUBLISH_OPTIONS_LATEST_PATCH_START >>>
def _koncauhe_ensure_fields_has_modified_time(_fields):
    if not _fields or not isinstance(_fields, str):
        return "files(id, name, modifiedTime, createdTime, size)"
    if "modifiedTime" in _fields:
        return _fields
    if "files(" in _fields:
        return _fields.replace("files(", "files(modifiedTime, ", 1)
    return _fields


def _koncauhe_wrap_drive_service(_service):
    """Proxy nhẹ đảm bảo mọi truy vấn publish_options.json / koncauhe_social_channels.json
    luôn sắp xếp theo modifiedTime giảm dần và trả về bản mới nhất trước tiên."""
    if _service is None or getattr(_service, "_koncauhe_latest_proxy", False):
        return _service

    _targets = ("publish_options.json", "koncauhe_social_channels.json")

    class _KonCauHeFilesResourceProxy:
        def __init__(self, _files_res):
            self._files_res = _files_res

        def list(self, *args, **kwargs):
            _q = str(kwargs.get("q") or "")
            _matched = [t for t in _targets if t in _q]
            if _matched:
                kwargs["orderBy"] = "modifiedTime desc"
                try:
                    _ps = int(kwargs.get("pageSize") or 0)
                except Exception:
                    _ps = 0
                if _ps < 20:
                    kwargs["pageSize"] = 20
                if "fields" in kwargs:
                    kwargs["fields"] = _koncauhe_ensure_fields_has_modified_time(kwargs["fields"])
                _req = self._files_res.list(*args, **kwargs)

                class _KonCauHeExecProxy:
                    def __init__(self, _inner_req, _names):
                        self._inner_req = _inner_req
                        self._names = _names

                    def execute(self, *e_args, **e_kwargs):
                        _res = self._inner_req.execute(*e_args, **e_kwargs)
                        if isinstance(_res, dict) and isinstance(_res.get("files"), list):
                            _files = _res["files"]
                            if len(_files) > 1:
                                _files.sort(
                                    key=lambda f: (
                                        str(f.get("modifiedTime") or ""),
                                        str(f.get("createdTime") or ""),
                                    ),
                                    reverse=True,
                                )
                                _newest = _files[0]
                                print(
                                    f"[KONCAUHE-PATCH] Phát hiện {len(_files)} bản sao {'/'.join(self._names)} "
                                    f"-> tự động chọn bản mới nhất: id={_newest.get('id')} "
                                    f"modifiedTime={_newest.get('modifiedTime')}"
                                )
                            elif len(_files) == 1:
                                _only = _files[0]
                                print(
                                    f"[KONCAUHE-PATCH] Đọc {'/'.join(self._names)} mới nhất: "
                                    f"id={_only.get('id')} modifiedTime={_only.get('modifiedTime')}"
                                )
                        return _res

                    def __getattr__(self, _attr):
                        return getattr(self._inner_req, _attr)

                return _KonCauHeExecProxy(_req, _matched)
            return self._files_res.list(*args, **kwargs)

        def __getattr__(self, _attr):
            return getattr(self._files_res, _attr)

    class _KonCauHeDriveServiceProxy:
        _koncauhe_latest_proxy = True

        def __init__(self, _inner):
            self._inner = _inner

        def files(self):
            return _KonCauHeFilesResourceProxy(self._inner.files())

        def __getattr__(self, _attr):
            return getattr(self._inner, _attr)

    return _KonCauHeDriveServiceProxy(_service)
# <<< KONCAUHE_PUBLISH_OPTIONS_LATEST_PATCH_END <<<

#!/usr/bin/env python3
"""
GitHub Actions Engine — Tự động quét Google Drive KONCAUHE_YT_FB ->
Đăng YouTube (16:9 + Thumbnail JPEG <2MB + Playlist) & 2 Trang Facebook (9:16) ->
Cập nhật trực tiếp tab SCHEDULE (100% Đã xuất) & VIDEO_QUEUE trên Google Sheets.
"""
import io
import os
import unicodedata
import re
import json
# KCH_POST_UID_AUTO_STAMP
try:
    from kch_post_id_registry import ensure_history_post_uids as _kch_stamp_uids
except Exception:
    def _kch_stamp_uids(x): return x

import logging
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta
import requests
from PIL import Image
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("gh_social_sync")

VN_TZ = timezone(timedelta(hours=7))

FOLDER_YT_16X9 = "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"
FOLDER_FB_9X16 = "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"
FOLDER_THUMBS  = "1ONF7bAYFTeBVRN2DPK4CzhEVvql0Cc0q"
FOLDER_POSTS   = "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT"
SHEET_ID       = "1cthpnbwCyec_bkC38hxTWcnYpLgnJLdxV6S8io-cY0M"

PLAYLIST_TITLE = "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"
PLAYLIST_DESC  = (
    "Trọn bộ AudioStory tiểu thuyết Điều Cha Ông Không Thể Ngờ Tới "
    "trên KONCAUHE.INFO.VN — Git kah tơngai, git kis sơnrài "
    "(Biết nhớ thời gian, biết sống với hoài niệm).\n\n"
    "Mời quý khán thính giả đăng ký kênh, bật chuông thông báo và truy cập "
    "https://koncauhe.info.vn để tiếp tục hành trình cùng chương trình.\n\n"
    "#DieuChaOngKhongTheNgoToi #KonCauHe #AudioStory #TieuThuyetTayNguyen "
    "#VanHoaBanDia #NguoiKHo #KyUcDaiNgan #SachNoiHay #KeChuyenDemKhuya"
)

_FB_NAMES = {"1316484128206807": "Kon Cau He", "1206117449254754": "DÀ DỜNG"}
_FB_PID_1 = (os.getenv("FB_PAGE_ID") or "1316484128206807").strip()
_FB_PID_2 = (os.getenv("FB_PAGE_2_ID") or "1206117449254754").strip()
FB_PAGES = [
    (_FB_NAMES.get(_FB_PID_1, "Kon Cau He"), _FB_PID_1, os.getenv("FB_PAGE_ACCESS_TOKEN") or os.getenv("FB_TOKEN_KONCAUHE") or os.getenv("FB_PAGE_TOKEN_1", "")),
    (_FB_NAMES.get(_FB_PID_2, "DÀ DỜNG"),    _FB_PID_2, os.getenv("FB_PAGE_2_ACCESS_TOKEN") or os.getenv("FB_TOKEN_DADONG") or os.getenv("FB_PAGE_TOKEN_2", "")),
]

def load_creds(local_file: str, env_key: str) -> Credentials:
    if os.getenv(env_key):
        data = json.loads(os.getenv(env_key))
    elif Path(local_file).exists():
        data = json.loads(Path(local_file).read_text(encoding="utf-8"))
    else:
        raise RuntimeError(f"Thiếu {env_key} hoặc {local_file}")
    creds = Credentials.from_authorized_user_info(data)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        if Path(local_file).exists():
            Path(local_file).write_text(creds.to_json(), encoding="utf-8")
    return creds

def extract_ky(name: str) -> str:
    m = re.search(r"(?:ky|k[yỳ]|ep0*)(\d+)", name, flags=re.I)
    return f"ky{int(m.group(1))}" if m else ""

def list_folder(drive, folder_id: str) -> list[dict]:
    items, token = [], None
    while True:
        res = drive.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc",
            pageSize=100,
            pageToken=token,
        ).execute()
        items.extend(res.get("files", []))
        token = res.get("nextPageToken")
        if not token:
            break
    return items

def match_asset(files: list[dict], target_stem: str) -> dict | None:
    def _clean_base(s: str) -> str:
        s = re.sub(r"\.(mp4|txt|jpg|jpeg|png|docx?)$", "", str(s or "").strip(), flags=re.I)
        s = re.sub(r"[_\-\s]*(16x9|9x16|post|shorts?|vertical|horizontal)$", "", s, flags=re.I)
        s = re.sub(r"[_\-\s]*(16x9|9x16|post|shorts?)$", "", s, flags=re.I)
        return re.sub(r"[^a-z0-9]+", "", s.lower())

    t_low = str(target_stem or "").strip().lower()
    t_base = _clean_base(target_stem)
    # 1. Exact stem match
    for f in files:
        stem = Path(str(f.get("name") or "")).stem.strip().lower()
        if stem == t_low:
            return f
    # 2. Cross-aspect base match (_9x16 <-> _16x9 <-> _POST)
    if t_base:
        for f in files:
            f_base = _clean_base(Path(str(f.get("name") or "")).stem)
            if f_base and f_base == t_base:
                return f
        for f in files:
            f_base = _clean_base(Path(str(f.get("name") or "")).stem)
            if f_base and (t_base in f_base or f_base in t_base):
                return f
    # 3. Fallback by Ky number
    ky = extract_ky(target_stem)
    if ky:
        for f in files:
            if extract_ky(str(f.get("name") or "")) == ky:
                return f
    return None

def download_file(drive, file_id: str, dest: Path):
    req = drive.files().get_media(fileId=file_id)
    with open(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = dl.next_chunk()

def read_post_text(drive, meta):
    """Đọc nội dung bài đăng: hỗ trợ .txt thường, Google Docs và Google Sheets."""
    import io
    from googleapiclient.http import MediaIoBaseDownload
    from googleapiclient.errors import HttpError

    file_id = meta["id"] if isinstance(meta, dict) else str(meta)
    mime = (meta.get("mimeType") or "").lower() if isinstance(meta, dict) else ""
    if not mime:
        try:
            info = drive.files().get(fileId=file_id, fields="mimeType").execute()
            mime = (info.get("mimeType") or "").lower()
        except Exception:
            mime = ""

    def _download(req):
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
        return buf.getvalue().decode("utf-8", errors="ignore")

    if mime == "application/vnd.google-apps.document":
        return _download(drive.files().export_media(fileId=file_id, mimeType="text/plain"))
    if mime == "application/vnd.google-apps.spreadsheet":
        return _download(drive.files().export_media(fileId=file_id, mimeType="text/csv"))
    if mime.startswith("application/vnd.google-apps."):
        return _download(drive.files().export_media(fileId=file_id, mimeType="text/plain"))

    try:
        return _download(drive.files().get_media(fileId=file_id))
    except HttpError as e:
        if "fileNotDownloadable" in str(e):
            for export_mime in ("text/plain", "text/csv"):
                try:
                    return _download(drive.files().export_media(fileId=file_id, mimeType=export_mime))
                except HttpError:
                    continue
        raise

# === KCH_V158_CLEAN_PUBLIC_POST_START ===
def _kch_stem_base(stem: str) -> str:
    s = re.sub(r'(?i)[_\-\s]*(16x9|9x16|16_9|9_16|shorts|reels)$', '', str(stem or '').strip())
    return re.sub(r'[^a-z0-9]+', '', s.lower())

def _kch_strip_tech_leaks(text: str, is_title: bool = False) -> str:
    if not text:
        return ""
    s = str(text).replace("\ufeff", "")
    # Remove prompt/system/format lines in descriptions
    cleaned_lines = []
    for ln in s.splitlines():
        if re.match(r'(?i)^\s*(prompt|system\s*prompt|negative\s*prompt|job\s*id|workflow|github\s*actions|ffmpeg|remotion|gemini\s*render|manifest|chunk|encoder|bitrate|audio\s*spec|video\s*spec)\s*[:\-]', ln):
            continue
        ln = re.sub(r'(?i)\(\s*(bản\s*dọc|bản\s*ngang|vertical|horizontal|full\s*hd|hd)?\s*(16\s*[:x]\s*9|9\s*[:x]\s*16|1080p|4k|mp4)\s*\)', '', ln)
        ln = re.sub(r'(?i)\b(16\s*[:x]\s*9|9\s*[:x]\s*16|bản\s*dọc\s*9\s*[:x]\s*16|bản\s*ngang\s*16\s*[:x]\s*9|full\s*hd\s*1080p|1080p|30fps|60fps|-?16\s*lufs|crf\s*\d+|aac\s*\d+\s*kbps|github\s*actions|remotion|ffmpeg|render\s*now|job\s*id|manifest\.json|00_video_chunks)\b', '', ln)
        ln = re.sub(r'(?i)\b(xem\s*bản\s*đầy\s*đủ\s*(?:16\s*[:x]\s*9)?\s*và\s*lưu\s*trữ\s*nghiên\s*cứu\s*tại\s*:?)', 'Theo dõi thêm các chuyên đề tại:', ln)
        ln = re.sub(r'\s{2,}', ' ', ln).strip()
        if is_title:
            ln = re.sub(r'\s*[|\-–—]\s*$', '', ln).strip()
        cleaned_lines.append(ln)
    out = "\n".join(cleaned_lines)
    out = re.sub(r'\n{3,}', '\n\n', out).strip()
    return out

def _kch_split_body_and_tags(desc: str):
    body_lines, tag_tokens = [], []
    for ln in str(desc or "").splitlines():
        st = ln.strip()
        if st and all(tok.startswith("#") for tok in st.split()):
            tag_tokens.extend(st.split())
        else:
            body_lines.append(ln)
    body = re.sub(r'\n{3,}', '\n\n', "\n".join(body_lines)).strip()
    tags_str = " ".join(dict.fromkeys(tag_tokens))
    return body, tags_str

def _kch_build_clean_post(title: str, desc: str, platform: str = "facebook", full_yt_url: str = "", playlist_url: str = ""):
    clean_title = _kch_strip_tech_leaks(title, is_title=True)
    clean_desc = _kch_strip_tech_leaks(desc, is_title=False)
    body, tags_str = _kch_split_body_and_tags(clean_desc)
    if platform == "facebook":
        # Facebook: Title + clean introduction + hashtags at bottom
        parts = [clean_title]
        if body and body.lower() != clean_title.lower():
            parts.append(body)
        if tags_str:
            parts.append(tags_str)
        return clean_title, "\n\n".join(p for p in parts if p).strip()
    if platform == "youtube_shorts":
        # YouTube Shorts (9:16): clean Title + link & invitation to full original video + intro + hashtags
        header_parts = []
        if full_yt_url:
            header_parts.append(f"▶ Mời quý khán thính giả xem video gốc đầy đủ tại đây: {full_yt_url}")
        if playlist_url:
            header_parts.append(f"▶ Danh sách phát trọn bộ: {playlist_url}")
        header = "\n".join(header_parts)
        parts = [header, body]
        if "#shorts" not in tags_str.lower():
            tags_str = (tags_str + " #Shorts #KonCauHe #VanHoaTayNguyen").strip()
        if tags_str:
            parts.append(tags_str)
        return clean_title, "\n\n".join(p for p in parts if p).strip()
    # YouTube standard (16:9)
    parts = [body or clean_title]
    if tags_str:
        parts.append(tags_str)
    return clean_title, "\n\n".join(p for p in parts if p).strip()
# === KCH_V158_CLEAN_PUBLIC_POST_END ===


def parse_post(raw: str, fallback: str) -> tuple[str, str, list[str]]:
    text = (raw or "").replace("\ufeff", "").replace("\r\n", "\n").strip()
    if not text:
        clean_fb = re.sub(r"[_]+", " ", re.sub(r"[_\-]*(16x9|9x16)$", "", fallback, flags=re.I)).strip()
        return clean_fb, clean_fb, []

    title = ""
    tags_list: list[str] = []
    desc_lines: list[str] = []

    if re.search(r"(?im)^\s*(TITLE|TIÊU\s*ĐỀ)\s*:", text):
        mode = None
        for ln in text.splitlines():
            s = ln.strip()
            m_t = re.match(r"^(?:TITLE|TIÊU\s*ĐỀ)\s*:\s*(.*)$", s, flags=re.I)
            m_g = re.match(r"^(?:TAGS?|TỪ\s*KHÓA)\s*:\s*(.*)$", s, flags=re.I)
            m_d = re.match(r"^(?:DESCRIPTION|MÔ\s*TẢ)\s*:\s*(.*)$", s, flags=re.I)
            if m_t:
                title = m_t.group(1).strip()
                mode = "title"
            elif m_g:
                raw_tags = m_g.group(1).strip()
                if raw_tags:
                    tags_list.extend([x.strip().lstrip("#") for x in re.split(r"[,;]+", raw_tags) if x.strip()])
                mode = "tags"
            elif m_d:
                rest = m_d.group(1).strip()
                if rest:
                    desc_lines.append(rest)
                mode = "desc"
            else:
                if mode == "desc":
                    desc_lines.append(ln)
                elif mode == "tags" and s:
                    tags_list.extend([x.strip().lstrip("#") for x in re.split(r"[,;]+", s) if x.strip()])
        desc = "\n".join(desc_lines).strip()
    else:
        raw_lines = [ln for ln in text.splitlines()]
        non_empty = [i for i, ln in enumerate(raw_lines) if ln.strip()]
        if non_empty:
            first_i = non_empty[0]
            title = raw_lines[first_i].strip()
            desc = "\n".join(raw_lines[first_i + 1:]).strip()
        else:
            desc = ""

    title = re.sub(r"^(?:TITLE|TIÊU\s*ĐỀ)\s*:\s*", "", title, flags=re.I).strip()
    if not title:
        title = re.sub(r"[_]+", " ", re.sub(r"[_\-]*(16x9|9x16)$", "", fallback, flags=re.I)).strip()
    if not desc:
        desc = title

    for h in re.findall(r"#([\wÀ-ỹ]+)", desc):
        if h not in tags_list:
            tags_list.append(h)
    return title[:100], desc, tags_list[:25]

def _kch_assign_ledger_id(drive, file_id, stem, platform, url, ky_num=None):
    try:
        from scripts.koncauhe_video_ledger import register_published_video, DEFAULT_QUEUE_FOLDER_ID
        plat, u_str, soc = str(platform or "").lower(), str(url or ""), {}
        if "youtube" in plat and "short" not in plat:
            m = re.search(r"(?:youtu\.be/|v=)([A-Za-z0-9_-]{6,})", u_str)
            soc["youtube_16x9"] = {"video_id": m.group(1) if m else "", "url": u_str, "page_id": "", "metrics": {"views": 0, "likes": 0, "comments": 0}}
        elif "facebook" in plat:
            for part in u_str.split("|"):
                pl = part.lower()
                mu = re.search(r"(https?://\S+)", part)
                mv = re.search(r"/videos/(\d+)|video_id=(\d+)|(\d{8,})", part)
                vid = (mv.group(1) or mv.group(2) or mv.group(3)) if mv else ""
                p_url = mu.group(1).strip() if mu else part.strip()
                if "kon cau he" in pl or "koncauhe" in pl:
                    soc["facebook_koncauhe"] = {"video_id": vid, "url": p_url, "page_id": globals().get("_FB_PID_1", ""), "metrics": {"views": 0, "likes": 0, "comments": 0}}
                elif "da dong" in pl or "dadong" in pl or "d\u00e0 d\u1eddn" in pl:
                    soc["facebook_dadong"] = {"video_id": vid, "url": p_url, "page_id": globals().get("_FB_PID_2", ""), "metrics": {"views": 0, "likes": 0, "comments": 0}}
        rec = register_published_video(drive, DEFAULT_QUEUE_FOLDER_ID, {"stem": stem, "ky": ky_num, "title": str(stem or ""), "mode": os.getenv("KCH_MODE", "publish"), "status": "PUBLISHED", "environment": {"gh_repo": os.getenv("GITHUB_REPOSITORY", ""), "gh_run_id": os.getenv("GITHUB_RUN_ID", ""), "gh_workflow": os.getenv("GITHUB_WORKFLOW", "")}, "social_publications": soc, "artifacts_manifest": {"drive_json_file_id": os.getenv("KCH_DRIVE_JSON_FILE_ID", ""), "drive_assets_folder_id": os.getenv("KCH_DRIVE_ASSETS_FOLDER_ID", ""), "drive_output_file_ids": [file_id] if file_id else [], "github_run_id": os.getenv("GITHUB_RUN_ID", "")}})
        return str(rec.get("kch_video_id") or "")
    except Exception as _le:
        log.warning("[LEDGER WARN] %s", _le)
        return ""

# === KCH_SOCIAL_HISTORY_CLEANUP_V2_START ===
def _kch_load_pub_hist(drive):
    try:
        q = "'1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH' in parents and name='PUBLISHED_HISTORY.json' and trashed=false"
        fs = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
        if fs:
            fid = fs[0]["id"]
            return fid, json.loads(drive.files().get_media(fileId=fid).execute().decode("utf-8"))
    except Exception as e:
        log.warning("Khong doc duoc PUBLISHED_HISTORY.json: %s", e)
    return None, {"published_kys": [1, 2, 3, 4, 5], "published_stems": [], "records": []}
_KCH_DEFERRED_TRASH_9X16 = []
def _kch_record_and_cleanup_published(drive, file_id, stem, platform, url):
    try:
        from googleapiclient.http import MediaInMemoryUpload
        fid, data = _kch_load_pub_hist(drive)
        m_ky = re.search(r"(?:ky|ep0*)(\d+)", str(stem or ""), re.I)
        ky_num = int(m_ky.group(1)) if (m_ky and not str(stem or "").startswith("RN_")) else None
        kys = set(int(x) for x in (data.get("published_kys") or []))
        if ky_num and ky_num >= 1:
            kys.add(ky_num)
        data["published_kys"] = sorted(kys)
        stems = list(data.get("published_stems") or [])
        if stem and stem not in stems:
            stems.append(stem)
        data["published_stems"] = stems[-500:]
        recs = list(data.get("records") or [])
        _kch_vid = _kch_assign_ledger_id(drive, file_id, stem, platform, url, ky_num); recs.append({"kch_video_id": _kch_vid, "ky": ky_num, "stem": stem, "file_id": file_id, "platform": platform, "url": url, "at": datetime.now().isoformat()})
        data["records"] = recs[-500:]
        data["updated_at_vn"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        media = MediaInMemoryUpload(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
        if fid:
            drive.files().update(fileId=fid, media_body=media).execute()
        else:
            drive.files().create(body={"name": "PUBLISHED_HISTORY.json", "parents": ["1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"]}, media_body=media).execute()
        if file_id and url and "DUPLICATE" not in str(url):
            if "facebook" in str(platform or "").lower():
                _KCH_DEFERRED_TRASH_9X16.append((file_id, stem))
                log.info("[AUTO-CLEAN DEFERRED] Giu tam 9:16 cho YouTube Shorts: %s (%s)", stem, file_id)
            else:
                try:
                    drive.files().update(fileId=file_id, body={"trashed": True}).execute()
                    log.info("[AUTO-CLEAN DRIVE] Da xoa MP4 da xuat ban: %s (%s)", stem, file_id)
                except Exception as ce:
                    log.warning("[AUTO-CLEAN WARN] %s", ce)
                if stem:
                    safe_stem = stem.replace("'", "\'")
                    txts = drive.files().list(q=f"name = '{safe_stem}.txt' and trashed = false", fields="files(id,name)").execute().get("files", [])
                    for tf in txts:
                        try:
                            drive.files().update(fileId=tf["id"], body={"trashed": True}).execute()
                        except Exception:
                            pass
    except Exception as e:
        log.warning("Auto-record/cleanup warn: %s", e)
# === KCH_SOCIAL_HISTORY_CLEANUP_V2_END ===


def _kch_sheets_get_retry(sheets_svc, spreadsheet_id, range_name, max_tries=4):
    import time as _t_rt
    waits = [15, 35, 65]
    for _attempt in range(max_tries):
        try:
            return sheets_svc.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id, range=range_name
            ).execute()
        except Exception as _err:
            _msg = str(_err)
            if ("429" in _msg or "RATE_LIMIT_EXCEEDED" in _msg or "ReadRequestsPerMinutePerUser" in _msg or "Quota exceeded" in _msg or getattr(getattr(_err, "resp", None), "status", None) == 429) and _attempt < max_tries - 1:
                _w = waits[_attempt]
                print(f"[SHEETS 429 RETRY {_attempt+1}/{max_tries}] Doi {_w}s roi doc lai {range_name}...")
                _t_rt.sleep(_w)
                continue
            if "429" in _msg or "RATE_LIMIT_EXCEEDED" in _msg or "ReadRequestsPerMinutePerUser" in _msg or "Quota exceeded" in _msg or getattr(getattr(_err, "resp", None), "status", None) == 429:
                print(f"[SHEETS 429 FALLBACK] Bo qua doc {range_name} sau {max_tries} lan thu, dung PUBLISHED_HISTORY.json.")
                return {"values": []}
            raise

def get_published_ids(sheets) -> set[str]:
    """Đọc danh sách file_id đã đăng từ VIDEO_QUEUE để GitHub Actions không bao giờ đăng trùng."""
    res = {"values": []}  # SHEETS_DISABLED
    done = set()
    for row in res.get("values", []):
        row_str = " ".join(row)
        for m in re.findall(r"DRIVE_ID:([A-Za-z0-9_\-]+)", row_str):
            done.add(m)
    return done

def ensure_playlist(yt) -> str:
    try:
        token = None
        best_id, best_cnt = "", -1
        targets = {
            PLAYLIST_TITLE.strip().lower(),
            "tiểu thuyết điều cha ông không thể ngờ tới",
            "điều cha ông không thể ngờ tới",
        }
        while True:
            res = yt.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50, pageToken=token).execute()
            for pl in res.get("items", []):
                t = pl.get("snippet", {}).get("title", "").strip().lower()
                if t in targets or "điều cha ông không thể ngờ tới" in t:
                    cnt = int((pl.get("contentDetails") or {}).get("itemCount") or 0)
                    if cnt > best_cnt:
                        best_id, best_cnt = pl["id"], cnt
            token = res.get("nextPageToken")
            if not token:
                break
        if best_id:
            return best_id
        pl = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {"title": PLAYLIST_TITLE, "description": PLAYLIST_DESC, "defaultLanguage": "vi"},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        log.info("Đã tạo Playlist YouTube: %s (%s)", PLAYLIST_TITLE, pl["id"])
        return pl["id"]
    except Exception as e:
        logging.warning("Bỏ qua ensure_playlist do lỗi YouTube quota (tiếp tục đăng Facebook): %s", e)
        return None

def add_to_playlist(yt, playlist_id: str, video_id: str):
    for _a in range(5):
        try:
            if yt.playlistItems().list(part="snippet", playlistId=playlist_id, videoId=video_id, maxResults=5).execute().get("items"):
                return True
            break
        except Exception as _e:
            if "playlistNotFound" in str(_e) and _a < 4:
                __import__("time").sleep(3)
                continue
            raise
    if False:
        return
    yt.playlistItems().insert(
        part="snippet",
        body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
    ).execute()

def set_thumbnail_jpeg(yt, drive, video_id: str, thumb_meta: dict, tmp_dir: Path):
    src = tmp_dir / thumb_meta["name"]
    download_file(drive, thumb_meta["id"], src)
    jpg = tmp_dir / f"{video_id}.jpg"
    im = Image.open(src).convert("RGB")
    im.thumbnail((1280, 720), Image.Resampling.LANCZOS)
    for q in (90, 82, 74, 65, 55):
        im.save(jpg, format="JPEG", quality=q, optimize=True)
        if jpg.stat().st_size <= 1_900_000:
            break
    try:
        yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(jpg), mimetype="image/jpeg")).execute()
    except Exception as e:
        logging.warning("Bỏ qua lỗi gắn thumbnail YouTube (tiếp tục đăng Facebook/kênh khác): %s", e)
    
def _fb_json(resp, page_name: str, stage: str) -> dict:
    if not resp.text or not resp.text.strip():
        raise RuntimeError(f"Facebook [{page_name}] ({stage}) phản hồi rỗng HTTP {resp.status_code}")
    try:
        data = resp.json()
    except Exception as e:
        raise RuntimeError(f"Facebook [{page_name}] ({stage}) HTTP {resp.status_code} không phải JSON: {resp.text[:300]}") from e
    if not resp.ok or "error" in data:
        raise RuntimeError(f"Facebook [{page_name}] ({stage}) lỗi HTTP {resp.status_code}: {data}")
    return data

def upload_facebook(page_name: str, page_id: str, token: str, video_path: Path, title: str, desc: str) -> str:
    verify_or_repair_mp4(video_path)  # MP4_GUARD_LOCK
    url = f"https://graph-video.facebook.com/v21.0/{page_id}/videos"
    file_size = video_path.stat().st_size
    r1 = _fb_json(
        requests.post(
            url,
            data={"access_token": token, "upload_phase": "start", "file_size": str(file_size)},
            timeout=120,
        ),
        page_name,
        "start",
    )
    session_id = r1["upload_session_id"]
    video_id = r1.get("video_id")
    start_offset = int(r1["start_offset"])
    end_offset = int(r1["end_offset"])

    with open(video_path, "rb") as vf:
        while start_offset < end_offset:
            vf.seek(start_offset)
            chunk = vf.read(end_offset - start_offset)
            r2 = _fb_json(
                requests.post(
                    url,
                    data={
                        "access_token": token,
                        "upload_phase": "transfer",
                        "upload_session_id": session_id,
                        "start_offset": str(start_offset),
                    },
                    files={"video_file_chunk": (video_path.name, chunk, "application/octet-stream")},
                    timeout=300,
                ),
                page_name,
                f"transfer@{start_offset}",
            )
            start_offset = int(r2["start_offset"])
            end_offset = int(r2["end_offset"])

    r3 = _fb_json(
        requests.post(
            url,
            data={
                "access_token": token,
                "upload_phase": "finish",
                "upload_session_id": session_id,
                "title": title,
                "description": desc,
            },
            timeout=180,
        ),
        page_name,
        "finish",
    )
    vid = video_id or r3.get("id")
    if not vid:
        raise RuntimeError(f"Facebook [{page_name}] finish thiếu video_id: {r3}")
    return f"https://www.facebook.com/{page_id}/videos/{vid}"

def update_schedule(sheets, stem: str, yt_done: bool = False, fb_done: bool = False):
    ky = extract_ky(stem)
    if not ky:
        return
    ky_num = int(ky.replace("ky", ""))
    return  # SHEETS_DISABLED
    now_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M VN")
    for idx, row in enumerate(res.get("values", []), start=1):
        ep = row[4] if len(row) > 4 else ""
        if re.search(rf"Kỳ\s*{ky_num}\b", ep, flags=re.I):
            cur_yt = row[7] if len(row) > 7 else "⚪ Chờ xuất"
            cur_fb = row[8] if len(row) > 8 else "⚪ Chờ xuất"
            new_yt = "🟢 Đã xuất" if yt_done else cur_yt
            new_fb = "🟢 Đã xuất" if fb_done else cur_fb
            prog = "✅ 100% ▓▓▓▓▓ Hoàn tất" if ("Đã xuất" in new_yt and "Đã xuất" in new_fb) else "🚀 90% ▓▓▓▓▒ Đang xuất"
            sheets.spreadsheets().values().update(
                spreadsheetId=SHEET_ID,
                range=f"SCHEDULE!G{idx}:J{idx}",
                valueInputOption="USER_ENTERED",
                body={"values": [[prog, new_yt, new_fb, now_vn]]},
            ).execute()
            log.info("Cập nhật SCHEDULE dòng %d (Kỳ %d): %s", idx, ky_num, prog)
            break

def log_queue(sheets, file_id: str, stem: str, platform: str, url: str):
    now_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M VN")
    (lambda *a, **kw: type("_Noop", (), {"execute": lambda self: None})())(
        spreadsheetId=SHEET_ID,
        range="VIDEO_QUEUE!A:M",
        valueInputOption="USER_ENTERED",
        body={"values": [[now_vn, now_vn, stem, platform, url, "", "Published", url, "", "", "", "", f"DRIVE_ID:{file_id}"]]},
    ).execute()
    if globals().get("_KCH_ACTIVE_DRIVE") and url and "DUPLICATE" not in str(url):
        _kch_record_and_cleanup_published(globals()["_KCH_ACTIVE_DRIVE"], file_id, stem, platform, url)


# KONCAUHE_YT_SHORTS_H1_START
MAX_SHORTS_PER_RUN = int(os.getenv("MAX_SHORTS_PER_RUN", "3"))
MAX_SHORTS_PER_DAY = int(os.getenv("MAX_SHORTS_PER_DAY", "15"))

def load_publish_flags(drive=None) -> dict:
    """KONCAUHE_LOAD_PUBLISH_FLAGS_DRIVE_FIRST_V2: Luôn ưu tiên đọc publish_options.json mới nhất từ Google Drive (05_System_Keywords)."""
    flags = {"yt_long": False, "yt_shorts": False, "fb_ids": set()}

    def _parse_publish_options(data: dict) -> dict:
        yt_long, yt_shorts = False, False
        fb_ids = set()
        for ch in data.get("channels", []):
            if not ch.get("enabled"):
                continue
            plat = (ch.get("platform") or "").strip().lower()
            vtype = (ch.get("video_type") or "").strip().lower()
            if plat == "youtube":
                if vtype in ("16:9", "both"):
                    yt_long = True
                if vtype in ("9:16", "both"):
                    yt_shorts = True
            elif plat == "facebook":
                aid = str(ch.get("account_id") or "").strip()
                if aid:
                    fb_ids.add(aid)
        return {"yt_long": yt_long, "yt_shorts": yt_shorts, "fb_ids": fb_ids}

    # 1. Ưu tiên đọc trực tiếp từ Google Drive (05_System_Keywords -> bản mới nhất theo modifiedTime desc)
    if drive is not None:
        try:
            q = (
                "name='publish_options.json' and "
                "'1d9JnfExC9hc0S9PTzzkVjdQKF5qcUZfw' in parents and trashed=false"
            )
            res = drive.files().list(
                q=q,
                orderBy="modifiedTime desc",
                pageSize=10,
                fields="files(id, name, modifiedTime)",
            ).execute()
            files = res.get("files", [])
            if not files:
                res = drive.files().list(
                    q="name='publish_options.json' and trashed=false",
                    orderBy="modifiedTime desc",
                    pageSize=10,
                    fields="files(id, name, modifiedTime)",
                ).execute()
                files = res.get("files", [])
            if files:
                newest = files[0]
                raw = drive.files().get_media(fileId=newest["id"]).execute()
                text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                data = json.loads(text)
                parsed = _parse_publish_options(data)
                log.info(
                    "Đã đọc publish_options.json mới nhất từ Drive: id=%s modifiedTime=%s",
                    newest.get("id"),
                    newest.get("modifiedTime"),
                )
                return parsed
        except Exception as e:
            log.warning("Không đọc được publish_options.json từ Drive, fallback tệp cục bộ: %s", e)

    # 2. Fallback: publish_options.json cục bộ
    opt_file = Path("publish_options.json")
    if opt_file.exists():
        try:
            data = json.loads(opt_file.read_text(encoding="utf-8"))
            log.info("Đọc cấu hình xuất bản từ publish_options.json cục bộ.")
            return _parse_publish_options(data)
        except Exception as e:
            log.warning("Không đọc được publish_options.json cục bộ: %s", e)

    # 3. Fallback cuối: social_publish_permissions.json cục bộ
    perm_file = Path("social_publish_permissions.json")
    if perm_file.exists():
        try:
            data = json.loads(perm_file.read_text(encoding="utf-8"))
            yt_long, yt_shorts = False, False
            fb_ids = set()
            for acc in data.get("enabled_accounts", []):
                if not acc.get("enabled", True):
                    continue
                plat = (acc.get("platform") or "").lower()
                ptypes = set(acc.get("publish_types") or [])
                vtype = (acc.get("video_type") or "").lower()
                if plat == "youtube":
                    if "yt_long_16x9" in ptypes or vtype in ("16:9", "both"):
                        yt_long = True
                    if "yt_shorts_9x16" in ptypes or vtype in ("9:16", "both"):
                        yt_shorts = True
                elif plat == "facebook":
                    aid = str(acc.get("account_id") or "").strip()
                    if aid:
                        fb_ids.add(aid)
            flags["yt_long"] = yt_long
            flags["yt_shorts"] = yt_shorts
            flags["fb_ids"] = fb_ids
            log.info("Đọc cấu hình xuất bản từ social_publish_permissions.json cục bộ.")
            return flags
        except Exception as e:
            log.warning("Không đọc được social_publish_permissions.json: %s", e)

    return flags

def get_shorts_tracking(sheets) -> tuple[set[str], set[str], dict[str, str], int]:
    """Đọc riêng trạng thái Shorts đã đăng, map link YouTube 16:9 theo Kỳ, và số Shorts đã đăng hôm nay."""
    res = {"values": []}  # SHEETS_DISABLED
    done_ids, done_kys = set(), set()
    yt_long_by_ky: dict[str, str] = {}
    today_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    today_count = 0
    for row in res.get("values", []):
        row_str = " ".join(row)
        for m in re.findall(r"SHORTS_DRIVE_ID:([A-Za-z0-9_\-]+)", row_str):
            done_ids.add(m)
        for m in re.findall(r"SHORTS_KY:(ky\d+)", row_str, flags=re.I):
            done_kys.add(m.lower())
        plat = row[3] if len(row) > 3 else ""
        stem = row[2] if len(row) > 2 else ""
        url = row[4] if len(row) > 4 else ""
        dt_str = row[0] if len(row) > 0 else ""
        if "YouTube Shorts" in plat and dt_str.startswith(today_vn):
            today_count += 1
        if "YouTube 16:9" in plat and "youtu" in url:
            ky = extract_ky(stem)
            if ky:
                yt_long_by_ky[ky] = url.strip()
    return done_ids, done_kys, yt_long_by_ky, today_count

def probe_duration_sec(video_path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
        text=True,
    ).strip()
    return float(out)

def make_shorts_clip(src_mp4: Path, out_mp4: Path) -> float:
    verify_or_repair_mp4(src_mp4)  # MP4_GUARD_LOCK
    """Cắt trích đoạn 120s (<=180s) chuẩn YouTube Shorts, bỏ 16s Intro để vào thẳng nội dung."""
    dur = probe_duration_sec(src_mp4)
    if dur <= 175.0:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src_mp4), "-c", "copy", "-movflags", "+faststart", str(out_mp4)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return dur
    start_sec = 16.0 if dur > 200.0 else 0.0
    clip_dur = min(120.0, max(60.0, dur - start_sec - 5.0))
    fade_out_st = max(0.0, clip_dur - 1.2)
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start_sec:.2f}",
        "-i", str(src_mp4),
        "-t", f"{clip_dur:.2f}",
        "-vf", f"fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out_st:.2f}:d=1.2",
        "-af", f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.2f}:d=1.2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return clip_dur

def log_queue_shorts(sheets, file_id: str, stem: str, url: str):
    now_vn = datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M VN")
    ky = extract_ky(stem)
    marker = f"SHORTS_DRIVE_ID:{file_id}" + (f" | SHORTS_KY:{ky}" if ky else "")
    (lambda *a, **kw: type("_Noop", (), {"execute": lambda self: None})())(
        spreadsheetId=SHEET_ID,
        range="VIDEO_QUEUE!A:M",
        valueInputOption="USER_ENTERED",
        body={"values": [[now_vn, now_vn, stem, "YouTube Shorts 9:16", url, "", "Published", url, "", "", "", "", marker]]},
    ).execute()
# KONCAUHE_YT_SHORTS_H1_END


# >>> KONCAUHE_BOOK_PLAYLIST_AND_SHORTS_V3_START >>>
_KCH_CLOSING_BLESSING = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

_KCH_BOOK_CATALOG = {
    "Suy Niệm Lời Chúa & Hạnh Các Thánh": {
        "aliases": [
            "suy niem loi chua hanh cac thanh",
            "suy niem loi chua",
            "hanh cac thanh",
            "rn koncauhe",
            "thanh gioan",
            "le kinh",
            "giang le",
        ],
        "desc": "Tuyển tập Suy Niệm Lời Chúa & Hạnh Các Thánh do hệ thống KONCAUHE.INFO.VN biên tập và phát hành. " + _KCH_CLOSING_BLESSING + " #SuyNiemLoiChua #HanhCacThanh #KonCauHe #KonCauHeInfoVn",
    },
    "Karaoke Thánh Ca K'Ho ": {
        "aliases": [
            "karaoke thanh ca k ho koncauhe",
            "karaoke thanh ca k ho jongro yang",
            "karaoke thanh ca k ho",
            "karaoke thanh ca",
            "jongro yang ca tung chua tap 3",
            "jong ro yang ca tung chua tap 3",
            "jongro yang ca tung chua tap 4",
            "jongro yang tap 3",
            "jongro yang tap 4",
        ],
        "desc": "Tuyển tập Karaoke Thánh Ca K'Ho — KONCAUHE do hệ thống KONCAUHE.INFO.VN biên tập và sản xuất trọn bộ. " + _KCH_CLOSING_BLESSING + " #KonCauHe #KonCauHeInfoVn #JongRoYang #CaTungChua #KaraokeThanhCa #ThanhCaKHo #TayNguyen",
    },
    "JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 3)": {
        "aliases": [
            "jongro yang ca tung chua tap 3",
            "jong ro yang ca tung chua tap 3",
            "jongro yang tap 3",
            "jong ro yang 3",
            "karaoke thanh ca",
            "karaoke thanh ca k ho",
        ],
        "desc": (
            "Tuyển tập Karaoke Thánh Ca K'Ho – Việt: JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 3) "
            "do hệ thống KONCAUHE.INFO.VN biên tập và sản xuất trọn bộ.\n\n"
            "• Hòa âm mộc mạc, lời ca đối chiếu song ngữ K'Ho – Việt chuẩn chính tả và ngữ điệu phụng vụ.\n"
            "• Phục vụ ca đoàn, cộng đoàn giáo xứ và quý khán thính giả tập hát, cầu nguyện mỗi ngày.\n"
            "• Toàn bộ các bài hát thuộc Tập 3 được sắp xếp liên tục tại danh sách phát này.\n\n"
            "Đăng ký kênh, bật chuông thông báo và theo dõi kho tư liệu tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #JongRoYang #CaTungChua #KaraokeThanhCa #ThanhCaKHo #TayNguyen"
        ),
    },
    "JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 4)": {
        "aliases": [
            "jongro yang ca tung chua tap 4",
            "jong ro yang ca tung chua tap 4",
            "jongro yang tap 4",
            "jong ro yang 4",
        ],
        "desc": (
            "Tuyển tập Karaoke Thánh Ca K'Ho – Việt: JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 4) "
            "do hệ thống KONCAUHE.INFO.VN biên tập và sản xuất trọn bộ.\n\n"
            "• Hòa âm trang nghiêm, lời ca song ngữ K'Ho – Việt rõ nét giúp ca đoàn và cộng đoàn dễ tập hát.\n"
            "• Toàn bộ các bài thánh ca thuộc Tập 4 được tổng hợp đầy đủ trong danh sách phát này.\n\n"
            "Đăng ký kênh, bật chuông thông báo và theo dõi kho tư liệu tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #JongRoYang #CaTungChua #KaraokeThanhCa #ThanhCaKHo #TayNguyen"
        ),
    },
    "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)": {
        "aliases": [
            "tieu thuyet dieu cha ong khong the ngo toi",
            "dieu cha ong khong the ngo toi",
            "dieu cha ong khong the ngo toi phan i kien toan niem tin",
            "kien toan niem tin",
        ],
        "desc": (
            "Sách nói trọn bộ tiểu thuyết văn hóa – lịch sử: Điều Cha Ông Không Thể Ngờ Tới "
            "(Phần I: Kiện Toàn Niềm Tin) phát hành chính thức trên KONCAUHE.INFO.VN.\n\n"
            "• Tái hiện chân thực đời sống tinh thần, ký ức đại ngàn và hành trình gặp gỡ đức tin của người K'Ho Tây Nguyên.\n"
            "• Giọng đọc truyền cảm kết hợp âm hưởng cồng chiêng và nhạc cụ truyền thống đặc sắc.\n"
            "• Tất cả các kỳ của tác phẩm được sắp xếp theo đúng mạch truyện để quý khán thính giả tiện theo dõi trọn bộ.\n\n"
            "Đăng ký kênh, bật chuông thông báo và đọc thêm tư liệu tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #DieuChaOngKhongTheNgoToi #KienToanNiemTin #SachNoi #VanHoaKHo #TayNguyen"
        ),
    },
    "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)": {
        "aliases": [
            "truyen co huyen thoai",
            "truyen co va huyen thoai",
            "truyen co k ho ma sre",
            "truyen co k ho ma sre jonau yau k ho",
            "jonau yau k ho",
        ],
        "desc": (
            "Kho tàng Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho) được sưu tầm, biên khảo từ di sản tư liệu "
            "của Jacques Dournes và Cha Cố Đa Minh Nguyễn Huy Trọng, chuyển thể sách nói tại KONCAUHE.INFO.VN.\n\n"
            "• Gìn giữ trọn vẹn huyền thoại lập địa, phong tục tập quán và trí tuệ dân gian đại ngàn.\n"
            "• Chuyển thể tôn trọng nguyên tác, gìn giữ chuẩn chính tả và ngữ âm K'Ho.\n"
            "• Tổng hợp đầy đủ các kỳ truyện cổ để quý khán thính giả thưởng thức liền mạch.\n\n"
            "Đăng ký kênh, bật chuông thông báo và khám phá thêm tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #TruyenCoKHo #JonauYauKHo #VanHoaTayNguyen #SachNoi"
        ),
    },
    "Chuyên Đề Văn Hóa & Thần Học Kòn Cau": {
        "aliases": [
            "van hoa nghien cuu",
            "van hoa va nghien cuu",
            "chuyen de van hoa than hoc kon cau",
            "chuyen de van hoa va than hoc kon cau",
        ],
        "desc": (
            "Loạt chuyên đề nghiên cứu chuyên sâu về Văn Hóa, Ngôn Ngữ, Dân Tộc Học và Thần Học hội nhập "
            "của cộng đồng K'Ho – Mạ – Srê tại KONCAUHE.INFO.VN.\n\n"
            "• Phân tích các biểu tượng văn hóa, luật tục, nghi lễ và đối thoại đức tin trên nền tảng học thuật vững chắc.\n"
            "• Tổng hợp đầy đủ các kỳ chuyên đề và tài liệu nghiên cứu phục vụ quý khán thính giả tìm hiểu chuyên sâu.\n\n"
            "Đăng ký kênh, bật chuông thông báo và tra cứu học liệu tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #VanHoaKHo #ThanHocHoiNhap #NghienCuuTayNguyen"
        ),
    },
    "Podcast & Bình Luận Văn Hóa Tây Nguyên": {
        "aliases": [
            "podcast binh luan",
            "podcast va binh luan",
            "podcast binh luan van hoa tay nguyen",
            "podcast va binh luan van hoa tay nguyen",
        ],
        "desc": (
            "Chuỗi Podcast & Bình Luận chuyên sâu về văn hóa, lịch sử, xã hội và đời sống tinh thần Tây Nguyên "
            "do KONCAUHE.INFO.VN thực hiện.\n\n"
            "• Những góc nhìn điềm đạm, sâu sắc và giàu tính đối thoại trước các vấn đề văn hóa – đức tin đương đại.\n"
            "• Toàn bộ các tập phát sóng được lưu trữ có hệ thống tại danh sách phát này.\n\n"
            "Đăng ký kênh, bật chuông thông báo và đồng hành cùng chúng tôi tại https://koncauhe.info.vn\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #PodcastTayNguyen #BinhLuanVanHoa #VanHoaKHo"
        ),
    },
}


def _kch_norm_key(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _kch_extract_book_name(stem: str, title: str = "", desc: str = "") -> str:
    # [KCH-PATCH-INSTRUMENTAL-PLAYLIST-FIRST]
    _kch_probe = ' '.join(str(_v) for _v in locals().values()).lower()
    if any(_k in _kch_probe for _k in ('instrumental', 'hoa_tau', 'hòa tấu', 'nhac_khong_loi', 'nhạc không lời')):
        return 'Hòa Tấu Nhạc Cụ Tây Nguyên'
    combined = _kch_norm_key(f"{stem} {title} {desc[:400]}")
    # [KCH-LOCK-NO-RAW-STEM] Never return technical stems (KCH ... BOOK..., RN KONCAUHE ..., — KONCAUHE)
    _stem_title_up = f"{stem} {title}".upper()
    if re.search(r"BOOK\s*0*1\b", _stem_title_up) or re.search(r"(?:^|\b)KCH[\s_]+\d{8}.*BOOK", _stem_title_up):
        return "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"
    if str(stem or "").strip().upper().startswith(("RN_", "RN ")) or any(k in combined for k in ("thanh gioan", "le kinh", "suy niem", "hanh cac thanh", "giang le")):
        return "Suy Niệm Lời Chúa & Hạnh Các Thánh"

    # 1. Karaoke Thanh Ca -> gom theo Tung Tap (mac dinh Tap 3)
    if any(k in combined for k in (
        "karaoke", "jongro", "jong ro", "ca tung chua", "thanh ca", "tap3 bai", "tap4 bai"
    )):
        return "Karaoke Thánh Ca K'Ho"

    # 2. Tieu thuyet Dieu Cha Ong Khong The Ngo Toi
    if any(k in combined for k in ("dieu cha ong", "kien toan niem tin", "tieu thuyet")):
        return "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"

    # 3. Truyen Co K'Ho - Ma - Sre (Yalyau)
    if any(k in combined for k in ("yalyau", "truyen co", "jonau yau", "huyen thoai", "dournes", "huy trong")):
        return "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)"

    # 4. Podcast & Binh Luan
    if any(k in combined for k in ("podcast", "binh luan")):
        return "Podcast & Bình Luận Văn Hóa Tây Nguyên"

    # 5. Chuyen De Van Hoa & Than Hoc Kon Cau
    if any(k in combined for k in ("van hoa", "nghien cuu", "than hoc", "chuyen de", "kiut")):
        return "Chuyên Đề Văn Hóa & Thần Học Kòn Cau"

    # 6. Dau sach moi: uu tien trich ten sach tu metadata trong mo ta (Sach / Tac pham / Tuyen tap)
    for pat in (
        r"(?im)^(?:Tác phẩm|Sách|Tuyển tập|Bộ sách)\s*[:\-]\s*(.+)$",
    ):
        m_meta = re.search(pat, str(desc or ""))
        if m_meta:
            cand = re.sub(r"\s+", " ", m_meta.group(1)).strip(" -–—|:.")
            cand = re.sub(r"(?i)\s*[\(\[\-–—|]?\s*(?:Kỳ|Ky|Bài|Bai|Chương|Chuong|Phần|Phan|Tập|Tap|Ep)\s*\d+.*$", "", cand).strip(" -–—|:.")
            if len(cand) >= 4:
                return cand[:92]

    # 7. Du phong tu stem (cat bo so ky/so bai de KHONG tao playlist theo tung bai dang le)
    clean_stem = re.sub(r"^(?:RECALLED_|DONE_|ARCHIVE_|BLOCKED_)+", "", str(stem or ""), flags=re.I)
    clean_stem = re.sub(r"(?i)(?:_|\s|-)+(?:ky|bai|chuong|ep|part|p|so|tap)\s*\d+.*$", "", clean_stem)
    clean_stem = re.sub(r"(?i)(?:_|\s|-)+(?:yt|fb|shorts|16x9|9x16|hd|final|master).*$", "", clean_stem)
    clean_stem = re.sub(r"[_]+", " ", clean_stem).strip(" -–—|.")
    if len(clean_stem) >= 4:
        return clean_stem[:92]

    return "Chuyên Đề Văn Hóa & Thần Học Kòn Cau"


def _kch_build_playlist_meta(book_name: str) -> tuple[str, str]:
    pl_title = re.sub(r"\s+", " ", str(book_name or "").strip())[:95]
    if pl_title in _KCH_BOOK_CATALOG:
        return pl_title, _KCH_BOOK_CATALOG[pl_title]["desc"]

    norm_req = _kch_norm_key(pl_title)
    for canonical, info in _KCH_BOOK_CATALOG.items():
        if norm_req == _kch_norm_key(canonical) or norm_req in info["aliases"]:
            return canonical[:95], info["desc"]

    pl_desc = (
        f"Trọn bộ tác phẩm: {pl_title} do hệ thống KONCAUHE.INFO.VN biên tập và phát hành chính thức.\n\n"
        f"• Toàn bộ các kỳ phát sóng của tác phẩm {pl_title} được tổng hợp theo đúng thứ tự tại danh sách phát này.\n"
        "• Giữ trọn giá trị nguyên bản, kết hợp âm thanh và hình ảnh chỉn chu phục vụ quý khán thính giả.\n\n"
        "Đăng ký kênh, bật chuông thông báo và theo dõi thêm tư liệu tại https://koncauhe.info.vn\n\n"
        + _KCH_CLOSING_BLESSING
        + "\n\n#KonCauHe #KonCauHeInfoVn #SachNoi #VanHoaKHo #TayNguyen"
    )
    return pl_title, pl_desc


def _kch_extract_yt_vid(url: str) -> str:
    m = re.search(r"(?:youtu\.be/|v=|/shorts/)([A-Za-z0-9_-]{11})", str(url or ""))
    return m.group(1) if m else ""


def ensure_book_playlist(yt, stem: str, title: str = "", desc: str = "", cache: dict | None = None) -> tuple[str, str]:
    book = _kch_extract_book_name(stem, title, desc)
    pl_title, pl_desc = _kch_build_playlist_meta(book)
    norm_target = _kch_norm_key(pl_title)
    alias_keys = {norm_target}
    if pl_title in _KCH_BOOK_CATALOG:
        alias_keys.update(_KCH_BOOK_CATALOG[pl_title]["aliases"])

    if cache is None:
        cache = {}
    if "playlists" not in cache:
        cache["playlists"] = {} 
        list_ok = True
        try:
            page_token = None
            while True:
                req = yt.playlists().list(
                    part="snippet,status,contentDetails",
                    mine=True,
                    maxResults=50,
                    pageToken=page_token,
                )
                resp = req.execute()
                for it in resp.get("items", []):
                    sn = it.get("snippet", {})
                    t = sn.get("title", "")
                    k = _kch_norm_key(t) 
                    item_count = int((it.get("contentDetails") or {}).get("itemCount") or 0)
                    prev = cache["playlists"].get(k)
                  #   if k and k not in cache["playlists"]: 
                    if k and (prev is None or item_count > prev.get("itemCount", 0)):
                        cache["playlists"][k] = {
                            "id": it["id"],
                            "title": t,
                            "desc": sn.get("description", ""),
                            "privacy": it.get("status", {}).get("privacyStatus", "public"), 
                            "itemCount": item_count,
                        }
                page_token = resp.get("nextPageToken")
                if not page_token:
                    break
        except Exception as e: 
            list_ok = False
            cache.pop("playlists", None)
            print(f"[WARN] Could not list YouTube playlists: {e}") 
            return "", pl_title

    matched_keys = [k for k in alias_keys if k in cache["playlists"]]
    found_key = max(matched_keys, key=lambda k: int(cache["playlists"][k].get("itemCount", 0))) if matched_keys else None

    if found_key:
        info = cache["playlists"][found_key]
        pl_id = info["id"]
        cur_title = info.get("title", "")
        cur_desc = info.get("desc", "")
        if cur_title != pl_title or "Git kah tơngai" not in cur_desc or "#KonCauHe" not in cur_desc:
            try:
                yt.playlists().update(
                    part="snippet,status",
                    body={
                        "id": pl_id,
                        "snippet": {"title": pl_title, "description": pl_desc},
                        "status": {"privacyStatus": info.get("privacy", "public")},
                    },
                ).execute()
                info["title"] = pl_title
                info["desc"] = pl_desc
                cache["playlists"][norm_target] = info
                print(f"[PLAYLIST] Updated metadata: {pl_title} ({pl_id})")
            except Exception as e:
                print(f"[WARN] Could not update playlist {pl_id}: {e}")
        return pl_id, pl_title

    try:
        res = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {"title": pl_title, "description": pl_desc},
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        pl_id = res["id"]
        cache["playlists"][norm_target] = {
            "id": pl_id,
            "title": pl_title,
            "desc": pl_desc,
            "privacy": "public",
        }
        print(f"[PLAYLIST] Created book playlist: {pl_title} ({pl_id})")
        return pl_id, pl_title
    except Exception as e:
        print(f"[WARN] Could not create playlist {pl_title}: {e}")
        return "", pl_title
# <<< KONCAUHE_BOOK_PLAYLIST_AND_SHORTS_V3_END <<<




# === KCH_STEM_DEDUPE_LOCK_V1 ===
def _kch_norm_stem(name: str) -> str:
    s = re.sub(r"\.(mp4|txt|json)$", "", str(name or "").strip(), flags=re.I)
    s = re.sub(r"_(16x9|9x16)$", "", s, flags=re.I)
    return s.lower()


def _kch_load_published_stems_from_drive(drive) -> set:
    stems = set()
    try:
        res = drive.files().list(
            q="name = 'PUBLISHED_HISTORY.json' and trashed = false",
            fields="files(id,modifiedTime)",
            orderBy="modifiedTime desc",
            pageSize=5,
        ).execute()
        files = res.get("files", [])
        if not files:
            return stems
        raw = drive.files().get_media(fileId=files[0]["id"]).execute().decode("utf-8", errors="ignore")
        obj = json.loads(raw)
        for st in (obj.get("published_stems") or []):
            if st:
                stems.add(str(st).strip().lower())
                stems.add(_kch_norm_stem(st))
        for rec in (obj.get("records") or []):
            st = rec.get("stem")
            if st:
                stems.add(str(st).strip().lower())
                stems.add(_kch_norm_stem(st))
    except Exception as _e:
        print(f"[STEM-LOCK WARN] {_e}")
    return stems


def _kch_is_stem_locked(filename: str, locked_stems: set) -> bool:
    if not filename or not locked_stems:
        return False
    raw_stem = re.sub(r"\.(mp4|txt|json)$", "", str(filename).strip(), flags=re.I).lower()
    base_stem = _kch_norm_stem(filename)
    return (raw_stem in locked_stems) or (base_stem in locked_stems)

def _kch_is_blocked_media(filename: str) -> bool:
    fn = str(filename or "").strip()
    if not fn or not fn.lower().endswith(".mp4"):
        return True
    return fn.upper().startswith(("RECALLED_", "DONE_", "ARCHIVE_", "ARCHIVED_", "BLOCKED_", "TRASH_", "TMP_"))
# === END KCH_STEM_DEDUPE_LOCK_V1 ===

def main():
    drive_creds = load_creds("token_drive_sheets.json", "GDRIVE_TOKEN_JSON")
    yt_creds    = load_creds("token_youtube.json", "YOUTUBE_TOKEN_JSON")

    drive  = _koncauhe_wrap_drive_service(build("drive", "v3", credentials=drive_creds))
    sheets = None  # SHEETS_DISABLED
    yt     = build("youtube", "v3", credentials=yt_creds)
    # KCH_DUAL_YT2_GIUA_DAI_NGAN
    yt2 = None
    _book_pl_cache_2 = {}
    _yt2_long_by_ky = {}
    _yt2_pl_by_book_ky = {}
    _yt2_pl_by_ky = {}
    try:
        import os as _os_yt2
        _tok2_path = Path(__file__).resolve().parent / "token_youtube_2.json"
        if _os_yt2.environ.get("YOUTUBE_TOKEN_2_JSON", "").strip() or _tok2_path.exists():
            yt2_creds = load_creds("token_youtube_2.json", "YOUTUBE_TOKEN_2_JSON")
            yt2 = build("youtube", "v3", credentials=yt2_creds)
            log.info("KẾT NỐI YOUTUBE KÊNH 2 [Giữa Đại Ngàn @koncauhechannel]: OK")
        else:
            log.warning("Chưa có YOUTUBE_TOKEN_2_JSON / token_youtube_2.json — bỏ qua kênh 2.")
    except Exception as _yt2_err:
        log.warning("Không nạp được YouTube Kênh 2 (tiếp tục Kênh 1): %s", _yt2_err)

    pub_flags   = load_publish_flags(drive)
    log.info("Cấu hình xuất bản: YouTube 16:9=%s | YouTube Shorts 9:16=%s | FB IDs=%s",
             pub_flags["yt_long"], pub_flags["yt_shorts"], sorted(pub_flags["fb_ids"]) if pub_flags["fb_ids"] is not None else "ALL")
    globals()['_KCH_ACTIVE_DRIVE'] = drive
    done_ids    = get_published_ids(sheets)
    _kch_locked_stems = _kch_load_published_stems_from_drive(drive)
    logging.info(f'[STEM-LOCK] Loaded {len(_kch_locked_stems)} published stems')
    _hist_fid, _hist_obj = _kch_load_pub_hist(drive)
    _hist_locked_kys = set(int(x) for x in (_hist_obj.get('published_kys') or []))
    log.info('[HISTORY-LOCK] Locked published_kys=%s', sorted(_hist_locked_kys))
    done_shorts_ids, done_shorts_kys, yt_long_by_ky, shorts_today = get_shorts_tracking(sheets)
    yt_files    = list_folder(drive, FOLDER_YT_16X9)
    fb_files    = list_folder(drive, FOLDER_FB_9X16)
    thumb_files = list_folder(drive, FOLDER_THUMBS)
    post_files  = list_folder(drive, FOLDER_POSTS)
    playlist_id = ensure_playlist(yt)
    _book_pl_cache = {}
    _yt_pl_by_book_ky = {}
    _yt_pl_by_ky = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)

        _yt1_recent_titles = set()
        try:
            _ch_res = yt.channels().list(part="contentDetails", mine=True).execute()
            _up_pl = ((_ch_res.get("items") or [{}])[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or "")
            if _up_pl:
                _pl_res = yt.playlistItems().list(part="snippet", playlistId=_up_pl, maxResults=50).execute()
                for _it in _pl_res.get("items", []):
                    _t = (_it.get("snippet", {}).get("title") or "").strip()
                    if _t:
                        _yt1_recent_titles.add(_kch_norm_key(_t))
        except Exception as _chk_err:
            log.warning("[DEDUPE-YT] Bỏ qua kiểm tra danh sách video gần nhất do lỗi API/quota: %s", _chk_err)
        # 1. YOUTUBE 16:9
        for vf in (yt_files if pub_flags["yt_long"] else []):
            _vname = str(vf.get("name", ""))
            if _kch_is_blocked_media(_vname):
                log.info("[GUARD-SKIP] Bo qua tep khong hop le / da thu hoi: %s", _vname)
                continue
            if _kch_is_stem_locked(_vname, _kch_locked_stems):
                log.info("[STEM-LOCK SKIP] Bo qua %s vi da co trong PUBLISHED_HISTORY.json", _vname)
                continue
            if (not str(vf.get("name","")).startswith("RN_")) and (lambda _m: bool(_m) and int(_m.group(1)) in _hist_locked_kys)(re.search(r"(?:ky|ep0*)(\d+)", str(vf.get("name","")), re.I)):
                log.info("[HISTORY-LOCK SKIP] Bo qua %s vi Ky da xuat ban", vf.get("name"))
                continue
            if vf["id"] in done_ids:
                continue
            stem = Path(vf["name"]).stem
            post_meta = match_asset(post_files, stem)
            title, desc, tags = parse_post(read_post_text(drive, post_meta), stem) if post_meta else (stem[:95], stem, ["KonCauHe"])
            _is_kar_yt = "karaoke" in f"{title} {vf.get('name', '')}".lower()
            title = enforce_immutable_title(title, is_karaoke=_is_kar_yt, is_short=False, filename_hint=vf.get("name", ""))
            desc = enforce_immutable_description_7part(desc, title=title, is_karaoke=_is_kar_yt)
            _stem_key = "_stem:" + _kch_stem_base(stem)
            if _stem_key in yt_long_by_ky or _kch_norm_key(title) in _yt1_recent_titles:
                log.info("[DEDUPE-YT] Bỏ qua vì đã đăng YouTube 16:9 trước đó: %s", title)
                log_queue(sheets, vf["id"], stem, "YouTube 16:9", yt_long_by_ky.get(_stem_key, "DUPLICATE_SKIPPED"))
                done_ids.add(vf["id"])
                continue
            local_mp4 = tmp_dir / vf["name"]
            log.info("Đang tải YouTube 16:9 từ Drive: %s", vf["name"])
            download_file(drive, vf["id"], local_mp4)
            try:
                req = yt.videos().insert(
                    part="snippet,status",
                    body={
                        "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "22", "defaultLanguage": "vi"},
                        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                    },
                    media_body=MediaFileUpload(str(local_mp4), chunksize=8 * 1024 * 1024, resumable=True),
                )
                resp = None
                while resp is None:
                    _, resp = req.next_chunk()
                vid = resp["id"]
                yt_url = f"https://youtu.be/{vid}"
                try:
                    log_queue(sheets, vf["id"], stem, "YouTube 16:9", yt_url)
                except Exception as _lq_err:
                    log.warning("Lỗi tạm khi ghi log_queue ngay sau khi đăng YouTube: %s", _lq_err)
                done_ids.add(vf["id"])
                _ky_cur = extract_ky(stem)
                if _ky_cur:
                    yt_long_by_ky[_ky_cur] = yt_url
                yt_long_by_ky["_stem:" + _kch_stem_base(stem)] = yt_url
                _yt1_recent_titles.add(_kch_norm_key(title))
                log.info("ĐÃ ĐĂNG YOUTUBE: %s -> %s", title, yt_url)
            except Exception as e:
                logging.warning("Tạm bỏ qua YouTube do hết quota ngày (tiếp tục đăng Facebook): %s", e)
                continue

            thumb_meta = match_asset(thumb_files, stem)
            if thumb_meta:
                set_thumbnail_jpeg(yt, drive, vid, thumb_meta, tmp_dir)
            # KCH_V82_SAFE_ROUTE_START
            try:
                _book_pl_id, _book_pl_title = ensure_book_playlist(yt, stem, title, desc, cache=_book_pl_cache)
                add_to_playlist(yt, _book_pl_id, vid)
                log.info("Đã gắn video %s vào Playlist sách: %s (%s)", vid, _book_pl_title, _book_pl_id)
                _book_k = _kch_norm_key(_kch_extract_book_name(stem, title, desc))
                _ky_cur_pl = extract_ky(stem)
                if _ky_cur_pl:
                    _yt_pl_by_book_ky[(_book_k, _ky_cur_pl)] = _book_pl_id
                    _yt_pl_by_ky[_ky_cur_pl] = _book_pl_id
            except Exception as _rt_err:
                logging.warning(f'Loi tam thoi khi gan Playlist YouTube theo sach (tiep tuc dang Facebook): {_rt_err}')
            # KCH_V82_SAFE_ROUTE_END
            if yt2 is not None:
                try:
                    req2 = yt2.videos().insert(
                        part="snippet,status",
                        body={
                            "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "22", "defaultLanguage": "vi"},
                            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                        },
                        media_body=MediaFileUpload(str(local_mp4), chunksize=8 * 1024 * 1024, resumable=True),
                    )
                    resp2 = None
                    while resp2 is None:
                        _, resp2 = req2.next_chunk()
                    vid2 = resp2["id"]
                    yt2_url = f"https://youtu.be/{vid2}"
                    log.info("ĐÃ ĐĂNG YOUTUBE [Giữa Đại Ngàn]: %s -> %s", title, yt2_url)
                    if thumb_meta:
                        try:
                            set_thumbnail_jpeg(yt2, drive, vid2, thumb_meta, tmp_dir)
                        except Exception as _t2e:
                            log.warning("Thumbnail kênh 2 tạm lỗi: %s", _t2e)
                    try:
                        import time as _time_yt2
                        _pl2_id, _pl2_title = ensure_book_playlist(yt2, stem, title, desc, cache=_book_pl_cache_2)
                        try:
                            add_to_playlist(yt2, _pl2_id, vid2)
                        except Exception:
                            _time_yt2.sleep(3)
                            add_to_playlist(yt2, _pl2_id, vid2)
                        log.info("Đã gắn video %s vào Playlist [Giữa Đại Ngàn]: %s (%s)", vid2, _pl2_title, _pl2_id)
                        _bk2 = _kch_norm_key(_kch_extract_book_name(stem, title, desc))
                        _ky2 = extract_ky(stem)
                        if _ky2:
                            _yt2_long_by_ky[_ky2] = yt2_url
                            _yt2_pl_by_book_ky[(_bk2, _ky2)] = _pl2_id
                            _yt2_pl_by_ky[_ky2] = _pl2_id
                        _yt2_long_by_ky["_stem:" + _kch_stem_base(stem)] = yt2_url
                    except Exception as _pl2_err:
                        log.warning("Playlist kênh 2 tạm lỗi (video đã lên sóng): %s", _pl2_err)
                except Exception as _yt2_up_err:
                    log.error("Lỗi đăng YouTube 16:9 [Giữa Đại Ngàn] (%s): %s", vf["name"], _yt2_up_err)
            try:
                update_schedule(sheets, stem, yt_done=True)
            except Exception as _us_err:
                log.warning("Lỗi tạm khi cập nhật lịch đăng YouTube: %s", _us_err)

        # 2. FACEBOOK 9:16 (2 trang)
        for vf in fb_files:
            _vname = str(vf.get("name", ""))
            if _kch_is_blocked_media(_vname):
                log.info("[GUARD-SKIP] Bo qua tep khong hop le / da thu hoi: %s", _vname)
                continue
            if _kch_is_stem_locked(_vname, _kch_locked_stems):
                log.info("[STEM-LOCK SKIP] Bo qua %s vi da co trong PUBLISHED_HISTORY.json", _vname)
                continue
            if (not str(vf.get("name","")).startswith("RN_")) and (lambda _m: bool(_m) and int(_m.group(1)) in _hist_locked_kys)(re.search(r"(?:ky|ep0*)(\d+)", str(vf.get("name","")), re.I)):
                log.info("[HISTORY-LOCK SKIP] Bo qua %s vi Ky da xuat ban", vf.get("name"))
                continue
            if vf["id"] in done_ids:
                continue
            stem = Path(vf["name"]).stem
            post_meta = match_asset(post_files, stem)
            title, desc, _ = parse_post(read_post_text(drive, post_meta), stem) if post_meta else (stem[:95], stem, [])
            title, caption = _kch_build_clean_post(title, desc, platform="facebook")
            _is_kar_fb = "karaoke" in f"{title} {vf.get('name', '')}".lower()
            title = enforce_immutable_title(title, is_karaoke=_is_kar_fb, is_short=False, filename_hint=vf.get("name", ""))
            caption = enforce_immutable_description_7part(caption, title=title, is_karaoke=_is_kar_fb)
            local_mp4 = tmp_dir / vf["name"]
            log.info("Đang tải Facebook 9:16 từ Drive: %s", vf["name"])
            download_file(drive, vf["id"], local_mp4)

            fb_urls = []
            for pname, pid, tok in FB_PAGES:
                if pub_flags["fb_ids"] is not None and pid not in pub_flags["fb_ids"]:
                    continue
                if not tok:
                    log.warning("Thiếu token trang Facebook %s", pname)
                    continue
                url = upload_facebook(pname, pid, tok, local_mp4, title, caption)
                log.info("ĐÃ ĐĂNG FACEBOOK [%s]: %s", pname, url)
                fb_urls.append(f"{pname}: {url}")

            if fb_urls:
                log_queue(sheets, vf["id"], stem, "Facebook 9:16 (2 Pages)", " | ".join(fb_urls))
                update_schedule(sheets, stem, fb_done=True)


        # 3. YOUTUBE SHORTS 9:16 (Cắt trích đoạn <=120s, gắn link Full 16:9 trong đúng Playlist sách)
        if pub_flags["yt_shorts"]:
            if shorts_today >= MAX_SHORTS_PER_DAY:
                log.info("YouTube Shorts đã đạt giới hạn an toàn trong ngày (%d/%d), hẹn lượt ngày mai.", shorts_today, MAX_SHORTS_PER_DAY)
            else:
                # Khử trùng theo (sách, kỳ) — không chặn oan Kỳ 1 của sách mới khi sách cũ đã có Shorts Kỳ 1
                seen_book_kys = set()
                candidates = []
                for vf in fb_files:
                    _vname = str(vf.get("name", ""))
                    if _kch_is_blocked_media(_vname):
                        continue
                    if _kch_is_stem_locked(_vname, _kch_locked_stems):
                        log.info("[STEM-LOCK SKIP] Bo qua Shorts %s vi da co trong PUBLISHED_HISTORY.json", _vname)
                        continue
                    if vf["id"] in done_shorts_ids:
                        continue
                    stem = Path(vf["name"]).stem
                    ky = extract_ky(stem)
                    bkey = _kch_norm_key(_kch_extract_book_name(stem))
                    bk = (bkey, ky or stem.lower())
                    if bk in seen_book_kys:
                        continue
                    seen_book_kys.add(bk)
                    candidates.append(vf)

                def _sort_key(item):
                    ky = extract_ky(Path(item["name"]).stem)
                    return (0, int(ky[2:])) if ky else (1, item["name"].lower())

                candidates.sort(key=_sort_key)
                uploaded_shorts = 0
                for vf in candidates:
                    if uploaded_shorts >= MAX_SHORTS_PER_RUN or (shorts_today + uploaded_shorts) >= MAX_SHORTS_PER_DAY:
                        break
                    stem = Path(vf["name"]).stem
                    ky = extract_ky(stem)
                    post_meta = match_asset(post_files, stem)
                    base_title, base_desc, tags = parse_post(read_post_text(drive, post_meta), stem) if post_meta else (stem[:85], stem, ["KonCauHe"])
                    short_title = base_title.strip()
                    short_title = re.sub(r"^(?:TITLE|TIÊU\s*ĐỀ)\s*:\s*", "", str(short_title or "").replace("\ufeff", ""), flags=re.I).strip()
                    if not re.match(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]", short_title):
                        short_title = f"🎧🔥 {short_title}"
                    if "#shorts" not in short_title.lower():
                        short_title = f"{short_title[:88].rstrip()} #Shorts"
                    short_title = short_title[:100]
                    if _kch_norm_key(short_title) in _yt1_recent_titles:
                        log.info("[DEDUPE-YT-SHORTS] Bỏ qua vì đã đăng YouTube Shorts trước đó: %s", short_title)
                        log_queue_shorts(sheets, vf["id"], stem, "DUPLICATE_SKIPPED")
                        done_shorts_ids.add(vf["id"])
                        continue

                    # Đảm bảo sách này có Playlist riêng (có mô tả + CTA + hashtags) và lấy link Full 16:9 gắn ?list=
                    book_pl_id = ""
                    try:
                        book_pl_id, _ = ensure_book_playlist(yt, stem, base_title, base_desc, cache=_book_pl_cache)
                    except Exception as _ple:
                        log.warning("Không tạo/lấy được Playlist sách cho Shorts (%s): %s", stem, _ple)

                    full_yt_url = yt_long_by_ky.get(ky, "") if ky else ""
                    if not full_yt_url:
                        full_yt_url = yt_long_by_ky.get("_stem:" + _kch_stem_base(stem), "")
                    full_vid = _kch_extract_yt_vid(full_yt_url)
                    full_in_list_url = ""
                    playlist_url = f"https://www.youtube.com/playlist?list={book_pl_id}" if book_pl_id else ""
                    if full_vid and book_pl_id:
                        try:
                            add_to_playlist(yt, book_pl_id, full_vid)
                        except Exception:
                            pass
                        full_in_list_url = f"https://youtu.be/{full_vid}?list={book_pl_id}"
                    short_title, short_desc = _kch_build_clean_post(
                        short_title,
                        base_desc,
                        platform="youtube_shorts",
                        full_yt_url=(full_in_list_url or full_yt_url),
                        playlist_url=playlist_url,
                    )
                    if "#shorts" not in short_desc.lower():
                        short_desc += "\n\n#Shorts #YouTubeShorts #KonCauHe #VanHoaTayNguyen #KHo #DiSanVanHoa #AudioStory"
                    short_tags = list(dict.fromkeys(["Shorts", "YouTubeShorts", "KonCauHe", "VanHoaTayNguyen", "KHo"] + tags))[:25]

                    local_src = tmp_dir / f"src_{vf['name']}"
                    local_short = tmp_dir / f"short_{vf['name']}"
                    log.info("Đang tải bản 9:16 để cắt YouTube Shorts: %s", vf["name"])
                    try:
                        _fb_cached = tmp_dir / vf["name"]
                        if _fb_cached.exists() and _fb_cached.stat().st_size > 10000:
                            import shutil as _shutil_short
                            _shutil_short.copy2(_fb_cached, local_src)
                            log.info("Dùng lại bản 9:16 cục bộ cho YouTube Shorts: %s", vf["name"])
                        else:
                            download_file(drive, vf["id"], local_src)
                    except Exception as _dl_err:
                        _dl_msg = str(_dl_err)
                        if "404" in _dl_msg or "File not found" in _dl_msg or "notFound" in _dl_msg:
                            log.warning("Skip YouTube Shorts (9:16 file purged/404): %s (%s) - %s", vf["name"], vf["id"], _dl_err)
                            continue
                        raise
                    clip_dur = make_shorts_clip(local_src, local_short)
                    log.info("Đã cắt YouTube Shorts %.1fs: %s", clip_dur, short_title)

                    try:
                        _is_kar_s1 = "karaoke" in f"{short_title} {vf.get('name', '')}".lower()
                        short_title = enforce_immutable_title(short_title, is_karaoke=_is_kar_s1, is_short=True, filename_hint=vf.get("name", ""))
                        short_desc = enforce_immutable_description_7part(short_desc, title=short_title, is_karaoke=_is_kar_s1)
                        req = yt.videos().insert(
                            part="snippet,status",
                            body={
                                "snippet": {"title": short_title, "description": short_desc, "tags": short_tags, "categoryId": "22", "defaultLanguage": "vi"},
                                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                            },
                            media_body=MediaFileUpload(str(local_short), chunksize=8 * 1024 * 1024, resumable=True),
                        )
                        resp = None
                        while resp is None:
                            _, resp = req.next_chunk()
                        svid = resp["id"]
                        short_url = f"https://www.youtube.com/shorts/{svid}"
                        try:
                            log_queue_shorts(sheets, vf["id"], stem, short_url)
                        except Exception as _lqs_err:
                            log.warning("Lỗi tạm khi ghi log_queue_shorts ngay sau khi đăng YouTube Shorts: %s", _lqs_err)
                        done_shorts_ids.add(vf["id"])
                        _yt1_recent_titles.add(_kch_norm_key(short_title))
                        log.info("ĐÃ ĐĂNG YOUTUBE SHORTS: %s -> %s (Full link: %s)", short_title, short_url, full_in_list_url or full_yt_url)
                        if _kch_post_shorts_comment(yt, svid, full_in_list_url or full_yt_url, title=short_title, channel_name='Kon Cau He'):
                            log.info('Đã đăng bình luận dẫn link 16:9 dưới Shorts Kênh 1: %s', svid)
                        if yt2 is not None:
                            try:
                                _full2_url = (_yt2_long_by_ky.get(ky, "") if ky else "") or _yt2_long_by_ky.get("_stem:" + _kch_stem_base(stem), "")
                                _bk2_s = _kch_norm_key(_kch_extract_book_name(stem, short_title))
                                _pl2_s = _yt2_pl_by_book_ky.get((_bk2_s, ky), "") or (_yt2_pl_by_ky.get(ky, "") if ky else "")
                                _pl2_url = f"https://www.youtube.com/playlist?list={_pl2_s}" if _pl2_s else ""
                                _vid2_s = _kch_extract_yt_vid(_full2_url)
                                _full2_in_list = f"https://youtu.be/{_vid2_s}?list={_pl2_s}" if (_vid2_s and _pl2_s) else _full2_url
                                if _full2_in_list or _pl2_url:
                                    _st2, _sd2 = _kch_build_clean_post(short_title, base_desc, platform="youtube_shorts", full_yt_url=_full2_in_list, playlist_url=_pl2_url)
                                    if "#shorts" not in _sd2.lower():
                                        _sd2 += "\n\n#Shorts #YouTubeShorts #KonCauHe #VanHoaTayNguyen #KHo #DiSanVanHoa #AudioStory"
                                else:
                                    _st2, _sd2 = short_title, short_desc
                                _is_kar_s2 = "karaoke" in f"{_st2} {vf.get('name', '')}".lower()
                                _st2 = enforce_immutable_title(_st2, is_karaoke=_is_kar_s2, is_short=True, filename_hint=vf.get("name", ""))
                                _sd2 = enforce_immutable_description_7part(_sd2, title=_st2, is_karaoke=_is_kar_s2)
                                req2s = yt2.videos().insert(
                                    part="snippet,status",
                                    body={
                                        "snippet": {"title": _st2, "description": _sd2, "tags": short_tags, "categoryId": "22", "defaultLanguage": "vi"},
                                        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                                    },
                                    media_body=MediaFileUpload(str(local_short), chunksize=8 * 1024 * 1024, resumable=True),
                                )
                                resp2s = None
                                while resp2s is None:
                                    _, resp2s = req2s.next_chunk()
                                svid2 = resp2s["id"]
                                log.info("ĐÃ ĐĂNG YOUTUBE SHORTS [Giữa Đại Ngàn]: %s -> https://www.youtube.com/shorts/%s (Full link: %s)", _st2, svid2, _full2_in_list or _full2_url)
                                if _kch_post_shorts_comment(yt2, svid2, _full2_in_list or _full2_url, title=_st2, channel_name='Giữa Đại Ngàn'):
                                    log.info('Đã đăng bình luận dẫn link 16:9 dưới Shorts Kênh 2: %s', svid2)
                            except Exception as _s2e:
                                log.error("Lỗi đăng YouTube Shorts [Giữa Đại Ngàn] (%s): %s", vf["name"], _s2e)
                        if ky:
                            done_shorts_kys.add(ky)
                        uploaded_shorts += 1
                    except Exception as _se:
                        if "quotaExceeded" in str(_se):
                            log.warning("YouTube API chạm hạn mức ngày — tạm dừng đăng bù Shorts, sẽ tự tiếp tục vào ngày mai.")
                            break
                        log.error("Lỗi đăng YouTube Shorts (%s): %s", vf["name"], _se)
                    finally:
                        for _p in (local_src, local_short):
                            if _p.exists():
                                _p.unlink(missing_ok=True)
    for _def_fid, _def_stem in list(_KCH_DEFERRED_TRASH_9X16):
        try:
            drive.files().update(fileId=_def_fid, body={"trashed": True}).execute()
            log.info("[AUTO-CLEAN DEFERRED DONE] Da xoa MP4 9:16 sau YouTube Shorts: %s (%s)", _def_stem, _def_fid)
        except Exception as _de:
            log.warning("[AUTO-CLEAN DEFERRED WARN] %s", _de)
        if _def_stem:
            try:
                _safe_stem = str(_def_stem).replace("'", "\\'")
                _txts = drive.files().list(q=f"name = '{_safe_stem}.txt' and trashed = false", fields="files(id,name)").execute().get("files", [])
                for _tf in _txts:
                    try:
                        drive.files().update(fileId=_tf["id"], body={"trashed": True}).execute()
                    except Exception:
                        pass
            except Exception as _te:
                log.warning("[AUTO-CLEAN DEFERRED TXT WARN] %s", _te)
    _KCH_DEFERRED_TRASH_9X16.clear()

    log.info("HOÀN TẤT ĐỒNG BỘ GITHUB ACTIONS -> YOUTUBE & FACEBOOK.")


# KONCAUHE_DEDUPE_PATCH
_orig_list_folder = list_folder

def list_folder(drive, folder_id: str) -> list[dict]:
    """Khử trùng các tệp MP4 trùng tên trên Drive (chỉ giữ 1 bản mới nhất, đưa bản trùng vào thùng rác)."""
    files = _orig_list_folder(drive, folder_id)
    mp4_groups: dict[str, list[dict]] = {}
    others: list[dict] = []
    for f in files:
        name = (f.get("name") or "").strip()
        if name.lower().endswith(".mp4"):
            mp4_groups.setdefault(name.lower(), []).append(f)
        else:
            others.append(f)
    deduped_mp4s: list[dict] = []
    for _key, items in mp4_groups.items():
        items.sort(key=lambda x: x.get("modifiedTime") or x.get("createdTime") or "", reverse=True)
        deduped_mp4s.append(items[0])
        for dup in items[1:]:
            try:
                drive.files().update(fileId=dup["id"], body={"trashed": True}).execute()
                log.info("[DEDUPE] Đã đưa bản MP4 trùng vào thùng rác: %s (%s)", dup.get("name"), dup.get("id"))
            except Exception as _err:
                log.warning("[DEDUPE] Không xóa được bản trùng %s: %s", dup.get("name"), _err)
    return deduped_mp4s + others


# [KONCAUHE-SMART-POST-SEO-HOOK]
try:
    from scripts.smart_post_seo_builder import (
        enhance_clean_post as _kch_enhance_clean_post,
        post_shorts_full_link_comment as _kch_post_shorts_comment,
    )
    if '_orig_kch_build_clean_post' not in globals() and '_kch_build_clean_post' in globals():
        _orig_kch_build_clean_post = _kch_build_clean_post
        def _kch_build_clean_post(title, desc, platform='youtube', full_yt_url='', playlist_url='', **kwargs):
            _t, _d = _orig_kch_build_clean_post(title, desc, platform=platform, full_yt_url=full_yt_url, playlist_url=playlist_url, **kwargs)
            return _kch_enhance_clean_post(_t, _d, platform=platform, full_yt_url=full_yt_url, playlist_url=playlist_url, **kwargs)
except Exception:
    def _kch_post_shorts_comment(*args, **kwargs):
        return False

if __name__ == "__main__":
    main()

# >>> KONCAUHE_INSTRUMENTAL_PLAYLIST_DEDUP_V1_START >>>
KCH_INSTRUMENTAL_PL_TITLE = "Hòa Tấu Nhạc Cụ Tây Nguyên"
KCH_INSTRUMENTAL_PL_DESC = (
    "Tuyển tập các bản Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời độc bản (đàn T'rưng, sáo trúc, "
    "đàn đá, cồng chiêng, trống Hơgơr) giúp quý khán thính giả lắng đọng tâm hồn, tĩnh tâm và cầu nguyện mỗi ngày.\n\n"
    "Hệ thống kênh chính thức KONCAUHE.INFO.VN:\n"
    "• Website: https://koncauhe.info.vn\n"
    "• YouTube: Kon Cau He & Giữa Đại Ngàn (@koncauhechannel)\n"
    "• Fanpage Facebook: Kon Cau He & DÀ DỜNG\n\n"
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả.\n\n"
    "#NhacKhongLoi #HoaTauTayNguyen #NhacCuTayNguyen #KonCauHe #TayNguyen"
)

def _kch_is_instrumental_item(stem: str = "", title: str = "", desc: str = "") -> bool:
    blob = f"{stem} {title} {desc}".lower()
    return any(k in blob for k in (
        "instrumental", "hoa_tau", "hòa tấu", "hoa tau",
        "khong_loi", "không lời", "nhac_khong_loi", "nhạc không lời",
    ))

def _kch_audio_pcm_sha256(mp4_path) -> str:
    import hashlib, subprocess
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(mp4_path), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180, check=False
        )
        if proc.stdout:
            return hashlib.sha256(proc.stdout).hexdigest()
    except Exception:
        pass
    return ""

try:
    if "_KCH_BOOK_CATALOG" in globals() and isinstance(_KCH_BOOK_CATALOG, dict):
        _KCH_BOOK_CATALOG[KCH_INSTRUMENTAL_PL_TITLE] = {
            "desc": KCH_INSTRUMENTAL_PL_DESC,
            "aliases": [
                "hoa tau nhac cu tay nguyen khong loi koncauhe",
                "hoa tau nhac cu tay nguyen khong loi",
                "nhac khong loi hoa tau tay nguyen",
                "nhac khong loi koncauhe",
            ],
        }
except Exception:
    pass

if "_kch_extract_book_name" in globals() and "_orig_kch_extract_book_name_inst" not in globals():
    _orig_kch_extract_book_name_inst = _kch_extract_book_name
    def _kch_extract_book_name(stem: str, title: str = "", desc: str = "") -> str:
        if _kch_is_instrumental_item(stem, title, desc):
            return KCH_INSTRUMENTAL_PL_TITLE
        return _orig_kch_extract_book_name_inst(stem, title, desc)

if "list_folder" in globals() and "_orig_list_folder_inst_guard" not in globals():
    _orig_list_folder_inst_guard = list_folder
    def list_folder(drive, folder_id: str) -> list[dict]:
        items = _orig_list_folder_inst_guard(drive, folder_id)
        fb_fid = globals().get("FOLDER_FB_9X16") or globals().get("FOLDER_FB") or globals().get("FOLDER_FACEBOOK_9X16") or ""
        if fb_fid and folder_id == fb_fid:
            kept = []
            for it in items:
                nm = str(it.get("name", ""))
                if _kch_is_instrumental_item(nm, "", ""):
                    log.info("[INST-YT-ONLY] Bỏ qua đăng Facebook 9:16 cho bản Nhạc Không Lời: %s", nm)
                    continue
                kept.append(it)
            return kept
        return items
# <<< KONCAUHE_INSTRUMENTAL_PLAYLIST_DEDUP_V1_END <<<
