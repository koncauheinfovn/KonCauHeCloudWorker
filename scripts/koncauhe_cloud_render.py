#!/usr/bin/env python3
"""KONCAUHE Clean Cloud Render Engine v3 (FFmpeg-Only — Continuous Ken Burns, Xfade, Gong SFX & Auto-Ducking BGM).

Strict responsibility separation:
- Gemini prepares 100% of verified scripts, 16:9 & 9:16 images, voice/music audio, ASS lyrics, and posts on Drive.
- GitHub Actions performs ONLY resilient Drive download -> FFmpeg Full HD 16:9 & 9:16 assembly -> Drive upload.
- Continuous Ken Burns motion across 100% of every scene duration + smooth xfade dissolve transitions (AudioStory & Karaoke).
- AudioStory mixes continuous low-passed Central Highlands BGM with voice-driven auto-ducking (sidechaincompress)
  and audible Gong SFX at every scene transition and pre-outro closing beat.
- Supports per-scene prebuilt WAVs AND master audio auto-slicing (explicit start_sec/end_sec or proportional text split).
- Supports AudioStory, Render Now, Yalyau, and Karaoke (inline or Drive ASS + pulsing circular logo + Instrumental 16:9).
"""

import argparse
import base64
import gzip
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# === Canonical Google Drive Folders & Official Brand Asset Defaults ===
BRAND_FOLDER_ID = "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY"
QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
YT_FOLDER_ID = "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"
FB_FOLDER_ID = "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"
POSTS_FOLDER_ID = "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT"

DEFAULT_BRAND_IDS = {
    "intro_16x9": "16soMowERg-tN7K8sXY8BwqUFpUzFekmY",
    "intro_9x16": "1HqRCgCCUUxFFHJRNfT6Qd5E-BoeM8i9-",
    "outro_16x9": "14Du3MwWQ8VZqaBvxDTL6b26jazmA9HSn",
    "outro_9x16": "1KbODz4vKvIME64AdM6QlDKAJA_t9eZZL",
    "bgm": "159J9w-F9PCVXOmVg4ImS73V8PmXdYChM",
    "gong": "13I2UvqPbKWVQecxWGbapqRWIkNUjfsoq",
    "logo": "1Xcj1Dy5WpXFMqamROdIDCmPbONKXTZ-N",
}

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

RETRY_EXCS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, ssl.SSLError, OSError)


@dataclass(frozen=True)
class MotionConfig:
    fps: int = 30
    zoom_min: float = 1.00
    zoom_max: float = 1.08
    overscan: float = 1.15
    xfade_sec: float = 1.2
    xfade_transition: str = "dissolve"
    enable_ken_burns: bool = True

    @classmethod
    def from_job(cls, vc: dict) -> "MotionConfig":
        if not isinstance(vc, dict):
            return cls()
        return cls(
            fps=max(24, min(60, int(vc.get("fps") or 30))),
            zoom_min=float(vc.get("ken_burns_zoom_min") or 1.00),
            zoom_max=float(vc.get("ken_burns_zoom_max") or 1.08),
            overscan=float(vc.get("ken_burns_overscan") or 1.15),
            xfade_sec=max(0.4, min(2.5, float(vc.get("crossfade_sec") or vc.get("xfade_sec") or 1.2))),
            xfade_transition=str(vc.get("transition_style") or "dissolve").strip() or "dissolve",
            enable_ken_burns=bool(vc.get("ken_burns", True)),
        )


try:
    from scripts.audiostory_audio_engine import (
        AudioStoryBroadcastConfig,
        compute_synced_scene_durations,
        master_audiostory_audio,
        prepare_intact_voice_track,
        validate_audio_quality,
        wrap_audiostory_single_pass,
    )
except ImportError:
    from audiostory_audio_engine import (
        AudioStoryBroadcastConfig,
        compute_synced_scene_durations,
        master_audiostory_audio,
        prepare_intact_voice_track,
        validate_audio_quality,
        wrap_audiostory_single_pass,
    )

AudioMixConfig = AudioStoryBroadcastConfig


def _ascii_slug(text: str, max_len: int = 72) -> str:
    norm = unicodedata.normalize("NFKD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    clean = "".join(ch for ch in norm if not unicodedata.combining(ch))
    clean = re.sub(r"[^A-Za-z0-9]+", "_", clean).strip("_")
    return (clean[:max_len].strip("_") or "KONCAUHE_VIDEO")


def sanitize_display_title(title: str) -> str:
    """Remove accidental duplicate episode prefixes like 'Kỳ 31: Kỳ 31:'."""
    t = str(title or "").strip()
    t = re.sub(r"^(Kỳ\s+\d+\s*[:|\-]\s*)\1+", r"\1", t, flags=re.IGNORECASE)
    return t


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
    for local_path in (ROOT_DIR / "token_drive_sheets.json", Path("/home/its/KonCauHeAuto/token_drive_sheets.json")):
        if local_path.exists():
            return json.loads(local_path.read_text(encoding="utf-8"))
    raise RuntimeError("Missing Google Drive OAuth token in environment.")


def build_drive_service():
    creds = Credentials.from_authorized_user_info(_load_drive_token())
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def drive_download(drive, file_id: str, dest: Path, min_bytes: int = 100) -> bool:
    fid = str(file_id or "").strip()
    if not fid:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, 5):
        try:
            req = drive.files().get_media(fileId=fid)
            with open(dest, "wb") as fh:
                dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
                done = False
                while not done:
                    _, done = dl.next_chunk()
            if dest.exists() and dest.stat().st_size >= min_bytes:
                return True
        except Exception as exc:
            print(f"[DriveDownload] Retry {attempt}/4 for {fid}: {exc}", flush=True)
            time.sleep(min(20, 3 * attempt))
    return False


def drive_upload(drive, local_path: Path, parent_id: str, mime_type: str) -> str:
    local_path = Path(local_path)
    if not local_path.exists():
        raise FileNotFoundError(f"Cannot upload missing file: {local_path}")
    meta = {"name": local_path.name, "parents": [parent_id]}
    for attempt in range(1, 7):
        try:
            media = MediaFileUpload(str(local_path), mimetype=mime_type, chunksize=8 * 1024 * 1024, resumable=True)
            req = drive.files().create(body=meta, media_body=media, fields="id")
            resp = None
            while resp is None:
                _, resp = req.next_chunk()
            fid = str(resp.get("id") or "")
            if fid:
                print(f"[DriveUpload OK] {local_path.name} -> {fid}", flush=True)
                return fid
        except RETRY_EXCS as exc:
            print(f"[DriveUpload] Network retry {attempt}/6 for {local_path.name}: {exc}", flush=True)
            time.sleep(min(30, 4 * attempt))
        except Exception as exc:
            print(f"[DriveUpload] Retry {attempt}/6 for {local_path.name}: {exc}", flush=True)
            time.sleep(min(30, 4 * attempt))
    raise RuntimeError(f"Failed to upload {local_path.name} after 6 attempts.")


def probe_duration(media_path: Path) -> float:
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
            capture_output=True, text=True, timeout=30,
        )
        return max(0.0, float((res.stdout or "0").strip()))
    except Exception:
        return 0.0


def run_ffmpeg(cmd: list[str], label: str = "ffmpeg") -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        tail = "\n".join((res.stderr or "").splitlines()[-25:])
        raise RuntimeError(f"[{label}] FFmpeg failed (rc={res.returncode}):\n{tail}")


def load_queue_job(drive, target_ky: int) -> tuple[str, str, dict]:
    """Locate and parse the matching RENDER_NOW JSON from Google Drive queue."""
    locked_fid = os.environ.get("QUEUE_FILE_ID", "").strip()
    if locked_fid:
        try:
            meta = drive.files().get(fileId=locked_fid, fields="id,name").execute()
            raw = drive.files().get_media(fileId=locked_fid).execute()
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict):
                qname = str(meta.get("name") or os.environ.get("QUEUE_FILE_NAME") or locked_fid)
                print(f"[QUEUE] Loaded locked QUEUE_FILE_ID={locked_fid} ({qname})", flush=True)
                return locked_fid, qname, data
        except Exception as _qerr:
            print(f"[QUEUE] WARN failed loading locked QUEUE_FILE_ID={locked_fid}: {_qerr}", flush=True)
    q = f"'{QUEUE_FOLDER_ID}' in parents and trashed=false and name contains '.json'"
    files = drive.files().list(
        q=q, orderBy="modifiedTime desc", pageSize=60, fields="files(id,name,modifiedTime)"
    ).execute().get("files", [])
    skip_tokens = (
        "PUBLISHED_HISTORY", "VIDEO_LEDGER", "LIVE_PIPELINE", "ACTIVE_BOOK",
        "ARCHIVE", "RECALL", "ERROR", "DIAG", "COMPLETED",
    )
    candidates: list[tuple[int, str, str, dict]] = []
    for f in files:
        name = str(f.get("name") or "")
        uname = name.upper()
        if any(tok in uname for tok in skip_tokens):
            continue
        if not ("RENDER_NOW" in uname or "SCHEDULE" in uname or "AUDIOSTORY" in uname or "KARAOKE" in uname):
            continue
        try:
            raw = drive.files().get_media(fileId=f["id"]).execute()
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        status = str(data.get("status") or "").upper()
        if status in ("COMPLETED", "DONE", "PUBLISHED", "ARCHIVED", "FAILED_PERMANENT", "SUPERSEDED"):
            continue
        ep = data.get("episode") if isinstance(data.get("episode"), dict) else {}
        raw_ky = ep.get("number") or data.get("episode_number") or data.get("ky") or 0
        try:
            ky = int(str(raw_ky))
        except (ValueError, TypeError):
            ky = 0
        if target_ky > 0 and ky != target_ky:
            continue
        prio = 0 if status == "READY_FOR_GITHUB_RENDER_NOW" else 1
        candidates.append((prio, f["id"], name, data))

    if not candidates:
        print(f"[IDLE] No ready RENDER_NOW JSON found in Drive queue (target_ky={target_ky}). Exiting cleanly.")
        raise SystemExit(0)
    candidates.sort(key=lambda x: x[0])
    _, fid, name, data = candidates[0]
    print(f"[QUEUE] Selected {name} (id={fid}, status={data.get('status')})", flush=True)
    return fid, name, data


def download_brand_assets(drive, job: dict, work_dir: Path) -> dict[str, Path]:
    """Download official shared intro/outro, logo, BGM, and 3s gong SFX from Drive."""
    ba = job.get("brand_assets") if isinstance(job.get("brand_assets"), dict) else {}
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
    brand_dir = work_dir / "brand"
    brand_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}

    mode_str = str(job.get("mode") or job.get("content_type") or "").upper()
    if "KARAOKE" in mode_str:
        logo_id = str(job.get("logo_round_drive_id") or ba.get("logo_png") or ba.get("logo_file_id") or DEFAULT_BRAND_IDS["logo"]).strip()
        if logo_id:
            dest = brand_dir / "logo.png"
            if drive_download(drive, logo_id, dest):
                out["logo"] = dest
        print(f"[BRAND ASSETS] Karaoke isolation active (AudioStory 44-BGM & shared intro/outro skipped): {sorted(out.keys())}", flush=True)
        return out

    # [RECOVERY_V2 HARD GATE] Mandatory 44-Purpose BGM validation (zero BINHCA / zero clean_voice / zero guessing)
    from koncauhe_preflight_gate import load_44_bgm_catalog, validate_audiostory_44_bgm
    if bool(ac.get("disable_bgm")) and not bool(ac.get("bgm_already_mixed") or job.get("bgm_already_mixed")):
        raise RuntimeError("[44-BGM HARD BLOCK] Cấm tắt BGM (disable_bgm) cho AudioStory.")
    cat_file = ROOT_DIR / "config" / "purpose_bgm_catalog.json"
    cat_data = load_44_bgm_catalog(cat_file)
    ok_bgm, bgm_errs, p_entry = validate_audiostory_44_bgm(job, cat_data)
    if not ok_bgm or not isinstance(p_entry, dict) or not p_entry.get("drive_file_id"):
        raise RuntimeError("[44-BGM HARD BLOCK] " + " | ".join(bgm_errs or ["Thiếu mục BGM hợp lệ trong kho 44 BGM."]))
    safe_bgm_id = str(p_entry["drive_file_id"]).strip()
    if safe_bgm_id == DEFAULT_BRAND_IDS["bgm"]:
        raise RuntimeError(f"[44-BGM HARD BLOCK] Cấm sử dụng BGM mặc định cũ id={safe_bgm_id}.")
    print(f"[44-PURPOSE BGM VERIFIED] {p_entry.get('bgm_id')} ({p_entry.get('purpose_code')}) -> {p_entry.get('filename')}", flush=True)

    id_map = {
        "intro_16x9": str(ba.get("shared_intro_16x9") or DEFAULT_BRAND_IDS["intro_16x9"]),
        "intro_9x16": str(ba.get("shared_intro_9x16") or DEFAULT_BRAND_IDS["intro_9x16"]),
        "outro_16x9": str(ba.get("shared_outro_16x9") or DEFAULT_BRAND_IDS["outro_16x9"]),
        "outro_9x16": str(ba.get("shared_outro_9x16") or DEFAULT_BRAND_IDS["outro_9x16"]),
        "bgm": safe_bgm_id,
        "gong": str(ac.get("gong_3s_file_id") or ba.get("gong_3s_file_id") or DEFAULT_BRAND_IDS["gong"]),
        "logo": str(ba.get("logo_png") or ba.get("logo_file_id") or DEFAULT_BRAND_IDS["logo"]),
    }
    ext_map = {
        "intro_16x9": "intro_16x9.mp4",
        "intro_9x16": "intro_9x16.mp4",
        "outro_16x9": "outro_16x9.mp4",
        "outro_9x16": "outro_9x16.mp4",
        "bgm": "bgm.m4a",
        "gong": "gong.m4a",
        "logo": "logo.png",
    }
    for k, fid in id_map.items():
        if fid:
            dest = brand_dir / ext_map[k]
            if drive_download(drive, fid, dest):
                out[k] = dest
    bgm_path = out.get("bgm")
    if not bgm_path or not bgm_path.exists() or bgm_path.stat().st_size < 10000:
        raise RuntimeError("[44-BGM HARD BLOCK] Không tải được tệp BGM thực từ Google Drive hoặc tệp bị rỗng.")
    print(f"[BRAND ASSETS] Loaded: {sorted(out.keys())} (bgm_bytes={bgm_path.stat().st_size})", flush=True)
    return out


def extract_dual_posts(job: dict, fallback_title: str) -> tuple[str, str]:
    """Extract prebuilt YouTube & Facebook post text cleanly without duplicating Title."""
    def _flatten(obj) -> str:
        if isinstance(obj, str):
            return obj.strip()
        if isinstance(obj, dict):
            parts = []
            title = sanitize_display_title(str(obj.get("title") or "").strip())
            body = str(obj.get("description") or obj.get("post_text") or obj.get("caption") or obj.get("body") or "").strip()
            tags = obj.get("hashtags")
            # Strip accidental repeated title at line 1 of body (including leading emoji/symbols)
            if title and body:
                first_line, _, rest_body = body.partition("\n")
                clean_first = re.sub(r"^[^\wÀ-ỹĐđ\"'(\[ ]+", "", first_line).strip()
                if clean_first.lower().startswith(title.lower()):
                    body = rest_body.lstrip(" \r\n|-:")
                elif body.startswith(title):
                    body = body[len(title):].lstrip(" \r\n|-:")
            if title:
                parts.append(title)
            if body:
                parts.append(body)
            if isinstance(tags, list) and tags:
                tag_str = " ".join(str(t).strip() for t in tags if str(t).strip())
                if tag_str and tag_str not in body:
                    parts.append(tag_str)
            elif isinstance(tags, str) and tags.strip() and tags.strip() not in body:
                parts.append(tags.strip())
            return "\n\n".join(parts).strip()
        return ""

    sp = job.get("social_posts") if isinstance(job.get("social_posts"), dict) else {}
    yt = _flatten(job.get("youtube_post")) or _flatten(sp.get("youtube_16x9")) or _flatten(sp.get("youtube")) or _flatten(sp.get("youtube_post"))
    fb = _flatten(job.get("facebook_post")) or _flatten(sp.get("facebook_9x16")) or _flatten(sp.get("facebook")) or _flatten(sp.get("facebook_post"))
    if not yt or not fb:
        raise RuntimeError("[POST-7-PART HARD BLOCK] Thiếu bài đăng YouTube hoặc Facebook trong JSON (cấm dùng fallback 2 dòng).")
    from post_validator import validate_post_7_parts
    exp_ky = job.get("ky") or job.get("episode_number")
    try:
        exp_ky = int(exp_ky) if exp_ky is not None else None
    except Exception:
        exp_ky = None
    book_t = str(job.get("book_title") or job.get("series_title") or "").strip()
    is_series = bool(job.get("is_series", True))
    ok_yt, err_yt = validate_post_7_parts(yt, platform="youtube", expected_ky=exp_ky, book_title=book_t, require_next_ky=is_series)
    ok_fb, err_fb = validate_post_7_parts(fb, platform="facebook", expected_ky=exp_ky, book_title=book_t, require_next_ky=is_series)
    if not (ok_yt and ok_fb):
        raise RuntimeError("[POST-7-PART HARD BLOCK] " + " | ".join(err_yt + err_fb))
    return yt, fb


def resolve_base_name(job: dict, queue_name: str, target_ky: int) -> str:
    outs = job.get("output_filenames") if isinstance(job.get("output_filenames"), dict) else {}
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    candidates = [
        outs.get("youtube_16x9"), outs.get("video_16x9"), outs.get("mp4_16x9"), outs.get("16x9"),
        vc.get("target_filename_16x9"),
        outs.get("facebook_9x16"), outs.get("video_9x16"), outs.get("mp4_9x16"), outs.get("9x16"),
        vc.get("target_filename_9x16"),
    ]
    for raw in candidates:
        v = str(raw or "").strip()
        if v:
            stem = re.sub(r"(_16x9|_9x16)?\.mp4$", "", Path(v).name, flags=re.IGNORECASE)
            if stem:
                return stem
    title = str(job.get("title") or job.get("song_title_original") or job.get("episode_title") or Path(queue_name).stem)
    prefix = f"KONCAUHE_Ky{target_ky:02d}_" if target_ky > 0 else "KONCAUHE_"
    return f"{prefix}{_ascii_slug(title)}"


# === Modular Visual Motion & Xfade Helpers ===

def build_ken_burns_vf(w: int, h: int, frames: int, scene_idx: int, cfg: MotionConfig) -> str:
    """Build continuous 100%-duration Ken Burns filter (never freezes early) with 4 alternating camera motions."""
    frames = max(30, int(frames))
    denom = max(1, frames - 1)
    if not cfg.enable_ken_burns:
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={cfg.fps},format=yuv420p"

    ow = int(round(w * cfg.overscan))
    oh = int(round(h * cfg.overscan))
    zmin = cfg.zoom_min
    zmax = cfg.zoom_max
    zspan = max(0.02, zmax - zmin)
    pat = scene_idx % 4

    # Continuous linear progress p = on / denom across the ENTIRE scene duration
    if pat == 0:
        # Zoom-in + subtle pan left -> right
        z_expr = f"{zmin:.4f}+{zspan:.4f}*on/{denom}"
        x_expr = f"(iw-iw/zoom)*(0.35+0.30*on/{denom})"
        y_expr = "(ih-ih/zoom)*0.50"
    elif pat == 1:
        # Zoom-out + subtle pan right -> left
        z_expr = f"{zmax:.4f}-{zspan:.4f}*on/{denom}"
        x_expr = f"(iw-iw/zoom)*(0.65-0.30*on/{denom})"
        y_expr = "(ih-ih/zoom)*0.50"
    elif pat == 2:
        # Zoom-in + subtle tilt top -> bottom
        z_expr = f"{zmin:.4f}+{zspan:.4f}*on/{denom}"
        x_expr = "(iw-iw/zoom)*0.50"
        y_expr = f"(ih-ih/zoom)*(0.35+0.30*on/{denom})"
    else:
        # Zoom-out + subtle tilt bottom -> top
        z_expr = f"{zmax:.4f}-{zspan:.4f}*on/{denom}"
        x_expr = "(iw-iw/zoom)*0.50"
        y_expr = f"(ih-ih/zoom)*(0.65-0.30*on/{denom})"

    return (
        f"scale={ow}:{oh}:force_original_aspect_ratio=increase,"
        f"crop={ow}:{oh},"
        f"zoompan=z='{z_expr}':d={frames}:x='{x_expr}':y='{y_expr}':s={w}x{h}:fps={cfg.fps},"
        f"format=yuv420p"
    )


def render_motion_scene_video(img: Path, out_mp4: Path, dur: float, w: int, h: int, scene_idx: int, cfg: MotionConfig, preset: str = "veryfast") -> None:
    """Render a single still PNG into a continuous Ken Burns video-only MP4 with exact frame count."""
    frames = max(cfg.fps * 2, int(round(dur * cfg.fps)))
    vf = build_ken_burns_vf(w, h, frames, scene_idx, cfg)
    # Single-frame input (NO -loop 1) + zoompan d=frames produces exactly `frames` frames cleanly.
    cmd = [
        "ffmpeg", "-y", "-i", str(img),
        "-vf", vf,
        "-frames:v", str(frames),
        "-r", str(cfg.fps),
        "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", "20", "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    run_ffmpeg(cmd, f"kb_scene_{w}x{h}_{scene_idx:02d}")


def concat_video_segments_with_xfade(seg_mp4s: list[Path], out_mp4: Path, cfg: MotionConfig, preset: str = "veryfast") -> tuple[float, list[float]]:
    """Chain video-only segments with smooth FFmpeg xfade transitions.

    Returns (eff_xfade_sec, transition_timestamps_sec).
    """
    if not seg_mp4s:
        raise ValueError("concat_video_segments_with_xfade requires at least 1 segment.")
    if len(seg_mp4s) == 1:
        run_ffmpeg(["ffmpeg", "-y", "-i", str(seg_mp4s[0]), "-c:v", "copy", "-an", str(out_mp4)], "xfade_single")
        return 0.0, []

    durs = [max(1.0, probe_duration(p)) for p in seg_mp4s]
    eff_xfade = min(cfg.xfade_sec, min(durs) * 0.35)
    eff_xfade = max(0.25, round(eff_xfade, 3))

    cmd = ["ffmpeg", "-y"]
    for p in seg_mp4s:
        cmd.extend(["-i", str(p)])

    filters = []
    offsets: list[float] = []
    acc_dur = durs[0]
    prev_label = "0:v"
    for i in range(1, len(seg_mp4s)):
        offset = max(0.1, round(acc_dur - eff_xfade, 3))
        offsets.append(offset)
        out_label = "vout" if i == len(seg_mp4s) - 1 else f"vx{i}"
        filters.append(
            f"[{prev_label}][{i}:v]xfade=transition={cfg.xfade_transition}:duration={eff_xfade:.3f}:offset={offset:.3f}[{out_label}]"
        )
        prev_label = out_label
        acc_dur = offset + durs[i]

    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(out_mp4),
    ])
    run_ffmpeg(cmd, "xfade_chain")
    return eff_xfade, offsets




def wrap_shared_intro_outro(body_mp4: Path, out_mp4: Path, intro_p: Path | None, outro_p: Path | None, w: int, h: int, tmp_dir: Path) -> None:
    parts = [p for p in (intro_p, body_mp4, outro_p) if p and p.exists() and p.stat().st_size > 1000]
    if len(parts) == 1:
        if parts[0] != out_mp4:
            run_ffmpeg(["ffmpeg", "-y", "-i", str(parts[0]), "-c", "copy", "-movflags", "+faststart", str(out_mp4)], "copy_single")
        return
    ts_files = []
    for idx, src in enumerate(parts):
        ts_p = tmp_dir / f"wrap_{w}x{h}_{idx}.ts"
        run_ffmpeg([
            "ffmpeg", "-y", "-i", str(src),
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
            "-bsf:v", "h264_mp4toannexb", "-f", "mpegts", str(ts_p),
        ], f"norm_ts_{idx}")
        ts_files.append(ts_p)
    concat_str = "concat:" + "|".join(str(p) for p in ts_files)
    run_ffmpeg([
        "ffmpeg", "-y", "-i", concat_str,
        "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", str(out_mp4),
    ], "concat_wrap")


def build_audiostory_video(
    items: list[dict],
    out_mp4: Path,
    w: int,
    h: int,
    brand: dict[str, Path],
    tmp_dir: Path,
    use_shared_io: bool,
    motion_cfg: MotionConfig | None = None,
    audio_cfg: AudioStoryBroadcastConfig | None = None,
    master_audio_path: Path | None = None,
) -> None:
    """Assemble Full HD 16:9 or 9:16 AudioStory using intact voice, broadcast mastering, and single-pass AAC."""
    m_cfg = motion_cfg or MotionConfig()
    a_cfg = audio_cfg or AudioStoryBroadcastConfig()
    logo = brand.get("logo")
    bgm = brand.get("bgm")
    gong = brand.get("gong")

    seg_wavs = [it["audio"] for it in items if it.get("audio")]
    intact_voice_wav = tmp_dir / f"as_intact_voice_{w}x{h}.wav"
    voice_dur, seg_durs = prepare_intact_voice_track(master_audio_path, seg_wavs, intact_voice_wav, a_cfg)

    raw_durs = seg_durs if seg_durs else [float(it.get("duration_sec") or 0.0) for it in items]
    scene_durs = compute_synced_scene_durations(raw_durs, voice_dur, m_cfg.xfade_sec)

    seg_mp4s: list[Path] = []
    for idx, (it, dur) in enumerate(zip(items, scene_durs), 1):
        img: Path = it["image"]
        seg_p = tmp_dir / f"as_{w}x{h}_vseg_{idx:02d}.mp4"
        render_motion_scene_video(img, seg_p, dur, w, h, scene_idx=idx - 1, cfg=m_cfg, preset="veryfast")
        seg_mp4s.append(seg_p)

    body_video = tmp_dir / f"as_body_vid_{w}x{h}.mp4"
    _, transition_offsets = concat_video_segments_with_xfade(seg_mp4s, body_video, m_cfg, preset="veryfast")

    master_wav = tmp_dir / f"as_master_aud_{w}x{h}.wav"
    master_audiostory_audio(intact_voice_wav, transition_offsets, gong, bgm, master_wav, a_cfg)

    intro_p = brand.get("intro_16x9" if w >= h else "intro_9x16") if use_shared_io else None
    outro_p = brand.get("outro_16x9" if w >= h else "outro_9x16") if use_shared_io else None
    wrap_audiostory_single_pass(body_video, master_wav, logo, intro_p, outro_p, out_mp4, w, h, m_cfg.fps, a_cfg, tmp_dir)
    print(f"[AUDIOSTORY OK] Built {out_mp4.name} ({w}x{h}, {probe_duration(out_mp4):.1f}s)", flush=True)


def render_audiostory(drive, job: dict, aspect: str, base_name: str, brand: dict[str, Path], work_dir: Path) -> tuple[Path | None, Path | None]:
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
    m_cfg = MotionConfig.from_job(vc)
    a_cfg = AudioStoryBroadcastConfig.from_job(ac)

    scenes = job.get("scenes") if isinstance(job.get("scenes"), list) else []

    def _norm_img_list(val):
        if not isinstance(val, list):
            return []
        out = []
        for x in val:
            if isinstance(x, dict):
                out.append(str(x.get("file_id") or x.get("drive_id") or x.get("id") or "").strip())
            else:
                out.append(str(x or "").strip())
        return out

    fallback_16 = (
        _norm_img_list(vc.get("scene_images_16x9"))
        or _norm_img_list(job.get("images_16x9"))
        or _norm_img_list(job.get("scene_images_16x9"))
        or _norm_img_list(vc.get("images_16x9"))
    )
    fallback_9 = (
        _norm_img_list(vc.get("scene_images_9x16"))
        or _norm_img_list(job.get("images_9x16"))
        or _norm_img_list(job.get("scene_images_9x16"))
        or _norm_img_list(vc.get("images_9x16"))
    )

    if not scenes and (fallback_16 or fallback_9):
        n_fb = max(len(fallback_16), len(fallback_9))
        durs_fb = vc.get("scene_durations") if isinstance(vc.get("scene_durations"), list) else []
        scenes = [{"scene_id": i + 1, "duration_sec": durs_fb[i] if i < len(durs_fb) else 0} for i in range(n_fb)]
    if not scenes:
        raise RuntimeError("[AUDIOSTORY GUARD] JSON has 0 scenes — aborting render.")

    scene_dir = work_dir / "scenes"
    scene_dir.mkdir(parents=True, exist_ok=True)

    master_audio_id = str(
        job.get("audio_file_id") or job.get("master_audio_file_id") or job.get("audio_drive_id")
        or ac.get("master_audio_file_id") or ac.get("master_audio_drive_id") or ""
    ).strip()
    master_audio_path: Path | None = None
    master_dur = float(job.get("duration_seconds") or 0.0)

    if master_audio_id:
        cand = scene_dir / "master_audio.bin"
        if drive_download(drive, master_audio_id, cand, min_bytes=2000):
            info = validate_audio_quality(cand, min_duration_sec=1.5)
            master_audio_path = cand
            if info.get("duration", 0.0) > 1.0:
                master_dur = info["duration"]
    if master_audio_path is None:
        _am = job.get("audio_master") if isinstance(job.get("audio_master"), dict) else {}
        _chunks = _am.get("chunk_part_drive_ids") or []
        if isinstance(_chunks, list) and _chunks:
            cand = scene_dir / "master_audio_reassembled.m4a"
            with open(cand, "wb") as _out_f:
                for _ci, _cid in enumerate(_chunks, 1):
                    _cp = scene_dir / f"master_chunk_{_ci:02d}.bin"
                    if not drive_download(drive, str(_cid), _cp, min_bytes=1000):
                        raise RuntimeError(f"[CHUNK_DOWNLOAD_FAILED] part {_ci} ({_cid})")
                    _out_f.write(_cp.read_bytes())
            info = validate_audio_quality(cand, min_duration_sec=1.5)
            master_audio_path = cand
            if info.get("duration", 0.0) > 1.0:
                master_dur = info["duration"]
            print(f"[HANDOVER_V3_AUDIO] Reassembled {len(_chunks)} chunks -> {cand.name} ({master_dur:.2f}s)", flush=True)

    weights = [max(20, len(str(s.get("text") or s.get("narration") or ""))) for s in scenes]
    total_w = sum(weights) or len(scenes)

    items_16: list[dict] = []
    items_9: list[dict] = []
    ok_16 = 0
    ok_9 = 0
    cursor_sec = 0.0

    for idx, sc in enumerate(scenes, 1):
        if not isinstance(sc, dict):
            continue
        wav_path: Path | None = None
        dur_sc = 0.0

        per_scene_aid = str(
            sc.get("prebuilt_audio_file_id") or sc.get("audio_file_id") or sc.get("audio_drive_id")
            or sc.get("voice_audio_drive_id") or sc.get("prebuilt_audio_drive_id") or sc.get("tts_audio_drive_id") or ""
        ).strip()

        if per_scene_aid and master_audio_path is None:
            raw_aud = scene_dir / f"scene_{idx:02d}_raw.audio"
            if drive_download(drive, per_scene_aid, raw_aud, min_bytes=1000):
                info = validate_audio_quality(raw_aud, min_duration_sec=0.5)
                wav_path = scene_dir / f"scene_{idx:02d}.wav"
                run_ffmpeg(["ffmpeg", "-y", "-i", str(raw_aud), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)], f"norm_aud_{idx}")
                dur_sc = max(0.5, info["duration"])
        elif master_audio_path is not None:
            st = float(sc.get("start_sec") if sc.get("start_sec") is not None else cursor_sec)
            en = float(sc.get("end_sec") or 0.0)
            if en > st + 0.5:
                dur_sc = en - st
                cursor_sec = en
            else:
                dur_sc = float(sc.get("duration_sec") or 0.0)
                if dur_sc <= 0.5 and master_dur > 1.0:
                    dur_sc = master_dur * (weights[idx - 1] / total_w)
                cursor_sec = st + dur_sc
        else:
            raise RuntimeError(f"[STRICT_GEMINI_AUDIO_REQUIRED] Scene {idx} has neither per-scene audio nor master audio.")

        if aspect in ("both", "16:9"):
            fb16 = str(fallback_16[idx - 1]) if (idx - 1) < len(fallback_16) else ""
            fid16 = str(
                sc.get("image_16x9_drive_id") or sc.get("image_16x9_file_id") or sc.get("image_16x9_id")
                or sc.get("image_drive_id") or sc.get("image_file_id") or fb16
            ).strip()
            p16 = scene_dir / f"scene_{idx:02d}_16x9.png"
            if fid16 and drive_download(drive, fid16, p16, min_bytes=5000):
                ok_16 += 1
                items_16.append({"audio": wav_path, "image": p16, "duration_sec": dur_sc})
            else:
                print(f"[IMG WARN] Scene {idx} 16:9 failed/empty (id={fid16!r})", flush=True)
        if aspect in ("both", "9:16"):
            fb9 = str(fallback_9[idx - 1]) if (idx - 1) < len(fallback_9) else ""
            fid9 = str(
                sc.get("image_9x16_drive_id") or sc.get("image_9x16_file_id") or sc.get("image_9x16_id")
                or sc.get("image_drive_id") or sc.get("image_file_id") or fb9
            ).strip()
            p9 = scene_dir / f"scene_{idx:02d}_9x16.png"
            if fid9 and drive_download(drive, fid9, p9, min_bytes=5000):
                ok_9 += 1
                items_9.append({"audio": wav_path, "image": p9, "duration_sec": dur_sc})
            else:
                print(f"[IMG WARN] Scene {idx} 9:16 failed/empty (id={fid9!r})", flush=True)

    total = len(scenes)
    min_req = max(1, int(0.8 * total))
    if aspect in ("both", "16:9") and ok_16 < min_req:
        raise RuntimeError(f"[PRO GUARDRAIL] Only {ok_16}/{total} real 16:9 images downloaded — aborting!")
    if aspect in ("both", "9:16") and ok_9 < min_req:
        raise RuntimeError(f"[PRO GUARDRAIL] Only {ok_9}/{total} real 9:16 images downloaded — aborting!")

    use_io = bool(job.get("use_shared_intro_outro", True)) and not (job.get("skip_shared_intro") and job.get("skip_shared_outro"))
    mp4_16 = (work_dir / f"{base_name}_16x9.mp4") if aspect in ("both", "16:9") else None
    mp4_9 = (work_dir / f"{base_name}_9x16.mp4") if aspect in ("both", "9:16") else None

    if mp4_16:
        _kch_sync_live_progress(drive, 50, f'Đang ghép video Full HD 16:9 ({base_name})...')
        build_audiostory_video(items_16, mp4_16, 1920, 1080, brand, scene_dir, use_io, motion_cfg=m_cfg, audio_cfg=a_cfg, master_audio_path=master_audio_path)
    if mp4_9:
        _kch_sync_live_progress(drive, 75, f'Đã xong 16:9 · Đang ghép video dọc 9:16 ({base_name})...')
        build_audiostory_video(items_9, mp4_9, 1080, 1920, brand, scene_dir, use_io, motion_cfg=m_cfg, audio_cfg=a_cfg, master_audio_path=master_audio_path)
    return mp4_16, mp4_9


def _ass_ts_to_cs(ts: str) -> int:
    m = re.match(r"^\s*(\d+):(\d{2}):(\d{2})\.(\d{2})\s*$", str(ts or "").strip())
    if not m:
        return 0
    hh, mm, ss, cs = map(int, m.groups())
    return ((hh * 3600 + mm * 60 + ss) * 100) + cs


def _cs_to_ass_ts(cs: int) -> str:
    cs = max(0, int(round(cs)))
    hh = cs // 360000
    rem = cs % 360000
    mm = rem // 6000
    rem %= 6000
    ss = rem // 100
    cc = rem % 100
    return f"{hh}:{mm:02d}:{ss:02d}.{cc:02d}"


def normalize_karaoke_ass_2row(ass_text: str, w: int, h: int) -> str:
    """Enforce balanced professional 2-row Karaoke ASS layout (strictly <=2 lines on screen, zero edge overflow)."""
    if not ass_text or "[Events]" not in ass_text:
        return ass_text
    is_land = w >= h
    cx = w // 2
    fs_row = 58 if is_land else 48
    fs_cd = 48 if is_land else 42
    fs_cta = 34 if is_land else 28
    margin_lr = 150 if is_land else 80
    safe_w = int(w * (0.80 if is_land else 0.82))
    y_top = 765 if is_land else 1245
    y_bot = 865 if is_land else 1350
    y_cd = 685 if is_land else 1155

    lines = ass_text.replace("\r\n", "\n").split("\n")
    out_info: list[str] = []
    out_styles: list[str] = []
    events_fmt = "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
    other_events: list[str] = []
    lyric_events: list[dict] = []

    section = ""
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s.lower()
            continue
        if section == "[script info]":
            if re.match(r"^(PlayResX|PlayResY|WrapStyle|ScaledBorderAndShadow)\s*:", s, re.I):
                continue
            if s:
                out_info.append(ln)
        elif section == "[v4+ styles]":
            if s.startswith("Format:"):
                continue
            if s.startswith("Style:"):
                parts = [p.strip() for p in s[6:].split(",")]
                if len(parts) >= 23:
                    sl = parts[0].lower()
                    if "topcta" in sl or "cta" in sl:
                        parts[2] = str(fs_cta)
                        parts[15], parts[16], parts[17], parts[18] = "1", "4.0", "2.2", "8"
                        parts[19], parts[20], parts[21] = "60", "60", ("34" if is_land else "42")
                    elif "countdown" in sl:
                        parts[2] = str(fs_cd)
                        parts[15], parts[16], parts[17], parts[18] = "1", "4.5", "2.5", "2"
                        parts[19], parts[20], parts[21] = str(margin_lr), str(margin_lr), "60"
                    else:
                        parts[2] = str(fs_row)
                        parts[15], parts[16], parts[17], parts[18] = "1", "4.5", "2.5", "2"
                        parts[19], parts[20], parts[21] = str(margin_lr), str(margin_lr), "60"
                    out_styles.append("Style: " + ",".join(parts))
                else:
                    out_styles.append(ln)
        elif section == "[events]":
            if s.startswith("Format:"):
                events_fmt = ln
                continue
            if not s.startswith("Dialogue:"):
                continue
            cols = s[9:].lstrip().split(",", 9)
            if len(cols) < 10:
                other_events.append(ln)
                continue
            layer, st, en, style, name, ml, mr, mv, eff, txt = cols
            stl = style.strip().lower()
            if "topcta" in stl or "cta" in stl:
                other_events.append(ln)
            elif "countdown" in stl:
                clean_txt = re.sub(r"\\pos\([^)]*\)", "", txt)
                clean_txt = re.sub(r"\\an\d+", "", clean_txt)
                clean_txt = re.sub(r"\{\}", "", clean_txt)
                clean_txt = f"{{\\an2\\pos({cx},{y_cd})}}" + clean_txt
                other_events.append(f"Dialogue: {layer},{st},{en},{style},{name},{ml},{mr},{mv},{eff},{clean_txt}")
            else:
                st_cs = _ass_ts_to_cs(st)
                en_cs = _ass_ts_to_cs(en)
                if en_cs <= st_cs:
                    en_cs = st_cs + 100
                lyric_events.append({
                    "layer": layer, "st": st_cs, "en": en_cs, "style": style,
                    "name": name, "ml": ml, "mr": mr, "mv": mv, "eff": eff, "txt": txt,
                })

    lyric_events.sort(key=lambda x: (x["st"], x["en"]))
    slot = 0
    prev_en = -99999
    for ev in lyric_events:
        if prev_en >= 0 and (ev["st"] - prev_en) > 500:
            slot = 0
        ev["slot"] = slot
        slot = 1 - slot
        prev_en = max(prev_en, ev["en"])

    for i, ev in enumerate(lyric_events):
        if i + 2 < len(lyric_events):
            cap_en = lyric_events[i + 2]["st"] - 8
            if ev["en"] > cap_en:
                ev["en"] = max(ev["st"] + 30, cap_en)
        for j in range(i + 1, len(lyric_events)):
            if lyric_events[j]["slot"] == ev["slot"]:
                same_cap = lyric_events[j]["st"] - 8
                if ev["en"] > same_cap:
                    ev["en"] = max(ev["st"] + 30, same_cap)
                break

    formatted_lyrics: list[str] = []
    for ev in lyric_events:
        txt = re.sub(r"\\[Nn]", " ", ev["txt"])
        txt = re.sub(r"\s{2,}", " ", txt).strip()
        txt = re.sub(r"\\(?:pos|move)\([^)]*\)", "", txt)
        txt = re.sub(r"\\an\d+", "", txt)
        txt = re.sub(r"\\fscx\d+", "", txt)
        txt = re.sub(r"\{\}", "", txt)
        vis = re.sub(r"\{[^}]*\}", "", txt).strip()
        est_px = len(vis) * fs_row * 0.56
        scale_tag = ""
        if est_px > safe_w and est_px > 0:
            pct = max(72, min(98, int((safe_w / est_px) * 100)))
            scale_tag = f"\\fscx{pct}"
        y_pos = y_top if ev["slot"] == 0 else y_bot
        prefix = f"{{\\an2\\pos({cx},{y_pos}){scale_tag}}}"
        formatted_lyrics.append(
            f"Dialogue: {ev['layer']},{_cs_to_ass_ts(ev['st'])},{_cs_to_ass_ts(ev['en'])},"
            f"{ev['style']},{ev['name']},{ev['ml']},{ev['mr']},{ev['mv']},{ev['eff']},{prefix}{txt}"
        )

    header = [
        "[Script Info]",
        *out_info,
        f"PlayResX: {w}",
        f"PlayResY: {h}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        *out_styles,
        "",
        "[Events]",
        events_fmt,
        *formatted_lyrics,
        *other_events,
    ]
    print(f"[KARAOKE ASS 2-ROW] Normalized {len(formatted_lyrics)} lyric rows for {w}x{h} (strict <=2 rows, safe_w={safe_w}px)", flush=True)
    return "\n".join(header) + "\n"


def render_karaoke(drive, job: dict, aspect: str, base_name: str, brand: dict[str, Path], work_dir: Path) -> tuple[Path | None, Path | None, Path | None]:
    """Assemble Karaoke Full HD 16:9 & 9:16 (+ optional Instrumental 16:9) with continuous Ken Burns, xfade, OMR ASS & pulsing circular logo."""
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    m_cfg = MotionConfig.from_job(vc)
    qa_gates = job.get("qa_gates") if isinstance(job.get("qa_gates"), dict) else {}
    if not (ac.get("omr_musicxml_verified") or job.get("omr_musicxml_verified") or qa_gates.get("passed")):
        raise RuntimeError("BLOCKED_BY_CODE_LOCK: Karaoke requires omr_musicxml_verified=true or qa_gates.passed=true.")

    k_dir = work_dir / "karaoke"
    k_dir.mkdir(parents=True, exist_ok=True)
    audio_id = str(
        ac.get("bgm_karaoke_drive_id") or job.get("audio_file_id")
        or ac.get("audio_drive_id") or ac.get("music_drive_id") or ""
    ).strip()
    audio_p = k_dir / "karaoke_audio.bin"
    if not drive_download(drive, audio_id, audio_p, min_bytes=5000):
        raise RuntimeError(f"[KARAOKE GUARD] Failed downloading prebuilt Karaoke audio from Drive (id={audio_id}).")

    scenes = job.get("scenes") if isinstance(job.get("scenes"), list) else []
    logo = brand.get("logo")
    # Karaoke strictly skips SHARED_INTRO / SHARED_OUTRO by default
    use_io = bool(job.get("use_shared_intro_outro", False)) and not (job.get("skip_shared_intro") and job.get("skip_shared_outro"))
    coda_fade = float(vc.get("smooth_coda_fade_out_sec") or 3.0)

    def _build_k(w: int, h: int, img_keys: tuple[str, ...], ass_key: str, ass_drive_keys: tuple[str, ...], aud_src: Path, out_mp4: Path, burn_ass: bool = True) -> None:
        segs: list[Path] = []
        a_dur_total = max(10.0, probe_duration(aud_src))
        n_scenes = max(1, len(scenes))
        # Compensate each segment duration slightly for xfade overlap so visual timeline covers 100% of audio
        xfade_pad = m_cfg.xfade_sec if n_scenes > 1 else 0.0
        default_seg_dur = (a_dur_total + xfade_pad * (n_scenes - 1)) / n_scenes

        for idx, sc in enumerate(scenes, 1):
            fid = next((str(sc.get(k) or "").strip() for k in img_keys if str(sc.get(k) or "").strip()), "")
            ip = k_dir / f"k_{w}x{h}_{idx:02d}.png"
            if not ip.exists() and not drive_download(drive, fid, ip, min_bytes=5000):
                continue
            st = sc.get("start_sec")
            en = sc.get("end_sec")
            raw_dur = (float(en) - float(st)) if (st is not None and en is not None and float(en) > float(st) + 1.0) else default_seg_dur
            seg_dur = max(3.0, raw_dur + (xfade_pad if idx < n_scenes else 0.0))
            sp = k_dir / f"k_{w}x{h}_{idx:02d}_{out_mp4.stem[:12]}.mp4"
            render_motion_scene_video(ip, sp, seg_dur, w, h, scene_idx=idx - 1, cfg=m_cfg, preset="ultrafast")
            segs.append(sp)

        if not segs:
            raise RuntimeError(f"[KARAOKE GUARD] 0 images downloaded for {w}x{h}.")
        raw_v = k_dir / f"kraw_{w}x{h}_{out_mp4.stem[:12]}.mp4"
        concat_video_segments_with_xfade(segs, raw_v, m_cfg, preset="ultrafast")

        ass_p = k_dir / f"karaoke_{w}x{h}.ass"
        has_ass = False
        if burn_ass:
            ass_content = str(vc.get(ass_key) or job.get(ass_key) or "").strip()
            if "[Events]" in ass_content:
                ass_p.write_text(normalize_karaoke_ass_2row(ass_content, w, h), encoding="utf-8")
                has_ass = True
            else:
                ass_fid = next((str(ac.get(k) or job.get(k) or "").strip() for k in ass_drive_keys if str(ac.get(k) or job.get(k) or "").strip()), "")
                if ass_fid and drive_download(drive, ass_fid, ass_p, min_bytes=50):
                    raw_ass = ass_p.read_text(encoding="utf-8", errors="ignore")
                    if "[Events]" in raw_ass:
                        ass_p.write_text(normalize_karaoke_ass_2row(raw_ass, w, h), encoding="utf-8")
                        has_ass = True
        ass_esc = ass_p.as_posix().replace(":", "\\:")

        a_dur, v_dur = probe_duration(aud_src), probe_duration(raw_v)
        fin_dur = min(a_dur, v_dur) if (a_dur > 5 and v_dur > 5) else max(a_dur, v_dur)
        vf_fade = f",fade=t=out:st={max(1.0, fin_dur - coda_fade):.2f}:d={coda_fade:.1f}" if fin_dur > 6 else ""
        af_fade = f"afade=t=out:st={max(1.0, fin_dur - max(2.0, coda_fade - 0.5)):.2f}:d={max(2.0, coda_fade - 0.5):.1f}:curve=exp" if fin_dur > 6 else "anull"
        body_mp4 = k_dir / f"kbody_{w}x{h}_{out_mp4.stem[:12]}.mp4"

        lg_s = 156 if w >= h else 142
        lg_rx = 85 if w >= h else 65
        if logo and logo.exists():
            fc = (
                (f"[0:v]ass='{ass_esc}'[vsub];" if has_ass else "[0:v]null[vsub];")
                + f"[2:v]scale={lg_s}:{lg_s},format=rgba,split[lg_rgb][lg_a];"
                + "[lg_rgb]eq=brightness='0.18*sin(2*PI*t/1.4)':saturation='1.0+0.25*sin(2*PI*t/1.4)':eval=frame,format=rgba[lg_p];"
                + "[lg_a]alphaextract[lg_mask];[lg_p][lg_mask]alphamerge[lg];"
                + f"[vsub][lg]overlay=W-w-{lg_rx}:H-h-30:shortest=1:format=auto{vf_fade},format=yuv420p[vout];"
                + f"[1:a]{af_fade}[aout]"
            )
            run_ffmpeg([
                "ffmpeg", "-y", "-i", str(raw_v), "-i", str(aud_src), "-framerate", str(m_cfg.fps), "-loop", "1", "-i", str(logo),
                "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", "-movflags", "+faststart", str(body_mp4),
            ], f"k_mix_{w}x{h}")
        else:
            vf = (f"ass='{ass_esc}'{vf_fade},format=yuv420p") if has_ass else f"null{vf_fade},format=yuv420p"
            run_ffmpeg([
                "ffmpeg", "-y", "-i", str(raw_v), "-i", str(aud_src), "-vf", vf, "-af", af_fade,
                "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", "-movflags", "+faststart", str(body_mp4),
            ], f"k_mix_nologo_{w}x{h}")

        intro_p = brand.get("intro_16x9" if w >= h else "intro_9x16") if use_io else None
        outro_p = brand.get("outro_16x9" if w >= h else "outro_9x16") if use_io else None
        wrap_shared_intro_outro(body_mp4, out_mp4, intro_p, outro_p, w, h, k_dir)
        print(f"[KARAOKE OK] Built {out_mp4.name} ({w}x{h})", flush=True)

    mp4_16 = (work_dir / f"{base_name}_16x9.mp4") if aspect in ("both", "16:9") else None
    mp4_9 = (work_dir / f"{base_name}_9x16.mp4") if aspect in ("both", "9:16") else None
    if mp4_16:
        _kch_sync_live_progress(drive, 50, f'Đang ghép Karaoke Full HD 16:9 ({base_name})...')
        _build_k(
            1920, 1080,
            ("image_16x9_drive_id", "image_16x9_id", "image_drive_id"),
            "ass_content_16x9", ("karaoke_ass_16x9_drive_id", "karaoke_ass_drive_id"),
            audio_p, mp4_16, burn_ass=True,
        )
    if mp4_9:
        _kch_sync_live_progress(drive, 75, f'Đã xong 16:9 · Đang ghép Karaoke dọc 9:16 ({base_name})...')
        _build_k(
            1080, 1920,
            ("image_9x16_drive_id", "image_9x16_id"),
            "ass_content_9x16", ("karaoke_ass_9x16_drive_id", "karaoke_ass_drive_id"),
            audio_p, mp4_9, burn_ass=True,
        )

    mp4_inst: Path | None = None
    inst_id = str(ac.get("independent_instrumental_drive_id") or ac.get("instrumental_drive_id") or "").strip()
    if inst_id and aspect in ("both", "16:9"):
        inst_aud = k_dir / "instrumental_audio.bin"
        if drive_download(drive, inst_id, inst_aud, min_bytes=5000):
            mp4_inst = work_dir / f"{base_name}_INSTRUMENTAL_16x9.mp4"
            _build_k(
                1920, 1080,
                ("image_16x9_drive_id", "image_16x9_id", "image_drive_id"),
                "", (),
                inst_aud, mp4_inst, burn_ass=False,
            )
    return mp4_16, mp4_9, mp4_inst



def render_karaoke_v3_products(
    drive, job: dict, aspect: str, base_name: str, brand: dict[str, Path],
    work_dir: Path, out_yt_folder: str, out_fb_folder: str, out_posts_folder: str,
) -> tuple[str, str, str, str]:
    """Render & upload all KONCAUHE_HANDOVER_V3 Karaoke products (up to 5 products / 9 videos) with cached 16:9 & 9:16 motion backdrops."""
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    m_cfg = MotionConfig.from_job(vc)
    scenes = job.get("scenes") if isinstance(job.get("scenes"), list) else []
    products = job.get("products") if isinstance(job.get("products"), list) else []
    if not scenes:
        raise RuntimeError("[KARAOKE V3 GUARD] Missing visual_scenes / scenes in Karaoke V3 job.")
    if not products:
        raise RuntimeError("[KARAOKE V3 GUARD] Missing products list in Karaoke V3 job.")

    k_dir = work_dir / "karaoke_v3"
    k_dir.mkdir(parents=True, exist_ok=True)
    logo = brand.get("logo")
    coda_fade = float(vc.get("smooth_coda_fade_out_sec") or 3.2)

    def _reassemble_prod_audio(prod: dict, pcode: str) -> Path:
        aud_p = k_dir / f"aud_{pcode}.m4a"
        chunks = prod.get("audio_chunk_part_drive_ids") or []
        if isinstance(chunks, list) and chunks:
            with open(aud_p, "wb") as out_f:
                for ci, cid in enumerate(chunks, 1):
                    cp = k_dir / f"aud_{pcode}_part{ci:02d}.bin"
                    if not drive_download(drive, str(cid), cp, min_bytes=1000):
                        raise RuntimeError(f"[KARAOKE V3 AUDIO] Failed chunk {ci} ({cid}) for {pcode}")
                    out_f.write(cp.read_bytes())
            print(f"[KARAOKE V3 AUDIO] Reassembled {len(chunks)} chunks for {pcode} ({aud_p.stat().st_size} bytes)", flush=True)
            return aud_p
        direct_id = str(prod.get("audio_drive_id") or prod.get("audio_file_id") or "").strip()
        if direct_id and drive_download(drive, direct_id, aud_p, min_bytes=5000):
            return aud_p
        raise RuntimeError(f"[KARAOKE V3 AUDIO] No audio chunks or direct drive ID for {pcode}")

    def _build_backdrop(w: int, h: int, img_keys: tuple[str, ...], target_dur: float) -> Path:
        segs: list[Path] = []
        n_scenes = max(1, len(scenes))
        xfade_pad = m_cfg.xfade_sec if n_scenes > 1 else 0.0
        default_seg_dur = (target_dur + xfade_pad * (n_scenes - 1)) / n_scenes
        for idx, sc in enumerate(scenes, 1):
            fid = next((str(sc.get(k) or "").strip() for k in img_keys if str(sc.get(k) or "").strip()), "")
            ip = k_dir / f"bg_{w}x{h}_{idx:02d}.png"
            if not ip.exists() and not drive_download(drive, fid, ip, min_bytes=5000):
                continue
            st = sc.get("start_sec")
            en = sc.get("end_sec")
            raw_dur = (float(en) - float(st)) if (st is not None and en is not None and float(en) > float(st) + 1.0) else default_seg_dur
            seg_dur = max(3.0, raw_dur + (xfade_pad if idx < n_scenes else 0.0))
            sp = k_dir / f"seg_{w}x{h}_{idx:02d}.mp4"
            render_motion_scene_video(ip, sp, seg_dur, w, h, scene_idx=idx - 1, cfg=m_cfg, preset="ultrafast")
            segs.append(sp)
        if not segs:
            raise RuntimeError(f"[KARAOKE V3 GUARD] 0 images downloaded for {w}x{h}.")
        raw_v = k_dir / f"backdrop_{w}x{h}.mp4"
        concat_video_segments_with_xfade(segs, raw_v, m_cfg, preset="ultrafast")
        print(f"[KARAOKE V3 BACKDROP] Cached {raw_v.name} ({w}x{h}, dur={probe_duration(raw_v):.2f}s)", flush=True)
        return raw_v

    def _mux_product(raw_v: Path, aud_src: Path, w: int, h: int, ass_fid: str, out_mp4: Path, tag: str) -> None:
        ass_p = k_dir / f"sub_{tag}_{w}x{h}.ass"
        has_ass = False
        if ass_fid and drive_download(drive, ass_fid, ass_p, min_bytes=50):
            raw_ass = ass_p.read_text(encoding="utf-8", errors="ignore")
            if "[Events]" in raw_ass:
                ass_p.write_text(normalize_karaoke_ass_2row(raw_ass, w, h), encoding="utf-8")
                has_ass = True
        ass_esc = ass_p.as_posix().replace(":", "\\:")
        a_dur, v_dur = probe_duration(aud_src), probe_duration(raw_v)
        fin_dur = min(a_dur, v_dur) if (a_dur > 5 and v_dur > 5) else max(a_dur, v_dur)
        vf_fade = f",fade=t=out:st={max(1.0, fin_dur - coda_fade):.2f}:d={coda_fade:.1f}" if fin_dur > 6 else ""
        af_fade = f"afade=t=out:st={max(1.0, fin_dur - max(2.0, coda_fade - 0.5)):.2f}:d={max(2.0, coda_fade - 0.5):.1f}:curve=exp" if fin_dur > 6 else "anull"
        lg_s = 156 if w >= h else 142
        lg_rx = 85 if w >= h else 65
        if logo and logo.exists():
            fc = (
                (f"[0:v]ass='{ass_esc}'[vsub];" if has_ass else "[0:v]null[vsub];")
                + f"[2:v]scale={lg_s}:{lg_s},format=rgba,split[lg_rgb][lg_a];"
                + "[lg_rgb]eq=brightness='0.18*sin(2*PI*t/1.4)':saturation='1.0+0.25*sin(2*PI*t/1.4)':eval=frame,format=rgba[lg_p];"
                + "[lg_a]alphaextract[lg_mask];[lg_p][lg_mask]alphamerge[lg];"
                + f"[vsub][lg]overlay=W-w-{lg_rx}:H-h-30:shortest=1:format=auto{vf_fade},format=yuv420p[vout];"
                + f"[1:a]{af_fade}[aout]"
            )
            run_ffmpeg([
                "ffmpeg", "-y", "-i", str(raw_v), "-i", str(aud_src), "-framerate", str(m_cfg.fps), "-loop", "1", "-i", str(logo),
                "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", "-movflags", "+faststart", str(out_mp4),
            ], f"kv3_mix_{tag}_{w}x{h}")
        else:
            vf = (f"ass='{ass_esc}'{vf_fade},format=yuv420p") if has_ass else f"null{vf_fade},format=yuv420p"
            run_ffmpeg([
                "ffmpeg", "-y", "-i", str(raw_v), "-i", str(aud_src), "-vf", vf, "-af", af_fade,
                "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", "-movflags", "+faststart", str(out_mp4),
            ], f"kv3_mix_nologo_{tag}_{w}x{h}")
        print(f"[KARAOKE V3 OK] Built {out_mp4.name} ({w}x{h}, ass={has_ass})", flush=True)

    max_dur = max(float(p.get("duration_sec") or 180.0) for p in products if isinstance(p, dict))
    bg_16 = _build_backdrop(1920, 1080, ("image_16x9_drive_id", "image_16_9_drive_id", "image_16x9_id", "image_drive_id"), max_dur) if aspect in ("both", "16:9") else None
    bg_9 = _build_backdrop(1080, 1920, ("image_9x16_drive_id", "image_9_16_drive_id", "image_9x16_id"), max_dur) if aspect in ("both", "9:16") else None

    last_16, last_9, last_p16, last_p9 = "", "", "", ""
    total_vids = 0
    for idx, prod in enumerate(products, 1):
        if not isinstance(prod, dict):
            continue
        pcode = _ascii_slug(str(prod.get("product_code") or f"P{idx:02d}")).upper()
        aud_p = _reassemble_prod_audio(prod, pcode)

        yt = prod.get("youtube_16x9") if isinstance(prod.get("youtube_16x9"), dict) else {}
        if bg_16 and yt:
            out_16 = work_dir / f"{base_name}_{pcode}_16x9.mp4"
            ass_16 = str(yt.get("subtitle_ass_drive_id") or "").strip()
            _mux_product(bg_16, aud_p, 1920, 1080, ass_16, out_16, f"{pcode}_16")
            last_16 = drive_upload(drive, out_16, out_yt_folder, "video/mp4")
            yt_txt = (str(yt.get("title") or "").strip() + "\n\n" + str(yt.get("description") or "").strip()).strip()
            p16_path = work_dir / f"{base_name}_{pcode}_16x9.txt"
            p16_path.write_text(yt_txt, encoding="utf-8")
            last_p16 = drive_upload(drive, p16_path, out_posts_folder, "text/plain")
            total_vids += 1

        fb = prod.get("facebook_9x16") if isinstance(prod.get("facebook_9x16"), dict) else {}
        allow_fb = bool(prod.get("allow_facebook_publish", True)) and not bool(prod.get("youtube_only", False))
        if bg_9 and fb and allow_fb:
            out_9 = work_dir / f"{base_name}_{pcode}_9x16.mp4"
            ass_9 = str(fb.get("subtitle_ass_drive_id") or "").strip()
            _mux_product(bg_9, aud_p, 1080, 1920, ass_9, out_9, f"{pcode}_9")
            last_9 = drive_upload(drive, out_9, out_fb_folder, "video/mp4")
            fb_txt = str(fb.get("post_text") or "").strip()
            p9_path = work_dir / f"{base_name}_{pcode}_9x16.txt"
            p9_path.write_text(fb_txt, encoding="utf-8")
            last_p9 = drive_upload(drive, p9_path, out_posts_folder, "text/plain")
            total_vids += 1

    print(f"[KARAOKE V3 COMPLETE] Rendered & uploaded {total_vids} videos across {len(products)} products.", flush=True)
    return last_16, last_9, last_p16, last_p9


LIVE_PROGRESS_FILE_ID = "1wHRzr6lgzHl6MMRcErWeBanHfnAUhJqX"


def _kch_sync_live_progress(drive, github_pct: int, stage_text: str, detail_text: str = "", mxh_pct: int = 0) -> None:
    """Real-time sync of Step 8 render progress into LIVE_PIPELINE_PROGRESS.json for Ubuntu UI."""
    try:
        import io as _io
        from datetime import timedelta as _td
        from googleapiclient.http import MediaIoBaseUpload as _MediaUpload
        raw = drive.files().get_media(fileId=LIVE_PROGRESS_FILE_ID).execute()
        prog = json.loads(raw.decode("utf-8"))
        if not isinstance(prog, dict):
            return
        now_vn = (datetime.now(timezone.utc) + _td(hours=7)).strftime("%Y-%m-%d %H:%M:%S +07:00")
        now_ts = time.time()
        gh_p = max(0, min(100, int(github_pct)))
        mx_p = max(0, min(100, int(mxh_pct)))
        overall = int(round((100 + 100 + gh_p + mx_p) / 4.0))
        run_id = str(os.environ.get("GITHUB_RUN_ID") or "").strip()
        prog["active"] = True
        prog["status"] = "RUNNING"
        prog["stage"] = stage_text
        prog["updated_at_vn"] = now_vn
        prog["gemini_percent"] = 100
        prog["drive_percent"] = 100
        prog["github_percent"] = gh_p
        prog["mxh_percent"] = mx_p
        prog["overall_percent"] = overall
        prog["percent"] = overall
        stages = prog.setdefault("stages", {})
        gh_st = stages.setdefault("github", {"label": "GITHUB ACTIONS"})
        gh_st["state"] = "COMPLETED" if gh_p >= 100 else "RUNNING"
        gh_st["percent"] = gh_p
        gh_st["detail"] = detail_text or stage_text
        mx_st = stages.setdefault("mxh", {"label": "MXH"})
        if mx_p > 0:
            mx_st["state"] = "COMPLETED" if mx_p >= 100 else "RUNNING"
            mx_st["percent"] = mx_p
        pj = prog.get("parallel_jobs")
        if isinstance(pj, dict) and run_id and run_id in pj and isinstance(pj[run_id], dict):
            pj[run_id]["stage"] = stage_text
            pj[run_id]["overall_percent"] = overall
            pj[run_id]["percent"] = overall
            pj[run_id]["github_percent"] = gh_p
            pj[run_id]["mxh_percent"] = mx_p
            pj[run_id]["updated_at_vn"] = now_vn
            pj[run_id]["updated_at_ts"] = now_ts
        buf = _io.BytesIO(json.dumps(prog, ensure_ascii=False, indent=2).encode("utf-8"))
        drive.files().update(
            fileId=LIVE_PROGRESS_FILE_ID,
            media_body=_MediaUpload(buf, mimetype="application/json", resumable=False),
        ).execute()
        print(f"[LIVE-PROGRESS] GitHub={gh_p}% | MXH={mx_p}% | Total={overall}% | {stage_text}", flush=True)
    except Exception as _exc:
        print(f"[LIVE-PROGRESS WARN] {_exc}", flush=True)


def _safe_parse_ky(val, fallback: int = 0) -> int:
    """Auto-Sanitizer: safely coerce int/string/filename into positive Ky integer."""
    import re as _re
    if isinstance(val, bool):
        return fallback
    if isinstance(val, int):
        return val
    s = str(val or "").strip()
    if not s:
        return fallback
    try:
        return int(s)
    except Exception:
        pass
    m = _re.search(r"(?:ky|kỳ|tap|tập|ep|episode)[^0-9]{0,4}(\d+)", s, _re.IGNORECASE)
    if not m:
        m = _re.search(r"(\d+)", s)
    return int(m.group(1)) if m else fallback


def main() -> None:
    parser = argparse.ArgumentParser(description="KONCAUHE Clean FFmpeg-Only Cloud Render Engine v3")
    parser.add_argument("--book-id", default="", help="Optional book ID")
    parser.add_argument("--ky", type=_safe_parse_ky, default=0, help="Target Ky number (0 = auto from queue)")
    parser.add_argument("--aspect", default="both", choices=("both", "16:9", "9:16"))
    parser.add_argument("--dry-run", action="store_true", help="Isolate output to dry-run folder; never touch production folders or progress.json")
    parser.add_argument("--dry-run-folder-id", default="", help="Google Drive folder ID for isolated dry-run output")
    args = parser.parse_args()

    drive = build_drive_service()
    q_fid, q_name, job = load_queue_job(drive, args.ky)
    if "HANDOVER_V3" in str(job.get("schema_version") or "").upper() or isinstance(job.get("four_stage_structure"), dict):
        import re as _re
        _ct = str(job.get("content_type") or job.get("mode") or "AUDIOSTORY").upper()
        _norm_ky = (
            _safe_parse_ky(job.get("ky"), 0)
            or _safe_parse_ky(job.get("episode_number"), 0)
            or _safe_parse_ky(job.get("episode_code"), 0)
            or _safe_parse_ky(job.get("episode_title") or job.get("title"), 0)
            or _safe_parse_ky(q_name, 0)
            or _safe_parse_ky(args.ky, 0)
        )
        if _norm_ky > 0:
            job["ky"] = _norm_ky
            job["episode_number"] = _norm_ky
        if not job.get("title") and job.get("episode_title"):
            job["title"] = str(job.get("episode_title"))
        _ac = job.setdefault("audio_config", {})
        if "KARAOKE" not in _ct:
            _pc = str(_ac.get("purpose_code") or job.get("purpose_code") or "ST").strip()
            _bi = str(_ac.get("bgm_id") or job.get("bgm_id") or "KCH-BGM-01-ST").strip()
            job.setdefault("purpose_code", _pc)
            job.setdefault("bgm_id", _bi)
            _ac.setdefault("purpose_code", _pc)
            _ac.setdefault("bgm_id", _bi)
        _sp = job.setdefault("social_posts", {})
        if isinstance(_sp, dict):
            _yt = _sp.get("youtube_16x9") if isinstance(_sp.get("youtube_16x9"), dict) else {}
            if _yt and not _sp.get("youtube_post"):
                _yt_txt = (str(_yt.get("title") or "").strip() + "\n\n" + str(_yt.get("description") or "").strip()).strip()
                _sp["youtube_post"] = _yt_txt
                _sp.setdefault("youtube_description", _yt_txt)
            _fb = _sp.get("facebook_9x16") if isinstance(_sp.get("facebook_9x16"), dict) else {}
            if _fb and not _sp.get("facebook_post"):
                _fb_txt = str(_fb.get("post_text") or "").strip()
                _sp["facebook_post"] = _fb_txt
                _sp.setdefault("facebook_description", _fb_txt)
        _fss = job.get("four_stage_structure") if isinstance(job.get("four_stage_structure"), dict) else {}
        _body = _fss.get("stage_c_body") if isinstance(_fss.get("stage_c_body"), dict) else {}
        _v3_scenes = _body.get("scenes") if isinstance(_body.get("scenes"), list) else []
        if not _v3_scenes and isinstance(job.get("visual_scenes"), list):
            _v3_scenes = job["visual_scenes"]
        if _v3_scenes and not job.get("scenes"):
            _norm_scenes, _img16, _img9, _durs = [], [], [], []
            for _sc in _v3_scenes:
                if not isinstance(_sc, dict):
                    continue
                _ns = dict(_sc)
                _id16 = _sc.get("image_16x9_drive_id") or _sc.get("image_16_9_drive_id") or ""
                _id9 = _sc.get("image_9x16_drive_id") or _sc.get("image_9_16_drive_id") or ""
                if _id16:
                    _ns["image_16x9_drive_id"] = _id16
                    _img16.append(_id16)
                if _id9:
                    _ns["image_9x16_drive_id"] = _id9
                    _img9.append(_id9)
                if _sc.get("audio_start") is not None and _ns.get("start_sec") is None:
                    _ns["start_sec"] = _sc["audio_start"]
                if _sc.get("audio_end") is not None and _ns.get("end_sec") is None:
                    _ns["end_sec"] = _sc["audio_end"]
                if _sc.get("duration") is not None and _ns.get("duration_sec") is None:
                    _ns["duration_sec"] = _sc["duration"]
                _durs.append(float(_ns.get("duration_sec") or 0.0))
                _norm_scenes.append(_ns)
            job["scenes"] = _norm_scenes
            _vc = job.setdefault("video_config", {})
            if _img16:
                _vc.setdefault("scene_images_16x9", _img16)
            if _img9:
                _vc.setdefault("scene_images_9x16", _img9)
            if any(d > 0 for d in _durs):
                _vc.setdefault("scene_durations", _durs)
        print(f"[HANDOVER_V3_ADAPTER] Normalized ky={job.get('ky')} purpose={job.get('purpose_code')} bgm={job.get('bgm_id')} scenes={len(job.get('scenes') or [])}", flush=True)
    dry_run_folder = str(args.dry_run_folder_id or job.get("dry_run_output_folder_id") or "").strip()
    is_dry_run = bool(args.dry_run or job.get("dry_run") or dry_run_folder)
    if is_dry_run and not dry_run_folder:
        raise RuntimeError("[DRY-RUN HARD BLOCK] dry_run=true requires explicit dry_run_output_folder_id.")
    if is_dry_run:
        job["auto_publish"] = False
        job["allow_facebook_publish"] = False
        print(f"[DRY-RUN ISOLATION] Output redirected -> {dry_run_folder} | auto_publish=FALSE | production folders untouched", flush=True)
    out_yt_folder = dry_run_folder if is_dry_run else YT_FOLDER_ID
    out_fb_folder = dry_run_folder if is_dry_run else FB_FOLDER_ID
    out_posts_folder = dry_run_folder if is_dry_run else POSTS_FOLDER_ID
    # [RECOVERY_V2 PRE-RENDER PREFLIGHT GATE + AUTO-SANITIZER SELF-HEAL]
    from koncauhe_preflight_gate import run_preflight_gate as _kch_run_preflight
    _pf_ok, _pf_errs, _ = _kch_run_preflight(job, stage="pre_render")
    if not _pf_ok:
        _heal_ky = (
            _safe_parse_ky(job.get("ky"), 0)
            or _safe_parse_ky(job.get("episode_number"), 0)
            or _safe_parse_ky(q_name, 0)
            or _safe_parse_ky(args.ky, 0)
        )
        _sp_heal = job.get("social_posts")
        if _heal_ky > 0 and isinstance(_sp_heal, dict):
            _healed_any = False
            _next_ky = _heal_ky + 1
            for _pk in ("youtube_post", "youtube_description", "facebook_post", "facebook_description"):
                _txt = str(_sp_heal.get(_pk) or "").strip()
                if not _txt:
                    continue
                _lines = _txt.splitlines()
                if _lines and f"Kỳ {_heal_ky}" not in _lines[0] and f"Kỳ {_heal_ky:02d}" not in _lines[0]:
                    _lines[0] = f"Kỳ {_heal_ky} | " + _lines[0]
                    _healed_any = True
                _joined = "\n".join(_lines)
                if f"Kỳ {_next_ky}" not in _joined and f"Kỳ {_next_ky:02d}" not in _joined:
                    _teaser = f"✨ Mời quý khán thính giả đón chờ Kỳ {_next_ky} kế tiếp trên KONCAUHE!"
                    if "📌 " in _joined:
                        _joined = _joined.replace("📌 ", _teaser + "\n\n📌 ", 1)
                    else:
                        _joined = _joined + "\n\n" + _teaser
                    _healed_any = True
                _sp_heal[_pk] = _joined
            if _healed_any:
                print(f"[AUTO-HEAL PREFLIGHT] Normalized Kỳ {_heal_ky} / Kỳ {_next_ky} metadata, re-verifying Preflight Gate...", flush=True)
                _pf_ok, _pf_errs, _ = _kch_run_preflight(job, stage="pre_render")
    if not _pf_ok:
        raise RuntimeError("[PREFLIGHT-GATE HARD BLOCK] " + " | ".join(map(str, _pf_errs)))
    print("[PREFLIGHT-GATE PASS] Pre-render gate verified.", flush=True)
    ep = job.get("episode") if isinstance(job.get("episode"), dict) else {}
    target_ky = (
        _safe_parse_ky(ep.get("number"), 0)
        or _safe_parse_ky(job.get("episode_number"), 0)
        or _safe_parse_ky(job.get("ky"), 0)
        or _safe_parse_ky(args.ky, 0)
        or _safe_parse_ky(q_name, 0)
    )
    mode_str = str(job.get("mode") or job.get("content_type") or q_name).upper()
    is_karaoke = "KARAOKE" in mode_str
    title = sanitize_display_title(str(job.get("title") or job.get("song_title_original") or ep.get("full_title") or ep.get("chapter_title") or q_name))
    base_name = resolve_base_name(job, q_name, target_ky)

    print(f"[KCH-CLEAN-ENGINE-V3] Job={q_name} | mode={'KARAOKE' if is_karaoke else 'AUDIOSTORY'} | ky={target_ky} | base={base_name}", flush=True)
    if not is_dry_run:
        _kch_sync_live_progress(drive, 38, f"Đang tải tài nguyên ảnh & âm thanh ({title})...")

    with tempfile.TemporaryDirectory(prefix="kch_render_") as tmp:
        work_dir = Path(tmp)
        brand = download_brand_assets(drive, job, work_dir)
        mp4_inst: Path | None = None
        if is_karaoke and isinstance(job.get("products"), list) and len(job["products"]) > 0:
            id_16, id_9, id_p16, id_p9 = render_karaoke_v3_products(
                drive, job, args.aspect, base_name, brand, work_dir,
                out_yt_folder, out_fb_folder, out_posts_folder,
            )
        else:
            if is_karaoke:
                mp4_16, mp4_9, mp4_inst = render_karaoke(drive, job, args.aspect, base_name, brand, work_dir)
            else:
                mp4_16, mp4_9 = render_audiostory(drive, job, args.aspect, base_name, brand, work_dir)

            yt_post, fb_post = extract_dual_posts(job, title)
            post_16 = work_dir / f"{base_name}_16x9.txt"
            post_9 = work_dir / f"{base_name}_9x16.txt"
            post_16.write_text(yt_post, encoding="utf-8")
            post_9.write_text(fb_post, encoding="utf-8")

            if not is_dry_run:
                _kch_sync_live_progress(drive, 90, f"Đang tải video 16:9 & 9:16 lên Google Drive ({title})...")
            id_16 = drive_upload(drive, mp4_16, out_yt_folder, "video/mp4") if mp4_16 else ""
            id_9 = drive_upload(drive, mp4_9, out_fb_folder, "video/mp4") if mp4_9 else ""
            id_p16 = drive_upload(drive, post_16, out_posts_folder, "text/plain")
            id_p9 = drive_upload(drive, post_9, out_posts_folder, "text/plain")

        if mp4_inst and mp4_inst.exists():
            ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
            inst_title = sanitize_display_title(str(ac.get("instrumental_title") or f"{title} | Nhạc Không Lời"))
            inst_post = work_dir / f"{base_name}_INSTRUMENTAL_16x9.txt"
            inst_post.write_text(
                f"{inst_title}\n\n"
                "Giai điệu hòa tấu nhạc cụ truyền thống Tây Nguyên êm dịu, không lời, thích hợp nghe tĩnh tâm và thưởng thức âm hưởng đại ngàn.\n\n"
                "🌐 Các kênh chính thức của KONCAUHE:\n"
                "• Website: https://koncauhe.info.vn\n"
                "• YouTube chính & YouTube Giữa Đại Ngàn: @koncauhechannel\n"
                "• Fanpage Facebook: Kon Cau He & DÀ DỜNG\n\n"
                "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — Xin Đấng Emmanuel luôn ở cùng quý khán thính giả.\n\n"
                "#NhacKhongLoi #HoaTauTayNguyen #NhacCuTayNguyen #KONCAUHE #CentralHighlandsMusic #InstrumentalMusic",
                encoding="utf-8",
            )
            drive_upload(drive, mp4_inst, out_yt_folder, "video/mp4")
            drive_upload(drive, inst_post, out_posts_folder, "text/plain")

    if is_dry_run:
        print(f"DRY-RUN DONE Ky {target_ky}: folder={dry_run_folder} | 16x9={id_16} | 9x16={id_9} | post={id_p16},{id_p9}", flush=True)
        return

    data_dir = ROOT_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    prog_path = data_dir / "progress.json"
    prog = json.loads(prog_path.read_text(encoding="utf-8")) if prog_path.exists() else {}
    prog.update({
        "active": False,
        "status": "COMPLETED",
        "book_id": args.book_id or str(job.get("book_id") or ""),
        "book_title": str(job.get("book_title") or ""),
        "last_completed_ky": max(int(prog.get("last_completed_ky", 0)), target_ky),
        "last_title": title,
        "last_drive_16x9": id_16,
        "last_drive_9x16": id_9,
        "last_drive_post": f"{id_p16},{id_p9}",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })
    prog_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2), encoding="utf-8")
    _kch_sync_live_progress(drive, 100, f"Đã render & lưu Drive xong ({title}) · Chuyển sang xuất bản MXH...")
    print(f"DONE Ky {target_ky}: 16x9={id_16} | 9x16={id_9} | post={id_p16},{id_p9}", flush=True)


if __name__ == "__main__":
    main()
