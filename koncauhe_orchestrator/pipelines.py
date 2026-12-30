"""Production Orchestrator, Quality Control Engine, and Purpose Pipeline Adapters."""

from __future__ import annotations

import hashlib
from typing import Any, Protocol

from .models import AssetRecord, JobRecord, JobStatus, PurposeDefinition, utc_now_iso
from .purpose_registry import PurposeRegistry
from .queue_and_resources import CentralQueueManager, UniversalResourceManager
from .ssot_store import SSOTStore


class PipelineAdapter(Protocol):
    adapter_name: str

    def execute(self, job: JobRecord, purpose: PurposeDefinition, store: SSOTStore) -> list[AssetRecord]:
        ...


class QualityControlEngine:
    """Validates produced assets against each PURPOSE's quality_profile before publishing."""

    def validate_asset(self, asset: AssetRecord, purpose: PurposeDefinition) -> tuple[bool, list[str]]:
        errors: list[str] = []
        if not asset.storage_location:
            errors.append("Missing storage_location")
        if not asset.sha256:
            errors.append("Missing SHA-256 checksum")
        qp = purpose.quality_profile or {}
        if qp.get("require_omr_musicxml_verified") and not asset.metadata.get("omr_musicxml_verified"):
            errors.append("OMR MusicXML verification failed or missing")
        if qp.get("require_ocr_verified") and not asset.metadata.get("ocr_verified"):
            errors.append("OCR verification failed or missing")
        if asset.metadata.get("simulated_failure"):
            errors.append(str(asset.metadata.get("failure_reason") or "Quality check failed"))
        ok = len(errors) == 0
        asset.quality_status = "PASSED" if ok else "FAILED"
        return ok, errors


class KaraokePipelineAdapter:
    """Enforces 5 mandatory independent versions (K01..K05) with partial re-render on single-version failure."""

    adapter_name = "karaoke"
    MANDATORY_VERSIONS = [
        ("K01", "TONE GỐC"),
        ("K02", "TONE NAM"),
        ("K03", "TONE NỮ"),
        ("K04", "SONG CA"),
        ("K05", "NHẠC KHÔNG LỜI"),
    ]

    def execute(self, job: JobRecord, purpose: PurposeDefinition, store: SSOTStore) -> list[AssetRecord]:
        song_id = job.content_id
        songs_state = store.orch["pipeline_state"].setdefault("karaoke_songs", {})
        song_rec = songs_state.setdefault(song_id, {"versions": {}, "completed": False})

        fail_versions = set(job.metadata.get("fail_versions") or [])
        target_versions = set(job.metadata.get("only_versions") or [v for v, _ in self.MANDATORY_VERSIONS])

        assets: list[AssetRecord] = []
        for ver_code, ver_label in self.MANDATORY_VERSIONS:
            existing = song_rec["versions"].get(ver_code)
            # Partial re-render rule: NEVER re-render already-PASSED versions
            if existing and existing.get("quality_status") == "PASSED" and ver_code not in job.metadata.get("force_versions", []):
                assets.append(AssetRecord.from_dict(existing))
                continue
            if ver_code not in target_versions:
                continue

            asset_id = f"ASSET_{song_id}_{ver_code}"
            is_fail = ver_code in fail_versions
            checksum = "" if is_fail else hashlib.sha256(f"{song_id}:{ver_code}:{job.job_id}".encode()).hexdigest()
            asset = AssetRecord(
                asset_id=asset_id,
                purpose_id=purpose.purpose_id,
                content_id=song_id,
                version_id=ver_code,
                quality_status="PENDING",
                storage_location=f"drive://KONCAUHE_KARAOKE/{song_id}/06_OUTPUT/{song_id}_{ver_code}.mp4",
                sha256=checksum,
                metadata={
                    "version_label": ver_label,
                    "title": f"{song_id} | {ver_label}",
                    "description": f"Phiên bản {ver_label} độc lập cho {song_id}",
                    "thumbnail": f"drive://KONCAUHE_KARAOKE/{song_id}/03_VISUALS/{ver_code}_thumb.jpg",
                    "omr_musicxml_verified": not is_fail,
                    "ass_max_rows": 2,
                    "youtube_only": ver_code == "K05",
                    "simulated_failure": is_fail,
                    "failure_reason": f"Render failed on {ver_code}" if is_fail else "",
                },
            )
            assets.append(asset)
        return assets

    def update_song_completion(self, song_id: str, assets: list[AssetRecord], store: SSOTStore) -> bool:
        songs_state = store.orch["pipeline_state"].setdefault("karaoke_songs", {})
        song_rec = songs_state.setdefault(song_id, {"versions": {}, "completed": False})
        for a in assets:
            song_rec["versions"][a.version_id] = a.to_dict()
        all_5_passed = all(
            song_rec["versions"].get(v, {}).get("quality_status") == "PASSED"
            for v, _ in self.MANDATORY_VERSIONS
        )
        song_rec["completed"] = all_5_passed
        return all_5_passed


class AudioStoryPipelineAdapter:
    """Preserves existing AudioStory OCR, K'Ho khomain/SIL normalization, and book state untouched."""

    adapter_name = "audiostory"

    def execute(self, job: JobRecord, purpose: PurposeDefinition, store: SSOTStore) -> list[AssetRecord]:
        ep_id = job.content_id
        books_state = store.orch["pipeline_state"].setdefault("audiostory_books", {})
        books_state[ep_id] = {
            "content_id": ep_id,
            "ocr_engine": "kho_ocr_engine.py (preserved)",
            "pronunciation_standard": "khomain/SIL (preserved)",
            "karaoke_bgm_bleed_blocked": True,
            "updated_at": utc_now_iso(),
        }
        checksum = hashlib.sha256(f"{ep_id}:{job.job_id}".encode()).hexdigest()
        return [
            AssetRecord(
                asset_id=f"ASSET_{ep_id}_MASTER",
                purpose_id=purpose.purpose_id,
                content_id=ep_id,
                version_id="MASTER",
                quality_status="PENDING",
                storage_location=f"drive://KONCAUHE_AUDIOSTORY/{ep_id}/{ep_id}_16x9.mp4",
                sha256=checksum,
                metadata={
                    "ocr_verified": True,
                    "khomain_normalized": True,
                    "formats": ["16:9", "9:16"],
                },
            )
        ]


class GenericPurposePipelineAdapter:
    """Zero-code-change adapter for any future registered PURPOSE (Educational, Commentary, Podcast, etc.)."""

    adapter_name = "generic"

    def execute(self, job: JobRecord, purpose: PurposeDefinition, store: SSOTStore) -> list[AssetRecord]:
        cid = job.content_id
        checksum = hashlib.sha256(f"{purpose.purpose_id}:{cid}:{job.job_id}".encode()).hexdigest()
        return [
            AssetRecord(
                asset_id=f"ASSET_{purpose.purpose_id}_{cid}_V1",
                purpose_id=purpose.purpose_id,
                content_id=cid,
                version_id="V1",
                quality_status="PENDING",
                storage_location=f"drive://KONCAUHE_OUTPUT/{purpose.purpose_id}/{cid}.mp4",
                sha256=checksum,
                metadata={"purpose_name": purpose.purpose_name},
            )
        ]


class ProductionOrchestrator:
    """Central 11-step orchestrator coordinating Registry -> Queue -> Resource -> Pipeline -> QC -> Publishing."""

    def __init__(
        self,
        registry: PurposeRegistry,
        queue: CentralQueueManager,
        resources: UniversalResourceManager,
        store: SSOTStore,
        qc: QualityControlEngine | None = None,
    ) -> None:
        self.registry = registry
        self.queue = queue
        self.resources = resources
        self.store = store
        self.qc = qc or QualityControlEngine()
        self._adapters: dict[str, PipelineAdapter] = {
            "karaoke": KaraokePipelineAdapter(),
            "audiostory": AudioStoryPipelineAdapter(),
            "generic": GenericPurposePipelineAdapter(),
        }

    def register_adapter(self, adapter: PipelineAdapter) -> None:
        self._adapters[adapter.adapter_name] = adapter

    def dispatch_next(self) -> list[dict[str, Any]]:
        """Dispatch as many fair-scheduled jobs as available cluster resources allow."""
        dispatched: list[dict[str, Any]] = []
        for job in self.queue.next_fair_candidates():
            worker = self.resources.allocate_worker(job)
            if worker is None:
                continue
            self.queue.update_status(job.job_id, JobStatus.PROCESSING, worker_id=worker.worker_id)
            dispatched.append({"job_id": job.job_id, "purpose_id": job.purpose_id, "worker_id": worker.worker_id})
        return dispatched

    def execute_job(self, job_id: str) -> dict[str, Any]:
        """Run pipeline execution + Quality Control for a dispatched job."""
        job = self.queue.get_job(job_id)
        if job is None:
            raise KeyError(f"Job not found: {job_id}")
        purpose = self.registry.assert_registered_and_enabled(job.purpose_id)
        pipe_spec = self.registry.get_pipeline(purpose.pipeline_id)
        if pipe_spec is None:
            raise ValueError(f"Pipeline not found: {purpose.pipeline_id}")

        adapter = self._adapters.get(pipe_spec.adapter_name, self._adapters["generic"])
        self.queue.update_status(job_id, JobStatus.RENDERING)

        assets = adapter.execute(job, purpose, self.store)
        self.queue.update_status(job_id, JobStatus.VALIDATING)

        passed_assets: list[AssetRecord] = []
        failed_assets: list[tuple[AssetRecord, list[str]]] = []
        for asset in assets:
            ok, errs = self.qc.validate_asset(asset, purpose)
            self.store.orch["asset_registry"][asset.asset_id] = asset.to_dict()
            if ok:
                passed_assets.append(asset)
            else:
                failed_assets.append((asset, errs))

        if isinstance(adapter, KaraokePipelineAdapter):
            all_5_ok = adapter.update_song_completion(job.content_id, assets, self.store)
        else:
            all_5_ok = len(failed_assets) == 0 and len(passed_assets) > 0

        if job.assigned_worker_id:
            self.resources.release_worker(job.assigned_worker_id, job.job_id)

        if failed_assets or not all_5_ok:
            failed_vers = [a.version_id for a, _ in failed_assets]
            err_msg = f"QC failed on versions: {failed_vers}"
            updated = self.queue.mark_retry_or_fail(job_id, err_msg)
            return {
                "job_id": job_id,
                "status": updated.status,
                "passed_versions": [a.version_id for a in passed_assets],
                "failed_versions": failed_vers,
                "song_completed": all_5_ok,
            }

        out_loc = passed_assets[0].storage_location if passed_assets else ""
        self.queue.update_status(job_id, JobStatus.READY_TO_PUBLISH, output_location=out_loc)
        return {
            "job_id": job_id,
            "status": JobStatus.READY_TO_PUBLISH.value,
            "passed_versions": [a.version_id for a in passed_assets],
            "failed_versions": [],
            "song_completed": True,
        }
