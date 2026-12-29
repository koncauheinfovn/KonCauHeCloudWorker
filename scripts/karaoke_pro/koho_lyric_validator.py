"""Layer 3 — K'Ho Orthography Validator, Semantic Line Splitter & Independent 16:9 / 9:16 ASS Generator.

Mandatory rules:
- K'Ho khomain/SIL orthography: ñ/Ñ valid; reject tilde vowels (ã, õ, ũ, ẽ, ĩ).
- Semantic word-boundary line splitting: <= 36 chars/line (16:9) and <= 24 chars/line (9:16).
- Independent ASS per aspect ratio:
  * dark_ribbon_backdrop: false, BorderStyle: 1, WrapStyle: 2
  * \kf wipe #FFFFFF -> #FFD54F, Outline >= 4.5, Shadow >= 2.5
  * 0.85–1.0s lead-in, '● ● ●' countdown dots, TopCTA every ~60s
  * 16:9 (1920x1080): RowA y=790, RowB y=878
  * 9:16 (1080x1920): Alignment=2, MarginL/R=70, RowA y=1305, RowB y=1405
"""

import re
from typing import Iterable

INVALID_TILDE_VOWELS = set("ãõũẽĩÃÕŨẼĨ")
FORBIDDEN_CHANNEL_TERMS = ("độc giả", "dân tộc thiểu số", "dân tộc ít người", "người dân tộc", "đồng bào")


def validate_koho_lyrics(lines: Iterable[str]) -> list[str]:
    """Return list of orthography/policy violations (empty list = PASS)."""
    errors: list[str] = []
    for idx, line in enumerate(lines, 1):
        s = str(line or "").strip()
        bad_chars = [ch for ch in s if ch in INVALID_TILDE_VOWELS]
        if bad_chars:
            errors.append(f"Line {idx}: invalid tilde vowel(s) {sorted(set(bad_chars))} in '{s}'")
        low = s.lower()
        for bad_term in FORBIDDEN_CHANNEL_TERMS:
            if bad_term in low:
                errors.append(f"Line {idx}: forbidden term '{bad_term}'")
    return errors


def split_semantic_lines(text: str, max_chars: int) -> list[str]:
    """Split a K'Ho lyric sentence along word/punctuation boundaries without cutting words."""
    words = str(text or "").strip().split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _build_kf_line(text: str, dur_sec: float) -> str:
    words = text.strip().split()
    if not words:
        return ""
    total_cs = max(20, int(round(dur_sec * 100)))
    weights = [max(1, len(w)) for w in words]
    wsum = sum(weights)
    out = []
    used = 0
    for i, w in enumerate(words):
        cs = (total_cs - used) if i == len(words) - 1 else max(5, int(round(total_cs * weights[i] / wsum)))
        used += cs
        out.append(f"{{\\kf{cs}}}{w}")
    return " ".join(out)


def generate_ass_subtitles(
    timed_lines: list[dict],
    aspect: str,
    song_title: str,
    total_duration_sec: float,
    lead_in_sec: float = 0.9,
) -> str:
    """Generate clean independent 16:9 or 9:16 ASS file with RowA/RowB alternation, countdown dots, and TopCTA."""
    is_16 = aspect == "16:9"
    play_x, play_y = (1920, 1080) if is_16 else (1080, 1920)
    font_size = 64 if is_16 else 54
    margin_lr = 110 if is_16 else 70
    row_a_y, row_b_y = (790, 878) if is_16 else (1305, 1405)
    max_chars = 36 if is_16 else 24

    header = f"""[Script Info]
Title: {song_title} ({aspect})
ScriptType: v4.00+
PlayResX: {play_x}
PlayResY: {play_y}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KaraokeRow,Noto Sans,{font_size},&H004FD5FF,&H00FFFFFF,&H00120A04,&H80000000,-1,0,0,0,100,100,0,0,1,5.0,2.8,2,{margin_lr},{margin_lr},60,1
Style: Countdown,Noto Sans,{font_size - 10},&H004FD5FF,&H00FFFFFF,&H00120A04,&H80000000,-1,0,0,0,100,100,6,0,1,4.5,2.5,2,{margin_lr},{margin_lr},60,1
Style: TopCTA,Noto Sans,{34 if is_16 else 30},&H00FFFFFF,&H00FFFFFF,&H0018120B,&H80000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,8,60,60,34,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    prev_end = 0.0
    row_toggle = 0

    for item in timed_lines:
        raw_txt = str(item.get("text") or "").strip()
        if not raw_txt:
            continue
        st = float(item.get("start_sec") or 0.0)
        en = float(item.get("end_sec") or (st + 3.5))
        if en <= st + 0.2:
            en = st + 3.0

        # Insert ● ● ● countdown dots before entry after >= 4.0s instrumental gap
        if st - prev_end >= 4.0 and st >= 3.2:
            cd_y = row_a_y - (78 if is_16 else 72)
            for k, dots in enumerate(("● ● ●", "● ●", "●")):
                ds = st - (2.4 - k * 0.8)
                de = ds + 0.78
                events.append(
                    f"Dialogue: 2,{_fmt_ass_time(ds)},{_fmt_ass_time(de)},Countdown,,0,0,0,,{{\\an2\\pos({play_x//2},{cd_y})}}{dots}"
                )

        sub_lines = split_semantic_lines(raw_txt, max_chars)
        seg_dur = (en - st) / max(1, len(sub_lines))
        for j, sl in enumerate(sub_lines):
            lst = st + j * seg_dur
            len_ = lst + seg_dur
            disp_st = max(0.0, lst - lead_in_sec)
            lead_cs = max(0, int(round((lst - disp_st) * 100)))
            y_pos = row_a_y if (row_toggle % 2 == 0) else row_b_y
            row_toggle += 1
            kf_body = _build_kf_line(sl, seg_dur)
            lead_tag = f"{{\\k{lead_cs}}}" if lead_cs > 0 else ""
            events.append(
                f"Dialogue: 1,{_fmt_ass_time(disp_st)},{_fmt_ass_time(len_ + 0.15)},KaraokeRow,,0,0,0,,"
                f"{{\\an2\\pos({play_x//2},{y_pos})\\fad(180,150)}}{lead_tag}{kf_body}"
            )
        prev_end = en

    # TopCTA every ~60s (9s duration)
    cta_t = 55.0
    while cta_t + 12.0 < total_duration_sec:
        events.append(
            f"Dialogue: 3,{_fmt_ass_time(cta_t)},{_fmt_ass_time(cta_t + 9.0)},TopCTA,,0,0,0,,"
            f"{{\\fad(350,350)}}KONCAUHE.INFO.VN — Đăng ký kênh & Chia sẻ Thánh Ca Tiếng K'Ho"
        )
        cta_t += 60.0

    return header + "\n".join(events) + "\n"
