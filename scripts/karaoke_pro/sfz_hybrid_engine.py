from __future__ import annotations
import base64, gzip, io, json, math, os, re, subprocess, wave, zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import mido, numpy as np

SR = 48000
DRIVE_SFZ_PACKS = {
    "gemini": ("1XpbdN9fTBSIHgVAd9V4VBvWm3B4w-ujh", "KONCAUHE_TAYNGUYEN_GEMINI_SFZ_V1.zip"),
    "cc0": ("17gLbk1h33GqcRgH0EN5Rb2WH4NYLY7Sq", "KONCAUHE_CC0_OPENSOURCE_SFZ_V1.zip"),
}
CACHE_DIR = Path(os.environ.get("KONCAUHE_SFZ_CACHE", "/tmp/koncauhe_sfz_cache"))

def _load_drive_service():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
    except Exception:
        return None
    raw = (os.environ.get("GOOGLE_DRIVE_TOKEN_JSON") or os.environ.get("GDRIVE_TOKEN_JSON") or "").strip()
    if not raw and os.environ.get("KCH_TOKEN_DRIVE_B64"):
        b = base64.b64decode(os.environ["KCH_TOKEN_DRIVE_B64"])
        raw = gzip.decompress(b).decode("utf-8") if b[:2] == b"\x1f\x8b" else b.decode("utf-8")
    if not raw:
        return None
    creds = Credentials.from_authorized_user_info(json.loads(raw))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)

def ensure_sfz_packs(cache_dir: Path = CACHE_DIR) -> Optional[Path]:
    g_dir, c_dir = cache_dir / "gemini", cache_dir / "cc0"
    if (g_dir / "01_Sao_Bau_Pre.sfz").exists() and (c_dir / "VCSL_Dan_Tranh_CC0.sfz").exists():
        return cache_dir
    repo_sfz = Path(__file__).resolve().parents[2] / "soundfonts" / "sfz_cache"
    if (repo_sfz / "gemini" / "01_Sao_Bau_Pre.sfz").exists():
        return repo_sfz
    drive = _load_drive_service()
    if drive is None:
        return None
    from googleapiclient.http import MediaIoBaseDownload
    cache_dir.mkdir(parents=True, exist_ok=True)
    for sub, (fid, fname) in DRIVE_SFZ_PACKS.items():
        tdir, zp = cache_dir / sub, cache_dir / fname
        if not zp.exists():
            buf = io.BytesIO()
            dl = MediaIoBaseDownload(buf, drive.files().get_media(fileId=fid))
            done = False
            while not done:
                _, done = dl.next_chunk()
            zp.write_bytes(buf.getvalue())
        tdir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zp) as zf:
            zf.extractall(tdir)
    return cache_dir if (g_dir / "01_Sao_Bau_Pre.sfz").exists() else None

def _load_flac_mono(path: Path) -> np.ndarray:
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"])
    arr = np.frombuffer(raw, dtype=np.float32).copy()
    pk = float(np.max(np.abs(arr))) if len(arr) else 1.0
    return arr / pk if pk > 1e-6 else arr

class SFZSampler:
    def __init__(self, sfz_path: Path):
        self.base_dir, self.regions, self._cache = sfz_path.parent, [], {}
        self.attack, self.release = 0.012, 0.35
        txt = sfz_path.read_text(encoding="utf-8", errors="ignore")
        if ma := re.search(r"ampeg_attack=([\d\.]+)", txt): self.attack = min(0.12, float(ma.group(1)))
        if mr := re.search(r"ampeg_release=([\d\.]+)", txt): self.release = min(1.2, float(mr.group(1)))
        for blk in re.split(r"(?=<region>)", txt):
            if not blk.startswith("<region>"): continue
            ms = re.search(r"sample=([^\s]+)", blk)
            if not ms: continue
            fp = self.base_dir / ms.group(1).replace("\\", "/")
            if not fp.exists(): continue
            pk = int(m.group(1)) if (m := re.search(r"pitch_keycenter=(\d+)", blk)) else 60
            lo = int(m.group(1)) if (m := re.search(r"lokey=(\d+)", blk)) else 0
            hi = int(m.group(1)) if (m := re.search(r"hikey=(\d+)", blk)) else 127
            self.regions.append({"path": fp, "pk": pk, "lo": lo, "hi": hi})

    def render_note(self, midi_note: int, dur_sec: float, vel: float = 0.85) -> np.ndarray:
        if not self.regions: return np.zeros(0, dtype=np.float32)
        reg = next((r for r in self.regions if r["lo"] <= midi_note <= r["hi"]), None) or min(self.regions, key=lambda r: abs(r["pk"] - midi_note))
        src = self._cache.setdefault(reg["path"], _load_flac_mono(reg["path"]))
        if len(src) < 16: return np.zeros(0, dtype=np.float32)
        ratio = 2.0 ** ((midi_note - reg["pk"]) / 12.0)
        idx = np.arange(max(int((dur_sec + min(self.release, 0.75)) * SR), int(0.06 * SR)), dtype=np.float64) * ratio
        vlen = int(np.searchsorted(idx, len(src) - 1.001))
        if vlen <= 0: return np.zeros(0, dtype=np.float32)
        idx = idx[:vlen]
        i0 = idx.astype(np.int32)
        frac = (idx - i0).astype(np.float32)
        y = src[i0] * (1.0 - frac) + src[i0 + 1] * frac
        n = len(y)
        env = np.ones(n, dtype=np.float32)
        atk = min(int(self.attack * SR), n // 3)
        if atk > 1: env[:atk] = np.linspace(0.0, 1.0, atk, dtype=np.float32)
        ne = min(int(dur_sec * SR), n)
        if n - ne > 1: env[ne:] = np.linspace(1.0, 0.0, n - ne, dtype=np.float32) ** 1.4
        return (y * env * vel).astype(np.float32)

def _extract_midi_notes(mid_path: Path) -> List[Tuple[int, int, float, float, float]]:
    mid = mido.MidiFile(str(mid_path))
    active, notes, t = {}, [], 0.0
    for msg in mid:
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            active[(msg.channel, msg.note)] = (t, msg.velocity / 127.0)
        elif msg.type in ("note_off", "note_on") and (msg.channel, msg.note) in active:
            st, vel = active.pop((msg.channel, msg.note))
            notes.append((msg.channel, msg.note, st, max(0.05, t - st), vel))
    for (ch, nt), (st, vel) in active.items():
        notes.append((ch, nt, st, 0.5, vel))
    return notes

def _mix_mono(bl: np.ndarray, br: np.ndarray, mono: np.ndarray, start_sec: float, gain: float, pan: float) -> None:
    if len(mono) == 0: return
    st = int(round(start_sec * SR))
    if st < 0 or st >= len(bl): return
    ed = min(st + len(mono), len(bl))
    seg = mono[: ed - st] * gain
    ang = (pan + 1.0) * (math.pi / 4.0)
    bl[st:ed] += seg * math.cos(ang)
    br[st:ed] += seg * math.sin(ang)

def render_sfz_taynguyen_stem(lead_mid: Path, harmony_mid: Path, total_duration_sec: float, wav_out: Path) -> Optional[Path]:
    sfz_root = ensure_sfz_packs()
    if sfz_root is None: return None
    sao = SFZSampler(sfz_root / "gemini" / "01_Sao_Bau_Pre.sfz")
    goong = SFZSampler(sfz_root / "gemini" / "02_Dan_Goong.sfz")
    trung = SFZSampler(sfz_root / "gemini" / "03_Dan_Trung.sfz")
    kni = SFZSampler(sfz_root / "gemini" / "04_Dan_Kni.sfz")
    khen = SFZSampler(sfz_root / "gemini" / "05_Khen_Bau_Mboat.sfz")
    dantranh = SFZSampler(sfz_root / "cc0" / "VCSL_Dan_Tranh_CC0.sfz")
    ns = int(round(max(total_duration_sec, 1.0) * SR))
    bl, br = np.zeros(ns, dtype=np.float32), np.zeros(ns, dtype=np.float32)
    for idx, (_ch, note, st, dur, vel) in enumerate(_extract_midi_notes(lead_mid)):
        _mix_mono(bl, br, sao.render_note(note, dur, vel), st, 0.92, 0.0)
        if dur >= 0.75 and idx % 3 == 0:
            _mix_mono(bl, br, kni.render_note(note, dur * 1.05, vel * 0.55), st + 0.02, 0.30, -0.28)
    for idx, (ch, note, st, dur, vel) in enumerate(_extract_midi_notes(harmony_mid)):
        if ch == 9: continue
        if dur >= 1.2:
            _mix_mono(bl, br, khen.render_note(note, dur, vel * 0.45), st, 0.22, -0.15)
        elif note >= 64 and idx % 2 == 0:
            _mix_mono(bl, br, trung.render_note(note, min(dur, 0.45), vel * 0.65), st, 0.26, 0.42)
            _mix_mono(bl, br, dantranh.render_note(note, dur * 1.2, vel * 0.55), st, 0.24, 0.30)
        else:
            _mix_mono(bl, br, goong.render_note(note, dur * 1.1, vel * 0.70), st, 0.30, -0.34)
    pk = max(float(np.max(np.abs(bl))), float(np.max(np.abs(br))), 1e-6)
    sc = 0.85 / pk if pk > 0.85 else 1.0
    st_arr = np.empty((ns, 2), dtype=np.int16)
    st_arr[:, 0] = np.clip(bl * sc * 32767.0, -32768, 32767).astype(np.int16)
    st_arr[:, 1] = np.clip(br * sc * 32767.0, -32768, 32767).astype(np.int16)
    wav_out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_out), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(st_arr.tobytes())
    return wav_out
