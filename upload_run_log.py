#!/usr/bin/env python3
"""Day nhat ky chay GitHub Actions (thanh cong hoac loi) vao thu muc 06_Error_Logs tren Drive."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from googleapiclient.http import MediaFileUpload
from reassemble_drive_chunks import build_drive_service

LOGS_FOLDER_ID = "1j7rrdp7Ag8jQljwvE53bQacjN1HFueiS"


def main():
    log_path = Path("run_sync.log")
    if not log_path.exists():
        return
    vn_now = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d_%H%M%S")
    outcome = os.environ.get("SYNC_OUTCOME", "done").upper()
    filename = f"GH_LOG_{vn_now}_{outcome}.txt"

    drive = build_drive_service()
    media = MediaFileUpload(str(log_path), mimetype="text/plain", resumable=False)
    res = drive.files().create(
        body={"name": filename, "parents": [LOGS_FOLDER_ID]},
        media_body=media,
        fields="id, name",
    ).execute()
    print(f"[LOG] Da luu nhat ky vao 06_Error_Logs: {res['name']}")


if __name__ == "__main__":
    main()
