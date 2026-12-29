#!/usr/bin/env python3
"""KONCAUHE Autonomous Watchdog, Self-Healing & Self-Maintenance Engine v3.

Rewritten from scratch following 4 strict SRE engineering stages:
1. OBSERVE & READ: Fetch real GitHub Actions failure logs (.zip) + live Drive queue/progress state.
2. DIAGNOSE & CLASSIFY: Separate Transient vs Non-Code (404/Quota/Guard) vs Real Code Bugs.
3. SAFE SELF-REPAIR: Dynamic Gemini model discovery (zero 404s) + 3-layer Verification Gate
   (unique snippet match, py_compile + ast.parse, diff-size guard) + rollback on failure + anti-loop lock.
4. SELF-MAINTENANCE: Unstick hung RUNNING_ queue files (>60m), enforce 3-strike BLOCKED_FAILED_
   quarantine, reset stale LIVE_PIPELINE_PROGRESS.json, write WATCHDOG_HEALTH_STATUS.json, exit 0.
"""

import ast
import base64
import gzip
import io
import json
import os
import py_compile
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaInMemoryUpload

REPO = os.environ.get("GITHUB_REPOSITORY", "koncauheinfovn/KonCauHeCloudWorker")
GH_TOKEN = (os.environ.get("GITHUB_TOKEN") or "").strip()
GEMINI_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
QUEUE_FOLDER_ID = os.environ.get("DRIVE_QUEUE_FOLDER_ID", "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH")
ERROR_LOGS_FOLDER_ID = os.environ.get("DRIVE_ERROR_LOGS_FOLDER_ID", "1j7rrdp7Ag8jQljwvE53bQacjN1HFueiS")
EVENT_NAME = os.environ.get("EVENT_NAME", "schedule")
FAILED_RUN_ID = (os.environ.get("FAILED_RUN_ID") or "").strip()
FAILED_WORKFLOW_ID = (os.environ.get("FAILED_WORKFLOW_ID") or "").strip()
FAILED_WORKFLOW_NAME = (os.environ.get("FAILED_WORKFLOW_NAME") or "").strip()
FAILED_CONCLUSION = (os.environ.get("FAILED_CONCLUSION") or "").strip()

ROOT_DIR = Path(__file__).resolve().parent.parent
VN_TZ = timezone(timedelta(hours=7))

MONITORED_WORKFLOWS = (
    "koncauhe-15m-sync.yml",
    "koncauhe_cloud_render.yml",
    "koncauhe_schedule_16slots.yml",
    "karaoke_omr_pro_cloud.yml",
    "koncauhe_sync_instrumental_playlist.yml",
    "sync_youtube_playlists.yml",
)

TRANSIENT_PATTERNS = (
    "ConnectionResetError",
    "BrokenPipeError",
    "ConnectionAbortedError",
    "TimeoutError",
    "timed out",
    "ssl.SSLError",
    "HTTP Error 502",
    "HTTP Error 503",
    "HTTP Error 504",
    "The runner has received a shutdown signal",
)

HARD_NON_CODE_PATTERNS = (
    "File not found:",
    "HttpError 404",
    "quotaExceeded",
    "uploadLimitExceeded",
    "invalid_grant",
    "Token has been expired or revoked",
    "BLOCKED_BY_CODE_LOCK",
    "CIRCUIT BREAKER",
)

RECOVERABLE_GUARD_PATTERNS = (
    "KARAOKE GUARD",
    "AUDIOSTORY GUARD",
    "QUEUE GUARD",
    "PRO GUARDRAIL",
    "STRICT_GEMINI_AUDIO_REQUIRED",
)

ALLOWED_REPAIR_FILES = (
    "scripts/koncauhe_cloud_render.py",
    "scripts/cloud_omr_worker.py",
    "scripts/comment_manager_yt_fb.py",
    "github_drive_to_social.py",
    "github_recall_social.py",
)


def now_vn_str() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S +07:00")


# ============================================================================
# GOOGLE DRIVE & GITHUB API HELPERS
# ============================================================================
def _load_drive_token() -> dict | None:
    for key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON", "GOOGLE_TOKEN_JSON"):
        raw = (os.environ.get(key) or "").strip()
        if raw.startswith("{"):
            return json.loads(raw)
    b64 = (os.environ.get("KCH_TOKEN_DRIVE_B64") or "").strip()
    if b64:
        raw_b = base64.b64decode(b64)
        try:
            raw_b = gzip.decompress(raw_b)
        except Exception:
            pass
        return json.loads(raw_b.decode("utf-8"))
    return None


def build_drive_service():
    tok = _load_drive_token()
    if not tok:
        return None
    creds = Credentials.from_authorized_user_info(tok)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def drive_upsert_json(drive, folder_id: str, filename: str, payload: dict) -> str:
    if not drive:
        return ""
    body_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaInMemoryUpload(body_bytes, mimetype="application/json", resumable=False)
    q = f"'{folder_id}' in parents and name = '{filename}' and trashed = false"
    res = drive.files().list(q=q, fields="files(id)", pageSize=5).execute().get("files", [])
    if res:
        fid = res[0]["id"]
        drive.files().update(fileId=fid, media_body=media).execute()
        return fid
    created = drive.files().create(
        body={"name": filename, "parents": [folder_id]}, media_body=media, fields="id"
    ).execute()
    return created.get("id", "")


def gh_api(path: str, method: str = "GET", payload: dict | None = None, raw_bytes: bool = False):
    url = path if path.startswith("http") else f"https://api.github.com{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "KONCAUHE-Watchdog-v3",
    }
    if GH_TOKEN:
        headers["Authorization"] = f"Bearer {GH_TOKEN}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read()
        if raw_bytes:
            return raw
        return json.loads(raw.decode("utf-8")) if raw else {}


# ============================================================================
# STAGE 1: OBSERVE & READ (GITHUB LOGS + DRIVE QUEUE + PROGRESS)
# ============================================================================
def fetch_run_failure_log(run_id: str) -> str:
    """Download and unzip real GitHub Actions run logs, extracting error tail."""
    try:
        zbytes = gh_api(f"/repos/{REPO}/actions/runs/{run_id}/logs", raw_bytes=True)
        chunks = []
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            for name in sorted(zf.namelist()):
                if not name.endswith(".txt"):
                    continue
                txt = zf.read(name).decode("utf-8", errors="ignore")
                if any(k in txt for k in ("Traceback", "Error:", "RuntimeError", "HttpError", "exit code 1", "FAILED")):
                    chunks.append(f"=== {name} ===\n" + "\n".join(txt.splitlines()[-90:]))
        return "\n\n".join(chunks)[-12000:]
    except Exception as exc:
        print(f"[STAGE1 WARN] Could not fetch logs for run {run_id}: {exc}", flush=True)
        return ""


def scan_monitored_workflows() -> list[dict]:
    summary = []
    for wf in MONITORED_WORKFLOWS:
        try:
            data = gh_api(f"/repos/{REPO}/actions/workflows/{wf}/runs?per_page=1")
            runs = data.get("workflow_runs") or []
            if runs:
                r = runs[0]
                summary.append({
                    "workflow": wf,
                    "name": r.get("name", wf),
                    "run_id": r.get("id"),
                    "run_number": r.get("run_number"),
                    "status": r.get("status"),
                    "conclusion": r.get("conclusion"),
                    "updated_at": r.get("updated_at"),
                    "html_url": r.get("html_url"),
                })
        except Exception as exc:
            summary.append({"workflow": wf, "status": "api_error", "detail": str(exc)[:120]})
    return summary


# ============================================================================
# STAGE 2: DIAGNOSE & CLASSIFY ROOT CAUSE
# ============================================================================
def extract_error_excerpt(log_text: str) -> str:
    """Extract the most informative exception/error line from raw GitHub Actions logs."""
    err_lines = []
    for raw in log_text.splitlines():
        line = re.sub(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z\s*", "", raw).strip()
        if not line or line.startswith("##[endgroup]") or line.startswith("Process completed with exit code"):
            continue
        if any(k in line for k in ("RuntimeError:", "KeyError:", "TypeError:", "ValueError:", "AttributeError:", "IndexError:", "HttpError", "ModuleNotFoundError:", "SyntaxError:", "Exception:", "[IMG WARN]", "[PRO GUARDRAIL]", "[KARAOKE GUARD]", "[AUDIOSTORY GUARD]", "[QUEUE GUARD]")):
            err_lines.append(line)
    if err_lines:
        return " | ".join(err_lines[-2:])[:280]
    return ""


def classify_failure(log_text: str) -> tuple[str, str, str, int]:
    """Return (category, reason, rel_file, err_line).
    category in {'non_code', 'transient', 'code_bug', 'unknown'}
    Always preserves exact file:line and exception text instead of hiding behind generic labels.
    """
    excerpt = extract_error_excerpt(log_text)
    matches = re.findall(r'File "[^"]*KonCauHeCloudWorker/([^"]+\.py)", line (\d+)', log_text)
    rel_file, err_line = (matches[-1][0], int(matches[-1][1])) if matches else ("", 0)
    loc = f"{rel_file}:{err_line}" if rel_file else ""
    tail = f" | {excerpt}" if excerpt else ""

    for pat in HARD_NON_CODE_PATTERNS:
        if pat in log_text:
            return "non_code", f"Loi du lieu/han muc ({pat}){(' @ ' + loc) if loc else ''}{tail}", rel_file, err_line

    for pat in TRANSIENT_PATTERNS:
        if pat in log_text:
            return "transient", f"Loi mang/tam thoi ({pat}){(' @ ' + loc) if loc else ''}{tail}", rel_file, err_line

    # Recoverable guards inside allowed Python files can be schema/key bugs -> allow safe auto-heal
    if rel_file and rel_file in ALLOWED_REPAIR_FILES:
        tag = "Guard/schema bug" if any(g in log_text for g in RECOVERABLE_GUARD_PATTERNS) else "Python exception"
        return "code_bug", f"{tag} tai {loc}{tail}", rel_file, err_line

    if rel_file:
        return "non_code", f"Ngoai danh sach tu sua an toan ({loc}){tail}", rel_file, err_line

    if excerpt:
        return "unknown", f"Khong co Traceback repo | {excerpt}", "", 0
    return "unknown", "Khong tim thay Traceback Python ro rang trong log", "", 0


# ============================================================================
# STAGE 3: SAFE SELF-REPAIR (DYNAMIC GEMINI MODEL DISCOVERY + VERIFICATION GATE)
# ============================================================================
def discover_gemini_models() -> list[str]:
    """Dynamically query Gemini API for active generateContent models (zero hardcoded 404s)."""
    fallback = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"]
    if not GEMINI_KEY:
        return []
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_KEY}"
        req = urllib.request.Request(url, headers={"User-Agent": "KONCAUHE-Watchdog-v3"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        avail = []
        for m in data.get("models") or []:
            methods = m.get("supportedGenerationMethods") or []
            nm = str(m.get("name") or "").replace("models/", "")
            if "generateContent" in methods and nm.startswith("gemini-") and "embedding" not in nm and "image" not in nm and "preview" not in nm and "exp" not in nm:
                avail.append(nm)
        # Rank: prefer flash 2.5+/3+ first, then pro 2.5+/3+
        def _rank(name: str) -> tuple[int, str]:
            if "flash" in name and ("2.5" in name or "3" in name):
                return (0, name)
            if "pro" in name and ("2.5" in name or "3" in name):
                return (1, name)
            if "flash" in name:
                return (2, name)
            return (3, name)

        ranked = sorted(set(avail), key=_rank)
        return ranked[:4] if ranked else fallback
    except Exception as exc:
        print(f"[STAGE3 WARN] Model discovery fallback: {exc}", flush=True)
        return fallback


def request_gemini_patch(wf_name: str, log_text: str, rel_file: str, err_line: int, code_window: str) -> dict:
    models = discover_gemini_models()
    if not models:
        raise RuntimeError("Missing GEMINI_API_KEY")
    prompt = (
        "Ban la ky su SRE Python tu sua loi cho he thong KONCAUHE.\n"
        "Chi de xuat ban va nho nhat, an toan, dung cu phap Python 3.11 cho dung loi trong log.\n"
        "Neu loi do thieu tep Drive, het quota, sai token, hoac khong chac chan 100%, tra can_fix=false.\n"
        'Tra ve DUY NHAT JSON hop le: {"can_fix": true/false, "root_cause": "<=80 ky tu", '
        '"file": "scripts/...", "old_snippet": "...", "new_snippet": "..."}\n\n'
        f"WORKFLOW: {wf_name}\nFILE: {rel_file} (line {err_line})\n\n"
        f"--- LOG ---\n{log_text[-5500:]}\n\n--- CODE ---\n{code_window}\n"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    last_err = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_KEY}"
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(txt)
        except Exception as exc:
            last_err = f"{model}: {exc}"
            continue
    raise RuntimeError(f"All Gemini models failed ({last_err})")


def apply_and_verify_patch(rel_file: str, old_snip: str, new_snip: str, root_cause: str) -> tuple[bool, str]:
    """3-Layer Verification Gate: unique match + py_compile/ast.parse + diff guard + rollback."""
    target = ROOT_DIR / rel_file
    if rel_file not in ALLOWED_REPAIR_FILES or not target.exists():
        return False, f"File khong hop le: {rel_file}"
    orig = target.read_text(encoding="utf-8")
    if not old_snip or orig.count(old_snip) != 1:
        return False, "old_snippet khong khop duy nhat 1 vi tri"

    patched = orig.replace(old_snip, new_snip, 1)
    if len(patched) < int(len(orig) * 0.65):
        return False, "Tu choi: ban va xoa qua 35% dung luong tep"

    target.write_text(patched, encoding="utf-8")
    try:
        ast.parse(patched)
        py_compile.compile(str(target), doraise=True)
    except Exception as exc:
        target.write_text(orig, encoding="utf-8")
        return False, f"Rollback do loi cu phap: {exc}"

    try:
        subprocess.run(["git", "config", "user.name", "koncauhe-watchdog"], cwd=ROOT_DIR, check=True)
        subprocess.run(["git", "config", "user.email", "watchdog@koncauhe.info.vn"], cwd=ROOT_DIR, check=True)
        subprocess.run(["git", "add", rel_file], cwd=ROOT_DIR, check=True)
        msg = f"[auto-heal] {root_cause[:65]}"
        subprocess.run(["git", "commit", "-m", msg], cwd=ROOT_DIR, check=True)
        subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=ROOT_DIR, check=True)
        return True, f"Da tu sua & day ban va len main ({rel_file})"
    except Exception as exc:
        subprocess.run(["git", "checkout", "--", rel_file], cwd=ROOT_DIR)
        return False, f"Rollback do loi git push: {exc}"


def stage3_heal_failed_run(run_id: str, wf_name: str, prev_status: dict) -> dict:
    if not run_id:
        return {"action": "idle", "detail": "Khong co luot chay loi can xu ly"}

    log_text = fetch_run_failure_log(run_id)
    category, reason, rel_file, err_line = classify_failure(log_text)
    print(f"[STAGE2] run={run_id} | category={category} | reason={reason}", flush=True)

    # Anti-loop rate limit: max 1 auto-action per workflow per 90 minutes
    last_heal = prev_status.get("last_heal_by_workflow") if isinstance(prev_status.get("last_heal_by_workflow"), dict) else {}
    last_ts = float(last_heal.get(wf_name) or 0)
    now_ts = datetime.now(timezone.utc).timestamp()

    if category == "non_code":
        return {"run_id": run_id, "workflow": wf_name, "action": "alert_non_code", "detail": reason, "rel_file": rel_file, "err_line": err_line, "error_excerpt": extract_error_excerpt(log_text)}

    if category == "transient":
        if now_ts - last_ts < 5400:
            return {"run_id": run_id, "workflow": wf_name, "action": "rate_limited", "detail": f"Bo qua rerun (da thu trong 90p): {reason}"}
        try:
            gh_api(f"/repos/{REPO}/actions/runs/{run_id}/rerun-failed-jobs", method="POST")
            return {"run_id": run_id, "workflow": wf_name, "action": "rerun_transient", "detail": reason, "healed_ts": now_ts}
        except Exception as exc:
            return {"run_id": run_id, "workflow": wf_name, "action": "rerun_failed", "detail": str(exc)[:160]}

    if category == "code_bug" and rel_file:
        if now_ts - last_ts < 3600:
            return {"run_id": run_id, "workflow": wf_name, "action": "rate_limited", "detail": f"Da tu sua trong 60p qua: {reason}"}
        target = ROOT_DIR / rel_file
        if not target.exists():
            return {"run_id": run_id, "workflow": wf_name, "action": "alert_missing_file", "detail": rel_file}
        lines = target.read_text(encoding="utf-8").splitlines()
        lo = max(0, err_line - 55)
        hi = min(len(lines), err_line + 55)
        window = "\n".join(f"{i+1}: {lines[i]}" for i in range(lo, hi))
        try:
            fix = request_gemini_patch(wf_name, log_text, rel_file, err_line, window)
        except Exception as exc:
            print(f"[STAGE3 WARN] Gemini patch unavailable: {exc}", flush=True)
            return {"run_id": run_id, "workflow": wf_name, "action": "alert_api_error", "detail": str(exc)[:200]}

        if not fix.get("can_fix"):
            return {"run_id": run_id, "workflow": wf_name, "action": "alert_manual_needed", "detail": str(fix.get("root_cause") or reason)}

        ok, msg = apply_and_verify_patch(
            str(fix.get("file") or rel_file),
            str(fix.get("old_snippet") or ""),
            str(fix.get("new_snippet") or ""),
            str(fix.get("root_cause") or reason),
        )
        return {
            "run_id": run_id,
            "workflow": wf_name,
            "action": "auto_patched_main" if ok else "patch_rejected_rollback",
            "detail": msg,
            "root_cause": str(fix.get("root_cause") or reason),
            "healed_ts": now_ts if ok else last_ts,
        }

    return {"run_id": run_id, "workflow": wf_name, "action": "alert_unknown", "detail": reason}


# ============================================================================
# STAGE 4: AUTONOMOUS SELF-MAINTENANCE (UNSTICK QUEUE + PROGRESS RESET)
# ============================================================================
def stage4_self_maintenance(drive, workflows_state: list[dict]) -> dict:
    report = {"recovered_running": [], "quarantined_failed": [], "progress_reset": False}
    if not drive:
        return report

    now_utc = datetime.now(timezone.utc)
    any_in_progress = any(w.get("status") in ("in_progress", "queued") for w in workflows_state)

    # 1. Unstick RUNNING_ queue files older than 60 minutes (with 3-strike quarantine)
    try:
        q = f"'{QUEUE_FOLDER_ID}' in parents and name contains 'RUNNING_' and trashed = false"
        files = drive.files().list(q=q, fields="files(id,name,modifiedTime)", pageSize=30).execute().get("files", [])
        for f in files:
            mt = datetime.fromisoformat(f["modifiedTime"].replace("Z", "+00:00"))
            age_min = (now_utc - mt).total_seconds() / 60.0
            if age_min > 60.0 and not any_in_progress:
                nm = f["name"]
                base_nm = re.sub(r"^(?:RUNNING_|RETRY\d+_)+", "", nm)
                m_ret = re.match(r"^(?:RUNNING_)*RETRY(\d+)_", nm)
                tries = (int(m_ret.group(1)) if m_ret else 0) + 1
                if tries >= 3:
                    next_nm = f"BLOCKED_FAILED_{base_nm}"
                    report["quarantined_failed"].append(next_nm)
                else:
                    next_nm = f"RETRY{tries}_{base_nm}"
                    report["recovered_running"].append(next_nm)
                drive.files().update(fileId=f["id"], body={"name": next_nm}).execute()
    except Exception as exc:
        print(f"[STAGE4 WARN] Queue maintenance error: {exc}", flush=True)

    # 2. Reset LIVE_PIPELINE_PROGRESS.json if stuck active > 60m with no active runs
    try:
        q = f"'{QUEUE_FOLDER_ID}' in parents and name = 'LIVE_PIPELINE_PROGRESS.json' and trashed = false"
        res = drive.files().list(q=q, fields="files(id,modifiedTime)", pageSize=1).execute().get("files", [])
        if res and not any_in_progress:
            fid = res[0]["id"]
            mt = datetime.fromisoformat(res[0]["modifiedTime"].replace("Z", "+00:00"))
            if (now_utc - mt).total_seconds() > 3600:
                raw = drive.files().get_media(fileId=fid).execute().decode("utf-8", errors="ignore")
                prog = json.loads(raw)
                if prog.get("active"):
                    prog["active"] = False
                    prog["status"] = "IDLE"
                    prog["active_parallel_count"] = 0
                    prog["updated_at_vn"] = now_vn_str()
                    drive_upsert_json(drive, QUEUE_FOLDER_ID, "LIVE_PIPELINE_PROGRESS.json", prog)
                    report["progress_reset"] = True
    except Exception as exc:
        print(f"[STAGE4 WARN] Progress maintenance error: {exc}", flush=True)

    return report


def load_prev_health(drive) -> dict:
    if not drive:
        return {}
    try:
        q = f"'{QUEUE_FOLDER_ID}' in parents and name = 'WATCHDOG_HEALTH_STATUS.json' and trashed = false"
        res = drive.files().list(q=q, fields="files(id)", pageSize=1).execute().get("files", [])
        if res:
            raw = drive.files().get_media(fileId=res[0]["id"]).execute().decode("utf-8", errors="ignore")
            return json.loads(raw)
    except Exception:
        pass
    return {}


def main() -> int:
    print(f"[WATCHDOG-V3] Starting SRE cycle | event={EVENT_NAME} | failed_run={FAILED_RUN_ID or 'none'}", flush=True)
    drive = build_drive_service()
    prev_health = load_prev_health(drive)
    workflows_state = scan_monitored_workflows()
    maintenance = stage4_self_maintenance(drive, workflows_state)

    target_run = FAILED_RUN_ID
    target_wf = FAILED_WORKFLOW_NAME
    if not target_run:
        for w in workflows_state:
            if w.get("conclusion") == "failure" and w.get("run_id"):
                target_run = str(w["run_id"])
                target_wf = str(w.get("name") or w.get("workflow"))
                break

    heal_result = stage3_heal_failed_run(target_run, target_wf, prev_health)

    last_heal_map = prev_health.get("last_heal_by_workflow") if isinstance(prev_health.get("last_heal_by_workflow"), dict) else {}
    if heal_result.get("healed_ts") and target_wf:
        last_heal_map[target_wf] = heal_result["healed_ts"]

    health_doc = {
        "schema_version": "KONCAUHE_WATCHDOG_AUTO_HEAL_V3_SRE",
        "updated_at_vn": now_vn_str(),
        "event": EVENT_NAME,
        "repo": REPO,
        "stage4_maintenance": maintenance,
        "stage1_workflows": workflows_state,
        "stage2_3_heal": heal_result,
        "last_heal_by_workflow": last_heal_map,
    }
    drive_upsert_json(drive, QUEUE_FOLDER_ID, "WATCHDOG_HEALTH_STATUS.json", health_doc)
    print(f"[WATCHDOG-V3 DONE] action={heal_result.get('action')} | detail={heal_result.get('detail')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
