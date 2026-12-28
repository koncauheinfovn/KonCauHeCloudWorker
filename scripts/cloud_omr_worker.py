#!/usr/bin/env python3
import base64
import json
import os
import subprocess
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

QUEUE_FOLDER_ID = os.environ.get("DRIVE_QUEUE_FOLDER_ID") or "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
SCOPES = ["https://www.googleapis.com/auth/drive"]
DRIVE_ENV_ORDER = [
    "KCH_TOKEN_DRIVE_B64",
    "GDRIVE_TOKEN_JSON",
    "GOOGLE_DRIVE_TOKEN_JSON",
    "DRIVE_TOKEN_JSON",
    "GOOGLE_TOKEN_JSON",
    "TOKEN_JSON",
]


def _parse_json_or_b64(val: str):
    val = (val or "").strip()
    if not val:
        return None
    try:
        return json.loads(val)
    except Exception:
        pass
    try:
        return json.loads(base64.b64decode(val).decode("utf-8"))
    except Exception:
        return None


def build_drive_service():
    for k in DRIVE_ENV_ORDER:
        data = _parse_json_or_b64(os.environ.get(k, ""))
        if not isinstance(data, dict):
            continue
        if data.get("type") == "service_account":
            creds = service_account.Credentials.from_service_account_info(data, scopes=SCOPES)
            print("AUTH_MODE: service_account via", k, flush=True)
            return build("drive", "v3", credentials=creds)
        if data.get("refresh_token") or data.get("token"):
            creds = Credentials.from_authorized_user_info(data, scopes=SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
            print("AUTH_MODE: oauth_json via", k, flush=True)
            return build("drive", "v3", credentials=creds)
    raise RuntimeError("Khong tim thay token Google Drive hop le trong secrets.")


def download_file(svc, file_id: str, dest: Path):
    req = svc.files().get_media(fileId=file_id)
    with open(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _, done = dl.next_chunk()


def upload_file(svc, local_path: Path, folder_id: str, remote_name: str, mime: str):
    media = MediaFileUpload(str(local_path), mimetype=mime, resumable=True)
    f = svc.files().create(
        body={"name": remote_name, "parents": [folder_id]},
        media_body=media,
        fields="id,name,size",
    ).execute()
    print(f"UPLOADED: {f['name']} -> {f['id']} ({f.get('size')} bytes)", flush=True)
    return f["id"]


def main():
    svc = build_drive_service()
    q = f"'{QUEUE_FOLDER_ID}' in parents and trashed = false and name contains 'OMR_JOB_'"
    files = svc.files().list(q=q, fields="files(id,name)", pageSize=50).execute().get("files", [])
    pending = sorted(
        [f for f in files if f["name"].startswith("OMR_JOB_") and f["name"].endswith(".json")],
        key=lambda x: x["name"],
    )
    print(f"PENDING_OMR_JOBS: {len(pending)} -> {[f['name'] for f in pending]}", flush=True)
    if not pending:
        return

    work_root = Path("/tmp/cloud_omr_work")
    work_root.mkdir(parents=True, exist_ok=True)

    for jf in pending[:3]:
        jname, jid = jf["name"], jf["id"]
        print(f"=== PROCESSING {jname} ===", flush=True)
        jpath = work_root / jname
        download_file(svc, jid, jpath)
        job = json.loads(jpath.read_text(encoding="utf-8"))

        job_dir = work_root / jpath.stem
        job_dir.mkdir(parents=True, exist_ok=True)
        pdf_local = job_dir / "score.pdf"
        download_file(svc, job.get("pdf_file_id") or job.get("pdf_drive_id"), pdf_local)

        lyrics_local = job_dir / "lyrics_kho.txt"
        lyr = job.get("lyrics_kho") or []
        lyrics_local.write_text("\n".join(lyr) if isinstance(lyr, list) else str(lyr), encoding="utf-8")

        out_dir = job_dir / "out"
        cmd = [
            "python3", "-u", "scripts/kch_pdf_to_karaoke_omr.py",
            "--pdf", str(pdf_local),
            "--pages", str(job.get("pages", "all")),
            "--title", str(job["title"]),
            "--lyrics-file", str(lyrics_local),
            "--min-sec", str(job.get("min_sec", 240)),
            "--out-dir", str(out_dir),
        ]
        if job.get("bpm"):
            cmd += ["--bpm", str(job["bpm"])]

        if job.get("stanzas"):
            _st_p = "/tmp/kch_omr_stanzas.json"
            open(_st_p, "w", encoding="utf-8").write(json.dumps(job["stanzas"], ensure_ascii=False))
            cmd.extend(["--stanzas-json", _st_p])
        if job.get("arrangement"):
            cmd.extend(["--arrangement", str(job["arrangement"])])
        if job.get("tones"):
            cmd.extend(["--tones", str(job["tones"])])
        if job.get("transpose") is not None:
            cmd.extend(["--transpose", str(job["transpose"])])
        res = subprocess.run(cmd, timeout=600)
        if res.returncode != 0:
            print(f"JOB_FAILED: {jname} rc={res.returncode}", flush=True)
            continue

        out_folder = job["output_folder_id"]
        prefix = job.get("output_prefix") or jpath.stem
        upload_file(svc, out_dir / "karaoke_master_48k.m4a", out_folder, f"{prefix}_48k.m4a", "audio/mp4")
        for extra_m4a in sorted(out_dir.glob("karaoke_master_48k_*.m4a")):
            tone_suffix = extra_m4a.name.replace("karaoke_master_48k_", "")
            upload_file(svc, extra_m4a, out_folder, f"{prefix}_48k_{tone_suffix}", "audio/mp4")
        upload_file(svc, out_dir / "karaoke_synced.ass", out_folder, f"{prefix}.ass", "text/plain")
        upload_file(svc, out_dir / "karaoke_omr_manifest.json", out_folder, f"{prefix}_manifest.json", "application/json")
        for mxl in sorted((out_dir / "02_omr_musicxml").glob("*.mxl")):
            upload_file(svc, mxl, out_folder, f"{prefix}_{mxl.name}", "application/vnd.recordare.musicxml")

        svc.files().update(fileId=jid, body={"name": f"DONE_{jname}"}).execute()
        print(f"MARKED_DONE: DONE_{jname}", flush=True)


if __name__ == "__main__":
    main()
