#!/usr/bin/env python3
"""
KONCAUHE Per-Post Unique ID Registry & Strict Exact-ID Recall Resolver.
Every published post/video gets a unique immutable `post_uid` (e.g. KCH-YT-20261224-080512-A1B2C3).
Safe Recall resolves ONLY exact platform IDs bound to the requested post_uid / batch_uid / explicit IDs.
NEVER scans channels by title or regex.
"""
import re
import uuid
import hashlib
from datetime import datetime, timezone, timedelta

VN_TZ = timezone(timedelta(hours=7))

PLATFORM_CODES = {
    "youtube": "YT",
    "yt": "YT",
    "yt_main": "YT",
    "yt_shorts": "YTS",
    "facebook": "FB",
    "fb": "FB",
    "fb_koncauhe": "FBK",
    "fb_dadong": "FBD",
    "blogspot": "BG",
    "tiktok": "TT",
    "instagram": "IG",
}


def _now_vn_compact():
    return datetime.now(VN_TZ).strftime("%Y%m%d-%H%M%S")


def generate_post_uid(platform="POST", stem="", video_id=""):
    plat = PLATFORM_CODES.get(str(platform or "").strip().lower(), "POST")
    ts = _now_vn_compact()
    if video_id:
        h = hashlib.sha1(f"{plat}:{video_id}".encode("utf-8")).hexdigest()[:6].upper()
    else:
        h = uuid.uuid4().hex[:6].upper()
    return f"KCH-{plat}-{ts}-{h}"


def generate_batch_uid(stem="", ky=None):
    ts = _now_vn_compact()
    seed = f"{ky or ''}:{stem or ''}:{uuid.uuid4().hex[:8]}"
    h = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:6].upper()
    ky_part = f"KY{int(ky):02d}-" if (ky is not None and str(ky).isdigit()) else ""
    return f"KCH-BATCH-{ky_part}{ts}-{h}"


def _extract_video_id_from_rec(rec):
    if not isinstance(rec, dict):
        return "", ""
    yt = str(rec.get("youtube_video_id") or rec.get("yt_video_id") or "").strip()
    fb = str(rec.get("fb_video_id") or rec.get("facebook_video_id") or "").strip()
    vid = str(rec.get("video_id") or rec.get("post_id") or "").strip()
    url = str(rec.get("url") or rec.get("video_url") or rec.get("post_url") or "").strip()
    plat = str(rec.get("platform") or rec.get("channel") or "").strip().lower()

    if not yt and ("youtu" in url or "youtube" in plat or plat.startswith("yt")):
        m = re.search(r"(?:youtu\.be/|v=|shorts/)([A-Za-z0-9_-]{11})", url)
        yt = m.group(1) if m else (vid if len(vid) == 11 else "")
    if not fb and ("facebook.com" in url or "fb" in plat or "facebook" in plat):
        m = re.search(r"/(?:videos|reel|posts)/(\d{8,25})", url)
        fb = m.group(1) if m else (vid if vid.isdigit() and len(vid) >= 8 else "")
    return yt, fb


def ensure_record_post_uid(rec):
    """Ensure a single published history record has an immutable post_uid."""
    if not isinstance(rec, dict):
        return rec
    if rec.get("post_uid") and str(rec["post_uid"]).strip():
        return rec
    yt, fb = _extract_video_id_from_rec(rec)
    plat = str(rec.get("platform") or "").strip().lower()
    if not plat:
        plat = "youtube" if yt else ("facebook" if fb else "post")
    if yt:
        rec["post_uid"] = f"KCH-YT-{yt}"
        rec.setdefault("youtube_video_id", yt)
    elif fb:
        rec["post_uid"] = f"KCH-FB-{fb}"
        rec.setdefault("fb_video_id", fb)
    else:
        rec["post_uid"] = generate_post_uid(plat, stem=str(rec.get("stem") or rec.get("title") or ""))
    rec.setdefault("status", "PUBLISHED")
    return rec


def ensure_history_post_uids(data):
    """Walk PUBLISHED_HISTORY.json (list or dict with items/history/records) and assign post_uid to every entry."""
    if isinstance(data, list):
        for item in data:
            ensure_record_post_uid(item)
        return data
    if isinstance(data, dict):
        for key in ("items", "history", "records", "published"):
            arr = data.get(key)
            if isinstance(arr, list):
                for item in arr:
                    ensure_record_post_uid(item)
        if any(k in data for k in ("youtube_video_id", "fb_video_id", "video_id", "url")):
            ensure_record_post_uid(data)
    return data


def resolve_strict_recall_targets(history_data, post_uids=None, yt_ids=None, fb_ids=None, drive_ids=None):
    """
    Strictly resolve exact platform IDs from PUBLISHED_HISTORY.json using ONLY:
      - exact post_uid or batch_uid matches
      - explicitly provided youtube_ids / fb_ids / drive_ids
    Returns dict: {matched_post_uids, youtube_ids, fb_ids, drive_ids, matched_records}
    """
    req_uids = {str(x).strip() for x in (post_uids or []) if str(x).strip()}
    out_yt = {str(x).strip() for x in (yt_ids or []) if str(x).strip()}
    out_fb = {str(x).strip() for x in (fb_ids or []) if str(x).strip()}
    out_drv = {str(x).strip() for x in (drive_ids or []) if str(x).strip()}
    matched_uids = set(req_uids)
    matched_records = []

    records = []
    if isinstance(history_data, list):
        records = history_data
    elif isinstance(history_data, dict):
        for key in ("items", "history", "records", "published"):
            if isinstance(history_data.get(key), list):
                records.extend(history_data[key])

    for rec in records:
        if not isinstance(rec, dict):
            continue
        ensure_record_post_uid(rec)
        puid = str(rec.get("post_uid") or "").strip()
        buid = str(rec.get("batch_uid") or "").strip()
        yt, fb = _extract_video_id_from_rec(rec)
        dfid = str(rec.get("drive_file_id") or rec.get("file_id") or "").strip()

        hit = False
        if req_uids and (puid in req_uids or (buid and buid in req_uids)):
            hit = True
        if yt and yt in out_yt:
            hit = True
        if fb and fb in out_fb:
            hit = True
        if dfid and dfid in out_drv:
            hit = True

        if hit:
            if puid:
                matched_uids.add(puid)
            if yt:
                out_yt.add(yt)
            if fb:
                out_fb.add(fb)
            if dfid:
                out_drv.add(dfid)
            matched_records.append(rec)

    return {
        "matched_post_uids": sorted(matched_uids),
        "youtube_ids": sorted(out_yt),
        "fb_ids": sorted(out_fb),
        "drive_ids": sorted(out_drv),
        "matched_records": matched_records,
    }


def remove_recalled_from_history(history_data, matched_post_uids, youtube_ids, fb_ids):
    """Remove recalled entries from PUBLISHED_HISTORY.json in-place; returns count removed."""
    uids = set(matched_post_uids or [])
    yts = set(youtube_ids or [])
    fbs = set(fb_ids or [])

    def _keep(rec):
        if not isinstance(rec, dict):
            return True
        ensure_record_post_uid(rec)
        puid = str(rec.get("post_uid") or "").strip()
        yt, fb = _extract_video_id_from_rec(rec)
        if puid and puid in uids:
            return False
        if yt and yt in yts:
            return False
        if fb and fb in fbs:
            return False
        return True

    removed = 0
    if isinstance(history_data, list):
        before = len(history_data)
        kept = [r for r in history_data if _keep(r)]
        history_data[:] = kept
        removed += before - len(kept)
    elif isinstance(history_data, dict):
        for key in ("items", "history", "records", "published"):
            arr = history_data.get(key)
            if isinstance(arr, list):
                before = len(arr)
                kept = [r for r in arr if _keep(r)]
                history_data[key] = kept
                removed += before - len(kept)
    return removed
