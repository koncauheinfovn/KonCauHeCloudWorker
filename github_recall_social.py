#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

"""
KONCAUHE GitHub Actions Safe Recall Engine (STRICT EXACT-ID ONLY).
Deletes ONLY exact YouTube / Facebook / Drive IDs bound to the requested post_uid or explicit IDs.
NEVER scans YouTube/Facebook channels by title or regex.
RECALL ONLY — NEVER auto-restores or re-queues deleted items.
"""
import os
import io
import json
import sys
import argparse
import requests
from datetime import datetime, timezone, timedelta
from pathlib import Path

from kch_post_id_registry import (
    ensure_history_post_uids,
    resolve_strict_recall_targets,
    remove_recalled_from_history,
)

VN_TZ = timezone(timedelta(hours=7))
PUBLISHED_HISTORY_FILE_ID = os.environ.get("PUBLISHED_HISTORY_FILE_ID", "1FIL6eTEhbB3SsWxvRsRZ2JmToVpAoItx").strip()
PROTECTED_KEYWORDS = ("00_brand_assets", "brand_assets", "logo.png", "intro_chung", "outro_chung")


def _split_csv(val):
    if not val:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return [x.strip() for x in str(val).replace(";", ",").split(",") if x.strip()]


def _load_drive_service():
    try:
        from google.oauth2.credentials import Credentials as UserCredentials
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except Exception as e:
        print(f"[DRIVE] Missing google-api-python-client: {e}")
        return None

    sa_raw = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    if sa_raw:
        try:
            info = json.loads(sa_raw)
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/drive"]
            )
            return build("drive", "v3", credentials=creds, cache_discovery=False)
        except Exception as e:
            print(f"[DRIVE] Service account init warn: {e}")

    for env_k in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON", "TOKEN_JSON"):
        tok_raw = os.environ.get(env_k, "").strip()
        if tok_raw:
            try:
                info = json.loads(tok_raw)
                creds = UserCredentials.from_authorized_user_info(info)
                return build("drive", "v3", credentials=creds, cache_discovery=False)
            except Exception as e:
                print(f"[DRIVE] Token {env_k} init warn: {e}")
    return None


def _load_youtube_services():
    services = []
    try:
        from google.oauth2.credentials import Credentials as UserCredentials
        from googleapiclient.discovery import build
    except Exception as e:
        print(f"[YT] Missing google-api-python-client: {e}")
        return services

    for env_k in (
        "YOUTUBE_TOKEN_JSON",
        "YOUTUBE_TOKEN_2_JSON",
        "TOKEN_YOUTUBE_JSON",
        "TOKEN_YOUTUBE_2_JSON",
        "YT_TOKEN_JSON",
    ):
        raw = os.environ.get(env_k, "").strip()
        if not raw:
            continue
        try:
            info = json.loads(raw)
            creds = UserCredentials.from_authorized_user_info(info)
            svc = build("youtube", "v3", credentials=creds, cache_discovery=False)
            services.append((env_k, svc))
        except Exception as e:
            print(f"[YT] {env_k} init warn: {e}")
    return services


def _read_drive_json(drive, file_id):
    if not drive or not file_id:
        return None
    try:
        data = drive.files().get_media(fileId=file_id).execute()
        return json.loads(data.decode("utf-8", errors="ignore"))
    except Exception as e:
        print(f"[DRIVE] Read {file_id} failed: {e}")
        return None


def _write_drive_json(drive, file_id, obj):
    if not drive or not file_id:
        return False
    try:
        from googleapiclient.http import MediaIoBaseUpload
        raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        media = MediaIoBaseUpload(io.BytesIO(raw), mimetype="application/json", resumable=False)
        drive.files().update(fileId=file_id, media_body=media).execute()
        return True
    except Exception as e:
        print(f"[DRIVE] Update {file_id} failed: {e}")
        return False


def _delete_youtube_ids(yt_ids):
    results = {}
    if not yt_ids:
        return results
    services = _load_youtube_services()
    if not services:
        for vid in yt_ids:
            results[vid] = "NO_YT_TOKEN"
        return results
    for vid in yt_ids:
        deleted = False
        last_err = ""
        for name, svc in services:
            try:
                svc.videos().delete(id=vid).execute()
                results[vid] = f"DELETED_VIA_{name}"
                print(f"[YT OK] Deleted exact video ID {vid} via {name}")
                deleted = True
                break
            except Exception as e:
                last_err = str(e)[:140]
                if "404" in last_err or "videoNotFound" in last_err:
                    continue
        if not deleted:
            results[vid] = f"NOT_DELETED ({last_err})"
            print(f"[YT WARN] {vid}: {last_err}")
    return results


def _delete_facebook_ids(fb_ids):
    results = {}
    if not fb_ids:
        return results
    tokens = []
    for env_k in ("FB_PAGE_ACCESS_TOKEN", "FB_TOKEN_KONCAUHE", "FB_TOKEN_DADONG", "FACEBOOK_ACCESS_TOKEN"):
        v = os.environ.get(env_k, "").strip()
        if v and v not in tokens:
            tokens.append(v)
    if not tokens:
        for fid in fb_ids:
            results[fid] = "NO_FB_TOKEN"
        return results

    for fid in fb_ids:
        deleted = False
        last_err = ""
        for tok in tokens:
            try:
                r = requests.delete(
                    f"https://graph.facebook.com/v19.0/{fid}",
                    params={"access_token": tok},
                    timeout=20,
                )
                if r.status_code in (200, 204):
                    results[fid] = "DELETED"
                    print(f"[FB OK] Deleted exact video/post ID {fid}")
                    deleted = True
                    break
                last_err = f"HTTP {r.status_code}: {r.text[:120]}"
            except Exception as e:
                last_err = str(e)[:120]
        if not deleted:
            results[fid] = f"NOT_DELETED ({last_err})"
            print(f"[FB WARN] {fid}: {last_err}")
    return results


def _trash_drive_ids(drive, drive_ids):
    results = {}
    if not drive_ids:
        return results
    if not drive:
        for fid in drive_ids:
            results[fid] = "NO_DRIVE_TOKEN"
        return results
    for fid in drive_ids:
        if fid == PUBLISHED_HISTORY_FILE_ID:
            results[fid] = "SKIPPED_PROTECTED_HISTORY"
            continue
        try:
            meta = drive.files().get(fileId=fid, fields="id,name,mimeType,trashed").execute()
            name_low = str(meta.get("name") or "").lower()
            if name_low.endswith(".pdf") or any(k in name_low for k in PROTECTED_KEYWORDS):
                results[fid] = f"SKIPPED_PROTECTED ({meta.get('name')})"
                print(f"[DRIVE SAFE] Skipped protected file {fid}: {meta.get('name')}")
                continue
            if meta.get("trashed"):
                results[fid] = "ALREADY_TRASHED"
                continue
            drive.files().update(fileId=fid, body={"trashed": True}).execute()
            results[fid] = f"TRASHED ({meta.get('name')})"
            print(f"[DRIVE OK] Trashed exact file {fid} ({meta.get('name')})")
        except Exception as e:
            results[fid] = f"ERR ({str(e)[:120]})"
            print(f"[DRIVE WARN] {fid}: {e}")
    return results


def main():
    ap = argparse.ArgumentParser(description="KONCAUHE Strict Exact-ID Safe Recall")
    ap.add_argument("--post-uid", default="", help="Comma-separated exact post_uid / batch_uid values")
    ap.add_argument("--youtube-ids", default="", help="Comma-separated exact YouTube video IDs")
    ap.add_argument("--fb-ids", default="", help="Comma-separated exact Facebook video/post IDs")
    ap.add_argument("--drive-ids", default="", help="Comma-separated exact Google Drive file IDs")
    ap.add_argument("--reason", default="", help="Recall reason")
    ap.add_argument("--request-file", default="", help="Optional JSON recall request file")
    args = ap.parse_args()

    post_uids = _split_csv(args.post_uid)
    yt_ids = _split_csv(args.youtube_ids)
    fb_ids = _split_csv(args.fb_ids)
    drive_ids = _split_csv(args.drive_ids)
    reason = args.reason.strip()

    if args.request_file and Path(args.request_file).is_file():
        req_data = json.loads(Path(args.request_file).read_text(encoding="utf-8", errors="ignore"))
        if isinstance(req_data, dict):
            post_uids += _split_csv(req_data.get("post_uid") or req_data.get("post_uids"))
            yt_ids += _split_csv(req_data.get("youtube_ids"))
            fb_ids += _split_csv(req_data.get("fb_ids"))
            drive_ids += _split_csv(req_data.get("drive_ids"))
            reason = reason or str(req_data.get("reason") or "")

    # HARD SAFETY GATE: Refuse unless at least one exact ID or post_uid is provided
    if not (post_uids or yt_ids or fb_ids or drive_ids):
        print("[ABORT SAFE] Không có post_uid hoặc Video ID cụ thể. Cấm quét kênh theo tiêu đề/regex!")
        sys.exit(2)

    drive = _load_drive_service()
    history_data = _read_drive_json(drive, PUBLISHED_HISTORY_FILE_ID) if drive else None
    if history_data is not None:
        ensure_history_post_uids(history_data)

    resolved = resolve_strict_recall_targets(
        history_data or [],
        post_uids=post_uids,
        yt_ids=yt_ids,
        fb_ids=fb_ids,
        drive_ids=drive_ids,
    )

    print("=== KONCAUHE EXACT-ID SAFE RECALL ===")
    print("post_uids :", resolved["matched_post_uids"])
    print("youtube   :", resolved["youtube_ids"])
    print("facebook  :", resolved["fb_ids"])
    print("drive     :", resolved["drive_ids"])
    print("reason    :", reason or "(not specified)")

    yt_res = _delete_youtube_ids(resolved["youtube_ids"])
    fb_res = _delete_facebook_ids(resolved["fb_ids"])
    drv_res = _trash_drive_ids(drive, resolved["drive_ids"])

    history_removed = 0
    if history_data is not None and (resolved["matched_post_uids"] or resolved["youtube_ids"] or resolved["fb_ids"]):
        history_removed = remove_recalled_from_history(
            history_data,
            resolved["matched_post_uids"],
            resolved["youtube_ids"],
            resolved["fb_ids"],
        )
        if history_removed > 0:
            ok_hist = _write_drive_json(drive, PUBLISHED_HISTORY_FILE_ID, history_data)
            print(f"[HISTORY] Removed {history_removed} recalled entries from PUBLISHED_HISTORY.json (saved={ok_hist})")

    receipt = {
        "recalled_at": datetime.now(VN_TZ).isoformat(),
        "auto_restore": False,
        "status": "RECALLED",
        "reason": reason,
        "matched_post_uids": resolved["matched_post_uids"],
        "youtube": yt_res,
        "facebook": fb_res,
        "drive": drv_res,
        "history_removed": history_removed,
    }
    Path("recall_audit_log.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
