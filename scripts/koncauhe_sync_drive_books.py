#!/usr/bin/env python3
"""Quét ĐỘNG toàn bộ sách PDF/DOCX trên Google Drive (KHÔNG gắn cứng ID thư mục) -> data/books/registry.json."""
import glob, json, os, re, shutil
from datetime import datetime, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

REPO = "/home/its/KonCauHeAuto"
REG_PATH = os.path.join(REPO, "data", "books", "registry.json")
DOCS_REG = os.path.join(REPO, "docs", "data", "books", "registry.json")

def find_drive_token():
    paths = (
        glob.glob(os.path.join(REPO, "*token*.json"))
        + glob.glob(os.path.join(REPO, "**", "*token*.json"), recursive=True)
        + glob.glob(os.path.expanduser("~/.config/koncauhe/*token*.json"))
    )
    seen = set()
    for c in paths:
        if c in seen or not os.path.isfile(c):
            continue
        seen.add(c)
        try:
            d = json.load(open(c, "r", encoding="utf-8"))
            scopes = " ".join(d.get("scopes", []) if isinstance(d.get("scopes"), list) else [str(d.get("scope", ""))])
            if "googleapis.com/auth/drive" in scopes:
                return c
        except Exception:
            continue
    raise FileNotFoundError("Không tìm thấy OAuth token có quyền Google Drive")

def main():
    tok = find_drive_token()
    creds = Credentials.from_authorized_user_file(tok)
    svc = build("drive", "v3", credentials=creds, cache_discovery=False)

    old_reg = json.load(open(REG_PATH, "r", encoding="utf-8")) if os.path.exists(REG_PATH) else {"books": []}
    preserved = {}
    for b in old_reg.get("books", []):
        if b.get("json_path") or b.get("total_entries", 0) > 0:
            if b.get("drive_file_id"):
                preserved[b["drive_file_id"]] = b
            preserved[b.get("book_title", "").strip().lower()] = b

    folder_names = {}
    pt = None
    while True:
        r = svc.files().list(
            q="mimeType = 'application/vnd.google-apps.folder' and trashed = false",
            fields="nextPageToken, files(id, name)",
            pageSize=500, pageToken=pt
        ).execute()
        for f in r.get("files", []):
            folder_names[f["id"]] = f["name"]
        pt = r.get("nextPageToken")
        if not pt:
            break

    books, seen_ids, pt = [], set(), None
    while True:
        r = svc.files().list(
            q="trashed = false and (mimeType = 'application/pdf' or mimeType = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')",
            fields="nextPageToken, files(id, name, mimeType, size, parents, webViewLink, modifiedTime)",
            pageSize=500, pageToken=pt
        ).execute()
        for item in r.get("files", []):
            did = item["id"]
            if did in seen_ids:
                continue
            seen_ids.add(did)
            name = item["name"]
            title = os.path.splitext(name)[0].strip()
            parents = item.get("parents") or []
            folder_label = folder_names.get(parents[0], "Google Drive") if parents else "Google Drive"
            meta = preserved.get(did) or preserved.get(title.lower()) or {}
            slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:55] or f"drv_{did[:8]}"
            books.append({
                "book_id": meta.get("book_id") or f"drv_{slug}",
                "book_title": meta.get("book_title") or title,
                "author": meta.get("author") or "Google Drive",
                "folder": folder_label,
                "drive_file_id": did,
                "drive_url": item.get("webViewLink", f"https://drive.google.com/file/d/{did}/view"),
                "source_path": meta.get("source_path") or f"gdrive://{did}/{name}",
                "ext": os.path.splitext(name)[1].lstrip(".").upper() or "PDF",
                "total_pages": meta.get("total_pages", 0),
                "total_entries": meta.get("total_entries", 0),
                "total_ky": meta.get("total_ky", 0),
                "json_path": meta.get("json_path", ""),
                "modified_time": item.get("modifiedTime", "")
            })
        pt = r.get("nextPageToken")
        if not pt:
            break

    books.sort(key=lambda x: (0 if x.get("total_entries", 0) > 0 else 1, x.get("book_title", "").lower()))
    out = {"updated_at": datetime.now(timezone.utc).isoformat(), "source": "google_drive_live_api", "total": len(books), "books": books}
    os.makedirs(os.path.dirname(REG_PATH), exist_ok=True)
    json.dump(out, open(REG_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.makedirs(os.path.dirname(DOCS_REG), exist_ok=True)
    shutil.copy2(REG_PATH, DOCS_REG)
    print(f"[DRIVE-LIVE-SCAN] Folders={len(folder_names)} | Books={len(books)}")

if __name__ == "__main__":
    main()
