#!/usr/bin/env python3
"""KONCAUHE Master Database & Schedule Reconciler (Atomic Zero-Trace Parity)."""

import base64
import gzip
import json
import os
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaInMemoryUpload

PUBLISHED_HISTORY_ID = "1tSZlZKORgEspz1F-yKdybmofkLkM7_8K"


def _load_drive_token() -> dict:
    for key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON"):
        raw = (os.environ.get(key) or "").strip()
        if raw.startswith("{"):
            return json.loads(raw)
    b64 = (os.environ.get("KCH_TOKEN_DRIVE_B64") or "").strip()
    if b64:
        raw_bytes = base64.b64decode(b64)
        try:
            raw_bytes = gzip.decompress(raw_bytes)
        except Exception:
            pass
        return json.loads(raw_bytes.decode("utf-8"))
    raise RuntimeError("Missing Google Drive OAuth token.")


def build_drive():
    creds = Credentials.from_authorized_user_info(_load_drive_token())
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def main() -> None:
    drive = build_drive()
    now_vn = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S +07:00")
    raw = drive.files().get_media(fileId=PUBLISHED_HISTORY_ID).execute()
    hist = json.loads(raw.decode("utf-8"))

    pub_kys = sorted({int(k) for k in hist.get("published_kys", []) if isinstance(k, int) or str(k).isdigit()})
    pub_kys = [k for k in pub_kys if k not in (33, 34)]
    hist["published_kys"] = pub_kys
    last_ky = max(pub_kys) if pub_kys else 0
    hist["last_published_audiostory_ky"] = last_ky
    hist["next_audiostory_ky"] = last_ky + 1
    hist["next_audiostory_title"] = f"Kỳ {last_ky + 1}: Thiên Chúa Ba Ngôi (Phần 2)" if last_ky == 32 else f"Kỳ {last_ky + 1}"
    hist["updated_at_vn"] = now_vn
    hist["db_reconciled_at_vn"] = now_vn

    def _is_ghost_33_34(s: str) -> bool:
        sl = str(s or "").lower()
        return any(tok in sl for tok in ("ky33", "ky34", "ky_33", "ky_34", "33_koncauhe", "34_koncauhe"))

    hist["published_stems"] = [s for s in hist.get("published_stems", []) if not _is_ghost_33_34(s)]
    dl = hist.get("dest_locks", {})
    if isinstance(dl, dict):
        for k in list(dl.keys()):
            if isinstance(dl[k], list):
                dl[k] = [s for s in dl[k] if not _is_ghost_33_34(s)]
    hist["records"] = [
        r for r in hist.get("records", [])
        if not (isinstance(r, dict) and (r.get("ky") in (33, 34) or _is_ghost_33_34(r.get("stem", ""))))
    ]
    payload = json.dumps(hist, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaInMemoryUpload(payload, mimetype="application/json", resumable=False)
    drive.files().update(fileId=PUBLISHED_HISTORY_ID, media_body=media).execute()
    print(f"[DB SYNC OK] last_ky={last_ky}, next_ky={last_ky + 1}, records={len(hist['records'])}", flush=True)


if __name__ == "__main__":
    main()
