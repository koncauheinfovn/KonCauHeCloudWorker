#!/usr/bin/env python3
r"""
KONCAUHE PDF-to-Karaoke OMR Engine:
PDF Sheet Music -> 300 DPI PNG -> Audiveris OMR (MusicXML .mxl)
-> music21 exact note & rhythm extraction
-> Live-Band MIDI (Drums + Bass + Piano + Guitar + Strings + Organ + T'rung + Bamboo Flute + Gongs)
-> FluidSynth SF2 + FFmpeg Mastering (48kHz Stereo, -14 LUFS)
-> Exact Note-Synced ASS Karaoke (\kf + beat countdown) + JSON Manifest
"""
import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import mido
from mido import Message, MetaMessage, MidiFile, MidiTrack
from music21 import chord as m21_chord
from music21 import converter, key as m21_key, meter, note as m21_note, tempo as m21_tempo


SOUNDFONT_CANDIDATES = [
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
    "/usr/share/soundfonts/FluidR3_GM.sf2",
]


def find_soundfont() -> str:
    for p in SOUNDFONT_CANDIDATES:
        if os.path.isfile(p):
            return p
    hits = glob.glob("/usr/share/sounds/sf2/*.sf2") + glob.glob("/usr/share/soundfonts/*.sf2")
    if hits:
        return hits[0]
    raise FileNotFoundError("Khong tim thay SoundFont (.sf2). Hay cai: sudo apt-get install fluid-soundfont-gm")


def run_cmd(cmd, check=True):
    print("[CMD]", " ".join(str(x) for x in cmd))
    return subprocess.run(cmd, check=check)


def render_pdf_pages(pdf_path: str, page_spec: str, out_dir: Path):
    img_dir = out_dir / "01_pages_300dpi"
    img_dir.mkdir(parents=True, exist_ok=True)
    prefix = str(img_dir / "page")
    spec = str(page_spec or "all").strip().lower()
    if spec in ("all", "*", ""):
        run_cmd(["pdftoppm", "-png", "-r", "300", pdf_path, prefix])
    else:
        m = re.match(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$", spec)
        if not m:
            raise ValueError(f"Dinh dang trang khong hop le: {page_spec} (vd: all, 46 hoac 50-51)")
        first_p = int(m.group(1))
        last_p = int(m.group(2) or first_p)
        run_cmd(["pdftoppm", "-png", "-r", "300", "-f", str(first_p), "-l", str(last_p), pdf_path, prefix])
    pngs = sorted(img_dir.glob("page-*.png"))
    if not pngs:
        raise RuntimeError("pdftoppm khong xuat duoc anh PNG nao tu PDF.")
    return pngs

def run_audiveris_omr(pngs, out_dir: Path):
    audiveris_bin = shutil.which("audiveris") or shutil.which("Audiveris") or ("/opt/audiveris/bin/Audiveris" if os.path.isfile("/opt/audiveris/bin/Audiveris") else None)
    if not audiveris_bin:
        raise FileNotFoundError("Chua tim thay lenh audiveris tren may.")
    omr_dir = out_dir / "02_omr_musicxml"
    omr_dir.mkdir(parents=True, exist_ok=True)
    cmd = [audiveris_bin, "-batch", "-export", "-output", str(omr_dir)] + [str(p) for p in pngs]
    run_cmd(cmd, check=False)
    mxl_files = sorted(list(omr_dir.rglob("*.mxl")) + list(omr_dir.rglob("*.musicxml")) + list(omr_dir.rglob("*.xml")))
    mxl_files = [f for f in mxl_files if f.name.lower() != "container.xml" and not f.name.startswith(".")]
    if not mxl_files:
        raise RuntimeError("Audiveris khong xuat duoc tep MusicXML (.mxl/.xml). Kiem tra do net trang PDF.")
    return mxl_files


def extract_score_timeline(mxl_files, bpm_override=None):
    all_notes = []
    detected_key = "C Major"
    detected_ts = "2/4"
    detected_bpm = bpm_override or 80.0
    beats_per_bar = 2.0
    running_beat_offset = 0.0
    key_obj = m21_key.Key("C")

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

        part = score.parts[0] if score.parts else score
        flat_part = part.flatten()
        page_end_beat = 0.0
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
            all_notes.append({
                "start_beat": round(running_beat_offset + start_b, 4),
                "dur_beat": round(dur_b, 4),
                "midi": pitch_midi,
                "lyric": lyric_txt,
            })
        running_beat_offset += math.ceil(page_end_beat / beats_per_bar) * beats_per_bar

    if not all_notes:
        raise RuntimeError("Khong trich xuat duoc not nhac nao tu MusicXML.")

    total_beats = max(n["start_beat"] + n["dur_beat"] for n in all_notes)
    total_bars = max(1, int(math.ceil(total_beats / beats_per_bar)))

    # Suy luan hop am theo tung o nhip tu giai dieu + giong goc
    scale_pitches = [p.pitchClass for p in key_obj.getPitches()]
    tonic_pc = key_obj.tonic.pitchClass
    if key_obj.mode == "major":
        triads = [
            (0, [0, 4, 7]),    # I
            (2, [2, 5, 9]),    # ii
            (4, [4, 7, 11]),   # iii
            (5, [5, 9, 0]),    # IV
            (7, [7, 11, 2]),   # V
            (9, [9, 0, 4]),    # vi
        ]
    else:
        triads = [
            (0, [0, 3, 7]),    # i
            (3, [3, 7, 10]),   # III
            (5, [5, 8, 0]),    # iv
            (7, [7, 11, 2]),   # V
            (8, [8, 0, 3]),    # VI
            (10, [10, 2, 5]),  # VII
        ]

    bar_chords = []
    for b in range(total_bars):
        b_start = b * beats_per_bar
        b_end = (b + 1) * beats_per_bar
        pcs = [(n["midi"] - tonic_pc) % 12 for n in all_notes if b_start <= n["start_beat"] < b_end]
        best_root, best_ints, best_score = triads[0][0], triads[0][1], -1
        for r_off, ints in triads:
            sc = sum(2 if pc in ints else 0 for pc in pcs)
            if r_off in (0, 5, 7):
                sc += 0.5
            if sc > best_score:
                best_root, best_ints, best_score = r_off, ints, sc
        root_midi = 48 + ((tonic_pc + best_root) % 12)
        chord_midis = [root_midi + ((iv - best_root) % 12) for iv in best_ints]
        bar_chords.append({"bar": b, "root": root_midi, "notes": sorted(chord_midis)})

    return {
        "key": detected_key,
        "time_signature": detected_ts,
        "bpm": detected_bpm,
        "beats_per_bar": beats_per_bar,
        "total_bars": total_bars,
        "notes": all_notes,
        "bar_chords": bar_chords,
    }


def add_timed_notes(track: MidiTrack, events, tpq: int):
    # events: list of (beat, msg)
    events.sort(key=lambda x: (x[0], 0 if x[1].type == "note_off" else 1))
    last_tick = 0
    for beat, msg in events:
        tick = max(0, int(round(beat * tpq)))
        delta = max(0, tick - last_tick)
        msg.time = delta
        track.append(msg)
        last_tick = tick


def build_live_band_midi(score_data, midi_out: Path, min_seconds: float = 305.0):
    tpq = 480
    bpm = score_data["bpm"]
    bpb = score_data["beats_per_bar"]
    sec_per_beat = 60.0 / bpm
    pass_bars = score_data["total_bars"]
    pass_beats = pass_bars * bpb

    intro_bars = 8
    interlude_bars = 8
    outro_bars = 8

    # Tinh so luot hat de dam bao >= min_seconds (mac dinh > 5 phut)
    passes = 1
    while True:
        total_b = (intro_bars + passes * pass_bars + max(0, passes - 1) * interlude_bars + outro_bars) * bpb
        if min_seconds <= 0 or (total_b * sec_per_beat) >= min_seconds or passes >= 5:
            break
        passes += 1

    mid = MidiFile(ticks_per_beat=tpq)
    meta_tr = MidiTrack()
    meta_tr.append(MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    num, den = (int(x) for x in score_data["time_signature"].split("/"))
    meta_tr.append(MetaMessage("time_signature", numerator=num, denominator=den, time=0))
    mid.tracks.append(meta_tr)

    # Cac kenh nhac cu nhac song + Tay Nguyen
    ch_cfg = [
        (0, 0, "Grand Piano"),
        (1, 25, "Acoustic Guitar"),
        (2, 33, "Electric Bass"),
        (3, 48, "Warm Strings"),
        (4, 19, "Pipe Organ"),
        (5, 12, "Trung Marimba"),
        (6, 75, "Bamboo Flute"),
        (7, 14, "Bronze Gong"),
    ]
    ev_by_ch = {ch: [] for ch, _, _ in ch_cfg}
    drum_ev = []

    def push_note(ev_list, ch, pitch, vel, start_b, dur_b):
        p = max(24, min(108, int(pitch)))
        v = max(1, min(127, int(vel)))
        ev_list.append((start_b, Message("note_on", channel=ch, note=p, velocity=v, time=0)))
        ev_list.append((start_b + max(0.08, dur_b), Message("note_off", channel=ch, note=p, velocity=0, time=0)))

    def fill_backing_bar(abs_bar: int, chord_info, energy: float = 1.0, is_fill: bool = False, is_section_start: bool = False):
        b0 = abs_bar * bpb
        root = chord_info["root"]
        c_notes = chord_info["notes"]
        # Piano arpeggio & chord
        for step in range(int(bpb * 2)):
            n_pitch = c_notes[step % len(c_notes)] + 12
            push_note(ev_by_ch[0], 0, n_pitch, int(68 * energy), b0 + step * 0.5, 0.45)
        # Acoustic Guitar strumming
        for beat_i in range(int(bpb)):
            for idx_n, np in enumerate(c_notes):
                push_note(ev_by_ch[1], 1, np + 12, int(58 * energy), b0 + beat_i + idx_n * 0.02, 0.45)
        # Electric Bass (root + fifth)
        push_note(ev_by_ch[2], 2, root - 12, int(86 * energy), b0, min(1.0, bpb * 0.5))
        if bpb >= 2:
            push_note(ev_by_ch[2], 2, root - 5, int(76 * energy), b0 + bpb * 0.5, min(1.0, bpb * 0.48))
        # Warm Strings & Pipe Organ pad
        for np in c_notes:
            push_note(ev_by_ch[3], 3, np + 12, int(52 * energy), b0, bpb * 0.96)
            if energy >= 0.95:
                push_note(ev_by_ch[4], 4, np + 12, 42, b0, bpb * 0.95)
        # T'rung (Marimba) Tay Nguyen sparkle
        for step in range(int(bpb * 2)):
            if step % 2 == 1:
                push_note(ev_by_ch[5], 5, c_notes[step % len(c_notes)] + 24, int(54 * energy), b0 + step * 0.5, 0.25)

        # Live Drum Kit (Channel 9)
        if is_section_start:
            push_note(drum_ev, 9, 49, 95, b0, 0.5)  # Crash Cymbal
        steps = int(bpb * 2)
        for s in range(steps):
            t = b0 + s * 0.5
            # Hi-hat / Shaker
            push_note(drum_ev, 9, 42 if s % 2 == 0 else 70, int(62 * energy), t, 0.2)
            # Kick on beat 1 (and syncopation on 4/4)
            if s == 0 or (bpb >= 4 and s == 5):
                push_note(drum_ev, 9, 36, int(96 * energy), t, 0.25)
            # Snare on backbeat
            if (bpb == 2 and s == 2) or (bpb == 3 and s == 4) or (bpb >= 4 and s in (2, 6)):
                push_note(drum_ev, 9, 38, int(86 * energy), t, 0.25)
        if is_fill:
            # Tom fill cuoi o nhip truoc khi vao diep khuc/doan moi
            toms = [48, 47, 45, 43]
            for ti in range(4):
                push_note(drum_ev, 9, toms[ti], 90, b0 + max(0.0, bpb - 1.0) + ti * 0.25, 0.2)

    bar_chords = score_data["bar_chords"]
    # 1. INTRO (Cong chieng + Sao truc giai dieu mo dau)
    push_note(ev_by_ch[7], 7, bar_chords[0]["root"], 105, 0.0, 4.0)
    for b in range(intro_bars):
        ci = bar_chords[b % len(bar_chords)]
        fill_backing_bar(b, ci, energy=0.85, is_fill=(b == intro_bars - 1), is_section_start=(b == 0))
    # Sao truc choi 8 o nhip dau lam nhac dao
    for n in score_data["notes"]:
        if n["start_beat"] < intro_bars * bpb:
            push_note(ev_by_ch[6], 6, n["midi"] + 12, 82, n["start_beat"], n["dur_beat"] * 0.95)

    cursor_bar = intro_bars
    vocal_passes_timeline = []

    for p_idx in range(passes):
        pass_start_beat = cursor_bar * bpb
        for b in range(pass_bars):
            ci = bar_chords[b % len(bar_chords)]
            fill_backing_bar(
                cursor_bar + b,
                ci,
                energy=1.0 if p_idx < passes - 1 else 1.1,
                is_fill=(b == pass_bars - 1),
                is_section_start=(b == 0),
            )
        # Guide melody nhe (vel=34) de ca si khong lac tong nhung van chuan karaoke
        pass_notes_sec = []
        for n in score_data["notes"]:
            abs_b = pass_start_beat + n["start_beat"]
            push_note(ev_by_ch[6], 6, n["midi"], 34, abs_b, n["dur_beat"] * 0.9)
            pass_notes_sec.append({
                "start_sec": round(abs_b * sec_per_beat, 3),
                "dur_sec": round(n["dur_beat"] * sec_per_beat, 3),
                "midi": n["midi"],
                "lyric": n["lyric"],
            })
        vocal_passes_timeline.append({
            "pass_index": p_idx + 1,
            "start_sec": round(pass_start_beat * sec_per_beat, 3),
            "end_sec": round((pass_start_beat + pass_beats) * sec_per_beat, 3),
            "notes": pass_notes_sec,
        })
        cursor_bar += pass_bars

        # Gian tau giua cac luot
        if p_idx < passes - 1:
            inter_start_beat = cursor_bar * bpb
            for b in range(interlude_bars):
                ci = bar_chords[b % len(bar_chords)]
                fill_backing_bar(
                    cursor_bar + b,
                    ci,
                    energy=0.9,
                    is_fill=(b == interlude_bars - 1),
                    is_section_start=(b == 0),
                )
            for n in score_data["notes"]:
                if n["start_beat"] < interlude_bars * bpb:
                    push_note(ev_by_ch[6], 6, n["midi"] + 12, 86, inter_start_beat + n["start_beat"], n["dur_beat"] * 0.95)
            cursor_bar += interlude_bars

    # OUTRO + Cong chieng ket
    for b in range(outro_bars):
        ci = bar_chords[0] if b >= outro_bars - 2 else bar_chords[b % len(bar_chords)]
        fade_e = max(0.45, 0.9 - b * 0.06)
        fill_backing_bar(cursor_bar + b, ci, energy=fade_e, is_section_start=(b == 0))
    push_note(ev_by_ch[7], 7, bar_chords[0]["root"], 100, (cursor_bar + outro_bars - 2) * bpb, 4.0)
    total_duration_sec = round((cursor_bar + outro_bars) * bpb * sec_per_beat, 2)

    for ch, prog, name in ch_cfg:
        tr = MidiTrack()
        tr.append(MetaMessage("track_name", name=name, time=0))
        tr.append(Message("program_change", channel=ch, program=prog, time=0))
        add_timed_notes(tr, ev_by_ch[ch], tpq)
        mid.tracks.append(tr)

    d_tr = MidiTrack()
    d_tr.append(MetaMessage("track_name", name="Live Drums", time=0))
    add_timed_notes(d_tr, drum_ev, tpq)
    mid.tracks.append(d_tr)

    mid.save(str(midi_out))
    return total_duration_sec, vocal_passes_timeline


def fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_exact_karaoke_ass(title: str, bpm: float, vocal_passes, lyrics_lines, ass_out: Path, total_duration_sec: float = 0.0):
    beat_sec = 60.0 / bpm
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Karaoke,Noto Sans,54,&H004FD5FF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3.5,1.5,2,140,140,72,1\n"
        "Style: TopCTA,Noto Sans,34,&H00E8F6FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2.2,1.0,8,100,100,34,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    dialogues = []
    timed_json = []

    dialogues.append(
        f"Dialogue: 0,{fmt_ass_time(1.5)},{fmt_ass_time(7.5)},Karaoke,,0,0,0,,"
        f"{{\\fad(400,400)\\c&H004FD5FF&\\fs60}}{title}"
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

    for p in vocal_passes:
        notes = p["notes"]
        if not notes:
            continue
        first_t = notes[0]["start_sec"]
        preview_line = lyrics_lines[0] if lyrics_lines else " ".join(n["lyric"] for n in notes[:8] if n["lyric"])
        for dots, mult in (("● ● ●", 3), ("● ●", 2), ("●", 1)):
            ds = max(0.0, first_t - mult * beat_sec)
            de = max(ds + 0.1, first_t - (mult - 1) * beat_sec)
            txt = f"{{\\c&H004FD5FF&\\fs44}}{dots}\\N{{\\r\\fs46\\c&H00FFFFFF&\\bord3\\shad1.5}}{preview_line}"
            dialogues.append(f"Dialogue: 0,{fmt_ass_time(ds)},{fmt_ass_time(de)},Karaoke,,0,0,0,,{txt}")
            timed_json.append({"start": round(ds, 3), "end": round(de, 3), "text": txt})

        if lyrics_lines:
            all_words = []
            line_word_counts = []
            for ln in lyrics_lines:
                ws = [w for w in ln.strip().split() if w]
                if ws:
                    all_words.extend(ws)
                    line_word_counts.append(len(ws))
            n_notes = len(notes)
            n_words = max(1, len(all_words))
            word_spans = []
            for wi, w in enumerate(all_words):
                ni0 = min(n_notes - 1, int(round(wi * n_notes / n_words)))
                ni1 = min(n_notes, max(ni0 + 1, int(round((wi + 1) * n_notes / n_words))))
                s_t = notes[ni0]["start_sec"]
                e_t = notes[ni1 - 1]["start_sec"] + notes[ni1 - 1]["dur_sec"]
                word_spans.append((w, s_t, max(s_t + 0.12, e_t)))

            pos = 0
            line_objs = []
            for cnt in line_word_counts:
                seg = word_spans[pos:pos + cnt]
                pos += cnt
                if seg:
                    line_objs.append(seg)
        else:
            line_objs = []
            chunk = 8
            for i in range(0, len(notes), chunk):
                seg = [
                    (n["lyric"] or "♪", n["start_sec"], n["start_sec"] + n["dur_sec"])
                    for n in notes[i:i + chunk]
                ]
                line_objs.append(seg)

        for li, seg in enumerate(line_objs):
            line_start = seg[0][1]
            line_end = seg[-1][2]
            kf_parts = []
            for w, ws, we in seg:
                cs = max(10, int(round((we - ws) * 100)))
                kf_parts.append(f"{{\\kf{cs}}}{w}")
            top_line = " ".join(kf_parts)
            next_plain = " ".join(x[0] for x in line_objs[li + 1]) if li + 1 < len(line_objs) else ""
            if next_plain:
                full_txt = f"{{\\fad(120,120)}}{top_line}\\N{{\\r\\fs40\\c&H00E6E6E6&\\3c&H00000000&\\bord2.5\\shad1\\alpha&H20&}}{next_plain}"
            else:
                full_txt = f"{{\\fad(120,120)}}{top_line}"
            dialogues.append(f"Dialogue: 0,{fmt_ass_time(line_start)},{fmt_ass_time(line_end)},Karaoke,,0,0,0,,{full_txt}")
            timed_json.append({"start": round(line_start, 3), "end": round(line_end, 3), "text": full_txt})

    ass_out.write_text(header + "\n".join(dialogues) + "\n", encoding="utf-8")
    return timed_json

def main():
    ap = argparse.ArgumentParser(description="KONCAUHE PDF-to-Karaoke OMR Pipeline")
    ap.add_argument("--pdf", required=True, help="Duong dan tep PDF ban nhac")
    ap.add_argument("--pages", default="all", help="Trang ban nhac (vd: all, 46 hoac 50-51)")
    ap.add_argument("--title", required=True, help="Ten bai hat")
    ap.add_argument("--lyrics-file", default="", help="Tep loi K'Ho chuan khomain/SIL (tuy chon)")
    ap.add_argument("--bpm", type=float, default=None, help="Ep toc do BPM (bo trong se tu doc tu ban nhac)")
    ap.add_argument("--min-sec", type=float, default=0.0, help="Thoi luong toi thieu (mac dinh 305s)")
    ap.add_argument("--out-dir", required=True, help="Thu muc xuat ket qua")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sf2 = find_soundfont()

    pngs = render_pdf_pages(args.pdf, args.pages, out_dir)
    mxl_files = run_audiveris_omr(pngs, out_dir)
    score_data = extract_score_timeline(mxl_files, bpm_override=args.bpm)

    midi_path = out_dir / "karaoke_live_band.mid"
    total_sec, vocal_passes = build_live_band_midi(score_data, midi_path, min_seconds=args.min_sec)

    raw_wav = out_dir / "karaoke_raw.wav"
    master_m4a = out_dir / "karaoke_master_48k.m4a"
    run_cmd(["fluidsynth", "-ni", "-F", str(raw_wav), "-r", "48000", sf2, str(midi_path)])
    run_cmd([
        "ffmpeg", "-y", "-i", str(raw_wav),
        "-af", "highpass=f=35,acompressor=threshold=-16dB:ratio=2.5:attack=15:release=180,loudnorm=I=-14:TP=-1.0:LRA=9",
        "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "320k", str(master_m4a)
    ])

    lyrics_lines = []
    if args.lyrics_file and os.path.isfile(args.lyrics_file):
        lyrics_lines = [ln.strip() for ln in Path(args.lyrics_file).read_text(encoding="utf-8").splitlines() if ln.strip()]

    ass_path = out_dir / "karaoke_synced.ass"
    timed_json = build_exact_karaoke_ass(args.title, score_data["bpm"], vocal_passes, lyrics_lines, ass_path, total_duration_sec=total_sec)

    manifest = {
        "title": args.title,
        "source_pdf": str(Path(args.pdf).resolve()),
        "pages": args.pages,
        "key": score_data["key"],
        "time_signature": score_data["time_signature"],
        "bpm": score_data["bpm"],
        "duration_seconds": total_sec,
        "musicxml_files": [str(f) for f in mxl_files],
        "midi_file": str(midi_path),
        "audio_m4a": str(master_m4a),
        "ass_file": str(ass_path),
        "karaoke_lyrics_timed": timed_json,
    }
    manifest_path = out_dir / "karaoke_omr_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DONE_OMR_KARAOKE: {manifest_path} | key={score_data['key']} | ts={score_data['time_signature']} | bpm={score_data['bpm']} | dur={total_sec}s")


if __name__ == "__main__":
    main()
