#!/usr/bin/env python3
"""KONCAUHE Clean Cloud Render Engine v2 (Pure FFmpeg-Only — Zero OCR, Zero AI Fallback).

Strict responsibility separation:
- Gemini prepares 100% of verified scripts, 16:9 & 9:16 images, voice/music audio, ASS lyrics, and posts on Drive.
- GitHub Actions performs ONLY resilient Drive download -> FFmpeg Full HD 16:9 & 9:16 assembly -> Drive upload.
- AudioStory mixes continuous gentle Central Highlands BGM + subtle Gong SFX at every scene transition.
- Supports per-scene prebuilt WAVs AND master audio auto-slicing (explicit start_sec/end_sec or proportional text-length split).
- Supports AudioStory, Render Now, Yalyau, and Karaoke (inline or Drive ASS + pulsing circular logo + companion Instrumental 16:9).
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


def _ascii_slug(text: str, max_len: int = 72) -> str:
    norm = unicodedata.normalize("NFKD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    clean = "".join(ch for ch in norm if not unicodedata.combining(ch))
    clean = re.sub(r"[^A-Za-z0-9]+", "_", clean).strip("_")
    return (clean[:max_len].strip("_") or "KONCAUHE_VIDEO")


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
                status, resp = req.next_chunk(num_retries=5)
                if status is not None:
                    print(f"[DriveUpload] {local_path.name}: {int(status.progress() * 100)}%", flush=True)
            fid = resp.get("id", "")
            print(f"[DriveUpload] Uploaded {local_path.name} -> {fid}", flush=True)
            return fid
        except RETRY_EXCS as exc:
            print(f"[DriveUpload] Socket/SSL error {attempt}/6 for {local_path.name}: {exc}", flush=True)
            if attempt >= 6:
                raise
            time.sleep(min(60, 5 * attempt))
    raise RuntimeError(f"Drive upload failed after retries: {local_path.name}")


def probe_duration(media_path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
            text=True,
        ).strip()
        return float(out or "0")
    except Exception:
        return 0.0


def run_ffmpeg(cmd: list[str], label: str = "ffmpeg") -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or "")[-1200:]
        raise RuntimeError(f"[{label}] FFmpeg failed (code={proc.returncode}):\n{tail}")


def load_queue_job(drive, target_ky: int) -> tuple[str, str, dict]:
    """Load exact Gemini-prepared JSON job from Drive with zero fallback to Ky 01."""
    explicit_id = (os.environ.get("TARGET_JSON_DRIVE_ID") or os.environ.get("QUEUE_FILE_ID") or "").strip()
    explicit_name = (os.environ.get("TARGET_JSON_NAME") or os.environ.get("QUEUE_FILE_NAME") or "").strip()

    if explicit_id:
        raw = drive.files().get_media(fileId=explicit_id).execute().decode("utf-8", errors="ignore")
        meta = drive.files().get(fileId=explicit_id, fields="id,name").execute()
        return explicit_id, str(meta.get("name") or explicit_name or f"JOB_{explicit_id}.json"), json.loads(raw)

    if explicit_name:
        q = f"'{QUEUE_FOLDER_ID}' in parents and name contains '{explicit_name}' and trashed = false"
        res = drive.files().list(q=q, fields="files(id,name)", pageSize=10).execute().get("files", [])
        if res:
            fid, fname = res[0]["id"], res[0]["name"]
            raw = drive.files().get_media(fileId=fid).execute().decode("utf-8", errors="ignore")
            return fid, fname, json.loads(raw)

    q = (
        f"'{QUEUE_FOLDER_ID}' in parents and "
        "(name contains 'RENDER_NOW_' or name contains 'KARAOKE_') and "
        "name contains '.json' and trashed = false"
    )
    files = drive.files().list(q=q, fields="files(id,name,modifiedTime)", orderBy="modifiedTime desc", pageSize=50).execute().get("files", [])
    skip_prefixes = ("DONE_", "RECALLED_", "ARCHIVE_", "ARCHIVED_", "BLOCKED_", "HOLD_", "CANCELLED_", "REPLACED_", "SUPERSEDED_", "OLD_")
    ready_statuses = ("READY_FOR_GITHUB_RENDER_NOW", "READY_FOR_RENDER")
    for f in files:
        nm = f["name"]
        if nm.startswith(skip_prefixes):
            continue
        try:
            raw = drive.files().get_media(fileId=f["id"]).execute().decode("utf-8", errors="ignore")
            data = json.loads(raw)
        except Exception:
            continue
        ep = data.get("episode") if isinstance(data.get("episode"), dict) else {}
        ep_num = int(ep.get("number") or data.get("episode_number") or data.get("ky") or 0)
        if target_ky > 0 and ep_num == target_ky:
            return f["id"], nm, data
        if target_ky <= 0 and str(data.get("status") or "") in ready_statuses:
            return f["id"], nm, data

    raise RuntimeError(f"[QUEUE GUARD] No valid Gemini JSON job found on Drive (target_ky={target_ky}).")


def download_brand_assets(drive, job: dict, work_dir: Path) -> dict[str, Path]:
    """Download shared KONCAUHE Intro/Outro/Logo/BGM/Gong from Drive with canonical defaults."""
    brand_dir = work_dir / "brand"
    brand_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}

    ba = job.get("brand_assets") if isinstance(job.get("brand_assets"), dict) else {}
    bal = job.get("brand_assets_lock") if isinstance(job.get("brand_assets_lock"), dict) else {}
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}

    id_map = {
        "intro_16x9": (
            ba.get("intro_16x9_drive_id") or ba.get("intro_16x9_id") or ba.get("intro_16x9_file_id")
            or ba.get("shared_intro_16x9") or ba.get("shared_intro_16x9_id") or DEFAULT_BRAND_IDS["intro_16x9"]
        ),
        "intro_9x16": (
            ba.get("intro_9x16_drive_id") or ba.get("intro_9x16_id") or ba.get("intro_9x16_file_id")
            or ba.get("shared_intro_9x16") or ba.get("shared_intro_9x16_id") or DEFAULT_BRAND_IDS["intro_9x16"]
        ),
        "outro_16x9": (
            ba.get("outro_16x9_drive_id") or ba.get("outro_16x9_id") or ba.get("outro_16x9_file_id")
            or ba.get("shared_outro_16x9") or ba.get("shared_outro_16x9_id") or DEFAULT_BRAND_IDS["outro_16x9"]
        ),
        "outro_9x16": (
            ba.get("outro_9x16_drive_id") or ba.get("outro_9x16_id") or ba.get("outro_9x16_file_id")
            or ba.get("shared_outro_9x16") or ba.get("shared_outro_9x16_id") or DEFAULT_BRAND_IDS["outro_9x16"]
        ),
        "bgm": job.get("bgm_drive_id") or ac.get("bgm_drive_id") or ba.get("bgm_drive_id") or ba.get("bgm_id") or DEFAULT_BRAND_IDS["bgm"],
        "gong": (
            job.get("gong_drive_id") or ac.get("gong_drive_id") or ba.get("gong_drive_id")
            or ba.get("gong_3s_file_id") or ba.get("gong_id") or DEFAULT_BRAND_IDS["gong"]
        ),
        "logo": (
            ba.get("logo_drive_id") or ba.get("logo_id") or ba.get("logo_file_id") or ba.get("logo_png")
            or bal.get("logo_png") or bal.get("logo_drive_id") or DEFAULT_BRAND_IDS["logo"]
        ),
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
    print(f"[BRAND ASSETS] Loaded: {sorted(out.keys())}", flush=True)
    return out


def extract_dual_posts(job: dict, fallback_title: str) -> tuple[str, str]:
    """Extract prebuilt YouTube & Facebook post text cleanly from any Gemini JSON format."""
    def _flatten(obj) -> str:
        if isinstance(obj, str):
            return obj.strip()
        if isinstance(obj, dict):
            parts = []
            title = str(obj.get("title") or "").strip()
            body = str(obj.get("description") or obj.get("post_text") or obj.get("caption") or obj.get("body") or "").strip()
            tags = obj.get("hashtags")
            if title and title not in body:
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
    if not yt:
        yt = f"{fallback_title}\n\nSản xuất bởi KONCAUHE.INFO.VN."
    if not fb:
        fb = yt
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


def build_audiostory_video(items: list[dict], out_mp4: Path, w: int, h: int, brand: dict[str, Path], tmp_dir: Path, use_shared_io: bool, bgm_vol: float = 0.12) -> None:
    """Assemble Full HD 16:9 or 9:16 AudioStory with gentle Ken Burns, logo, subtle Gong SFX, and continuous BGM."""
    logo = brand.get("logo")
    bgm = brand.get("bgm")
    gong = brand.get("gong")
    seg_mp4s = []

    for idx, it in enumerate(items, 1):
        img: Path = it["image"]
        aud: Path = it["audio"]
        dur = max(2.0, probe_duration(aud))
        frames = max(60, int(round(dur * 30)))
        seg_p = tmp_dir / f"as_{w}x{h}_seg_{idx:02d}.mp4"

        seg_aud = aud
        if idx > 1 and gong and gong.exists():
            seg_aud_sfx = tmp_dir / f"as_{w}x{h}_aud_{idx:02d}.wav"
            run_ffmpeg([
                "ffmpeg", "-y", "-i", str(aud), "-i", str(gong),
                "-filter_complex",
                "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay=450|450[v];"
                "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.22,afade=t=out:st=1.8:d=1.2[g];"
                "[v][g]amix=inputs=2:duration=first:normalize=0[aout]",
                "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(seg_aud_sfx),
            ], f"gong_sfx_{idx}")
            seg_aud = seg_aud_sfx
            dur = max(2.0, probe_duration(seg_aud))
            frames = max(60, int(round(dur * 30)))

        zoom_expr = "min(zoom+0.00018,1.06)" if (idx % 2 == 1) else "max(1.06-0.00018*on,1.00)"
        vf_base = (
            f"scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=increase,"
            f"crop={int(w*1.12)}:{int(h*1.12)},"
            f"zoompan=z='{zoom_expr}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=30,"
            f"fade=t=in:st=0:d=0.45,fade=t=out:st={max(0.5, dur-0.45):.2f}:d=0.45,format=yuv420p"
        )
        if logo and logo.exists():
            lg_s = 148 if w >= h else 132
            lg_rx = 72 if w >= h else 54
            fc = (
                f"[0:v]{vf_base}[vmain];"
                f"[2:v]scale={lg_s}:{lg_s},format=rgba[lg];"
                f"[vmain][lg]overlay=W-w-{lg_rx}:H-h-30:shortest=1:format=auto,format=yuv420p[vout]"
            )
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-t", f"{dur:.2f}", "-i", str(img),
                "-i", str(seg_aud), "-loop", "1", "-t", f"{dur:.2f}", "-i", str(logo),
                "-filter_complex", fc, "-map", "[vout]", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", str(seg_p),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-t", f"{dur:.2f}", "-i", str(img),
                "-i", str(seg_aud), "-vf", vf_base, "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-shortest", str(seg_p),
            ]
        run_ffmpeg(cmd, f"as_seg_{w}x{h}_{idx:02d}")
        seg_mp4s.append(seg_p)

    body_dry = tmp_dir / f"as_body_dry_{w}x{h}.mp4"
    lst = tmp_dir / f"as_list_{w}x{h}.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_mp4s) + "\n", encoding="utf-8")
    run_ffmpeg(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(body_dry)], "as_concat")

    body_mp4 = body_dry
    if bgm and bgm.exists():
        body_dur = max(3.0, probe_duration(body_dry))
        body_bgm = tmp_dir / f"as_body_bgm_{w}x{h}.mp4"
        fade_out_st = max(1.0, body_dur - 2.5)
        run_ffmpeg([
            "ffmpeg", "-y", "-i", str(body_dry),
            "-stream_loop", "-1", "-t", f"{body_dur:.2f}", "-i", str(bgm),
            "-filter_complex",
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voice];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={bgm_vol:.3f},"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_st:.2f}:d=2.5[music];"
            f"[voice][music]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
            "-movflags", "+faststart", str(body_bgm),
        ], f"as_mix_bgm_{w}x{h}")
        body_mp4 = body_bgm
        print(f"[BGM MIX OK] Continuous Central Highlands BGM mixed at volume={bgm_vol:.2f} ({body_dur:.1f}s)", flush=True)

    intro_p = brand.get("intro_16x9" if w >= h else "intro_9x16") if use_shared_io else None
    outro_p = brand.get("outro_16x9" if w >= h else "outro_9x16") if use_shared_io else None
    wrap_shared_intro_outro(body_mp4, out_mp4, intro_p, outro_p, w, h, tmp_dir)
    print(f"[AUDIOSTORY OK] Built {out_mp4.name} ({w}x{h}, {probe_duration(out_mp4):.1f}s)", flush=True)


def render_audiostory(drive, job: dict, aspect: str, base_name: str, brand: dict[str, Path], work_dir: Path) -> tuple[Path | None, Path | None]:
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
    scenes = job.get("scenes") if isinstance(job.get("scenes"), list) else []
    fallback_16 = vc.get("scene_images_16x9") if isinstance(vc.get("scene_images_16x9"), list) else []
    fallback_9 = vc.get("scene_images_9x16") if isinstance(vc.get("scene_images_9x16"), list) else []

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

    # Precompute proportional fallback slices if scenes omit start_sec/end_sec
    weights = [max(20, len(str(s.get("text") or s.get("narration") or ""))) for s in scenes]
    total_w = sum(weights) or len(scenes)
    master_dur = float(job.get("duration_seconds") or 0.0)

    items_16: list[dict] = []
    items_9: list[dict] = []
    ok_16 = 0
    ok_9 = 0
    cursor_sec = 0.0

    for idx, sc in enumerate(scenes, 1):
        if not isinstance(sc, dict):
            continue
        wav_path = scene_dir / f"scene_{idx:02d}.wav"
        per_scene_aid = str(
            sc.get("prebuilt_audio_file_id") or sc.get("audio_file_id") or sc.get("audio_drive_id")
            or sc.get("voice_audio_drive_id") or sc.get("prebuilt_audio_drive_id") or sc.get("tts_audio_drive_id") or ""
        ).strip()
        got_audio = False
        if per_scene_aid:
            raw_aud = scene_dir / f"scene_{idx:02d}_raw.audio"
            if drive_download(drive, per_scene_aid, raw_aud, min_bytes=1000):
                run_ffmpeg(["ffmpeg", "-y", "-i", str(raw_aud), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)], f"norm_aud_{idx}")
                got_audio = True
        if not got_audio and master_audio_id:
            if master_audio_path is None:
                cand = scene_dir / "master_audio.bin"
                if drive_download(drive, master_audio_id, cand, min_bytes=2000):
                    master_audio_path = cand
                    probed = probe_duration(cand)
                    if probed > 1.0:
                        master_dur = probed
            if master_audio_path is not None:
                st = float(sc.get("start_sec") if sc.get("start_sec") is not None else cursor_sec)
                en = float(sc.get("end_sec") or 0.0)
                if en <= st + 0.5:
                    dur_sc = float(sc.get("duration_sec") or 0.0)
                    if dur_sc <= 0.5 and master_dur > 1.0:
                        dur_sc = master_dur * (weights[idx - 1] / total_w)
                    en = st + dur_sc
                cursor_sec = en
                if en > st + 0.5:
                    run_ffmpeg([
                        "ffmpeg", "-y", "-ss", f"{st:.3f}", "-to", f"{en:.3f}",
                        "-i", str(master_audio_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path),
                    ], f"slice_aud_{idx}")
                    got_audio = True
        if not got_audio:
            raise RuntimeError(f"[STRICT_GEMINI_AUDIO_REQUIRED] Scene {idx} has neither per-scene audio nor sliceable master audio.")

        if aspect in ("both", "16:9"):
            fb16 = str(fallback_16[idx - 1]) if (idx - 1) < len(fallback_16) else ""
            fid16 = str(sc.get("image_16x9_drive_id") or sc.get("image_16x9_id") or sc.get("image_drive_id") or fb16).strip()
            p16 = scene_dir / f"scene_{idx:02d}_16x9.png"
            if drive_download(drive, fid16, p16, min_bytes=5000):
                ok_16 += 1
                items_16.append({"audio": wav_path, "image": p16})
        if aspect in ("both", "9:16"):
            fb9 = str(fallback_9[idx - 1]) if (idx - 1) < len(fallback_9) else ""
            fid9 = str(sc.get("image_9x16_drive_id") or sc.get("image_9x16_id") or fb9).strip()
            p9 = scene_dir / f"scene_{idx:02d}_9x16.png"
            if drive_download(drive, fid9, p9, min_bytes=5000):
                ok_9 += 1
                items_9.append({"audio": wav_path, "image": p9})

    total = len(scenes)
    min_req = max(1, int(0.8 * total))
    if aspect in ("both", "16:9") and ok_16 < min_req:
        raise RuntimeError(f"[PRO GUARDRAIL] Only {ok_16}/{total} real 16:9 images downloaded — aborting!")
    if aspect in ("both", "9:16") and ok_9 < min_req:
        raise RuntimeError(f"[PRO GUARDRAIL] Only {ok_9}/{total} real 9:16 images downloaded — aborting!")

    use_io = bool(job.get("use_shared_intro_outro", True)) and not (job.get("skip_shared_intro") and job.get("skip_shared_outro"))
    bgm_vol = float(ac.get("bgm_volume") or 0.12)
    mp4_16 = (work_dir / f"{base_name}_16x9.mp4") if aspect in ("both", "16:9") else None
    mp4_9 = (work_dir / f"{base_name}_9x16.mp4") if aspect in ("both", "9:16") else None

    if mp4_16:
        build_audiostory_video(items_16, mp4_16, 1920, 1080, brand, scene_dir, use_io, bgm_vol=bgm_vol)
    if mp4_9:
        build_audiostory_video(items_9, mp4_9, 1080, 1920, brand, scene_dir, use_io, bgm_vol=bgm_vol)
    return mp4_16, mp4_9


def render_karaoke(drive, job: dict, aspect: str, base_name: str, brand: dict[str, Path], work_dir: Path) -> tuple[Path | None, Path | None, Path | None]:
    """Assemble Karaoke Full HD 16:9 & 9:16 (+ optional Instrumental 16:9) with OMR ASS + pulsing circular logo."""
    ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
    vc = job.get("video_config") if isinstance(job.get("video_config"), dict) else {}
    if not ac.get("omr_musicxml_verified"):
        raise RuntimeError("BLOCKED_BY_CODE_LOCK: Karaoke requires omr_musicxml_verified=true from Audiveris OMR.")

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
    use_io = bool(job.get("use_shared_intro_outro", False)) and not (job.get("skip_shared_intro") and job.get("skip_shared_outro"))
    coda_fade = float(vc.get("smooth_coda_fade_out_sec") or 3.0)

    def _build_k(w: int, h: int, img_keys: tuple[str, ...], ass_key: str, ass_drive_keys: tuple[str, ...], aud_src: Path, out_mp4: Path, burn_ass: bool = True) -> None:
        segs = []
        a_dur_total = max(10.0, probe_duration(aud_src))
        default_seg_dur = a_dur_total / max(1, len(scenes))
        for idx, sc in enumerate(scenes, 1):
            fid = next((str(sc.get(k) or "").strip() for k in img_keys if str(sc.get(k) or "").strip()), "")
            ip = k_dir / f"k_{w}x{h}_{idx:02d}.png"
            if not ip.exists() and not drive_download(drive, fid, ip, min_bytes=5000):
                continue
            st = sc.get("start_sec")
            en = sc.get("end_sec")
            dur = (float(en) - float(st)) if (st is not None and en is not None and float(en) > float(st) + 1.0) else default_seg_dur
            sp = k_dir / f"k_{w}x{h}_{idx:02d}_{out_mp4.stem[:12]}.mp4"
            run_ffmpeg([
                "ffmpeg", "-y", "-loop", "1", "-t", f"{max(2.0, dur):.2f}", "-i", str(ip),
                "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p", str(sp),
            ], f"k_seg_{idx}")
            segs.append(sp)
        if not segs:
            raise RuntimeError(f"[KARAOKE GUARD] 0 images downloaded for {w}x{h}.")
        cl = k_dir / f"klist_{w}x{h}_{out_mp4.stem[:12]}.txt"
        cl.write_text("\n".join(f"file '{p.as_posix()}'" for p in segs) + "\n", encoding="utf-8")
        raw_v = k_dir / f"kraw_{w}x{h}_{out_mp4.stem[:12]}.mp4"
        run_ffmpeg(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(cl), "-c", "copy", str(raw_v)], "k_concat")

        ass_p = k_dir / f"karaoke_{w}x{h}.ass"
        has_ass = False
        if burn_ass:
            ass_content = str(vc.get(ass_key) or "").strip()
            if "[Events]" in ass_content:
                ass_p.write_text(ass_content, encoding="utf-8")
                has_ass = True
            else:
                ass_fid = next((str(ac.get(k) or "").strip() for k in ass_drive_keys if str(ac.get(k) or "").strip()), "")
                if ass_fid and drive_download(drive, ass_fid, ass_p, min_bytes=50):
                    has_ass = "[Events]" in ass_p.read_text(encoding="utf-8", errors="ignore")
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
                "ffmpeg", "-y", "-i", str(raw_v), "-i", str(aud_src), "-framerate", "30", "-loop", "1", "-i", str(logo),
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
        _build_k(
            1920, 1080,
            ("image_16x9_drive_id", "image_16x9_id", "image_drive_id"),
            "ass_content_16x9", ("karaoke_ass_16x9_drive_id", "karaoke_ass_drive_id"),
            audio_p, mp4_16, burn_ass=True,
        )
    if mp4_9:
        _build_k(
            1080, 1920,
            ("image_9x16_drive_id", "image_9x16_id"),
            "ass_content_9x16", ("karaoke_ass_9x16_drive_id", "karaoke_ass_drive_id"),
            audio_p, mp4_9, burn_ass=True,
        )

    # Companion YouTube Instrumental 16:9 (no ASS lyrics) if provided by Gemini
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


def main() -> None:
    parser = argparse.ArgumentParser(description="KONCAUHE Clean FFmpeg-Only Cloud Render Engine v2")
    parser.add_argument("--book-id", default="", help="Optional book ID")
    parser.add_argument("--ky", type=int, default=0, help="Target Ky number (0 = auto from queue)")
    parser.add_argument("--aspect", default="both", choices=("both", "16:9", "9:16"))
    args = parser.parse_args()

    drive = build_drive_service()
    q_fid, q_name, job = load_queue_job(drive, args.ky)
    ep = job.get("episode") if isinstance(job.get("episode"), dict) else {}
    target_ky = int(ep.get("number") or job.get("episode_number") or job.get("ky") or args.ky or 0)
    mode_str = str(job.get("mode") or job.get("content_type") or q_name).upper()
    is_karaoke = "KARAOKE" in mode_str
    title = str(job.get("title") or job.get("song_title_original") or ep.get("full_title") or ep.get("chapter_title") or q_name)
    base_name = resolve_base_name(job, q_name, target_ky)

    print(f"[KCH-CLEAN-ENGINE-V2] Job={q_name} | mode={'KARAOKE' if is_karaoke else 'AUDIOSTORY'} | ky={target_ky} | base={base_name}", flush=True)

    with tempfile.TemporaryDirectory(prefix="kch_render_") as tmp:
        work_dir = Path(tmp)
        brand = download_brand_assets(drive, job, work_dir)
        mp4_inst: Path | None = None
        if is_karaoke:
            mp4_16, mp4_9, mp4_inst = render_karaoke(drive, job, args.aspect, base_name, brand, work_dir)
        else:
            mp4_16, mp4_9 = render_audiostory(drive, job, args.aspect, base_name, brand, work_dir)

        yt_post, fb_post = extract_dual_posts(job, title)
        post_16 = work_dir / f"{base_name}_16x9.txt"
        post_9 = work_dir / f"{base_name}_9x16.txt"
        post_16.write_text(yt_post, encoding="utf-8")
        post_9.write_text(fb_post, encoding="utf-8")

        id_16 = drive_upload(drive, mp4_16, YT_FOLDER_ID, "video/mp4") if mp4_16 else ""
        id_9 = drive_upload(drive, mp4_9, FB_FOLDER_ID, "video/mp4") if mp4_9 else ""
        id_p16 = drive_upload(drive, post_16, POSTS_FOLDER_ID, "text/plain")
        id_p9 = drive_upload(drive, post_9, POSTS_FOLDER_ID, "text/plain")

        if mp4_inst and mp4_inst.exists():
            ac = job.get("audio_config") if isinstance(job.get("audio_config"), dict) else {}
            inst_title = str(ac.get("instrumental_title") or f"Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — {title}")
            inst_post = work_dir / f"{base_name}_INSTRUMENTAL_16x9.txt"
            inst_post.write_text(
                f"{inst_title}\n\nGiai điệu hòa tấu nhạc cụ Tây Nguyên êm dịu, không lời, thích hợp nghe tĩnh tâm và thưởng thức âm hưởng đại ngàn.\nSản xuất bởi KONCAUHE.INFO.VN.\n\n#NhacKhongLoi #HoaTauTayNguyen #NhacCuTayNguyen #KonCauHe",
                encoding="utf-8",
            )
            drive_upload(drive, mp4_inst, YT_FOLDER_ID, "video/mp4")
            drive_upload(drive, inst_post, POSTS_FOLDER_ID, "text/plain")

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
    print(f"DONE Ky {target_ky}: 16x9={id_16} | 9x16={id_9} | post={id_p16},{id_p9}", flush=True)


if __name__ == "__main__":
    main()
