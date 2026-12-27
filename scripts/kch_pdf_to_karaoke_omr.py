#!/usr/bin/env python3
"""
KONCAUHE PDF-to-Karaoke OMR Pro Studio Engine v2.0
PDF -> 300 DPI PNG -> Audiveris OMR (MusicXML .mxl)
-> music21 exact melody, key, meter & voice-led harmony
-> Multi-Stem Humanized Live Band + Central Highlands Instruments
-> Separate Stem Rendering (MuseScore_General SF3 / SF2) + True Bronze Gong WAV
-> FFmpeg Studio Multi-Bus EQ / Reverb / Compression / -14 LUFS Mastering
-> Broadcast-Grade Note-Synced ASS Karaoke (\kf + beat countdown + TopCTA)
"""
import argparse
import glob
import json
import math
import os
import random
import re
import shutil
import subprocess
from pathlib import Path

import mido
import numpy as np
from mido import Message, MetaMessage, MidiFile, MidiTrack
from music21 import chord as m21_chord
from music21 import converter, key as m21_key, meter, note as m21_note, tempo as m21_tempo
from scipy.io import wavfile

SOUNDFONT_CANDIDATES = [
    "/usr/share/sounds/sf3/MuseScore_General.sf3",
    "/usr/share/sounds/sf3/MuseScore_General_Lite.sf3",
    "/usr/share/sounds/sf2/GeneralUser_GS.sf2",
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
]


def run_cmd(cmd, check=True):
    print("[CMD]", " ".join(str(x) for x in cmd))
    return subprocess.run(cmd, check=check)


def find_soundfont(test_dir: Path) -> str:
    tiny_mid = test_dir / "_sf_probe.mid"
    tiny_wav = test_dir / "_sf_probe.wav"
    m = MidiFile(ticks_per_beat=480)
    tr = MidiTrack()
    tr.append(Message("note_on", channel=0, note=60, velocity=64, time=0))
    tr.append(Message("note_off", channel=0, note=60, velocity=0, time=120))
    m.tracks.append(tr)
    m.save(str(tiny_mid))

    repo_root = Path(__file__).resolve().parent.parent
    custom_dirs = [
        repo_root / "soundfonts",
        repo_root / "assets" / "soundfonts",
        Path("/usr/local/share/soundfonts"),
    ]
    candidates = []
    for cdir in custom_dirs:
        if cdir.is_dir():
            for pat in ("*.sf3", "*.sf2"):
                for fp in sorted(cdir.glob(pat)):
                    if str(fp) not in candidates:
                        candidates.append(str(fp))
    for p in SOUNDFONT_CANDIDATES:
        if os.path.isfile(p) and p not in candidates:
            candidates.append(p)
    for extra in sorted(glob.glob("/usr/share/sounds/sf3/*.sf3") + glob.glob("/usr/share/sounds/sf2/*.sf2")):
        if extra not in candidates:
            candidates.append(extra)

    chosen = None
    for sf in candidates:
        res = subprocess.run(
            ["fluidsynth", "-ni", "-F", str(tiny_wav), "-r", "48000", sf, str(tiny_mid)],
            capture_output=True, text=True
        )
        if res.returncode == 0 and tiny_wav.exists() and tiny_wav.stat().st_size > 1000:
            chosen = sf
            break
    for f in (tiny_mid, tiny_wav):
        if f.exists():
            f.unlink()
    if not chosen:
        raise FileNotFoundError("Khong tim thay SoundFont (.sf3/.sf2) tuong thich FluidSynth.")
    print("[SF_SELECTED]", chosen)
    return chosen


def render_pdf_pages(pdf_path: str, page_spec: str, out_dir: Path):
    img_dir = out_dir / "01_pages_300dpi"
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in img_dir.glob("page-*.png"):
        old.unlink()
    prefix = str(img_dir / "page")
    spec = str(page_spec or "all").strip().lower()
    if spec in ("all", "*", ""):
        run_cmd(["pdftoppm", "-png", "-r", "300", pdf_path, prefix])
    else:
        m = re.match(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$", spec)
        if not m:
            raise ValueError(f"Dinh dang trang khong hop le: {page_spec}")
        first_p = int(m.group(1))
        last_p = int(m.group(2) or first_p)
        run_cmd(["pdftoppm", "-png", "-r", "300", "-f", str(first_p), "-l", str(last_p), pdf_path, prefix])
    pngs = sorted(img_dir.glob("page-*.png"))
    if not pngs:
        raise RuntimeError("pdftoppm khong xuat duoc anh PNG nao tu PDF.")
    return pngs


def run_audiveris_omr(pngs, out_dir: Path):
    audiveris_bin = shutil.which("audiveris") or shutil.which("Audiveris") or "/usr/local/bin/audiveris"
    if not os.path.isfile(audiveris_bin):
        raise FileNotFoundError("Chua tim thay lenh audiveris tren may.")
    omr_dir = out_dir / "02_omr_musicxml"
    if omr_dir.exists():
        shutil.rmtree(omr_dir)
    omr_dir.mkdir(parents=True, exist_ok=True)
    cmd = [audiveris_bin, "-batch", "-export", "-output", str(omr_dir)] + [str(p) for p in pngs]
    run_cmd(cmd, check=False)
    mxl_files = sorted(
        list(omr_dir.rglob("*.mxl")) + list(omr_dir.rglob("*.musicxml")) + list(omr_dir.rglob("*.xml"))
    )
    mxl_files = [f for f in mxl_files if f.name.lower() != "container.xml" and not f.name.startswith(".")]
    if not mxl_files:
        raise RuntimeError("Audiveris khong xuat duoc tep MusicXML (.mxl/.xml).")
    return mxl_files


def extract_score_timeline(mxl_files, bpm_override=None):
    all_notes = []
    detected_key = "C Major"
    detected_ts = "2/4"
    detected_bpm = bpm_override or 76.0
    beats_per_bar = 2.0
    running_beat_offset = 0.0
    key_obj = m21_key.Key("C")
    raw_key_changes = []

    for idx, mxl in enumerate(mxl_files):
        score = converter.parse(str(mxl))
        if idx == 0:
            try:
                k = score.analyze("key")
                if k:
                    key_obj = k
                    detected_key = f"{k.tonic.name} {'Major' if k.mode == 'major' else 'Minor'}"
            except Exception:
                pass
            ts_list = list(score.recurse().getElementsByClass(meter.TimeSignature))
            if ts_list:
                detected_ts = ts_list[0].ratioString
                beats_per_bar = float(ts_list[0].barDuration.quarterLength)
            if not bpm_override:
                mm_list = list(score.recurse().getElementsByClass(m21_tempo.MetronomeMark))
                if mm_list and mm_list[0].number:
                    detected_bpm = float(mm_list[0].number)

        if score.parts:
            best_part = score.parts[0]
            best_lyric_cnt = -1
            for p_cand in score.parts:
                l_cnt = sum(1 for n_el in p_cand.flatten().notes if getattr(n_el, "lyric", None) and str(n_el.lyric).strip())
                if l_cnt > best_lyric_cnt:
                    best_lyric_cnt = l_cnt
                    best_part = p_cand
            part = best_part if best_lyric_cnt > 0 else score.parts[0]
        else:
            part = score
        flat_part = part.flatten()
        for ks in flat_part.getElementsByClass((m21_key.Key, m21_key.KeySignature)):
            try:
                k_local = ks if isinstance(ks, m21_key.Key) else ks.asKey(mode=key_obj.mode)
                raw_key_changes.append((round(running_beat_offset + float(ks.offset), 4), k_local))
            except Exception:
                pass
        page_end_beat = 0.0
        part_notes = []
        for el in flat_part.notes:
            start_b = float(el.offset)
            dur_b = max(0.25, float(el.quarterLength))
            page_end_beat = max(page_end_beat, start_b + dur_b)
            if isinstance(el, m21_note.Note):
                pitch_midi = int(el.pitch.midi)
            elif isinstance(el, m21_chord.Chord):
                pitch_midi = int(max(p.midi for p in el.pitches))
            else:
                continue
            lyric_txt = (el.lyric or "").strip() if hasattr(el, "lyric") else ""
            abs_start = round(running_beat_offset + start_b, 4)
            tie_obj = getattr(el, "tie", None)
            if tie_obj and getattr(tie_obj, "type", None) in ("continue", "stop") and part_notes:
                merged = False
                for prev in reversed(part_notes):
                    if prev["midi"] == pitch_midi:
                        prev["dur_beat"] = round(prev["dur_beat"] + dur_b, 4)
                        if not prev["lyric"] and lyric_txt:
                            prev["lyric"] = lyric_txt
                        merged = True
                        break
                if merged:
                    continue
            part_notes.append({
                "start_beat": abs_start,
                "dur_beat": round(dur_b, 4),
                "midi": pitch_midi,
                "lyric": lyric_txt,
            })
        part_notes.sort(key=lambda n: (n["start_beat"], -n["midi"]))
        mono_notes = []
        for n in part_notes:
            if mono_notes and abs(n["start_beat"] - mono_notes[-1]["start_beat"]) <= 0.02:
                if n["midi"] > mono_notes[-1]["midi"]:
                    if not n["lyric"] and mono_notes[-1]["lyric"]:
                        n["lyric"] = mono_notes[-1]["lyric"]
                    mono_notes[-1] = n
                elif not mono_notes[-1]["lyric"] and n["lyric"]:
                    mono_notes[-1]["lyric"] = n["lyric"]
            else:
                mono_notes.append(n)
        all_notes.extend(mono_notes)
        
        running_beat_offset += math.ceil(page_end_beat / beats_per_bar) * beats_per_bar

    if not all_notes:
        raise RuntimeError("Khong trich xuat duoc not nhac nao tu MusicXML.")

    total_beats = max(n["start_beat"] + n["dur_beat"] for n in all_notes)
    total_bars = max(1, int(math.ceil(total_beats / beats_per_bar)))

    raw_key_changes.sort(key=lambda x: x[0])
    key_segments = []
    for k_beat, k_cand in raw_key_changes:
        k_bar = max(0, int(round(k_beat / beats_per_bar)))
        k_label = f"{k_cand.tonic.name} {'Major' if k_cand.mode == 'major' else 'Minor'}"
        if not key_segments or key_segments[-1]["key"] != k_label:
            if key_segments and key_segments[-1]["start_bar"] == k_bar:
                key_segments[-1] = {"start_bar": k_bar, "key": k_label, "_obj": k_cand}
            else:
                key_segments.append({"start_bar": k_bar, "key": k_label, "_obj": k_cand})
    if not key_segments:
        key_segments = [{"start_bar": 0, "key": detected_key, "_obj": key_obj}]
    elif key_segments[0]["start_bar"] > 0:
        key_segments.insert(0, {"start_bar": 0, "key": detected_key, "_obj": key_obj})

    def _key_for_bar(b_idx):
        cur = key_segments[0]
        for seg in key_segments:
            if seg["start_bar"] <= b_idx:
                cur = seg
            else:
                break
        return cur["_obj"], cur["key"]

    tonic_pc = key_obj.tonic.pitchClass
    if key_obj.mode == "major":
        triads = [(0, [0, 4, 7]), (2, [2, 5, 9]), (4, [4, 7, 11]), (5, [5, 9, 0]), (7, [7, 11, 2]), (9, [9, 0, 4])]
    else:
        triads = [(0, [0, 3, 7]), (3, [3, 7, 10]), (5, [5, 8, 0]), (7, [7, 11, 2]), (8, [8, 0, 3]), (10, [10, 2, 5])]

    bar_chords = []
    prev_center = 54
    for b in range(total_bars):
        b_start = b * beats_per_bar
        b_end = (b + 1) * beats_per_bar
        k_cur, k_cur_label = _key_for_bar(b)
        tonic_pc = k_cur.tonic.pitchClass
        if k_cur.mode == "major":
            triads = [(0, [0, 4, 7]), (2, [2, 5, 9]), (4, [4, 7, 11]), (5, [5, 9, 0]), (7, [7, 11, 2]), (9, [9, 0, 4])]
        else:
            triads = [(0, [0, 3, 7]), (3, [3, 7, 10]), (5, [5, 8, 0]), (7, [7, 11, 2]), (8, [8, 0, 3]), (10, [10, 2, 5])]
        pcs = [(n["midi"] - tonic_pc) % 12 for n in all_notes if b_start <= n["start_beat"] < b_end]
        best_root, best_ints, best_score = triads[0][0], triads[0][1], -1
        for r_off, ints in triads:
            sc = sum(2 if pc in ints else 0 for pc in pcs)
            if r_off in (0, 5, 7):
                sc += 0.4
            if sc > best_score:
                best_root, best_ints, best_score = r_off, ints, sc
        root_midi = 48 + ((tonic_pc + best_root) % 12)
        raw_voiced = []
        for iv in best_ints:
            pc = (tonic_pc + iv) % 12
            cand = [pc + 12 * o for o in (3, 4, 5) if 48 <= pc + 12 * o <= 67]
            best_p = min(cand, key=lambda x: abs(x - prev_center)) if cand else (52 + pc)
            raw_voiced.append(best_p)
        voiced = sorted(set(raw_voiced))
        if voiced:
            prev_center = sum(voiced) / len(voiced)
        bar_chords.append({"bar": b, "root": root_midi, "notes": voiced, "key": k_cur_label})

    return {
        "key": detected_key,
        "time_signature": detected_ts,
        "bpm": detected_bpm,
        "beats_per_bar": beats_per_bar,
        "total_bars": total_bars,
        "notes": all_notes,
        "key_segments": [{"start_bar": s["start_bar"], "key": s["key"]} for s in key_segments],
        "bar_chords": bar_chords,
    }


def _shift_key_name(key_str: str, semitones: int) -> str:
    if not key_str or semitones == 0:
        return key_str
    parts = key_str.strip().split()
    tonic = parts[0]
    mode = parts[1].lower() if len(parts) > 1 else "major"
    try:
        k = m21_key.Key(tonic, mode).transpose(semitones)
        return f"{k.tonic.name} {'Major' if k.mode == 'major' else 'Minor'}"
    except Exception:
        return key_str


def transpose_score_data(score_data, semitones: int):
    st = int(semitones or 0)
    if st == 0:
        return score_data
    new_notes = [dict(n, midi=max(24, min(108, int(n["midi"]) + st))) for n in score_data.get("notes", [])]
    new_bar_chords = []
    for bc in score_data.get("bar_chords", []):
        nc = dict(bc)
        if "root" in nc:
            nc["root"] = max(24, min(96, int(nc["root"]) + st))
        if "notes" in nc:
            nc["notes"] = [max(24, min(96, int(p) + st)) for p in nc["notes"]]
        if "key" in nc:
            nc["key"] = _shift_key_name(nc["key"], st)
        new_bar_chords.append(nc)
    new_key_segments = [
        {"start_bar": seg["start_bar"], "key": _shift_key_name(seg["key"], st)}
        for seg in score_data.get("key_segments", [])
    ]
    out = dict(score_data)
    out["key"] = _shift_key_name(score_data.get("key", "C Major"), st)
    out["key_segments"] = new_key_segments
    out["notes"] = new_notes
    out["bar_chords"] = new_bar_chords
    return out


def parse_tones_spec(tones_str: str, default_transpose: int = 0):
    alias_map = {"GOC": 0, "ORIGINAL": 0, "ORIG": 0, "NAM": -2, "MALE": -2, "NU": 2, "FEMALE": 2, "TRAM": -3, "LOW": -3, "CAO": 3, "HIGH": 3}
    raw = (tones_str or "").strip()
    if not raw:
        st = int(default_transpose or 0)
        tag = "GOC" if st == 0 else f"{'PLUS' if st > 0 else 'MINUS'}{abs(st)}"
        return [(tag, st)]
    result = []
    seen = set()
    for tok in raw.split(","):
        t = tok.strip()
        if not t:
            continue
        tu = t.upper()
        if tu in alias_map:
            st = alias_map[tu]
            tag = tu
        else:
            st = int(t)
            tag = "GOC" if st == 0 else f"{'PLUS' if st > 0 else 'MINUS'}{abs(st)}"
        if (tag, st) not in seen:
            seen.add((tag, st))
            result.append((tag, st))
    return result or [("GOC", 0)]


def add_timed_events(track: MidiTrack, events, tpq: int):
    events.sort(key=lambda x: (x[0], 0 if x[1].type == "note_off" else (1 if x[1].type == "control_change" else 2)))
    last_tick = 0
    for beat, msg in events:
        tick = max(0, int(round(beat * tpq)))
        msg.time = max(0, tick - last_tick)
        track.append(msg)
        last_tick = tick


def save_stem_midi(path: Path, bpm: float, ts_str: str, tpq: int, channel_specs, events_by_ch, tempo_events=None):
    mid = MidiFile(ticks_per_beat=tpq)
    meta_tr = MidiTrack()
    num, den = (int(x) for x in ts_str.split("/"))
    meta_tr.append(MetaMessage("time_signature", numerator=num, denominator=den, time=0))
    t_ev = sorted(tempo_events or [(0.0, bpm)], key=lambda x: x[0])
    if not t_ev or t_ev[0][0] > 0.0:
        t_ev.insert(0, (0.0, bpm))
    last_tick = 0
    for b_pos, b_bpm in t_ev:
        tick = max(0, int(round(b_pos * tpq)))
        meta_tr.append(MetaMessage("set_tempo", tempo=mido.bpm2tempo(max(36.0, float(b_bpm))), time=max(0, tick - last_tick)))
        last_tick = tick
    mid.tracks.append(meta_tr)


def beat_to_sec_with_tempo(beat: float, tempo_events) -> float:
    t_ev = sorted(tempo_events or [(0.0, 80.0)], key=lambda x: x[0])
    sec, cur_b, cur_bpm = 0.0, 0.0, float(t_ev[0][1])
    for ev_b, ev_bpm in t_ev:
        if ev_b <= cur_b:
            cur_bpm = float(ev_bpm)
            continue
        if beat <= ev_b:
            return sec + (beat - cur_b) * (60.0 / cur_bpm)
        sec += (ev_b - cur_b) * (60.0 / cur_bpm)
        cur_b, cur_bpm = ev_b, float(ev_bpm)
    return sec + max(0.0, beat - cur_b) * (60.0 / cur_bpm)

    for ch, prog, pan, rev, cho, vol, name in channel_specs:
        tr = MidiTrack()
        tr.append(MetaMessage("track_name", name=name, time=0))
        if ch != 9:
            tr.append(Message("program_change", channel=ch, program=prog, time=0))
        tr.append(Message("control_change", channel=ch, control=7, value=vol, time=0))
        tr.append(Message("control_change", channel=ch, control=10, value=pan, time=0))
        tr.append(Message("control_change", channel=ch, control=91, value=rev, time=0))
        tr.append(Message("control_change", channel=ch, control=93, value=cho, time=0))
        add_timed_events(tr, events_by_ch[ch], tpq)
        mid.tracks.append(tr)

    mid.save(str(path))


def synthesize_bronze_gong_stem(gong_hits, total_sec: float, wav_out: Path, sr: int = 48000):
    n_samples = int(math.ceil((total_sec + 3.0) * sr))
    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)
    for hit_sec, midi_root, amp in gong_hits:
        freq = 440.0 * (2.0 ** ((midi_root - 12 - 69) / 12.0))
        dur = 5.5
        t = np.linspace(0.0, dur, int(dur * sr), endpoint=False)
        env = (1.0 - np.exp(-t / 0.018)) * np.exp(-t / 1.85)
        partials = [
            (1.00, 1.00, 1.85),
            (1.98, 0.42, 1.40),
            (2.41, 0.24, 1.05),
            (3.03, 0.16, 0.85),
            (3.87, 0.10, 0.60),
            (5.12, 0.06, 0.45),
        ]
        sig = np.zeros_like(t)
        for ratio, gain, decay in partials:
            p_env = (1.0 - np.exp(-t / 0.015)) * np.exp(-t / decay)
            wobble = 1.0 + 0.0025 * np.sin(2.0 * math.pi * 2.2 * t)
            sig += gain * p_env * np.sin(2.0 * math.pi * freq * ratio * wobble * t)
        sig *= env * amp
        idx0 = int(hit_sec * sr)
        idx1 = min(n_samples, idx0 + len(sig))
        if idx1 > idx0:
            seg = sig[:idx1 - idx0]
            left[idx0:idx1] += seg * 0.92
            delay = min(int(0.014 * sr), len(seg))
            right[idx0:idx1] += np.roll(seg, delay) * 0.88
    if gong_hits:
        peak = max(1e-6, float(np.max(np.abs(np.stack([left, right])))))
        if peak > 0.9:
            left *= 0.85 / peak
            right *= 0.85 / peak
    stereo = np.stack([left, right], axis=1)
    wavfile.write(str(wav_out), sr, (stereo * 32767.0).astype(np.int16))


def select_tay_nguyen_ensemble(score_data, title: str = ""):
    key_str = str(score_data.get("key", "")).strip()
    ts_str = str(score_data.get("time_signature", "4/4")).strip()
    bpm = float(score_data.get("bpm", 80.0))
    total_bars = max(1, int(score_data.get("total_bars", 1)))
    notes = score_data.get("notes", []) or []

    is_minor = "minor" in key_str.lower() or (len(key_str) > 0 and key_str.endswith("m") and not key_str.lower().endswith("dim"))
    pitches = [int(n["midi"]) for n in notes if "midi" in n]
    pitch_range = (max(pitches) - min(pitches)) if len(pitches) >= 2 else 0
    note_density = round(len(notes) / float(total_bars), 2)

    analysis_features = {
        "key": key_str,
        "is_minor": is_minor,
        "time_signature": ts_str,
        "bpm": bpm,
        "total_bars": total_bars,
        "note_count": len(notes),
        "pitch_range": pitch_range,
        "note_density": note_density,
        "title": title,
    }

    if ts_str in ("3/4", "6/8"):
        ensemble_id = "TAY_NGUYEN_DU_DUONG_3_4"
        ensemble_name = "Tay Nguyen Du Duong 3/4"
        rhythm_specs = [
            (2, 32,  64, 18,  8,  92, "Acoustic Upright Bass"),
            (4, 116, 54, 42,  0,  96, "Trong Hogor Taiko"),
            (7, 117, 74, 38,  0,  80, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 28, 0,  66, "Go Tre Woodblock"),
            (9, 0,   64, 24,  0,  50, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 46,  36, 58, 16, 106, "Dan Goong 46"),
            (0, 107, 88, 56, 14,  88, "Dan Goong 107"),
            (11, 108, 48, 58, 18, 92, "Dan Da 108"),
            (1, 24,  76, 48, 16,  86, "Guitar Nylon 24"),
            (3, 48,  42, 76, 28,  60, "Strings 48"),
        ]
        lead_specs = [
            (6, 79,  68, 74, 20, 102, "Sao Bau 79"),
            (8, 73,  56, 70, 18,  88, "Sao Truc 73"),
        ]
    elif is_minor and bpm <= 78:
        ensemble_id = "TAY_NGUYEN_TRANG_NGHIEM"
        ensemble_name = "Tay Nguyen Trang Nghiem"
        rhythm_specs = [
            (2, 32,  64, 20,  8,  90, "Acoustic Upright Bass"),
            (4, 116, 54, 46,  0,  94, "Trong Hogor Taiko"),
            (7, 117, 74, 40,  0,  78, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 30, 0,  62, "Go Tre Woodblock"),
            (9, 0,   64, 26,  0,  46, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 12,  34, 58, 16, 104, "T'rung Tram 12"),
            (0, 46,  90, 56, 14,  92, "Dan Goong 46"),
            (11, 108, 48, 62, 18, 102, "Dan Da 108"),
            (1, 110, 76, 54, 16,  82, "Dan K'ni 110"),
            (3, 49,  42, 80, 30,  64, "Slow Strings 49"),
        ]
        lead_specs = [
            (6, 75,  68, 76, 20, 104, "Sao Dinh Nam 75"),
            (8, 110, 56, 72, 18,  84, "Dan K'ni 110 Lead"),
        ]
    elif pitch_range >= 14 or note_density >= 6.5:
        ensemble_id = "TAY_NGUYEN_HUNG_TRANG_DAI_NGAN"
        ensemble_name = "Tay Nguyen Hung Trang Dai Ngan"
        rhythm_specs = [
            (2, 32,  64, 18,  8,  98, "Acoustic Upright Bass"),
            (4, 116, 52, 42,  0, 116, "Trong Hogor Doi 116"),
            (7, 117, 76, 38,  0, 100, "Trong Hogor Doi 117"),
            (10, 115, 86, 28, 0,  78, "Go Tre Woodblock"),
            (9, 0,   64, 24,  0,  58, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 12,  32, 54, 16, 112, "T'rung Doi 12"),
            (0, 13,  92, 50, 14,  92, "T'rung Doi 13"),
            (11, 108, 48, 58, 18, 100, "Dan Da 108"),
            (1, 60,  76, 52, 16,  86, "French Horn Diu 60"),
            (3, 48,  42, 74, 28,  68, "Strings 48"),
        ]
        lead_specs = [
            (6, 75,  68, 72, 20, 106, "Sao Dinh Nam 75"),
            (8, 77,  56, 70, 18,  90, "Sao Dai Ngan 77"),
        ]
    elif (not is_minor) and bpm >= 84:
        ensemble_id = "TAY_NGUYEN_LE_HOI_HANH_KHUC"
        ensemble_name = "Tay Nguyen Le Hoi Hanh Khuc"
        rhythm_specs = [
            (2, 32,  64, 18,  8,  98, "Acoustic Upright Bass"),
            (4, 116, 54, 38,  0, 116, "Trong Hogor 116"),
            (7, 117, 74, 34,  0,  98, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 26, 0,  86, "Go Tre 115"),
            (9, 0,   64, 22,  0,  62, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 12,  34, 52, 16, 114, "T'rung Chinh 12"),
            (0, 13,  90, 48, 12,  90, "T'rung Cao 13"),
            (11, 108, 48, 56, 18, 98, "K'rong Put 108"),
            (1, 24,  76, 46, 16,  82, "Guitar 24"),
            (3, 49,  42, 72, 26,  52, "Soft Ambient Pad"),
        ]
        lead_specs = [
            (6, 75,  68, 70, 20, 106, "Sao Dinh Nam 75"),
            (8, 73,  56, 68, 18,  88, "Sao Truc 73"),
        ]
    elif is_minor and bpm > 78:
        ensemble_id = "TAY_NGUYEN_MOC_ACOUSTIC"
        ensemble_name = "Tay Nguyen Moc Acoustic"
        rhythm_specs = [
            (2, 32,  64, 18,  8,  94, "Acoustic Upright Bass"),
            (4, 116, 54, 38,  0, 104, "Trong Hogor Taiko"),
            (7, 117, 74, 34,  0,  88, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 26, 0,  76, "Go Tre Woodblock"),
            (9, 0,   64, 24,  0,  56, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 12,  34, 52, 14, 106, "T'rung Moc 12"),
            (0, 107, 90, 52, 14,  94, "Dan Goong Moc 107"),
            (11, 108, 48, 56, 16, 94, "Dan Da 108"),
            (1, 25,  76, 44, 12,  88, "Guitar Day Thep 25"),
            (3, 49,  42, 70, 24,  48, "Soft Ambient Pad"),
        ]
        lead_specs = [
            (6, 73,  68, 68, 18, 104, "Sao Truc 73"),
            (8, 72,  56, 66, 18,  88, "Sao Dinh Tut 72"),
        ]
    else:
        ensemble_id = "TAY_NGUYEN_THANH_CA_HOP_XUONG"
        ensemble_name = "Tay Nguyen Thanh Ca Hop Xuong"
        rhythm_specs = [
            (2, 32,  64, 18,  8,  92, "Acoustic Upright Bass"),
            (4, 116, 54, 42,  0, 100, "Trong Hogor Taiko"),
            (7, 117, 74, 38,  0,  84, "Trong Tay Nguyen Tom"),
            (10, 115, 86, 28, 0,  68, "Go Tre Woodblock"),
            (9, 0,   64, 24,  0,  50, "Soft Shaker Only"),
        ]
        harmony_specs = [
            (5, 12,  34, 54, 16, 104, "T'rung 12"),
            (0, 0,   88, 50, 12,  86, "Piano 0"),
            (11, 108, 48, 58, 18, 96, "Dan Da 108"),
            (1, 24,  76, 46, 16,  80, "Guitar 24"),
            (3, 52,  42, 78, 30,  68, "Choir Aahs 52"),
        ]
        lead_specs = [
            (6, 73,  68, 72, 20, 102, "Sao Truc 73"),
            (8, 75,  56, 70, 18,  88, "Sao Dinh Nam 75"),
        ]

    gong_policy = {
        "TAY_NGUYEN_DU_DUONG_3_4": {"use_gong": False, "outro_style": "sao_bau_goong_arp_fade"},
        "TAY_NGUYEN_TRANG_NGHIEM": {"use_gong": False, "outro_style": "dinh_nam_kni_meditative"},
        "TAY_NGUYEN_MOC_ACOUSTIC": {"use_gong": False, "outro_style": "sao_truc_trung_acoustic"},
        "TAY_NGUYEN_THANH_CA_HOP_XUONG": {"use_gong": False, "outro_style": "sao_choir_plagal_cadence"},
        "TAY_NGUYEN_HUNG_TRANG_DAI_NGAN": {"use_gong": True, "outro_style": "dai_ngan_bronze_gong_cadence"},
        "TAY_NGUYEN_LE_HOI_HANH_KHUC": {"use_gong": True, "outro_style": "le_hoi_gong_trung_cadence"},
    }
    pol = gong_policy.get(ensemble_id, {"use_gong": False, "outro_style": "sao_truc_trung_acoustic"})
    all_specs = rhythm_specs + harmony_specs + lead_specs
    return {
        "ensemble_id": ensemble_id,
        "ensemble_name": ensemble_name,
        "use_gong": bool(pol["use_gong"]),
        "outro_style": pol["outro_style"],
        "analysis_features": analysis_features,
        "rhythm_specs": rhythm_specs,
        "harmony_specs": harmony_specs,
        "lead_specs": lead_specs,
        "instruments_used": [f"{name} (GM {gm})" for _, gm, _, _, _, _, name in all_specs],
    }


def build_pro_stems(score_data, out_dir: Path, min_seconds: float = 0.0, force_passes: int = 0, arrangement: str = "AUTO_FROM_MUSICXML", title: str = ""):
    rng = random.Random(20261225)
    tpq = 480
    bpm = score_data["bpm"]
    bpb = score_data["beats_per_bar"]
    sec_per_beat = 60.0 / bpm
    pass_bars = score_data["total_bars"]
    pass_beats = pass_bars * bpb

    intro_bars = 8
    interlude_bars = 8
    outro_bars = 6

    if force_passes and force_passes > 0:
        passes = int(force_passes)
    else:
        passes = 1
        while True:
            total_b = (intro_bars + passes * pass_bars + max(0, passes - 1) * interlude_bars + outro_bars) * bpb
            if min_seconds <= 0 or (total_b * sec_per_beat) >= min_seconds or passes >= 4:
                break
            passes += 1

    ensemble_info = select_tay_nguyen_ensemble(score_data, title=title)
    rhythm_specs = ensemble_info["rhythm_specs"]
    harmony_specs = ensemble_info["harmony_specs"]
    lead_specs = ensemble_info["lead_specs"]
    use_gong = bool(ensemble_info.get("use_gong", False))

    all_specs = rhythm_specs + harmony_specs + lead_specs
    ev = {ch: [] for ch, *_ in all_specs}
    gong_hits = []

    total_vocal_end_bar = intro_bars + passes * pass_bars + max(0, passes - 1) * interlude_bars
    rit_start_bar = max(intro_bars, total_vocal_end_bar - 2)
    tempo_events = [(0.0, bpm)]
    rit_span_beats = (2 + 4) * bpb
    for si in range(1, 9):
        frac = si / 8.0
        tempo_events.append((rit_start_bar * bpb + frac * rit_span_beats, round(bpm * (1.0 - 0.18 * (frac ** 1.25)), 2)))
    tempo_events.append(((total_vocal_end_bar + 4) * bpb, round(bpm * 0.78, 2)))

    def _b2s(b_val: float) -> float:
        return beat_to_sec_with_tempo(b_val, tempo_events)

    def h_time(b, jitter=0.014):
        return max(0.0, b + rng.uniform(-jitter, jitter))

    def push_note(ch, pitch, vel, start_b, dur_b, jitter=0.012):
        p = max(24, min(108, int(pitch)))
        v = max(12, min(122, int(vel + rng.randint(-4, 4))))
        st = h_time(start_b, jitter)
        ev[ch].append((st, Message("note_on", channel=ch, note=p, velocity=v, time=0)))
        ev[ch].append((st + max(0.08, dur_b), Message("note_off", channel=ch, note=p, velocity=0, time=0)))

    def push_cc(ch, ctrl, val, beat):
        ev[ch].append((max(0.0, beat), Message("control_change", channel=ch, control=ctrl, value=max(0, min(127, int(val))), time=0)))

    def fill_bar(abs_bar: int, ci, section: str, is_fill: bool = False, is_start: bool = False):
        b0 = abs_bar * bpb
        root = ci["root"]
        c_notes = ci["notes"]
        is_chorus = section in ("chorus", "interlude")
        energy = {"intro": 0.78, "verse": 0.84, "chorus": 1.0, "interlude": 0.94, "outro": 0.66}.get(section, 0.86)
        arp = c_notes + [c_notes[0] + 12]
        steps = max(2, int(bpb * 2))

        # 1. Dan T'rung Chinh (Marimba ch 5) - choi lien tuc suot bai mang am sac tre nua Tay Nguyen
        for s in range(steps):
            accent = 1.08 if s == 0 else (0.94 if s % 2 == 0 else 0.82)
            push_note(5, arp[s % len(arp)] + 12, int(76 * energy * accent), b0 + s * 0.5, 0.36, 0.011)

        # 2. Dan T'rung Cao (Xylophone ch 0) - diem sang gion o diep khuc / giang tau / phach dao
        if is_chorus or section == "intro" or abs_bar % 2 == 0:
            for s in (0, 2, 3):
                if s < steps:
                    push_note(0, c_notes[s % len(c_notes)] + 24, int(58 * energy), b0 + s * 0.5, 0.24, 0.010)

        # 3. Dan Da / Krong Put (Kalimba ch 11) - tieng da vang trong treo, gan nhip 2/4
        push_note(11, root + 12, int(74 * energy), b0, 0.55, 0.008)
        if bpb >= 2:
            push_note(11, c_notes[-1] + 12, int(64 * energy), b0 + bpb * 0.5, 0.45, 0.010)
        if is_chorus and steps >= 4:
            push_note(11, c_notes[1 % len(c_notes)] + 24, int(58 * energy), b0 + 1.5, 0.32, 0.010)

        # 4. Nylon Acoustic Guitar (ch 1) - dem moc nhe giu hoa am chuan ban nhac goc
        for s in range(steps):
            if s in (0, 2) or (is_chorus and s in (1, 3)):
                push_note(1, c_notes[s % len(c_notes)] + 12, int(48 * energy), b0 + s * 0.5, 0.44, 0.010)

        # 5. Acoustic Upright Bass (ch 2) - tram moc am ap (khong dung bass dien)
        if section != "intro" or abs_bar >= 4:
            push_note(2, root - 12, int(80 * energy), b0, bpb * 0.58, 0.006)
            if bpb >= 2:
                push_note(2, root - 5, int(68 * energy), b0 + bpb * 0.5, bpb * 0.38, 0.008)

        # 6. Soft Ambient Pad (ch 3) - cuc nhe o diep khuc/outro cho chieu sau Thanh Ca
        if section in ("chorus", "outro"):
            push_cc(3, 11, int(72 * energy), b0)
            for np_note in c_notes:
                push_note(3, np_note + 12, int(42 * energy), b0, bpb * 0.96, 0.015)

        # 7. Trong Hogor (Taiko ch 4) + Trong vo (Tom ch 7) + Go tre (Woodblock ch 10)
        if section != "outro":
            if use_gong and (is_start or (is_chorus and abs_bar % 4 == 0)):
                gong_hits.append((_b2s(b0), root, 0.56 if is_start else 0.38))
            # Nhip trong Hogor 2/4: phach 1 tram (48), phach 2 vo (55)
            if section != "intro" or abs_bar >= 2:
                push_note(4, 45, int(92 * energy), b0, 0.32, 0.006)
                if bpb >= 2:
                    push_note(7, 57, int(72 * energy), b0 + bpb * 0.5, 0.24, 0.007)
                    if is_chorus:
                        push_note(4, 48, int(66 * energy), b0 + bpb * 0.75, 0.20, 0.007)
            # Go tre (Woodblock) + Shaker rat nhe
            for s in range(steps):
                t = b0 + s * 0.5
                if s % 2 == 1:
                    push_note(10, 74 if is_chorus else 70, int(56 * energy), t, 0.14, 0.008)
                push_note(9, 70, int(34 * energy), t, 0.14, 0.008)
            if is_fill:
                for ti, tn in enumerate((55, 53, 50, 45)):
                    push_note(4, tn, int(86 * energy), b0 + max(0.0, bpb - 1.0) + ti * 0.25, 0.22, 0.006)

    bar_chords = score_data["bar_chords"]

    if use_gong:
        gong_hits.append((0.15, bar_chords[0]["root"], 0.78))
    for b in range(intro_bars):
        ci = bar_chords[b % len(bar_chords)]
        fill_bar(b, ci, "intro", is_fill=(b == intro_bars - 1), is_start=(b == 0))
    for n in score_data["notes"]:
        if n["start_beat"] < intro_bars * bpb:
            push_note(6, n["midi"] + 12, 84, n["start_beat"], n["dur_beat"] * 0.94, 0.012)
            push_note(8, n["midi"], 50, n["start_beat"], n["dur_beat"] * 0.92, 0.014)

    cursor_bar = intro_bars
    vocal_passes_timeline = []

    for p_idx in range(passes):
        pass_start_beat = cursor_bar * bpb
        half_bar = max(1, pass_bars // 2)
        for b in range(pass_bars):
            ci = bar_chords[b % len(bar_chords)]
            sec_mode = "verse" if b < half_bar else "chorus"
            if use_gong and b == half_bar:
                gong_hits.append((_b2s((cursor_bar + b) * bpb), ci["root"], 0.50))
            fill_bar(cursor_bar + b, ci, sec_mode, is_fill=(b in (half_bar - 1, pass_bars - 1)), is_start=(b in (0, half_bar)))

        pass_notes_sec = []
        for n in score_data["notes"]:
            abs_b = pass_start_beat + n["start_beat"]
            push_note(8, n["midi"], 44, abs_b, n["dur_beat"] * 0.90, 0.006)
            s_sec, e_sec = _b2s(abs_b), _b2s(abs_b + n["dur_beat"])
            pass_notes_sec.append({"start_sec": round(s_sec, 3), "dur_sec": round(max(0.06, e_sec - s_sec), 3), "midi": n["midi"], "lyric": n["lyric"]})
        vocal_passes_timeline.append({"pass_index": p_idx + 1, "start_sec": round(_b2s(pass_start_beat), 3), "end_sec": round(_b2s(pass_start_beat + pass_beats), 3), "notes": pass_notes_sec})
        cursor_bar += pass_bars

        if p_idx < passes - 1:
            inter_start_beat = cursor_bar * bpb
            if use_gong:
                gong_hits.append((_b2s(inter_start_beat), bar_chords[0]["root"], 0.58))
            for b in range(interlude_bars):
                ci = bar_chords[b % len(bar_chords)]
                fill_bar(cursor_bar + b, ci, "interlude", is_fill=(b == interlude_bars - 1), is_start=(b == 0))
            for n in score_data["notes"]:
                if n["start_beat"] < interlude_bars * bpb:
                    push_note(6, n["midi"] + 12, 82, inter_start_beat + n["start_beat"], n["dur_beat"] * 0.94, 0.012)
            cursor_bar += interlude_bars

    outro_start_beat = cursor_bar * bpb
    tonic_ci = bar_chords[0]
    tonic_root, tonic_notes = tonic_ci["root"], tonic_ci["notes"]
    coda_chords = [bar_chords[max(0, len(bar_chords) - k) % len(bar_chords)] for k in (4, 3, 2, 1)]
    for b in range(4):
        fill_bar(cursor_bar + b, coda_chords[b], "outro", is_start=(b == 0))
        dec_cc = int(round(92 - b * 14))
        for ch_d in (0, 1, 3, 5, 6, 8, 11):
            push_cc(ch_d, 11, dec_cc, (cursor_bar + b) * bpb)

    coda_window = 4.0 * bpb
    tail_offset = max(0.0, pass_beats - coda_window)
    for n in score_data["notes"]:
        if tail_offset <= n["start_beat"] < pass_beats:
            rel_b = n["start_beat"] - tail_offset
            vel_fade = int(round(74 - 22 * (rel_b / max(1.0, coda_window))))
            push_note(6, n["midi"] + 12, max(36, vel_fade), outro_start_beat + rel_b, n["dur_beat"] * 1.05, 0.015)

    res_beat = (cursor_bar + 4) * bpb
    for ai, ap in enumerate(tonic_notes + [tonic_notes[0] + 12]):
        push_note(5, ap + 12, max(34, 62 - ai * 6), res_beat + ai * 0.45, 1.8, 0.012)
        push_note(11, ap + 12, max(28, 52 - ai * 6), res_beat + ai * 0.55, 1.6, 0.014)
    push_note(2, tonic_root - 12, 58, res_beat, bpb * 1.6, 0.008)
    for np_note in tonic_notes:
        push_note(3, np_note + 12, 34, res_beat, bpb * 1.8, 0.015)
    push_note(6, tonic_root + 12, 52, res_beat + 0.5, bpb * 1.5, 0.015)
    if use_gong:
        gong_hits.append((_b2s(res_beat), tonic_root, 0.72))

    total_duration_sec = round(_b2s((cursor_bar + outro_bars) * bpb) + 3.5, 2)

    stems_dir = out_dir / "03_stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    m_rhythm, m_harmony, m_lead, w_gong = stems_dir / "stem_rhythm.mid", stems_dir / "stem_harmony.mid", stems_dir / "stem_lead.mid", stems_dir / "stem_gong.wav"
    save_stem_midi(m_rhythm, bpm, score_data["time_signature"], tpq, rhythm_specs, ev, tempo_events=tempo_events)
    save_stem_midi(m_harmony, bpm, score_data["time_signature"], tpq, harmony_specs, ev, tempo_events=tempo_events)
    save_stem_midi(m_lead, bpm, score_data["time_signature"], tpq, lead_specs, ev, tempo_events=tempo_events)
    synthesize_bronze_gong_stem(gong_hits, total_duration_sec, w_gong)

    return total_duration_sec, vocal_passes_timeline, (m_rhythm, m_harmony, m_lead, w_gong), ensemble_info


def render_and_master_stems(sf_path: str, stem_files, out_dir: Path, master_m4a: Path, total_duration_sec: float = 0.0, use_gong: bool = False):
    m_rhythm, m_harmony, m_lead, w_gong = stem_files
    w_rhythm, w_harmony, w_lead = m_rhythm.with_suffix(".wav"), m_harmony.with_suffix(".wav"), m_lead.with_suffix(".wav")
    for mid_f, wav_f, gain in ((m_rhythm, w_rhythm, "0.75"), (m_harmony, w_harmony, "0.68"), (m_lead, w_lead, "0.65")):
        run_cmd(["fluidsynth", "-ni", "-R", "1", "-C", "1", "-g", gain, "-F", str(wav_f), "-r", "48000", sf_path, str(mid_f)])
    fade_dur = 3.2
    fade_start = max(1.0, (total_duration_sec - fade_dur)) if total_duration_sec > fade_dur + 2.0 else 0.0
    fade_expr = f",afade=t=out:st={fade_start:.2f}:d={fade_dur:.2f}:curve=exp" if fade_start > 0 else ""
    if use_gong:
        fc = (
            "[0:a]highpass=f=32,bass=g=2.5:f=75,acompressor=threshold=-18dB:ratio=3:attack=10:release=120,volume=0.95[rhy];"
            "[1:a]highpass=f=105,equalizer=f=320:t=q:w=1.2:g=-2.8,treble=g=1.8:f=7500,aecho=0.8:0.85:45|90:0.18|0.12,volume=0.88[har];"
            "[2:a]highpass=f=220,aecho=0.8:0.88:60|120:0.25|0.16,volume=0.72[led];"
            "[3:a]highpass=f=50,aecho=0.8:0.90:85|170:0.30|0.18,volume=0.52[gng];"
            f"[rhy][har][led][gng]amix=inputs=4:duration=longest:dropout_transition=3:normalize=0,acompressor=threshold=-14dB:ratio=2.2:attack=18:release=200,loudnorm=I=-14:TP=-1.0:LRA=9{fade_expr}[out]"
        )
        inputs = ["-i", str(w_rhythm), "-i", str(w_harmony), "-i", str(w_lead), "-i", str(w_gong)]
    else:
        fc = (
            "[0:a]highpass=f=32,bass=g=2.2:f=75,acompressor=threshold=-18dB:ratio=3:attack=10:release=120,volume=0.94[rhy];"
            "[1:a]highpass=f=105,equalizer=f=320:t=q:w=1.2:g=-2.5,treble=g=1.8:f=7500,aecho=0.8:0.85:45|90:0.20|0.14,volume=0.92[har];"
            "[2:a]highpass=f=220,aecho=0.8:0.88:65|130:0.26|0.16,volume=0.76[led];"
            f"[rhy][har][led]amix=inputs=3:duration=longest:dropout_transition=3:normalize=0,apad=pad_dur=3.5,acompressor=threshold=-14dB:ratio=2.2:attack=18:release=200,loudnorm=I=-14:TP=-1.0:LRA=9{fade_expr}[out]"
        )
        inputs = ["-i", str(w_rhythm), "-i", str(w_harmony), "-i", str(w_lead)]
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


def build_exact_karaoke_ass(title: str, bpm: float, vocal_passes, lyrics_lines, ass_out: Path, total_duration_sec: float = 0.0, stanzas=None):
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
        "Style: Karaoke,Noto Sans,52,&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4.0,2.0,2,120,120,76,1\n"
        "Style: TopCTA,Noto Sans,34,&H00E8F6FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2.5,1.2,8,100,100,34,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    dialogues = []
    timed_json = []

    dialogues.append(
        f"Dialogue: 0,{fmt_ass_time(1.5)},{fmt_ass_time(7.5)},Karaoke,,0,0,0,,"
        f"{{\\fad(400,400)\\c&H004FD5FF&\\fs58}}{title}"
    )

    cta_messages = [
        "Nhấn Thích, Chia sẻ và Đăng ký kênh KONCAUHE để hát cùng cộng đoàn!",
        "Bình luận bài Thánh Ca yêu thích và bật chuông thông báo kênh KONCAUHE!",
        "Ủng hộ kênh KONCAUHE bằng một lượt Thích và Chia sẻ đến người thân!",
    ]
    t_cta = 60.0
    cta_idx = 0
    while t_cta + 7.0 < total_duration_sec:
        msg = cta_messages[cta_idx % len(cta_messages)]
        dialogues.append(
            f"Dialogue: 1,{fmt_ass_time(t_cta)},{fmt_ass_time(t_cta + 7.0)},TopCTA,,0,0,0,,"
            f"{{\\fad(350,350)}}{msg}"
        )
        t_cta += 60.0
        cta_idx += 1

    for p_idx, p in enumerate(vocal_passes):
        notes = p["notes"]
        if not notes:
            continue
        # 1-to-1 per-stanza OCR mapping: Pass i -> Stanza i
        if stanzas and len(stanzas) > 0:
            pass_lines = [ln for ln in stanzas[p_idx % len(stanzas)] if str(ln).strip()]
        else:
            pass_lines = lyrics_lines

        first_t = notes[0]["start_sec"]
        preview_line = pass_lines[0] if pass_lines else " ".join(n["lyric"] for n in notes[:8] if n["lyric"])
        for dots, mult in (("● ● ●", 3), ("● ●", 2), ("●", 1)):
            ds = max(0.0, first_t - mult * beat_sec)
            de = max(ds + 0.1, first_t - (mult - 1) * beat_sec)
            txt = f"{{\\c&H004FD5FF&\\fs44}}{dots}\\N{{\\r\\fs44\\c&H00FFFFFF&\\bord3.5\\shad2}}{preview_line}"
            dialogues.append(f"Dialogue: 0,{fmt_ass_time(ds)},{fmt_ass_time(de)},Karaoke,,0,0,0,,{txt}")
            timed_json.append({"type": "countdown", "pass_idx": p_idx, "dots": dots, "preview": preview_line, "start": round(ds, 3), "end": round(de, 3), "text": txt})

        def _split_kho_syllables(line_text: str):
            out = []
            for tok in str(line_text).strip().split():
                if "-" in tok and len(tok) > 1 and not tok.startswith("-") and not tok.endswith("-"):
                    parts = [p for p in tok.split("-") if p]
                    for pi, part in enumerate(parts):
                        if pi < len(parts) - 1:
                            out.append((part + "-", False))
                        else:
                            out.append((part, True))
                else:
                    out.append((tok, True))
            return out

        if pass_lines:
            all_words, line_word_counts = [], []
            for ln in pass_lines:
                ws = _split_kho_syllables(ln)
                if ws:
                    all_words.extend(ws)
                    line_word_counts.append(len(ws))
            n_notes, n_words = len(notes), max(1, len(all_words))
            word_spans = []
            prev_ni = -1
            for wi, (w, sp) in enumerate(all_words):
                if n_words <= n_notes:
                    ni0 = int(wi * n_notes // n_words)
                    if ni0 <= prev_ni:
                        ni0 = min(n_notes - 1, prev_ni + 1)
                    max_allowed = max(ni0, n_notes - (n_words - wi))
                    ni0 = min(ni0, max_allowed)
                    ni1 = min(n_notes, max(ni0 + 1, int((wi + 1) * n_notes // n_words)))
                else:
                    ni0 = min(n_notes - 1, int(wi * n_notes // n_words))
                    ni1 = min(n_notes, ni0 + 1)
                prev_ni = ni0
                s_t = float(notes[ni0]["start_sec"])
                e_t = float(notes[ni1 - 1]["start_sec"]) + float(notes[ni1 - 1]["dur_sec"])
                if word_spans and s_t < word_spans[-1][1]:
                    s_t = word_spans[-1][1]
                if e_t < s_t + 0.08:
                    e_t = s_t + 0.08
                word_spans.append((w, s_t, e_t, sp))
            for wi in range(len(word_spans) - 1):
                w0, s0, e0, sp0 = word_spans[wi]
                w1, s1, e1, sp1 = word_spans[wi + 1]
                if e0 > s1:
                    e0 = max(s0 + 0.05, s1)
                    word_spans[wi] = (w0, s0, e0, sp0)
            pos, line_objs = 0, []
            for cnt in line_word_counts:
                seg = word_spans[pos:pos + cnt]
                pos += cnt
                if seg:
                    line_objs.append(seg)
        else:
            line_objs = [
                [(n["lyric"] or "♪", float(n["start_sec"]), float(n["start_sec"]) + float(n["dur_sec"]), True) for n in notes[i:i + 8]]
                for i in range(0, len(notes), 8)
            ]

        for li, seg in enumerate(line_objs):
            line_start, line_end = seg[0][1], seg[-1][2]
            if li + 1 < len(line_objs):
                next_start = line_objs[li + 1][0][1]
                if line_end > next_start:
                    line_end = max(line_start + 0.1, next_start)
            kf_parts = []
            prev_e = line_start
            for wi_s, (w, ws, we, sp) in enumerate(seg):
                gap = ws - prev_e
                if wi_s > 0 and gap >= 0.05:
                    gap_cs = int(round(gap * 100))
                    if gap_cs > 0:
                        kf_parts.append(f"{{\\k{gap_cs}}}")
                dur_cs = max(10, int(round((we - ws) * 100)))
                kf_parts.append(f"{{\\kf{dur_cs}}}{w}{' ' if sp and wi_s < len(seg) - 1 else ''}")
                prev_e = max(prev_e, we)
            top_line = "".join(kf_parts).rstrip()
            plain_parts = [f"{x[0]}{' ' if x[3] and xi < len(seg) - 1 else ''}" for xi, x in enumerate(seg)]
            plain_text = "".join(plain_parts).rstrip()
            if li + 1 < len(line_objs):
                nxt = line_objs[li + 1]
                next_plain = "".join(f"{x[0]}{' ' if x[3] and xi < len(nxt) - 1 else ''}" for xi, x in enumerate(nxt)).rstrip()
            else:
                next_plain = ""
            if next_plain:
                full_txt = f"{{\\fad(120,120)}}{top_line}\\N{{\\r\\fs38\\c&H00E6E6E6&\\3c&H00000000&\\bord2.8\\shad1.5\\alpha&H20&}}{next_plain}"
            else:
                full_txt = f"{{\\fad(120,120)}}{top_line}"
            dialogues.append(f"Dialogue: 0,{fmt_ass_time(line_start)},{fmt_ass_time(line_end)},Karaoke,,0,0,0,,{full_txt}")
            timed_json.append({
                "type": "line",
                "pass_idx": p_idx,
                "line_idx": li,
                "plain": plain_text,
                "start": round(line_start, 3),
                "end": round(line_end, 3),
                "words": [{"w": w, "s": round(ws, 3), "e": round(we, 3), "sp": sp} for w, ws, we, sp in seg],
                "text": full_txt,
            })

 

    ass_out.write_text(header + "\n".join(dialogues) + "\n", encoding="utf-8")
    return timed_json


def main():
    ap = argparse.ArgumentParser(description="KONCAUHE PDF-to-Karaoke OMR Pro Studio Pipeline v2.0")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--pages", default="all")
    ap.add_argument("--title", required=True)
    ap.add_argument("--stanzas-json", default="", help="JSON file of stanzas")
    ap.add_argument("--arrangement", default="TAY_NGUYEN_PRIMARY", help="Arrangement")
    ap.add_argument("--lyrics-file", default="")
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--min-sec", type=float, default=0.0)
    ap.add_argument("--transpose", type=int, default=0, help="Dich cung theo so nua cung, VD: -2 (Tone Nam), +2 (Tone Nu)")
    ap.add_argument("--tones", type=str, default="", help="Xuat nhieu tone cung luc, VD: '0,-2,+2' hoac 'GOC,NAM,NU'")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    stanzas = []
    if getattr(args, "stanzas_json", "") and Path(args.stanzas_json).exists():
        stanzas = json.loads(Path(args.stanzas_json).read_text(encoding="utf-8"))
 

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sf_path = find_soundfont(out_dir)

    pngs = render_pdf_pages(args.pdf, args.pages, out_dir)
    mxl_files = run_audiveris_omr(pngs, out_dir)
    score_data = extract_score_timeline(mxl_files, bpm_override=args.bpm)

    tone_specs = parse_tones_spec(args.tones, default_transpose=args.transpose)
    tone_versions = []
    total_sec = 0.0
    vocal_passes = []
    ensemble_info = None
    master_m4a = out_dir / "karaoke_master_48k.m4a"
    for t_idx, (tone_tag, semitones) in enumerate(tone_specs):
        t_score = transpose_score_data(score_data, semitones)
        t_dir = out_dir if t_idx == 0 else (out_dir / f"tone_{tone_tag.lower()}")
        t_dir.mkdir(parents=True, exist_ok=True)
        t_total, t_passes, t_stems, t_ens = build_pro_stems(t_score, t_dir, min_seconds=args.min_sec, title=args.title)
        t_m4a = out_dir / ("karaoke_master_48k.m4a" if t_idx == 0 else f"karaoke_master_48k_{tone_tag.lower()}.m4a")
        render_and_master_stems(sf_path, t_stems, t_dir, t_m4a, total_duration_sec=t_total, use_gong=bool(t_ens.get('use_gong', False)))
        if t_idx == 0:
            total_sec, vocal_passes, ensemble_info, master_m4a = t_total, t_passes, t_ens, t_m4a
        tone_versions.append({"tag": tone_tag, "semitones": semitones, "key": t_score["key"], "key_segments": t_score.get("key_segments", []), "audio_m4a": str(t_m4a)})

    lyrics_lines = []
    if args.lyrics_file and os.path.isfile(args.lyrics_file):
        lyrics_lines = [ln.strip() for ln in Path(args.lyrics_file).read_text(encoding="utf-8").splitlines() if ln.strip()]

    ass_path = out_dir / "karaoke_synced.ass"
    timed_json = build_exact_karaoke_ass(args.title, score_data["bpm"], vocal_passes, lyrics_lines, ass_path, total_duration_sec=total_sec, stanzas=stanzas)

    manifest = {
        "engine": "kch_pdf_to_karaoke_omr_pro_v11_adaptive_coda",
        "ensemble_id": ensemble_info["ensemble_id"],
        "ensemble_name": ensemble_info["ensemble_name"],
        "analysis_features": ensemble_info["analysis_features"],
        "instruments_used": ensemble_info["instruments_used"],
        "soundfont": sf_path,
        "title": args.title,
        "source_pdf": str(Path(args.pdf).resolve()),
        "pages": args.pages,
        "key": tone_versions[0]["key"] if tone_versions else score_data["key"],
        "key_segments": tone_versions[0]["key_segments"] if tone_versions else score_data.get("key_segments", []),
        "tone_versions": tone_versions,
        "time_signature": score_data["time_signature"],
        "bpm": score_data["bpm"],
        "duration_seconds": total_sec,
        "musicxml_files": [str(f) for f in mxl_files],
        "audio_m4a": str(master_m4a),
        "ass_file": str(ass_path),
        "karaoke_lyrics_timed": timed_json,
    }
    manifest_path = out_dir / "karaoke_omr_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DONE_OMR_PRO_V9: {manifest_path} | sf={os.path.basename(sf_path)} | ensemble={ensemble_info['ensemble_id']} | key={score_data['key']} | ts={score_data['time_signature']} | bpm={score_data['bpm']} | dur={total_sec}s")


if __name__ == "__main__":
    main()
