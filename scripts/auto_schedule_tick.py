#!/usr/bin/env python3
import datetime
import json
import os
import subprocess
from pathlib import Path

REPO = Path("/home/its/KonCauHeAuto")
LOG_DIR = REPO / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "auto_schedule_tick.log"
STATE_FILE = REPO / "render_control_state.json"

def log(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def main():
    os.chdir(REPO)
    st = {}
    if STATE_FILE.is_file():
        try:
            st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            st = {}
    st["schedule_enabled"] = True
    st["auto_schedule"] = True
    st["auto_run_regardless_of_manual"] = True
    st["paused"] = False
    st["last_auto_tick_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

    p_chk = subprocess.run(
        "gh run list --workflow=koncauhe_cloud_render.yml --limit 1 --json databaseId,status,createdAt",
        shell=True, text=True, capture_output=True
    )
    skip_dispatch = False
    try:
        runs = json.loads(p_chk.stdout or "[]")
        if runs:
            r0 = runs[0]
            created = datetime.datetime.fromisoformat(r0["createdAt"].replace("Z", "+00:00"))
            age_sec = (datetime.datetime.now(datetime.timezone.utc) - created).total_seconds()
            if r0.get("status") in ("queued", "in_progress") and age_sec < 600:
                log(f"Skip duplicate dispatch: Run #{r0['databaseId']} already {r0['status']} ({int(age_sec)}s ago)")
                skip_dispatch = True
    except Exception as e:
        log(f"Check run warn: {e}")

    if not skip_dispatch:
        p = subprocess.run(
            ["gh", "workflow", "run", "koncauhe_cloud_render.yml"],
            text=True, capture_output=True
        )
        log(f"Auto-schedule dispatched koncauhe_cloud_render.yml -> rc={p.returncode} out={p.stdout.strip()} err={p.stderr.strip()}")

if __name__ == "__main__":
    main()
