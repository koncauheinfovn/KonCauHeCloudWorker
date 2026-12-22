"""KONCAUHE Smart Book Library — Manifest, 16-State Lifecycle, Isolated Storage & Drive Sync."""
import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

ALGO_VERSION = "smart-book-library-v1.0"

BOOK_STATES = (
    "BOOK_IMPORTED",
    "BOOK_ANALYZING",
    "TOC_GENERATING",
    "OCR_QUEUED",
    "OCR_PROCESSING",
    "OCR_VALIDATING",
    "NEEDS_HUMAN_REVIEW",
    "TEXT_APPROVED",
    "READY_FOR_AUDIO",
    "AUDIO_PROCESSING",
    "AUDIO_COMPLETED",
    "READY_FOR_RENDER",
    "RENDER_PROCESSING",
    "COMPLETED",
    "FAILED",
    "PAUSED",
)

BOOK_SUBDIRS = (
    "00_ORIGINAL",
    "01_BOOK_ANALYSIS",
    "02_TABLE_OF_CONTENTS",
    "03_OCR_RAW",
    "04_OCR_CLEAN",
    "05_CHAPTERS",
    "06_VALIDATION",
    "07_APPROVED_TEXT",
    "08_AUDIO",
    "09_RENDER",
)


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_str(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def slugify_title(title: str, max_len: int = 40) -> str:
    s = unicodedata.normalize("NFKD", str(title or "UNTITLED"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()
    return (s or "BOOK")[:max_len]


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}.{time.time_ns()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class BookManifestManager:
    def __init__(self, root_dir: Optional[Path] = None):
        base = Path(root_dir) if root_dir else Path(__file__).resolve().parent / "data" / "library"
        self.root_dir = base
        self.library_dir = base / "KONCAUHE_LIBRARY"
        self.master_index_path = base / "LIBRARY_MASTER_INDEX.json"
        self.library_dir.mkdir(parents=True, exist_ok=True)
        if not self.master_index_path.exists():
            _atomic_write_json(
                self.master_index_path,
                {"schema": ALGO_VERSION, "updated_at": now_iso(), "next_seq": 1, "books": {}},
            )

    def load_master_index(self) -> Dict[str, Any]:
        if not self.master_index_path.exists():
            return {"schema": ALGO_VERSION, "updated_at": now_iso(), "next_seq": 1, "books": {}}
        try:
            return json.loads(self.master_index_path.read_text(encoding="utf-8"))
        except Exception:
            return {"schema": ALGO_VERSION, "updated_at": now_iso(), "next_seq": 1, "books": {}}

    def save_master_index(self, idx: Dict[str, Any]) -> None:
        idx["updated_at"] = now_iso()
        _atomic_write_json(self.master_index_path, idx)

    def find_existing_book_id(self, drive_file_id: str = "", source_sha256: str = "", source_path: str = "") -> Optional[str]:
        idx = self.load_master_index()
        books = idx.get("books") or {}
        for bid, meta in books.items():
            if drive_file_id and meta.get("drive_file_id") == drive_file_id:
                return bid
            if source_sha256 and meta.get("source_sha256") == source_sha256:
                return bid
            if source_path and not drive_file_id and meta.get("source_path") == str(source_path):
                return bid
        return None

    def register_book(
        self,
        title: str,
        source_path: Optional[Path] = None,
        drive_file_id: str = "",
        author: str = "",
        language_profile: str = "auto",
        cover_url: str = "",
    ) -> Dict[str, Any]:
        file_hash = sha256_file(Path(source_path)) if (source_path and Path(source_path).exists()) else ""
        existing_id = self.find_existing_book_id(
            drive_file_id=drive_file_id,
            source_sha256=file_hash,
            source_path=str(source_path) if source_path else "",
        )
        idx = self.load_master_index()
        if existing_id:
            manifest = self.load_manifest(existing_id)
            if manifest:
                old_hash = manifest.get("source_sha256", "")
                if file_hash and old_hash and file_hash != old_hash:
                    manifest["source_changed"] = True
                    manifest["needs_recheck"] = True
                    manifest["previous_source_sha256"] = old_hash
                    manifest["source_sha256"] = file_hash
                    self.append_audit(existing_id, "SOURCE_FILE_CHANGED", {"old": old_hash[:12], "new": file_hash[:12]})
                    self.save_manifest(manifest)
                return manifest

        seq = int(idx.get("next_seq") or 1)
        book_id = f"BOOK_{seq:06d}"
        folder_name = f"{book_id}_{slugify_title(title)}"
        book_dir = self.library_dir / folder_name
        for sub in BOOK_SUBDIRS:
            (book_dir / sub).mkdir(parents=True, exist_ok=True)

        ext = Path(source_path).suffix.lower().lstrip(".") if source_path else "pdf"
        manifest = {
            "book_id": book_id,
            "folder_name": folder_name,
            "book_dir": str(book_dir),
            "drive_folder_id": "",
            "drive_file_id": drive_file_id,
            "title": str(title or "Untitled").strip(),
            "author": str(author or "").strip(),
            "cover_url": cover_url,
            "source_file": str(source_path) if source_path else "",
            "source_format": ext,
            "source_sha256": file_hash,
            "source_changed": False,
            "needs_recheck": False,
            "language_profile": language_profile,
            "detected_languages": [],
            "total_pages": 0,
            "ocr_pages_done": 0,
            "ocr_version": 0,
            "toc_origin": "",
            "toc": [],
            "chapters": [],
            "state": "BOOK_IMPORTED",
            "ocr_status": "pending",
            "validation_status": "pending",
            "approval_status": "pending",
            "page_states": {},
            "started_at": now_iso(),
            "completed_at": "",
            "updated_at": now_iso(),
            "algorithm_version": ALGO_VERSION,
            "output_files": {},
            "errors": [],
            "resume_info": {"last_completed_page": 0, "interrupted_count": 0},
        }
        self.save_manifest(manifest)
        idx["next_seq"] = seq + 1
        idx.setdefault("books", {})[book_id] = {
            "book_id": book_id,
            "folder_name": folder_name,
            "title": manifest["title"],
            "author": manifest["author"],
            "drive_file_id": drive_file_id,
            "drive_folder_id": "",
            "source_path": str(source_path) if source_path else "",
            "source_sha256": file_hash,
            "state": manifest["state"],
            "total_pages": 0,
            "ocr_pages_done": 0,
            "chapters_count": 0,
            "updated_at": now_iso(),
        }
        self.save_master_index(idx)
        self.append_audit(book_id, "BOOK_REGISTERED", {"folder": folder_name, "format": ext})
        return manifest

    def get_book_dir(self, book_id: str) -> Optional[Path]:
        idx = self.load_master_index()
        meta = (idx.get("books") or {}).get(book_id)
        if meta and meta.get("folder_name"):
            return self.library_dir / meta["folder_name"]
        for p in self.library_dir.glob(f"{book_id}_*"):
            if p.is_dir():
                return p
        return None

    def load_manifest(self, book_id: str) -> Optional[Dict[str, Any]]:
        bdir = self.get_book_dir(book_id)
        if not bdir:
            return None
        mp = bdir / "BOOK_MANIFEST.json"
        if not mp.exists():
            return None
        try:
            return json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            return None

    def save_manifest(self, manifest: Dict[str, Any]) -> None:
        book_id = manifest["book_id"]
        bdir = Path(manifest.get("book_dir") or self.get_book_dir(book_id))
        bdir.mkdir(parents=True, exist_ok=True)
        manifest["updated_at"] = now_iso()
        _atomic_write_json(bdir / "BOOK_MANIFEST.json", manifest)
        idx = self.load_master_index()
        entry = idx.setdefault("books", {}).setdefault(book_id, {"book_id": book_id})
        entry.update({
            "folder_name": manifest.get("folder_name", bdir.name),
            "title": manifest.get("title", ""),
            "author": manifest.get("author", ""),
            "drive_file_id": manifest.get("drive_file_id", ""),
            "drive_folder_id": manifest.get("drive_folder_id", ""),
            "source_sha256": manifest.get("source_sha256", ""),
            "state": manifest.get("state", "BOOK_IMPORTED"),
            "ocr_status": manifest.get("ocr_status", "pending"),
            "validation_status": manifest.get("validation_status", "pending"),
            "approval_status": manifest.get("approval_status", "pending"),
            "total_pages": int(manifest.get("total_pages") or 0),
            "ocr_pages_done": int(manifest.get("ocr_pages_done") or 0),
            "chapters_count": len(manifest.get("chapters") or []),
            "language_profile": manifest.get("language_profile", "auto"),
            "updated_at": manifest["updated_at"],
        })
        self.save_master_index(idx)

    def transition_state(self, book_id: str, new_state: str, note: str = "") -> Dict[str, Any]:
        if new_state not in BOOK_STATES:
            raise ValueError(f"Invalid book state: {new_state}")
        m = self.load_manifest(book_id)
        if not m:
            raise KeyError(f"Book not found: {book_id}")
        old = m.get("state")
        m["state"] = new_state
        if new_state == "COMPLETED":
            m["completed_at"] = now_iso()
        self.save_manifest(m)
        self.append_audit(book_id, "STATE_CHANGE", {"from": old, "to": new_state, "note": note})
        return m

    def append_audit(self, book_id: str, action: str, detail: Optional[Dict[str, Any]] = None) -> None:
        bdir = self.get_book_dir(book_id)
        if not bdir:
            return
        log_f = bdir / "operations.jsonl"
        rec = {"ts": now_iso(), "book_id": book_id, "action": action, "detail": detail or {}}
        with open(log_f, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def save_approved_text(self, book_id: str, text: str, reviewer: str = "admin", force_override: bool = False) -> Dict[str, Any]:
        m = self.load_manifest(book_id)
        if not m:
            raise KeyError(f"Book not found: {book_id}")
        bdir = Path(m["book_dir"])
        approved_dir = bdir / "07_APPROVED_TEXT"
        approved_dir.mkdir(parents=True, exist_ok=True)
        approved_meta_path = approved_dir / "approved_meta.json"
        if approved_meta_path.exists() and not force_override:
            return {"ok": False, "reason": "LOCKED_APPROVED_TEXT", "message": "Văn bản đã phê duyệt; cần xác nhận force_override=True để ghi đè."}
        nfc_text = unicodedata.normalize("NFC", text or "")
        txt_path = approved_dir / "approved_full.txt"
        txt_path.write_text(nfc_text, encoding="utf-8")
        meta = {
            "book_id": book_id,
            "approved_at": now_iso(),
            "reviewer": reviewer,
            "sha256": sha256_str(nfc_text),
            "chars": len(nfc_text),
            "ocr_version": m.get("ocr_version", 1),
        }
        _atomic_write_json(approved_meta_path, meta)
        m["approval_status"] = "approved"
        m["state"] = "TEXT_APPROVED"
        m["output_files"]["approved_text"] = str(txt_path)
        for ch in m.get("chapters") or []:
            ch["approval_status"] = "approved"
        self.save_manifest(m)
        self.append_audit(book_id, "TEXT_APPROVED", {"reviewer": reviewer, "chars": len(nfc_text)})
        return {"ok": True, "book_id": book_id, "state": "TEXT_APPROVED", "path": str(txt_path), "sha256": meta["sha256"]}

    def list_books(self) -> List[Dict[str, Any]]:
        idx = self.load_master_index()
        return list((idx.get("books") or {}).values())

    def sync_book_structure_to_drive(self, book_id: str, drive_service: Any) -> Dict[str, Any]:
        """Creates isolated KONCAUHE_LIBRARY/BOOK_XXXXXX_<SLUG>/00..09 + BOOK_MANIFEST.json on Drive."""
        from googleapiclient.http import MediaFileUpload
        m = self.load_manifest(book_id)
        if not m:
            return {"ok": False, "error": "book_not_found"}

        def _ensure_folder(name: str, parent_id: Optional[str] = None) -> str:
            q = f"name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
            if parent_id:
                q += f" and '{parent_id}' in parents"
            res = drive_service.files().list(q=q, fields="files(id,name)", orderBy="createdTime asc", pageSize=5).execute()
            files = res.get("files") or []
            if files:
                return files[0]["id"]
            body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
            if parent_id:
                body["parents"] = [parent_id]
            return drive_service.files().create(body=body, fields="id").execute()["id"]

        lib_root_id = _ensure_folder("KONCAUHE_LIBRARY")
        book_folder_id = _ensure_folder(m["folder_name"], lib_root_id)
        sub_ids = {sub: _ensure_folder(sub, book_folder_id) for sub in BOOK_SUBDIRS}

        mp = Path(m["book_dir"]) / "BOOK_MANIFEST.json"
        m["drive_folder_id"] = book_folder_id
        self.save_manifest(m)

        q = f"name='BOOK_MANIFEST.json' and '{book_folder_id}' in parents and trashed=false"
        ex = drive_service.files().list(q=q, fields="files(id)", pageSize=1).execute().get("files") or []
        media = MediaFileUpload(str(mp), mimetype="application/json", resumable=False)
        if ex:
            drive_service.files().update(fileId=ex[0]["id"], media_body=media).execute()
        else:
            drive_service.files().create(body={"name": "BOOK_MANIFEST.json", "parents": [book_folder_id]}, media_body=media).execute()

        # Sync LIBRARY_MASTER_INDEX.json at Drive root alongside KONCAUHE_LIBRARY
        qm = "name='LIBRARY_MASTER_INDEX.json' and trashed=false"
        exm = drive_service.files().list(q=qm, fields="files(id)", pageSize=1).execute().get("files") or []
        mm = MediaFileUpload(str(self.master_index_path), mimetype="application/json", resumable=False)
        if exm:
            drive_service.files().update(fileId=exm[0]["id"], media_body=mm).execute()
        else:
            drive_service.files().create(body={"name": "LIBRARY_MASTER_INDEX.json"}, media_body=mm).execute()

        self.append_audit(book_id, "DRIVE_SYNCED", {"drive_folder_id": book_folder_id})
        return {"ok": True, "drive_folder_id": book_folder_id, "subfolders": sub_ids}
