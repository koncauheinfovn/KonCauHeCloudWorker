"""KONCAUHE Smart Book Library — Central Priority Job Queue with File Locking & Pause/Resume."""
import fcntl
import json
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

PRIORITY_HIGH = 100
PRIORITY_NORMAL = 50
PRIORITY_LOW = 10


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


class BookJobQueue:
    def __init__(self, root_dir: Optional[Path] = None):
        base = Path(root_dir) if root_dir else Path(__file__).resolve().parent / "data" / "library"
        self.root_dir = base
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.queue_path = self.root_dir / "book_job_queue.json"
        self.lock_path = self.root_dir / "book_job_queue.lock"
        if not self.queue_path.exists():
            self._write_raw({"updated_at": _now(), "jobs": {}})

    @contextmanager
    def _locked(self):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.lock_path, "a+", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def _read_raw(self) -> Dict[str, Any]:
        if not self.queue_path.exists():
            return {"updated_at": _now(), "jobs": {}}
        try:
            return json.loads(self.queue_path.read_text(encoding="utf-8"))
        except Exception:
            return {"updated_at": _now(), "jobs": {}}

    def _write_raw(self, data: Dict[str, Any]) -> None:
        data["updated_at"] = _now()
        tmp = self.queue_path.with_suffix(f".tmp.{os.getpid()}.{time.time_ns()}")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.queue_path)

    def enqueue(
        self,
        book_id: str,
        title: str,
        source_path: str = "",
        drive_file_id: str = "",
        priority: int = PRIORITY_NORMAL,
        max_retries: int = 3,
        requested_by: str = "background",
    ) -> Dict[str, Any]:
        with self._locked():
            data = self._read_raw()
            jobs = data.setdefault("jobs", {})
            existing = jobs.get(book_id)
            if existing:
                # Never corrupt a currently running job; bump priority if queued/paused/failed
                if priority > int(existing.get("priority") or 0):
                    existing["priority"] = priority
                if existing.get("status") in ("FAILED", "PAUSED"):
                    existing["status"] = "QUEUED"
                if source_path:
                    existing["source_path"] = source_path
                if drive_file_id:
                    existing["drive_file_id"] = drive_file_id
                existing["updated_at"] = _now()
                existing.setdefault("history", []).append({"ts": _now(), "event": "ENQUEUE_OR_BUMP", "priority": priority, "by": requested_by})
                self._write_raw(data)
                return existing

            job = {
                "job_id": f"JOB_{uuid.uuid4().hex[:10]}",
                "book_id": book_id,
                "title": title,
                "source_path": source_path,
                "drive_file_id": drive_file_id,
                "priority": int(priority),
                "status": "QUEUED",
                "attempts": 0,
                "max_retries": int(max_retries),
                "worker_id": "",
                "checkpoint_page": 0,
                "total_pages": 0,
                "last_error": "",
                "requested_by": requested_by,
                "created_at": _now(),
                "updated_at": _now(),
                "history": [{"ts": _now(), "event": "CREATED", "priority": priority, "by": requested_by}],
            }
            jobs[book_id] = job
            self._write_raw(data)
            return job

    def claim_next(self, worker_id: str) -> Optional[Dict[str, Any]]:
        with self._locked():
            data = self._read_raw()
            jobs = data.get("jobs") or {}
            queued = [j for j in jobs.values() if j.get("status") == "QUEUED"]
            if not queued:
                return None
            # Highest priority first, then earliest created_at
            queued.sort(key=lambda j: (-int(j.get("priority") or 0), str(j.get("created_at") or "")))
            chosen = queued[0]
            chosen["status"] = "RUNNING"
            chosen["worker_id"] = worker_id
            chosen["attempts"] = int(chosen.get("attempts") or 0) + 1
            chosen["updated_at"] = _now()
            chosen.setdefault("history", []).append({"ts": _now(), "event": "CLAIMED", "worker": worker_id})
            self._write_raw(data)
            return dict(chosen)

    def update_checkpoint(self, book_id: str, page_num: int, total_pages: int = 0) -> None:
        with self._locked():
            data = self._read_raw()
            j = (data.get("jobs") or {}).get(book_id)
            if not j:
                return
            j["checkpoint_page"] = max(int(j.get("checkpoint_page") or 0), int(page_num))
            if total_pages:
                j["total_pages"] = int(total_pages)
            j["updated_at"] = _now()
            self._write_raw(data)

    def is_paused(self, book_id: str) -> bool:
        data = self._read_raw()
        j = (data.get("jobs") or {}).get(book_id)
        return bool(j and j.get("status") == "PAUSED")

    def pause_job(self, book_id: str) -> Dict[str, Any]:
        with self._locked():
            data = self._read_raw()
            j = (data.get("jobs") or {}).get(book_id)
            if not j:
                return {"ok": False, "error": "job_not_found"}
            j["status"] = "PAUSED"
            j["updated_at"] = _now()
            j.setdefault("history", []).append({"ts": _now(), "event": "PAUSED"})
            self._write_raw(data)
            return {"ok": True, "job": j}

    def resume_job(self, book_id: str, priority: Optional[int] = None) -> Dict[str, Any]:
        with self._locked():
            data = self._read_raw()
            j = (data.get("jobs") or {}).get(book_id)
            if not j:
                return {"ok": False, "error": "job_not_found"}
            j["status"] = "QUEUED"
            if priority is not None:
                j["priority"] = int(priority)
            j["updated_at"] = _now()
            j.setdefault("history", []).append({"ts": _now(), "event": "RESUMED"})
            self._write_raw(data)
            return {"ok": True, "job": j}

    def mark_completed(self, book_id: str, final_state: str = "NEEDS_HUMAN_REVIEW") -> None:
        with self._locked():
            data = self._read_raw()
            j = (data.get("jobs") or {}).get(book_id)
            if not j:
                return
            j["status"] = "COMPLETED"
            j["final_book_state"] = final_state
            j["worker_id"] = ""
            j["updated_at"] = _now()
            j.setdefault("history", []).append({"ts": _now(), "event": "COMPLETED", "state": final_state})
            self._write_raw(data)

    def mark_failed(self, book_id: str, error: str, auto_requeue: bool = True) -> None:
        with self._locked():
            data = self._read_raw()
            j = (data.get("jobs") or {}).get(book_id)
            if not j:
                return
            j["last_error"] = str(error)[:500]
            j["worker_id"] = ""
            attempts = int(j.get("attempts") or 0)
            max_retries = int(j.get("max_retries") or 3)
            if auto_requeue and attempts < max_retries:
                j["status"] = "QUEUED"
                j["priority"] = PRIORITY_LOW
                ev = f"RETRY_QUEUED ({attempts}/{max_retries})"
            else:
                j["status"] = "FAILED"
                ev = "FAILED_FINAL"
            j["updated_at"] = _now()
            j.setdefault("history", []).append({"ts": _now(), "event": ev, "error": j["last_error"]})
            self._write_raw(data)

    def recover_interrupted_jobs(self) -> int:
        """Re-queues RUNNING jobs left behind after a worker crash/restart."""
        with self._locked():
            data = self._read_raw()
            jobs = data.get("jobs") or {}
            recovered = 0
            for j in jobs.values():
                if j.get("status") == "RUNNING":
                    j["status"] = "QUEUED"
                    j["worker_id"] = ""
                    j["updated_at"] = _now()
                    j.setdefault("history", []).append({"ts": _now(), "event": "RECOVERED_AFTER_RESTART"})
                    recovered += 1
            if recovered:
                self._write_raw(data)
            return recovered

    def snapshot(self) -> Dict[str, Any]:
        data = self._read_raw()
        jobs = list((data.get("jobs") or {}).values())
        jobs.sort(key=lambda j: (-int(j.get("priority") or 0), str(j.get("created_at") or "")))
        return {
            "updated_at": data.get("updated_at"),
            "counts": {
                "total": len(jobs),
                "high_priority": sum(1 for j in jobs if int(j.get("priority") or 0) >= PRIORITY_HIGH and j.get("status") in ("QUEUED", "RUNNING")),
                "running": sum(1 for j in jobs if j.get("status") == "RUNNING"),
                "queued": sum(1 for j in jobs if j.get("status") == "QUEUED"),
                "paused": sum(1 for j in jobs if j.get("status") == "PAUSED"),
                "completed": sum(1 for j in jobs if j.get("status") == "COMPLETED"),
                "failed": sum(1 for j in jobs if j.get("status") == "FAILED"),
            },
            "jobs": jobs,
        }
