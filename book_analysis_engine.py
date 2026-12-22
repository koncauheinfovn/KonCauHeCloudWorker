"""KONCAUHE Smart Book Library — Full-Book Multi-Format Reader, Gemini Analyzer & Hierarchical TOC Builder."""
import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

import kho_ocr_engine
import kho_orthography_validator

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

HEADING_PATTERNS = [
    ("part", re.compile(r"^\s*(PHẦN|PART|TẬP)\s+([IVXLCDM]+|\d+)\b.*$", re.I)),
    ("chapter", re.compile(r"^\s*(CHƯƠNG|CHAPTER|BÀI|TRUYỆN|SỐ|KỲ)\s+([IVXLCDM]+|\d+)\b.*$", re.I)),
    ("appendix", re.compile(r"^\s*(PHỤ\s+LỤC|APPENDIX|TÀI\s+LIỆU\s+THAM\s+KHẢO|THƯ\s+MỤC|KẾT\s+LUẬN|LỜI\s+NÓI\s+ĐẦU|LỜI\s+NGỎ|LỜI\s+TỰA|LỜI\s+GIỚI\s+THIỆU|MỤC\s+LỤC)\b.*$", re.I)),
    ("section", re.compile(r"^\s*(\d+\.\d+(?:\.\d+)?)\s+\S+.*$")),
]

KHO_SIGNATURES = ("ñ", "Ñ", "ƀ", "Ƀ", "ơ̆", "ư̆", "ê̆", "ŏ", "ĭ", "ŭ", "ĕ", "Yàng", "K'Ho", "K’Ho", "Jơbau", "Sre", "Mạ", "Cil", "M'Nông")


def _read_env_gemini_key() -> str:
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if k:
        return k
    env_p = Path(__file__).resolve().parent / ".env"
    if env_p.exists():
        for ln in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.strip().startswith("GEMINI_API_KEY="):
                return ln.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def extract_pages_multi_format(file_path: Path) -> Dict[str, Any]:
    """Reads PDF, DOCX, EPUB, or TXT into normalized page list with text-layer diagnostics."""
    p = Path(file_path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        info = kho_ocr_engine.classify_document(p, sample_pages=5)
        raw_pages = kho_ocr_engine._extract_pdf_text_pages(p)
        pages = []
        for idx, txt in enumerate(raw_pages, 1):
            pages.append({
                "page_num": idx,
                "raw_text": txt or "",
                "has_good_text": bool(txt and len(txt.strip()) >= 40 and not info.get("is_broken_cmap") and not info.get("is_vni")),
            })
        return {
            "format": "pdf",
            "total_pages": len(pages),
            "classification": info,
            "pages": pages,
        }

    if ext == ".docx":
        paras = []
        with zipfile.ZipFile(p, "r") as z:
            xml_bytes = z.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        for para in root.findall(".//w:p", ns):
            texts = [t.text for t in para.findall(".//w:t", ns) if t.text]
            line = "".join(texts).strip()
            if line:
                paras.append(unicodedata.normalize("NFC", line))
        # Group into ~35 paragraphs per logical page
        pages = []
        chunk_sz = 35
        for i in range(0, max(1, len(paras)), chunk_sz):
            chunk = "\n".join(paras[i:i + chunk_sz])
            pages.append({"page_num": len(pages) + 1, "raw_text": chunk, "has_good_text": True})
        return {"format": "docx", "total_pages": len(pages), "classification": {"doc_type": "docx_clean"}, "pages": pages}

    if ext == ".epub":
        pages = []
        with zipfile.ZipFile(p, "r") as z:
            xhtmls = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
            for idx, name in enumerate(xhtmls, 1):
                raw = z.read(name).decode("utf-8", errors="ignore")
                clean = re.sub(r"<[^>]+>", "\n", raw)
                clean = re.sub(r"\n{2,}", "\n", clean).strip()
                if clean:
                    pages.append({"page_num": idx, "raw_text": unicodedata.normalize("NFC", clean), "has_good_text": True})
        return {"format": "epub", "total_pages": len(pages), "classification": {"doc_type": "epub_clean"}, "pages": pages}

    # Plain text / markdown fallback
    txt = unicodedata.normalize("NFC", p.read_text(encoding="utf-8", errors="replace"))
    lines = txt.splitlines()
    pages = []
    for i in range(0, max(1, len(lines)), 50):
        pages.append({"page_num": len(pages) + 1, "raw_text": "\n".join(lines[i:i + 50]), "has_good_text": True})
    return {"format": ext.lstrip(".") or "txt", "total_pages": len(pages), "classification": {"doc_type": "text_clean"}, "pages": pages}


def detect_language_profile(pages: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    sample = "\n".join((pg.get("raw_text") or "")[:600] for pg in pages[:25])
    found = []
    if any(sig in sample for sig in ("ñ", "Ñ", "ƀ", "Ƀ", "ơ̆", "ư̆", "ê̆", "K'Ho", "K’Ho", "Jơbau")):
        found.append("kho_sil")
    if re.search(r"\b(Mạ|Châu Mạ)\b", sample):
        found.append("ma")
    if re.search(r"\bSre\b", sample):
        found.append("sre")
    if re.search(r"\b(Cil|CIL)\b", sample):
        found.append("cil")
    if re.search(r"\b(M'Nông|M’Nông|Mnông)\b", sample):
        found.append("mnong")
    if re.search(r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", sample, re.I):
        found.append("vi")
    if not found:
        found.append("other")
    if "kho_sil" in found and "vi" in found:
        return "bilingual_vi_kho", found
    return found[0], found


def _extract_structural_headings(pages: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """Scans ALL pages to detect original TOC vs reconstructed hierarchical headings."""
    has_printed_toc = False
    nodes = []
    seen_keys = set()
    for pg in pages:
        pnum = int(pg["page_num"])
        text = pg.get("raw_text") or ""
        for raw_ln in text.splitlines()[:45]:
            ln = re.sub(r"\s+", " ", raw_ln).strip()
            if not ln or len(ln) < 3 or len(ln) > 140:
                continue
            if re.match(r"^(MỤC\s+LỤC|TABLE\s+OF\s+CONTENTS)\b", ln, re.I):
                has_printed_toc = True
            for level, rx in HEADING_PATTERNS:
                if rx.match(ln):
                    key = (level, ln.lower())
                    if key not in seen_keys:
                        seen_keys.add(key)
                        nodes.append({
                            "id": f"SEC_{len(nodes)+1:04d}",
                            "level": level,
                            "title": ln,
                            "toc_origin": "original_author_toc" if has_printed_toc else "system_reconstructed_toc",
                            "page_start": pnum,
                            "page_end": pnum,
                            "ocr_status": "pending",
                            "validation_status": "pending",
                            "approval_status": "pending",
                            "text_path": "",
                        })
                    break

    total_pages = len(pages)
    if not nodes and total_pages > 0:
        # Fallback reconstructed blocks every 15 pages
        step = max(1, min(15, total_pages))
        for start in range(1, total_pages + 1, step):
            end = min(total_pages, start + step - 1)
            nodes.append({
                "id": f"SEC_{len(nodes)+1:04d}",
                "level": "chapter",
                "title": f"Phần tái dựng trang {start}–{end}",
                "toc_origin": "system_reconstructed_toc",
                "page_start": start,
                "page_end": end,
                "ocr_status": "pending",
                "validation_status": "pending",
                "approval_status": "pending",
                "text_path": "",
            })
        return "system_reconstructed_toc", nodes

    # Compute page_end sequentially across the entire book
    for i, node in enumerate(nodes):
        if i + 1 < len(nodes):
            nxt = int(nodes[i + 1]["page_start"])
            node["page_end"] = max(int(node["page_start"]), nxt - 1 if nxt > int(node["page_start"]) else nxt)
        else:
            node["page_end"] = total_pages
    origin = "original_author_toc" if has_printed_toc else "system_reconstructed_toc"
    return origin, nodes


def _call_gemini_chunk_analysis(
    title: str,
    chunk_idx: int,
    total_chunks: int,
    page_start: int,
    page_end: int,
    chunk_text: str,
    api_key: str,
) -> Optional[Dict[str, Any]]:
    if not api_key or not chunk_text.strip():
        return None
    prompt = (
        f"Bạn đang phân tích toàn bộ cuốn sách '{title}' (phần {chunk_idx}/{total_chunks}, trang {page_start}-{page_end}). "
        "KHÔNG tóm tắt rút gọn, KHÔNG tự sửa từ tiếng K'Ho SIL. "
        "Hãy trả về duy nhất JSON hợp lệ gồm: "
        '{"author_guess": "", "has_original_toc": false, "headings": [{"level": "part|chapter|section|appendix", "title": "...", "page": 1, "is_original_title": true}]} '
        f"từ nội dung sau:\n\n{chunk_text[:12000]}"
    )
    try:
        resp = requests.post(
            f"{GEMINI_ENDPOINT}?key={api_key}",
            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1}},
            timeout=25,
        )
        if resp.status_code != 200:
            return None
        cand = resp.json().get("candidates", [{}])[0]
        txt = cand.get("content", {}).get("parts", [{}])[0].get("text", "")
        m = re.search(r"\{.*\}", txt, re.S)
        if m:
            return json.loads(m.group(0))
    except Exception:
        return None
    return None


def analyze_book_full(
    file_path: Path,
    title: str,
    use_gemini: bool = True,
    chunk_pages: int = 30,
    gemini_rate_delay: float = 1.2,
) -> Dict[str, Any]:
    """Full-book structural analysis across ALL pages (chunked for long books)."""
    extracted = extract_pages_multi_format(Path(file_path))
    pages = extracted["pages"]
    total_pages = extracted["total_pages"]
    lang_profile, detected_langs = detect_language_profile(pages)
    toc_origin, chapters = _extract_structural_headings(pages)
    _btk = re.sub(r"[^a-z0-9à-ỹ]+", "", unicodedata.normalize("NFC", str(title or "")).lower().replace("thể", ""))
    chapters = [c for c in chapters if not (_btk and re.sub(r"[^a-z0-9à-ỹ]+", "", unicodedata.normalize("NFC", str(c.get("title", ""))).lower().replace("thể", "")) == _btk)]  # book_title_key guard

    author_detected = ""
    gemini_chunks_used = 0
    api_key = _read_env_gemini_key() if use_gemini else ""

    if api_key and total_pages > 0:
        total_chunks = (total_pages + chunk_pages - 1) // chunk_pages
        ai_headings = []
        for ci in range(total_chunks):
            p_start = ci * chunk_pages + 1
            p_end = min(total_pages, (ci + 1) * chunk_pages)
            chunk_text = "\n".join(
                f"[Trang {pg['page_num']}]\n{(pg.get('raw_text') or '')[:800]}"
                for pg in pages[p_start - 1:p_end]
            )
            res = _call_gemini_chunk_analysis(title, ci + 1, total_chunks, p_start, p_end, chunk_text, api_key)
            if res:
                gemini_chunks_used += 1
                if not author_detected and res.get("author_guess"):
                    author_detected = str(res["author_guess"]).strip()
                for h in res.get("headings") or []:
                    if isinstance(h, dict) and h.get("title"):
                        ai_headings.append({
                            "id": f"AI_{len(ai_headings)+1:04d}",
                            "level": h.get("level") or "chapter",
                            "title": str(h["title"]).strip(),
                            "toc_origin": "original_author_toc" if h.get("is_original_title") else "system_reconstructed_toc",
                            "page_start": int(h.get("page") or p_start),
                            "page_end": p_end,
                            "ocr_status": "pending",
                            "validation_status": "pending",
                            "approval_status": "pending",
                            "text_path": "",
                        })
            if ci + 1 < total_chunks and gemini_rate_delay > 0:
                time.sleep(gemini_rate_delay)
        # Never overwrite original author headings with AI guesses; only enrich if deterministic found reconstructed fallback
        if ai_headings and toc_origin == "system_reconstructed_toc" and len(chapters) <= 2:
            chapters = ai_headings

    # Build hierarchical tree (Book -> Part -> Chapter -> Section)
    tree = []
    cur_part = None
    cur_ch = None
    for node in chapters:
        lvl = node.get("level", "chapter")
        item = dict(node, children=[])
        if lvl == "part":
            tree.append(item)
            cur_part = item
            cur_ch = None
        elif lvl in ("chapter", "appendix"):
            if cur_part:
                cur_part["children"].append(item)
            else:
                tree.append(item)
            cur_ch = item
        else:
            if cur_ch:
                cur_ch["children"].append(item)
            elif cur_part:
                cur_part["children"].append(item)
            else:
                tree.append(item)

    return {
        "title": title,
        "author": author_detected,
        "format": extracted["format"],
        "classification": extracted["classification"],
        "language_profile": lang_profile,
        "detected_languages": detected_langs,
        "total_pages": total_pages,
        "toc_origin": toc_origin,
        "chapters": chapters,
        "hierarchical_toc": tree,
        "gemini_chunks_analyzed": gemini_chunks_used,
        "pages": pages,
    }


# [KONCAUHE_HEADING_VS_BODY_V1]
_TOC_LEADER_RX = re.compile(r"(?:\.{2,}|…|\s{3,})\s*\d+\s*$")
_NARRATIVE_AFTER_UNIT_RX = re.compile(
    r"^(?:CHƯƠNG|PHẦN|BÀI|MỤC|TẬP)\s+(?:[IVXLCDM]+|\d+)\s+(?:này|đó|trước|sau|đã|sẽ|đang|cho\s+thấy|trình\s+bày|nói\s+về|kể\s+về|là\s+một|giúp|làm\s+rõ)\b",
    re.I,
)

def is_toc_listing_line(line: str) -> bool:
    ln = re.sub(r"\s+", " ", str(line or "")).strip()
    if not ln:
        return False
    return bool(_TOC_LEADER_RX.search(ln))

def is_true_heading_line(line: str, level: str = "") -> bool:
    """Strictly distinguishes true structural headings (đề mục) from body prose (nội dung)."""
    ln = re.sub(r"\s+", " ", str(line or "")).strip()
    if not ln or len(ln) < 3 or len(ln) > 120:
        return False
    # Reject dialogue, bullet prose, footnotes, and printed TOC dotted-leader lines
    if ln[0] in ('"', '“', '”', '‘', '’', '-', '–', '—', '•', '*'):
        return False
    if is_toc_listing_line(ln):
        return False
    words = ln.split()
    if len(words) > 18:
        return False
    # Reject narrative body sentences starting with "Chương 1 này trình bày..."
    if _NARRATIVE_AFTER_UNIT_RX.match(ln) and not ln.isupper():
        return False
    # Reject prose sentences ending in period/semicolon/comma/question/exclamation (unless short uppercase/numbered)
    if ln[-1] in (".", ";", ",", "?", "!") and (len(words) > 10 or len(ln) > 55) and not ln.isupper():
        return False
    # Reject lowercase-heavy multi-clause sentences with commas (typical body prose, not headings)
    if ln.count(",") >= 2 and not ln.isupper():
        return False
    return True

def _extract_structural_headings(pages):
    """Scans ALL pages separating printed TOC listing lines from true in-body headings."""
    has_printed_toc = False
    printed_toc_lines = []
    nodes = []
    seen_keys = set()
    for pg in pages:
        pnum = int(pg["page_num"])
        text = pg.get("raw_text") or ""
        page_lines = [re.sub(r"\s+", " ", r).strip() for r in text.splitlines() if r.strip()]
        is_toc_page = any(re.match(r"^(MỤC\s+LỤC|TABLE\s+OF\s+CONTENTS)\b", x, re.I) for x in page_lines[:8])
        if is_toc_page:
            has_printed_toc = True
        for ln in page_lines[:55]:
            if is_toc_listing_line(ln):
                has_printed_toc = True
                printed_toc_lines.append({"page": pnum, "line": ln})
                continue
            if re.match(r"^(MỤC\s+LỤC|TABLE\s+OF\s+CONTENTS)\b", ln, re.I):
                has_printed_toc = True
                continue
            for level, rx in HEADING_PATTERNS:
                if rx.match(ln) and is_true_heading_line(ln, level=level):
                    key = (level, ln.lower())
                    if key not in seen_keys:
                        seen_keys.add(key)
                        nodes.append({
                            "id": f"SEC_{len(nodes)+1:04d}",
                            "level": level,
                            "title": ln,
                            "heading": ln,
                            "toc_origin": "original_author_toc" if has_printed_toc else "system_reconstructed_toc",
                            "page_start": pnum,
                            "page_end": pnum,
                            "ocr_status": "pending",
                            "validation_status": "pending",
                            "approval_status": "pending",
                            "text_path": "",
                            "json_path": "",
                        })
                    break

    total_pages = len(pages)
    if not nodes and total_pages > 0:
        step = max(1, min(15, total_pages))
        for start in range(1, total_pages + 1, step):
            end = min(total_pages, start + step - 1)
            t = f"Phần tái dựng trang {start}–{end}"
            nodes.append({
                "id": f"SEC_{len(nodes)+1:04d}",
                "level": "chapter",
                "title": t,
                "heading": t,
                "toc_origin": "system_reconstructed_toc",
                "page_start": start,
                "page_end": end,
                "ocr_status": "pending",
                "validation_status": "pending",
                "approval_status": "pending",
                "text_path": "",
                "json_path": "",
            })
        return "system_reconstructed_toc", nodes

    for i, node in enumerate(nodes):
        if i + 1 < len(nodes):
            nxt = int(nodes[i + 1]["page_start"])
            node["page_end"] = max(int(node["page_start"]), nxt - 1 if nxt > int(node["page_start"]) else nxt)
        else:
            node["page_end"] = total_pages
    origin = "original_author_toc" if has_printed_toc else "system_reconstructed_toc"
    return origin, nodes

