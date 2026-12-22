import os, json, time
from subprocess import run as sh
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

qpath = "/home/its/KonCauHeAuto/data/recall_retry_queue.json"
if not os.path.exists(qpath):
    raise SystemExit(0)
data = json.load(open(qpath, encoding="utf-8"))
items = data.get("pending_youtube", [])
if not items:
    raise SystemExit(0)
rem, deleted, gone = [], 0, 0
services = {}
for it in items:
    tf = os.path.join("/home/its/KonCauHeAuto", it["token"])
    vid = it["id"]
    if tf not in services:
        c = Credentials.from_authorized_user_file(tf)
        if c.expired and c.refresh_token:
            c.refresh(Request())
        services[tf] = build("youtube", "v3", credentials=c)
    try:
        services[tf].videos().delete(id=vid).execute()
        deleted += 1
    except Exception as e:
        m = str(e)
        if "videoNotFound" in m or "404" in m:
            gone += 1
        else:
            rem.append(it)
json.dump({"updated_at": time.strftime("%Y%m%d_%H%M%S"), "pending_youtube": rem, "last_deleted": deleted, "last_gone": gone}, open(qpath, "w", encoding="utf-8"), indent=2)
lp = "/tmp/yt_recall_1505.log"
open(lp, "w", encoding="utf-8").write(f"[YT 15:05 AUTO RECALL] deleted={deleted} gone={gone} remaining={len(rem)}\n")
sh(["python3", "/home/its/KonCauHeAuto/report_to_drive.py", "cat", lp], check=False)
