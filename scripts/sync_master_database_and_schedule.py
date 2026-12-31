#!/usr/bin/env python3
"""KONCAUHE Master Database & Schedule Reconciler."""
import base64, gzip, json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaInMemoryUpload

PUBLISHED_HISTORY_ID = "1tSZlZKORgEspz1F-yKdybmofkLkM7_8K"
ROOT_DIR = Path(__file__).resolve().parent.parent

def _load_drive_token():
    for k in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON"):
        raw = (os.environ.get(k) or "").strip()
        if raw.startswith("{"): return json.loads(raw)
    b64 = (os.environ.get("KCH_TOKEN_DRIVE_B64") or "").strip()
    if b64:
        rb = base64.b64decode(b64)
        try: rb = gzip.decompress(rb)
        except Exception: pass
        return json.loads(rb.decode("utf-8"))
    for p in (ROOT_DIR / "token_drive_sheets.json", Path("/home/its/KonCauHeAuto/token_drive_sheets.json")):
        if p.exists(): return json.loads(p.read_text(encoding="utf-8"))
    raise RuntimeError("Missing Google Drive OAuth token.")

def main():
    creds = Credentials.from_authorized_user_info(_load_drive_token())
    if creds.expired and creds.refresh_token: creds.refresh(Request())
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    now_vn = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S +07:00")
    hist = json.loads(drive.files().get_media(fileId=PUBLISHED_HISTORY_ID).execute().decode("utf-8"))
    pub_kys = sorted({int(k) for k in hist.get("published_kys", []) if isinstance(k, int) or str(k).isdigit()})
    pub_kys = [k for k in pub_kys if k not in (33, 34)]
    hist["published_kys"] = pub_kys
    last_ky = max(pub_kys) if pub_kys else 0
    hist["last_published_audiostory_ky"] = last_ky
    hist["next_audiostory_ky"] = last_ky + 1
    hist["next_audiostory_title"] = f"Kỳ {last_ky + 1}: Thiên Chúa Ba Ngôi (Phần 2)" if last_ky == 32 else f"Kỳ {last_ky + 1}"
    hist["updated_at_vn"] = hist["db_reconciled_at_vn"] = now_vn
    def ghost(s):
        sl = str(s or "").lower()
        return any(t in sl for t in ("ky33", "ky34", "ky_33", "ky_34", "33_koncauhe", "34_koncauhe"))
    hist["published_stems"] = [s for s in hist.get("published_stems", []) if not ghost(s)]
    for k, v in (hist.get("dest_locks") or {}).items():
        if isinstance(v, list): hist["dest_locks"][k] = [s for s in v if not ghost(s)]
    hist["records"] = [r for r in hist.get("records", []) if not (isinstance(r, dict) and (r.get("ky") in (33, 34) or ghost(r.get("stem", ""))))]
    media = MediaInMemoryUpload(json.dumps(hist, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json", resumable=False)
    drive.files().update(fileId=PUBLISHED_HISTORY_ID, media_body=media).execute()
    print(f"[DB SYNC OK] last_ky={last_ky}, next_ky={last_ky + 1}, records={len(hist['records'])}", flush=True)

if __name__ == "__main__":
    main()
