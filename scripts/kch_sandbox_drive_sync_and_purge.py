#!/usr/bin/env python3
"""Drive-First & Auto-Purge Sandbox utility for KonCauHeCloudWorker."""

import argparse
import fnmatch
import io
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
except ImportError:
    Request = None
    Credentials = None
    build = None
    MediaFileUpload = None
    MediaIoBaseDownload = None

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent

TEMP_DIR_PATTERNS = (
    "downloads",
    "tmp_*",
    "work_*",
    "render_*",
    "ky*",
    "rn_*",
    "artifacts",
    "agent_sandbox",
)

MEDIA_EXTENSIONS = {
    ".mp4",
    ".wav",
    ".m4a",
    ".mp3",
    ".flac",
    ".avi",
    ".mov",
    ".mkv",
    ".zip",
    ".tar",
    ".gz",
}


def log_json(event: str, **payload: Any) -> None:
    record = {"event": event, **payload}
    print(json.dumps(record, ensure_ascii=False), flush=True)


def _creds_from_json_str(raw: str):
    if not raw or not raw.strip() or Credentials is None:
        return None
    try:
        info = json.loads(raw)
        creds = Credentials.from_authorized_user_info(info)
        if creds and creds.expired and creds.refresh_token and Request is not None:
            creds.refresh(Request())
        return creds
    except Exception as exc:
        log_json("warn_token_json", error=str(exc))
        return None


def _creds_from_file(path: Path):
    if not path.exists() or Credentials is None:
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(path))
        if creds and creds.expired and creds.refresh_token and Request is not None:
            creds.refresh(Request())
            try:
                path.write_text(creds.to_json(), encoding="utf-8")
            except Exception:
                pass
        return creds
    except Exception as exc:
        log_json("warn_token_file", file=str(path), error=str(exc))
        return None


def get_drive_service():
    if build is None:
        return None
    creds = None
    for env_key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON", "TOKEN_JSON"):
        raw = os.environ.get(env_key, "")
        if raw.strip():
            creds = _creds_from_json_str(raw)
            if creds:
                break
    if creds is None:
        for base in (BASE_DIR, SCRIPT_DIR):
            for fn in ("token_drive_sheets.json", "token.json"):
                creds = _creds_from_file(base / fn)
                if creds:
                    break
            if creds:
                break
    if creds is None:
        return None
    try:
        return build("drive", "v3", credentials=creds, cache_discovery=False)
    except Exception as exc:
        log_json("warn_drive_build", error=str(exc))
        return None


def _list_folder_files(drive, folder_id: str) -> List[Dict[str, Any]]:
    files: List[Dict[str, Any]] = []
    page_token: Optional[str] = None
    query = f"'{folder_id}' in parents and trashed=false"
    while True:
        res = (
            drive.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, size)",
                pageSize=100,
                pageToken=page_token,
            )
            .execute()
        )
        files.extend(res.get("files", []))
        page_token = res.get("nextPageToken")
        if not page_token:
            break
    return files


def ensure_drive_archive(
    local_dir: str,
    drive_folder_id: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    src_dir = Path(local_dir)
    if not src_dir.exists() or not src_dir.is_dir():
        result = {
            "ok": False,
            "all_verified": False,
            "error": f"local_dir_not_found: {local_dir}",
            "items": [],
        }
        log_json("archive_error", **result)
        return result

    drive = None if dry_run else get_drive_service()
    if not dry_run and drive is None:
        result = {
            "ok": False,
            "all_verified": False,
            "error": "drive_service_unavailable",
            "items": [],
        }
        log_json("archive_error", **result)
        return result

    existing_map: Dict[tuple, Dict[str, Any]] = {}
    if drive is not None:
        for item in _list_folder_files(drive, drive_folder_id):
            name = item.get("name", "")
            size_val = item.get("size")
            if size_val is not None:
                existing_map[(name, int(size_val))] = item

    items: List[Dict[str, Any]] = []
    all_verified = True
    for file_path in sorted(p for p in src_dir.rglob("*") if p.is_file()):
        local_size = file_path.stat().st_size
        key = (file_path.name, local_size)
        if key in existing_map:
            meta = existing_map[key]
            entry = {
                "name": file_path.name,
                "local_path": str(file_path),
                "local_size": local_size,
                "file_id": meta.get("id"),
                "drive_size": int(meta.get("size", -1)),
                "status": "already_archived",
                "verified": True,
            }
            items.append(entry)
            log_json("archive_item", **entry)
            continue

        if dry_run:
            all_verified = False
            entry = {
                "name": file_path.name,
                "local_path": str(file_path),
                "local_size": local_size,
                "file_id": None,
                "drive_size": None,
                "status": "would_upload",
                "verified": False,
            }
            items.append(entry)
            log_json("archive_item", **entry)
            continue

        media = MediaFileUpload(str(file_path), resumable=True)
        body = {"name": file_path.name, "parents": [drive_folder_id]}
        created = (
            drive.files()
            .create(body=body, media_body=media, fields="id, name, size")
            .execute()
        )
        file_id = created.get("id")
        drive_size = int(created.get("size", -1)) if created.get("size") is not None else -1
        verified = bool(file_id) and (drive_size == local_size)
        if not verified:
            all_verified = False
        entry = {
            "name": file_path.name,
            "local_path": str(file_path),
            "local_size": local_size,
            "file_id": file_id,
            "drive_size": drive_size,
            "status": "uploaded" if verified else "verify_failed",
            "verified": verified,
        }
        items.append(entry)
        log_json("archive_item", **entry)

    result = {
        "ok": True,
        "dry_run": dry_run,
        "local_dir": str(src_dir),
        "drive_folder_id": drive_folder_id,
        "total_files": len(items),
        "all_verified": all_verified,
        "items": items,
    }
    log_json("archive_done", **result)
    return result


def read_source_from_drive(drive_file_id: str, local_dest_path: str) -> Dict[str, Any]:
    drive = get_drive_service()
    if drive is None or MediaIoBaseDownload is None:
        result = {
            "ok": False,
            "verified": False,
            "file_id": drive_file_id,
            "error": "drive_service_unavailable",
        }
        log_json("read_source_error", **result)
        return result

    dest = Path(local_dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    meta = drive.files().get(fileId=drive_file_id, fields="id, name, size").execute()
    drive_size = int(meta.get("size", -1)) if meta.get("size") is not None else None

    request = drive.files().get_media(fileId=drive_file_id)
    with io.FileIO(str(dest), "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

    local_size = dest.stat().st_size if dest.exists() else -1
    verified = dest.exists() and (drive_size is None or local_size == drive_size)
    result = {
        "ok": verified,
        "verified": verified,
        "file_id": drive_file_id,
        "name": meta.get("name"),
        "local_dest_path": str(dest),
        "local_size": local_size,
        "drive_size": drive_size,
    }
    log_json("read_source_done", **result)
    return result


def handoff_to_drive(
    local_path: str,
    drive_folder_id: str,
    delete_local_after_verify: bool = True,
) -> Dict[str, Any]:
    path = Path(local_path)
    if not path.exists() or not path.is_file():
        result = {
            "ok": False,
            "verified": False,
            "local_path": str(path),
            "error": "local_file_not_found",
            "deleted_local": False,
        }
        log_json("handoff_error", **result)
        return result

    drive = get_drive_service()
    if drive is None or MediaFileUpload is None:
        result = {
            "ok": False,
            "verified": False,
            "local_path": str(path),
            "error": "drive_service_unavailable",
            "deleted_local": False,
        }
        log_json("handoff_error", **result)
        return result

    local_size = os.path.getsize(str(path))
    media = MediaFileUpload(str(path), resumable=True)
    body = {"name": path.name, "parents": [drive_folder_id]}
    created = (
        drive.files()
        .create(body=body, media_body=media, fields="id, name, size")
        .execute()
    )
    file_id = created.get("id")
    drive_size = int(created.get("size", -1)) if created.get("size") is not None else -1
    verified = bool(file_id) and (drive_size == local_size)

    deleted_local = False
    if verified and delete_local_after_verify:
        os.remove(str(path))
        deleted_local = not path.exists()

    result = {
        "ok": verified,
        "verified": verified,
        "file_id": file_id,
        "local_path": str(path),
        "drive_folder_id": drive_folder_id,
        "local_size": local_size,
        "drive_size": drive_size,
        "deleted_local": deleted_local,
    }
    log_json("handoff_done", **result)
    return result


def _is_temp_dir_name(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in TEMP_DIR_PATTERNS)


def purge_sandbox(
    working_root: str = "/working_dir",
    current_session_dir: Optional[str] = None,
    include_verified_uploads: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    roots: List[Path] = []
    for raw in (working_root, current_session_dir):
        if raw:
            p = Path(raw)
            if p.exists() and p.is_dir() and p not in roots:
                roots.append(p)

    removed_dirs: List[str] = []
    removed_files: List[str] = []
    skipped_uploads: List[str] = []
    errors: List[Dict[str, str]] = []

    for root in roots:
        for entry in list(root.iterdir()):
            if entry.is_dir() and entry.name == "user_uploaded_files":
                if not include_verified_uploads:
                    skipped_uploads.append(str(entry))
                    log_json("purge_skip_uploads", path=str(entry), dry_run=dry_run)
                    continue
                if dry_run:
                    removed_dirs.append(str(entry))
                else:
                    try:
                        shutil.rmtree(entry)
                        removed_dirs.append(str(entry))
                    except Exception as exc:
                        errors.append({"path": str(entry), "error": str(exc)})
                continue

            if entry.is_dir() and _is_temp_dir_name(entry.name):
                if dry_run:
                    removed_dirs.append(str(entry))
                else:
                    try:
                        shutil.rmtree(entry)
                        removed_dirs.append(str(entry))
                    except Exception as exc:
                        errors.append({"path": str(entry), "error": str(exc)})
                continue

            if entry.is_file() and entry.suffix.lower() in MEDIA_EXTENSIONS:
                if dry_run:
                    removed_files.append(str(entry))
                else:
                    try:
                        os.remove(str(entry))
                        removed_files.append(str(entry))
                    except Exception as exc:
                        errors.append({"path": str(entry), "error": str(exc)})

    result = {
        "ok": len(errors) == 0,
        "dry_run": dry_run,
        "roots": [str(r) for r in roots],
        "include_verified_uploads": include_verified_uploads,
        "removed_dirs": removed_dirs,
        "removed_files": removed_files,
        "skipped_uploads": skipped_uploads,
        "errors": errors,
    }
    log_json("purge_done", **result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Drive-First sync, handoff & auto-purge sandbox script."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("archive", "handoff", "purge"),
        help="Operation mode: archive, handoff, or purge.",
    )
    parser.add_argument(
        "--drive-folder-id",
        default="",
        help="Target Google Drive folder ID (required for archive/handoff).",
    )
    parser.add_argument(
        "--local-dir",
        default="user_uploaded_files",
        help="Local directory or file path for archive/handoff/purge.",
    )
    parser.add_argument(
        "--working-root",
        default="/working_dir",
        help="Working root directory to purge in purge mode.",
    )
    parser.add_argument(
        "--current-session-dir",
        default=None,
        help="Optional current session directory to purge in purge mode.",
    )
    parser.add_argument(
        "--include-verified-uploads",
        action="store_true",
        help="Allow deleting user_uploaded_files in purge mode after Drive verification.",
    )
    parser.add_argument(
        "--keep-local",
        action="store_true",
        help="Keep local file after handoff verification instead of deleting.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview actions without uploading or deleting files.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.mode == "archive":
        if not args.drive_folder_id:
            log_json("cli_error", error="--drive-folder-id is required for archive")
            return 2
        res = ensure_drive_archive(
            local_dir=args.local_dir,
            drive_folder_id=args.drive_folder_id,
            dry_run=args.dry_run,
        )
        return 0 if res.get("ok") else 1

    if args.mode == "handoff":
        if not args.drive_folder_id:
            log_json("cli_error", error="--drive-folder-id is required for handoff")
            return 2
        res = handoff_to_drive(
            local_path=args.local_dir,
            drive_folder_id=args.drive_folder_id,
            delete_local_after_verify=not args.keep_local,
        )
        return 0 if res.get("ok") else 1

    if args.mode == "purge":
        res = purge_sandbox(
            working_root=args.working_root,
            current_session_dir=args.current_session_dir,
            include_verified_uploads=args.include_verified_uploads,
            dry_run=args.dry_run,
        )
        return 0 if res.get("ok") else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
