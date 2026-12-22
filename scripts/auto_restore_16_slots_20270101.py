# -*- coding: utf-8 -*-
import json, os, re, subprocess, datetime

ROOT = "/home/its/KonCauHeAuto"
def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)

sync_yml = os.path.join(ROOT, ".github", "workflows", "koncauhe-15m-sync.yml")
txt = open(sync_yml, "r", encoding="utf-8").read()
m = re.search(r"^([ \t]*-\s*)cron:\s*['\"][^'\"]+['\"]", txt, flags=re.MULTILINE)
prefix = m.group(1) if m else "    - "
txt_clean = re.sub(r"^[ \t]*-\s*cron:\s*['\"][^'\"]+['\"][^\n]*\n?", "", txt, flags=re.MULTILINE)
two_crons = (
    f"{prefix}cron: '5 2,5,8,11,14,17,20,23 * * *'   # 8 khung Audio Story (00:05..21:05 VN)\n"
    f"{prefix}cron: '35 0,3,6,9,12,15,18,21 * * *'  # 8 khung Karaoke (01:35..22:35 VN)\n"
)
txt_16 = re.sub(r"(^[ \t]*schedule:\s*\n)", r"\1" + two_crons, txt_clean, count=1, flags=re.MULTILINE)
open(sync_yml, "w", encoding="utf-8").write(txt_16)

cfg_path = os.path.join(ROOT, "config", "render_engine_routing.json")
cfg = json.load(open(cfg_path, "r", encoding="utf-8"))
qf = cfg.setdefault("quota_failover", {})
qf["sync_slots_per_day"] = 16
qf["temporary_mode"] = False
qf["restored_at"] = datetime.datetime.now().isoformat()
qf["sync_cron_utc"] = ["5 2,5,8,11,14,17,20,23 * * *", "35 0,3,6,9,12,15,18,21 * * *"]
json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

run(["git", "add", ".github/workflows/koncauhe-15m-sync.yml", "config/render_engine_routing.json"])
run(["git", "commit", "-m", "chore: auto-restore 16 slots/day after 2027-01-01 quota reset"])
run(["git", "pull", "--rebase", "--autostash", "origin", "main"])
ps = run(["git", "push", "origin", "main"])

logf = "/tmp/kch_auto_restore_16_20270101.log"
open(logf, "w", encoding="utf-8").write(
    f"[KONCAUHE] AUTO RESTORE 16 SLOTS {datetime.datetime.now()}\nPUSH_RC={ps.returncode}\n{ps.stderr}\n"
)
subprocess.run(["python3", "/home/its/KonCauHeAuto/report_to_drive.py", "cat", logf], check=False)
