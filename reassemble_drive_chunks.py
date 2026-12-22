#!/usr/bin/env python3
"""Tu dong tai manh 6MB tu 00_Video_Chunks, kiem tra SHA-256, ghep Full HD nguyen ban
va day len 01_YouTube_16x9 / 02_Facebook_9x16 bang Resumable Upload."""

import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

CHUNKS_FOLDER_ID = "1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD"
YT_FOLDER_ID = "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"
FB_FOLDER_ID = "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"
SCOPES = ["https://www.googleapis.com/auth/drive"]


def build_drive_service():
    """Dung chung ham load_creds (GDRIVE_TOKEN_JSON / token_drive_sheets.json) cua github_drive_to_social."""
    try:
        from github_drive_to_social import load_creds
        creds = load_creds("token_drive_sheets.json", "GDRIVE_TOKEN_JSON")
        return build("drive", "v3", credentials=creds, cache_discovery=False)
    except Exception:
        pass

    env_val = os.environ.get("GDRIVE_TOKEN_JSON", "").strip()
    if env_val:
        data = json.loads(env_val)
        creds = Credentials.from_authorized_user_info(data, SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    for tok_name in ("token_drive_sheets.json", "token_drive.json", "token.json"):
        if Path(tok_name).exists():
            creds = Credentials.from_authorized_user_file(tok_name, SCOPES)
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                Path(tok_name).write_text(creds.to_json(), encoding="utf-8")
            return build("drive", "v3", credentials=creds, cache_discovery=False)

    raise RuntimeError("Khong tim thay GDRIVE_TOKEN_JSON hoac token_drive_sheets.json.")


def list_folder_files(drive, folder_id):
    files, page_token = [], None
    while True:
        res = drive.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="nextPageToken, files(id, name, size, mimeType)",
            pageSize=1000,
            pageToken=page_token,
        ).execute()
        files.extend(res.get("files", []))
        page_token = res.get("nextPageToken")
        if not page_token:
            break
    return files


def download_bytes(drive, file_id):
    buf = io.BytesIO()
    req = drive.files().get_media(fileId=file_id)
    dl = MediaIoBaseDownload(buf, req, chunksize=8 * 1024 * 1024)
    done = False
    while not done:
        _, done = dl.next_chunk()
    return buf.getvalue()


def download_to_stream(drive, file_id, out_fp, hasher):
    buf = io.BytesIO()
    req = drive.files().get_media(fileId=file_id)
    dl = MediaIoBaseDownload(buf, req, chunksize=8 * 1024 * 1024)
    done = False
    while not done:
        _, done = dl.next_chunk()
    data = buf.getvalue()
    out_fp.write(data)
    hasher.update(data)
    return len(data)


def delete_or_trash(drive, file_id):
    try:
        drive.files().delete(fileId=file_id).execute()
    except Exception as e1:
        if "404" in str(e1) or "notFound" in str(e1):
            return
        try:
            drive.files().update(fileId=file_id, body={"trashed": True}).execute()
        except Exception as e2:
            if "404" in str(e2) or "notFound" in str(e2):
                return
            raise

def infer_target_folder(manifest, filename):
    for key in ("target_folder_id", "destination_folder_id", "folder_id"):
        if manifest.get(key):
            return manifest[key]
    return FB_FOLDER_ID if "9x16" in filename else YT_FOLDER_ID


def reassemble_chunks_from_drive():
    drive = build_drive_service()
    items = list_folder_files(drive, CHUNKS_FOLDER_ID)
    manifests = [f for f in items if f["name"].endswith(".manifest.json")]
    if not manifests:
        print("[CHUNKS] Khong co manifest nao trong 00_Video_Chunks.")
        return

    by_name = {f["name"]: f for f in items}
    for mf in sorted(manifests, key=lambda x: x["name"]):
        by_name = {f["name"]: f for f in list_folder_files(drive, CHUNKS_FOLDER_ID)}
        print(f"[CHUNKS] Dang xu ly manifest: {mf['name']}")
        manifest = json.loads(download_bytes(drive, mf["id"]).decode("utf-8"))
        for _k in ("parts", "chunks"):
            if isinstance(manifest.get(_k), list):
                for _p in manifest[_k]:
                    if isinstance(_p, dict):
                        _n = _p.get("name") or (_p.get("part") or _p.get("file_name") or _p.get("name")) or _p.get("filename") or _p.get("chunk_name")
                        if _n:
                            _p["name"] = _p["part"] = _p["filename"] = _p["chunk_name"] = _n
        out_name = (
            manifest.get("filename")
            or manifest.get("file_name")
            or manifest.get("output_filename")
            or mf["name"].replace(".manifest.json", "")
        )
        expected_sha = manifest.get("sha256")
        target_folder = infer_target_folder(manifest, out_name)

        part_names = manifest.get("parts") or manifest.get("chunks")
        if isinstance(part_names, list) and part_names and isinstance(part_names[0], dict):
            part_names = [p.get("name") or p.get("filename") for p in part_names]
        if not part_names:
            total = int(manifest.get("total_parts") or manifest.get("num_parts") or 0)
            if total > 0:
                part_names = [f"{out_name}.part{i:03d}" for i in range(1, total + 1)]
            else:
                part_names = sorted(
                    n for n in by_name
                    if n.startswith(f"{out_name}.part")
                )

        missing = [p for p in part_names if p not in by_name]
        if missing:
            print(f"[CHUNKS] Tam bo qua {out_name}: thieu {len(missing)} manh ({missing[:3]}).")
            continue

        with tempfile.TemporaryDirectory() as tmpdir:
            local_mp4 = Path(tmpdir) / out_name
            hasher = hashlib.sha256()
            total_bytes = 0
            with open(local_mp4, "wb") as out_fp:
                for pname in part_names:
                    total_bytes += download_to_stream(drive, by_name[pname]["id"], out_fp, hasher)

            actual_sha = hasher.hexdigest()
            if expected_sha and actual_sha.lower() != expected_sha.lower():
                raise ValueError(
                    f"Sai SHA-256 cho {out_name}: ky vong {expected_sha}, thuc te {actual_sha}"
                )
            print(f"[CHUNKS] Ghep thanh cong {out_name} ({total_bytes / (1024*1024):.2f} MB, SHA-256 khop).")

            # Xoa ban nen cu (_CHUAN_) cung Ky hoac tep trung ten trong thu muc dich
            old_chuan_name = re.sub(r"_FULLHD_(16x9|9x16)\.mp4$", r"_CHUAN_\1.mp4", out_name)
            dest_files = list_folder_files(drive, target_folder)
            for df in dest_files:
                if df["name"] in (out_name, old_chuan_name):
                    print(f"[CHUNKS] Xoa ban cu trong thu muc dich: {df['name']}")
                    delete_or_trash(drive, df["id"])

            # Tai len Full HD nguyen ban bang Resumable Upload (khong gioi han dung luong)
            media = MediaFileUpload(
                str(local_mp4),
                mimetype="video/mp4",
                chunksize=8 * 1024 * 1024,
                resumable=True,
            )
            req = drive.files().create(
                body={"name": out_name, "parents": [target_folder]},
                media_body=media,
                fields="id, name, size",
            )
            response = None
            while response is None:
                status, response = req.next_chunk()
                if status:
                    print(f"[CHUNKS] Dang day {out_name}: {int(status.progress() * 100)}%")
            print(f"[CHUNKS] Da luu Full HD vao Drive: {response['name']} (ID: {response['id']})")

        # Don sach cac manh tam + manifest sau khi tai len thanh cong
        for pname in part_names:
            delete_or_trash(drive, by_name[pname]["id"])
        delete_or_trash(drive, mf["id"])
        print(f"[CHUNKS] Da don sach {len(part_names)} manh tam va manifest cua {out_name}.")


if __name__ == "__main__":
    reassemble_chunks_from_drive()
