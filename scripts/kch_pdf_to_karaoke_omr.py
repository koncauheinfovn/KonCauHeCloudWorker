#!/usr/bin/env python3
r"""
KONCAUHE PDF-to-Karaoke OMR Pro Studio Engine (Clean V12 Architecture)

Pipeline:
  1. PDF pages (300 DPI PNG) -> Audiveris OMR -> MusicXML (.mxl)
  2. music21 score analysis -> key segments, meter, tempo, chords, exact melody notes
  3. Adaptive Central Highlands ensemble selector (6 ensembles; bronze gong ONLY when fitting)
  4. Multi-stem MIDI arrangement + true MIDI tempo ritardando + melodic Coda + tonic resolution
  5. Separate stem rendering (MuseScore_General SF3/SF2) + optional synthesized bronze gong
  6. FFmpeg studio mixdown (3.5s natural tail + exponential fade-out + -14 LUFS / 384 kbps AAC)
  7. Broadcast-grade 2-line A/B Karaoke ASS (no backdrop, exact note \kf, countdown, closing card)
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import mido
import numpy as np
from mido import Message, MetaMessage, MidiFile, MidiTrack
from music21 import chord as m21_chord
from music21 import converter, key as m21_key, meter, note as m21_note, tempo as m21_tempo
from scipy.io import wavfile

SOUNDFONT_CANDIDATES: Tuple[str, ...] = (
    "/usr/share/sounds/sf3/MuseScore_General.sf3",
    "/usr/share/sounds/sf3/MuseScore_General_Lite.sf3",
    "/usr/share/sounds/sf2/GeneralUser_GS.sf2",
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
)

CHANNEL_SPEC = Tuple[int, int, int, int, int, int, str]


@dataclass(frozen=True)
class EnsembleProfile:
    ensemble_id: str
    ensemble_name: str
    use_gong: bool
    outro_style: str
    outro_description: str
    rhythm_specs: Tuple[CHANNEL_SPEC, ...]
    harmony_specs: Tuple[CHANNEL_SPEC, ...]
    lead_specs: Tuple[CHANNEL_SPEC, ...]

    @property
    def all_specs(self) -> Tuple[CHANNEL_SPEC, ...]:
        return self.rhythm_specs + self.harmony_specs + self.lead_specs

    @property
    def instruments_used(self) -> List[str]:
        return [f"{name} (GM {gm})" for _, gm, _, _, _, _, name in self.all_specs]


ENSEMBLE_PROFILES: Dict[str, EnsembleProfile] = {
    "TAY_NGUYEN_DU_DUONG_3_4": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_DU_DUONG_3_4",
        ensemble_name="Tay Nguyen Du Duong 3/4",
        use_gong=False,
        outro_style="sao_bau_goong_arp_fade",
        outro_description="Sao Bau ngan em + Dan Goong rai hop am chu, khong cong chieng",
        rhythm_specs=(
            (2, 32, 64, 18, 8, 92, "Acoustic Upright Bass"),
            (4, 116, 54, 42, 0, 92, "Trong Hogor Taiko"),
            (7, 117, 74, 38, 0, 76, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 28, 0, 64, "Go Tre Woodblock"),
            (9, 0, 64, 24, 0, 48, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 46, 36, 58, 16, 106, "Dan Goong 46"),
            (0, 107, 88, 56, 14, 88, "Dan Goong 107"),
            (11, 108, 48, 58, 18, 92, "Dan Da 108"),
            (1, 24, 76, 48, 16, 86, "Guitar Nylon 24"),
            (3, 48, 42, 76, 28, 60, "Strings 48"),
        ),
        lead_specs=(
            (6, 79, 68, 74, 20, 102, "Sao Bau 79"),
            (8, 73, 56, 70, 18, 88, "Sao Truc 73"),
        ),
    ),
    "TAY_NGUYEN_TRANG_NGHIEM": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_TRANG_NGHIEM",
        ensemble_name="Tay Nguyen Trang Nghiem",
        use_gong=False,
        outro_style="dinh_nam_kni_meditative",
        outro_description="Sao Dinh Nam & Dan K'ni lang dong tren nen T'rung tram, khong cong chieng",
        rhythm_specs=(
            (2, 32, 64, 20, 8, 90, "Acoustic Upright Bass"),
            (4, 116, 54, 46, 0, 90, "Trong Hogor Taiko"),
            (7, 117, 74, 40, 0, 74, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 30, 0, 60, "Go Tre Woodblock"),
            (9, 0, 64, 26, 0, 44, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 12, 34, 58, 16, 104, "T'rung Tram 12"),
            (0, 46, 90, 56, 14, 92, "Dan Goong 46"),
            (11, 108, 48, 62, 18, 102, "Dan Da 108"),
            (1, 110, 76, 54, 16, 82, "Dan K'ni 110"),
            (3, 49, 42, 80, 30, 64, "Slow Strings 49"),
        ),
        lead_specs=(
            (6, 75, 68, 76, 20, 104, "Sao Dinh Nam 75"),
            (8, 110, 56, 72, 18, 84, "Dan K'ni 110 Lead"),
        ),
    ),
    "TAY_NGUYEN_HUNG_TRANG_DAI_NGAN": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_HUNG_TRANG_DAI_NGAN",
        ensemble_name="Tay Nguyen Hung Trang Dai Ngan",
        use_gong=True,
        outro_style="dai_ngan_bronze_gong_cadence",
        outro_description="Sao Dinh Nam & T'rung doi + Cong chieng dong nhan cao trao va vi thanh",
        rhythm_specs=(
            (2, 32, 64, 18, 8, 98, "Acoustic Upright Bass"),
            (4, 116, 52, 42, 0, 116, "Trong Hogor Doi 116"),
            (7, 117, 76, 38, 0, 100, "Trong Hogor Doi 117"),
            (10, 115, 86, 28, 0, 78, "Go Tre Woodblock"),
            (9, 0, 64, 24, 0, 58, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 12, 32, 54, 16, 112, "T'rung Doi 12"),
            (0, 13, 92, 50, 14, 92, "T'rung Doi 13"),
            (11, 108, 48, 58, 18, 100, "Dan Da 108"),
            (1, 60, 76, 52, 16, 86, "French Horn Diu 60"),
            (3, 48, 42, 74, 28, 68, "Strings 48"),
        ),
        lead_specs=(
            (6, 75, 68, 72, 20, 106, "Sao Dinh Nam 75"),
            (8, 77, 56, 70, 18, 90, "Sao Dai Ngan 77"),
        ),
    ),
    "TAY_NGUYEN_LE_HOI_HANH_KHUC": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_LE_HOI_HANH_KHUC",
        ensemble_name="Tay Nguyen Le Hoi Hanh Khuc",
        use_gong=True,
        outro_style="le_hoi_gong_trung_cadence",
        outro_description="T'rung doi + Krong Put + Cong chieng dong ket le hoi",
        rhythm_specs=(
            (2, 32, 64, 18, 8, 98, "Acoustic Upright Bass"),
            (4, 116, 54, 38, 0, 116, "Trong Hogor 116"),
            (7, 117, 74, 34, 0, 98, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 26, 0, 86, "Go Tre 115"),
            (9, 0, 64, 22, 0, 62, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 12, 34, 52, 16, 114, "T'rung Chinh 12"),
            (0, 13, 90, 48, 12, 90, "T'rung Cao 13"),
            (11, 108, 48, 56, 18, 98, "K'rong Put 108"),
            (1, 24, 76, 46, 16, 82, "Guitar 24"),
            (3, 49, 42, 72, 26, 52, "Soft Ambient Pad"),
        ),
        lead_specs=(
            (6, 75, 68, 70, 20, 106, "Sao Dinh Nam 75"),
            (8, 73, 56, 68, 18, 88, "Sao Truc 73"),
        ),
    ),
    "TAY_NGUYEN_MOC_ACOUSTIC": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_MOC_ACOUSTIC",
        ensemble_name="Tay Nguyen Moc Acoustic",
        use_gong=False,
        outro_style="sao_truc_trung_acoustic",
        outro_description="Sao Truc & T'rung moc rai cham tu nhien, khong cong chieng",
        rhythm_specs=(
            (2, 32, 64, 18, 8, 94, "Acoustic Upright Bass"),
            (4, 116, 54, 38, 0, 102, "Trong Hogor Taiko"),
            (7, 117, 74, 34, 0, 86, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 26, 0, 74, "Go Tre Woodblock"),
            (9, 0, 64, 24, 0, 54, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 12, 34, 52, 14, 106, "T'rung Moc 12"),
            (0, 107, 90, 52, 14, 94, "Dan Goong Moc 107"),
            (11, 108, 48, 56, 16, 94, "Dan Da 108"),
            (1, 25, 76, 44, 12, 88, "Guitar Day Thep 25"),
            (3, 49, 42, 70, 24, 48, "Soft Ambient Pad"),
        ),
        lead_specs=(
            (6, 73, 68, 68, 18, 104, "Sao Truc 73"),
            (8, 72, 56, 66, 18, 88, "Sao Dinh Tut 72"),
        ),
    ),
    "TAY_NGUYEN_THANH_CA_HOP_XUONG": EnsembleProfile(
        ensemble_id="TAY_NGUYEN_THANH_CA_HOP_XUONG",
        ensemble_name="Tay Nguyen Thanh Ca Hop Xuong",
        use_gong=False,
        outro_style="sao_choir_plagal_cadence",
        outro_description="Sao Truc + T'rung + Choir giai quyet ket Thanh ca (IV-I), khong cong chieng",
        rhythm_specs=(
            (2, 32, 64, 18, 8, 92, "Acoustic Upright Bass"),
            (4, 116, 54, 42, 0, 96, "Trong Hogor Taiko"),
            (7, 117, 74, 38, 0, 80, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 28, 0, 66, "Go Tre Woodblock"),
            (9, 0, 64, 24, 0, 48, "Soft Shaker"),
        ),
        harmony_specs=(
            (5, 12, 34, 54, 16, 104, "T'rung 12"),
            (0, 0, 88, 50, 12, 86, "Piano 0"),
            (11, 108, 48, 58, 18, 96, "Dan Da 108"),
            (1, 24, 76, 46, 16, 80, "Guitar 24"),
            (3, 52, 42, 78, 30, 68, "Choir Aahs 52"),
        ),
        lead_specs=(
            (6, 73, 68, 72, 20, 102, "Sao Truc 73"),
            (8, 75, 56, 70, 18, 88, "Sao Dinh Nam 75"),
        ),
    ),
}


def run_cmd(cmd: Sequence[str], check: bool = True) -> subprocess.CompletedProcess:
    print("[CMD]", " ".join(str(x) for x in cmd))
    return subprocess.run(list(cmd), check=check)


def find_soundfont(test_dir: Path) -> str:
    tiny_mid = test_dir / "_sf_probe.mid"
    tiny_wav = test_dir / "_sf_probe.wav"
    mid = MidiFile(ticks_per_beat=480)
    tr = MidiTrack()
    tr.append(Message("note_on", channel=0, note=60, velocity=64, time=0))
    tr.append(Message("note_off", channel=0, note=60, velocity=0, time=120))
    mid.tracks.append(tr)
    mid.save(str(tiny_mid))

    repo_root = Path(__file__).resolve().parent.parent
    search_dirs = (
        repo_root / "soundfonts",
        repo_root / "assets" / "soundfonts",
        Path("/usr/local/share/soundfonts"),
    )
    candidates: List[str] = []
    for sdir in search_dirs:
        if sdir.is_dir():
            for ext in ("*.sf3", "*.SF3", "*.sf2", "*.SF2"):
                candidates.extend(sorted(str(p) for p in sdir.glob(ext)))
    candidates.extend(SOUNDFONT_CANDIDATES)

    seen = set()
    for sf in candidates:
        if not sf or sf in seen or not os.path.isfile(sf) or os.path.getsize(sf) < 100_000:
            continue
        seen.add(sf)
        res = subprocess.run(
            ["fluidsynth", "-ni", "-F", str(tiny_wav), "-r", "22050", sf, str(tiny_mid)],
            capture_output=True,
        )
        if res.returncode == 0 and tiny_wav.exists() and tiny_wav.stat().st_size > 1000:
            tiny_mid.unlink(missing_ok=True)
            tiny_wav.unlink(missing_ok=True)
            print(f"[SOUNDFONT] Active: {sf} ({os.path.getsize(sf) // (1024 * 1024)} MB)")
            return sf

    tiny_mid.unlink(missing_ok=True)
    tiny_wav.unlink(missing_ok=True)
    raise RuntimeError("No working SoundFont (.sf3/.sf2) found for FluidSynth.")


def render_pdf_pages(pdf_path: str, page_spec: str, out_dir: Path) -> List[str]:
    img_dir = out_dir / "01_pages"
    img_dir.mkdir(parents=True, exist_ok=True)
    spec = (page_spec or "all").strip().lower()
    if spec == "all":
        run_cmd(["pdftoppm", "-png", "-r", "300", pdf_path, str(img_dir / "page")])
    else:
        pages: List[int] = []
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                a, b = part.split("-", 1)
                pages.extend(range(int(a), int(b) + 1))
            else:
                pages.append(int(part))
        for pg in sorted(set(pages)):
            run_cmd(["pdftoppm", "-png", "-r", "300", "-f", str(pg), "-l", str(pg), pdf_path, str(img_dir / f"page_{pg:03d}")])
    pngs = sorted(glob.glob(str(img_dir / "*.png")))
    if not pngs:
        raise RuntimeError(f"No PNG pages rendered from {pdf_path} (pages={page_spec})")
    return pngs


def run_audiveris_omr(pngs: Sequence[str], out_dir: Path) -> List[str]:
    omr_dir = out_dir / "02_omr_musicxml"
    omr_dir.mkdir(parents=True, exist_ok=True)
    audiveris_bin = shutil.which("Audiveris") or shutil.which("audiveris") or "/opt/audiveris/bin/Audiveris"
    if not os.path.exists(audiveris_bin):
        raise RuntimeError(f"Audiveris binary not found: {audiveris_bin}")
    mxl_files: List[str] = []
    for png in pngs:
        run_cmd([audiveris_bin, "-batch", "-export", "-output", str(omr_dir), png], check=False)
    for ext in ("*.mxl", "*.musicxml", "*.xml"):
        mxl_files.extend(sorted(glob.glob(str(omr_dir / "**" / ext), recursive=True)))
    mxl_files = [f for f in mxl_files if not f.endswith("score.xml")]
    if not mxl_files:
        raise RuntimeError("Audiveris produced no MusicXML (.mxl/.musicxml) output.")
    return mxl_files


def _key_signature_to_name(ks: m21_key.KeySignature, fallback: str = "C major") -> str:
    try:
        return str(ks.asKey())
    except Exception:
        return fallback


def _shift_key_name(key_str: str, semitones: int) -> str:
    if semitones == 0:
        return key_str
    try:
        toks = str(key_str).strip().split()
        tonic = toks[0]
        mode = toks[1].lower() if len(toks) > 1 else "major"
        return str(m21_key.Key(tonic, mode).transpose(semitones))
    except Exception:
        return key_str


def extract_score_timeline(mxl_files: Sequence[str], bpm_override: Optional[float] = None) -> dict:
    notes_out: List[dict] = []
    bar_chords: List[dict] = []
    key_segments: List[dict] = []
    beat_offset = 0.0
    bar_offset = 0
    ts_str = "4/4"
    bpb = 4.0
    bpm = float(bpm_override) if bpm_override else 80.0
    primary_key = "C major"

    for fi, mxl_path in enumerate(mxl_files):
        score = converter.parse(mxl_path)
        ts_el = next(iter(score.recurse().getElementsByClass(meter.TimeSignature)), None)
        if ts_el and fi == 0:
            ts_str = ts_el.ratioString
            bpb = float(ts_el.barDuration.quarterLength)

        mm_el = next(iter(score.recurse().getElementsByClass(m21_tempo.MetronomeMark)), None)
        if mm_el and mm_el.number and not bpm_override and fi == 0:
            bpm = float(mm_el.number)

        part = score.parts[0] if score.parts else score
        measures = list(part.getElementsByClass("Measure"))
        if not measures:
            part = score.flatten()

        try:
            detected_key = str(score.analyze("key"))
        except Exception:
            detected_key = primary_key
        if fi == 0:
            primary_key = detected_key

        cur_key = detected_key
        for k_el in part.recurse().getElementsByClass((m21_key.Key, m21_key.KeySignature)):
            k_name = str(k_el) if isinstance(k_el, m21_key.Key) else _key_signature_to_name(k_el, cur_key)
            k_bar = int(bar_offset + max(0, int((k_el.measureNumber or 1) - 1)))
            if not key_segments or key_segments[-1]["key"] != k_name:
                key_segments.append({"bar": k_bar, "key": k_name})
            cur_key = k_name

        local_end_beat = 0.0
        local_bars = max(1, len(measures)) if measures else 1

        for el in part.flatten().notesAndRests:
            if isinstance(el, m21_note.Note):
                st = beat_offset + float(el.offset)
                du = max(0.125, float(el.quarterLength))
                notes_out.append({
                    "start_beat": round(st, 4),
                    "dur_beat": round(du, 4),
                    "midi": int(el.pitch.midi),
                    "lyric": (el.lyric or "").strip(),
                })
                local_end_beat = max(local_end_beat, float(el.offset) + du)
            elif isinstance(el, m21_chord.Chord) and el.pitches:
                st = beat_offset + float(el.offset)
                du = max(0.125, float(el.quarterLength))
                top = max(el.pitches, key=lambda p: p.midi)
                notes_out.append({
                    "start_beat": round(st, 4),
                    "dur_beat": round(du, 4),
                    "midi": int(top.midi),
                    "lyric": (el.lyric or "").strip(),
                })
                local_end_beat = max(local_end_beat, float(el.offset) + du)

        if not measures:
            local_bars = max(1, int(math.ceil(local_end_beat / max(1.0, bpb))))

        def _key_for_bar(b_idx: int) -> str:
            active = primary_key
            for ks in key_segments:
                if ks["bar"] <= b_idx:
                    active = ks["key"]
            return active

        for lb in range(local_bars):
            abs_b = bar_offset + lb
            b_start = beat_offset + lb * bpb
            b_end = b_start + bpb
            bar_pitches = [n["midi"] for n in notes_out if b_start <= n["start_beat"] < b_end]
            active_k = _key_for_bar(abs_b)
            k_obj = m21_key.Key(*active_k.split()[:2]) if " " in active_k else m21_key.Key("C", "major")
            tonic_midi = int(k_obj.tonic.midi)
            is_min = k_obj.mode == "minor"
            scale_triads = (
                [(0, [0, 3, 7]), (5, [5, 8, 12]), (7, [7, 10, 14]), (3, [3, 7, 10])]
                if is_min
                else [(0, [0, 4, 7]), (5, [5, 9, 12]), (7, [7, 11, 14]), (9, [9, 12, 16])]
            )
            if bar_pitches:
                pcs = {p % 12 for p in bar_pitches}
                best_root, best_notes, best_score = tonic_midi, [tonic_midi + iv for iv in scale_triads[0][1]], -1.0
                for r_off, ivs in scale_triads:
                    cand_pcs = {(tonic_midi + iv) % 12 for iv in ivs}
                    sc = len(pcs & cand_pcs) + (0.2 if r_off == 0 else 0.0)
                    if sc > best_score:
                        best_score = sc
                        best_root = tonic_midi + r_off
                        best_notes = [tonic_midi + iv for iv in ivs]
            else:
                r_off, ivs = scale_triads[0]
                best_root = tonic_midi + r_off
                best_notes = [tonic_midi + iv for iv in ivs]
            bar_chords.append({"bar": abs_b, "root": int(best_root), "notes": [int(x) for x in best_notes], "key": active_k})

        beat_offset += local_bars * bpb
        bar_offset += local_bars

    if not notes_out:
        raise RuntimeError("MusicXML parsed successfully but contained zero melodic notes.")

    return {
        "key": primary_key,
        "key_segments": key_segments or [{"bar": 0, "key": primary_key}],
        "time_signature": ts_str,
        "beats_per_bar": bpb,
        "bpm": round(max(48.0, min(148.0, bpm)), 2),
        "total_bars": max(1, bar_offset),
        "notes": notes_out,
        "bar_chords": bar_chords,
    }


def transpose_score_data(score_data: dict, semitones: int) -> dict:
    if semitones == 0:
        return dict(score_data)
    out = json.loads(json.dumps(score_data))
    out["key"] = _shift_key_name(out["key"], semitones)
    for ks in out.get("key_segments", []):
        ks["key"] = _shift_key_name(ks["key"], semitones)
    for n in out["notes"]:
        n["midi"] = max(36, min(96, int(n["midi"]) + semitones))
    for ci in out["bar_chords"]:
        ci["root"] = max(36, min(84, int(ci["root"]) + semitones))
        ci["notes"] = [max(36, min(96, int(p) + semitones)) for p in ci["notes"]]
        ci["key"] = _shift_key_name(ci.get("key", out["key"]), semitones)
    return out


def parse_tones_spec(tones_str: str, default_transpose: int = 0) -> List[Tuple[str, int]]:
    alias = {"GOC": 0, "ORIG": 0, "NAM": -2, "MALE": -2, "NU": 2, "FEMALE": 2}
    raw = (tones_str or "").strip()
    if not raw:
        tag = "GOC" if default_transpose == 0 else f"T{default_transpose:+d}"
        return [(tag, int(default_transpose))]
    out: List[Tuple[str, int]] = []
    for tok in raw.split(","):
        t = tok.strip().upper()
        if not t:
            continue
        if t in alias:
            out.append((t, alias[t]))
        else:
            semi = int(t)
            out.append(("GOC" if semi == 0 else f"T{semi:+d}", semi))
    return out or [("GOC", 0)]


def select_tay_nguyen_ensemble(score_data: dict, title: str = "") -> EnsembleProfile:
    key_str = str(score_data.get("key", "")).strip()
    ts_str = str(score_data.get("time_signature", "4/4")).strip()
    bpm = float(score_data.get("bpm", 80.0))
    total_bars = max(1, int(score_data.get("total_bars", 1)))
    notes = score_data.get("notes", []) or []

    is_minor = "minor" in key_str.lower() or (len(key_str) > 0 and key_str.endswith("m") and not key_str.lower().endswith("dim"))
    pitches = [int(n["midi"]) for n in notes if "midi" in n]
    pitch_range = (max(pitches) - min(pitches)) if len(pitches) >= 2 else 0
    note_density = len(notes) / float(total_bars)

    if ts_str in ("3/4", "6/8"):
        return ENSEMBLE_PROFILES["TAY_NGUYEN_DU_DUONG_3_4"]
    if is_minor and bpm <= 78.0:
        return ENSEMBLE_PROFILES["TAY_NGUYEN_TRANG_NGHIEM"]
    if pitch_range >= 14 or note_density >= 6.5:
        return ENSEMBLE_PROFILES["TAY_NGUYEN_HUNG_TRANG_DAI_NGAN"]
    if (not is_minor) and bpm >= 84.0:
        return ENSEMBLE_PROFILES["TAY_NGUYEN_LE_HOI_HANH_KHUC"]
    if is_minor and bpm > 78.0:
        return ENSEMBLE_PROFILES["TAY_NGUYEN_MOC_ACOUSTIC"]
    return ENSEMBLE_PROFILES["TAY_NGUYEN_THANH_CA_HOP_XUONG"]


def build_tempo_map(bpm: float, bpb: float, rit_start_bar: int, coda_start_bar: int, coda_bars: int = 4) -> List[Tuple[float, float]]:
    tempo_events: List[Tuple[float, float]] = [(0.0, round(bpm, 2))]
    rit_start_beat = rit_start_bar * bpb
    rit_span_beats = max(bpb, (coda_start_bar - rit_start_bar + coda_bars) * bpb)
    for i in range(1, 9):
        frac = i / 8.0
        target_bpm = max(42.0, bpm * (1.0 - 0.18 * (frac ** 1.25)))
        tempo_events.append((round(rit_start_beat + frac * rit_span_beats, 4), round(target_bpm, 2)))
    tempo_events.append((round((coda_start_bar + coda_bars) * bpb, 4), round(max(40.0, bpm * 0.78), 2)))
    return tempo_events


def beat_to_sec_with_tempo(beat: float, tempo_events: Sequence[Tuple[float, float]]) -> float:
    ordered = sorted(tempo_events or [(0.0, 80.0)], key=lambda x: x[0])
    sec = 0.0
    cur_b = 0.0
    cur_bpm = float(ordered[0][1])
    for ev_b, ev_bpm in ordered:
        if ev_b <= cur_b:
            cur_bpm = float(ev_bpm)
            continue
        if beat <= ev_b:
            return sec + (beat - cur_b) * (60.0 / cur_bpm)
        sec += (ev_b - cur_b) * (60.0 / cur_bpm)
        cur_b = ev_b
        cur_bpm = float(ev_bpm)
    return sec + max(0.0, beat - cur_b) * (60.0 / cur_bpm)


def _append_timed_events(track: MidiTrack, events: List[Tuple[float, Message]], tpq: int) -> None:
    events.sort(key=lambda x: (x[0], 0 if x[1].type == "note_off" else (1 if x[1].type == "control_change" else 2)))
    last_tick = 0
    for beat, msg in events:
        tick = max(0, int(round(beat * tpq)))
        msg.time = max(0, tick - last_tick)
        track.append(msg)
        last_tick = tick


def save_stem_midi(
    path: Path,
    ts_str: str,
    tpq: int,
    channel_specs: Sequence[CHANNEL_SPEC],
    events_by_ch: Dict[int, List[Tuple[float, Message]]],
    tempo_events: Sequence[Tuple[float, float]],
) -> None:
    mid = MidiFile(ticks_per_beat=tpq)
    meta_tr = MidiTrack()
    num, den = (int(x) for x in ts_str.split("/"))
    meta_tr.append(MetaMessage("time_signature", numerator=num, denominator=den, time=0))
    last_tick = 0
    for b_pos, b_bpm in sorted(tempo_events, key=lambda x: x[0]):
        tick = max(0, int(round(b_pos * tpq)))
        meta_tr.append(MetaMessage("set_tempo", tempo=mido.bpm2tempo(max(36.0, float(b_bpm))), time=max(0, tick - last_tick)))
        last_tick = tick
    mid.tracks.append(meta_tr)

    for ch, prog, pan, rev, cho, vol, name in channel_specs:
        tr = MidiTrack()
        tr.append(MetaMessage("track_name", name=name, time=0))
        if ch != 9:
            tr.append(Message("program_change", channel=ch, program=prog, time=0))
        tr.append(Message("control_change", channel=ch, control=7, value=vol, time=0))
        tr.append(Message("control_change", channel=ch, control=10, value=pan, time=0))
        tr.append(Message("control_change", channel=ch, control=91, value=rev, time=0))
        tr.append(Message("control_change", channel=ch, control=93, value=cho, time=0))
        _append_timed_events(tr, list(events_by_ch[ch]), tpq)
        mid.tracks.append(tr)

    mid.save(str(path))


def synthesize_bronze_gong_stem(gong_hits: Sequence[Tuple[float, int, float]], total_sec: float, wav_out: Path, sr: int = 48000) -> None:
    n_samples = int(math.ceil((total_sec + 3.0) * sr))
    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)
    for hit_sec, midi_root, amp in gong_hits:
        freq = 440.0 * (2.0 ** ((midi_root - 12 - 69) / 12.0))
        dur = 5.5
        t = np.linspace(0.0, dur, int(dur * sr), endpoint=False)
        env = (1.0 - np.exp(-t / 0.018)) * np.exp(-t / 1.85)
        sig = np.zeros_like(t)
        for ratio, gain, decay in ((1.00, 1.00, 1.85), (1.98, 0.42, 1.40), (2.41, 0.24, 1.05), (3.03, 0.16, 0.85), (3.87, 0.10, 0.60)):
            p_env = (1.0 - np.exp(-t / 0.015)) * np.exp(-t / decay)
            wobble = 1.0 + 0.0025 * np.sin(2.0 * math.pi * 2.2 * t)
            sig += gain * p_env * np.sin(2.0 * math.pi * freq * ratio * wobble * t)
        sig *= env * amp
        idx0 = int(hit_sec * sr)
        idx1 = min(n_samples, idx0 + len(sig))
        if idx1 > idx0:
            seg = sig[: idx1 - idx0]
            left[idx0:idx1] += seg * 0.92
            right[idx0:idx1] += np.roll(seg, min(int(0.014 * sr), len(seg))) * 0.88
    if gong_hits:
        peak = max(1e-6, float(np.max(np.abs(np.stack([left, right])))))
        if peak > 0.9:
            left *= 0.85 / peak
            right *= 0.85 / peak
    wavfile.write(str(wav_out), sr, (np.stack([left, right], axis=1) * 32767.0).astype(np.int16))


def arrange_pro_stems(
    score_data: dict,
    out_dir: Path,
    min_seconds: float = 310.0,
    force_passes: int = 0,
    title: str = "",
) -> Tuple[float, List[dict], dict, EnsembleProfile]:
    rng = random.Random(20261227)
    tpq = 480
    bpm = float(score_data["bpm"])
    bpb = float(score_data["beats_per_bar"])
    pass_bars = int(score_data["total_bars"])
    pass_beats = pass_bars * bpb
    bar_chords = score_data["bar_chords"]

    intro_bars, interlude_bars, coda_bars, resolve_bars = 8, 8, 4, 2
    outro_total_bars = coda_bars + resolve_bars
    reverb_tail_sec = 3.5

    if force_passes > 0:
        passes = int(force_passes)
    else:
        passes = 1
        while passes < 4:
            est_beats = (intro_bars + passes * pass_bars + max(0, passes - 1) * interlude_bars + outro_total_bars) * bpb
            if min_seconds <= 0 or (est_beats * (60.0 / bpm) + reverb_tail_sec) >= min_seconds:
                break
            passes += 1

    ensemble = select_tay_nguyen_ensemble(score_data, title=title)
    ev: Dict[int, List[Tuple[float, Message]]] = {ch: [] for ch, *_ in ensemble.all_specs}
    gong_hits: List[Tuple[float, int, float]] = []

    coda_start_bar = intro_bars + passes * pass_bars + max(0, passes - 1) * interlude_bars
    rit_start_bar = max(intro_bars, coda_start_bar - 2)
    tempo_events = build_tempo_map(bpm, bpb, rit_start_bar, coda_start_bar, coda_bars=coda_bars)

    def b2s(beat_val: float) -> float:
        return beat_to_sec_with_tempo(beat_val, tempo_events)

    def push_note(ch: int, pitch: int, vel: int, start_b: float, dur_b: float, jitter: float = 0.011) -> None:
        p = max(24, min(108, int(pitch)))
        v = max(12, min(122, int(vel + rng.randint(-4, 4))))
        st = max(0.0, start_b + rng.uniform(-jitter, jitter))
        ev[ch].append((st, Message("note_on", channel=ch, note=p, velocity=v, time=0)))
        ev[ch].append((st + max(0.08, dur_b), Message("note_off", channel=ch, note=p, velocity=0, time=0)))

    def push_cc(ch: int, ctrl: int, val: int, beat: float) -> None:
        ev[ch].append((max(0.0, beat), Message("control_change", channel=ch, control=ctrl, value=max(0, min(127, int(val))), time=0)))

    def maybe_gong(beat_val: float, midi_root: int, amp: float) -> None:
        if ensemble.use_gong:
            gong_hits.append((b2s(beat_val), midi_root, amp))

    def arrange_bar(abs_bar: int, ci: dict, section: str, is_fill: bool = False, is_start: bool = False) -> None:
        b0 = abs_bar * bpb
        root = int(ci["root"])
        c_notes = [int(x) for x in ci["notes"]]
        is_chorus = section in ("chorus", "interlude")
        energy = {"intro": 0.78, "verse": 0.84, "chorus": 1.0, "interlude": 0.94, "coda": 0.62}.get(section, 0.85)
        arp = c_notes + [c_notes[0] + 12]
        steps = max(2, int(round(bpb * 2)))

        for s in range(steps):
            accent = 1.08 if s == 0 else (0.94 if s % 2 == 0 else 0.82)
            push_note(5, arp[s % len(arp)] + 12, int(74 * energy * accent), b0 + s * 0.5, 0.36)
        if is_chorus or section == "intro" or abs_bar % 2 == 0:
            for s in (0, 2, 3):
                if s < steps:
                    push_note(0, c_notes[s % len(c_notes)] + 24, int(56 * energy), b0 + s * 0.5, 0.24)
        push_note(11, root + 12, int(72 * energy), b0, 0.55)
        if bpb >= 2:
            push_note(11, c_notes[-1] + 12, int(62 * energy), b0 + bpb * 0.5, 0.45)
        for s in range(steps):
            if s in (0, 2) or (is_chorus and s in (1, 3)):
                push_note(1, c_notes[s % len(c_notes)] + 12, int(46 * energy), b0 + s * 0.5, 0.44)
        if section != "intro" or abs_bar >= 4:
            push_note(2, root - 12, int(78 * energy), b0, bpb * 0.58)
            if bpb >= 2:
                push_note(2, root - 5, int(66 * energy), b0 + bpb * 0.5, bpb * 0.38)
        if section in ("chorus", "coda"):
            push_cc(3, 11, int(70 * energy), b0)
            for np_note in c_notes:
                push_note(3, np_note + 12, int(40 * energy), b0, bpb * 0.96)
        if section != "coda":
            if is_start or (is_chorus and abs_bar % 4 == 0):
                maybe_gong(b0, root, 0.54 if is_start else 0.36)
            if section != "intro" or abs_bar >= 2:
                push_note(4, 45, int(90 * energy), b0, 0.32)
                if bpb >= 2:
                    push_note(7, 57, int(70 * energy), b0 + bpb * 0.5, 0.24)
            for s in range(steps):
                t = b0 + s * 0.5
                if s % 2 == 1:
                    push_note(10, 74 if is_chorus else 70, int(54 * energy), t, 0.14)
                push_note(9, 70, int(32 * energy), t, 0.14)
            if is_fill:
                for ti, tn in enumerate((55, 53, 50, 45)):
                    push_note(4, tn, int(84 * energy), b0 + max(0.0, bpb - 1.0) + ti * 0.25, 0.22)

    maybe_gong(0.15, int(bar_chords[0]["root"]), 0.76)
    for b in range(intro_bars):
        arrange_bar(b, bar_chords[b % len(bar_chords)], "intro", is_fill=(b == intro_bars - 1), is_start=(b == 0))
    for n in score_data["notes"]:
        if n["start_beat"] < intro_bars * bpb:
            push_note(6, n["midi"] + 12, 84, n["start_beat"], n["dur_beat"] * 0.94)
            push_note(8, n["midi"], 50, n["start_beat"], n["dur_beat"] * 0.92)

    cursor_bar = intro_bars
    vocal_passes: List[dict] = []
    for p_idx in range(passes):
        p_start_b = cursor_bar * bpb
        half_bar = max(1, pass_bars // 2)
        for b in range(pass_bars):
            ci = bar_chords[b % len(bar_chords)]
            sec = "verse" if b < half_bar else "chorus"
            if b == half_bar:
                maybe_gong((cursor_bar + b) * bpb, int(ci["root"]), 0.48)
            arrange_bar(cursor_bar + b, ci, sec, is_fill=(b in (half_bar - 1, pass_bars - 1)), is_start=(b in (0, half_bar)))

        pass_notes_sec = []
        for n in score_data["notes"]:
            abs_b = p_start_b + n["start_beat"]
            push_note(8, n["midi"], 44, abs_b, n["dur_beat"] * 0.90, jitter=0.006)
            s_sec = b2s(abs_b)
            e_sec = b2s(abs_b + n["dur_beat"])
            pass_notes_sec.append({
                "start_sec": round(s_sec, 3),
                "dur_sec": round(max(0.06, e_sec - s_sec), 3),
                "midi": int(n["midi"]),
                "lyric": n["lyric"],
            })
        vocal_passes.append({
            "pass_index": p_idx + 1,
            "start_sec": round(b2s(p_start_b), 3),
            "end_sec": round(b2s(p_start_b + pass_beats), 3),
            "notes": pass_notes_sec,
        })
        cursor_bar += pass_bars

        if p_idx < passes - 1:
            inter_b = cursor_bar * bpb
            maybe_gong(inter_b, int(bar_chords[0]["root"]), 0.56)
            for b in range(interlude_bars):
                arrange_bar(cursor_bar + b, bar_chords[b % len(bar_chords)], "interlude", is_fill=(b == interlude_bars - 1), is_start=(b == 0))
            for n in score_data["notes"]:
                if n["start_beat"] < interlude_bars * bpb:
                    push_note(6, n["midi"] + 12, 82, inter_b + n["start_beat"], n["dur_beat"] * 0.94)
            cursor_bar += interlude_bars

    outro_start_b = cursor_bar * bpb
    coda_chords = [bar_chords[max(0, len(bar_chords) - k) % len(bar_chords)] for k in (4, 3, 2, 1)]
    for b in range(coda_bars):
        arrange_bar(cursor_bar + b, coda_chords[b], "coda", is_start=(b == 0))
        dec_cc = max(32, int(round(92 - b * 14)))
        for ch_d in (0, 1, 3, 5, 6, 8, 11):
            push_cc(ch_d, 11, dec_cc, (cursor_bar + b) * bpb)

    tail_window = coda_bars * bpb
    tail_offset = max(0.0, pass_beats - tail_window)
    for n in score_data["notes"]:
        if tail_offset <= n["start_beat"] < pass_beats:
            rel_b = n["start_beat"] - tail_offset
            vel_fade = int(round(74 - 22 * (rel_b / max(1.0, tail_window))))
            push_note(6, n["midi"] + 12, max(36, vel_fade), outro_start_b + rel_b, n["dur_beat"] * 1.05)

    tonic_ci = bar_chords[0]
    tonic_root = int(tonic_ci["root"])
    tonic_notes = [int(x) for x in tonic_ci["notes"]]
    res_beat = (cursor_bar + coda_bars) * bpb
    for idx, ap in enumerate(tonic_notes + [tonic_notes[0] + 12]):
        push_note(5, ap + 12, max(34, 62 - idx * 6), res_beat + idx * 0.45, 1.8)
        push_note(11, ap + 12, max(28, 52 - idx * 6), res_beat + idx * 0.55, 1.6)
    push_note(2, tonic_root - 12, 58, res_beat, bpb * 1.6)
    for np_note in tonic_notes:
        push_note(3, np_note + 12, 34, res_beat, bpb * 1.8)
    push_note(6, tonic_root + 12, 52, res_beat + 0.5, bpb * 1.5)
    maybe_gong(res_beat, tonic_root, 0.70)

    total_duration_sec = round(b2s((cursor_bar + outro_total_bars) * bpb) + reverb_tail_sec, 2)

    stems_dir = out_dir / "03_stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    stem_paths = {
        "rhythm": stems_dir / "stem_rhythm.mid",
        "harmony": stems_dir / "stem_harmony.mid",
        "lead": stems_dir / "stem_lead.mid",
        "gong": stems_dir / "stem_gong.wav" if ensemble.use_gong else None,
    }
    save_stem_midi(stem_paths["rhythm"], score_data["time_signature"], tpq, ensemble.rhythm_specs, ev, tempo_events)
    save_stem_midi(stem_paths["harmony"], score_data["time_signature"], tpq, ensemble.harmony_specs, ev, tempo_events)
    save_stem_midi(stem_paths["lead"], score_data["time_signature"], tpq, ensemble.lead_specs, ev, tempo_events)
    if stem_paths["gong"] is not None:
        synthesize_bronze_gong_stem(gong_hits, total_duration_sec, stem_paths["gong"])

    return total_duration_sec, vocal_passes, stem_paths, ensemble


def render_and_master_stems(sf_path: str, stem_paths: dict, master_m4a: Path, total_duration_sec: float, use_gong: bool) -> None:
    """Dual-Engine V2026 Modern Karaoke Live Band (FluidSynth SF2) + Hybrid SFZ Tay Nguyen Masterer."""
    wav_rhy = stem_paths["rhythm"].with_suffix(".wav")
    wav_har = stem_paths["harmony"].with_suffix(".wav")
    wav_led = stem_paths["lead"].with_suffix(".wav")
    for mid_f, wav_f, gain in ((stem_paths["rhythm"], wav_rhy, "0.78"), (stem_paths["harmony"], wav_har, "0.66"), (stem_paths["lead"], wav_led, "0.60")):
        run_cmd(["fluidsynth", "-ni", "-R", "1", "-C", "1", "-g", gain, "-F", str(wav_f), "-r", "48000", sf_path, str(mid_f)])

    wav_sfz = stem_paths["lead"].parent / "stem_taynguyen_sfz.wav"
    has_sfz = False
    try:
        from scripts.karaoke_pro.sfz_hybrid_engine import render_sfz_taynguyen_stem
        res_sfz = render_sfz_taynguyen_stem(stem_paths["lead"], stem_paths["harmony"], total_duration_sec, wav_sfz)
        has_sfz = res_sfz is not None and wav_sfz.exists() and wav_sfz.stat().st_size > 1024
    except Exception as sfz_err:
        print(f"[SFZ-HYBRID] Fallback to V2026 FluidSynth only: {sfz_err}")

    fade_dur = 3.2
    fade_expr = f",afade=t=out:st={max(1.0, total_duration_sec - fade_dur):.2f}:d={fade_dur:.2f}:curve=exp" if total_duration_sec > fade_dur + 2.0 else ""

    inputs = ["-i", str(wav_rhy), "-i", str(wav_har), "-i", str(wav_led)]
    chains = [
        "[0:a]highpass=f=32,bass=g=2.8:f=70,acompressor=threshold=-18dB:ratio=3:attack=10:release=120,volume=0.96[rhy]",
        "[1:a]highpass=f=110,equalizer=f=320:t=q:w=1.2:g=-3.0,equalizer=f=2200:t=q:w=1.2:g=-2.0,treble=g=1.5:f=7500,aecho=0.8:0.85:45|90:0.18|0.12,volume=0.80[har]",
        f"[2:a]highpass=f=240,aecho=0.8:0.88:60|120:0.22|0.14,volume={'0.28' if has_sfz else '0.76'}[led]",
    ]
    mix_labels = "[rhy][har][led]"

    if has_sfz:
        idx_sfz = len(inputs) // 2
        inputs += ["-i", str(wav_sfz)]
        chains.append(
            f"[{idx_sfz}:a]highpass=f=160,equalizer=f=2400:t=q:w=1.2:g=2.2,aecho=0.8:0.86:55|110:0.20|0.12,volume=0.96[sfz]"
        )
        mix_labels += "[sfz]"

    if use_gong and stem_paths.get("gong") is not None:
        idx_gng = len(inputs) // 2
        inputs += ["-i", str(stem_paths["gong"])]
        chains.append(f"[{idx_gng}:a]highpass=f=50,aecho=0.8:0.90:85|170:0.30|0.18,volume=0.52[gng]")
        mix_labels += "[gng]"

    n_in = len(inputs) // 2
    chains.append(
        f"{mix_labels}amix=inputs={n_in}:duration=longest:dropout_transition=3:normalize=0,apad=pad_dur=3.5,"
        f"acompressor=threshold=-14dB:ratio=2.2:attack=18:release=200,loudnorm=I=-16:TP=-1.0:LRA=9{fade_expr}[out]"
    )
    fc = ";".join(chains)

    cmd = ["ffmpeg", "-y"] + inputs + ["-filter_complex", fc, "-map", "[out]"]
    if total_duration_sec > 0:
        cmd += ["-t", f"{total_duration_sec:.2f}"]
    cmd += ["-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "384k", str(master_m4a)]
    run_cmd(cmd)


def fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _split_kho_syllables(line_text: str) -> List[Tuple[str, bool]]:
    out: List[Tuple[str, bool]] = []
    for tok in str(line_text).strip().split():
        if "-" in tok and len(tok) > 1 and not tok.startswith("-") and not tok.endswith("-"):
            parts = [p for p in tok.split("-") if p]
            for i, part in enumerate(parts):
                out.append((part + "-", False) if i < len(parts) - 1 else (part, True))
        else:
            out.append((tok, True))
    return out


def build_exact_karaoke_ass(
    title: str,
    bpm: float,
    vocal_passes: Sequence[dict],
    lyrics_lines: Sequence[str],
    ass_out: Path,
    total_duration_sec: float = 0.0,
    stanzas: Optional[Sequence[Sequence[str]]] = None,
) -> List[dict]:
    beat_sec = 60.0 / bpm
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: RowA,Noto Sans,52,&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,1,140,80,40,1\n"
        "Style: RowB,Noto Sans,52,&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,3,80,140,40,1\n"
        "Style: Dots,Noto Sans,42,&H004FD5FF,&H004FD5FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3.2,1.5,1,140,80,40,1\n"
        "Style: TopCTA,Noto Sans,30,&H00E8F6FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2.6,1.2,8,100,100,34,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    dialogues: List[str] = [
        f"Dialogue: 2,{fmt_ass_time(1.5)},{fmt_ass_time(7.5)},TopCTA,,0,0,0,,{{\\an5\\pos(960,540)\\fad(450,550)\\bord4\\shad2\\c&H004FD5FF&\\fs58}}{title}"
    ]
    timed_json: List[dict] = []

    cta_messages = (
        "Nhan Thich, Chia se va Dang ky kenh KONCAUHE de hat cung cong doan!",
        "Binh luan bai Thanh Ca yeu thich va bat chuong thong bao kenh KONCAUHE!",
        "Ung ho kenh KONCAUHE bang mot luot Thich va Chia se den nguoi than!",
    )
    t_cta = 60.0
    cta_i = 0
    while t_cta + 8.0 < total_duration_sec:
        dialogues.append(f"Dialogue: 3,{fmt_ass_time(t_cta)},{fmt_ass_time(t_cta + 7.0)},TopCTA,,0,0,0,,{{\\fad(350,350)}}{cta_messages[cta_i % len(cta_messages)]}")
        t_cta += 60.0
        cta_i += 1

    all_line_items: List[Tuple[float, float, str, List[Tuple[str, float, float, bool]], int, int]] = []
    for p_idx, p in enumerate(vocal_passes):
        notes = p["notes"]
        if not notes:
            continue
        pass_lines = [str(ln).strip() for ln in (stanzas[p_idx % len(stanzas)] if stanzas else lyrics_lines) if str(ln).strip()]
        first_t = float(notes[0]["start_sec"])
        for dots, mult in (("● ● ●", 3), ("● ●", 2), ("●", 1)):
            ds = max(0.0, first_t - mult * beat_sec)
            de = max(ds + 0.1, first_t - (mult - 1) * beat_sec)
            dialogues.append(f"Dialogue: 2,{fmt_ass_time(ds)},{fmt_ass_time(de)},Dots,,0,0,0,,{{\\an1\\pos(140,726)}}{dots}")
            timed_json.append({"type": "countdown", "pass_idx": p_idx, "dots": dots, "start": round(ds, 3), "end": round(de, 3)})

        if pass_lines:
            all_words: List[Tuple[str, bool]] = []
            counts: List[int] = []
            for ln in pass_lines:
                ws = _split_kho_syllables(ln)
                if ws:
                    all_words.extend(ws)
                    counts.append(len(ws))
            n_notes, n_words = len(notes), max(1, len(all_words))
            word_spans: List[Tuple[str, float, float, bool]] = []
            prev_ni = -1
            for wi, (w, sp) in enumerate(all_words):
                ni0 = min(n_notes - 1, max(prev_ni + 1, int(wi * n_notes // n_words))) if n_words <= n_notes else min(n_notes - 1, int(wi * n_notes // n_words))
                if n_words <= n_notes:
                    ni0 = min(ni0, max(ni0, n_notes - (n_words - wi)))
                ni1 = min(n_notes, max(ni0 + 1, int((wi + 1) * n_notes // n_words))) if n_words <= n_notes else min(n_notes, ni0 + 1)
                prev_ni = ni0
                s_t = float(notes[ni0]["start_sec"])
                e_t = float(notes[ni1 - 1]["start_sec"]) + float(notes[ni1 - 1]["dur_sec"])
                if word_spans and s_t < word_spans[-1][2]:
                    s_t = word_spans[-1][2]
                word_spans.append((w, s_t, max(s_t + 0.08, e_t), sp))
            pos = 0
            for li, cnt in enumerate(counts):
                seg = word_spans[pos : pos + cnt]
                pos += cnt
                if seg:
                    plain = "".join(f"{x[0]}{' ' if x[3] and xi < len(seg) - 1 else ''}" for xi, x in enumerate(seg)).rstrip()
                    all_line_items.append((seg[0][1], seg[-1][2], plain, seg, p_idx, li))
        else:
            for li, i in enumerate(range(0, len(notes), 8)):
                chunk = notes[i : i + 8]
                seg = [(n["lyric"] or "♪", float(n["start_sec"]), float(n["start_sec"]) + float(n["dur_sec"]), True) for n in chunk]
                plain = " ".join(x[0] for x in seg)
                all_line_items.append((seg[0][1], seg[-1][2], plain, seg, p_idx, li))

    for idx, (t0, t1, plain, seg, p_idx, li) in enumerate(all_line_items):
        is_a = idx % 2 == 0
        style = "RowA" if is_a else "RowB"
        pos_tag = "{\\an1\\pos(140,790)}" if is_a else "{\\an3\\pos(1780,880)}"
        pre = max(0.0, t0 - 1.0)
        if idx >= 2:
            pre = max(pre, all_line_items[idx - 2][1] + 0.08)
        is_last = idx == len(all_line_items) - 1
        post = t1 + (1.25 if is_last else 0.35)
        if idx + 2 < len(all_line_items):
            post = min(post, all_line_items[idx + 2][0] - 0.10)
        if pre < t0 - 0.05:
            dialogues.append(f"Dialogue: 1,{fmt_ass_time(pre)},{fmt_ass_time(t0)},{style},,0,0,0,,{pos_tag}{{\\fad(180,0)\\c&H00FFFFFF&\\alpha&H40&}}{plain}")
        kf_parts: List[str] = []
        prev_e = t0
        for wi, (w, ws, we, sp) in enumerate(seg):
            gap = ws - prev_e
            if wi > 0 and gap >= 0.05:
                kf_parts.append(f"{{\\k{int(round(gap * 100))}}}")
            kf_parts.append(f"{{\\kf{max(8, int(round((we - ws) * 100)))}}}{w}{' ' if sp and wi < len(seg) - 1 else ''}")
            prev_e = max(prev_e, we)
        dialogues.append(f"Dialogue: 1,{fmt_ass_time(t0)},{fmt_ass_time(t1)},{style},,0,0,0,,{pos_tag}{''.join(kf_parts).rstrip()}")
        if post > t1 + 0.05:
            fade_ms = 800 if is_last else 180
            dialogues.append(f"Dialogue: 1,{fmt_ass_time(t1)},{fmt_ass_time(post)},{style},,0,0,0,,{pos_tag}{{\\fad(0,{fade_ms})\\c&H004FD5FF&}}{plain}")
        timed_json.append({
            "type": "line",
            "pass_idx": p_idx,
            "line_idx": li,
            "plain": plain,
            "start": round(t0, 3),
            "end": round(t1, 3),
            "words": [{"w": w, "s": round(ws, 3), "e": round(we, 3), "sp": sp} for w, ws, we, sp in seg],
        })

    if total_duration_sec > 14.0:
        ec_s = max(0.0, total_duration_sec - 5.8)
        ec_e = max(ec_s + 1.5, total_duration_sec - 0.4)
        dialogues.append(
            f"Dialogue: 4,{fmt_ass_time(ec_s)},{fmt_ass_time(ec_e)},TopCTA,,0,0,0,,"
            f"{{\\an5\\pos(960,540)\\fad(800,1200)\\bord4\\shad2\\c&H004FD5FF&\\fs54}}{title}\\N{{\\r\\fs32\\c&H00FFFFFF&\\bord3\\shad1.5}}KONCAUHE.INFO.VN"
        )

    ass_out.write_text(header + "\n".join(dialogues) + "\n", encoding="utf-8")
    return timed_json


def main() -> None:
    ap = argparse.ArgumentParser(description="KONCAUHE PDF-to-Karaoke OMR Pro Studio V12 (Clean Architecture)")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--pages", default="all")
    ap.add_argument("--title", required=True)
    ap.add_argument("--stanzas-json", default="")
    ap.add_argument("--arrangement", default="AUTO_FROM_MUSICXML")
    ap.add_argument("--lyrics-file", default="")
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--min-sec", type=float, default=310.0)
    ap.add_argument("--transpose", type=int, default=0)
    ap.add_argument("--tones", type=str, default="")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sf_path = find_soundfont(out_dir)

    stanzas = json.loads(Path(args.stanzas_json).read_text(encoding="utf-8")) if args.stanzas_json and Path(args.stanzas_json).exists() else []
    lyrics_lines = [ln.strip() for ln in Path(args.lyrics_file).read_text(encoding="utf-8").splitlines() if ln.strip()] if args.lyrics_file and os.path.isfile(args.lyrics_file) else []

    pngs = render_pdf_pages(args.pdf, args.pages, out_dir)
    mxl_files = run_audiveris_omr(pngs, out_dir)
    score_data = extract_score_timeline(mxl_files, bpm_override=args.bpm)

    tone_specs = parse_tones_spec(args.tones, default_transpose=args.transpose)
    tone_versions = []
    primary_total = 0.0
    primary_passes: List[dict] = []
    primary_ens: Optional[EnsembleProfile] = None

    for idx, (tone_tag, semi) in enumerate(tone_specs):
        t_score = transpose_score_data(score_data, semi)
        t_dir = out_dir if idx == 0 else (out_dir / f"tone_{tone_tag.lower()}")
        t_dir.mkdir(parents=True, exist_ok=True)
        t_total, t_passes, t_stems, t_ens = arrange_pro_stems(t_score, t_dir, min_seconds=args.min_sec, title=args.title)
        t_m4a = out_dir / ("karaoke_master_48k.m4a" if idx == 0 else f"karaoke_master_48k_{tone_tag.lower()}.m4a")
        render_and_master_stems(sf_path, t_stems, t_m4a, total_duration_sec=t_total, use_gong=t_ens.use_gong)
        if idx == 0:
            primary_total, primary_passes, primary_ens = t_total, t_passes, t_ens
        tone_versions.append({
            "tag": tone_tag,
            "semitones": semi,
            "key": t_score["key"],
            "key_segments": t_score.get("key_segments", []),
            "audio_m4a": str(t_m4a),
        })

    ass_path = out_dir / "karaoke_synced.ass"
    timed_json = build_exact_karaoke_ass(args.title, score_data["bpm"], primary_passes, lyrics_lines, ass_path, total_duration_sec=primary_total, stanzas=stanzas)

    assert primary_ens is not None
    manifest = {
        "engine": "kch_pdf_to_karaoke_omr_pro_v12_clean",
        "title": args.title,
        "omr_musicxml_verified": True,
        "musicxml_files": mxl_files,
        "soundfont": sf_path,
        "key": score_data["key"],
        "key_segments": score_data["key_segments"],
        "time_signature": score_data["time_signature"],
        "bpm": score_data["bpm"],
        "total_duration_sec": primary_total,
        "ensemble_id": primary_ens.ensemble_id,
        "ensemble_name": primary_ens.ensemble_name,
        "use_gong": primary_ens.use_gong,
        "outro_style": primary_ens.outro_style,
        "outro_description": primary_ens.outro_description,
        "instruments_used": primary_ens.instruments_used,
        "tone_versions": tone_versions,
        "karaoke_synced_ass": str(ass_path),
        "karaoke_lyrics_timed": timed_json,
    }
    manifest_txt = json.dumps(manifest, ensure_ascii=False, indent=2)
    (out_dir / "KARAOKE_TIMING_MANIFEST.json").write_text(manifest_txt, encoding="utf-8")
    (out_dir / "karaoke_omr_manifest.json").write_text(manifest_txt, encoding="utf-8")
    print(f"[DONE] {args.title} | {primary_ens.ensemble_id} | use_gong={primary_ens.use_gong} | {primary_total:.2f}s")


if __name__ == "__main__":
    main()
