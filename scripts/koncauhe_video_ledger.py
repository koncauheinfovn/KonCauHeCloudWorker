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
    "1r99C1fGH4bo7YlnJkadDRHYGb-JLHNKF",  # SCREEN_COMMAND_CONFIG.json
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

def _normalize_stem_base(stem: str) -> str:
    """Normalize a video stem to lowercase base without _16x9/_9x16/.mp4 suffixes."""
    s = str(stem or "").strip().lower()
    if s.endswith(".mp4"):
        s = s[:-4]
    for suf in ("_16x9", "_9x16", "-16x9", "-9x16"):
        if s.endswith(suf):
            s = s[: -len(suf)]
            break
    return s.strip("_ -")


def _extract_social_ids_from_text(text: str) -> set[str]:
    """Extract YouTube (watch/short/youtu.be) and Facebook video IDs from a URL or text."""
    s = str(text or "")
    found: set[str] = set()
    for pat in (
        r"youtu\.be/([A-Za-z0-9_-]{8,15})",
        r"youtube\.com/shorts/([A-Za-z0-9_-]{8,15})",
        r"youtube\.com/watch\?v=([A-Za-z0-9_-]{8,15})",
        r"/videos/(\d{8,25})",
    ):
        for m in re.findall(pat, s):
            found.add(m.strip())
    return found


def purge_all_traces_after_recall(
    drive_service: Any,
    queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID,
    kch_video_id: str = "",
    youtube_ids: Optional[List[str]] = None,
    fb_kch_ids: Optional[List[str]] = None,
    fb_dd_ids: Optional[List[str]] = None,
    kys: Optional[List[int]] = None,
    stems: Optional[List[str]] = None,
    gh_token: str = "",
    gh_repo: str = "",
    reason: str = "",
) -> Dict[str, Any]:
    """Atomic zero-trace recall cleanup across PUBLISHED_HISTORY.json, VIDEO_LEDGER.json, Drive, and GitHub."""
    folder = queue_folder_id or DEFAULT_QUEUE_FOLDER_ID
    target_kch_ids: set[str] = {kch_video_id.strip()} if (kch_video_id or "").strip() else set()
    target_social_ids: set[str] = set()
    for lst in (youtube_ids or [], fb_kch_ids or [], fb_dd_ids or []):
        for item in lst:
            val = str(item or "").strip()
            if val:
                target_social_ids.add(val)
    target_kys: set[int] = set()
    for k in (kys or []):
        try:
            target_kys.add(int(k))
        except Exception:
            pass
    target_base_stems: set[str] = set()
    for st in (stems or []):
        b = _normalize_stem_base(st)
        if b:
            target_base_stems.add(b)

    # 1. Scan VIDEO_LEDGER.json for any matching entries (by kch_video_id, social ID, stem, or ky)
    ledger = load_video_ledger(drive_service, folder)
    videos = ledger.setdefault("videos", {})
    matched_ledger_ids: List[str] = []
    drive_targets: List[str] = []
    gh_run_ids: List[str] = []

    for vid, rec in list(videos.items()):
        if not isinstance(rec, dict):
            continue
        rec_base = _normalize_stem_base(str(rec.get("stem") or ""))
        rec_soc_ids: set[str] = set()
        soc = rec.get("social_publications") or {}
        if isinstance(soc, dict):
            for entry in soc.values():
                if isinstance(entry, dict):
                    svid = str(entry.get("video_id") or "").strip()
                    if svid:
                        rec_soc_ids.add(svid)
                    rec_soc_ids.update(_extract_social_ids_from_text(str(entry.get("url") or "")))
        rec_ky = rec.get("ky")
        try:
            rec_ky_int = int(rec_ky) if rec_ky is not None else None
        except Exception:
            rec_ky_int = None

        hit = (
            (vid in target_kch_ids)
            or bool(rec_soc_ids & target_social_ids)
            or (rec_base and rec_base in target_base_stems)
            or (rec_ky_int is not None and rec_ky_int in target_kys)
        )
        if not hit:
            continue

        matched_ledger_ids.append(vid)
        target_kch_ids.add(vid)
        if rec_base:
            target_base_stems.add(rec_base)
        if rec_ky_int is not None:
            target_kys.add(rec_ky_int)
        target_social_ids.update(rec_soc_ids)

        manifest = dict(rec.get("artifacts_manifest") or {})
        for key in ("drive_json_file_id", "drive_assets_folder_id"):
            val = str(manifest.get(key) or "").strip()
            if val and val not in drive_targets:
                drive_targets.append(val)
        for val in manifest.get("drive_output_file_ids") or []:
            sval = str(val or "").strip()
            if sval and sval not in drive_targets:
                drive_targets.append(sval)
        run_id = str(manifest.get("github_run_id") or (rec.get("environment") or {}).get("gh_run_id") or "").strip()
        if run_id and run_id not in gh_run_ids:
            gh_run_ids.append(run_id)

    # Remove matched entries completely from VIDEO_LEDGER.json (zero trace)
    for vid in matched_ledger_ids:
        videos.pop(vid, None)
    if matched_ledger_ids:
        save_video_ledger(drive_service, folder, ledger)

    # 2. Purge Drive & GitHub artifacts for matched entries (respecting PROTECTED_DRIVE_IDS)
    drive_results = [_trash_drive_id(drive_service, fid) for fid in drive_targets]
    gh_results: List[Dict[str, Any]] = []
    for run_id in gh_run_ids:
        gh_results.extend(_delete_github_run_artifacts(gh_repo, run_id, gh_token))

    # 3. Atomic zero-trace cleanup in PUBLISHED_HISTORY.json (records, published_stems, ALL dest_locks, published_kys)
    hist_fid = _find_json_file(drive_service, folder, PUBLISHED_HISTORY_FILENAME) or PUBLISHED_HISTORY_ID
    removed_records = 0
    removed_stems_cnt = 0
    removed_dest_locks_cnt = 0
    removed_kys: List[int] = []
    history_updated = False

    try:
        hist = _read_json_file(drive_service, hist_fid)
    except Exception as exc:
        log.warning("Failed to read %s during zero-trace purge: %s", PUBLISHED_HISTORY_FILENAME, exc)
        hist = {}

    if hist:
        old_records = hist.get("records") if isinstance(hist.get("records"), list) else []
        kept_records = []
        for rec in old_records:
            if not isinstance(rec, dict):
                kept_records.append(rec)
                continue
            r_vid = str(rec.get("kch_video_id") or "").strip()
            r_stem_base = _normalize_stem_base(str(rec.get("stem") or ""))
            r_soc_ids = _extract_social_ids_from_text(str(rec.get("url") or ""))
            r_ky = rec.get("ky")
            try:
                r_ky_int = int(r_ky) if r_ky is not None else None
            except Exception:
                r_ky_int = None

            hit = (
                (r_vid and r_vid in target_kch_ids)
                or bool(r_soc_ids & target_social_ids)
                or (r_stem_base and r_stem_base in target_base_stems)
                or (r_ky_int is not None and r_ky_int in target_kys)
            )
            if hit:
                removed_records += 1
                if r_stem_base:
                    target_base_stems.add(r_stem_base)
                if r_ky_int is not None:
                    target_kys.add(r_ky_int)
                continue
            kept_records.append(rec)

        if removed_records > 0:
            hist["records"] = kept_records
            history_updated = True

        # Clean published_stems (matching normalized base stem)
        if target_base_stems and isinstance(hist.get("published_stems"), list):
            old_ps = hist["published_stems"]
            new_ps = [s for s in old_ps if _normalize_stem_base(str(s or "")) not in target_base_stems]
            removed_stems_cnt = len(old_ps) - len(new_ps)
            if removed_stems_cnt > 0:
                hist["published_stems"] = new_ps
                history_updated = True

        # Clean ALL destination lists in dest_locks (yt_ch1, yt_ch2, fb_koncauhe, fb_dadong, yt_shorts_ch1, yt_shorts_ch2)
        if target_base_stems and isinstance(hist.get("dest_locks"), dict):
            for dest_key, stem_list in list(hist["dest_locks"].items()):
                if not isinstance(stem_list, list):
                    continue
                new_list = [s for s in stem_list if _normalize_stem_base(str(s or "")) not in target_base_stems]
                diff = len(stem_list) - len(new_list)
                if diff > 0:
                    hist["dest_locks"][dest_key] = new_list
                    removed_dest_locks_cnt += diff
                    history_updated = True

        # Clean published_kys for any recalled ky that has no remaining live records
        if target_kys and isinstance(hist.get("published_kys"), list):
            live_kys: set[int] = set()
            for rec in kept_records:
                if isinstance(rec, dict) and rec.get("ky") is not None:
                    try:
                        live_kys.add(int(rec["ky"]))
                    except Exception:
                        pass
            kys_to_drop = {k for k in target_kys if k not in live_kys}
            if kys_to_drop:
                new_kys = []
                for k in hist["published_kys"]:
                    try:
                        ki = int(k)
                    except Exception:
                        new_kys.append(k)
                        continue
                    if ki in kys_to_drop:
                        removed_kys.append(ki)
                        continue
                    new_kys.append(k)
                if removed_kys:
                    hist["published_kys"] = new_kys
                    history_updated = True

        if history_updated:
            hist["updated_at_vn"] = _now_vn_str() + " +07:00"
            events = hist.setdefault("recall_events", [])
            if isinstance(events, list):
                events.append(
                    {
                        "event": "ATOMIC_ZERO_TRACE_RECALL",
                        "timestamp_vn": _now_vn_str() + " +07:00",
                        "reason": str(reason or "EXACT_ID_RECALL"),
                        "removed_records": removed_records,
                        "removed_stems_count": removed_stems_cnt,
                        "removed_dest_locks_count": removed_dest_locks_cnt,
                        "removed_kys": sorted(set(removed_kys)),
                        "purged_base_stems": sorted(target_base_stems),
                    }
                )
            _write_json_file(drive_service, folder, PUBLISHED_HISTORY_FILENAME, hist, file_id=hist_fid)

    return {
        "ok": True,
        "matched_ledger_ids": matched_ledger_ids,
        "removed_records": removed_records,
        "removed_stems_count": removed_stems_cnt,
        "removed_dest_locks_count": removed_dest_locks_cnt,
        "removed_kys": sorted(set(removed_kys)),
        "purged_base_stems": sorted(target_base_stems),
        "history_updated": history_updated,
        "drive_results": drive_results,
        "github_results": gh_results,
    }


def purge_drive_and_github_for_video_id(
    drive_service: Any,
    queue_folder_id: str = DEFAULT_QUEUE_FOLDER_ID,
    kch_video_id: str = "",
    gh_token: str = "",
    gh_repo: str = "",
    reason: str = "",
) -> Dict[str, Any]:
    """Wrapper delegating to atomic zero-trace recall cleanup."""
    return purge_all_traces_after_recall(
        drive_service=drive_service,
        queue_folder_id=queue_folder_id,
        kch_video_id=kch_video_id,
        gh_token=gh_token,
        gh_repo=gh_repo,
        reason=reason,
    )


def unlock_published_history_for_video_id(
    drive: Any,
    queue_folder_id: str,
    kch_video_id: str,
) -> Dict[str, Any]:
    """Wrapper delegating to atomic zero-trace recall cleanup."""
    return purge_all_traces_after_recall(
        drive_service=drive,
        queue_folder_id=queue_folder_id,
        kch_video_id=kch_video_id,
    )
