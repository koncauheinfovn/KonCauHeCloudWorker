#!/usr/bin/env python3
"""KONCAUHE Cloud Bridge V2: Google Drive <-> GitHub Actions (Zero-Terminal Auto Ops)."""
import base64
import io
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from subprocess import Popen, PIPE

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
INBOX_NAME = "GEMINI_CLOUD_BRIDGE.json"
RESULT_NAME = "GITHUB_BRIDGE_RESULT.json"
ERRLOG_NAME = "GITHUB_LAST_ERROR_LOG.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "koncauheinfovn/KonCauHeCloudWorker")
VN_TZ = timezone(timedelta(hours=7))


def now_vn() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S +07:00")


def exec_cmd(cmd: list[str], cwd: str | None = None) -> tuple[int, str, str]:
    proc = Popen(cmd, cwd=cwd, stdout=PIPE, stderr=PIPE, text=True)
    out, err = proc.communicate()
    return proc.returncode, out or "", err or ""


def build_drive():
    raw_json = ""
    b64_val = os.environ.get("KCH_TOKEN_DRIVE_B64", "").strip()
    if b64_val:
        try:
            raw_bytes = base64.b64decode(b64_val)
            try:
                import gzip
                raw_json = gzip.decompress(raw_bytes).decode("utf-8")
            except Exception:
                raw_json = raw_bytes.decode("utf-8")
        except Exception:
            raw_json = ""
    if not raw_json:
        raw_json = (
            os.environ.get("GOOGLE_DRIVE_TOKEN_JSON", "").strip()
            or os.environ.get("GDRIVE_TOKEN_JSON", "").strip()
        )
    if not raw_json:
        raise RuntimeError("Missing Drive token secret in environment")
    info = json.loads(raw_json)
    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def find_file(drive, name: str) -> str | None:
    q = f"'{QUEUE_FOLDER_ID}' in parents and trashed=false and name='{name}'"
    files = (
        drive.files()
        .list(q=q, orderBy="modifiedTime desc", fields="files(id,name,modifiedTime)", pageSize=5)
        .execute()
        .get("files", [])
    )
    return files[0]["id"] if files else None


def read_drive_json(drive, fid: str) -> dict:
    raw = drive.files().get_media(fileId=fid).execute()
    return json.loads(raw.decode("utf-8"))


def upsert_drive_json(drive, name: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaIoBaseUpload(io.BytesIO(payload), mimetype="application/json", resumable=False)
    fid = find_file(drive, name)
    if fid:
        drive.files().update(fileId=fid, media_body=media).execute()
        return fid
    meta = {"name": name, "parents": [QUEUE_FOLDER_ID], "mimeType": "application/json"}
    created = drive.files().create(body=meta, media_body=media, fields="id").execute()
    return created["id"]


def get_failed_log_tail(rid: str | int, tail_n: int = 80) -> str:
    rc, out, err = exec_cmd(["gh", "run", "view", str(rid), "-R", REPO, "--log-failed"])
    if rc == 0 and out.strip():
        return "\n".join(out.splitlines()[-tail_n:])
    jrc, jout, _ = exec_cmd(["gh", "api", f"repos/{REPO}/actions/runs/{rid}/jobs", "--jq", ".jobs[0].id"])
    jid = jout.strip()
    if jrc == 0 and jid.isdigit():
        _, lout, lerr = exec_cmd(["gh", "api", f"repos/{REPO}/actions/jobs/{jid}/logs"])
        combined = lout or lerr
        return "\n".join(combined.splitlines()[-tail_n:])
    return "\n".join((err or "").splitlines()[-tail_n:])


def collect_monitor_snapshot() -> dict:
    rc, out, _ = exec_cmd([
        "gh", "api", f"repos/{REPO}/actions/runs?per_page=10",
        "--jq", ".workflow_runs | map({id, run_number, name, status, conclusion, event, created_at, updated_at, html_url})"
    ])
    runs = []
    if rc == 0 and out.strip():
        try:
            runs = json.loads(out)
        except Exception:
            runs = []

    failed_logs = []
    for r in runs:
        if r.get("conclusion") == "failure" and len(failed_logs) < 2:
            rid = r["id"]
            failed_logs.append({
                "run_id": rid,
                "workflow": r.get("name"),
                "updated_at": r.get("updated_at"),
                "html_url": r.get("html_url"),
                "log_tail": get_failed_log_tail(rid, 80),
            })

    return {
        "updated_at_vn": now_vn(),
        "repo": REPO,
        "recent_runs": runs,
        "failed_logs": failed_logs,
    }


def process_inbox(drive) -> dict:
    fid = find_file(drive, INBOX_NAME)
    if not fid:
        upsert_drive_json(drive, INBOX_NAME, {
            "schema_version": "KONCAUHE_CLOUD_BRIDGE_V1",
            "command_id": "init",
            "status": "IDLE",
            "updated_at_vn": now_vn(),
            "actions": [],
        })
        return {"inbox_status": "INITIALIZED_IDLE"}

    inbox = read_drive_json(drive, fid)
    if str(inbox.get("status", "")).upper() != "PENDING":
        return {"inbox_status": "IDLE", "last_command_id": inbox.get("command_id")}

    cmd_id = str(inbox.get("command_id") or now_vn())
    actions = inbox.get("actions") or []
    outputs = []
    modified_files = []
    overall_ok = True

    for idx, act in enumerate(actions):
        atype = str(act.get("type") or "").strip()
        try:
            if atype == "read_repo_file":
                p = Path(act["path"])
                lines = p.read_text(encoding="utf-8").splitlines()
                s = max(1, int(act.get("start_line", 1)))
                e = min(len(lines), int(act.get("end_line", len(lines))))
                snippet = "\n".join(f"{i}: {lines[i-1]}" for i in range(s, e + 1))
                outputs.append({"idx": idx, "type": atype, "path": act["path"], "ok": True, "content": snippet})

            elif atype == "patch_file":
                p = Path(act["path"])
                if "full_content" in act:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(str(act["full_content"]), encoding="utf-8")
                    modified_files.append(str(p))
                    outputs.append({"idx": idx, "type": atype, "path": str(p), "ok": True, "mode": "full_content"})
                else:
                    src = p.read_text(encoding="utf-8")
                    find_s = str(act["find"])
                    repl_s = str(act["replace"])
                    if find_s in src:
                        p.write_text(src.replace(find_s, repl_s, 1), encoding="utf-8")
                        modified_files.append(str(p))
                        outputs.append({"idx": idx, "type": atype, "path": str(p), "ok": True, "mode": "replace"})
                    elif repl_s in src:
                        outputs.append({"idx": idx, "type": atype, "path": str(p), "ok": True, "mode": "already_applied"})
                    else:
                        raise ValueError(f"Pattern not found in {p}")

            elif atype == "dispatch_workflow":
                wf = str(act["workflow"])
                cmd = ["gh", "workflow", "run", wf, "-R", REPO]
                for k, v in (act.get("inputs") or {}).items():
                    cmd.extend(["-f", f"{k}={v}"])
                rc, out, err = exec_cmd(cmd)
                outputs.append({"idx": idx, "type": atype, "workflow": wf, "ok": rc == 0, "stdout": out, "stderr": err})
                if rc != 0:
                    overall_ok = False

            elif atype == "cancel_run":
                rid = str(act["run_id"])
                rc, out, err = exec_cmd(["gh", "run", "cancel", rid, "-R", REPO])
                outputs.append({"idx": idx, "type": atype, "run_id": rid, "ok": rc == 0, "stdout": out, "stderr": err})
                if rc != 0:
                    overall_ok = False

            elif atype == "run_script":
                script_path = str(act["path"]).strip()
                if not (script_path.startswith("scripts/") and script_path.endswith(".py") and ".." not in script_path):
                    raise ValueError(f"Disallowed script path: {script_path}")
                args = [str(a) for a in (act.get("args") or [])]
                rc, out, err = exec_cmd([sys.executable, script_path, *args])
                outputs.append({
                    "idx": idx,
                    "type": atype,
                    "path": script_path,
                    "ok": rc == 0,
                    "stdout_tail": "\n".join(out.splitlines()[-60:]),
                    "stderr_tail": "\n".join(err.splitlines()[-40:]),
                })
                if rc != 0:
                    overall_ok = False

            elif atype == "fetch_job_log":
                rid = str(act["run_id"])
                tail_n = int(act.get("tail", 100))
                outputs.append({"idx": idx, "type": atype, "run_id": rid, "ok": True, "log_tail": get_failed_log_tail(rid, tail_n)})

            else:
                outputs.append({"idx": idx, "type": atype, "ok": False, "error": f"Unknown action type: {atype}"})
                overall_ok = False
        except Exception as exc:
            overall_ok = False
            outputs.append({"idx": idx, "type": atype, "ok": False, "error": str(exc)})

    commit_sha = ""
    if modified_files:
        unique_files = sorted(set(modified_files))
        py_files = [f for f in unique_files if f.endswith(".py")]
        compile_ok = True
        for pf in py_files:
            crc, _, cerr = exec_cmd([sys.executable, "-m", "py_compile", pf])
            if crc != 0:
                compile_ok = False
                overall_ok = False
                outputs.append({"type": "py_compile", "path": pf, "ok": False, "error": cerr})
        if compile_ok:
            exec_cmd(["git", "config", "user.name", "koncauhe-cloud-bridge"])
            exec_cmd(["git", "config", "user.email", "bot@koncauhe.info.vn"])
            exec_cmd(["git", "add", "-f", "--", *unique_files])
            drc, _, _ = exec_cmd(["git", "diff", "--cached", "--quiet"])
            if drc != 0:
                msg = str(inbox.get("commit_message") or f"chore(cloud-bridge): apply {cmd_id}")
                crc, _, cerr = exec_cmd(["git", "commit", "-m", msg])
                if crc == 0:
                    exec_cmd(["git", "pull", "--rebase", "origin", "main"])
                    prc, _, perr = exec_cmd(["git", "push", "origin", "HEAD:main"])
                    if prc == 0:
                        _, sha_out, _ = exec_cmd(["git", "rev-parse", "--short", "HEAD"])
                        commit_sha = sha_out.strip()
                    else:
                        overall_ok = False
                        outputs.append({"type": "git_push", "ok": False, "stderr": perr})
                else:
                    overall_ok = False
                    outputs.append({"type": "git_commit", "ok": False, "stderr": cerr})
        else:
            exec_cmd(["git", "checkout", "--", "."])

    inbox["status"] = "DONE" if overall_ok else "ERROR"
    inbox["executed_at_vn"] = now_vn()
    inbox["commit_sha"] = commit_sha
    upsert_drive_json(drive, INBOX_NAME, inbox)

    return {
        "inbox_status": inbox["status"],
        "command_id": cmd_id,
        "commit_sha": commit_sha,
        "outputs": outputs,
    }


def main():
    drive = build_drive()
    bridge_res = process_inbox(drive)
    monitor = collect_monitor_snapshot()
    upsert_drive_json(drive, ERRLOG_NAME, monitor)
    result_doc = {
        "schema_version": "KONCAUHE_CLOUD_BRIDGE_RESULT_V1",
        "updated_at_vn": now_vn(),
        "bridge": bridge_res,
        "recent_runs_count": len(monitor.get("recent_runs", [])),
        "failed_count": len(monitor.get("failed_logs", [])),
    }
    upsert_drive_json(drive, RESULT_NAME, result_doc)
    print(f"[CLOUD-BRIDGE] Done: {json.dumps(result_doc, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
