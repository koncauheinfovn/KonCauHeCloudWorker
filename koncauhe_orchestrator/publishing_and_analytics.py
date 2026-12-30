"""Long-Term Publishing Manager and Analytics-Driven Optimization Engine."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from .models import AssetRecord, PublishItem, utc_now_iso
from .purpose_registry import PurposeRegistry
from .ssot_store import SSOTStore


class LongTermPublishingManager:
    """Universal multi-platform publishing manager decoupled from production schedules (supports 30-365+ day plans)."""

    DEFAULT_KARAOKE_DAY_OFFSETS = {"K01": 0, "K02": 1, "K03": 2, "K04": 3, "K05": 4}

    def __init__(self, registry: PurposeRegistry, store: SSOTStore) -> None:
        self.registry = registry
        self.store = store

    def _calendar(self) -> dict[str, dict[str, Any]]:
        return self.store.orch["publishing_calendar"]

    def _pub_state(self) -> dict[str, Any]:
        return self.store.orch["publishing_state"]

    @staticmethod
    def _dedup_key(asset_id: str, platform: str, channel_id: str) -> str:
        return f"{asset_id}::{platform}::{channel_id}"

    def schedule_asset(
        self,
        asset: AssetRecord,
        platform: str,
        channel_id: str,
        planned_publish_at: str,
        actor: str = "publisher",
    ) -> PublishItem:
        if asset.quality_status != "PASSED":
            raise ValueError(f"Blocked unverified asset '{asset.asset_id}' (quality_status={asset.quality_status}).")

        dkey = self._dedup_key(asset.asset_id, platform, channel_id)
        if dkey in self._pub_state().get("published_keys", []):
            raise ValueError(f"Duplicate publish blocked for {dkey}.")
        for existing in self._calendar().values():
            if (
                existing.get("asset_id") == asset.asset_id
                and existing.get("platform") == platform
                and existing.get("channel_id") == channel_id
                and existing.get("publishing_status") in ("SCHEDULED", "PUBLISHING", "PUBLISHED")
            ):
                return PublishItem.from_dict(existing)

        pid = "PUB_" + hashlib.sha256(f"{dkey}|{planned_publish_at}".encode()).hexdigest()[:12].upper()
        item = PublishItem(
            publish_id=pid,
            asset_id=asset.asset_id,
            purpose_id=asset.purpose_id,
            content_id=asset.content_id,
            version_id=asset.version_id,
            quality_status=asset.quality_status,
            storage_location=asset.storage_location,
            publishing_status="SCHEDULED",
            planned_publish_at=planned_publish_at,
            platform=platform,
            channel_id=channel_id,
        )
        self._calendar()[pid] = item.to_dict()
        self.store.save(
            actor=actor,
            action="SCHEDULE_PUBLISH",
            target=pid,
            details={"asset_id": asset.asset_id, "platform": platform, "channel_id": channel_id, "planned_publish_at": planned_publish_at},
        )
        return item

    def schedule_karaoke_5day_cycle(
        self,
        song_assets: list[AssetRecord],
        start_date_vn: datetime,
        platform_channels: dict[str, tuple[str, str]],
    ) -> list[PublishItem]:
        """Schedule 5 Karaoke versions across Days 1..5 with independent per-platform times (K05 YouTube-only)."""
        tz = ZoneInfo("Asia/Ho_Chi_Minh")
        base = start_date_vn.astimezone(tz) if start_date_vn.tzinfo else start_date_vn.replace(tzinfo=tz)
        created: list[PublishItem] = []
        for asset in song_assets:
            if asset.quality_status != "PASSED":
                continue
            day_off = self.DEFAULT_KARAOKE_DAY_OFFSETS.get(asset.version_id, 0)
            for platform, (channel_id, hhmm) in platform_channels.items():
                if asset.version_id == "K05" and platform.lower() == "facebook":
                    continue  # K05 Nhạc Không Lời is YouTube-only
                hh, mm = map(int, hhmm.split(":"))
                target_dt = (base + timedelta(days=day_off)).replace(hour=hh, minute=mm, second=0, microsecond=0)
                created.append(self.schedule_asset(asset, platform, channel_id, target_dt.isoformat()))
        return created

    def execute_due_publishes(
        self,
        now_dt: datetime,
        publish_fn: Callable[[PublishItem], tuple[bool, str, str]],
    ) -> list[PublishItem]:
        """Publish due items; preserves archive asset on storage; queues retry on rate-limit/auth errors."""
        results: list[PublishItem] = []
        for pid, raw in list(self._calendar().items()):
            item = PublishItem.from_dict(raw)
            if item.publishing_status not in ("SCHEDULED", "RETRY_PENDING"):
                continue
            planned = datetime.fromisoformat(item.planned_publish_at)
            now_cmp = now_dt.astimezone(planned.tzinfo) if planned.tzinfo else now_dt
            if now_cmp < planned:
                continue

            dkey = self._dedup_key(item.asset_id, item.platform, item.channel_id)
            if dkey in self._pub_state().get("published_keys", []):
                item.publishing_status = "BLOCKED"
                item.error_log = "Duplicate publish prevented"
                self._calendar()[pid] = item.to_dict()
                results.append(item)
                continue

            item.publishing_status = "PUBLISHING"
            ok, ext_id, err = publish_fn(item)
            if ok:
                item.publishing_status = "PUBLISHED"
                item.published_at = utc_now_iso()
                item.external_post_id = ext_id
                self._pub_state().setdefault("published_keys", []).append(dkey)
            else:
                item.retry_count += 1
                item.error_log = err
                item.publishing_status = "RETRY_PENDING" if item.retry_count <= 5 else "FAILED"
                if "quota" in err.lower() or "rate" in err.lower():
                    self._pub_state().setdefault("platform_rate_limits", {})[item.platform] = utc_now_iso()

            self._calendar()[pid] = item.to_dict()
            results.append(item)

        if results:
            self.store.save(actor="publisher", action="EXECUTE_PUBLISH_BATCH", target="publishing_calendar", details={"count": len(results)})
        return results


class AnalyticsOptimizationEngine:
    """Data-grounded analytics engine: never fabricates data, never auto-modifies locked schedules."""

    def __init__(self, store: SSOTStore) -> None:
        self.store = store

    def ingest_real_metric(
        self,
        *,
        purpose_id: str,
        platform: str,
        slot: str,
        views: int,
        ctr: float,
        avg_watch_sec: float,
        retention_pct: float,
        engagements: int,
        source: str,
    ) -> dict[str, Any]:
        if not source or source.lower() in ("mock", "simulated", "fake"):
            raise ValueError("Refusing to ingest non-real/fabricated analytics source.")
        rec = {
            "timestamp": utc_now_iso(),
            "purpose_id": purpose_id,
            "platform": platform,
            "slot": slot,
            "views": int(views),
            "ctr": float(ctr),
            "avg_watch_sec": float(avg_watch_sec),
            "retention_pct": float(retention_pct),
            "engagements": int(engagements),
            "source": source,
        }
        self.store.orch["analytics"]["records"].append(rec)
        self.store.save(actor="analytics", action="INGEST_METRIC", target=purpose_id, details={"platform": platform, "slot": slot})
        return rec

    def recommend_for_purpose(self, purpose_id: str, min_samples: int = 3) -> dict[str, Any]:
        recs = [r for r in self.store.orch["analytics"]["records"] if r.get("purpose_id") == purpose_id]
        if len(recs) < min_samples:
            return {
                "purpose_id": purpose_id,
                "status": "INSUFFICIENT_DATA",
                "sample_count": len(recs),
                "requires_admin_approval": True,
                "message": f"Chưa đủ dữ liệu thực tế ({len(recs)}/{min_samples} mẫu) — không khẳng định giờ cao điểm.",
            }

        slot_scores: dict[str, list[float]] = {}
        for r in recs:
            score = (r["views"] * 0.4) + (r["ctr"] * 1000.0 * 0.2) + (r["retention_pct"] * 2.0) + (r["engagements"] * 1.5)
            slot_scores.setdefault(r["slot"], []).append(score)

        ranked = sorted(
            ((sl, round(sum(vals) / len(vals), 2), len(vals)) for sl, vals in slot_scores.items()),
            key=lambda x: -x[1],
        )
        recommendation = {
            "purpose_id": purpose_id,
            "status": "READY_FOR_ADMIN_REVIEW",
            "sample_count": len(recs),
            "best_slot": ranked[0][0],
            "ranked_slots": [{"slot": s, "score": sc, "samples": n} for s, sc, n in ranked],
            "requires_admin_approval": True,
            "auto_applied": False,
        }
        self.store.orch["analytics"]["recommendations"].append(recommendation)
        return recommendation
