
KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    import re as _ai_re
    s = "" if text is None else str(text)
    paras = [p.strip() for p in _ai_re.split(r"\n\s*\n", s) if p.strip()]
    ai_pat = _ai_re.compile(
        r"(?i)(?:minh\s*bạch\s*(?:nguồn\s*)?ai|nhãn\s*công\s*bố\s*nội\s*dung\s*ai|công\s*bố\s*nội\s*dung\s*ai|containssyntheticmedia|ai\s*disclosure|công\s*cụ\s*ai\s*hỗ\s*trợ|hỗ\s*trợ\s*của\s*công\s*nghệ\s*ai)"
    )
    cleaned = []
    kept_ai = None
    for p in paras:
        if ai_pat.search(p):
            if kept_ai is None:
                kept_ai = p
            continue
        cleaned.append(p)
    ai_line = kept_ai or KCH_AI_DISCLOSURE_LINE
    # Dat dung 1 khoi AI duy nhat ngay truoc khoi hashtag cuoi (neu co)
    if cleaned and all(tok.startswith("#") for tok in cleaned[-1].split()):
        cleaned.insert(-1, ai_line)
    else:
        cleaned.append(ai_line)
    return "\n\n".join(cleaned).strip()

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
    is_karaoke_eff = bool(is_karaoke) or bool(_kch_re.search(r"(?i)(?:\bkaraoke\b|tone[\s_]+(?:gốc|goc|nam|nữ|nu)|song[\s_]*ca|hòa[\s_]*tấu|hoa[\s_]*tau)", f"{t} {hint}"))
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
    all_check_text = f"{title} {joined_lower} {' '.join(hashtag_paras)}".lower()
    is_karaoke_eff = bool(is_karaoke) or bool(_kch_re.search(r"(?i)(?:\bkaraoke\b|tone[\s_]+(?:gốc|goc|nam|nữ|nu)|song[\s_]*ca|hòa[\s_]*tấu|hoa[\s_]*tau|#karaoke)", all_check_text))
    if (not is_karaoke_eff) and ("git kah tơngai" not in joined_lower):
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
            vid_val = m.group(1) if m else ""
            if "ch2" in plat or "giữa đại ngàn" in plat or "giua dai ngan" in plat or "kenh 2" in plat or "kênh 2" in plat:
                soc["youtube_16x9_ch2"] = {"video_id": vid_val, "url": u_str, "page_id": "UCa8V_vrH51GOziSR9j4vPfg", "metrics": {"views": 0, "likes": 0, "comments": 0}}
            else:
                soc["youtube_16x9"] = {"video_id": vid_val, "url": u_str, "page_id": "UC41aaz97RlfAu-xKMGzFmfQ", "metrics": {"views": 0, "likes": 0, "comments": 0}}
        elif "facebook" in plat:
            for part in u_str.split("|"):
                pl = part.lower()
                mu = re.search(r"(https?://\S+)", part)
                mv = re.search(r"/videos/(\d+)|video_id=(\d+)|(\d{8,})", part)
                vid = (mv.group(1) or mv.group(2) or mv.group(3)) if mv else ""
                p_url = mu.group(1).strip() if mu else part.strip()
                if "kon cau he" in pl or "koncauhe" in pl or globals().get("_FB_PID_1", "") in part:
                    soc["facebook_koncauhe"] = {"video_id": vid, "url": p_url, "page_id": globals().get("_FB_PID_1", ""), "metrics": {"views": 0, "likes": 0, "comments": 0}}
                elif "da dong" in pl or "dadong" in pl or "dà dờn" in pl or globals().get("_FB_PID_2", "") in part:
                    soc["facebook_dadong"] = {"video_id": vid, "url": p_url, "page_id": globals().get("_FB_PID_2", ""), "metrics": {"views": 0, "likes": 0, "comments": 0}}
        rec = register_published_video(drive, DEFAULT_QUEUE_FOLDER_ID, {"stem": stem, "ky": ky_num, "title": str(stem or ""), "mode": os.getenv("KCH_MODE", "publish"), "status": "PUBLISHED", "environment": {"gh_repo": os.getenv("GITHUB_REPOSITORY", ""), "gh_run_id": os.getenv("GITHUB_RUN_ID", ""), "gh_workflow": os.getenv("GITHUB_WORKFLOW", "")}, "social_publications": soc, "artifacts_manifest": {"drive_json_file_id": os.getenv("KCH_DRIVE_JSON_FILE_ID", ""), "drive_assets_folder_id": os.getenv("KCH_DRIVE_ASSETS_FOLDER_ID", ""), "drive_output_file_ids": [file_id] if file_id else [], "github_run_id": os.getenv("GITHUB_RUN_ID", "")}})
        return str(rec.get("kch_video_id") or "")
    except Exception as _le:
        log.warning("[LEDGER WARN] %s", _le)
        return ""

# === KCH_PUBLISHER_GUARD_V3_START ===
_KCH_QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
_KCH_DEST_KEYS = ("yt_ch1", "yt_ch2", "fb_koncauhe", "fb_dadong", "yt_shorts_ch1", "yt_shorts_ch2")
_KCH_DEFERRED_TRASH_9X16 = []


def _kch_norm_stem(name: str) -> str:
    s = re.sub(r"\.(mp4|txt|json)$", "", str(name or "").strip(), flags=re.I)
    s = re.sub(r"_(16x9|9x16|shorts|reels)$", "", s, flags=re.I)
    return s.lower()


def _kch_dest_key(stem: str) -> str:
    return _kch_norm_stem(stem)


def _kch_is_blocked_media(filename: str) -> bool:
    fn = str(filename or "").strip()
    if not fn or not fn.lower().endswith(".mp4"):
        return True
    return fn.upper().startswith(("RECALLED_", "DONE_", "ARCHIVE_", "ARCHIVED_", "BLOCKED_", "TRASH_", "TMP_"))


def _kch_ensure_dest_locks(data: dict) -> dict:
    if not isinstance(data, dict):
        data = {}
    dl = data.get("dest_locks")
    need_migrate = not isinstance(dl, dict) or not any(dl.get(k) for k in _KCH_DEST_KEYS)
    if not isinstance(dl, dict):
        dl = {}
    for k in _KCH_DEST_KEYS:
        vals = dl.get(k)
        dl[k] = list(dict.fromkeys(str(x).strip().lower() for x in (vals or []) if str(x).strip()))
    if need_migrate:
        for rec in (data.get("records") or []):
            st = str(rec.get("stem") or "").strip()
            if not st:
                continue
            dk = _kch_dest_key(st)
            plat = str(rec.get("platform") or "").lower()
            url = str(rec.get("url") or "").lower()
            dest = str(rec.get("dest") or "").strip().lower()
            if dest in dl:
                if dk not in dl[dest]:
                    dl[dest].append(dk)
                continue
            if "youtube" in plat and "short" in plat:
                tkey = "yt_shorts_ch2" if ("ch2" in plat or "giữa đại ngàn" in plat or "giua dai ngan" in plat) else "yt_shorts_ch1"
                if dk not in dl[tkey]:
                    dl[tkey].append(dk)
            elif "youtube" in plat:
                tkey = "yt_ch2" if ("ch2" in plat or "giữa đại ngàn" in plat or "giua dai ngan" in plat) else "yt_ch1"
                if dk not in dl[tkey]:
                    dl[tkey].append(dk)
            elif "facebook" in plat:
                matched_fb = False
                if "kon cau he" in url or "koncauhe" in url or "1316484128206807" in url:
                    if dk not in dl["fb_koncauhe"]:
                        dl["fb_koncauhe"].append(dk)
                    matched_fb = True
                if "dà dờng" in url or "da dong" in url or "dadong" in url or "1206117449254754" in url:
                    if dk not in dl["fb_dadong"]:
                        dl["fb_dadong"].append(dk)
                    matched_fb = True
                if not matched_fb:
                    for fk in ("fb_koncauhe", "fb_dadong"):
                        if dk not in dl[fk]:
                            dl[fk].append(dk)
    data["dest_locks"] = {k: dl[k][-1000:] for k in _KCH_DEST_KEYS}
    return data


def _kch_load_pub_hist(drive):
    try:
        q = f"'{_KCH_QUEUE_FOLDER_ID}' in parents and name='PUBLISHED_HISTORY.json' and trashed=false"
        fs = drive.files().list(q=q, fields="files(id)", orderBy="modifiedTime desc", pageSize=5).execute().get("files", [])
        if fs:
            fid = fs[0]["id"]
            obj = json.loads(drive.files().get_media(fileId=fid).execute().decode("utf-8"))
            return fid, _kch_ensure_dest_locks(obj)
    except Exception as e:
        log.warning("Khong doc duoc PUBLISHED_HISTORY.json: %s", e)
    return None, _kch_ensure_dest_locks({"published_kys": [1, 2, 3, 4, 5], "published_stems": [], "records": []})


def _kch_save_pub_hist(drive, fid, data: dict):
    from googleapiclient.http import MediaInMemoryUpload
    data = _kch_ensure_dest_locks(data)
    data["updated_at_vn"] = datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    media = MediaInMemoryUpload(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
    if fid:
        drive.files().update(fileId=fid, media_body=media).execute()
        return fid
    created = drive.files().create(
        body={"name": "PUBLISHED_HISTORY.json", "parents": [_KCH_QUEUE_FOLDER_ID]},
        media_body=media,
        fields="id",
    ).execute()
    return created.get("id")


def _kch_is_dest_locked(hist_obj: dict, dest: str, stem: str) -> bool:
    if not stem or not isinstance(hist_obj, dict):
        return False
    dl = (hist_obj.get("dest_locks") or {}).get(dest) or []
    return _kch_dest_key(stem) in dl


def _kch_trash_drive_media(drive, file_id: str, stem: str, reason: str = ""):
    if not file_id:
        return
    try:
        drive.files().update(fileId=file_id, body={"trashed": True}).execute()
        log.info("[AUTO-CLEAN DRIVE] Da xoa MP4 (%s): %s (%s)", reason or "done", stem, file_id)
    except Exception as ce:
        log.warning("[AUTO-CLEAN WARN] %s", ce)
    if stem:
        try:
            safe_stem = str(stem).replace("'", "\\'")
            txts = drive.files().list(q=f"name = '{safe_stem}.txt' and trashed = false", fields="files(id,name)").execute().get("files", [])
            for tf in txts:
                try:
                    drive.files().update(fileId=tf["id"], body={"trashed": True}).execute()
                except Exception:
                    pass
        except Exception as te:
            log.warning("[AUTO-CLEAN TXT WARN] %s", te)


def _kch_record_dest_published(drive, file_id: str, stem: str, dest: str, platform: str, url: str, allow_global_lock: bool = True) -> dict:
    try:
        fid, data = _kch_load_pub_hist(drive)
        dk = _kch_dest_key(stem)
        m_ky = re.search(r"(?:ky|ep0*)(\d+)", str(stem or ""), re.I)
        ky_num = int(m_ky.group(1)) if (m_ky and not str(stem or "").startswith("RN_")) else None
        if dest in data["dest_locks"] and dk and dk not in data["dest_locks"][dest]:
            data["dest_locks"][dest].append(dk)
        _kch_vid = ""
        if url and "DUPLICATE" not in str(url):
            _kch_vid = _kch_assign_ledger_id(drive, file_id, stem, platform, url, ky_num)
            recs = list(data.get("records") or [])
            recs.append({
                "kch_video_id": _kch_vid,
                "ky": ky_num,
                "stem": stem,
                "dest": dest,
                "file_id": file_id,
                "platform": platform,
                "url": url,
                "at": datetime.now(VN_TZ).isoformat(),
            })
            data["records"] = recs[-800:]
        if allow_global_lock:
            dl = data["dest_locks"]
            is_inst = _kch_is_instrumental_item(stem, "", "") if "_kch_is_instrumental_item" in globals() else False
            yt_done = (dk in dl["yt_ch1"])
            fb_done = is_inst or (dk in dl["fb_koncauhe"]) or (dk in dl["fb_dadong"])
            if yt_done and fb_done:
                if ky_num and ky_num >= 1:
                    kys = set(int(x) for x in (data.get("published_kys") or []))
                    kys.add(ky_num)
                    data["published_kys"] = sorted(kys)
                stems = list(data.get("published_stems") or [])
                if dk and dk not in stems:
                    stems.append(dk)
                data["published_stems"] = stems[-500:]
        _kch_save_pub_hist(drive, fid, data)
        return data
    except Exception as e:
        log.warning("[HIST-RECORD WARN] %s", e)
        return _kch_ensure_dest_locks({})


def _kch_record_and_cleanup_published(drive, file_id, stem, platform, url):
    plat = str(platform or "").lower()
    if "youtube" in plat and "short" in plat:
        dest = "yt_shorts_ch2" if ("ch2" in plat or "giữa đại ngàn" in plat) else "yt_shorts_ch1"
    elif "youtube" in plat:
        dest = "yt_ch2" if ("ch2" in plat or "giữa đại ngàn" in plat) else "yt_ch1"
    elif "facebook" in plat:
        dest = "fb_dadong" if ("dà dờng" in str(url).lower() or "da dong" in str(url).lower()) and "kon cau he" not in str(url).lower() else "fb_koncauhe"
    else:
        dest = "yt_ch1"
    _kch_record_dest_published(drive, file_id, stem, dest, platform, url)


def _kch_load_pending_playlists(drive):
    try:
        q = f"'{_KCH_QUEUE_FOLDER_ID}' in parents and name='PENDING_PLAYLIST_SYNC.json' and trashed=false"
        fs = drive.files().list(q=q, fields="files(id)", orderBy="modifiedTime desc", pageSize=5).execute().get("files", [])
        if fs:
            fid = fs[0]["id"]
            obj = json.loads(drive.files().get_media(fileId=fid).execute().decode("utf-8"))
            if isinstance(obj, dict) and isinstance(obj.get("items"), list):
                return fid, obj["items"]
    except Exception as e:
        log.warning("[PLAYLIST-QUEUE] Khong doc duoc PENDING_PLAYLIST_SYNC.json: %s", e)
    return None, []


def _kch_save_pending_playlists(drive, fid, items: list):
    try:
        from googleapiclient.http import MediaInMemoryUpload
        payload = {"updated_at_vn": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"), "items": items[-300:]}
        media = MediaInMemoryUpload(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
        if fid:
            drive.files().update(fileId=fid, media_body=media).execute()
        else:
            drive.files().create(
                body={"name": "PENDING_PLAYLIST_SYNC.json", "parents": [_KCH_QUEUE_FOLDER_ID]},
                media_body=media,
            ).execute()
    except Exception as e:
        log.warning("[PLAYLIST-QUEUE] Khong luu duoc PENDING_PLAYLIST_SYNC.json: %s", e)


def _kch_queue_pending_playlist(drive, channel_key: str, video_id: str, stem: str, title: str, desc: str):
    if not video_id:
        return
    fid, items = _kch_load_pending_playlists(drive)
    for it in items:
        if it.get("channel") == channel_key and it.get("video_id") == video_id:
            return
    items.append({
        "channel": channel_key,
        "video_id": video_id,
        "stem": stem,
        "title": title,
        "desc": str(desc or "")[:2000],
        "queued_at_vn": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
    })
    _kch_save_pending_playlists(drive, fid, items)
    log.info("[PLAYLIST-QUEUE] Da luu video %s (%s) vao PENDING_PLAYLIST_SYNC.json de tu gan bu.", video_id, channel_key)


def _kch_drain_pending_playlists(drive, yt1, yt2, yt1_ok: bool, yt2_ok: bool, cache1: dict, cache2: dict):
    fid, items = _kch_load_pending_playlists(drive)
    if not items:
        return
    remaining = []
    changed = False
    for it in items:
        ch = it.get("channel")
        vid = it.get("video_id")
        if not vid:
            changed = True
            continue
        if ch == "yt_ch1":
            if not yt1_ok or yt1 is None:
                remaining.append(it)
                continue
            svc, cache = yt1, cache1
        elif ch == "yt_ch2":
            if not yt2_ok or yt2 is None:
                remaining.append(it)
                continue
            svc, cache = yt2, cache2
        else:
            changed = True
            continue
        try:
            pl_id, pl_title = ensure_book_playlist(svc, it.get("stem", ""), it.get("title", ""), it.get("desc", ""), cache=cache)
            if pl_id:
                add_to_playlist(svc, pl_id, vid)
                log.info("[PLAYLIST-SYNC DONE] Da gan bu %s (%s) vao Playlist: %s (%s)", vid, ch, pl_title, pl_id)
                changed = True
            else:
                remaining.append(it)
        except Exception as e:
            log.warning("[PLAYLIST-SYNC RETRY] Chua gan bu duoc %s (%s): %s", vid, ch, e)
            remaining.append(it)
    if changed:
        _kch_save_pending_playlists(drive, fid, remaining)


def _kch_fetch_recent_yt_titles(yt_svc, label: str, max_pages: int = 2) -> tuple[bool, set[str]]:
    titles: set[str] = set()
    if yt_svc is None:
        return False, titles
    try:
        ch_res = yt_svc.channels().list(part="contentDetails", mine=True).execute()
        up_pl = ((ch_res.get("items") or [{}])[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads") or "")
        if not up_pl:
            log.warning("[DEDUPE-YT FAIL-CLOSED] Khong tim thay uploads playlist tren %s.", label)
            return False, titles
        page_token = None
        for _ in range(max_pages):
            pl_res = yt_svc.playlistItems().list(part="snippet", playlistId=up_pl, maxResults=50, pageToken=page_token).execute()
            for it in pl_res.get("items", []):
                t = (it.get("snippet", {}).get("title") or "").strip()
                if t:
                    titles.add(_kch_norm_key(t))
            page_token = pl_res.get("nextPageToken")
            if not page_token:
                break
        log.info("[DEDUPE-YT OK] %s: da nap %d tieu de video gan nhat.", label, len(titles))
        return True, titles
    except Exception as err:
        log.warning("[DEDUPE-YT FAIL-CLOSED] Khoa tam upload %s vi loi API/quota khi kiem tra trung: %s", label, err)
        return False, titles
# === KCH_PUBLISHER_GUARD_V3_END ===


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
                "snippet": {"title": PLAYLIST_TITLE, "description": _kch_with_ai_disclosure(PLAYLIST_DESC), "defaultLanguage": "vi"},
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
                "description": _kch_with_ai_disclosure(desc),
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
    "Lịch sử văn hóa Kòn Cau": {
        "aliases": [
            "lich su van hoa kon cau",
            "render now",
            "rn koncauhe",
            "tan van van hoa ban dia",
            "tan van va van hoa ban dia koncauhe",
            "chuyen de van hoa than hoc kon cau",
            "chuyen de van hoa va than hoc kon cau",
            "suy niem loi chua hanh cac thanh",
            "podcast binh luan van hoa tay nguyen",
        ],
        "desc": (
            "Tuyển tập chuyên đề Lịch sử, Văn hóa, Ngôn ngữ và Đời sống tinh thần Kòn Cau — Tây Nguyên "
            "do hệ thống KONCAUHE.INFO.VN biên tập và phát hành.\n\n"
            + _KCH_CLOSING_BLESSING
            + "\n\n#LichSuVanHoaKonCau #KonCauHe #KonCauHeInfoVn #VanHoaKHo #TayNguyen"
        ),
    },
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


# [DISABLED 2027-01-02] Import-time consolidate_render_now_playlists hook removed to prevent burning 10k/day YouTube API quota before Karaoke playlist sync & video upload.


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
    # 1. Karaoke Thanh Ca -> gom 1 danh sach Karaoke Thanh Ca K'Ho
    if any(k in combined for k in (
        "karaoke", "jongro", "jong ro", "ca tung chua", "thanh ca", "tap3 bai", "tap4 bai"
    )):
        return "Karaoke Thánh Ca K'Ho"

    # 2. Tieu thuyet Dieu Cha Ong Khong The Ngo Toi
    if any(k in combined for k in ("dieu cha ong", "kien toan niem tin", "tieu thuyet")):
        return "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"

    # 3. Render Now & Chuyen De -> GOM 1 DANH SACH DUY NHAT: Lich su van hoa Kon Cau
    _stem_up = str(stem or "").strip().upper()
    if (
        _stem_up.startswith(("RN_", "RN ", "RENDER_NOW", "KONCAUHE_RN_"))
        or any(k in combined for k in (
            "render now", "lich su van hoa kon cau", "tan van", "dournes", "cassaigne",
            "van hoa", "nghien cuu", "than hoc", "chuyen de", "kiut", "k iut",
            "podcast", "binh luan", "thanh gioan", "le kinh", "suy niem", "hanh cac thanh", "giang le"
        ))
    ):
        return "Lịch sử văn hóa Kòn Cau"

    # 4. Truyen Co K'Ho - Ma - Sre (Yalyau)
    if any(k in combined for k in ("yalyau", "truyen co", "jonau yau", "huyen thoai", "huy trong")):
        return "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)"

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

    return "Lịch sử văn hóa Kòn Cau"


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
                        "snippet": {"title": pl_title, "description": _kch_with_ai_disclosure(pl_desc)},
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
                "snippet": {"title": pl_title, "description": _kch_with_ai_disclosure(pl_desc)},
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





_KCH_LIVE_PROGRESS_FILE_ID = "1wHRzr6lgzHl6MMRcErWeBanHfnAUhJqX"


def _kch_sync_mxh_progress(drive, mxh_pct: int, stage_text: str, yt_done=None, fb_done=None) -> None:
    """Real-time sync of Step 9 Social Media publishing progress into LIVE_PIPELINE_PROGRESS.json."""
    try:
        import io as _io, time as _time
        from datetime import datetime as _dt, timezone as _tz, timedelta as _td
        from googleapiclient.http import MediaIoBaseUpload as _MediaUpload
        raw = drive.files().get_media(fileId=_KCH_LIVE_PROGRESS_FILE_ID).execute()
        prog = json.loads(raw.decode("utf-8"))
        if not isinstance(prog, dict):
            return
        if not prog.get("active") or str(prog.get("status") or "").upper() != "RUNNING":
            return
        now_vn = (_dt.now(_tz.utc) + _td(hours=7)).strftime("%Y-%m-%d %H:%M:%S +07:00")
        now_ts = _time.time()
        mx_p = max(0, min(100, int(mxh_pct)))
        overall = int(round((100 + 100 + 100 + mx_p) / 4.0))
        run_id = str(os.environ.get("GITHUB_RUN_ID") or "").strip()
        prog["stage"] = stage_text
        prog["updated_at_vn"] = now_vn
        prog["gemini_percent"] = 100
        prog["drive_percent"] = 100
        prog["github_percent"] = 100
        prog["mxh_percent"] = mx_p
        prog["overall_percent"] = overall
        prog["percent"] = overall
        stages = prog.setdefault("stages", {})
        gh_st = stages.setdefault("github", {"label": "GITHUB ACTIONS"})
        gh_st["state"] = "COMPLETED"
        gh_st["percent"] = 100
        mx_st = stages.setdefault("mxh", {"label": "MXH"})
        mx_st["state"] = "COMPLETED" if mx_p >= 100 else "RUNNING"
        mx_st["percent"] = mx_p
        mx_st["detail"] = stage_text
        if yt_done is not None:
            mx_st["yt_done"] = bool(yt_done)
        if fb_done is not None:
            mx_st["fb_done"] = bool(fb_done)
        pj = prog.get("parallel_jobs")
        if isinstance(pj, dict) and run_id and run_id in pj and isinstance(pj[run_id], dict):
            pj[run_id]["stage"] = stage_text
            pj[run_id]["overall_percent"] = overall
            pj[run_id]["percent"] = overall
            pj[run_id]["github_percent"] = 100
            pj[run_id]["mxh_percent"] = mx_p
            pj[run_id]["updated_at_vn"] = now_vn
            pj[run_id]["updated_at_ts"] = now_ts
        buf = _io.BytesIO(json.dumps(prog, ensure_ascii=False, indent=2).encode("utf-8"))
        drive.files().update(
            fileId=_KCH_LIVE_PROGRESS_FILE_ID,
            media_body=_MediaUpload(buf, mimetype="application/json", resumable=False),
        ).execute()
        log.info("[LIVE-PROGRESS MXH] MXH=%d%% | Total=%d%% | %s", mx_p, overall, stage_text)
    except Exception as _exc:
        log.warning("[LIVE-PROGRESS MXH WARN] %s", _exc)


def main():
    drive_creds = load_creds("token_drive_sheets.json", "GDRIVE_TOKEN_JSON")
    yt_creds    = load_creds("token_youtube.json", "YOUTUBE_TOKEN_JSON")

    drive  = _koncauhe_wrap_drive_service(build("drive", "v3", credentials=drive_creds))
    sheets = None  # SHEETS_DISABLED
    yt     = build("youtube", "v3", credentials=yt_creds)

    yt2 = None
    _book_pl_cache_2 = {}
    _yt2_long_by_ky = {}
    _yt2_pl_by_book_ky = {}
    _yt2_pl_by_ky = {}
    try:
        _tok2_path = Path(__file__).resolve().parent / "token_youtube_2.json"
        if os.environ.get("YOUTUBE_TOKEN_2_JSON", "").strip() or _tok2_path.exists():
            yt2_creds = load_creds("token_youtube_2.json", "YOUTUBE_TOKEN_2_JSON")
            yt2 = build("youtube", "v3", credentials=yt2_creds)
            log.info("KẾT NỐI YOUTUBE KÊNH 2 [Giữa Đại Ngàn @koncauhechannel]: OK")
        else:
            log.warning("Chưa có YOUTUBE_TOKEN_2_JSON / token_youtube_2.json — bỏ qua kênh 2.")
    except Exception as _yt2_err:
        log.warning("Không nạp được YouTube Kênh 2 (tiếp tục Kênh 1): %s", _yt2_err)

    pub_flags = load_publish_flags(drive)
    log.info(
        "Cấu hình xuất bản: YouTube 16:9=%s | YouTube Shorts 9:16=%s | FB IDs=%s",
        pub_flags["yt_long"],
        pub_flags["yt_shorts"],
        sorted(pub_flags["fb_ids"]) if pub_flags["fb_ids"] is not None else "ALL",
    )
    globals()["_KCH_ACTIVE_DRIVE"] = drive
    done_ids = get_published_ids(sheets)
    _, _hist_obj = _kch_load_pub_hist(drive)
    log.info(
        "[DEST-LOCK V3] yt_ch1=%d | yt_ch2=%d | fb_kch=%d | fb_dd=%d",
        len(_hist_obj["dest_locks"]["yt_ch1"]),
        len(_hist_obj["dest_locks"]["yt_ch2"]),
        len(_hist_obj["dest_locks"]["fb_koncauhe"]),
        len(_hist_obj["dest_locks"]["fb_dadong"]),
    )
    done_shorts_ids, done_shorts_kys, yt_long_by_ky, shorts_today = get_shorts_tracking(sheets)
    yt_files    = list_folder(drive, FOLDER_YT_16X9)
    fb_files    = list_folder(drive, FOLDER_FB_9X16)
    if yt_files or fb_files:
        _kch_sync_mxh_progress(drive, 25, "Đang xuất bản YouTube 16:9 & kiểm tra hàng đợi MXH...")
    thumb_files = list_folder(drive, FOLDER_THUMBS)
    post_files  = list_folder(drive, FOLDER_POSTS)

    _book_pl_cache = {}
    _yt_pl_by_book_ky = {}
    _yt_pl_by_ky = {}

    _yt1_api_ok, _yt1_recent_titles = _kch_fetch_recent_yt_titles(yt, "YouTube Kênh 1 [Truyện cổ]") if (pub_flags["yt_long"] or pub_flags["yt_shorts"]) else (False, set())
    _yt2_api_ok, _yt2_recent_titles = _kch_fetch_recent_yt_titles(yt2, "YouTube Kênh 2 [Giữa Đại Ngàn]") if (yt2 is not None and (pub_flags["yt_long"] or pub_flags["yt_shorts"])) else (False, set())

    if _yt1_api_ok or _yt2_api_ok:
        _kch_drain_pending_playlists(drive, yt, yt2, _yt1_api_ok, _yt2_api_ok, _book_pl_cache, _book_pl_cache_2)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)

        # 1. YOUTUBE 16:9 (Độc lập từng kênh, Fail-Closed khi lỗi quota/API)
        _max_yt_16x9_per_run = int(os.getenv("MAX_YT_16X9_PER_RUN", "4"))
        _yt_16x9_uploaded_this_run = 0
        if pub_flags["yt_long"] and (_yt1_api_ok or _yt2_api_ok):
            for vf in yt_files:
                if _yt_16x9_uploaded_this_run >= _max_yt_16x9_per_run:
                    log.info("[QUOTA-PACING] Đạt giới hạn %d video YouTube 16:9/lượt, giữ lại các video còn lại cho lượt kế tiếp.", _max_yt_16x9_per_run)
                    break
                _vname = str(vf.get("name", ""))
                if _kch_is_blocked_media(_vname):
                    log.info("[GUARD-SKIP] Bo qua tep khong hop le / da thu hoi: %s", _vname)
                    continue
                if vf["id"] in done_ids:
                    continue

                stem = Path(vf["name"]).stem
                _, _hist_obj = _kch_load_pub_hist(drive)
                post_meta = match_asset(post_files, stem)
                title, desc, tags = parse_post(read_post_text(drive, post_meta), stem) if post_meta else (stem[:95], stem, ["KonCauHe"])
                _is_kar_yt = "karaoke" in f"{title} {vf.get('name', '')}".lower()
                title = enforce_immutable_title(title, is_karaoke=_is_kar_yt, is_short=False, filename_hint=vf.get("name", ""))
                desc = enforce_immutable_description_7part(desc, title=title, is_karaoke=_is_kar_yt)
                norm_title = _kch_norm_key(title)
                _stem_key = "_stem:" + _kch_stem_base(stem)

                yt1_done = _kch_is_dest_locked(_hist_obj, "yt_ch1", stem) or (_stem_key in yt_long_by_ky)
                if not yt1_done and _yt1_api_ok and norm_title in _yt1_recent_titles:
                    log.info("[DEDUPE-YT CH1] Đã có trên Kênh 1, ghi khóa không đăng lại: %s", title)
                    _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_ch1", "YouTube 16:9", "DUPLICATE_SKIPPED")
                    yt1_done = True

                yt2_enabled = (yt2 is not None)
                yt2_done = (not yt2_enabled) or _kch_is_dest_locked(_hist_obj, "yt_ch2", stem)
                if yt2_enabled and not yt2_done and _yt2_api_ok and norm_title in _yt2_recent_titles:
                    log.info("[DEDUPE-YT CH2] Đã có trên Kênh 2, ghi khóa không đăng lại: %s", title)
                    _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_ch2", "YouTube 16:9 [Giữa Đại Ngàn]", "DUPLICATE_SKIPPED")
                    yt2_done = True

                need_yt1 = _yt1_api_ok and (not yt1_done)
                need_yt2 = yt2_enabled and _yt2_api_ok and (not yt2_done)

                if not need_yt1 and not need_yt2:
                    if yt1_done and yt2_done:
                        _kch_trash_drive_media(drive, vf["id"], stem, reason="both_yt_done")
                        done_ids.add(vf["id"])
                    continue

                local_mp4 = tmp_dir / vf["name"]
                log.info("Đang tải YouTube 16:9 từ Drive: %s (CH1=%s, CH2=%s)", vf["name"], need_yt1, need_yt2)
                download_file(drive, vf["id"], local_mp4)
                thumb_meta = match_asset(thumb_files, stem)

                if need_yt1:
                    try:
                        req = yt.videos().insert(
                            part="snippet,status",
                            body={
                                "snippet": {"title": title, "description": _kch_with_ai_disclosure(desc), "tags": tags, "categoryId": "22", "defaultLanguage": "vi"},
                                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                            },
                            media_body=MediaFileUpload(str(local_mp4), chunksize=8 * 1024 * 1024, resumable=True),
                        )
                        resp = None
                        while resp is None:
                            _, resp = req.next_chunk()
                        vid = resp["id"]
                        yt_url = f"https://youtu.be/{vid}"
                        _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_ch1", "YouTube 16:9", yt_url)
                        yt1_done = True
                        _ky_cur = extract_ky(stem)
                        if _ky_cur:
                            yt_long_by_ky[_ky_cur] = yt_url
                        yt_long_by_ky[_stem_key] = yt_url
                        _yt1_recent_titles.add(norm_title)
                        log.info("ĐÃ ĐĂNG YOUTUBE [Truyện cổ]: %s -> %s", title, yt_url)
                        if thumb_meta:
                            try:
                                set_thumbnail_jpeg(yt, drive, vid, thumb_meta, tmp_dir)
                            except Exception as _t1e:
                                log.warning("Thumbnail kênh 1 tạm lỗi: %s", _t1e)
                        try:
                            _book_pl_id, _book_pl_title = ensure_book_playlist(yt, stem, title, desc, cache=_book_pl_cache)
                            if _book_pl_id:
                                add_to_playlist(yt, _book_pl_id, vid)
                                log.info("Đã gắn video %s vào Playlist [Truyện cổ]: %s (%s)", vid, _book_pl_title, _book_pl_id)
                                _book_k = _kch_norm_key(_kch_extract_book_name(stem, title, desc))
                                if _ky_cur:
                                    _yt_pl_by_book_ky[(_book_k, _ky_cur)] = _book_pl_id
                                    _yt_pl_by_ky[_ky_cur] = _book_pl_id
                            else:
                                _kch_queue_pending_playlist(drive, "yt_ch1", vid, stem, title, desc)
                        except Exception as _rt_err:
                            log.warning("Playlist kênh 1 tạm lỗi -> đưa vào hàng đợi gắn bù: %s", _rt_err)
                            _kch_queue_pending_playlist(drive, "yt_ch1", vid, stem, title, desc)
                    except Exception as e:
                        log.warning("Lỗi đăng YouTube Kênh 1 (%s): %s", vf["name"], e)
                        if "quotaExceeded" in str(e) or "uploadLimitExceeded" in str(e):
                            _yt1_api_ok = False
                            log.warning("[QUOTA-LOCK CH1] Dừng upload Kênh 1 trong lượt này (tiếp tục Kênh 2/Facebook).")

                if need_yt2 and _yt2_api_ok:
                    try:
                        req2 = yt2.videos().insert(
                            part="snippet,status",
                            body={
                                "snippet": {"title": title, "description": _kch_with_ai_disclosure(desc), "tags": tags, "categoryId": "22", "defaultLanguage": "vi"},
                                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
                            },
                            media_body=MediaFileUpload(str(local_mp4), chunksize=8 * 1024 * 1024, resumable=True),
                        )
                        resp2 = None
                        while resp2 is None:
                            _, resp2 = req2.next_chunk()
                        vid2 = resp2["id"]
                        yt2_url = f"https://youtu.be/{vid2}"
                        _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_ch2", "YouTube 16:9 [Giữa Đại Ngàn]", yt2_url)
                        yt2_done = True
                        _yt2_recent_titles.add(norm_title)
                        log.info("ĐÃ ĐĂNG YOUTUBE [Giữa Đại Ngàn]: %s -> %s", title, yt2_url)
                        if thumb_meta:
                            try:
                                set_thumbnail_jpeg(yt2, drive, vid2, thumb_meta, tmp_dir)
                            except Exception as _t2e:
                                log.warning("Thumbnail kênh 2 tạm lỗi: %s", _t2e)
                        try:
                            import time as _time_yt2
                            _pl2_id, _pl2_title = ensure_book_playlist(yt2, stem, title, desc, cache=_book_pl_cache_2)
                            if _pl2_id:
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
                                _yt2_long_by_ky[_stem_key] = yt2_url
                            else:
                                _kch_queue_pending_playlist(drive, "yt_ch2", vid2, stem, title, desc)
                        except Exception as _pl2_err:
                            log.warning("Playlist kênh 2 tạm lỗi -> đưa vào hàng đợi gắn bù: %s", _pl2_err)
                            _kch_queue_pending_playlist(drive, "yt_ch2", vid2, stem, title, desc)
                    except Exception as _yt2_up_err:
                        log.error("Lỗi đăng YouTube 16:9 [Giữa Đại Ngàn] (%s): %s", vf["name"], _yt2_up_err)
                        if "quotaExceeded" in str(_yt2_up_err) or "uploadLimitExceeded" in str(_yt2_up_err):
                            _yt2_api_ok = False
                            log.warning("[QUOTA-LOCK CH2] Dừng upload Kênh 2 trong lượt này.")

                if yt1_done and yt2_done:
                    _yt_16x9_uploaded_this_run += 1
                    _kch_trash_drive_media(drive, vf["id"], stem, reason="all_yt_channels_done")
                    done_ids.add(vf["id"])
                    try:
                        update_schedule(sheets, stem, yt_done=True)
                    except Exception:
                        pass
                else:
                    log.info("[KEEP DRIVE 16x9] Giữ lại %s trên Drive vì còn kênh YouTube chưa đăng xong (CH1=%s, CH2=%s).", vf["name"], yt1_done, yt2_done)

        # 2. FACEBOOK 9:16 (Độc lập từng Fanpage, không bị YouTube chặn và không chặn YouTube)
        if fb_files:
            _kch_sync_mxh_progress(drive, 60, "Đang xuất bản Facebook 9:16 (Kon Cau He & DÀ DỜNG)...")
        for vf in fb_files:
            _vname = str(vf.get("name", ""))
            if _kch_is_blocked_media(_vname):
                log.info("[GUARD-SKIP] Bo qua tep khong hop le / da thu hoi: %s", _vname)
                continue
            if vf["id"] in done_ids:
                continue
            stem = Path(vf["name"]).stem
            _, _hist_obj = _kch_load_pub_hist(drive)

            pending_pages = []
            for pname, pid, tok in FB_PAGES:
                if pub_flags["fb_ids"] is not None and pid not in pub_flags["fb_ids"]:
                    continue
                if not tok:
                    log.warning("Thiếu token trang Facebook %s", pname)
                    continue
                fb_dest = "fb_koncauhe" if pid == _FB_PID_1 else "fb_dadong"
                if _kch_is_dest_locked(_hist_obj, fb_dest, stem):
                    log.info("[DEST-LOCK SKIP] Đã đăng Facebook [%s]: %s", pname, _vname)
                    continue
                pending_pages.append((pname, pid, tok, fb_dest))

            if not pending_pages:
                if not pub_flags["yt_shorts"]:
                    _kch_trash_drive_media(drive, vf["id"], stem, reason="all_fb_pages_done")
                continue

            post_meta = match_asset(post_files, stem)
            title, desc, _ = parse_post(read_post_text(drive, post_meta), stem) if post_meta else (stem[:95], stem, [])
            title, caption = _kch_build_clean_post(title, desc, platform="facebook")
            _is_kar_fb = "karaoke" in f"{title} {vf.get('name', '')}".lower()
            title = enforce_immutable_title(title, is_karaoke=_is_kar_fb, is_short=False, filename_hint=vf.get("name", ""))
            caption = enforce_immutable_description_7part(caption, title=title, is_karaoke=_is_kar_fb)
            local_mp4 = tmp_dir / vf["name"]
            log.info("Đang tải Facebook 9:16 từ Drive: %s", vf["name"])
            download_file(drive, vf["id"], local_mp4)

            all_fb_ok = True
            for pname, pid, tok, fb_dest in pending_pages:
                try:
                    url = upload_facebook(pname, pid, tok, local_mp4, title, caption)
                    log.info("ĐÃ ĐĂNG FACEBOOK [%s]: %s", pname, url)
                    _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, fb_dest, f"Facebook 9:16 [{pname}]", f"{pname}: {url}")
                except Exception as _fbe:
                    all_fb_ok = False
                    log.error("Lỗi đăng Facebook [%s] (%s): %s", pname, vf["name"], _fbe)

            if all_fb_ok:
                _KCH_DEFERRED_TRASH_9X16.append((vf["id"], stem))
                _kch_sync_mxh_progress(drive, 90, f"Đã xuất bản Facebook 9:16 ({stem}) · Đang hoàn tất đồng bộ...", fb_done=True)
                update_schedule(sheets, stem, fb_done=True)

        # 3. YOUTUBE SHORTS 9:16 (Fail-Closed từng kênh)
        if pub_flags["yt_shorts"] and (_yt1_api_ok or _yt2_api_ok):
            if shorts_today >= MAX_SHORTS_PER_DAY:
                log.info("YouTube Shorts đã đạt giới hạn an toàn trong ngày (%d/%d), hẹn lượt ngày mai.", shorts_today, MAX_SHORTS_PER_DAY)
            else:
                seen_book_kys = set()
                candidates = []
                for vf in fb_files:
                    _vname = str(vf.get("name", ""))
                    if _kch_is_blocked_media(_vname):
                        continue
                    if vf["id"] in done_shorts_ids:
                        continue
                    stem = Path(vf["name"]).stem
                    if _kch_is_dest_locked(_hist_obj, "yt_shorts_ch1", stem) and (yt2 is None or _kch_is_dest_locked(_hist_obj, "yt_shorts_ch2", stem)):
                        continue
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
                    short_title = re.sub(r"^(?:TITLE|TIÊU\s*ĐỀ)\s*:\s*", "", str(base_title or "").replace("\ufeff", ""), flags=re.I).strip()
                    if not re.match(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]", short_title):
                        short_title = f"🎧🔥 {short_title}"
                    if "#shorts" not in short_title.lower():
                        short_title = f"{short_title[:88].rstrip()} #Shorts"
                    short_title = short_title[:100]

                    need_s1 = _yt1_api_ok and (not _kch_is_dest_locked(_hist_obj, "yt_shorts_ch1", stem)) and (_kch_norm_key(short_title) not in _yt1_recent_titles)
                    need_s2 = (yt2 is not None) and _yt2_api_ok and (not _kch_is_dest_locked(_hist_obj, "yt_shorts_ch2", stem)) and (_kch_norm_key(short_title) not in _yt2_recent_titles)
                    if not need_s1 and not need_s2:
                        continue

                    book_pl_id = ""
                    if _yt1_api_ok:
                        try:
                            book_pl_id, _ = ensure_book_playlist(yt, stem, base_title, base_desc, cache=_book_pl_cache)
                        except Exception:
                            pass
                    full_yt_url = (yt_long_by_ky.get(ky, "") if ky else "") or yt_long_by_ky.get("_stem:" + _kch_stem_base(stem), "")
                    full_vid = _kch_extract_yt_vid(full_yt_url)
                    playlist_url = f"https://www.youtube.com/playlist?list={book_pl_id}" if book_pl_id else ""
                    full_in_list_url = f"https://youtu.be/{full_vid}?list={book_pl_id}" if (full_vid and book_pl_id) else ""
                    short_title, short_desc = _kch_build_clean_post(short_title, base_desc, platform="youtube_shorts", full_yt_url=(full_in_list_url or full_yt_url), playlist_url=playlist_url)
                    if "#shorts" not in short_desc.lower():
                        short_desc += "\n\n#Shorts #YouTubeShorts #KonCauHe #VanHoaTayNguyen #KHo #DiSanVanHoa #AudioStory"
                    short_tags = list(dict.fromkeys(["Shorts", "YouTubeShorts", "KonCauHe", "VanHoaTayNguyen", "KHo"] + tags))[:25]

                    local_src = tmp_dir / f"src_{vf['name']}"
                    local_short = tmp_dir / f"short_{vf['name']}"
                    try:
                        _fb_cached = tmp_dir / vf["name"]
                        if _fb_cached.exists() and _fb_cached.stat().st_size > 10000:
                            import shutil as _shutil_short
                            _shutil_short.copy2(_fb_cached, local_src)
                        else:
                            download_file(drive, vf["id"], local_src)
                        make_shorts_clip(local_src, local_short)
                        if need_s1:
                            _is_kar_s1 = "karaoke" in f"{short_title} {vf.get('name', '')}".lower()
                            st1 = enforce_immutable_title(short_title, is_karaoke=_is_kar_s1, is_short=True, filename_hint=vf.get("name", ""))
                            sd1 = enforce_immutable_description_7part(short_desc, title=st1, is_karaoke=_is_kar_s1)
                            req = yt.videos().insert(
                                part="snippet,status",
                                body={"snippet": {"title": st1, "description": _kch_with_ai_disclosure(sd1), "tags": short_tags, "categoryId": "22", "defaultLanguage": "vi"}, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}},
                                media_body=MediaFileUpload(str(local_short), chunksize=8 * 1024 * 1024, resumable=True),
                            )
                            resp = None
                            while resp is None:
                                _, resp = req.next_chunk()
                            svid = resp["id"]
                            short_url = f"https://www.youtube.com/shorts/{svid}"
                            _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_shorts_ch1", "YouTube Shorts 9:16", short_url, allow_global_lock=False)
                            _yt1_recent_titles.add(_kch_norm_key(st1))
                            log.info("ĐÃ ĐĂNG YOUTUBE SHORTS [Truyện cổ]: %s -> %s", st1, short_url)
                            _kch_post_shorts_comment(yt, svid, full_in_list_url or full_yt_url, title=st1, channel_name="Kon Cau He")
                        if need_s2 and _yt2_api_ok:
                            _is_kar_s2 = "karaoke" in f"{short_title} {vf.get('name', '')}".lower()
                            st2 = enforce_immutable_title(short_title, is_karaoke=_is_kar_s2, is_short=True, filename_hint=vf.get("name", ""))
                            sd2 = enforce_immutable_description_7part(short_desc, title=st2, is_karaoke=_is_kar_s2)
                            req2s = yt2.videos().insert(
                                part="snippet,status",
                                body={"snippet": {"title": st2, "description": _kch_with_ai_disclosure(sd2), "tags": short_tags, "categoryId": "22", "defaultLanguage": "vi"}, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}},
                                media_body=MediaFileUpload(str(local_short), chunksize=8 * 1024 * 1024, resumable=True),
                            )
                            resp2s = None
                            while resp2s is None:
                                _, resp2s = req2s.next_chunk()
                            svid2 = resp2s["id"]
                            short_url2 = f"https://www.youtube.com/shorts/{svid2}"
                            _hist_obj = _kch_record_dest_published(drive, vf["id"], stem, "yt_shorts_ch2", "YouTube Shorts 9:16 [Giữa Đại Ngàn]", short_url2, allow_global_lock=False)
                            _yt2_recent_titles.add(_kch_norm_key(st2))
                            log.info("ĐÃ ĐĂNG YOUTUBE SHORTS [Giữa Đại Ngàn]: %s -> %s", st2, short_url2)
                        uploaded_shorts += 1
                    except Exception as _se:
                        if "quotaExceeded" in str(_se) or "uploadLimitExceeded" in str(_se):
                            _yt1_api_ok = False
                            _yt2_api_ok = False
                            log.warning("YouTube Shorts chạm hạn mức ngày — tạm dừng và giữ nguyên tệp 9:16 trên Drive.")
                            break
                        log.error("Lỗi đăng YouTube Shorts (%s): %s", vf["name"], _se)
                    finally:
                        for _p in (local_src, local_short):
                            if _p.exists():
                                _p.unlink(missing_ok=True)

    _, _hist_final_9x16 = _kch_load_pub_hist(drive)
    for _def_fid, _def_stem in list(_KCH_DEFERRED_TRASH_9X16):
        _shorts_pending = bool(pub_flags.get("yt_shorts")) and (
            not _kch_is_dest_locked(_hist_final_9x16, "yt_shorts_ch1", _def_stem)
            or not _kch_is_dest_locked(_hist_final_9x16, "yt_shorts_ch2", _def_stem)
        )
        if _shorts_pending and (not _yt1_api_ok or not _yt2_api_ok or shorts_today >= MAX_SHORTS_PER_DAY):
            log.info("[KEEP DRIVE 9x16] Giữ lại %s trên Drive vì YouTube Shorts đang tạm dừng do quota/hạn mức ngày.", _def_stem)
            continue
        _kch_trash_drive_media(drive, _def_fid, _def_stem, reason="fb_9x16_done")
    _KCH_DEFERRED_TRASH_9X16.clear()
    _kch_sync_mxh_progress(drive, 95, "Đã hoàn tất đẩy MXH · Đang khóa hàng đợi & chốt 100%...")
    log.info("HOÀN TẤT ĐỒNG BỘ GITHUB ACTIONS -> YOUTUBE & FACEBOOK (V3 PER-DEST GUARD).")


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

# >>> KONCAUHE_PLAYLIST_STRICT_LOCK_V2_START >>>
# [DISABLED 2027-01-02] Import-time audit_cleanup_karaoke_playlists hook removed after one-time pre-2027-01-02 cleanup completed.

_KCH_STRICT_PLAYLIST_IDS = {
    "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)": ["PLZ7KsLwdktwE", "PLSJ3IQ5G5dPM"],
    "Hòa Tấu Nhạc Cụ Tây Nguyên": ["PLWHyb11x5dLY", "PLX2g0jAyvt8o"],
    "Karaoke Thánh Ca K'Ho — KONCAUHE": [],
    "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)": ["PLDwgD34rK1vE", "PLMgmkVZriCdM"],
    "Suy Niệm Lời Chúa & Hạnh Các Thánh": ["PLMmM7hOLIQOc", "PLX2fKZT1u9cE"],
    "Chuyên Đề Văn Hóa & Thần Học Kòn Cau": ["PLHNmAEQKrzdI", "PLWDQqJXSx-m8"],
    "Podcast & Bình Luận Văn Hóa Tây Nguyên": ["PLHw0UKeftsbw"],
}

_KCH_STRICT_PLAYLIST_ALIASES = {
    "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)": [
        "dieu cha ong khong the ngo toi phan i kien toan niem tin",
        "dieu cha ong khong the ngo toi",
        "tieu thuyet dieu cha ong khong the ngo toi",
    ],
    "Hòa Tấu Nhạc Cụ Tây Nguyên": [
        "hoa tau nhac cu tay nguyen",
        "hoa tau nhac cu tay nguyen khong loi koncauhe",
        "hoa tau nhac cu tay nguyen khong loi",
    ],
    "Karaoke Thánh Ca K'Ho — KONCAUHE": [
        "karaoke thanh ca k ho koncauhe",
        "karaoke thanh ca k ho",
        "karaoke thanh ca kho",
    ],
    "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)": [
        "truyen co k ho ma sre jonau yau k ho",
        "truyen co k ho",
        "jonau yau k ho",
    ],
    "Suy Niệm Lời Chúa & Hạnh Các Thánh": [
        "suy niem loi chua hanh cac thanh",
        "suy niem loi chua va hanh cac thanh",
    ],
    "Chuyên Đề Văn Hóa & Thần Học Kòn Cau": [
        "chuyen de van hoa than hoc kon cau",
        "chuyen de van hoa va than hoc kon cau",
    ],
    "Podcast & Bình Luận Văn Hóa Tây Nguyên": [
        "podcast binh luan van hoa tay nguyen",
        "podcast va binh luan van hoa tay nguyen",
    ],
}

def _kch_strict_route_playlist_title(stem: str, title: str = "", desc: str = "") -> str:
    raw = f"{stem} {title} {desc}"
    nk = _kch_norm_key(raw)
    nk_st = _kch_norm_key(f"{stem} {title}")
    if _kch_is_instrumental_item(stem, title, desc):
        return "Hòa Tấu Nhạc Cụ Tây Nguyên"
    if any(k in nk_st for k in ("karaoke", "jongro", "jong ro", "thanh ca", "tone goc", "tone nam", "tone nu", "song ca", "ai la anh em toi", "ai muon theo ta", "tap3 bai", "tap4 bai")):
        return "Karaoke Thánh Ca K'Ho — KONCAUHE"
    if any(k in nk_st for k in ("yalyau", "truyen co", "jonau yau", "huyen thoai", "dournes", "huy trong")):
        return "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)"
    if any(k in nk_st for k in ("suy niem", "hanh cac thanh", "thanh gioan", "cassaigne", "le kinh", "giang le", "giam muc")):
        return "Suy Niệm Lời Chúa & Hạnh Các Thánh"
    if any(k in nk_st for k in ("podcast", "binh luan")):
        return "Podcast & Bình Luận Văn Hóa Tây Nguyên"
    if any(k in nk for k in ("dieu cha ong", "kien toan niem tin", "tieu thuyet", "book01", "book 01", "k kong", "dam bo", "audiostory", "ke chuyen am thanh")) or re.search(r"\bky\s*\d+\b", nk_st) or re.search(r"\bky\d+\b", nk_st):
        if not any(k in nk_st for k in ("phan ii", "book02", "book 02")):
            return "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)"
    return "Chuyên Đề Văn Hóa & Thần Học Kòn Cau"

if "_kch_extract_book_name" in globals() and "_orig_extract_book_strict_v2" not in globals():
    _orig_extract_book_strict_v2 = _kch_extract_book_name
    def _kch_extract_book_name(stem: str, title: str = "", desc: str = "") -> str:
        return _kch_strict_route_playlist_title(stem, title, desc)

if "ensure_book_playlist" in globals() and "_orig_ensure_book_playlist_strict_v2" not in globals():
    _orig_ensure_book_playlist_strict_v2 = ensure_book_playlist
    def ensure_book_playlist(yt, stem: str, title: str = "", desc: str = "", cache: dict | None = None) -> tuple[str, str]:
        pl_title = _kch_strict_route_playlist_title(stem, title, desc)
        all_pls = []
        page_token = None
        for _ in range(10):
            resp = yt.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50, pageToken=page_token).execute()
            all_pls.extend(resp.get("items", []))
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        known_ids = set(_KCH_STRICT_PLAYLIST_IDS.get(pl_title, []))
        for it in all_pls:
            if it.get("id") in known_ids:
                return it["id"], (it.get("snippet", {}).get("title") or pl_title)
        aliases = set(_KCH_STRICT_PLAYLIST_ALIASES.get(pl_title, [])) | {_kch_norm_key(pl_title)}
        best = None
        best_cnt = -1
        for it in all_pls:
            t = it.get("snippet", {}).get("title", "")
            nt = _kch_norm_key(t)
            cnt = int((it.get("contentDetails") or {}).get("itemCount", 0) or 0)
            if nt in aliases or any(a and (a in nt or nt in a) for a in aliases if len(a) >= 12):
                if cnt > best_cnt:
                    best = (it["id"], t)
                    best_cnt = cnt
        if best:
            return best
        return _orig_ensure_book_playlist_strict_v2(yt, stem, title, desc, cache=cache)

def _kch_fix_ky33_playlist_placement() -> None:
    """Move Ky 33 out of accidental KONCAUHE playlist into canonical Book 1 playlist on both channels."""
    targets = [
        ("token_youtube.json", "YOUTUBE_TOKEN_JSON", "_lsfdcFh9iQ", "PLZ7KsLwdktwE", "PLJR4HlnvaEOA"),
        ("token_youtube_ch2.json", "YOUTUBE_TOKEN_2_JSON", "-gs3-Q1WwVI", "PLSJ3IQ5G5dPM", "PLXv2tEYDwUZs"),
    ]
    for tok_file, env_key, vid, right_pl, wrong_pl in targets:
        try:
            if not os.getenv(env_key) and not os.path.exists(tok_file):
                continue
            creds = load_creds(tok_file, env_key)
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            add_to_playlist(yt, right_pl, vid)
            log.info("[PLAYLIST-FIX] Đã gắn %s vào danh sách chuẩn %s", vid, right_pl)
            items = yt.playlistItems().list(part="id,snippet", playlistId=wrong_pl, videoId=vid, maxResults=10).execute().get("items", [])
            for it in items:
                yt.playlistItems().delete(id=it["id"]).execute()
                log.info("[PLAYLIST-FIX] Đã gỡ %s khỏi danh sách sai %s", vid, wrong_pl)
        except Exception as _pe:
            log.warning("[PLAYLIST-FIX] Bỏ qua %s (%s): %s", vid, env_key, _pe)
# <<< KONCAUHE_PLAYLIST_STRICT_LOCK_V2_END <<<



def _kch_recovery_v2_pre_publish_gate() -> None:
    """Hard pre-publish gate: block ALL social publishing if EMERGENCY_STOP or SSOT lock is active."""
    if os.getenv("KCH_AUTO_PUBLISH", "1").strip().lower() in ("0", "false", "no", "off"):
        if os.getenv("KCH_RECOVERY_V2_ENFORCE_LOCK", "1").strip() == "1":
            raise SystemExit("[PRE_PUBLISH_GATE_BLOCKED] KCH_AUTO_PUBLISH=false (cấm đăng MXH theo Recovery V2).")
    try:
        if not os.getenv("GOOGLE_DRIVE_TOKEN_JSON") and os.getenv("GDRIVE_TOKEN_JSON"):
            os.environ["GOOGLE_DRIVE_TOKEN_JSON"] = os.environ["GDRIVE_TOKEN_JSON"]
        creds = load_creds("token_drive_sheets.json", "GOOGLE_DRIVE_TOKEN_JSON")
        drv = build("drive", "v3", credentials=creds, cache_discovery=False)
        q_stop = f"'{_KCH_QUEUE_FOLDER_ID}' in parents and name='EMERGENCY_STOP_ALL_RENDER_AND_PUBLISH.json' and trashed=false"
        if drv.files().list(q=q_stop, fields="files(id)", pageSize=1).execute().get("files"):
            raise SystemExit("[PRE_PUBLISH_GATE_BLOCKED] Phát hiện EMERGENCY_STOP_ALL_RENDER_AND_PUBLISH.json trên Drive. DỪNG ĐĂNG MXH.")
        q_ssot = f"'{_KCH_QUEUE_FOLDER_ID}' in parents and name='KONCAUHE_PIPELINE_SSOT.json' and trashed=false"
        hits = drv.files().list(q=q_ssot, fields="files(id)", pageSize=1).execute().get("files", [])
        if hits:
            raw_ssot = json.loads(drv.files().get_media(fileId=hits[0]["id"]).execute().decode("utf-8"))
            if (raw_ssot.get("recovery_v2_lock") or {}).get("auto_publish_allowed") is False:
                raise SystemExit("[PRE_PUBLISH_GATE_BLOCKED] KONCAUHE_PIPELINE_SSOT.json đang khóa auto_publish_allowed=false. DỪNG ĐĂNG MXH.")
    except SystemExit:
        raise
    except Exception as _ge:
        raise SystemExit(f"[PRE_PUBLISH_GATE_BLOCKED] Không xác minh được khóa an toàn trước khi đăng: {_ge}")

if __name__ == "__main__":
    _kch_recovery_v2_pre_publish_gate()
    # [DISABLED 2027-01-02] One-time Ky 33 playlist fix completed; removed to save YouTube API quota every 15m.
    main()
