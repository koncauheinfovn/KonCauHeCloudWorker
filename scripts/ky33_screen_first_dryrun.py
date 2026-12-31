#!/usr/bin/env python3
"""KONCAUHE Ky 33 Screen-First V6.3 Dry-Run Pipeline (0% hardcode, 384k acoustic BGM)."""
import base64
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

sys.path.insert(0, str(Path(__file__).resolve().parent))
from koncauhe_preflight_gate import run_preflight_gate

MANIFEST_ID = "12lxWciZeRO9oAXuBv986tEFDCwUPxMjD"
SCREEN_CFG_ID = "1r99C1fGH4bo7YlnJkadDRHYGb-JLHNKF"
BGM_CATALOG_ID = "1EALGdB2xEajhMqOjMrUeLkw4uVT_1Jdg"
DRYRUN_FOLDER_ID = "1RZcKvRLKlXXDBYh1JnfedG8RbkBG_9lH"
ASSETS_FOLDER_ID = "1uIXoMI3E4YD0hBBrush8ITCf17XNNSzF"


def build_drive():
    raw_json = ""
    b64_val = os.environ.get("KCH_TOKEN_DRIVE_B64", "").strip()
    if b64_val:
        raw_bytes = base64.b64decode(b64_val)
        try:
            raw_json = gzip.decompress(raw_bytes).decode("utf-8")
        except Exception:
            raw_json = raw_bytes.decode("utf-8")
    if not raw_json:
        raw_json = (
            os.environ.get("GOOGLE_DRIVE_TOKEN_JSON", "").strip()
            or os.environ.get("GDRIVE_TOKEN_JSON", "").strip()
        )
    if not raw_json:
        local_tok = Path("/home/its/KonCauHeAuto/token_drive_sheets.json")
        if local_tok.exists():
            raw_json = local_tok.read_text(encoding="utf-8")
    if not raw_json:
        raise RuntimeError("Missing Drive credentials")
    tok_path = Path("/tmp/kch_runtime_drive_token.json")
    tok_path.write_text(raw_json, encoding="utf-8")
    creds = Credentials.from_authorized_user_info(json.loads(raw_json))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False), str(tok_path)


def dl(drive, file_id: str, dest: Path, force: bool = False) -> Path:
    if not force and dest.exists() and dest.stat().st_size > 1000:
        return dest
    req = drive.files().get_media(fileId=file_id)
    with open(dest, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    print(f"[DL OK] {dest.name} ({dest.stat().st_size} B)", flush=True)
    return dest


def main():
    print(f"[ENV] ffmpeg={shutil.which('ffmpeg')} ffprobe={shutil.which('ffprobe')}", flush=True)
    drive, tok_path = build_drive()
    work = Path("/tmp/ky33_screen_first_v63")
    work.mkdir(parents=True, exist_ok=True)

    screen_cfg = json.loads(dl(drive, SCREEN_CFG_ID, work / "SCREEN_COMMAND_CONFIG.json", force=True).read_text(encoding="utf-8"))
    bgm_cat = json.loads(dl(drive, BGM_CATALOG_ID, work / "PURPOSE_BGM_CATALOG_44.json", force=True).read_text(encoding="utf-8"))
    manifest = json.loads(dl(drive, MANIFEST_ID, work / "DRYRUN_KY33_SCREEN_LOCKED_V63.json", force=True).read_text(encoding="utf-8"))

    ctrl = screen_cfg.get("KONCAUHE_CONTROL_CONFIG", {})
    active_book = ctrl.get("active_book", {})
    last_act = screen_cfg.get("last_screen_action", {}).get("control_label", "")
    kieu_phoi = last_act.split("=", 1)[1].strip() if "=" in last_act else "KB+SB+SUB"
    include_author_intro = bool(active_book.get("include_author_intro", False))
    video_types = screen_cfg.get("publish_options", {}).get("video_types", ["16:9", "9:16"])
    aspect_arg = "both" if ("16:9" in video_types and "9:16" in video_types) else ("16:9" if "16:9" in video_types else "9:16")

    st_bgm = bgm_cat["purposes"]["ST"]
    if not st_bgm.get("verified_acoustic", False):
        raise RuntimeError("[HARD BLOCK] BGM ST chua verified_acoustic=true!")

    print(
        f"[SCREEN-FIRST LOCK] book={active_book.get('title')} | kieu_phoi={kieu_phoi} "
        f"| include_author_intro={include_author_intro} | aspect={aspect_arg} "
        f"| bgm={st_bgm['filename']} ({st_bgm['bitrate_kbps']}k)",
        flush=True,
    )

    bgm_raw = dl(drive, st_bgm["drive_file_id"], work / st_bgm["filename"])
    bgm_sha = hashlib.sha256(bgm_raw.read_bytes()).hexdigest()
    if bgm_sha != st_bgm["sha256"]:
        raise RuntimeError(f"SHA-256 BGM mismatch: {bgm_sha}")
    print(f"[BGM ACOUSTIC VERIFIED] {bgm_raw.name} | sha256={bgm_sha[:16]}", flush=True)

    gong_raw = dl(drive, manifest["audio_spec"]["sfx_gong_3s"]["file_id"], work / "KONCAUHE_GONG_3S_48k.m4a")
    voice_norm = []
    for seg in manifest["audio_spec"]["voice_segments"]:
        raw_wav = dl(drive, seg["file_id"], work / seg["filename"])
        norm_wav = work / f"norm_{seg['filename']}"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_wav), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        voice_norm.append(norm_wav)

    gong_wav = work / "norm_gong_3s.wav"
    sil_05 = work / "sil_05.wav"
    subprocess.run(["ffmpeg", "-y", "-i", str(gong_raw), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(gong_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.5", "-c:a", "pcm_s16le", str(sil_05)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    timeline = voice_norm[:4] + [sil_05, gong_wav, sil_05] + voice_norm[4:] + [sil_05, gong_wav]
    concat_txt = work / "voice_concat.txt"
    concat_txt.write_text("\n".join(f"file '{p}'" for p in timeline), encoding="utf-8")
    voice_full = work / "ky33_voice_gong_timeline.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(voice_full)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(voice_full),
    ]).decode().strip())

    master_m4a = work / "ky33_master_audio_screen_locked_384k.m4a"
    fade_start = max(0.0, dur - 2.5)
    fc = (
        f"[0:a]asplit=2[v_mix][v_sc];"
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,volume=0.22[bgm_bed];"
        f"[bgm_bed][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=450:makeup=1[bgm_ducked];"
        f"[v_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"afade=t=out:st={fade_start:.3f}:d=2.5,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11[outa]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-i", str(voice_full), "-i", str(bgm_raw),
        "-filter_complex", fc, "-map", "[outa]",
        "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "384k", str(master_m4a),
    ], check=True)
    print(f"[MASTER 384K OK] {master_m4a.name} ({master_m4a.stat().st_size} B, {dur:.2f}s)", flush=True)

    media = MediaFileUpload(str(master_m4a), mimetype="audio/mp4", resumable=True)
    up = drive.files().create(
        body={"name": master_m4a.name, "parents": [ASSETS_FOLDER_ID]},
        media_body=media, fields="id,name,size,webViewLink",
    ).execute()
    print(f"[DRIVE UPLOAD OK] {up['name']} | id={up['id']} | {up.get('webViewLink')}", flush=True)

    gate_job = {
        "ky": 33,
        "category": active_book.get("category", "AUDIOSTORY"),
        "purpose_id": st_bgm["bgm_id"],
        "bgm_file_id": st_bgm["drive_file_id"],
        "bgm_filename": st_bgm["filename"],
        "verified_acoustic": True,
        "kieu_phoi": kieu_phoi,
        "include_author_intro": include_author_intro,
        "dry_run": True,
        "auto_publish": False,
        "audio_master_file_id": up["id"],
    }
    ok_pre, errs_pre, _ = run_preflight_gate(gate_job, stage="pre_render")
    ok_pub, errs_pub, _ = run_preflight_gate(gate_job, stage="pre_publish")
    print(f"[PREFLIGHT pre_render] ok={ok_pre} errs={errs_pre}", flush=True)
    print(f"[PREFLIGHT pre_publish] ok={ok_pub} errs={errs_pub}", flush=True)
    if not ok_pre:
        raise SystemExit(1)

    env = os.environ.copy()
    env["GOOGLE_OAUTH_TOKEN_FILE"] = tok_path
    env["KONCAUHE_KY33_MASTER_AUDIO_ID"] = up["id"]
    env["KONCAUHE_KY33_MANIFEST_ID"] = MANIFEST_ID
    env["KONCAUHE_SCREEN_COMMAND_CONFIG_ID"] = SCREEN_CFG_ID
    env["KONCAUHE_KIEU_PHOI"] = kieu_phoi
    env["KONCAUHE_INCLUDE_AUTHOR_INTRO"] = "true" if include_author_intro else "false"
    env["KONCAUHE_AUDIO_BITRATE"] = "384k"
    env["KONCAUHE_AUTO_PUBLISH"] = "false"
    res = subprocess.run([
        sys.executable, "scripts/koncauhe_cloud_render.py",
        "--ky", "33", "--aspect", aspect_arg,
        "--dry-run", "--dry-run-folder-id", DRYRUN_FOLDER_ID,
    ], env=env)
    print("DRY-RUN RENDER EXIT CODE:", res.returncode, flush=True)
    raise SystemExit(res.returncode)


if __name__ == "__main__":
    main()
