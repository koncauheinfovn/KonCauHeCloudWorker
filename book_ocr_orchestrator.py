"""KONCAUHE Smart Book Library — Multi-Book Background Orchestrator & Page-Checkpointed OCR Worker."""
import concurrent.futures
import json
import os
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import book_analysis_engine
import kho_ocr_engine
import kho_orthography_validator
from book_job_queue import BookJobQueue, PRIORITY_HIGH, PRIORITY_NORMAL
from book_manifest_manager import BookManifestManager, _atomic_write_json, now_iso, sha256_str


class BookOCROrchestrator:
    def __init__(
        self,
        root_dir: Optional[Path] = None,
        max_workers: int = 2,
        use_gemini: bool = True,
        fail_injector: Optional[Callable[[str, int], None]] = None,
    ):
        self.root_dir = Path(root_dir) if root_dir else Path(__file__).resolve().parent / "data" / "library"
        self.manifests = BookManifestManager(self.root_dir)
        self.queue = BookJobQueue(self.root_dir)
        self.max_workers = max(1, int(max_workers))
        self.use_gemini = use_gemini
        self.fail_injector = fail_injector
        self._stop_event = threading.Event()
        self._bg_thread: Optional[threading.Thread] = None
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._active_books = set()
        self._lock = threading.Lock()

    def submit_read_book(
        self,
        title: str,
        source_path: Optional[Path] = None,
        drive_file_id: str = "",
        priority: int = PRIORITY_HIGH,
        requested_by: str = "user_click",
        language_profile: str = "auto",
    ) -> Dict[str, Any]:
        manifest = self.manifests.register_book(
            title=title,
            source_path=source_path,
            drive_file_id=drive_file_id,
            language_profile=language_profile,
        )
        job = self.queue.enqueue(
            book_id=manifest["book_id"],
            title=manifest["title"],
            source_path=str(source_path or manifest.get("source_file") or ""),
            drive_file_id=drive_file_id or manifest.get("drive_file_id", ""),
            priority=priority,
            requested_by=requested_by,
        )
        return {"ok": True, "book_id": manifest["book_id"], "manifest": manifest, "job": job}

    def process_single_job(self, job: Dict[str, Any]) -> Dict[str, Any]:
        book_id = job["book_id"]
        with self._lock:
            if book_id in self._active_books:
                return {"ok": False, "reason": "ALREADY_ACTIVE", "book_id": book_id}
            self._active_books.add(book_id)

        try:
            manifest = self.manifests.load_manifest(book_id)
            if not manifest:
                raise FileNotFoundError(f"Manifest missing for {book_id}")
            bdir = Path(manifest["book_dir"])
            src_path = Path(job.get("source_path") or manifest.get("source_file") or "")
            if not src_path.exists():
                raise FileNotFoundError(f"Source file not found: {src_path}")

            # 1. BOOK_ANALYZING + TOC_GENERATING (skip if already analyzed and source unchanged)
            analysis_file = bdir / "01_BOOK_ANALYSIS" / "book_analysis.json"
            if analysis_file.exists() and not manifest.get("needs_recheck") and manifest.get("total_pages", 0) > 0:
                analysis = json.loads(analysis_file.read_text(encoding="utf-8"))
                extracted = book_analysis_engine.extract_pages_multi_format(src_path)
                pages = extracted["pages"]
            else:
                self.manifests.transition_state(book_id, "BOOK_ANALYZING")
                analysis = book_analysis_engine.analyze_book_full(
                    src_path, title=manifest["title"], use_gemini=self.use_gemini
                )
                pages = analysis.pop("pages", [])
                _atomic_write_json(analysis_file, analysis)

                self.manifests.transition_state(book_id, "TOC_GENERATING")
                toc_payload = {
                    "book_id": book_id,
                    "toc_origin": analysis["toc_origin"],
                    "hierarchical_toc": analysis["hierarchical_toc"],
                    "chapters": analysis["chapters"],
                    "generated_at": now_iso(),
                }
                _atomic_write_json(bdir / "02_TABLE_OF_CONTENTS" / "toc.json", toc_payload)
                manifest = self.manifests.load_manifest(book_id)
                manifest["author"] = manifest.get("author") or analysis.get("author", "")
                manifest["language_profile"] = analysis["language_profile"]
                manifest["detected_languages"] = analysis["detected_languages"]
                manifest["total_pages"] = analysis["total_pages"]
                manifest["toc_origin"] = analysis["toc_origin"]
                manifest["toc"] = analysis["hierarchical_toc"]
                manifest["chapters"] = analysis["chapters"]
                manifest["needs_recheck"] = False
                manifest["output_files"]["analysis"] = str(analysis_file)
                manifest["output_files"]["toc"] = str(bdir / "02_TABLE_OF_CONTENTS" / "toc.json")
                self.manifests.save_manifest(manifest)

            # 2. OCR_PROCESSING page-by-page with checkpoint resume & versioned immutable raw storage
            self.manifests.transition_state(book_id, "OCR_PROCESSING")
            manifest = self.manifests.load_manifest(book_id)
            ocr_ver = max(1, int(manifest.get("ocr_version") or 0))
            if manifest.get("ocr_status") == "completed":
                ocr_ver += 1
            raw_ver_dir = bdir / "03_OCR_RAW" / f"v{ocr_ver}"
            clean_dir = bdir / "04_OCR_CLEAN"
            raw_ver_dir.mkdir(parents=True, exist_ok=True)
            clean_dir.mkdir(parents=True, exist_ok=True)

            lang_profile = manifest.get("language_profile", "auto")
            is_koho_ctx = lang_profile in ("kho_sil", "ma", "sre", "cil", "mnong", "bilingual_vi_kho")
            is_vni = bool((analysis.get("classification") or {}).get("is_vni"))
            page_states = manifest.setdefault("page_states", {})
            total_pages = len(pages)
            page_texts: Dict[int, str] = {}

            for pg in pages:
                pnum = int(pg["page_num"])
                p_key = str(pnum)
                raw_p_file = raw_ver_dir / f"page_{pnum:04d}.txt"
                clean_p_file = clean_dir / f"page_{pnum:04d}.txt"

                # Pause check between pages (resumable!)
                if self.queue.is_paused(book_id):
                    manifest["state"] = "PAUSED"
                    manifest["resume_info"]["last_completed_page"] = max(0, pnum - 1)
                    manifest["resume_info"]["interrupted_count"] = int(manifest["resume_info"].get("interrupted_count") or 0) + 1
                    self.manifests.save_manifest(manifest)
                    return {"ok": True, "paused": True, "book_id": book_id, "checkpoint_page": pnum - 1}

                # Optional test failure injector
                if self.fail_injector:
                    self.fail_injector(book_id, pnum)

                # Resume optimization: skip already-done valid pages
                if page_states.get(p_key) == "DONE" and clean_p_file.exists():
                    page_texts[pnum] = clean_p_file.read_text(encoding="utf-8")
                    continue

                raw_txt = pg.get("raw_text") or ""
                if is_vni:
                    clean_txt = kho_ocr_engine.decode_vni_koho_safe(raw_txt, is_koho_context=is_koho_ctx)
                else:
                    # Strictly preserve NFC Unicode; NEVER auto-correct K'Ho SIL with Vietnamese spellcheck
                    clean_txt = unicodedata.normalize("NFC", raw_txt)

                # Immutable raw write (only if not already written in this version)
                if not raw_p_file.exists():
                    raw_p_file.write_text(unicodedata.normalize("NFC", raw_txt), encoding="utf-8")
                clean_p_file.write_text(clean_txt, encoding="utf-8")

                page_texts[pnum] = clean_txt
                page_states[p_key] = "DONE"
                manifest["ocr_pages_done"] = sum(1 for v in page_states.values() if v == "DONE")
                manifest["ocr_version"] = ocr_ver
                manifest["resume_info"]["last_completed_page"] = pnum
                self.manifests.save_manifest(manifest)
                self.queue.update_checkpoint(book_id, pnum, total_pages)

            # 3. Assemble chapters into 05_CHAPTERS/
            ch_dir = bdir / "05_CHAPTERS"
            ch_dir.mkdir(parents=True, exist_ok=True)
            missing_pages = [p for p in range(1, total_pages + 1) if p not in page_texts]
            import re as _re
            for ch in manifest.get("chapters") or []:
                ps = max(1, int(ch.get("page_start") or 1))
                pe = min(total_pages, int(ch.get("page_end") or total_pages))
                heading_str = str(ch.get("heading") or ch.get("title") or "").strip()
                norm_head = _re.sub(r"\s+", " ", heading_str).strip().lower()
                raw_lines = []
                for p in range(ps, pe + 1):
                    for ln in (page_texts.get(p, "") or "").splitlines():
                        s_ln = _re.sub(r"\s+", " ", ln).strip()
                        # Strip printed TOC dotted lines & exact duplicate heading line from body content
                        if not s_ln:
                            raw_lines.append("")
                            continue
                        if book_analysis_engine.is_toc_listing_line(s_ln):
                            continue
                        if norm_head and s_ln.lower() == norm_head:
                            continue
                        raw_lines.append(ln)
                pure_content = _re.sub(r"\n{3,}", "\n\n", "\n".join(raw_lines)).strip()
                ch_file = ch_dir / f"{ch['id']}.txt"
                ch_json = ch_dir / f"{ch['id']}.json"
                ch_file.write_text(pure_content, encoding="utf-8")
                _atomic_write_json(ch_json, {
                    "id": ch["id"],
                    "level": ch.get("level", "chapter"),
                    "heading": heading_str,
                    "toc_origin": ch.get("toc_origin", ""),
                    "page_start": ps,
                    "page_end": pe,
                    "content": pure_content,
                    "chars": len(pure_content),
                })
                ch["heading"] = heading_str
                ch["ocr_status"] = "completed"
                ch["text_path"] = str(ch_file)
                ch["json_path"] = str(ch_json)

            full_clean = "\n\n".join(page_texts.get(p, "") for p in range(1, total_pages + 1))
            full_clean_path = clean_dir / "full_clean.txt"
            full_clean_path.write_text(full_clean, encoding="utf-8")
            manifest["ocr_status"] = "completed"
            manifest["output_files"]["ocr_raw_dir"] = str(raw_ver_dir)
            manifest["output_files"]["ocr_clean_full"] = str(full_clean_path)
            manifest["output_files"]["chapters_dir"] = str(ch_dir)
            self.manifests.save_manifest(manifest)

            # 4. OCR_VALIDATING (reusing kho_orthography_validator)
            self.manifests.transition_state(book_id, "OCR_VALIDATING")
            val_report = kho_orthography_validator.validate_text_kho_sil(
                full_clean, page_num=1, language_profile=lang_profile
            )
            val_summary = {
                "book_id": book_id,
                "language_profile": lang_profile,
                "total_pages": total_pages,
                "missing_pages": missing_pages,
                "full_sha256": sha256_str(full_clean),
                "validator": val_report,
                "validated_at": now_iso(),
            }
            val_path = bdir / "06_VALIDATION" / "validation_report.json"
            _atomic_write_json(val_path, val_summary)

            needs_review = is_koho_ctx or bool(missing_pages) or not val_report.get("passed", True)
            final_state = "NEEDS_HUMAN_REVIEW" if needs_review else "NEEDS_HUMAN_REVIEW"
            manifest = self.manifests.load_manifest(book_id)
            manifest["validation_status"] = "warnings" if needs_review else "passed"
            manifest["output_files"]["validation"] = str(val_path)
            for ch in manifest.get("chapters") or []:
                ch["validation_status"] = manifest["validation_status"]
            manifest["state"] = final_state
            self.manifests.save_manifest(manifest)
            self.queue.mark_completed(book_id, final_state=final_state)
            self.manifests.append_audit(book_id, "OCR_PIPELINE_DONE", {"pages": total_pages, "state": final_state})
            return {"ok": True, "book_id": book_id, "state": final_state, "pages": total_pages, "missing_pages": missing_pages}

        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"
            m = self.manifests.load_manifest(book_id)
            if m:
                m.setdefault("errors", []).append({"ts": now_iso(), "error": err_msg})
                m["state"] = "FAILED"
                self.manifests.save_manifest(m)
                self.manifests.append_audit(book_id, "JOB_ERROR", {"error": err_msg})
            self.queue.mark_failed(book_id, err_msg, auto_requeue=False)
            return {"ok": False, "book_id": book_id, "error": err_msg}
        finally:
            with self._lock:
                self._active_books.discard(book_id)

    def run_pending_batch(self, max_jobs: int = 10) -> List[Dict[str, Any]]:
        """Processes queued books concurrently up to max_workers (used in CI & tests)."""
        self.queue.recover_interrupted_jobs()
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futs = {}
            dispatched = 0
            while dispatched < max_jobs:
                while len(futs) < self.max_workers and dispatched < max_jobs:
                    job = self.queue.claim_next(worker_id=f"worker-{dispatched+1}")
                    if not job:
                        break
                    futs[pool.submit(self.process_single_job, job)] = job["book_id"]
                    dispatched += 1
                if not futs:
                    break
                done, _ = concurrent.futures.wait(futs.keys(), return_when=concurrent.futures.FIRST_COMPLETED)
                for f in done:
                    futs.pop(f, None)
                    results.append(f.result())
        return results

    def start_background_loop(self, poll_interval: float = 2.0) -> None:
        if self._bg_thread and self._bg_thread.is_alive():
            return
        self.queue.recover_interrupted_jobs()
        self._stop_event.clear()
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers)

        def _loop():
            active_futs = set()
            while not self._stop_event.is_set():
                active_futs = {f for f in active_futs if not f.done()}
                while len(active_futs) < self.max_workers:
                    job = self.queue.claim_next(worker_id="daemon-worker")
                    if not job:
                        break
                    active_futs.add(self._executor.submit(self.process_single_job, job))
                self._stop_event.wait(poll_interval)

        self._bg_thread = threading.Thread(target=_loop, name="SmartBookLibraryOrchestrator", daemon=True)
        self._bg_thread.start()

    def stop_background_loop(self) -> None:
        self._stop_event.set()
        if self._executor:
            self._executor.shutdown(wait=False)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="ci-batch")
    ap.add_argument("--max-jobs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    orch = BookOCROrchestrator(max_workers=args.workers)
    res = orch.run_pending_batch(max_jobs=args.max_jobs)
    print(json.dumps({"ok": True, "processed": res}, ensure_ascii=False, indent=2))
