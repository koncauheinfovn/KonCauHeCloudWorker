#!/usr/bin/env python3
"""
KONCAUHE.INFO.VN — Real Cross-Platform Video Recall Engine
Runs on both Ubuntu (/home/its/KonCauHeAuto) and GitHub Actions.
Reads RECALL_COMMAND_QUEUE.json from Drive (05_System_Keywords) or CLI args,
removes faulty videos from YouTube Data API v3, Facebook Pages Graph API,
Google Drive publishing folders, and updates Google Sheets VIDEO_QUEUE.
"""

import argparse
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

# === SYSTEM CONSTANTS (INFRASTRUCTURE IDS ONLY — ZERO EPISODE HARDCODING) ===
FOLDER_BRAND_ASSETS = "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY"
FOLDER_VIDEO_CHUNKS = "1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD"
FOLDER_YT_16X9 = "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"
FOLDER_FB_9X16 = "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"
FOLDER_POSTS = "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT"
FOLDER_SYSTEM_KEYWORDS = "1d9JnfExC9hc0S9PTzzkVjdQKF5qcUZfw"
FOLDER_ERROR_LOGS = "1j7rrdp7Ag8jQljwvE53bQacjN1HFueiS"
SHEET_MANAGEMENT_ID = "1cthpnbwCyec_bkC38hxTWcnYpLgnJLdxV6S8io-cY0M"

YOUTUBE_CHANNEL_ID = "UC41aaz97RlfAu-xKMGzFmfQ"
FB_PAGES = [
    ("Kon Cau He", "1316484128206807", ["FB_TOKEN_KONCAUHE", "FB_PAGE_TOKEN_KONCAUHE", "FB_TOKEN_1"]),
    ("DA DONG", "1206117449254754", ["FB_TOKEN_DADONG", "FB_PAGE_TOKEN_DADONG", "FB_TOKEN_2"]),
]
RECALL_QUEUE_FILENAME = "RECALL_COMMAND_QUEUE.json"

VN_TZ = timezone(timedelta(hours=7))



RECALL_MIN_DATE_VN = os.environ.get("KCH_RECALL_MIN_DATE", "2026-12-17").strip()

def _is_on_or_after_recall_cutoff(iso_ts: str) -> bool:
    if not iso_ts:
        return False
    try:
        from datetime import datetime, timezone, timedelta
        s = str(iso_ts).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=7)))
        dt_vn = dt.astimezone(timezone(timedelta(hours=7)))
        return dt_vn.strftime("%Y-%m-%d") >= RECALL_MIN_DATE_VN
    except Exception:
        return str(iso_ts).strip()[:10] >= RECALL_MIN_DATE_VN

def now_vn_str() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S VN")


def now_vn_compact() -> str:
    return datetime.now(VN_TZ).strftime("%Y%m%d_%H%M%S")


def load_env_files(base_dir: str) -> dict:
    env_map = dict(os.environ)
    for fname in (".env", ".env.local", "config.env"):
        fpath = os.path.join(base_dir, fname)
        if not os.path.isfile(fpath):
            continue
        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in env_map:
                    env_map[k] = v
    for jname in ("fb_tokens.json", "social_tokens.json", "tokens.json"):
        jpath = os.path.join(base_dir, jname)
        if os.path.isfile(jpath):
            try:
                data = json.load(open(jpath, "r", encoding="utf-8"))
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, str) and k not in env_map:
                            env_map[k] = v
            except Exception:
                pass
    return env_map


def load_google_creds(base_dir: str, env_names: list, file_names: list):
    raw_json = None
    for env_key in env_names:
        val = os.environ.get(env_key, "").strip()
        if val.startswith("{"):
            raw_json = val
            break
    if raw_json:
        info = json.loads(raw_json)
        creds = Credentials.from_authorized_user_info(info)
    else:
        creds = None
        for fname in file_names:
            fpath = os.path.join(base_dir, fname)
            if os.path.isfile(fpath):
                creds = Credentials.from_authorized_user_file(fpath)
                break
        if creds is None:
            return None
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def match_episode_text(text: str, ep_num: int) -> bool:
    if not text:
        return False
    low = text.lower()
    patterns = [
        rf"(?:^|[\s_\-\(\[\./])k[yỳ]\s*0?{ep_num}(?:$|[\s_\-\)\]\.:,])",
        rf"(?:^|[\s_\-\(\[\./])ep\s*0?{ep_num}(?:$|[\s_\-\)\]\.:,])",
        rf"(?:^|[\s_\-\(\[\./])t[aậ]p\s*0?{ep_num}(?:$|[\s_\-\)\]\.:,])",
        rf"^0?{ep_num}\.\s+",
    ]
    return any(re.search(p, low) for p in patterns)


def extract_yt_id(url: str) -> str:
    if not url:
        return ""
    m = re.search(r"(?:youtu\.be/|v=|shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def extract_fb_video_ids(text: str) -> list:
    if not text:
        return []
    return re.findall(r"facebook\.com/(\d+)/videos/(\d+)", text)


def drive_find_file(drive, folder_id: str, filename: str):
    q = f"'{folder_id}' in parents and name = '{filename}' and trashed = false"
    res = drive.files().list(q=q, fields="files(id,name,modifiedTime)", pageSize=10).execute()
    files = res.get("files", [])
    return files[0] if files else None


def drive_read_json(drive, folder_id: str, filename: str):
    fobj = drive_find_file(drive, folder_id, filename)
    if not fobj:
        return None, None
    raw = drive.files().get_media(fileId=fobj["id"]).execute()
    try:
        return fobj["id"], json.loads(raw.decode("utf-8"))
    except Exception:
        return fobj["id"], None


def drive_write_text(drive, folder_id: str, filename: str, content: str, mime: str = "text/plain", existing_id: str = None):
    media = MediaIoBaseUpload(io.BytesIO(content.encode("utf-8")), mimetype=mime, resumable=False)
    if existing_id:
        return drive.files().update(fileId=existing_id, media_body=media, fields="id,name").execute()
    meta = {"name": filename, "parents": [folder_id]}
    return drive.files().create(body=meta, media_body=media, fields="id,name").execute()


def enqueue_recall_command(drive, ep_num: int, reason: str, title: str = "") -> dict:
    fid, data = drive_read_json(drive, FOLDER_SYSTEM_KEYWORDS, RECALL_QUEUE_FILENAME)
    if not isinstance(data, dict):
        data = {"schema_version": "1.0", "pending": [], "completed": []}
    pending = data.setdefault("pending", [])
    job = {
        "job_id": f"RECALL_KY{ep_num}_{now_vn_compact()}",
        "episode": int(ep_num),
        "title": title or f"Kỳ {ep_num}",
        "reason": reason or "Thu hồi xuất bản từ bảng điều phối",
        "requested_at": now_vn_str(),
        "status": "PENDING",
    }
    if not any(int(x.get("episode", -1)) == int(ep_num) and x.get("status") == "PENDING" for x in pending):
        pending.append(job)
    data["updated_at"] = now_vn_str()
    drive_write_text(
        drive,
        FOLDER_SYSTEM_KEYWORDS,
        RECALL_QUEUE_FILENAME,
        json.dumps(data, ensure_ascii=False, indent=2),
        mime="application/json",
        existing_id=fid,
    )
    return job


def recall_youtube_episode(yt, ep_num: int, sheet_yt_ids: set, execute: bool, logs: list) -> list:
    deleted_ids = []
    candidate_ids = set(sheet_yt_ids)

    if yt is None:
        logs.append("[YOUTUBE] WARNING: Missing YouTube credentials (token_youtube.json / YOUTUBE_TOKEN_JSON).")
        return deleted_ids

    try:
        ch = yt.channels().list(part="contentDetails", mine=True).execute()
        items = ch.get("items", [])
        if items:
            uploads_pl = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            req = yt.playlistItems().list(part="snippet,contentDetails", playlistId=uploads_pl, maxResults=50)
            pages = 0
            while req and pages < 4:
                res = req.execute()
                for it in res.get("items", []):
                    title = it.get("snippet", {}).get("title", "")
                    vid = it.get("contentDetails", {}).get("videoId", "")
                    if vid and match_episode_text(title, ep_num):
                        candidate_ids.add(vid)
                req = yt.playlistItems().list_next(req, res)
                pages += 1
    except Exception as exc:
        logs.append(f"[YOUTUBE] Channel scan error: {exc}")

    for vid in sorted(candidate_ids):
        if not execute:
            logs.append(f"[YOUTUBE][DRY-RUN] Would delete video ID: {vid}")
            continue
        try:
            _meta = yt.videos().list(part="snippet", id=vid).execute()
            _pub = ((_meta.get("items") or [{}])[0].get("snippet") or {}).get("publishedAt", "")
            if not _is_on_or_after_recall_cutoff(_pub):
                logs.append(f"[YOUTUBE][SKIP-OLD] Giữ nguyên video {vid} (đăng {_pub} < {RECALL_MIN_DATE_VN})")
                continue
            yt.videos().delete(id=vid).execute()
            deleted_ids.append(vid)
            logs.append(f"[YOUTUBE] DELETED video ID: {vid}")
        except Exception as exc:
            logs.append(f"[YOUTUBE] Delete failed for {vid}: {exc}")

    # Clean up any "Deleted video" entries from playlists after deletion
    if execute and deleted_ids:
        try:
            pls = yt.playlists().list(part="id,snippet", mine=True, maxResults=50).execute().get("items", [])
            removed_pl = 0
            for pl in pls:
                req = yt.playlistItems().list(part="id,snippet", playlistId=pl["id"], maxResults=50)
                while req:
                    res = req.execute()
                    for it in res.get("items", []):
                        if it.get("snippet", {}).get("title") in ("Deleted video", "Private video"):
                            yt.playlistItems().delete(id=it["id"]).execute()
                            removed_pl += 1
                    req = yt.playlistItems().list_next(req, res)
            if removed_pl:
                logs.append(f"[YOUTUBE] Cleaned {removed_pl} deleted placeholder(s) from playlists.")
        except Exception as exc:
            logs.append(f"[YOUTUBE] Playlist cleanup warning: {exc}")

    return deleted_ids


def fb_api_request(url: str, method: str = "GET") -> dict:
    if method.upper() == "DELETE":
        try:
            _sep = "&" if "?" in url else "?"
            _meta = fb_api_request(f"{url}{_sep}fields=created_time", method="GET")
            _ct = _meta.get("created_time", "") if isinstance(_meta, dict) else ""
            if not _is_on_or_after_recall_cutoff(_ct):
                print(f"[FACEBOOK][SKIP-OLD] Giữ nguyên bài/video (đăng {_ct} < {RECALL_MIN_DATE_VN})")
                return {"skipped_old": True, "created_time": _ct}
        except Exception:
            pass
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
        return json.loads(raw) if raw else {}


def recall_facebook_episode(env_map: dict, ep_num: int, sheet_fb_pairs: set, execute: bool, logs: list) -> list:
    deleted_pairs = []
    for page_name, page_id, token_keys in FB_PAGES:
        token = ""
        for k in token_keys:
            if env_map.get(k):
                token = env_map[k].strip()
                break
        if not token:
            logs.append(f"[FACEBOOK:{page_name}] WARNING: No page token found in {token_keys}.")
            continue

        target_vids = {vid for pid, vid in sheet_fb_pairs if pid == page_id}

        # Live scan recent 50 videos on the Fanpage
        try:
            list_url = (
                f"https://graph.facebook.com/v19.0/{page_id}/videos?"
                + urllib.parse.urlencode({"fields": "id,title,description", "limit": 50, "access_token": token})
            )
            data = fb_api_request(list_url, method="GET")
            for item in data.get("data", []):
                combined = f"{item.get('title', '')} {item.get('description', '')}"
                if match_episode_text(combined, ep_num):
                    target_vids.add(str(item["id"]))
        except Exception as exc:
            logs.append(f"[FACEBOOK:{page_name}] Video list scan error: {exc}")

        for vid in sorted(target_vids):
            if not execute:
                logs.append(f"[FACEBOOK:{page_name}][DRY-RUN] Would delete video ID: {vid}")
                continue
            try:
                del_url = f"https://graph.facebook.com/v19.0/{vid}?" + urllib.parse.urlencode({"access_token": token})
                res = fb_api_request(del_url, method="DELETE")
                deleted_pairs.append((page_name, page_id, vid))
                logs.append(f"[FACEBOOK:{page_name}] DELETED video ID: {vid} (resp={res})")
            except urllib.error.HTTPError as he:
                body = he.read().decode("utf-8", errors="ignore")
                logs.append(f"[FACEBOOK:{page_name}] Delete failed for {vid}: HTTP {he.code} {body}")
            except Exception as exc:
                logs.append(f"[FACEBOOK:{page_name}] Delete failed for {vid}: {exc}")

    return deleted_pairs


def recall_drive_files(drive, ep_num: int, execute: bool, logs: list) -> list:
    trashed = []
    target_folders = [
        ("01_YouTube_16x9", FOLDER_YT_16X9),
        ("02_Facebook_9x16", FOLDER_FB_9X16),
        ("00_Video_Chunks", FOLDER_VIDEO_CHUNKS),
    ]
    for label, fid in target_folders:
        q = f"'{fid}' in parents and trashed = false"
        res = drive.files().list(q=q, fields="files(id,name)", pageSize=100).execute()
        for fobj in res.get("files", []):
            if match_episode_text(fobj["name"], ep_num):
                if not execute:
                    logs.append(f"[DRIVE:{label}][DRY-RUN] Would trash: {fobj['name']} ({fobj['id']})")
                    continue
                try:
                    drive.files().update(fileId=fobj["id"], body={"trashed": True}).execute()
                    trashed.append(f"{label}/{fobj['name']}")
                    logs.append(f"[DRIVE:{label}] TRASHED: {fobj['name']} ({fobj['id']})")
                except Exception as exc:
                    logs.append(f"[DRIVE:{label}] Trash failed for {fobj['name']}: {exc}")
    return trashed


def inspect_and_update_sheet(sheets, ep_num: int, reason: str, execute: bool, logs: list):
    yt_ids = set()
    fb_pairs = set()
    if sheets is None:
        return yt_ids, fb_pairs

    try:
        res = sheets.spreadsheets().values().get(
            spreadsheetId=SHEET_MANAGEMENT_ID, range="VIDEO_QUEUE!A1:M500"
        ).execute()
        rows = res.get("values", [])
        updates = []
        for idx, row in enumerate(rows[1:], start=2):
            joined = " ".join(str(c) for c in row)
            if not match_episode_text(joined, ep_num):
                continue
            for cell in row:
                yid = extract_yt_id(str(cell))
                if yid:
                    yt_ids.add(yid)
                for pair in extract_fb_video_ids(str(cell)):
                    fb_pairs.add(pair)
            if execute:
                # Pad row safely up to column K (11 cols)
                padded = list(row) + [""] * max(0, 11 - len(row))
                for col_i, val in enumerate(padded):
                    if str(val).strip().lower() in ("published", "pending", "ready", "da xuat", "đã xuất"):
                        padded[col_i] = "RECALLED"
                note = f"[RECALLED {now_vn_str()}] {reason}"
                padded[-1] = f"{padded[-1]} | {note}".strip(" |")
                updates.append({"range": f"VIDEO_QUEUE!A{idx}:K{idx}", "values": [padded[:11]]})

        if execute and updates:
            sheets.spreadsheets().values().batchUpdate(
                spreadsheetId=SHEET_MANAGEMENT_ID,
                body={"valueInputOption": "USER_ENTERED", "data": updates},
            ).execute()
            logs.append(f"[SHEETS] Updated {len(updates)} row(s) in VIDEO_QUEUE to RECALLED.")
    except Exception as exc:
        logs.append(f"[SHEETS] Warning reading/updating VIDEO_QUEUE: {exc}")

    return yt_ids, fb_pairs


def process_recall(base_dir: str, cli_episodes: list, reason: str, execute: bool, enqueue_only: bool) -> int:
    env_map = load_env_files(base_dir)
    drive_creds = load_google_creds(
        base_dir,
        ["GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON"],
        ["token_drive_sheets.json", "token_drive.json", "token.json"],
    )
    if drive_creds is None:
        print("ERROR: Missing Drive/Sheets OAuth token (token_drive_sheets.json / GDRIVE_TOKEN_JSON).", file=sys.stderr)
        return 1

    yt_creds = load_google_creds(
        base_dir,
        ["YOUTUBE_TOKEN_JSON", "YT_TOKEN_JSON"],
        ["token_youtube.json", "youtube_token.json"],
    )

    drive = build("drive", "v3", credentials=drive_creds, cache_discovery=False)
    sheets = build("sheets", "v4", credentials=drive_creds, cache_discovery=False)
    yt = build("youtube", "v3", credentials=yt_creds, cache_discovery=False) if yt_creds else None

    if enqueue_only:
        for ep in cli_episodes:
            job = enqueue_recall_command(drive, ep, reason)
            print(json.dumps({"enqueued": job}, ensure_ascii=False))
        return 0

    # Load pending queue from Drive
    queue_fid, queue_data = drive_read_json(drive, FOLDER_SYSTEM_KEYWORDS, RECALL_QUEUE_FILENAME)
    if not isinstance(queue_data, dict):
        queue_data = {"schema_version": "1.0", "pending": [], "completed": []}

    jobs = []
    for item in queue_data.get("pending", []):
        if item.get("status", "PENDING") == "PENDING":
            jobs.append(item)

    existing_eps = {int(j.get("episode", -1)) for j in jobs}
    for ep in cli_episodes:
        if ep not in existing_eps:
            jobs.append({
                "job_id": f"CLI_RECALL_KY{ep}_{now_vn_compact()}",
                "episode": int(ep),
                "title": f"Kỳ {ep}",
                "reason": reason or "Thu hồi khẩn cấp theo lệnh CLI",
                "requested_at": now_vn_str(),
                "status": "PENDING",
            })

    if not jobs:
        print("RECALL_QUEUE_EMPTY: No pending recall jobs.")
        return 0

    logs = [
        "======================================================================",
        f"KONCAUHE REAL RECALL EXECUTION LOG — {now_vn_str()}",
        f"Mode: {'EXECUTE' if execute else 'DRY-RUN'} | Jobs: {len(jobs)}",
        "======================================================================",
    ]

    completed_list = queue_data.setdefault("completed", [])
    remaining_pending = []

    for job in jobs:
        ep = int(job["episode"])
        j_reason = job.get("reason", reason)
        logs.append(f"\n--- PROCESSING RECALL: Ky {ep} ({job.get('job_id')}) | Reason: {j_reason} ---")

        sheet_yt_ids, sheet_fb_pairs = inspect_and_update_sheet(sheets, ep, j_reason, execute, logs)
        yt_del = recall_youtube_episode(yt, ep, sheet_yt_ids, execute, logs)
        fb_del = recall_facebook_episode(env_map, ep, sheet_fb_pairs, execute, logs)
        drv_del = recall_drive_files(drive, ep, execute, logs)

        summary = {
            "youtube_deleted": yt_del,
            "facebook_deleted": [f"{p}:{v}" for p, _, v in fb_del],
            "drive_trashed": drv_del,
            "executed_at": now_vn_str(),
        }
        logs.append(f"[SUMMARY Ky {ep}] {json.dumps(summary, ensure_ascii=False)}")

        if execute:
            job["status"] = "COMPLETED"
            job["result"] = summary
            completed_list.insert(0, job)
        else:
            remaining_pending.append(job)

    if execute:
        queue_data["pending"] = remaining_pending
        queue_data["completed"] = completed_list[:50]
        queue_data["updated_at"] = now_vn_str()
        drive_write_text(
            drive,
            FOLDER_SYSTEM_KEYWORDS,
            RECALL_QUEUE_FILENAME,
            json.dumps(queue_data, ensure_ascii=False, indent=2),
            mime="application/json",
            existing_id=queue_fid,
        )

    log_text = "\n".join(logs) + "\n"
    print(log_text)
    if execute:
        log_name = f"GH_RECALL_LOG_{now_vn_compact()}.txt"
        drive_write_text(drive, FOLDER_ERROR_LOGS, log_name, log_text, mime="text/plain")
        print(f"LOG_UPLOADED: {log_name}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="KONCAUHE Real Cross-Platform Video Recall Engine")
    parser.add_argument("--base-dir", default=os.path.dirname(os.path.abspath(__file__)), help="Project root directory")
    parser.add_argument("--episodes", default="", help="Comma-separated episode numbers to recall (e.g. 18 or 17,18)")
    parser.add_argument("--reason", default="Lỗi intro/outro — thu hồi để Re-render bản chuẩn mới", help="Recall reason")
    parser.add_argument("--execute", action="store_true", help="Execute actual deletions on YouTube, Facebook, Drive, Sheets")
    parser.add_argument("--enqueue-only", action="store_true", help="Only enqueue recall jobs into Drive RECALL_COMMAND_QUEUE.json")
    args = parser.parse_args()

    cli_eps = []
    if args.episodes.strip():
        for tok in re.split(r"[,\s]+", args.episodes.strip()):
            if tok.isdigit():
                cli_eps.append(int(tok))

    sys.exit(process_recall(args.base_dir, cli_eps, args.reason, args.execute, args.enqueue_only))


if __name__ == "__main__":
    main()