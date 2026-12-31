#!/usr/bin/env python3
"""KONCAUHE 44-Purpose Studio BGM Library Generator, Drive Uploader & CSDL Registry.

Generates 44 distinct, broadcast-grade 48kHz stereo 256kbps AAC BGM tracks
(KCH-BGM-01-ST .. KCH-BGM-44-VS), uploads them to Google Drive folder 00_BGM_44_PURPOSES,
and writes PURPOSE_BGM_CATALOG_44.json (indexed by bgm_id & purpose_code) to Drive + GitHub.
"""

import base64
import gzip
import json
import os
import random
import shutil
import struct
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload

BRAND_FOLDER_ID = "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY"
BGM_44_FOLDER_ID = "1CoWqGksPHTjjdr9NI6AOIXRRYlZWul_6"
QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
ROOT_DIR = Path(__file__).resolve().parent.parent

SCALES = {
    "pent_maj": [0, 2, 4, 7, 9],
    "pent_min": [0, 3, 5, 7, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "hirajoshi": [0, 2, 3, 7, 8],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
}

# (code, name_vi, group, bpm, root_midi, scale, pad_prog, lead_prog, bass_prog, lpf_hz, sfx_style, preset)
PURPOSES_44 = [
    ("ST", "Ke chuyen & Tu lieu (Catholic Tay Nguyen)", "Story", 68, 62, "pent_maj", 49, 46, 42, 3600, "gong_tay_nguyen", "KB+SB"),
    ("RD", "Doc bai Forum / Thread", "Story", 78, 60, "dorian", 88, 4, 33, 3800, "soft_pop", "SS+KH"),
    ("CP", "Kinh di & Pha an", "Story", 58, 57, "minor", 95, 42, 43, 2800, "dark_drone_hit", "VFX+KB+TW"),
    ("BG", "Tieu su & Ho so", "Story", 72, 65, "major", 48, 0, 42, 3800, "soft_chime", "KB+SB"),
    ("SR", "Tom tat Sach / Phim / Blog", "Story", 88, 67, "major", 89, 24, 32, 4000, "page_turn", "PIP+KB"),
    ("CM", "Truyen tranh / Manga / Webtoon", "Story", 94, 64, "hirajoshi", 49, 107, 43, 4200, "subtle_whoosh", "PNL+KH"),
    ("CT", "Hoi thoai / Tin nhan gia lap", "Story", 96, 60, "pent_maj", 88, 5, 33, 4000, "msg_ping", "SS+CHT+KH"),
    ("FL", "Van hoc, Tho & Thu tin", "Story", 64, 62, "dorian", 49, 24, 42, 3400, "soft_chime", "XF+KB+SCR"),
    ("TH", "Lich su & Dia ly ban do", "Story", 76, 62, "pent_min", 48, 73, 43, 3800, "gong_tay_nguyen", "P25D+CRN+LT"),
    ("VR", "Su that thu vi & Viral", "Social", 112, 67, "mixolydian", 90, 12, 34, 4400, "subtle_whoosh", "KB+KH"),
    ("QT", "Trich dan & Dong luc", "Social", 66, 60, "lydian", 91, 0, 42, 3500, "soft_chime", "AMB+TW"),
    ("NL", "Tin tuc & Liet ke", "Social", 108, 64, "major", 88, 4, 33, 4200, "news_tick", "LPB+KB"),
    ("MM", "Hai huoc & Che anh", "Social", 116, 67, "mixolydian", 45, 13, 32, 4500, "soft_pop", "HC+BP+TW"),
    ("SC", "Cat Highlight / Teaser xa hoi", "Social", 118, 69, "minor", 90, 81, 38, 4400, "subtle_whoosh", "BP+KH+VFX"),
    ("WR", "Tong ket nam / Nhin lai", "Social", 92, 65, "lydian", 89, 4, 33, 4000, "soft_chime", "XF+STK+AMB"),
    ("EV", "Su kien, Thiep moi & Ky niem", "Social", 84, 60, "major", 48, 46, 42, 3900, "bell_bright", "XF+STK+AMB"),
    ("AS", "Chiem tinh, Tu vi & Tarot", "Social", 66, 64, "dorian", 94, 8, 43, 3400, "crystal_chime", "SB+STK+TW"),
    ("PC", "Podcast & Sach noi", "Audio", 74, 62, "pent_maj", 89, 4, 32, 3400, "soft_chime", "PIP+AG"),
    ("MV", "Nhac & Loi bai hat", "Audio", 82, 60, "major", 49, 0, 33, 4200, "none", "AMB+AG"),
    ("RL", "Thu gian & Doc cham", "Audio", 56, 65, "lydian", 95, 46, 42, 2900, "soft_chime", "AMB+SCR"),
    ("AU", "ASMR & Soundscape", "Audio", 52, 60, "pent_maj", 94, 108, 43, 2700, "nature_chime", "SPC+AMB"),
    ("NR", "Ban tin Radio, Thoi tiet & Thi truong", "Audio", 100, 62, "major", 88, 11, 33, 4100, "news_tick", "PIP+LT+CAP"),
    ("MT", "Thien dan, Khang dinh & Kinh tung", "Audio", 54, 62, "pent_maj", 52, 73, 42, 3100, "meditation_bell", "SB+SPC+TW"),
    ("QZ", "Do vui & Trac nghiem", "Edu", 110, 67, "major", 88, 12, 33, 4300, "quiz_ding", "QZ+TMR+FCV"),
    ("FC", "Hoc ngoai ngu & Flashcard", "Edu", 90, 64, "pent_maj", 89, 108, 32, 4000, "soft_pop", "STK+TMR+FCV"),
    ("EX", "Giai thich & Huong dan", "Edu", 98, 60, "major", 88, 25, 33, 4100, "ui_click", "SS+LPB"),
    ("CD", "Tutorial Lap trinh", "Edu", 86, 57, "dorian", 90, 4, 38, 3700, "ui_click", "SS+COD+LPB"),
    ("MA", "Toan hoc, Vat ly & Mo phong", "Edu", 80, 62, "lydian", 91, 11, 42, 3900, "soft_chime", "PIP+EQ+ANN"),
    ("KI", "Thieu nhi & Truyen ngu tre em", "Edu", 84, 67, "pent_maj", 89, 10, 32, 4000, "bell_bright", "SB+SM+SUB"),
    ("SP", "The thao & Bang diem", "Edu", 122, 64, "mixolydian", 61, 48, 34, 4600, "subtle_whoosh", "LT+CHR+SUB"),
    ("MD", "Suc khoe & Bai tap", "Edu", 124, 60, "minor", 90, 81, 38, 4500, "timer_beep", "SS+TMR+LPB"),
    ("AD", "Quang cao & TMDT", "Biz", 114, 65, "major", 90, 12, 34, 4500, "subtle_whoosh", "CLG+KB+PRD"),
    ("RE", "Bat dong san & Danh muc", "Biz", 88, 62, "lydian", 89, 4, 32, 3900, "soft_chime", "KB+CLG+LT"),
    ("SL", "Thuyet trinh & Bao cao", "Biz", 92, 60, "major", 88, 0, 33, 3900, "page_turn", "PIP+LPB"),
    ("DV", "Truc quan hoa du lieu", "Biz", 106, 64, "dorian", 90, 11, 38, 4200, "ui_click", "LPB+CHR+KT"),
    ("CH", "Cap nhat phan mem", "Biz", 102, 62, "mixolydian", 90, 5, 38, 4200, "ui_click", "MKP+ANN+LT"),
    ("FN", "Tai chinh, Chung khoan & Crypto", "Biz", 100, 57, "dorian", 49, 0, 33, 4000, "news_tick", "EQ+CHR+LT"),
    ("TR", "Du lich & Lich trinh", "Biz", 96, 67, "pent_maj", 89, 75, 32, 4100, "soft_chime", "CRN+KB+LT"),
    ("RC", "Cong thuc nau an", "Biz", 104, 65, "major", 45, 24, 32, 4200, "soft_pop", "SS+TMR+LPB"),
    ("JB", "Tuyen dung & Portfolio", "Biz", 94, 60, "major", 89, 0, 33, 4000, "soft_chime", "KB+CLG+LT"),
    ("AV", "MC ao / Nhan vat AI noi", "Biz", 88, 62, "major", 88, 4, 32, 3600, "ui_click", "SS+LS+ANN"),
    ("LG", "Phap ly, Chinh sach & Noi bo", "Biz", 72, 60, "dorian", 48, 0, 42, 3500, "page_turn", "PIP+MKP+SUB"),
    ("DB", "Da ngon ngu & Phu de cung", "Biz", 82, 65, "pent_maj", 89, 24, 32, 3700, "soft_chime", "XF+AG+SUB"),
    ("VS", "So sanh doi chieu", "Biz", 102, 64, "mixolydian", 88, 12, 33, 4100, "ui_click", "SS+CHR+PRD"),
]


def ensure_fluidsynth_and_sf2() -> str:
    sf2_candidates = (
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2",
        "/usr/share/sounds/sf2/default-GM.sf2",
        "/usr/share/sounds/sf2/TimGM6mb.sf2",
    )
    sf2 = next((c for c in sf2_candidates if Path(c).exists()), "")
    if not shutil.which("fluidsynth") or not sf2:
        print("[44-BGM] Installing fluidsynth & fluid-soundfont-gm...", flush=True)
        subprocess.run(["sudo", "apt-get", "update", "-qq"], check=False)
        subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "fluidsynth", "fluid-soundfont-gm"], check=True)
        sf2 = next((c for c in sf2_candidates if Path(c).exists()), "")
    if not sf2:
        raise FileNotFoundError("No GM SoundFont (.sf2) found after apt-get install.")
    return sf2


def _vlq(n: int) -> bytes:
    n = max(0, int(n))
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _encode_track(events: list[tuple[int, bytes]]) -> bytes:
    events.sort(key=lambda x: x[0])
    buf = bytearray()
    last_t = 0
    for t, msg in events:
        dt = max(0, t - last_t)
        last_t = t
        buf.extend(_vlq(dt))
        buf.extend(msg)
    buf.extend(_vlq(0) + b"\xff\x2f\x00")
    return b"MTrk" + struct.pack(">I", len(buf)) + bytes(buf)


def write_purpose_midi(out_mid: Path, spec: tuple, idx: int, target_sec: float = 96.0) -> None:
    code, _name, _grp, bpm, root, scale_name, pad_prog, lead_prog, bass_prog, _lpf, _sfx, _preset = spec
    rng = random.Random(f"KONCAUHE_44BGM_{idx:02d}_{code}")
    tpq = 480
    us_per_beat = int(round(60_000_000 / bpm))
    scale = SCALES[scale_name]
    total_beats = int(round(target_sec * bpm / 60.0))
    bars = max(16, (total_beats // 4) * 4 // 4)

    prog_choices = [[0, 3, 4, 0], [0, 2, 3, 4], [0, 4, 2, 3], [0, 3, 1, 4]]
    chords = prog_choices[idx % len(prog_choices)]

    t0 = [(0, b"\xff\x51\x03" + us_per_beat.to_bytes(3, "big"))]
    t_pad = [(0, bytes([0xC0, pad_prog & 0x7F])), (0, bytes([0xB0, 7, 72])), (0, bytes([0xB0, 91, 65]))]
    t_lead = [(0, bytes([0xC1, lead_prog & 0x7F])), (0, bytes([0xB1, 7, 82])), (0, bytes([0xB1, 91, 55]))]
    t_bass = [(0, bytes([0xC2, bass_prog & 0x7F])), (0, bytes([0xB2, 7, 68])), (0, bytes([0xB2, 91, 30]))]

    def scale_note(deg: int, oct_shift: int = 0) -> int:
        oct_extra, rem = divmod(deg, len(scale))
        n = root + scale[rem] + 12 * (oct_extra + oct_shift)
        return max(36, min(88, n))

    motif_steps = [rng.choice([0, 1, 2, 3, 4, None, 2, 1]) for _ in range(16)]

    for bar in range(bars):
        deg = chords[bar % len(chords)]
        bar_start = bar * 4 * tpq
        bar_len = 4 * tpq

        for pn in (scale_note(deg, 0), scale_note(deg + 2, 0), scale_note(deg + 4, 0)):
            t_pad.append((bar_start, bytes([0x90, pn, 46])))
            t_pad.append((bar_start + bar_len - 40, bytes([0x80, pn, 0])))

        b1 = scale_note(deg, -1)
        b2 = scale_note(deg + 3, -1)
        t_bass.append((bar_start, bytes([0x92, b1, 54])))
        t_bass.append((bar_start + 2 * tpq - 30, bytes([0x82, b1, 0])))
        t_bass.append((bar_start + 2 * tpq, bytes([0x92, b2, 48])))
        t_bass.append((bar_start + bar_len - 30, bytes([0x82, b2, 0])))

        phrase_mod = bar % 4
        for step in range(4):
            m_deg = motif_steps[(phrase_mod * 4 + step) % len(motif_steps)]
            if m_deg is None:
                continue
            note_t = bar_start + step * tpq + (tpq // 2 if (bar % 2 == 1 and step == 3) else 0)
            note_n = scale_note(deg + m_deg, 1 if step % 2 == 0 else 0)
            vel = 52 + rng.randint(-6, 8)
            dur = int(tpq * (1.2 if step == 0 else 0.85))
            t_lead.append((note_t, bytes([0x91, note_n, vel])))
            t_lead.append((note_t + dur, bytes([0x81, note_n, 0])))

    tracks = [_encode_track(t0), _encode_track(t_pad), _encode_track(t_lead), _encode_track(t_bass)]
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), tpq)
    out_mid.write_bytes(header + b"".join(tracks))


def _load_drive_token() -> dict:
    for key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON"):
        raw = (os.environ.get(key) or "").strip()
        if raw.startswith("{"):
            return json.loads(raw)
    b64 = (os.environ.get("KCH_TOKEN_DRIVE_B64") or "").strip()
    if b64:
        raw_bytes = base64.b64decode(b64)
        try:
            raw_bytes = gzip.decompress(raw_bytes)
        except Exception:
            pass
        return json.loads(raw_bytes.decode("utf-8"))
    raise RuntimeError("Missing Google Drive OAuth token.")


def build_drive():
    creds = Credentials.from_authorized_user_info(_load_drive_token())
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def upsert_drive_file(drive, parent_id: str, name: str, local_path: Path, mime_type: str) -> str:
    q = f"'{parent_id}' in parents and name='{name}' and trashed=false"
    found = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
    media = MediaFileUpload(str(local_path), mimetype=mime_type, resumable=True)
    if found:
        fid = found[0]["id"]
        drive.files().update(fileId=fid, media_body=media).execute()
        return fid
    res = drive.files().create(body={"name": name, "parents": [parent_id]}, media_body=media, fields="id").execute()
    return res["id"]


def upsert_drive_json(drive, parent_id: str, name: str, payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    q = f"'{parent_id}' in parents and name='{name}' and trashed=false"
    found = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
    media = MediaInMemoryUpload(raw, mimetype="application/json", resumable=False)
    if found:
        fid = found[0]["id"]
        drive.files().update(fileId=fid, media_body=media).execute()
        return fid
    res = drive.files().create(body={"name": name, "parents": [parent_id]}, media_body=media, fields="id").execute()
    return res["id"]


def main() -> None:
    sf2 = ensure_fluidsynth_and_sf2()
    drive = build_drive()
    print(f"[44-BGM] Using SoundFont: {sf2}", flush=True)
    by_purpose: dict[str, dict] = {}
    by_bgm_id: dict[str, dict] = {}

    with tempfile.TemporaryDirectory(prefix="kch_44bgm_") as td:
        td_p = Path(td)
        for idx, spec in enumerate(PURPOSES_44, 1):
            code, name_vi, grp, bpm, root, scale_name, pad_prog, lead_prog, bass_prog, lpf_hz, sfx_style, preset = spec
            bgm_id = f"KCH-BGM-{idx:02d}-{code}"
            fname = f"{bgm_id}_48K_256K.m4a"
            mid_p = td_p / f"{bgm_id}.mid"
            wav_p = td_p / f"{bgm_id}.wav"
            m4a_p = td_p / fname

            write_purpose_midi(mid_p, spec, idx, target_sec=96.0)
            subprocess.run(
                ["fluidsynth", "-ni", "-g", "0.65", "-r", "48000", "-F", str(wav_p), sf2, str(mid_p)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            af = (
                f"highpass=f=35,lowpass=f={lpf_hz},"
                "aecho=0.8:0.88:55|90:0.18|0.12,"
                "afade=t=in:st=0:d=2.0,afade=t=out:st=91:d=3.0,"
                "loudnorm=I=-22:TP=-2.0:LRA=9,alimiter=limit=0.90"
            )
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(wav_p), "-t", "94", "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "256k", str(m4a_p)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            fid = upsert_drive_file(drive, BGM_44_FOLDER_ID, fname, m4a_p, "audio/mp4")
            entry = {
                "bgm_id": bgm_id,
                "index": idx,
                "purpose_code": code,
                "name_vi": name_vi,
                "group": grp,
                "filename": fname,
                "drive_file_id": fid,
                "drive_url": f"https://drive.google.com/file/d/{fid}/view?usp=drivesdk",
                "bpm": bpm,
                "scale": scale_name,
                "lpf_hz": lpf_hz,
                "sfx_style": sfx_style,
                "default_render_preset": preset,
                "reusable": True,
            }
            by_purpose[code] = entry
            by_bgm_id[bgm_id] = entry
            print(f"[44-BGM] {idx:02d}/44 {bgm_id} -> {fname} (id={fid})", flush=True)
            wav_p.unlink(missing_ok=True)
            mid_p.unlink(missing_ok=True)

    now_vn = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S +07:00")
    catalog = {
        "schema_version": "KONCAUHE_44_PURPOSE_BGM_CATALOG_V2",
        "updated_at_vn": now_vn,
        "drive_folder_id": BGM_44_FOLDER_ID,
        "drive_folder_url": f"https://drive.google.com/drive/folders/{BGM_44_FOLDER_ID}",
        "total_purposes": len(by_purpose),
        "strict_audiostory_karaoke_isolation": True,
        "purposes": by_purpose,
        "by_bgm_id": by_bgm_id,
    }
    cfg_path = ROOT_DIR / "config" / "purpose_bgm_catalog.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    q_id = upsert_drive_json(drive, QUEUE_FOLDER_ID, "PURPOSE_BGM_CATALOG_44.json", catalog)
    b_id = upsert_drive_json(drive, BRAND_FOLDER_ID, "PURPOSE_BGM_CATALOG_44.json", catalog)
    print(f"[44-BGM DONE] Uploaded 44 tracks + catalog (queue={q_id}, brand={b_id})", flush=True)


if __name__ == "__main__":
    main()
