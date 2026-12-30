#!/usr/bin/env python3
"""KONCAUHE Universal Scheduler Tick CLI — Shared entrypoint for GitHub Actions & Ubuntu Cloud Worker.

Reads exclusively from KONCAUHE_PIPELINE_SSOT.json (V6 PURPOSE Registry + ScheduleConfig).
Contains ZERO hard-coded PURPOSE branches.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from koncauhe_orchestrator import (
    CentralQueueManager,
    PurposeRegistry,
    SSOTStore,
    ScheduleConflictResolver,
    UniversalResourceManager,
    UniversalScheduler,
)


def _write_github_output(kv: dict[str, str]) -> None:
    out_path = os.environ.get("GITHUB_OUTPUT", "").strip()
    if not out_path:
        return
    with open(out_path, "a", encoding="utf-8") as fh:
        for k, v in kv.items():
            clean_v = str(v).replace("\n", " ").replace("\r", " ")
            fh.write(f"{k}={clean_v}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="KONCAUHE Universal Purpose-Based Scheduler Tick")
    parser.add_argument("--ssot", default=str(ROOT_DIR / "config" / "KONCAUHE_PIPELINE_SSOT.json"))
    parser.add_argument("--now", default="", help="Optional ISO timestamp override (Asia/Ho_Chi_Minh)")
    parser.add_argument("--purpose", default="", help="Optional explicit PURPOSE_ID override")
    parser.add_argument("--reconcile-minutes", type=int, default=90, help="Lookback window for missed Cron triggers")
    args = parser.parse_args()

    tz = ZoneInfo("Asia/Ho_Chi_Minh")
    now_dt = datetime.fromisoformat(args.now).astimezone(tz) if args.now else datetime.now(tz)

    store = SSOTStore(args.ssot)
    registry = PurposeRegistry(store)
    scheduler = UniversalScheduler(registry, store)
    resolver = ScheduleConflictResolver(registry, store)
    queue = CentralQueueManager(registry, store)
    resources = UniversalResourceManager(registry, store)

    conflicts = resolver.detect_conflicts()
    due_jobs = scheduler.evaluate_tick(now_dt=now_dt)
    recovered_jobs = scheduler.reconcile_missed_slots(now_dt=now_dt, lookback_minutes=args.reconcile_minutes)

    all_candidates = due_jobs + recovered_jobs
    if args.purpose:
        target_pid = args.purpose.strip().upper()
        p = registry.assert_registered_and_enabled(target_pid)
        sc = registry.get_schedule(p.schedule_id)
        if sc and not any(j.purpose_id == target_pid for j in all_candidates):
            all_candidates.insert(0, scheduler.build_job_for_slot(p, sc, now_dt, now_dt.strftime("%H:%M")))
        all_candidates = [j for j in all_candidates if j.purpose_id == target_pid]

    enqueued_ids: list[str] = []
    selected_purpose = ""
    selected_pipeline = ""
    for job in all_candidates:
        rec, created = queue.enqueue(job, actor="universal_scheduler_tick")
        if created or not selected_purpose:
            enqueued_ids.append(rec.job_id)
            if not selected_purpose:
                selected_purpose = rec.purpose_id
                selected_pipeline = rec.pipeline_id

    summary = {
        "now_vn": now_dt.isoformat(),
        "timezone": "Asia/Ho_Chi_Minh",
        "registered_purposes": [p.purpose_id for p in registry.list_all()],
        "due_count": len(due_jobs),
        "recovered_missed_count": len(recovered_jobs),
        "enqueued_job_ids": enqueued_ids,
        "selected_purpose_id": selected_purpose,
        "selected_pipeline_id": selected_pipeline,
        "conflict_count": len(conflicts),
        "host_resources": resources.measure_local_host_resources(),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)

    _write_github_output(
        {
            "purpose_id": selected_purpose,
            "pipeline_id": selected_pipeline,
            "enqueued_count": str(len(enqueued_ids)),
            "job_id": enqueued_ids[0] if enqueued_ids else "",
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
