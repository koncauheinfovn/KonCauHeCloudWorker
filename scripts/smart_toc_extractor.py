#!/usr/bin/env python3
"""
KONCAUHE STUDIO — Smart Hierarchical TOC Extractor (V15.25 PRO)
Phân biệt chuẩn xác Mục lớn (level=1) & Mục nhỏ (level=2) cho sách PDF,
TUYỆT ĐỐI KHÔNG cắt xén nội dung thân bài thành mục lục.

Thứ tự ưu tiên 3 tầng:
  1. PDF Outline / Bookmarks gốc (doc.get_toc)
  2. Trang Mục Lục thật (MỤC LỤC / TABLE OF CONTENTS / NỘI DUNG)
  3. Phân tích cấu trúc cỡ chữ lớn & in đậm (PyMuPDF font-size/bold) + bộ lọc câu thân bài
"""

import json
import re
import statistics
import sys
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

FRONTMATTER_RE = re.compile(
    r"^(lời\s*(tựa|nói\s*đầu|mở\s*đầu|cảm\s*ơn|giới\s*thiệu|kết)|tựa\s*sách|dẫn\s*nhập|giới\s*thiệu|kết\s*luận|phụ\s*lục|thư\s*mục|tài\s*liệu\s*tham\s*khảo|mục\s*lục|preface|foreword|introduction|conclusion|appendix)\b",
    re.IGNORECASE,
)

MAJOR_PREFIX_RE = re.compile(
    r"^(phần|tập|chương|quyển|thiên|truyện\s*số|truyện|kỳ|bài\s*học|part|chapter|book)\s+([0-9ivxlcdm]+|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|thứ\s+\w+)\b"
    r"|^(I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII|XIII|XIV|XV|XVI|XVII|XVIII|XIX|XX)[\.\)\-:\s]+\S",
    re.IGNORECASE,
)

MINOR_PREFIX_RE = re.compile(
    r"^(\d+\.\d+(\.\d+)*[\.\)\s]+|[a-zđ][\.\)]\s+|(tiểu\s*mục|mục\s*nhỏ|đoạn|ý\s*nhỏ)\b)",
    re.IGNORECASE,
)

TOP_NUM_RE = re.compile(r"^(\d{1,3})[\.\)]\s+\S")
PAGE_NUM_ONLY_RE = re.compile(r"^[\-\–\—\s]*(trang|tr\.|page|p\.)?\s*\d{1,4}[\-\–\—\s]*$", re.IGNORECASE)
DIALOGUE_OR_BULLET_RE = re.compile(r'^[\-\–\—\•\*\"“‘\']\s*')
TOC_LINE_WITH_PAGE_RE = re.compile(r"^(.+?)\s*(?:\.{2,}|…+|[\-–—]{2,}|\s{2,})\s*(\d{1,4})\s*$")


def clean_title(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    s = re.sub(r"\s*[\.·…]{3,}\s*\d*\s*$", "", s).strip()
    return s


def is_body_text_noise(text: str) -> bool:
    s = clean_title(text)
    if not s or len(s) < 2:
        return True
    if PAGE_NUM_ONLY_RE.match(s):
        return True
    # Không lọc các đề mục có tiền tố cấu trúc rõ ràng
    if FRONTMATTER_RE.match(s) or MAJOR_PREFIX_RE.match(s) or MINOR_PREFIX_RE.match(s):
        return False
    # Lọc lời thoại / gạch đầu dòng thân bài
    if DIALOGUE_OR_BULLET_RE.match(s):
        return True
    # Lọc dòng bắt đầu bằng chữ thường (câu nối tiếp thân bài)
    if s[0].islower():
        return True
    # Lọc câu văn dài bị cắt từ thân bài
    if len(s) > 125:
        return True
    if len(s) > 55 and s[-1] in ".,;?!" and (s.count(",") >= 1 or s.count(" ") >= 9):
        return True
    if s.count(".") >= 2 and not re.match(r"^\d+\.\d+", s):
        return True
    return False


def classify_level(title: str, explicit_level=None, has_decimal_children=False, in_major_section=False) -> int:
    if explicit_level is not None:
        try:
            lv = int(explicit_level)
            return 1 if lv <= 1 else 2
        except (TypeError, ValueError):
            pass
    s = clean_title(title)
    if FRONTMATTER_RE.match(s) or MAJOR_PREFIX_RE.match(s):
        return 1
    if MINOR_PREFIX_RE.match(s):
        return 2
    if TOP_NUM_RE.match(s):
        return 1 if (has_decimal_children or not in_major_section) else 2
    letters = [c for c in s if c.isalpha()]
    if letters and len(s) <= 85 and all(c.isupper() for c in letters):
        return 1
    return 2 if in_major_section else 1


def finalize_entries(raw_entries, method: str):
    filtered_noise = 0
    cleaned = []
    seen = set()
    has_decimal = any(re.match(r"^\d+\.\d+", clean_title(e.get("title", ""))) for e in raw_entries)

    for e in raw_entries:
        title = clean_title(e.get("title", ""))
        if is_body_text_noise(title):
            filtered_noise += 1
            continue
        key = (title.lower(), e.get("page"))
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(
            {
                "title": title,
                "page": e.get("page"),
                "explicit_level": e.get("level"),
                "x0": e.get("x0"),
            }
        )

    # Nếu có tọa độ x0 từ trang mục lục, phân cấp dựa trên thụt lề tương đối
    x_vals = [c["x0"] for c in cleaned if isinstance(c.get("x0"), (int, float))]
    base_x = min(x_vals) if x_vals else None

    result = []
    current_major = ""
    major_count = 0
    minor_count = 0

    for c in cleaned:
        exp_lv = c.get("explicit_level")
        if exp_lv is None and base_x is not None and isinstance(c.get("x0"), (int, float)):
            if c["x0"] - base_x >= 14.0 and not MAJOR_PREFIX_RE.match(c["title"]) and not FRONTMATTER_RE.match(c["title"]):
                exp_lv = 2

        lv = classify_level(
            c["title"],
            explicit_level=exp_lv,
            has_decimal_children=has_decimal,
            in_major_section=bool(current_major),
        )
        if lv == 1:
            current_major = c["title"]
            major_count += 1
            parent = ""
            kind = "major"
        else:
            minor_count += 1
            parent = current_major
            kind = "minor"

        item = {
            "title": c["title"],
            "level": lv,
            "kind": kind,
            "parent": parent,
        }
        if c.get("page"):
            item["page"] = int(c["page"])
        result.append(item)

    return {
        "method": method,
        "total": len(result),
        "major_count": major_count,
        "minor_count": minor_count,
        "filtered_noise": filtered_noise,
        "toc_entries": result,
    }


def extract_from_toc_pages(doc):
    total_pages = len(doc)
    candidate_indices = list(range(min(15, total_pages))) + list(
        range(max(min(15, total_pages), total_pages - 10), total_pages)
    )
    toc_header_re = re.compile(r"^\s*(mục\s*lục|table\s+of\s+contents|contents|bảng\s*mục\s*lục)\s*$", re.IGNORECASE)
    found_pages = []
    for pno in candidate_indices:
        text = doc[pno].get_text("text") or ""
        first_lines = [ln.strip() for ln in text.splitlines()[:8] if ln.strip()]
        if any(toc_header_re.match(ln) for ln in first_lines):
            found_pages.append(pno)
            # Kiểm tra thêm các trang mục lục nối tiếp ngay sau đó
            nxt = pno + 1
            while nxt < total_pages and nxt not in found_pages and len(found_pages) < 12:
                nt = doc[nxt].get_text("text") or ""
                hits = sum(1 for ln in nt.splitlines() if TOC_LINE_WITH_PAGE_RE.match(ln.strip()))
                if hits >= 3:
                    found_pages.append(nxt)
                    nxt += 1
                else:
                    break

    if not found_pages:
        return []

    entries = []
    for pno in sorted(set(found_pages)):
        blocks = doc[pno].get_text("dict").get("blocks", [])
        for blk in blocks:
            for line in blk.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                line_text = "".join(sp.get("text", "") for sp in spans).strip()
                if not line_text or toc_header_re.match(line_text):
                    continue
                m = TOC_LINE_WITH_PAGE_RE.match(line_text)
                if m:
                    t = clean_title(m.group(1))
                    pg = int(m.group(2))
                    if 1 <= pg <= total_pages + 20:
                        entries.append({"title": t, "page": pg, "x0": spans[0]["bbox"][0]})
    return entries


def extract_from_font_hierarchy(doc):
    sizes = []
    line_records = []
    for pno in range(len(doc)):
        blocks = doc[pno].get_text("dict").get("blocks", [])
        for blk in blocks:
            for line in blk.get("lines", []):
                spans = [sp for sp in line.get("spans", []) if sp.get("text", "").strip()]
                if not spans:
                    continue
                txt = clean_title("".join(sp.get("text", "") for sp in spans))
                if not txt:
                    continue
                max_sz = max(float(sp.get("size", 0)) for sp in spans)
                is_bold = any(
                    bool(int(sp.get("flags", 0)) & 16) or "bold" in str(sp.get("font", "")).lower()
                    for sp in spans
                )
                if len(txt) >= 25:
                    sizes.append(round(max_sz, 1))
                line_records.append((pno + 1, txt, max_sz, is_bold))

    body_size = statistics.median(sizes) if sizes else 11.5
    major_thresh = body_size * 1.28
    minor_thresh = body_size * 1.12

    entries = []
    for pg, txt, sz, is_bold in line_records:
        if is_body_text_noise(txt):
            continue
        if sz >= major_thresh:
            entries.append({"title": txt, "page": pg, "level": 1})
        elif (sz >= minor_thresh and is_bold) or (is_bold and (MAJOR_PREFIX_RE.match(txt) or MINOR_PREFIX_RE.match(txt) or FRONTMATTER_RE.match(txt))):
            lv = 1 if (MAJOR_PREFIX_RE.match(txt) or FRONTMATTER_RE.match(txt)) else 2
            entries.append({"title": txt, "page": pg, "level": lv})
    return entries


def extract_smart_toc(pdf_path: str):
    if fitz is None:
        return {"error": "PyMuPDF (fitz) chưa được cài đặt", "toc_entries": []}
    p = Path(pdf_path)
    if not p.exists():
        return {"error": f"Không tìm thấy tệp: {pdf_path}", "toc_entries": []}

    doc = fitz.open(str(p))
    try:
        # Tầng 1: PDF Outline / Bookmarks gốc
        outline = doc.get_toc(simple=True) or []
        if len(outline) >= 2:
            raw = [{"level": lv, "title": t, "page": pg} for lv, t, pg in outline]
            return finalize_entries(raw, "pdf_outline")

        # Tầng 2: Trang Mục Lục thật
        toc_page_entries = extract_from_toc_pages(doc)
        if len(toc_page_entries) >= 2:
            return finalize_entries(toc_page_entries, "toc_page")

        # Tầng 3: Phân tích cỡ chữ + in đậm + lọc câu thân bài
        font_entries = extract_from_font_hierarchy(doc)
        return finalize_entries(font_entries, "font_hierarchy")
    finally:
        doc.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Thiếu đường dẫn tệp PDF"}, ensure_ascii=False))
        sys.exit(1)
    res = extract_smart_toc(sys.argv[1])
    print(json.dumps(res, ensure_ascii=False, indent=2))
