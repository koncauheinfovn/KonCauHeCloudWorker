"""Layer 1 & Gate 1 — Score Parser (MIDI / MusicXML) & Dynamic Vocal Range Transposition Analyzer.

Mandatory rules:
- NEVER blindly default Tone Nam / Tone Nữ to fixed semitone shifts without analyzing the melody's real pitch range.
- Reads verified MusicXML (.xml/.mxl) or MIDI (.mid) to compute exact min_midi, max_midi, tessitura, and key.
- Outputs a formal key-selection rationale report (score_report.json) for Gate 1 QA.
"""

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NOTE_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
STEP_TO_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
FIFTHS_MAJOR = {-5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F", 0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B"}
FIFTHS_MINOR = {-5: "Bbm", -4: "Fm", -3: "Cm", -2: "Gm", -1: "Dm", 0: "Am", 1: "Em", 2: "Bm", 3: "F#m", 4: "C#m", 5: "G#m"}

# Congregational vocal comfort targets (MIDI note numbers)
# Male (Baritone/Tenor unison): E3 (52) .. E4 (64), center A3 (57)
MALE_TARGET_MIN, MALE_TARGET_MAX, MALE_CENTER = 52, 64, 57.5
# Female (Alto/Mezzo unison): A3 (57) .. C5 (72), center E4 (64)
FEMALE_TARGET_MIN, FEMALE_TARGET_MAX, FEMALE_CENTER = 57, 72, 64.5


def midi_to_name(midi_num: int) -> str:
    octave = (midi_num // 12) - 1
    return f"{NOTE_NAMES[midi_num % 12]}{octave}"


def transpose_key_label(key_label: str, semitones: int) -> str:
    """Transpose key strings like 'Dm -> D' or 'G' cleanly by semitones."""
    if not key_label:
        return f"{semitones:+d}st"
    parts = [p.strip() for p in key_label.replace("→", "->").split("->")]
    out = []
    for p in parts:
        is_minor = p.endswith("m") and not p.endswith("dim")
        root = p[:-1] if is_minor else p
        root_norm = {"Db": "C#", "D#": "Eb", "Gb": "F#", "G#": "Ab", "A#": "Bb"}.get(root, root)
        if root_norm in NOTE_NAMES:
            idx = (NOTE_NAMES.index(root_norm) + semitones) % 12
            out.append(NOTE_NAMES[idx] + ("m" if is_minor else ""))
        else:
            out.append(p)
    return " → ".join(out)


def analyze_musicxml_range(xml_path: Path) -> dict:
    """Parse MusicXML (.xml or .mxl) to extract melody pitch range, key, and time signature."""
    xml_path = Path(xml_path)
    if xml_path.suffix.lower() == ".mxl":
        with zipfile.ZipFile(xml_path, "r") as zf:
            xml_names = [n for n in zf.namelist() if n.endswith(".xml") and "container" not in n.lower()]
            if not xml_names:
                raise ValueError(f"No MusicXML payload inside {xml_path}")
            root = ET.fromstring(zf.read(xml_names[0]))
    else:
        root = ET.parse(xml_path).getroot()

    pitches: list[int] = []
    fifths = 0
    mode = "major"
    beats, beat_type = 4, 4

    for key_el in root.iter("key"):
        f_el = key_el.find("fifths")
        m_el = key_el.find("mode")
        if f_el is not None and f_el.text:
            fifths = int(f_el.text.strip())
        if m_el is not None and m_el.text:
            mode = m_el.text.strip().lower()
        break

    for time_el in root.iter("time"):
        b_el = time_el.find("beats")
        bt_el = time_el.find("beat-type")
        if b_el is not None and bt_el is not None:
            beats, beat_type = int(b_el.text.strip()), int(bt_el.text.strip())
        break

    # Extract notes from Part 1 (lead vocal melody)
    parts = list(root.findall(".//part"))
    target_part = parts[0] if parts else root
    for note in target_part.iter("note"):
        if note.find("rest") is not None or note.find("chord") is not None:
            continue
        p = note.find("pitch")
        if p is None:
            continue
        step = (p.findtext("step") or "C").strip().upper()
        octave = int((p.findtext("octave") or "4").strip())
        alter = int(round(float((p.findtext("alter") or "0").strip())))
        midi_num = (octave + 1) * 12 + STEP_TO_PC.get(step, 0) + alter
        pitches.append(midi_num)

    if not pitches:
        raise ValueError(f"No melody pitches extracted from {xml_path}")

    key_name = (FIFTHS_MINOR if mode == "minor" else FIFTHS_MAJOR).get(fifths, "C")
    return {
        "source_type": "musicxml",
        "note_count": len(pitches),
        "min_midi": min(pitches),
        "max_midi": max(pitches),
        "mean_midi": round(sum(pitches) / len(pitches), 2),
        "min_note": midi_to_name(min(pitches)),
        "max_note": midi_to_name(max(pitches)),
        "span_semitones": max(pitches) - min(pitches),
        "original_key": key_name,
        "mode": mode,
        "time_signature": f"{beats}/{beat_type}",
    }


def compute_optimal_tone_shifts(
    min_midi: int,
    max_midi: int,
    mean_midi: float,
    original_key: str,
    min_shift: int = -5,
    max_shift: int = 5,
) -> dict:
    """Compute optimal Tone Nam & Tone Nữ shifts from real melody range (never blind fixed shifts)."""
    def _pick_shift(target_min: int, target_max: int, target_center: float, prefer_sign: int) -> tuple[int, str]:
        best_s = 0
        best_cost = 1e9
        for s in range(min_shift, max_shift + 1):
            if s == 0:
                continue  # Male/Female alternate tones must differ from Original Tone
            lo, hi, mid = min_midi + s, max_midi + s, mean_midi + s
            over_hi = max(0, hi - target_max)
            under_lo = max(0, target_min - lo)
            center_err = abs(mid - target_center)
            # Penalize exceeding vocal limits heavily, prefer modest shifts to keep timbral integrity
            cost = over_hi * 4.5 + under_lo * 4.0 + center_err * 0.9 + abs(s) * 0.25
            if prefer_sign < 0 and s > 0:
                cost += 1.5
            if prefer_sign > 0 and s < 0:
                cost += 1.5
            if cost < best_cost:
                best_cost = cost
                best_s = s
        new_lo, new_hi = midi_to_name(min_midi + best_s), midi_to_name(max_midi + best_s)
        rationale = (
            f"Dịch {best_s:+d} bán cung ({original_key} → {transpose_key_label(original_key, best_s)}) "
            f"đưa âm vực giai điệu về {new_lo}–{new_hi}, vừa khung thoải mái cho cộng đoàn."
        )
        return best_s, rationale

    male_shift, male_rationale = _pick_shift(MALE_TARGET_MIN, MALE_TARGET_MAX, MALE_CENTER, prefer_sign=-1)
    female_shift, female_rationale = _pick_shift(FEMALE_TARGET_MIN, FEMALE_TARGET_MAX, FEMALE_CENTER, prefer_sign=+1)

    return {
        "original_tone": {
            "key": original_key,
            "semitones": 0,
            "range": f"{midi_to_name(min_midi)}–{midi_to_name(max_midi)}",
        },
        "male_tone": {
            "key": transpose_key_label(original_key, male_shift),
            "semitones": male_shift,
            "range": f"{midi_to_name(min_midi + male_shift)}–{midi_to_name(max_midi + male_shift)}",
            "rationale": male_rationale,
        },
        "female_tone": {
            "key": transpose_key_label(original_key, female_shift),
            "semitones": female_shift,
            "range": f"{midi_to_name(min_midi + female_shift)}–{midi_to_name(max_midi + female_shift)}",
            "rationale": female_rationale,
        },
    }


def build_score_report(
    song_title: str,
    composer: str,
    original_key: str,
    tempo_bpm: float,
    time_sig: str,
    min_midi: int,
    max_midi: int,
    mean_midi: float,
    omr_musicxml_verified: bool,
    pdf_source_name: str,
    pdf_page: int,
) -> dict:
    """Build Gate 1 score_report.json with full vocal range analysis and key selection rationale."""
    tones = compute_optimal_tone_shifts(min_midi, max_midi, mean_midi, original_key)
    return {
        "song_title": song_title,
        "composer": composer,
        "pdf_source_name": pdf_source_name,
        "pdf_page": pdf_page,
        "omr_musicxml_verified": bool(omr_musicxml_verified),
        "tempo_bpm": tempo_bpm,
        "time_signature": time_sig,
        "melody_analysis": {
            "min_midi": min_midi,
            "max_midi": max_midi,
            "mean_midi": mean_midi,
            "range_notes": f"{midi_to_name(min_midi)}–{midi_to_name(max_midi)}",
            "span_semitones": max_midi - min_midi,
        },
        "tone_selection_report": tones,
    }
