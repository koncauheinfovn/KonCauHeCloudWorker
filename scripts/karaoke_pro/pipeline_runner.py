#!/usr/bin/env python3
"""
KONCAUHE 5-Layer Reusable Karaoke Pipeline Runner.
Applies the single canonical 5-layer architecture & 6 Central Highlands ensembles
to EVERY Karaoke song (starting from Song #1 onward).
"""

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .taynguyen_ensembles import (
    ENSEMBLES,
    select_ensemble_for_song,
)
from .score_and_range_analyzer import (
    analyze_musicxml_range,
    build_score_report,
)
from .koho_lyric_validator import (
    generate_ass_subtitles,
    validate_koho_lyrics,
)
from .manifest_manager import (
    create_production_manifest,
    evaluate_manifest_completeness,
    save_manifest,
)
from .qa_5gates import (
    gate1_score_qa,
)


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text.upper()).strip("_")
    return cleaned[:48] or "SONG"


def normalize_timed_lyrics(raw_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Normalizes either canonical syllable_timing.json or legacy karaoke_lyrics_timed
    into the standard timed_lines list expected by generate_ass_subtitles().
    """
    normalized: List[Dict[str, Any]] = []
    for item in raw_items or []:
        if item.get("type") == "countdown":
            continue
        text = (item.get("text") or item.get("plain") or "").strip()
        if not text:
            continue
        start = float(item.get("start", 0.0))
        end = float(item.get("end", start + 3.0))
        syllables = []
        raw_words = item.get("syllables") or item.get("words") or []
        for w in raw_words:
            if "text" in w:
                syllables.append({
                    "text": w["text"],
                    "start": float(w["start"]),
                    "end": float(w["end"]),
                    "space_after": bool(w.get("space_after", True)),
                })
            elif "w" in w:
                syllables.append({
                    "text": w["w"],
                    "start": float(w["s"]),
                    "end": float(w["e"]),
                    "space_after": bool(w.get("sp", True)),
                })
        normalized.append({
            "text": text,
            "start": start,
            "end": end,
            "syllables": syllables,
        })
    return normalized


def build_song_package(
    *,
    song_id: str,
    song_title: str,
    composer: str,
    original_key: str,
    time_sig: str,
    tempo_bpm: float,
    duration_sec: float,
    mood_tags: List[str],
    output_dir: str,
    mode: str = "minor",
    min_midi: int = 57,
    max_midi: int = 70,
    mean_midi: float = 63.5,
    musicxml_path: Optional[str] = None,
    previous_ensemble_ids: Optional[List[str]] = None,
    timed_lyrics: Optional[List[Dict[str, Any]]] = None,
    scenes: Optional[List[Dict[str, Any]]] = None,
    pdf_source_name: str = "",
    source_pdf_drive_id: str = "",
    source_pdf_page: int = 1,
    test_mode_non_public: bool = True,
) -> Dict[str, Any]:
    """
    Executes Layer 1-3 + Gate 1 & Lyric QA for ANY Karaoke song, outputting:
      - production_manifest.json (4 mandatory products / 7 videos)
      - independent 16x9.ass and 9x16.ass
      - 4 Cloud Render queue JSON files (non-public test mode by default)
    """
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    slug = _slugify(song_id or song_title)

    # Layer 1: Score & Dynamic Vocal Range Analysis (never fixed semitone shifts)
    omr_verified = False
    if musicxml_path and Path(musicxml_path).exists():
        xml_stats = analyze_musicxml_range(Path(musicxml_path))
        min_midi = int(xml_stats["min_midi"])
        max_midi = int(xml_stats["max_midi"])
        mean_midi = float(xml_stats["mean_midi"])
        omr_verified = True
    else:
        omr_verified = bool(source_pdf_drive_id)

    score_report = build_score_report(
        song_title=song_title,
        composer=composer,
        original_key=original_key,
        tempo_bpm=tempo_bpm,
        time_sig=time_sig,
        min_midi=min_midi,
        max_midi=max_midi,
        mean_midi=mean_midi,
        omr_musicxml_verified=omr_verified,
        pdf_source_name=pdf_source_name or f"{slug}.pdf",
        pdf_page=source_pdf_page,
    )
    gate1 = gate1_score_qa(score_report)

    # Layer 2: Central Highlands Ensemble Selection (100% Central Highlands, anti-repeat)
    ensemble = select_ensemble_for_song(
        song_title=song_title,
        tempo_bpm=tempo_bpm,
        mode=mode,
        time_sig=time_sig,
        mood_tags=mood_tags,
        previous_ensemble_ids=previous_ensemble_ids or [],
    )

    # Layer 3: K'Ho Lyric Validation + Independent 16:9 & 9:16 ASS
    norm_lines = normalize_timed_lyrics(timed_lyrics or [])
    lyric_issues = validate_koho_lyrics([ln["text"] for ln in norm_lines])

    ass_16x9_path = out_path / f"{slug}_16x9.ass"
    ass_9x16_path = out_path / f"{slug}_9x16.ass"
    if norm_lines:
        ass_16x9_text = generate_ass_subtitles(
            timed_lines=norm_lines,
            aspect="16x9",
            song_title=song_title,
            total_duration_sec=duration_sec,
        )
        ass_9x16_text = generate_ass_subtitles(
            timed_lines=norm_lines,
            aspect="9x16",
            song_title=song_title,
            total_duration_sec=duration_sec,
        )
        ass_16x9_path.write_text(ass_16x9_text, encoding="utf-8")
        ass_9x16_path.write_text(ass_9x16_text, encoding="utf-8")

    # Layer 1/5: Canonical 4-Product / 7-Video Production Manifest
    manifest = create_production_manifest(
        song_id=song_id,
        song_title=song_title,
        composer=composer,
        score_report=score_report,
        ensemble=ensemble,
        source_pdf_drive_id=source_pdf_drive_id,
        source_pdf_page=source_pdf_page,
        test_mode_non_public=test_mode_non_public,
    )
    manifest["qa_gate1"] = gate1
    manifest["koho_lyric_issues"] = lyric_issues
    manifest["generated_ass_files"] = {
        "ass_16x9": str(ass_16x9_path.name) if norm_lines else "",
        "ass_9x16": str(ass_9x16_path.name) if norm_lines else "",
    }
    manifest_path = out_path / f"{slug}_production_manifest.json"
    save_manifest(manifest, manifest_path)
    completeness = evaluate_manifest_completeness(manifest)

    # Emit 4 Queue JSON files ready for koncauhe_cloud_render.py v3
    queue_files: List[str] = []
    products = manifest.get("products", {})
    for prod_key, prod_data in products.items():
        q_path = out_path / f"QUEUE_{slug}_{prod_key}.json"
        is_inst = prod_key == "INSTRUMENTAL"
        queue_payload = {
            "schema_version": manifest.get("schema_version", "5.0-KONCAUHE-5LAYER"),
            "job_id": f"{slug}_{prod_key}",
            "mode": "INSTRUMENTAL_TAY_NGUYEN" if is_inst else "KARAOKE_THANH_CA",
            "content_type": prod_key,
            "title": prod_data.get("title", song_title),
            "composer": composer,
            "use_shared_intro_outro": False,
            "skip_shared_intro": True,
            "skip_shared_outro": True,
            "auto_publish": not test_mode_non_public,
            "youtube_only": bool(prod_data.get("youtube_only", is_inst)),
            "allow_facebook_publish": not bool(prod_data.get("youtube_only", is_inst)),
            "playlist_title": prod_data.get("playlist_title", ""),
            "channels": prod_data.get("channels", []),
            "ensemble": ensemble,
            "audio_config": {
                "sample_rate_hz": 48000,
                "channels": 2,
                "audio_bitrate": "384k",
                "target_lufs": -16.0,
                "max_true_peak_dbtp": -1.0,
                "use_gong": bool(ensemble.get("use_gong", False)),
                "ban_temple_bell_sounds": True,
                "coda_ritardando_sec": ensemble.get("coda_ritardando_sec", [10, 14]),
                "key_label": prod_data.get("key_label", original_key),
                "semitone_shift": prod_data.get("semitone_shift", 0),
            },
            "video_config": {
                "formats": ["16x9"] if is_inst else ["16x9", "9x16"],
                "zero_cropping": True,
                "dark_ribbon_backdrop": False,
                "motion_mode": "KEN_BURNS_CONTINUOUS_100PCT",
                "xfade_dissolve_sec": 1.2,
            },
            "scenes": scenes or [],
            "social_posts": prod_data.get("social_posts", {}),
            "manifest_ref": manifest_path.name,
        }
        q_path.write_text(json.dumps(queue_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        queue_files.append(str(q_path))

    return {
        "song_id": song_id,
        "manifest_path": str(manifest_path),
        "ass_16x9_path": str(ass_16x9_path) if norm_lines else None,
        "ass_9x16_path": str(ass_9x16_path) if norm_lines else None,
        "queue_files": queue_files,
        "ensemble_id": ensemble.get("ensemble_id"),
        "ensemble_name": ensemble.get("name_vi"),
        "use_gong": ensemble.get("use_gong"),
        "gate1_passed": gate1.get("passed", False),
        "lyric_line_count": len(norm_lines),
        "koho_lyric_issues_count": len(lyric_issues),
        "koho_lyric_issues_sample": lyric_issues[:5],
        "completeness": completeness,
        "test_mode_non_public": test_mode_non_public,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="KONCAUHE 5-Layer Karaoke Pipeline Runner")
    parser.add_argument("--spec", required=True, help="Path to song input JSON spec")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--public", action="store_true", help="Enable public publishing (default: non-public test mode)")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    result = build_song_package(
        song_id=spec.get("song_id", "SONG_001"),
        song_title=spec["song_title"],
        composer=spec.get("composer", ""),
        original_key=spec.get("original_key", "Dm"),
        time_sig=spec.get("time_sig", "2/4"),
        tempo_bpm=float(spec.get("tempo_bpm", 72.0)),
        duration_sec=float(spec.get("duration_sec", 300.0)),
        mood_tags=spec.get("mood_tags", ["lyrical", "contemplative"]),
        output_dir=args.out,
        mode=spec.get("mode", "minor"),
        min_midi=int(spec.get("min_midi", 57)),
        max_midi=int(spec.get("max_midi", 70)),
        mean_midi=float(spec.get("mean_midi", 63.5)),
        musicxml_path=spec.get("musicxml_path"),
        previous_ensemble_ids=spec.get("previous_ensemble_ids", []),
        timed_lyrics=spec.get("karaoke_lyrics_timed") or spec.get("syllable_timing") or [],
        scenes=spec.get("scenes", []),
        pdf_source_name=spec.get("pdf_source_name", ""),
        source_pdf_drive_id=spec.get("source_pdf_drive_id", ""),
        source_pdf_page=int(spec.get("source_pdf_page", 1)),
        test_mode_non_public=not args.public,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
