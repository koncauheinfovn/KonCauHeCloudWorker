#!/usr/bin/env python3
"""KONCAUHE Cloud Auto Book OCR v4 (Ultra-Fast: VNI->Unicode <1s + Google Drive Native Vision OCR ~15s + Gemini TOC)."""
import argparse
import socket
socket.setdefaulttimeout(180)
import base64
import json
import os
import re
import tempfile
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import fitz
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

SYNC_FOLDER_NAME = "KONCAUHE_WEBAPP_CLOUD_SYNC"
INBOX_FOLDER_NAME = "KONCAUHE_BOOKS_INBOX"
GEMINI_MODEL = os.environ.get("KONCAUHE_GEMINI_VISION_MODEL", "gemini-2.5-flash")

PRIORITY_KEYWORDS = (
    "truyen co ko ho", "truyện cổ k'ho", "truyen co koho",
    "dieu cha ong", "điều cha ông", "mien ryong to", "miền ryông tô",
)

VNI_MAP_2 = [
    ("aá", "ấ"), ("aà", "ầ"), ("aå", "ẩ"), ("aã", "ẫ"), ("aä", "ậ"), ("aâ", "â"),
    ("aé", "ắ"), ("aè", "ằ"), ("aú", "ẳ"), ("aü", "ẵ"), ("aë", "ặ"), ("aê", "ă"),
    ("aù", "á"), ("aø", "à"), ("aû", "ả"), ("aõ", "ã"), ("aï", "ạ"),
    ("eá", "ế"), ("eà", "ề"), ("eå", "ể"), ("eã", "ễ"), ("eä", "ệ"), ("eâ", "ê"),
    ("eù", "é"), ("eø", "è"), ("eû", "ẻ"), ("eõ", "ẽ"), ("eï", "ẹ"),
    ("oá", "ố"), ("oà", "ồ"), ("oå", "ổ"), ("oã", "ỗ"), ("oä", "ộ"), ("oâ", "ô"),
    ("ôù", "ớ"), ("ôø", "ờ"), ("ôû", "ở"), ("ôõ", "ỡ"), ("ôï", "ợ"),
    ("où", "ó"), ("oø", "ò"), ("oû", "ỏ"), ("oõ", "õ"), ("oï", "ọ"),
    ("öù", "ứ"), ("öø", "ừ"), ("öû", "ử"), ("öõ", "ữ"), ("öï", "ự"),
    ("uù", "ú"), ("uø", "ù"), ("uû", "ủ"), ("uõ", "ũ"), ("uï", "ụ"),
    ("yù", "ý"), ("yø", "ỳ"), ("yû", "ỷ"), ("yõ", "ỹ"),
    ("AÁ", "Ấ"), ("AÀ", "Ầ"), ("AÅ", "Ẩ"), ("AÃ", "Ẫ"), ("AÄ", "Ậ"), ("AÂ", "Â"),
    ("AÉ", "Ắ"), ("AÈ", "Ằ"), ("AÚ", "Ẳ"), ("AÜ", "Ẵ"), ("AË", "Ặ"), ("AÊ", "Ă"),
    ("AÙ", "Á"), ("AØ", "À"), ("AÛ", "Ả"), ("AÕ", "Ã"), ("AÏ", "Ạ"),
    ("EÁ", "Ế"), ("EÀ", "Ề"), ("EÅ", "Ể"), ("EÃ", "Ễ"), ("EÄ", "Ệ"), ("EÂ", "Ê"),
    ("EÙ", "É"), ("EØ", "È"), ("EÛ", "Ẻ"), ("EÕ", "Ẽ"), ("EÏ", "Ẹ"),
    ("OÁ", "Ố"), ("OÀ", "Ồ"), ("OÅ", "Ổ"), ("OÃ", "Ỗ"), ("OÄ", "Ộ"), ("OÂ", "Ô"),
    ("ÔÙ", "Ớ"), ("ÔØ", "Ờ"), ("ÔÛ", "Ở"), ("ÔÕ", "Ỡ"), ("ÔÏ", "Ợ"),
    ("OÙ", "Ó"), ("OØ", "Ò"), ("OÛ", "Ỏ"), ("OÕ", "Õ"), ("OÏ", "Ọ"),
    ("ÖÙ", "Ứ"), ("ÖØ", "Ừ"), ("ÖÛ", "Ử"), ("ÖÕ", "Ữ"), ("ÖÏ", "Ự"),
    ("UÙ", "Ú"), ("UØ", "Ù"), ("UÛ", "Ủ"), ("UÕ", "Ũ"), ("UÏ", "Ụ"),
    ("YÙ", "Ý"), ("YØ", "Ỳ"), ("YÛ", "Ỷ"), ("YÕ", "Ỹ"),
]
VNI_MAP_1 = [
    ("Ñ", "Đ"), ("ñ", "đ"), ("Ö", "Ư"), ("ö", "ư"), ("Ô", "Ơ"), ("ô", "ơ"),
    ("Æ", "Ỉ"), ("æ", "ỉ"), ("Ó", "Ĩ"), ("ó", "ĩ"), ("Ò", "Ị"), ("ò", "ị"),
    ("Î", "Ỵ"), ("î", "ỵ"),
]

HEADING_PATTERNS = [
    re.compile(r"^(?:PHẦN|PHAN)\s+[IVXLCDM0-9]+(?:\s*[:.\-—]\s*.+)?$", re.IGNORECASE),
    re.compile(r"^(?:CHƯƠNG|CHUONG|HỒI|HOI|BÀI|BAI|MỤC|MUC)\s+[IVXLCDM0-9]+(?:\s*[:.\-—]\s*.+)?$", re.IGNORECASE),
    re.compile(r"^(?:TRUYỆN|TRUYEN|CÂU CHUYỆN)\s*(?:SỐ\s*)?[0-9IVXLCDM]+(?:\s*[:.\-—]\s*.+)?$", re.IGNORECASE),
    re.compile(r"^(?:LỜI\s+(?:TỰA|NÓI\s+ĐẦU|MỞ\s+ĐẦU|GIỚI\s+THIỆU|CẢM\s+ƠN)|DẪN\s+NHẬP|NHẬP\s+ĐỀ|KẾT\s+LUẬN|PHỤ\s+LỤC)\s*(?:[:.\-—]\s*.{0,40})?$", re.IGNORECASE),
    re.compile(r"^\d{1,3}\s*[.\-)]\s+[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯẠ-Ỹ].{3,120}$"),
]


def load_drive_creds():
    raw = (os.environ.get("GOOGLE_DRIVE_TOKEN_JSON") or os.environ.get("GDRIVE_TOKEN_JSON") or "").strip()
    info = None
    if raw:
        try:
            info = json.loads(raw)
        except Exception:
            try:
                info = json.loads(base64.b64decode(raw).decode("utf-8"))
            except Exception:
                info = None
    if info is None:
        for cand in ("token_drive_sheets.json", "token_drive.json", "token.json"):
            p = Path(cand)
            if p.exists():
                info = json.loads(p.read_text(encoding="utf-8"))
                break
    if not info:
        raise RuntimeError("Không tìm thấy GOOGLE_DRIVE_TOKEN_JSON hợp lệ.")
    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def build_drive(creds):
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _is_vni_text(sample: str) -> bool:
    if not sample or len(sample) < 80:
        return False
    hits = len(re.findall(r"(?:ñöôïc|cuûa|nhöõng|caùc|ngöôøi|truyeän|ñaõ|khoâng|vaø|ñoù|moät|trong|taäp|mieàn)", sample, re.IGNORECASE))
    vni_pairs = len(re.findall(r"[aeouyAEOUY][ùøûõïáàåãäâéèúüëê]|[ÑñöÖ]", sample))
    return hits >= 3 or vni_pairs >= 25


# Bộ giải mã Single-Pass 1 lượt duy nhất (VNI tiếng Việt + ký tự đặc biệt K'Ho: ñ/Ñ, ă/ĕ/ê̆/ŏ/ơ̆)
KOHO_VNI_EXTRA = [
    ("eâê", "ê̆"), ("EÂÊ", "Ê̆"),
    ("ôê", "ơ̆"), ("ÔÊ", "Ơ̆"),
    ("oê", "ŏ"), ("OÊ", "Ŏ"),
    ("eê", "ĕ"), ("EÊ", "Ĕ"),
    ("nõ", "ñ"), ("NÕ", "Ñ"),
    ("nø", "ñ"), ("NØ", "Ñ"),
]
_VNI_ALL = dict(KOHO_VNI_EXTRA + VNI_MAP_2 + VNI_MAP_1)
_VNI_KEYS = sorted(_VNI_ALL.keys(), key=len, reverse=True)
_VNI_RE = re.compile("|".join(re.escape(k) for k in _VNI_KEYS))

def _vni_to_unicode(text: str) -> str:
    s = unicodedata.normalize("NFC", _VNI_RE.sub(lambda m: _VNI_ALL[m.group(0)], text))
    try:
        from text_audio_guard import normalize_koho_context
        return normalize_koho_context(s)
    except Exception:
        return s


def _is_broken_cmap(sample: str) -> bool:
    if not sample:
        return True
    bad = len(re.findall(r"(?:\b(?:củ|tr\s+ng|đ\s+ợc|ng\s+ời|nh\s+ng|c\s+ng|q\s+ý|b\s+n|ch\s+yện|gi\s+th|v\s+à)\b)", sample, re.IGNORECASE))
    return bad >= 4


def _clean_text(raw: str) -> str:
    txt = unicodedata.normalize("NFC", raw or "")
    txt = txt.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n").replace("\ufeff", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.split("\n")]
    while lines and re.fullmatch(r"[-—–\s]*\d{1,4}[-—–\s]*", lines[0]):
        lines.pop(0)
    while lines and re.fullmatch(r"[-—–\s]*\d{1,4}[-—–\s]*", lines[-1]):
        lines.pop()
    return "\n".join(lines).strip()


def _drive_ocr_chunk(args):
    creds, chunk_idx, start_p, end_p, chunk_pdf_path = args
    drv = build_drive(creds)
    tmp_id = None
    try:
        media = MediaFileUpload(chunk_pdf_path, mimetype="application/pdf", resumable=False)
        meta = {"name": f"__kch_ocr_tmp_{chunk_idx}_{start_p}_{end_p}", "mimeType": "application/vnd.google-apps.document"}
        created = None
        for _att in range(3):
            try:
                created = drv.files().create(body=meta, media_body=media, fields="id", ocrLanguage="vi").execute(num_retries=2)
                break
            except Exception as _ce:
                if _att == 2:
                    raise
                print(f"[OCR-RETRY] chunk {cidx} attempt {_att+1} err={_ce}, retrying...", flush=True)
                time.sleep(3 * (_att + 1))
        tmp_id = created["id"]
        txt_bytes = drv.files().export(fileId=tmp_id, mimeType="text/plain").execute()
        full_txt = txt_bytes.decode("utf-8", errors="ignore") if isinstance(txt_bytes, bytes) else str(txt_bytes)
        # Chia đều văn bản cụm theo các trang trong cụm
        n_pages = end_p - start_p + 1
        parts = [x.strip() for x in re.split(r"\n{3,}|_{10,}", full_txt) if x.strip()]
        if len(parts) == n_pages:
            return [{"page": start_p + i, "text": _clean_text(parts[i])} for i in range(n_pages)]
        # Chia theo ranh giới đoạn văn tương ứng số trang
        paras = [p.strip() for p in full_txt.split("\n") if p.strip()]
        step = max(1, (len(paras) + n_pages - 1) // n_pages)
        out = []
        for i in range(n_pages):
            seg = "\n".join(paras[i * step:(i + 1) * step])
            out.append({"page": start_p + i, "text": _clean_text(seg)})
        return out
    finally:
        if tmp_id:
            try:
                drv.files().delete(fileId=tmp_id).execute()
            except Exception:
                pass


# === KCH_BROKEN_CMAP_POST_GATE_START ===
def _is_corrupted_ocr_text(text: str) -> bool:
    if not text or not text.strip():
        return True
    s = text[:12000]
    # 1) Replacement char, tofu box, Private Use Area, or control chars
    if re.search(r"[\ufffd\u25a1\u25af\uf000-\uf8ff\x00-\x08\x0e-\x1f]", s):
        return True
    # 2) Symbols injected INSIDE alphabetic words (classic broken CMap: h$!ng, th!m, n!i)
    sym_in_word = re.findall(r"[A-Za-zÀ-ỹ][!$%^*@#&~][A-Za-zÀ-ỹ]", s)
    if len(sym_in_word) >= 2:
        return True
    # 3) Known broken-CMap Vietnamese signatures
    if re.search(r"(KHƠNG|CHA\s+ƠNG|NGỜTỚI|niềm\s+tỉn|sựhùng|giảthân)", s, re.I):
        return True
    return False
# === KCH_BROKEN_CMAP_POST_GATE_END ===


def extract_book_pages_ultra_fast(pdf_path: str, creds):
    t0 = time.time()
    doc = fitz.open(pdf_path)
    total = len(doc)
    raw_pages = [doc[i].get_text("text") or "" for i in range(total)]

    sample = "\n".join(raw_pages[:min(12, total)])
    avg_len = sum(len(x.strip()) for x in raw_pages[:min(15, total)]) / max(1, min(15, total))

    # Tầng 1: VNI-Windows (CHỈ chấp nhận khi KHÔNG lỗi CMap và hậu kiểm sau giải mã sạch 100%)
    if avg_len >= 80 and not _is_broken_cmap(sample) and not _is_corrupted_ocr_text(sample) and _is_vni_text(sample):
        decoded_sample = _clean_text(_vni_to_unicode(sample))
        if not _is_corrupted_ocr_text(decoded_sample):
            doc.close()
            pages = [{"page": i + 1, "text": _clean_text(_vni_to_unicode(t))} for i, t in enumerate(raw_pages)]
            return pages, "vni-to-unicode-instant", round(time.time() - t0, 2)
        print("[OCR-GATE] Tu choi VNI do phat hien loi CMap sau giai ma -> chuyen sang Vision OCR 250 DPI", flush=True)

    # Tầng 3: Unicode sạch (CHỈ chấp nhận khi KHÔNG lỗi CMap & KHÔNG rác ký tự)
    if avg_len >= 80 and not _is_broken_cmap(sample) and not _is_corrupted_ocr_text(sample):
        doc.close()
        pages = [{"page": i + 1, "text": _clean_text(t)} for i, t in enumerate(raw_pages)]
        return pages, "unicode-digital-instant", round(time.time() - t0, 2)

    # Tầng 2: Ảnh scan hoặc PDF lỗi font -> ép render ảnh 150 DPI vào PDF cụm 25 trang & gửi Google Drive Native OCR song song
    chunk_size = 10
    with tempfile.TemporaryDirectory() as td:
        tasks = []
        cidx = 0
        for s in range(0, total, chunk_size):
            e = min(total, s + chunk_size)
            cdoc = fitz.open()
            for p in range(s, e):
                pix = doc[p].get_pixmap(dpi=250, colorspace=fitz.csGRAY, alpha=False)
                jpg = pix.tobytes("jpeg", jpg_quality=92)
                pg = cdoc.new_page(width=pix.width, height=pix.height)
                pg.insert_image(fitz.Rect(0, 0, pix.width, pix.height), stream=jpg)
            cp = os.path.join(td, f"chunk_{cidx:03d}.pdf")
            cdoc.save(cp)
            cdoc.close()
            tasks.append((creds, cidx, s + 1, e, cp))
            cidx += 1
        doc.close()

        pages = []
        with ThreadPoolExecutor(max_workers=3) as ex:
            for chunk_res in ex.map(_drive_ocr_chunk, tasks):
                pages.extend(chunk_res)
    pages.sort(key=lambda x: x["page"])
    return pages, "google-drive-native-vision-ocr", round(time.time() - t0, 2)


def ensure_drive_folder(drv, name):
    q = f"name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    res = drv.files().list(q=q, fields="files(id,name)").execute().get("files", [])
    if res:
        return res[0]["id"]
    return drv.files().create(body={"name": name, "mimeType": "application/vnd.google-apps.folder"}, fields="id").execute()["id"]


def upload_or_update_drive_json(drv, folder_id, filename, local_path):
    q = f"name='{filename}' and '{folder_id}' in parents and trashed=false"
    res = drv.files().list(q=q, fields="files(id)").execute().get("files", [])
    media = MediaFileUpload(str(local_path), mimetype="application/json", resumable=True)
    if res:
        drv.files().update(fileId=res[0]["id"], media_body=media).execute()
    else:
        drv.files().create(body={"name": filename, "parents": [folder_id]}, media_body=media).execute()


def _priority_rank(book):
    name = (book.get("name") or "").lower()
    for i, kw in enumerate(PRIORITY_KEYWORDS):
        if kw in name:
            return (0, i, name)
    return (1, 99, book.get("name") or "")


def list_drive_books(drv, max_files=60):
    folder_ids = [x.strip() for x in (os.environ.get("KONCAUHE_SOURCE_FOLDER_IDS") or "").split(",") if x.strip()]
    inbox_id = ensure_drive_folder(drv, INBOX_FOLDER_NAME)
    if inbox_id not in folder_ids:
        folder_ids.append(inbox_id)
    found = {}
    fields = "files(id,name,modifiedTime,size,parents,webViewLink)"
    if len(folder_ids) > 1:
        for fid in folder_ids:
            q = f"'{fid}' in parents and mimeType='application/pdf' and trashed=false"
            res = drv.files().list(q=q, pageSize=50, orderBy="modifiedTime desc", fields=fields).execute()
            for f in res.get("files", []):
                found[f["id"]] = f
    if len(found) < 3:
        q = "mimeType='application/pdf' and trashed=false"
        res = drv.files().list(q=q, pageSize=max_files, orderBy="modifiedTime desc", fields=fields).execute()
        for f in res.get("files", []):
            found.setdefault(f["id"], f)
    return sorted(found.values(), key=_priority_rank)[:max_files]


def download_drive_file(drv, file_id, dst_path):
    req = drv.files().get_media(fileId=file_id)
    with open(dst_path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = dl.next_chunk()


def _is_heading_line(line: str) -> bool:
    s = line.strip()
    if not s or len(s) < 3 or len(s) > 130 or s.endswith((",", ";")):
        return False
    for pat in HEADING_PATTERNS:
        if pat.match(s):
            return True
    alpha = [c for c in s if c.isalpha()]
    if len(alpha) >= 6 and all(c.isupper() for c in alpha) and len(s.split()) <= 16:
        if not re.search(r"(MỤC LỤC|NHÀ XUẤT BẢN|LƯU HÀNH NỘI BỘ)", s, re.IGNORECASE):
            return True
    return False


def _extract_toc_with_gemini(api_key: str, book_name: str, pages: list):
    if not api_key:
        return None
    total_pages = len(pages)
    outline_lines = []
    for p in pages:
        pno = p["page"]
        lines = [ln.strip() for ln in (p.get("text") or "").split("\n") if ln.strip()]
        if not lines:
            continue
        first_blob = " | ".join(lines[:3])[:220]
        cands = [ln for ln in lines[:12] if _is_heading_line(ln)]
        if pno <= 8 or pno >= total_pages - 6 or cands or "MỤC LỤC" in first_blob.upper():
            snippet = " / ".join(cands[:4]) if cands else first_blob
            outline_lines.append(f"[Trang {pno}] {snippet}")
    outline_txt = "\n".join(outline_lines)[:26000]

    prompt = (
        f"Bạn là chuyên gia biên mục sách tiếng Việt & tiếng K'Ho (giữ nguyên phụ âm K'Ho (Ƀ, ƀ, Ñ, ñ) và nguyên âm mũ ngược (ă, ĕ, ê̆, ĭ, ŏ, ơ̆, ŭ, ư̆); tiếng K'Ho KHÔNG CÓ dấu sắc/hỏi/ngã/nặng trên nguyên âm như tiếng Việt, chỉ có mũ ngược và dấu huyền).\n"
        f"Tài liệu: '{book_name}' (tổng {total_pages} trang PDF).\n"
        "Dưới đây là các dòng đầu trang & tiêu đề ứng viên rút từ toàn cuốn:\n"
        f"{outline_txt}\n\n"
        "NHIỆM VỤ BẮT BUỘC:\n"
        "1. Trả về JSON hợp lệ gồm: title (tên sách chuẩn), author (tác giả nếu thấy), chapters (danh sách toàn bộ truyện/chương/mục chính theo đúng thứ tự trong sách).\n"
        "2. Mỗi phần tử trong chapters gồm: title (tên đầy đủ nguyên câu, TUYỆT ĐỐI KHÔNG cắt ngang giữa từ), page_start (1..total_pages), page_end.\n"
        "3. Các khoảng page_start..page_end PHẢI liên tiếp, phủ trọn nội dung sách, không bỏ sót truyện/chương nào.\n"
        "CHỈ TRẢ VỀ JSON THUẦN."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        parsed = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
        if isinstance(parsed, dict) and isinstance(parsed.get("chapters"), list) and len(parsed["chapters"]) >= 2:
            return parsed
    except Exception as e:
        print(f"[WARN] Gemini TOC fallback: {e}", flush=True)
    return None


def _build_chapters_from_ranges(pages: list, raw_chapters: list):
    total_pages = len(pages)
    page_map = {p["page"]: p.get("text") or "" for p in pages}
    cleaned = []
    for item in raw_chapters:
        t = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        try:
            ps = max(1, min(total_pages, int(item.get("page_start") or 1)))
        except Exception:
            continue
        try:
            pe = max(ps, min(total_pages, int(item.get("page_end") or ps)))
        except Exception:
            pe = ps
        if t:
            cleaned.append({"title": t, "page_start": ps, "page_end": pe})
    cleaned.sort(key=lambda x: x["page_start"])
    for i in range(len(cleaned)):
        if i + 1 < len(cleaned):
            nxt = cleaned[i + 1]["page_start"]
            if cleaned[i]["page_end"] < nxt - 1:
                cleaned[i]["page_end"] = max(cleaned[i]["page_start"], nxt - 1)
        else:
            cleaned[i]["page_end"] = max(cleaned[i]["page_end"], total_pages)

    out = []
    for idx, ch in enumerate(cleaned, 1):
        chunks = [page_map.get(p, "") for p in range(ch["page_start"], ch["page_end"] + 1)]
        full_text = "\n\n".join(c for c in chunks if c.strip()).strip()
        if not full_text:
            continue
        words = full_text.split()
        preview = " ".join(words[:75]) + ("..." if len(words) > 75 else "")
        out.append({
            "index": idx, "episode": idx, "title": ch["title"],
            "page_start": ch["page_start"], "page_end": ch["page_end"],
            "char_count": len(full_text), "word_count": len(words),
            "preview": preview, "content": full_text,
        })
    return out


def _heuristic_chapters(pages: list, book_title: str):
    chapters, cur = [], None
    for p in pages:
        pno = p["page"]
        lines = [ln.strip() for ln in (p.get("text") or "").split("\n") if ln.strip()]
        if not lines:
            continue
        head_blob = " ".join(lines[:3]).upper()
        if "MỤC LỤC" in head_blob and sum(1 for ln in lines if re.search(r"\.{3,}|\s\d{1,3}$", ln)) >= 4:
            continue
        for ln in lines:
            if _is_heading_line(ln):
                if cur and len(" ".join(cur["lines"]).strip()) >= 150:
                    chapters.append(cur)
                cur = {"title": ln, "page_start": pno, "page_end": pno, "lines": [ln]}
            else:
                if cur is None:
                    cur = {"title": book_title or "Phần mở đầu", "page_start": pno, "page_end": pno, "lines": []}
                cur["lines"].append(ln)
                cur["page_end"] = pno
    if cur and cur["lines"]:
        chapters.append(cur)
    if not chapters:
        full_text = "\n\n".join(p.get("text") or "" for p in pages if (p.get("text") or "").strip())
        return [{
            "index": 1, "episode": 1, "title": book_title or "Toàn văn",
            "page_start": 1, "page_end": len(pages),
            "char_count": len(full_text), "word_count": len(full_text.split()),
            "preview": " ".join(full_text.split()[:75]), "content": full_text,
        }]
    out = []
    for idx, ch in enumerate(chapters, 1):
        full_text = "\n".join(ch["lines"]).strip()
        words = full_text.split()
        preview = " ".join(words[:75]) + ("..." if len(words) > 75 else "")
        out.append({
            "index": idx, "episode": idx, "title": re.sub(r"\s+", " ", ch["title"]).strip(),
            "page_start": ch["page_start"], "page_end": ch["page_end"],
            "char_count": len(full_text), "word_count": len(words),
            "preview": preview, "content": full_text,
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="data/books")
    ap.add_argument("--max-new-per-run", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    full_dir = out_dir / "full"
    full_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "CLOUD_BOOK_INDEX.json"

    existing = {}
    if index_path.is_file() and not args.force:
        try:
            old = json.loads(index_path.read_text(encoding="utf-8"))
            for b in (old.get("books") if isinstance(old, dict) else old) or []:
                if isinstance(b, dict) and b.get("id"):
                    existing[b["id"]] = b
        except Exception:
            pass

    creds = load_drive_creds()
    drv = build_drive(creds)
    sync_folder_id = ensure_drive_folder(drv, SYNC_FOLDER_NAME)
    drive_books = list_drive_books(drv, max_files=60)
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()

    processed_now = 0
    results = []
    for fb in drive_books:
        fid, fname, mod = fb["id"], fb["name"], fb.get("modifiedTime") or ""
        prev = existing.get(fid)
        already_v4 = (
            prev and prev.get("ocr_v") == 4 and prev.get("ocr_status") == "ready"
            and prev.get("modifiedTime") == mod and len(prev.get("chapters") or []) > 0
            and (full_dir / f"{fid}.json").is_file()
        )
        if already_v4 and not args.force:
            results.append(prev)
            continue

        if processed_now >= args.max_new_per_run:
            results.append(prev if prev else {
                "id": fid, "name": fname, "title": Path(fname).stem,
                "modifiedTime": mod, "webViewLink": fb.get("webViewLink", ""),
                "ocr_status": "pending", "chapters": [], "toc_entries": [],
            })
            continue

        print(f"[OCR-V4] Đang đọc siêu tốc: {fname}", flush=True)
        with tempfile.TemporaryDirectory() as td:
            pdf_path = Path(td) / "book.pdf"
            download_drive_file(drv, fid, pdf_path)
            try:
                pages, engine_used, elapsed = extract_book_pages_ultra_fast(str(pdf_path), creds)
            except Exception as _book_err:
                print(f"[OCR-ERR] Bo qua tam thoi {book_title}: {_book_err}", flush=True)
                results.append({**b, "ocr_status": "error_retry", "ocr_error": str(_book_err)[:300]})
                continue
        gem = _extract_toc_with_gemini(api_key, Path(fname).stem, pages)
        book_title = (gem.get("title") if gem else None) or Path(fname).stem
        book_author = (gem.get("author") if gem else None) or ""
        chapters = _build_chapters_from_ranges(pages, gem["chapters"]) if gem else _heuristic_chapters(pages, book_title)
        if not chapters:
            chapters = _heuristic_chapters(pages, book_title)

        total_chars = sum(c["char_count"] for c in chapters)
        now_iso = datetime.now(timezone.utc).isoformat()
        full_payload = {
            "id": fid, "name": fname, "title": book_title, "author": book_author,
            "page_count": len(pages), "ocr_v": 4, "ocr_engine": engine_used,
            "ocr_seconds": elapsed, "ocr_updated_at": now_iso,
            "chapters": chapters, "pages": pages,
        }
        (full_dir / f"{fid}.json").write_text(json.dumps(full_payload, ensure_ascii=False), encoding="utf-8")

        lite_chapters = [{k: v for k, v in c.items() if k != "content"} for c in chapters]
        results.append({
            "id": fid, "name": fname, "title": book_title, "author": book_author,
            "modifiedTime": mod, "webViewLink": fb.get("webViewLink", ""),
            "page_count": len(pages), "total_chars": total_chars,
            "chapters_count": len(lite_chapters), "ocr_v": 4, "ocr_engine": engine_used,
            "ocr_seconds": elapsed, "ocr_status": "ready", "ocr_updated_at": now_iso,
            "full_file": f"full/{fid}.json",
            "chapters": lite_chapters, "toc_entries": lite_chapters,
        })
        processed_now += 1
        print(f"[OCR-V4] XONG {book_title} ({engine_used}, {elapsed}s): {len(pages)} trang | {len(lite_chapters)} mục | {total_chars} ký tự", flush=True)

    ready_n = sum(1 for b in results if b.get("ocr_status") == "ready")
    index_obj = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "ocr_engine": "v4-ultra-fast-vni+drive-native-ocr+gemini-toc",
        "total_books": len(results),
        "ready_books": ready_n,
        "books": results,
    }
    index_path.write_text(json.dumps(index_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    upload_or_update_drive_json(drv, sync_folder_id, "CLOUD_BOOK_INDEX.json", index_path)
    print(f"[DONE] CLOUD_BOOK_INDEX.json: {ready_n}/{len(results)} sách sẵn sàng.", flush=True)




# [KONCAUHE_DEDUPE_GUARD_V1]
def _kch_norm_book_key(item):
    import re as _re, unicodedata as _ud
    if not isinstance(item, dict):
        return ""
    raw = str(item.get("title") or item.get("name") or item.get("filename") or "").strip()
    raw = _re.sub(r"\.(pdf|docx|doc|txt|epub)$", "", raw, flags=_re.I).strip()
    raw = _re.sub(r"\s+", " ", raw)
    return _ud.normalize("NFC", raw).lower()

def _kch_book_score(item):
    if not isinstance(item, dict):
        return (0, 0, 0, 0, "")
    st = str(item.get("ocr_status") or item.get("status") or "").lower()
    ready = 1 if st in ("ready", "done", "ok", "approved", "text_approved") else 0
    has_full = 1 if item.get("full_file") else 0
    ch = int(item.get("chapters_count") or len(item.get("chapters") or []) or 0)
    chars = int(item.get("total_chars") or 0)
    mod = str(item.get("modifiedTime") or item.get("updated_at") or "")
    return (ready, has_full, ch, chars, mod)

def _kch_dedupe_books(items):
    if not isinstance(items, list):
        return items
    best = {}
    order = []
    for it in items:
        if not isinstance(it, dict):
            continue
        k = _kch_norm_book_key(it) or str(it.get("id") or it.get("file_id") or "")
        if k not in best:
            best[k] = it
            order.append(k)
        elif _kch_book_score(it) > _kch_book_score(best[k]):
            best[k] = it
    return [best[k] for k in order]

if "list_drive_books" in globals():
    _orig_list_drive_books = list_drive_books
    def list_drive_books(*args, **kwargs):
        return _kch_dedupe_books(_orig_list_drive_books(*args, **kwargs))


if __name__ == "__main__":
    main()
