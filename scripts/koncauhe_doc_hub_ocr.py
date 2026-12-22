#!/usr/bin/env python3
"""KONCAUHE Document Hub — Thuat toan trung gian OCR 300 DPI & Muc luc chuan K'Ho tren GitHub Actions."""
import os, re, sys, json, time, base64, tempfile, argparse, subprocess, urllib.request, urllib.error, difflib
from datetime import datetime, timezone
from pypdf import PdfReader

_VNI_MAP = {
    "NÕ":"Ñ","nõ":"ñ","NØ":"Ñ","nø":"ñ",
    "AÊ":"Ă","aê":"ă","AÈ":"Ằ","aè":"ằ",
    "ÔÊ":"Ơ\u0306","ôê":"ơ\u0306","ÔÈ":"Ờ\u0306","ôè":"ờ\u0306",
    "OÊ":"Ŏ","oê":"ŏ","OÈ":"Ò\u0306","oè":"ò\u0306",
    "EÂÊ":"Ê\u0306","eâê":"ê\u0306","EÊ":"Ĕ","eê":"ĕ",
    "ÖÊ":"Ư\u0306","öê":"ư\u0306","UÊ":"Ŭ","uê":"ŭ","IÊ":"Ĭ","iê":"ĭ",
    "AÙ":"Á","AØ":"À","AÛ":"Ả","AÕ":"Ã","AÏ":"Ạ","AÂ":"Â","AÁ":"Ấ","AÀ":"Ầ","AÅ":"Ẩ","AÃ":"Ẫ","AÄ":"Ậ",
    "AÉ":"Ắ","AÚ":"Ẳ","AÜ":"Ẵ","AË":"Ặ","EÙ":"É","EØ":"È","EÛ":"Ẻ","EÕ":"Ẽ","EÏ":"Ẹ",
    "EÂ":"Ê","EÁ":"Ế","EÀ":"Ề","EÅ":"Ể","EÃ":"Ễ","EÄ":"Ệ","OÙ":"Ó","OØ":"Ò","OÛ":"Ỏ","OÕ":"Õ","OÏ":"Ọ",
    "OÂ":"Ô","OÁ":"Ố","OÀ":"Ồ","OÅ":"Ổ","OÃ":"Ỗ","OÄ":"Ộ","ÔÙ":"Ớ","ÔØ":"Ờ","ÔÛ":"Ở","ÔÕ":"Ỡ","ÔÏ":"Ợ",
    "UÙ":"Ú","UØ":"Ù","UÛ":"Ủ","UÕ":"Ũ","UÏ":"Ụ","ÖÙ":"Ứ","ÖØ":"Ừ","ÖÛ":"Ử","ÖÕ":"Ữ","ÖÏ":"Ự",
    "YÙ":"Ý","YØ":"Ỳ","YÛ":"Ỷ","YÕ":"Ỹ",
    "aù":"á","aø":"à","aû":"ả","aõ":"ã","aï":"ạ","aâ":"â","aá":"ấ","aà":"ầ","aå":"ẩ","aã":"ẫ","aä":"ậ",
    "aé":"ắ","aú":"ẳ","aü":"ẵ","aë":"ặ","eù":"é","eø":"è","eû":"ẻ","eõ":"ẽ","eï":"ẹ",
    "eâ":"ê","eá":"ế","eà":"ề","eå":"ể","eã":"ễ","eä":"ệ","où":"ó","oø":"ò","oû":"ỏ","oõ":"õ","oï":"ọ",
    "oâ":"ô","oá":"ố","oà":"ồ","oå":"ổ","oã":"ỗ","oä":"ộ","ôù":"ớ","ôø":"ờ","ôû":"ở","ôõ":"ỡ","ôï":"ợ",
    "uù":"ú","uø":"ù","uû":"ủ","uõ":"ũ","uï":"ụ","öù":"ứ","öø":"ừ","öû":"ử","öõ":"ữ","öï":"ự",
    "yù":"ý","yø":"ỳ","yû":"ỷ","yõ":"ỹ",
    "Ô":"Ơ","ô":"ơ","Ö":"Ư","ö":"ư","Ñ":"Đ","ñ":"đ","Æ":"Ỉ","Ó":"Ĩ","Ò":"Ị","æ":"ỉ","ó":"ĩ","ò":"ị","Î":"Ỵ","î":"ỵ",
}
_VNI_RE = re.compile("|".join(re.escape(k) for k in sorted(_VNI_MAP.keys(), key=len, reverse=True)))
_VNI_DETECT = re.compile(r"[aAeEoOuUyY][ùøûõïâáàåãäêéèúüëÙØÛÕÏÂÁÀÅÃÄÊÉÈÚÜË]|[ÑñÖöÆæÎî]|[Nn][õÕøØ]")
_BREVE_POST = [
    ("AÔ","Ă"),("aô","ă"),("Aô","Ă"),("ƠÔ","Ơ\u0306"),("ơô","ơ\u0306"),("Ơô","Ơ\u0306"),
    ("OÔ","Ŏ"),("oô","ŏ"),("Oô","Ŏ"),("EÔ","Ĕ"),("eô","ĕ"),("Eô","Ĕ"),
    ("ÊÔ","Ê\u0306"),("êô","ê\u0306"),("Êô","Ê\u0306"),("IÔ","Ĭ"),("iô","ĭ"),("Iô","Ĭ"),
    ("Nø","Ñ"),("nø","ñ"),("NØ","Ñ"),("nØ","ñ"),("Nõ","Ñ"),("nõ","ñ"),
]


# Loai bo dau sac/nang/hoi/nga tren nguyen am neu tu la tieng K'Ho nguyen ban (giu nguyen mu nguoc & dau huyen & ñ/Ñ)
_KOHO_STRIP_TONES = str.maketrans({
    "á":"a","ả":"a","ã":"a","ạ":"a","Á":"A","Ả":"A","Ã":"A","Ạ":"A",
    "ắ":"ă","ẳ":"ă","ẵ":"ă","ặ":"ă","Ắ":"Ă","Ẳ":"Ă","Ẵ":"Ă","Ặ":"Ă",
    "ấ":"â","ẩ":"â","ẫ":"â","ậ":"â","Ấ":"Â","Ẩ":"Â","Ẫ":"Â","Ậ":"Â",
    "é":"e","ẻ":"e","ẽ":"e","ẹ":"e","É":"E","Ẻ":"E","Ẽ":"E","Ẹ":"E",
    "ế":"ê","ể":"ê","ễ":"ê","ệ":"ê","Ế":"Ê","Ể":"Ê","Ễ":"Ê","Ệ":"Ê",
    "í":"i","ỉ":"i","ĩ":"i","ị":"i","Í":"I","Ỉ":"I","Ĩ":"I","Ị":"I",
    "ó":"o","ỏ":"o","õ":"o","ọ":"o","Ó":"O","Ỏ":"O","Õ":"O","Ọ":"O",
    "ố":"ô","ổ":"ô","ỗ":"ô","ộ":"ô","Ố":"Ô","Ổ":"Ô","Ỗ":"Ô","Ộ":"Ô",
    "ớ":"ơ","ở":"ơ","ỡ":"ơ","ợ":"ơ","Ớ":"Ơ","Ở":"Ơ","Ỡ":"Ơ","Ợ":"Ơ",
    "ú":"u","ủ":"u","ũ":"u","ụ":"u","Ú":"U","Ủ":"U","Ũ":"U","Ụ":"U",
    "ứ":"ư","ử":"ư","ữ":"ư","ự":"ư","Ứ":"Ư","Ử":"Ư","Ữ":"Ư","Ự":"Ư",
    "ý":"y","ỷ":"y","ỹ":"y","ỵ":"y","Ý":"Y","Ỷ":"Y","Ỹ":"Y","Ỵ":"Y",
})
_VI_COMMON = {"của","và","các","những","người","truyện","cổ","tập","miền","dẫn","nhập","mục","lục","đề","tài","tổng","quát","một","vài","nhận","định","bước","đầu","thay","cho","lời","kết","mở","bài","đôi","điều","cần","biết","trước","cách","kể","mẹ","ngà","thành","muối","đất","cục","đau","đây","thì","giúp","đỡ","đần","sống","chung","cùng","ăn","cơm","tóc","dài","tác","giả","linh","giáo","phận","đà","lạt","chương","phần"}

def enforce_pure_koho_orthography(text: str) -> str:
    if not text:
        return ""
    # Neu cau/ve phia truoc dau ':' la tieng K'Ho thuan (khong chua tu tieng Viet pho bien), giu chi mu nguoc & dau huyen
    parts = text.split(":")
    out_parts = []
    for seg in parts:
        words = re.findall(r"[A-Za-zÀ-ỹ̆']+", seg)
        vi_hits = sum(1 for w in words if w.lower() in _VI_COMMON)
        if words and vi_hits == 0 and any(k in seg.lower() for k in ["kơ", "k'ho", "yàng", "dăm", "rơ", "pơ", "kơ", "sơ", "tơ", "gơ", "bơ", "nơ", "mơ", "jơ", "ñ", "̆", "sr", "br", "kr", "pr", "tr", "dr", "gl", "kl", "bl", "pl", "nd", "mb", "ngg", "mp", "nt", "nj", "ñc", "dùl", "bàr", "lòt", "cau", "tam"]):
            out_parts.append(seg.translate(_KOHO_STRIP_TONES))
        else:
            out_parts.append(seg)
    return ":".join(out_parts)

def normalize_koho_marks(text: str) -> str:
    if not text:
        return ""
    s = text
    for k, v in _BREVE_POST:
        if k in s:
            s = s.replace(k, v)
    s = re.sub(r"([Uu])([Ôô])(?![iIcCnNmMpPtT]\b|[iI])", lambda m: "Ŭ" if m.group(1) == "U" else "ŭ", s)
    s = re.sub(r"([Ưư])([Ôô])(?![iIcCnNmMpPtT])", lambda m: "Ư\u0306" if m.group(1) == "Ư" else "ư\u0306", s)
    return enforce_pure_koho_orthography(s)

def looks_vni(text: str) -> bool:
    if not text or any(ord(ch) > 0x017F for ch in text):
        return False
    return bool(_VNI_DETECT.search(text))

def vni_koho_to_unicode(text: str, force: bool = False) -> str:
    if not text:
        return ""
    if not force and not looks_vni(text):
        return normalize_koho_marks(text)
    return normalize_koho_marks(_VNI_RE.sub(lambda m: _VNI_MAP[m.group(0)], text))

def slugify(name: str) -> str:
    s = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    return re.sub(r"[\s_-]+", "_", s)[:64] or "book"

def render_page_png(pdf_path: str, page_num: int, dpi: int = 300) -> str:
    prefix = os.path.join(tempfile.gettempdir(), f"kch_hub_{os.getpid()}_{page_num}")
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-f", str(page_num), "-l", str(page_num), "-singlefile", pdf_path, prefix],
        check=True, capture_output=True, timeout=45
    )
    return prefix + ".png"

def gemini_vision_ocr(png_path: str) -> tuple:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not api_key:
        return "", "NO_GEMINI_KEY"
    with open(png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    prompt = (
        "Chép OCR CHÍNH XÁC 100% toàn bộ văn bản trong ảnh này (tiếng Việt và tiếng K'Ho / Mạ / Sre).\n"
        "QUY TẮC BẮT BUỘC CHO TIẾNG K'HO:\n"
        "1. Bảo toàn tuyệt đối 8 nguyên âm có dấu mũ ngược (breve): Ă/ă, Ơ̆/ơ̆, Ŏ/ŏ, Ĕ/ĕ, Ê̆/ê̆, Ŭ/ŭ, Ư̆/ư̆, Ĭ/ĭ "
        "(KHÔNG biến mũ ngược thành Ô hay bỏ dấu; ví dụ: gơ̆s, Sŏ, Kŏ, Dăn, kơnăc).\n"
        "2. Bảo toàn tuyệt đối ký tự Ñ/ñ (n có dấu ngã, ví dụ: pañ, tàñ, kòñ — KHÔNG viết thành nõ hay ø), Ƀ/ƀ, Đ/đ, dấu nháy đơn K'.\n"
        "3. Tiếng K'Ho KHÔNG có dấu sắc, dấu nặng, dấu hỏi hay dấu ngã trên nguyên âm — CHỈ có mũ ngược và một vài từ có dấu huyền "
        "(à, è, ì, ò, ù, ờ, ừ, ề, ồ); dấu ngã CHỈ nằm trên phụ âm ñ/Ñ. Chỉ giữ đủ thanh điệu cho các đoạn tiếng Việt.\n"
        "4. KHÔNG Việt hóa, KHÔNG sửa chữ, giữ nguyên số thứ tự mục và xuống dòng. Chỉ trả về văn bản OCR."
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/png", "data": b64}}]}],
        "generationConfig": {"temperature": 0.0}
    }
    last_err = ""
    for model in ["gemini-flash-latest", "gemini-2.5-flash-lite", "gemini-2.0-flash"]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=50) as r:
                data = json.loads(r.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if txt:
                return normalize_koho_marks(txt), f"gemini:{model}"
        except urllib.error.HTTPError as e:
            last_err = f"{model}:HTTP_{e.code}"
        except Exception as e:
            last_err = f"{model}:{str(e)[:60]}"
    return "", last_err

def tesseract_ocr(png_path: str) -> str:
    for lang in ["vie+eng", "vie", "eng"]:
        r = subprocess.run(["tesseract", png_path, "stdout", "-l", lang, "--psm", "6"], capture_output=True, text=True, timeout=45)
        if r.returncode == 0 and r.stdout.strip():
            return normalize_koho_marks(r.stdout.strip())
    return ""

def ocr_page(pdf_path: str, page_num: int) -> tuple:
    png = render_page_png(pdf_path, page_num, dpi=300)
    try:
        txt, eng = gemini_vision_ocr(png)
        if txt:
            return txt, eng
        return tesseract_ocr(png), f"tesseract({eng})"
    finally:
        if os.path.exists(png):
            os.remove(png)

def extract_doc_number(title: str) -> str:
    m = re.match(r"^((?:PHẦN|CHƯƠNG|TẬP|MỤC|BÀI|TRUYỆN|KỲ)\s+[IVXLCDM\d]+|[IVXLCDM]+\.|\d+(?:\.\d+)*[\.\)]|[a-z]\))", title.strip(), re.I)
    return m.group(1).strip() if m else ""

def process_pdf_to_hub_json(pdf_path: str, book_title: str, drive_file_id: str = "", ocr_pages_limit: int = 30) -> dict:
    reader = PdfReader(pdf_path)
    total_pages = len(reader.pages)
    sample = (reader.pages[0].extract_text() or "") + "\n" + (reader.pages[min(4, total_pages - 1)].extract_text() or "")
    is_vni = looks_vni(sample)

    cover_txt, cover_eng = ocr_page(pdf_path, 1)
    p1_vni = vni_koho_to_unicode(reader.pages[0].extract_text() or "", force=is_vni)
    author = "Tư liệu trong kho máy"
    for src in [cover_txt, p1_vni]:
        for pat in [
            r"(?:do|tác giả|sưu tầm|biên soạn)\s*[:\-]?\s*(Linh\s+Mục\s+[^\n,.;]{3,55})",
            r"(Linh\s+Mục\s+Đa\s+Minh\s+Nguyễn\s+[Hh]uy\s+Trọng)",
            r"(?:Tác giả|TÁC GIẢ)\s*[:\-]\s*([^\n]{3,60})",
        ]:
            m = re.search(pat, src, re.IGNORECASE)
            if m and "Da Minh" not in m.group(1):
                author = re.sub(r"\s+", " ", m.group(1)).strip(" .,:;")
                break
        if author != "Tư liệu trong kho máy":
            break

    raw_nodes = []
    def walk(items, level=1, parent_title=""):
        i = 0
        while i < len(items):
            item = items[i]
            if isinstance(item, list):
                walk(item, level=level + 1, parent_title=parent_title)
                i += 1
                continue
            raw_t = getattr(item, "title", str(item)) or ""
            title = re.sub(r"\s+", " ", vni_koho_to_unicode(raw_t, force=is_vni)).strip()
            try:
                pno = reader.get_destination_page_number(item) + 1
            except Exception:
                pno = 1
            has_children = (i + 1 < len(items) and isinstance(items[i + 1], list))
            raw_nodes.append({"level": level, "parent_title": parent_title, "name": title, "page_start": pno, "has_children": has_children})
            if has_children:
                walk(items[i + 1], level=level + 1, parent_title=title)
                i += 2
            else:
                i += 1

    if reader.outline:
        walk(reader.outline, level=1, parent_title="")

    entries, ky_counter, ocr_count, ocr_cache = [], 0, 0, {}
    for idx, node in enumerate(raw_nodes):
        next_page = total_pages
        for nxt in raw_nodes[idx + 1:]:
            if nxt["page_start"] >= node["page_start"]:
                next_page = max(node["page_start"], nxt["page_start"] - 1)
                break
        is_group = bool(node["has_children"])
        final_name = node["name"]
        ocr_verified = False

        if ocr_count < ocr_pages_limit:
            pno = node["page_start"]
            if pno not in ocr_cache:
                ocr_cache[pno] = ocr_page(pdf_path, pno)
                ocr_count += 1
                time.sleep(0.35)
            otxt, oeng = ocr_cache[pno]
            if otxt:
                best_ln, best_r = "", 0.0
                for ln in otxt.splitlines():
                    s = re.sub(r"\s+", " ", ln).strip()
                    if 3 <= len(s) <= 150:
                        r = difflib.SequenceMatcher(None, final_name.lower(), s.lower()).ratio()
                        if r > best_r:
                            best_r, best_ln = r, s
                if best_r >= 0.62:
                    if oeng.startswith("gemini:"):
                        final_name = best_ln
                    ocr_verified = True

        if not is_group:
            ky_counter += 1
            ky_num, ky_label = ky_counter, f"Kỳ {ky_counter}: {final_name}"
        else:
            ky_num, ky_label = 0, final_name

        entries.append({
            "idx": idx + 1, "level": node["level"], "is_group": is_group,
            "parent_title": node["parent_title"], "doc_number": extract_doc_number(final_name),
            "name": final_name, "title": final_name, "ky_number": ky_num, "ky_label": ky_label,
            "page": node["page_start"], "page_start": node["page_start"], "page_end": next_page,
            "ocr_verified": ocr_verified,
        })

    return {
        "schema_version": "koncauhe_doc_hub_v1", "ok": True,
        "book_id": slugify(book_title), "book_title": book_title, "author": author,
        "drive_file_id": drive_file_id, "total_pages": total_pages,
        "total_entries": len(entries), "total_ky": ky_counter,
        "cover_ocr_engine": cover_eng, "ocr_pages_verified": ocr_count,
        "updated_at": datetime.now(timezone.utc).isoformat(), "toc_entries": entries,
    }

def build_drive_service():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    tok = os.environ.get("GOOGLE_DRIVE_TOKEN_JSON") or os.environ.get("GDRIVE_TOKEN_JSON") or ""
    if not tok:
        raise RuntimeError("Thieu secret GOOGLE_DRIVE_TOKEN_JSON")
    creds = Credentials.from_authorized_user_info(json.loads(tok))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds)

def download_drive_file(file_id: str, dest_path: str) -> str:
    from googleapiclient.http import MediaIoBaseDownload
    drive = build_drive_service()
    meta = drive.files().get(fileId=file_id, fields="id,name").execute()
    req = drive.files().get_media(fileId=file_id)
    with open(dest_path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = dl.next_chunk()
    return meta.get("name", "book.pdf")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default="")
    ap.add_argument("--drive-file-id", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--ocr-limit", type=int, default=30)
    ap.add_argument("--out-dir", default="data/books")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    pdf_path, book_title = args.pdf, args.title
    if args.drive_file_id and not pdf_path:
        pdf_path = os.path.join(tempfile.gettempdir(), f"hub_{args.drive_file_id}.pdf")
        fname = download_drive_file(args.drive_file_id, pdf_path)
        if not book_title:
            book_title = os.path.splitext(fname)[0]
    elif pdf_path and not book_title:
        book_title = os.path.splitext(os.path.basename(pdf_path))[0]

    if not pdf_path or not os.path.exists(pdf_path):
        print("ERR: Can truyen --pdf hoac --drive-file-id")
        sys.exit(1)

    res = process_pdf_to_hub_json(pdf_path, book_title, drive_file_id=args.drive_file_id, ocr_pages_limit=args.ocr_limit)
    out_file = os.path.join(args.out_dir, f"{res['book_id']}.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

    reg_path = os.path.join(args.out_dir, "registry.json")
    reg = {"updated_at": res["updated_at"], "books": []}
    if os.path.exists(reg_path):
        try:
            reg = json.load(open(reg_path, encoding="utf-8"))
        except Exception:
            pass
    books = [b for b in reg.get("books", []) if b.get("book_id") != res["book_id"]]
    books.insert(0, {
        "book_id": res["book_id"], "book_title": res["book_title"], "author": res["author"],
        "drive_file_id": res["drive_file_id"], "total_pages": res["total_pages"],
        "total_entries": res["total_entries"], "total_ky": res["total_ky"],
        "json_path": f"data/books/{res['book_id']}.json", "updated_at": res["updated_at"],
    })
    reg["updated_at"], reg["books"] = res["updated_at"], books
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)

    os.makedirs("config", exist_ok=True)
    active_obj = {
        "book_id": res["book_id"], "book_title": res["book_title"], "author": res["author"],
        "drive_file_id": res["drive_file_id"], "total_pages": res["total_pages"],
        "total_ky": res["total_ky"], "updated_at": res["updated_at"]
    }
    json.dump(active_obj, open("data/active_book.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    queue_items = [
        {"ky": e["ky_number"], "title": e["name"], "parent": e["parent_title"], "doc_number": e["doc_number"],
         "page_start": e["page_start"], "page_end": e["page_end"], "status": "PENDING"}
        for e in res["toc_entries"] if not e.get("is_group")
    ]
    json.dump({
        "book_id": res["book_id"], "book_title": res["book_title"],
        "total_ky": len(queue_items), "next_ky": 1, "updated_at": res["updated_at"],
        "queue": queue_items
    }, open("data/render_queue.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    sched_path = "config/schedule.json"
    sched = json.load(open(sched_path, encoding="utf-8")) if os.path.exists(sched_path) else {"slots_vn": ["08:00", "12:00", "16:00", "20:00"], "enabled": True}
    sched.update({"active_book_id": res["book_id"], "active_book_title": res["book_title"], "next_ky": 1, "updated_at": res["updated_at"]})
    json.dump(sched, open(sched_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"OK: {out_file} | pages={res['total_pages']} | entries={res['total_entries']} | ky={res['total_ky']} | engine={res['cover_ocr_engine']}")

if __name__ == "__main__":
    main()
