#!/usr/bin/env python3
"""KONCAUHE Multi-Tier K'Ho SIL OCR Engine — Phân loại tài liệu, giải mã VNI-K'Ho, tiền xử lý ảnh & Tesseract 5 cách ly ngôn ngữ."""
import json, os, re, shutil, tempfile, unicodedata
from pathlib import Path
from subprocess import run as sh, PIPE

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from kho_orthography_validator import (
    BROKEN_CMAP_RE,
    VNI_MOJIBAKE_RE,
    classify_line_language,
    validate_text_kho_sil,
)
from kho_text_preserver import build_document_record, save_preserved_outputs

# K'Ho SIL-first VNI sequences (must be applied BEFORE generic Vietnamese VNI!)
VNI_KOHO_PREFIX_MAP = [
    ("NÕ", "Ñ"), ("nõ", "ñ"), ("Nõ", "Ñ"),
    ("ôê", "ơ̆"), ("ÔÊ", "Ơ̆"), ("Ôê", "Ơ̆"),
    ("öê", "ư̆"), ("ÖÊ", "Ư̆"), ("Öê", "Ư̆"),
    ("oê", "ŏ"), ("OÊ", "Ŏ"), ("Oê", "Ŏ"),
    ("eê", "ĕ"), ("EÊ", "Ĕ"), ("Eê", "Ĕ"),
    ("iê", "ĭ"), ("IÊ", "Ĭ"), ("Iê", "Ĭ"),
    ("uê", "ŭ"), ("UÊ", "Ŭ"), ("Uê", "Ŭ"),
]

VNI_VIET_2 = [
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

VNI_VIET_1 = [
    ("Ñ", "Đ"), ("ñ", "đ"), ("Ö", "Ư"), ("ö", "ư"), ("Ô", "Ơ"), ("ô", "ơ"),
    ("Æ", "Ỉ"), ("æ", "ỉ"), ("Ó", "Ĩ"), ("ó", "ĩ"), ("Ò", "Ị"), ("ò", "ị"),
    ("Î", "Ỵ"), ("î", "ỵ"),
]

# Placeholder protection so decoded K'Ho ñ/Ñ is NEVER corrupted by VNI_VIET_1 (ñ->đ)
_KHO_NTILDE_LOWER = "\uE001"
_KHO_NTILDE_UPPER = "\uE002"

def decode_vni_koho_safe(text: str, is_koho_context: bool = True) -> str:
    """Giải mã VNI-K'Ho SINGLE-PASS (chặn tuyệt đối chạy nhầm lên văn bản đã là Unicode)."""
    s = text or ""
    if re.search(r"[ĐđĂăẠ-Ỹạ-ỹ]", s) and len(VNI_MOJIBAKE_RE.findall(s)) < 3:
        return unicodedata.normalize("NFC", s)
    pairs = []
    if is_koho_context:
        pairs.extend(VNI_KOHO_PREFIX_MAP)
    pairs.extend(VNI_VIET_2)
    pairs.extend(VNI_VIET_1)
    # Build single dict preserving first (highest-priority K'Ho) mapping, sorted longest-key-first
    mapping = {}
    for k, v in pairs:
        if k not in mapping:
            mapping[k] = v
    keys = sorted(mapping.keys(), key=len, reverse=True)
    pat = re.compile("|".join(re.escape(k) for k in keys))
    s = pat.sub(lambda m: mapping[m.group(0)], s)
    return unicodedata.normalize("NFC", s)

def _extract_pdf_text_pages(pdf_path: Path, max_pages: int = None) -> list:
    pages = []
    try:
        import fitz
        doc = fitz.open(str(pdf_path))
        total = len(doc) if max_pages is None else min(len(doc), max_pages)
        for i in range(total):
            pages.append(doc[i].get_text("text") or "")
        doc.close()
        return pages
    except Exception:
        pass
    from pypdf import PdfReader
    reader = PdfReader(str(pdf_path))
    total = len(reader.pages) if max_pages is None else min(len(reader.pages), max_pages)
    for i in range(total):
        pages.append(reader.pages[i].extract_text() or "")
    return pages

def classify_document(input_path: Path, sample_pages: int = 5) -> dict:
    ext = input_path.suffix.lower()
    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"):
        return {
            "doc_type": "image_capture",
            "language_profile": "auto",
            "recommended_pipeline": "image_ocr_pipeline",
            "sample_chars": 0,
        }
    if ext != ".pdf":
        return {
            "doc_type": "text_file",
            "language_profile": "auto",
            "recommended_pipeline": "direct_text",
            "sample_chars": input_path.stat().st_size if input_path.exists() else 0,
        }

    pages = _extract_pdf_text_pages(input_path, max_pages=sample_pages)
    joined = "\n".join(pages)
    chars = len(joined.strip())
    if chars < 60:
        return {
            "doc_type": "pdf_scan_image",
            "language_profile": "auto",
            "recommended_pipeline": "image_ocr_pipeline",
            "sample_chars": chars,
        }

    vni_hits = len(VNI_MOJIBAKE_RE.findall(joined))
    broken_hits = len(BROKEN_CMAP_RE.findall(joined))
    if vni_hits >= 8:
        decoded_sample = decode_vni_koho_safe(joined, is_koho_context=True)
        langs = [classify_line_language(ln) for ln in decoded_sample.splitlines() if ln.strip()]
        kho_n = sum(1 for x in langs if x in ("kho_sil", "bilingual_vi_kho"))
        vi_n = sum(1 for x in langs if x in ("vietnamese", "bilingual_vi_kho"))
        lprof = "bilingual_vi_kho" if (kho_n and vi_n) else ("kho_sil" if kho_n else "vietnamese")
        return {
            "doc_type": "pdf_text_vni_koho",
            "language_profile": lprof,
            "recommended_pipeline": "vni_koho_decoder",
            "sample_chars": chars,
            "vni_hits": vni_hits,
        }
    if broken_hits >= 5:
        return {
            "doc_type": "pdf_text_broken_cmap",
            "language_profile": "bilingual_vi_kho",
            "recommended_pipeline": "image_ocr_pipeline",
            "sample_chars": chars,
            "broken_cmap_hits": broken_hits,
        }

    langs = [classify_line_language(ln) for ln in joined.splitlines() if ln.strip()]
    kho_n = sum(1 for x in langs if x in ("kho_sil", "bilingual_vi_kho"))
    vi_n = sum(1 for x in langs if x in ("vietnamese", "bilingual_vi_kho"))
    lprof = "bilingual_vi_kho" if (kho_n and vi_n) else ("kho_sil" if kho_n else "vietnamese")
    return {
        "doc_type": "pdf_text_unicode",
        "language_profile": lprof,
        "recommended_pipeline": "direct_unicode_text",
        "sample_chars": chars,
    }

def preprocess_page_image(img_path: Path, out_path: Path) -> dict:
    """Tiền xử lý ảnh bảo toàn dấu phụ K'Ho (không dùng MedianFilter bào nét, chỉ deskew khi lệch thật >5%)."""
    img = Image.open(img_path).convert("L")
    img = ImageOps.autocontrast(img, cutoff=0.5)

    # Check skew only if rotated angle beats 0.0 deg by > 5% variance gain
    small = img.resize((max(200, img.width // 2), max(200, img.height // 2)))
    base_arr = np.asarray(small, dtype=np.float32)
    base_score = float(np.var(np.mean(base_arr < 180, axis=1)))
    best_angle, best_score = 0.0, base_score
    for deg_x2 in range(-6, 7):
        if deg_x2 == 0:
            continue
        ang = deg_x2 * 0.5
        rot = small.rotate(ang, fillcolor=255)
        arr = np.asarray(rot, dtype=np.float32)
        score = float(np.var(np.mean(arr < 180, axis=1)))
        if score > best_score * 1.05:
            best_score, best_angle = score, ang
    if abs(best_angle) >= 0.5:
        img = img.rotate(best_angle, expand=True, fillcolor=255)

    arr = np.asarray(img, dtype=np.uint8)
    ink = (arr < 185).sum(axis=1) > max(3, int(arr.shape[1] * 0.004))
    lines_bbox = []
    in_line, start_y = False, 0
    for y, has_ink in enumerate(ink):
        if has_ink and not in_line:
            in_line, start_y = True, y
        elif not has_ink and in_line:
            if y - start_y >= 6:
                lines_bbox.append([0, int(start_y), int(arr.shape[1]), int(y)])
            in_line = False
    if in_line and len(ink) - start_y >= 6:
        lines_bbox.append([0, int(start_y), int(arr.shape[1]), int(len(ink))])

    img.save(out_path)
    return {"deskew_angle": best_angle, "line_count_detected": len(lines_bbox), "lines_bbox": lines_bbox[:200]}

def run_tesseract_isolated(img_path: Path, language_profile: str = "auto") -> dict:
    """Chạy Tesseract 5 với cách ly Language Hint: KHÔNG ép -l vie cho tài liệu K'Ho SIL thuần."""
    tess_bin = shutil.which("tesseract")
    if not tess_bin:
        return {"ok": False, "engine": "tesseract_missing", "text": "", "confidence": 0.0}
    # Check available traineddata
    r_lang = sh([tess_bin, "--list-langs"], stdout=PIPE, stderr=PIPE, text=True)
    avail = set(ln.strip() for ln in (r_lang.stdout + "\n" + r_lang.stderr).splitlines() if ln.strip())

    # CRITICAL K'HO SIL RULE: never force Vietnamese-only model onto pure K'Ho SIL
    if language_profile == "kho_sil":
        lang_arg = "kho" if "kho" in avail else "eng"
    elif language_profile == "vietnamese" and "vie" in avail:
        lang_arg = "vie"
    elif "kho" in avail and "vie" in avail:
        lang_arg = "kho+vie"
    elif "vie" in avail and "eng" in avail:
        lang_arg = "eng+vie"
    else:
        lang_arg = "eng"

    with tempfile.TemporaryDirectory() as td:
        out_base = Path(td) / "out"
        r = sh([tess_bin, str(img_path), str(out_base), "-l", lang_arg, "--oem", "1", "--psm", "6", "tsv"], stdout=PIPE, stderr=PIPE, text=True)
        tsv_path = Path(f"{out_base}.tsv")
        words, confs, boxes = [], [], []
        if r.returncode == 0 and tsv_path.is_file():
            for ln in tsv_path.read_text(encoding="utf-8", errors="ignore").splitlines()[1:]:
                parts = ln.split("\t")
                if len(parts) >= 12 and parts[11].strip():
                    words.append(parts[11])
                    try:
                        c = float(parts[10])
                        if c >= 0:
                            confs.append(c)
                    except Exception:
                        pass
                    boxes.append([int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])])
        r_txt = sh([tess_bin, str(img_path), "stdout", "-l", lang_arg, "--oem", "1", "--psm", "6"], stdout=PIPE, stderr=PIPE, text=True)
        text = unicodedata.normalize("NFC", r_txt.stdout or "")
        avg_conf = round(sum(confs) / len(confs), 2) if confs else 0.0
        return {
            "ok": r_txt.returncode == 0,
            "engine": f"tesseract5:{lang_arg}",
            "text": text,
            "confidence": avg_conf,
            "word_boxes_count": len(boxes),
        }

def process_document(
    input_path: Path,
    doc_id: str,
    title: str,
    out_dir: Path,
    max_pages: int = None,
    force_override_approved: bool = False,
) -> dict:
    cls = classify_document(input_path)
    pipe = cls["recommended_pipeline"]
    lprof = cls["language_profile"]
    pages_out = []
    engine_used = pipe

    if pipe == "direct_unicode_text":
        raw_pages = _extract_pdf_text_pages(input_path, max_pages=max_pages)
        for i, txt in enumerate(raw_pages, 1):
            v = validate_text_kho_sil(txt, page_num=i, language_profile=lprof)
            pages_out.append({"page": i, "text": unicodedata.normalize("NFC", txt), "validation": v})
    elif pipe == "vni_koho_decoder":
        raw_pages = _extract_pdf_text_pages(input_path, max_pages=max_pages)
        for i, txt in enumerate(raw_pages, 1):
            dec = decode_vni_koho_safe(txt, is_koho_context=True)
            v = validate_text_kho_sil(dec, page_num=i, language_profile=lprof)
            pages_out.append({"page": i, "text": dec, "validation": v})
    elif pipe == "image_ocr_pipeline":
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            img_list = []
            if input_path.suffix.lower() == ".pdf":
                last_p = str(max_pages) if max_pages else "5"
                sh(["pdftoppm", "-png", "-r", "300", "-f", "1", "-l", last_p, str(input_path), str(tdp / "p")], stdout=PIPE, stderr=PIPE)
                img_list = sorted(tdp.glob("p-*.png"))
            else:
                img_list = [input_path]
            for i, img_p in enumerate(img_list, 1):
                prep_p = tdp / f"prep_{i}.png"
                prep_meta = preprocess_page_image(img_p, prep_p)
                ocr_res = run_tesseract_isolated(prep_p, language_profile=lprof)
                engine_used = ocr_res["engine"]
                v = validate_text_kho_sil(ocr_res["text"], page_num=i, language_profile=lprof)
                pages_out.append({
                    "page": i,
                    "text": ocr_res["text"],
                    "confidence": ocr_res["confidence"],
                    "preprocess": {"deskew_angle": prep_meta["deskew_angle"], "line_count": prep_meta["line_count_detected"]},
                    "validation": v,
                })

    full_text = "\n\n".join(p["text"] for p in pages_out)
    total_flags = sum(p["validation"]["flagged_count"] for p in pages_out)
    state = "NEEDS_HUMAN_REVIEW" if (total_flags > 0 or not full_text.strip()) else "OCR_VALIDATING"
    rec = build_document_record(
        doc_id=doc_id,
        title=title,
        doc_type=cls["doc_type"],
        language_profile=lprof,
        ocr_engine=engine_used,
        raw_text=full_text,
        pages=pages_out,
        state=state,
        source_meta={"input_file": str(input_path.name), "flagged_count": total_flags},
    )
    saved = save_preserved_outputs(rec, out_dir, force_override_approved=force_override_approved)
    rec["storage"] = saved
    return rec
