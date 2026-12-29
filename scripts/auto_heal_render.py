#!/usr/bin/env python3
"""KONCAUHE Watchdog & Auto-Heal Engine v2 (5-Tier Self-Healing)."""
import base64
import io
import json
import os
import re
import subprocess
import urllib.request
import zipfile
from datetime import datetime, timezone, timedelta

# KCH_DETERMINISTIC_NO_RERUN: Never auto-rerun deterministic guard/schema/quota errors
DETERMINISTIC_NO_RERUN_PATTERNS = (
    "KARAOKE GUARD", "AUDIOSTORY GUARD", "QUEUE GUARD", "PRO GUARDRAIL",
    "BLOCKED_BY_CODE_LOCK", "STRICT_GEMINI_AUDIO_REQUIRED", "quotaExceeded",
    "CIRCUIT BREAKER", "SyntaxError", "NameError", "IndentationError",
)


REPO = os.environ.get("GITHUB_REPOSITORY", "koncauheinfovn/KonCauHeCloudWorker").strip()
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
FAILED_RUN_ID = os.environ.get("FAILED_RUN_ID", "").strip()
FAILED_WF_ID = os.environ.get("FAILED_WORKFLOW_ID", "").strip()
FAILED_WF_NAME = os.environ.get("FAILED_WORKFLOW_NAME", "").strip()
FAILED_CONCLUSION = os.environ.get("FAILED_CONCLUSION", "").strip().lower()
EVENT_NAME = os.environ.get("EVENT_NAME", "schedule").strip().lower()
DRIVE_QUEUE_FOLDER_ID = os.environ.get("DRIVE_QUEUE_FOLDER_ID", "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH").strip()

VN_TZ = timezone(timedelta(hours=7))

MONITORED_WORKFLOWS = [
    ("koncauhe-15m-sync.yml", "KonCauHe 15m Auto Sync (Drive -> YouTube & Facebook)"),
    ("koncauhe_cloud_render.yml", "2. KONCAUHE Cloud Render — Full HD 16:9 & 9:16"),
    ("koncauhe_schedule_16slots.yml", "3. KONCAUHE 16-Slot Auto Schedule (Song Song — Doc Lap Render Now)"),
    ("karaoke_omr_pro_cloud.yml", "KONCAUHE Cloud OMR Pro v2 (24/7)"),
    ("koncauhe_sync_instrumental_playlist.yml", "Sync Instrumental YouTube Playlist"),
    ("sync_youtube_playlists.yml", "Sync YouTube Book Playlists (KONCAUHE)"),
]

NON_CODE_PATTERNS = [
    "invalid_grant",
    "Token has been expired or revoked",
    "quotaExceeded",
    "rateLimitExceeded",
    "uploadLimitExceeded",
    "401 Unauthorized",
    "insufficientPermissions",
]

TRANSIENT_PATTERNS = [
    "ConnectionResetError",
    "RemoteDisconnected",
    "Read timed out",
    "502 Bad Gateway",
    "503 Service Unavailable",
    "504 Gateway Timeout",
    "Temporary failure in name resolution",
    "SSLEOFError",
    "The operation timed out",
]

ALLOWED_ROOT_FILES = {"github_drive_to_social.py"}


def now_vn_str():
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S +07:00")


def run_cmd(cmd, check=False):
    p = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return p


def gh_request(url, method="GET", payload=None, binary=False):
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "KONCAUHE-Watchdog-AutoHeal/2.0",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read()
        return raw if binary else json.loads(raw.decode("utf-8") or "{}")


def build_drive_service():
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except Exception as e:
        print(f"[WATCHDOG] Thieu thu vien Google Drive API: {e}")
        return None

    raw_json = ""
    b64_val = os.environ.get("KCH_TOKEN_DRIVE_B64", "").strip()
    if b64_val:
        try:
            raw_json = base64.b64decode(b64_val).decode("utf-8")
        except Exception:
            raw_json = ""
    if not raw_json:
        for key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON", "DRIVE_TOKEN_JSON", "GOOGLE_TOKEN_JSON", "TOKEN_JSON"):
            val = os.environ.get(key, "").strip()
            if val.startswith("{"):
                raw_json = val
                break
    if not raw_json:
        return None
    try:
        creds = Credentials.from_authorized_user_info(json.loads(raw_json))
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        return build("drive", "v3", credentials=creds, cache_discovery=False)
    except Exception as e:
        print(f"[WATCHDOG] Loi ket noi Drive: {e}")
        return None


def parse_rfc3339(ts_str):
    try:
        return datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
    except Exception:
        return None


def is_workflow_running(wf_file):
    try:
        runs = gh_request(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf_file}/runs?per_page=3").get("workflow_runs") or []
        return any(r.get("status") in ("queued", "in_progress") for r in runs)
    except Exception:
        return False


def dispatch_workflow(wf_id_or_file):
    try:
        gh_request(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf_id_or_file}/dispatches", method="POST", payload={"ref": "main"}, binary=True)
        return True
    except Exception as e:
        print(f"[WATCHDOG WARN] Khong dispatch duoc {wf_id_or_file}: {e}")
        return False


def tier1_heartbeat_and_orphan_recovery(drive):
    report = {"recovered_running": [], "max_retry_locked": [], "retriggered_omr": [], "progress_reset": False}
    if not drive:
        return report

    from googleapiclient.http import MediaInMemoryUpload
    now_utc = datetime.now(timezone.utc)
    render_busy = is_workflow_running("koncauhe_cloud_render.yml") or is_workflow_running("koncauhe_schedule_16slots.yml")
    omr_busy = is_workflow_running("karaoke_omr_pro_cloud.yml")

    try:
        q = f"'{DRIVE_QUEUE_FOLDER_ID}' in parents and name contains 'RUNNING_' and trashed = false"
        for f in drive.files().list(q=q, fields="files(id,name,modifiedTime)").execute().get("files", []):
            name = f.get("name", "")
            if not name.startswith("RUNNING_") or not name.endswith(".json"):
                continue
            mt = parse_rfc3339(f.get("modifiedTime"))
            age_min = (now_utc - mt).total_seconds() / 60.0 if mt else 999
            if age_min < 25 or render_busy:
                continue
            try:
                payload = json.loads(drive.files().get_media(fileId=f["id"]).execute().decode("utf-8", errors="replace"))
                retries = int(payload.get("watchdog_retry_count", 0)) + 1
                payload["watchdog_retry_count"] = retries
                payload["watchdog_last_recovered_vn"] = now_vn_str()
                media = MediaInMemoryUpload(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
                if retries > 3:
                    new_name = "FAILED_MAX_RETRY_" + name[len("RUNNING_"):]
                    drive.files().update(fileId=f["id"], body={"name": new_name}, media_body=media).execute()
                    report["max_retry_locked"].append(new_name)
                else:
                    new_name = "RENDER_NOW_" + name[len("RUNNING_"):]
                    drive.files().update(fileId=f["id"], body={"name": new_name}, media_body=media).execute()
                    report["recovered_running"].append({"file": new_name, "retry": retries})
            except Exception as e:
                print(f"[TIER1 WARN] {name}: {e}")
    except Exception as e:
        print(f"[TIER1 WARN] RUNNING scan: {e}")

    try:
        q = f"'{DRIVE_QUEUE_FOLDER_ID}' in parents and name contains 'OMR_JOB_' and trashed = false"
        for f in drive.files().list(q=q, fields="files(id,name,modifiedTime)").execute().get("files", []):
            name = f.get("name", "")
            if not name.startswith("OMR_JOB_") or not name.endswith(".json"):
                continue
            mt = parse_rfc3339(f.get("modifiedTime"))
            age_min = (now_utc - mt).total_seconds() / 60.0 if mt else 999
            if age_min >= 30 and not omr_busy:
                if dispatch_workflow("karaoke_omr_pro_cloud.yml"):
                    omr_busy = True
                    report["retriggered_omr"].append(name)
    except Exception as e:
        print(f"[TIER1 WARN] OMR scan: {e}")

    try:
        q = f"'{DRIVE_QUEUE_FOLDER_ID}' in parents and name = 'LIVE_PIPELINE_PROGRESS.json' and trashed = false"
        pfs = drive.files().list(q=q, fields="files(id,modifiedTime)").execute().get("files", [])
        if pfs and not render_busy:
            pf = pfs[0]
            mt = parse_rfc3339(pf.get("modifiedTime"))
            age_min = (now_utc - mt).total_seconds() / 60.0 if mt else 0
            if age_min >= 30:
                data = json.loads(drive.files().get_media(fileId=pf["id"]).execute().decode("utf-8", errors="replace"))
                if data.get("active") is True or str(data.get("status", "")).upper() == "RUNNING":
                    data["active"] = False
                    data["status"] = "IDLE"
                    data["stage"] = f"[Watchdog] Tu dua ve IDLE sau {int(age_min)}p khong co runner hoat dong."
                    data["updated_at_vn"] = now_vn_str()
                    media = MediaInMemoryUpload(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
                    drive.files().update(fileId=pf["id"], media_body=media).execute()
                    report["progress_reset"] = True
    except Exception as e:
        print(f"[TIER1 WARN] Progress reset: {e}")

    return report


def tier2_collect_workflow_health():
    statuses = []
    latest_failed = None
    for wf_file, wf_label in MONITORED_WORKFLOWS:
        try:
            runs = gh_request(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf_file}/runs?per_page=3").get("workflow_runs") or []
            if not runs:
                statuses.append({"workflow": wf_file, "name": wf_label, "status": "no_runs"})
                continue
            r0 = runs[0]
            statuses.append({
                "workflow": wf_file, "name": wf_label, "run_id": r0.get("id"),
                "run_number": r0.get("run_number"), "status": r0.get("status"),
                "conclusion": r0.get("conclusion"), "updated_at": r0.get("updated_at"),
                "html_url": r0.get("html_url"),
            })
            if r0.get("status") == "completed" and r0.get("conclusion") in ("failure", "timed_out") and latest_failed is None:
                latest_failed = (str(r0.get("id")), wf_file, wf_label, str(r0.get("conclusion")))
        except Exception as e:
            statuses.append({"workflow": wf_file, "name": wf_label, "error": str(e)[:120]})
    return statuses, latest_failed


def check_loop_guard():
    p = run_cmd("git log -n 2 --pretty=%s")
    commits = [c.strip() for c in (p.stdout or "").splitlines() if c.strip()]
    return not (len(commits) >= 2 and all("[auto-heal]" in c for c in commits[:2]))


def fetch_failed_log(run_id):
    raw_zip = gh_request(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/logs", binary=True)
    chunks = []
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        for name in sorted(zf.namelist()):
            if not name.endswith(".txt"):
                continue
            txt = zf.read(name).decode("utf-8", errors="replace")
            if any(k in txt for k in ("Traceback", "Error", "Exception", "Process completed with exit code", "FAILED")):
                chunks.append(f"=== {name} ===\n" + "\n".join(txt.splitlines()[-120:]))
    return "\n\n".join(chunks)[-12000:]


def find_target_script(log_text):
    matches = re.findall(r'File "[^"]*(scripts/[A-Za-z0-9_.-]+\.py|github_drive_to_social\.py)", line (\d+)', log_text)
    for rel_path, line_str in reversed(matches):
        if os.path.isfile(rel_path):
            return rel_path, int(line_str)
    return None, 1


def call_gemini_fix(wf_name, log_text, rel_path, err_line, code_window):
    prompt = (
        "Ban la ky su Python sua loi tu dong cho he thong KONCAUHE.\n"
        "Chi de xuat ban va toi thieu, an toan, dung cu phap Python 3.11 cho dung loi trong log.\n"
        "Neu loi do het quota, sai token, thieu tep tren Drive, hoac khong chac chan 100%, tra can_fix=false.\n"
        'Tra ve DUY NHAT JSON hop le: {"can_fix": true/false, "root_cause": "<=70 ky tu", '
        '"file": "scripts/... hoac github_drive_to_social.py", "old_snippet": "...", "new_snippet": "..."}\n\n'
        f"WORKFLOW LOI: {wf_name}\nTEP MUC TIEU: {rel_path} (quanh dong {err_line})\n\n"
        f"--- LOG LOI ---\n{log_text[-6000:]}\n\n--- MA NGUON ---\n{code_window}\n"
    )
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}}
    last_err = None
    for model in ("gemini-2.5-flash", "gemini-2.5-pro"):
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_KEY}",
            data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Gemini API error: {last_err}")


def tier3_and_4_heal_run(run_id, wf_id_or_file, wf_name, conclusion):
    result = {"run_id": run_id, "workflow": wf_name, "action": "none", "detail": ""}
    if not run_id:
        return result
    try:
        run_meta = gh_request(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}")
        run_attempt = int(run_meta.get("run_attempt") or 1)
        if not wf_id_or_file:
            wf_id_or_file = str(run_meta.get("workflow_id") or "")
        if not wf_name or wf_name == "workflow_dispatch":
            wf_name = str(run_meta.get("name") or wf_name)
    except Exception:
        run_attempt = 1

    if conclusion == "timed_out" and run_attempt <= 2:
        try:
            gh_request(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/rerun-failed-jobs", method="POST", payload={}, binary=True)
            result.update({"action": "rerun_transient", "detail": f"Auto-rerun timed_out (attempt {run_attempt})"})
            return result
        except Exception:
            pass

    try:
        log_text = fetch_failed_log(run_id)
    except Exception as e:
        result.update({"action": "log_unavailable", "detail": str(e)[:120]})
        return result

    if not log_text.strip():
        result.update({"action": "skip", "detail": "Khong co log loi chi tiet."})
        return result

    for pat in NON_CODE_PATTERNS:
        if pat.lower() in log_text.lower():
            result.update({"action": "alert_non_code", "detail": f"Loi cau hinh/token/quota: {pat}"})
            return result

    if run_attempt <= 2 and any(tp.lower() in log_text.lower() for tp in TRANSIENT_PATTERNS):
        try:
            gh_request(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/rerun-failed-jobs", method="POST", payload={}, binary=True)
            result.update({"action": "rerun_transient", "detail": "Auto-rerun loi mang/timeout tam thoi"})
            return result
        except Exception:
            pass

    if not check_loop_guard():
        result.update({"action": "loop_guard_stop", "detail": "Dat gioi han 2 commit [auto-heal] lien tiep."})
        return result
    if not GEMINI_KEY:
        result.update({"action": "no_gemini_key", "detail": "Thieu GEMINI_API_KEY."})
        return result

    rel_path, err_line = find_target_script(log_text)
    if not rel_path:
        result.update({"action": "no_target_script", "detail": "Khong xac dinh duoc tep Python trong traceback."})
        return result

    full_lines = open(rel_path, encoding="utf-8").read().splitlines()
    window = "\n".join(f"{i+1:4d}: {full_lines[i]}" for i in range(max(0, err_line - 65), min(len(full_lines), err_line + 65)))
    try:
        fix = call_gemini_fix(wf_name, log_text, rel_path, err_line, window)
    except Exception as api_exc:
        print(f'[WATCHDOG WARN] Gemini auto-fix skipped cleanly: {api_exc}', flush=True)
        return {'action': 'alert_api_error', 'detail': str(api_exc)[:200]}
    if not fix.get("can_fix"):
        result.update({"action": "no_patch", "detail": str(fix.get("root_cause") or "Khong du dieu kien tu va")})
        return result

    target_file = str(fix.get("file") or "").strip()
    old_snip = str(fix.get("old_snippet") or "")
    new_snip = str(fix.get("new_snippet") or "")
    cause = re.sub(r'["\n\r]+', " ", str(fix.get("root_cause") or "auto fix")).strip()[:70]
    allowed = (target_file in ALLOWED_ROOT_FILES) or (target_file.startswith("scripts/") and target_file.endswith(".py") and ".." not in target_file)
    if not allowed or not old_snip.strip() or not os.path.isfile(target_file):
        result.update({"action": "blocked", "detail": f"Tep ngoai vung cho phep: {target_file}"})
        return result

    orig = open(target_file, encoding="utf-8").read()
    if old_snip not in orig:
        result.update({"action": "blocked", "detail": "old_snippet khong khop chinh xac."})
        return result

    open(target_file, "w", encoding="utf-8").write(orig.replace(old_snip, new_snip, 1))
    chk = run_cmd(f"python3 -m py_compile {target_file}")
    if chk.returncode != 0:
        open(target_file, "w", encoding="utf-8").write(orig)
        result.update({"action": "rollback", "detail": f"py_compile loi: {chk.stderr[:160]}"})
        return result

    run_cmd('git config user.name "KONCAUHE Watchdog Bot"', check=True)
    run_cmd('git config user.email "koncauhe@gmail.com"', check=True)
    run_cmd(f"git add {target_file}", check=True)
    run_cmd(f'git commit -m "fix(auto-heal): {cause} [auto-heal]"', check=True)
    run_cmd("git push origin main", check=True)
    if wf_id_or_file:
        dispatch_workflow(wf_id_or_file)
    result.update({"action": "patched_and_retriggered", "detail": f"{target_file}: {cause}"})
    return result


def tier5_write_health_status(drive, health_doc):
    if not drive:
        return
    try:
        from googleapiclient.http import MediaInMemoryUpload
        q = f"'{DRIVE_QUEUE_FOLDER_ID}' in parents and name = 'WATCHDOG_HEALTH_STATUS.json' and trashed = false"
        fs = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
        media = MediaInMemoryUpload(json.dumps(health_doc, ensure_ascii=False, indent=2).encode("utf-8"), mimetype="application/json")
        if fs:
            drive.files().update(fileId=fs[0]["id"], media_body=media).execute()
        else:
            drive.files().create(body={"name": "WATCHDOG_HEALTH_STATUS.json", "parents": [DRIVE_QUEUE_FOLDER_ID]}, media_body=media).execute()
    except Exception as e:
        print(f"[TIER5 WARN] {e}")


def main():
    if not GH_TOKEN:
        print("[WATCHDOG SKIP] Thieu GITHUB_TOKEN.")
        return 0
    drive = build_drive_service()
    t1 = tier1_heartbeat_and_orphan_recovery(drive)
    wf_statuses, latest_failed = tier2_collect_workflow_health()

    target_run, target_wf_id, target_wf_name, target_conc = FAILED_RUN_ID, FAILED_WF_ID, FAILED_WF_NAME, FAILED_CONCLUSION
    if not target_run and latest_failed:
        target_run, target_wf_id, target_wf_name, target_conc = latest_failed

    heal_result = tier3_and_4_heal_run(target_run, target_wf_id, target_wf_name, target_conc) if target_run else {"action": "idle", "detail": "He thong on dinh"}
    tier5_write_health_status(drive, {
        "schema_version": "KONCAUHE_WATCHDOG_AUTO_HEAL_V2",
        "updated_at_vn": now_vn_str(),
        "event": EVENT_NAME,
        "repo": REPO,
        "tier1_recovery": t1,
        "tier2_workflows": wf_statuses,
        "tier3_4_heal": heal_result,
    })
    print("[WATCHDOG v2 DONE]", json.dumps(heal_result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
