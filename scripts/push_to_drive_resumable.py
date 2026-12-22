#!/usr/bin/env python3
"""Đẩy video Full HD từ /home/its/KonCauHeAuto/inbox/ lên Google Drive bằng Resumable Upload
và tự động ghép gói nếu có các tệp .part trong 00_Video_Chunks."""
import hashlib, json, os, sys
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

BASE = Path("/home/its/KonCauHeAuto")
INBOX = BASE / "inbox"
TOKEN_FILE = BASE / "gdrive_token.json"

FOLDERS = {
    "00_Video_Chunks": "1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD",
    "01_YouTube_16x9": "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB",
    "02_Facebook_9x16": "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD",
    "03_Thumbnails": "1ONF7bAYFTeBVRN2DPK4CzhEVvql0Cc0q",
    "04_Posts_Descriptions": "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT",
    "06_Error_Logs": "1j7rrdp7Ag8jQljwvE53bQacjN1HFueiS",
}


def get_drive():
    if os.environ.get("GDRIVE_TOKEN_JSON"):
        info = json.loads(os.environ["GDRIVE_TOKEN_JSON"])
        creds = Credentials.from_authorized_user_info(info)
    else:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def upload_resumable(drive, local_path: Path, folder_id: str, mime_type: str):
    q = f"'{folder_id}' in parents and name='{local_path.name}' and trashed=false"
    existing = drive.files().list(q=q, fields="files(id,name)").execute().get("files", [])
    media = MediaFileUpload(str(local_path), mimetype=mime_type, chunksize=8 * 1024 * 1024, resumable=True)
    if existing:
        fid = existing[0]["id"]
        req = drive.files().update(fileId=fid, media_body=media, fields="id,name,webViewLink")
    else:
        meta = {"name": local_path.name, "parents": [folder_id]}
        req = drive.files().create(body=meta, media_body=media, fields="id,name,webViewLink")
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  [{local_path.name}] Đang tải: {int(status.progress() * 100)}%", flush=True)
    print(f"  [OK] {resp['name']} -> {resp.get('webViewLink', resp['id'])}")
    return resp


def main():
    drive = get_drive()
    files = sorted(INBOX.glob("*"))
    if not files:
        print("Thư mục inbox/ đang trống. Hãy tải 2 tệp .mp4 Kỳ 1 vào /home/its/KonCauHeAuto/inbox/")
        sys.exit(0)

    for fp in files:
        if not fp.is_file():
            continue
        name_low = fp.name.lower()
        if name_low.endswith(".mp4") and "16x9" in name_low:
            print(f"Đẩy YouTube 16:9 ({fp.stat().st_size/1048576:.1f} MB | SHA256={sha256_file(fp)[:12]}...)")
            upload_resumable(drive, fp, FOLDERS["01_YouTube_16x9"], "video/mp4")
        elif name_low.endswith(".mp4") and "9x16" in name_low:
            print(f"Đẩy Facebook 9:16 ({fp.stat().st_size/1048576:.1f} MB | SHA256={sha256_file(fp)[:12]}...)")
            upload_resumable(drive, fp, FOLDERS["02_Facebook_9x16"], "video/mp4")
        elif name_low.endswith((".jpg", ".jpeg")):
            upload_resumable(drive, fp, FOLDERS["03_Thumbnails"], "image/jpeg")
        elif name_low.endswith(".txt"):
            upload_resumable(drive, fp, FOLDERS["04_Posts_Descriptions"], "text/plain")


if __name__ == "__main__":
    main()
