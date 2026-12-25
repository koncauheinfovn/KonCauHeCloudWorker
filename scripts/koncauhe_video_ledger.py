"""Unified kch_video_id ledger and 3-tier purge module (Social + Drive + GitHub)."""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger("koncauhe_video_ledger")

VN_TZ = timezone(timedelta(hours=7))
DEFAULT_QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
LEDGER_FILENAME = "VIDEO_LEDGER.json"
PUBLISHED_HISTORY_FILENAME = "PUBLISHED_HISTORY.json"
PUBLISHED_HISTORY_ID = "1-xcU2GKZysHokCc5ZXLUQSynINN36M6v"

PROTECTED_DRIVE_IDS = frozenset({
    "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY",  # 00_Brand_Assets
    "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH",  # Queue folder
    "136ctV_VRCcklmW4OL4j5Zk81D7a9ORey",  # SCREEN_COMMAND_CONFIG.json
    "1-xcU2GKZysHokCc5ZXLUQSynINN36M6v",  # PUBLISHED_HISTORY.json
    "1wHRzr6lgzHl6MMRcErWeBanHfnAUhJqX",  # LIVE_PIPELINE_PROGRESS.json
    "1YKQJ-ILXNm0BgqJixnuon0IdslTquVGg",  # KONCAUHE_PIPELINE_SSOT.json
})


def _now_vn_str() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def generate_kch_video_id(prefix: str = "KCH") -> str:
    """Generate unique ID formatted as PREFIX-YYYYMMDD-HHMMSS-<8HEX> in UTC+7."""
    ts = datetime.now(VN_TZ).strftime("%Y%m%d-%H%M%S")
    rand_hex = uuid.uuid4().hex[:8].upper()
    clean_prefix = re.sub(r"[^A-Za-z0-9]", "", str(prefix or "KCH")).upper() or "KCH"
    return f"{clean_prefix}-{ts}-{rand_hex}"


def _find_json_file(drive_service: Any, folder_id: str, filename: str) -> Optional[str]:
    safe_name = filename.replace("'", "\\'")
    q = f"'{folder_id}' in parents and name = '{safe_name}' and trashed = false"
    res = drive_service.files().list(
        q=q, fields="files(id, name, modifiedTime)", pageSize=5
    ).execute()
    files = res.get("files") or []
    return files[0]["id"] if files else None


def _read_json_file(drive_service: Any, file_id: str) -> Dict[str, Any]:
    raw = drive_service.files().get_media(fileId=file_id).execute()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def _write_json_file(
    drive_service: Any,
    folder_id: str,
    filename: str,
    payload: Dict[str, Any],
    file_id: Optional[str] = None,
) -> str:
    from googleapiclient.http import MediaInMemoryUpload

    body_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaInMemoryUpload(body_bytes, mimetype="application/json", resumable=False)
    if file_id:
        drive_service.files().update(fileId=file_id, media_body=media, fields="id").execute()
        return file_id
    created = drive_service.files().create(
        body={"name": filename, "parents": [folder_id]},
        media_body=media,
        fields="id",
    ).execute()
    return str(created.get("id") or "")


def _empty_ledger() -> Dict[str, Any]:
    return {"schema_version": "1.0", "updated_at_vn": _now_vn_str(), "videos": {}}


def load_video_ledger(
    drive_service: Any, queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID
) -> Dict[str, Any]:
    """Load VIDEO_LEDGER.json from the Drive queue folder."""
    folder = queue_folder_id or DEFAULT_QUEUE_FOLDER_ID
    try:
        fid = _find_json_file(drive_service, folder, LEDGER_FILENAME)
        if fid:
            data = _read_json_file(drive_service, fid)
            if "videos" not in data or not isinstance(data["videos"], dict):
                data["videos"] = {}
            data["_drive_file_id"] = fid
            return data
    except Exception as exc:
        log.warning("Failed to load %s: %s", LEDGER_FILENAME, exc)
    return _empty_ledger()


def save_video_ledger(
    drive_service: Any,
    queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID,
    ledger: Optional[Dict[str, Any]] = None,
) -> str:
    """Persist VIDEO_LEDGER.json to the Drive queue folder."""
    folder = queue_folder_id or DEFAULT_QUEUE_FOLDER_ID
    data = dict(ledger or _empty_ledger())
    fid = data.pop("_drive_file_id", None) or _find_json_file(
        drive_service, folder, LEDGER_FILENAME
    )
    data.setdefault("schema_version", "1.0")
    data.setdefault("videos", {})
    data["updated_at_vn"] = _now_vn_str()
    saved_id = _write_json_file(drive_service, folder, LEDGER_FILENAME, data, file_id=fid)
    return saved_id


def _normalize_social_entry(entry: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not entry or not isinstance(entry, dict):
        return None
    metrics = dict(entry.get("metrics") or {})
    return {
        "video_id": str(entry.get("video_id") or ""),
        "url": str(entry.get("url") or ""),
        "page_id": str(entry.get("page_id") or ""),
        "published_at": str(entry.get("published_at") or _now_vn_str()),
        "metrics": {
            "views": int(metrics.get("views") or 0),
            "likes": int(metrics.get("likes") or 0),
            "comments": int(metrics.get("comments") or 0),
        },
    }


def _find_existing_id_by_stem(videos: Dict[str, Any], stem: str) -> Optional[str]:
    if not stem:
        return None
    target = stem.strip().lower()
    for vid, rec in reversed(list(videos.items())):
        if not isinstance(rec, dict):
            continue
        if rec.get("status") == "RECALLED_AND_PURGED":
            continue
        if str(rec.get("stem") or "").strip().lower() == target:
            return vid
    return None


def register_published_video(
    drive_service: Any,
    queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID,
    record: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Register or update a kch_video_id record in VIDEO_LEDGER.json."""
    folder = queue_folder_id or DEFAULT_QUEUE_FOLDER_ID
    rec_in = dict(record or {})
    ledger = load_video_ledger(drive_service, folder)
    videos = ledger.setdefault("videos", {})

    stem = str(rec_in.get("stem") or "")
    kch_id = str(rec_in.get("kch_video_id") or "").strip()
    if not kch_id and stem:
        kch_id = _find_existing_id_by_stem(videos, stem) or ""
    if not kch_id:
        kch_id = generate_kch_video_id()

    existing = dict(videos.get(kch_id) or {})
    env_in = dict(rec_in.get("environment") or {})
    env_old = dict(existing.get("environment") or {})
    environment = {
        "gh_repo": str(env_in.get("gh_repo") or env_old.get("gh_repo") or os.getenv("GITHUB_REPOSITORY", "")),
        "gh_run_id": str(env_in.get("gh_run_id") or env_old.get("gh_run_id") or os.getenv("GITHUB_RUN_ID", "")),
        "gh_workflow": str(env_in.get("gh_workflow") or env_old.get("gh_workflow") or os.getenv("GITHUB_WORKFLOW", "")),
        "runner": str(env_in.get("runner") or env_old.get("runner") or os.getenv("RUNNER_NAME", "github-actions")),
        "created_at_vn": str(env_old.get("created_at_vn") or env_in.get("created_at_vn") or _now_vn_str()),
    }

    social_old = dict(existing.get("social_publications") or {})
    social_in = dict(rec_in.get("social_publications") or {})
    social_publications: Dict[str, Any] = {}
    for key in ("youtube_16x9", "facebook_koncauhe", "facebook_dadong"):
        if key in social_in and social_in[key]:
            social_publications[key] = _normalize_social_entry(social_in[key])
        elif key in social_old and social_old[key]:
            social_publications[key] = _normalize_social_entry(social_old[key])
        else:
            social_publications[key] = None
    for key, val in social_in.items():
        if key not in social_publications and val:
            social_publications[key] = _normalize_social_entry(val)

    art_old = dict(existing.get("artifacts_manifest") or {})
    art_in = dict(rec_in.get("artifacts_manifest") or {})
    out_ids: List[str] = []
    for src in (art_old.get("drive_output_file_ids") or [], art_in.get("drive_output_file_ids") or []):
        for item in src:
            sid = str(item or "").strip()
            if sid and sid not in out_ids:
                out_ids.append(sid)
    artifacts_manifest = {
        "drive_json_file_id": str(art_in.get("drive_json_file_id") or art_old.get("drive_json_file_id") or ""),
        "drive_assets_folder_id": str(art_in.get("drive_assets_folder_id") or art_old.get("drive_assets_folder_id") or ""),
        "drive_output_file_ids": out_ids,
        "github_run_id": str(art_in.get("github_run_id") or art_old.get("github_run_id") or environment["gh_run_id"]),
    }

    merged = {
        "kch_video_id": kch_id,
        "status": str(rec_in.get("status") or "PUBLISHED"),
        "title": str(rec_in.get("title") or existing.get("title") or ""),
        "mode": str(rec_in.get("mode") or existing.get("mode") or ""),
        "ky": rec_in.get("ky") if rec_in.get("ky") is not None else existing.get("ky"),
        "stem": stem or str(existing.get("stem") or ""),
        "environment": environment,
        "social_publications": social_publications,
        "artifacts_manifest": artifacts_manifest,
        "updated_at_vn": _now_vn_str(),
    }
    videos[kch_id] = merged
    save_video_ledger(drive_service, folder, ledger)
    return merged


def _trash_drive_id(drive_service: Any, file_id: str) -> Dict[str, Any]:
    fid = str(file_id or "").strip()
    if not fid:
        return {"id": fid, "status": "skipped_empty"}
    if fid in PROTECTED_DRIVE_IDS:
        return {"id": fid, "status": "skipped_protected"}
    try:
        drive_service.files().update(fileId=fid, body={"trashed": True}).execute()
        return {"id": fid, "status": "trashed"}
    except Exception as exc:
        return {"id": fid, "status": "error", "error": str(exc)}


def _delete_github_run_artifacts(gh_repo: str, gh_run_id: str, gh_token: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    if not (gh_repo and gh_run_id and gh_token):
        return results
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "KonCauHeVideoLedger/1.0",
    }
    list_url = f"https://api.github.com/repos/{gh_repo}/actions/runs/{gh_run_id}/artifacts?per_page=100"
    try:
        req = urllib.request.Request(list_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for art in data.get("artifacts") or []:
            aid = art.get("id")
            if not aid:
                continue
            del_url = f"https://api.github.com/repos/{gh_repo}/actions/artifacts/{aid}"
            try:
                dreq = urllib.request.Request(del_url, headers=headers, method="DELETE")
                with urllib.request.urlopen(dreq, timeout=30):
                    results.append({"artifact_id": aid, "name": art.get("name"), "status": "deleted"})
            except Exception as derr:
                results.append({"artifact_id": aid, "name": art.get("name"), "status": "error", "error": str(derr)})
    except urllib.error.URLError as exc:
        results.append({"status": "error", "error": str(exc)})
    except Exception as exc:
        results.append({"status": "error", "error": str(exc)})
    return results


def _unlock_published_history(
    drive_service: Any,
    queue_folder_id: str,
    kch_video_id: str,
    ky: Any = None,
    stem: str = "",
) -> bool:
    fid = _find_json_file(drive_service, queue_folder_id, PUBLISHED_HISTORY_FILENAME) or PUBLISHED_HISTORY_ID
    try:
        hist = _read_json_file(drive_service, fid)
    except Exception as exc:
        log.warning("Failed to read %s during purge: %s", PUBLISHED_HISTORY_FILENAME, exc)
        return False

    changed = False
    stem_low = str(stem or "").strip().lower()
    if stem_low and isinstance(hist.get("published_stems"), list):
        new_stems = [s for s in hist["published_stems"] if str(s or "").strip().lower() != stem_low]
        if len(new_stems) != len(hist["published_stems"]):
            hist["published_stems"] = new_stems
            changed = True

    if ky is not None and isinstance(hist.get("published_kys"), list):
        try:
            ky_int = int(ky)
            new_kys = [k for k in hist["published_kys"] if int(k) != ky_int]
            if len(new_kys) != len(hist["published_kys"]):
                hist["published_kys"] = new_kys
                changed = True
        except Exception:
            pass

    if isinstance(hist.get("records"), list):
        new_recs = []
        for rec in hist["records"]:
            if not isinstance(rec, dict):
                new_recs.append(rec)
                continue
            r_vid = str(rec.get("kch_video_id") or "").strip()
            r_stem = str(rec.get("stem") or "").strip().lower()
            r_ky = rec.get("ky")
            match_id = r_vid and r_vid == kch_video_id
            match_stem = stem_low and r_stem == stem_low
            match_ky = ky is not None and r_ky is not None and str(r_ky) == str(ky)
            if match_id or match_stem or (match_ky and not r_stem):
                changed = True
                continue
            new_recs.append(rec)
        hist["records"] = new_recs

    if changed:
        hist["updated_at_vn"] = _now_vn_str()
        _write_json_file(drive_service, queue_folder_id, PUBLISHED_HISTORY_FILENAME, hist, file_id=fid)
    return changed


def purge_drive_and_github_for_video_id(
    drive_service: Any,
    queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID,
    kch_video_id: str = "",
    gh_token: str = "",
    gh_repo: str = "",
    reason: str = "",
) -> Dict[str, Any]:
    """Purge Drive artifacts, GitHub run artifacts, and unlock PUBLISHED_HISTORY.json."""
    folder = queue_folder_id or DEFAULT_QUEUE_FOLDER_ID
    ledger = load_video_ledger(drive_service, folder)
    videos = ledger.setdefault("videos", {})
    rec = videos.get(kch_video_id)
    if not isinstance(rec, dict):
        return {"ok": False, "kch_video_id": kch_video_id, "error": "kch_video_id not found in VIDEO_LEDGER.json"}

    manifest = dict(rec.get("artifacts_manifest") or {})
    drive_targets: List[str] = []
    for key in ("drive_json_file_id", "drive_assets_folder_id"):
        val = str(manifest.get(key) or "").strip()
        if val and val not in drive_targets:
            drive_targets.append(val)
    for val in manifest.get("drive_output_file_ids") or []:
        sval = str(val or "").strip()
        if sval and sval not in drive_targets:
            drive_targets.append(sval)

    drive_results = [_trash_drive_id(drive_service, fid) for fid in drive_targets]
    gh_run_id = str(manifest.get("github_run_id") or (rec.get("environment") or {}).get("gh_run_id") or "").strip()
    repo_target = str(gh_repo or (rec.get("environment") or {}).get("gh_repo") or "").strip()
    gh_results = _delete_github_run_artifacts(repo_target, gh_run_id, gh_token)
    history_unlocked = _unlock_published_history(
        drive_service, folder, kch_video_id, ky=rec.get("ky"), stem=str(rec.get("stem") or "")
    )

    rec["status"] = "RECALLED_AND_PURGED"
    rec["recalled_at_vn"] = _now_vn_str()
    rec["recall_reason"] = str(reason or "RECALLED_BY_VIDEO_ID")
    videos[kch_video_id] = rec
    save_video_ledger(drive_service, folder, ledger)

    return {
        "ok": True,
        "kch_video_id": kch_video_id,
        "drive_results": drive_results,
        "github_results": gh_results,
        "history_unlocked": history_unlocked,
        "status": rec["status"],
        "recalled_at_vn": rec["recalled_at_vn"],
    }


def unlock_published_history_for_video_id(drive, queue_folder_id: str, kch_video_id: str) -> dict:
    """Remove recalled kch_video_id records and their stems from PUBLISHED_HISTORY.json on Drive."""
    import io, json
    from googleapiclient.http import MediaIoBaseDownload, MediaInMemoryUpload

    kch_id = (kch_video_id or "").strip()
    if not kch_id:
        return {"ok": False, "reason": "empty_kch_video_id"}
    q = f"'{queue_folder_id}' in parents and name = 'PUBLISHED_HISTORY.json' and trashed = false"
    files = drive.files().list(q=q, fields="files(id,name)", pageSize=5).execute().get("files", [])
    if not files:
        return {"ok": False, "reason": "PUBLISHED_HISTORY.json not found"}
    fid = files[0]["id"]
    buf = io.BytesIO()
    dl = MediaIoBaseDownload(buf, drive.files().get_media(fileId=fid))
    done = False
    while not done:
        _, done = dl.next_chunk()
    data = json.loads(buf.getvalue().decode("utf-8"))

    old_records = data.get("records") or []
    removed_stems = set()
    kept_records = []
    for r in old_records:
        if isinstance(r, dict) and str(r.get("kch_video_id") or "").strip() == kch_id:
            st = str(r.get("stem") or "").strip()
            if st:
                removed_stems.add(st)
        else:
            kept_records.append(r)

    removed_cnt = len(old_records) - len(kept_records)
    if removed_cnt > 0:
        data["records"] = kept_records
        if removed_stems and isinstance(data.get("published_stems"), list):
            data["published_stems"] = [s for s in data["published_stems"] if s not in removed_stems]
        media = MediaInMemoryUpload(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
        drive.files().update(fileId=fid, media_body=media).execute()

    return {
        "ok": True,
        "kch_video_id": kch_id,
        "removed_records": removed_cnt,
        "removed_stems": sorted(removed_stems),
    }
