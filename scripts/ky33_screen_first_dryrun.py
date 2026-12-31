#!/usr/bin/env python3
"""KONCAUHE Ky 33 Screen-First V6.3 Dry-Run Pipeline (0% hardcode, 384k acoustic BGM, Full HD 16:9 & 9:16)."""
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


def ensure_ffmpeg():
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    print("[ENV] Installing ffmpeg + fonts-noto-core on runner...", flush=True)
    subprocess.run(["sudo", "apt-get", "update", "-qq"], check=True)
    subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "ffmpeg", "fonts-noto-core"], check=True)
    assert shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg install failed"
    print(f"[ENV OK] ffmpeg={shutil.which('ffmpeg')} ffprobe={shutil.which('ffprobe')}", flush=True)


def find_font() -> str:
    for cand in [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if Path(cand).exists():
            return cand
    return ""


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
    creds = Credentials.from_authorized_user_info(json.loads(raw_json))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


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


def probe_duration(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]).decode().strip())


def normalize_clip(src: Path, dst: Path, w: int, h: int, fps: int = 25):
    subprocess.run([
        "ffmpeg", "-y", "-i", str(src),
        "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "384k",
        "-movflags", "+faststart", str(dst),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_aspect(drive, work: Path, aspect: str, scene_ids: list[str], intro_id: str, outro_id: str, logo_path: Path, master_audio: Path, dur: float, font_path: str) -> Path:
    is_16x9 = aspect == "16x9"
    w, h = (1920, 1080) if is_16x9 else (1080, 1920)
    fps = 25
    xfade_d = 1.2
    n_scenes = len(scene_ids)
    scene_d = (dur + (n_scenes - 1) * xfade_d) / n_scenes
    frames = int(round(scene_d * fps))

    scene_clips = []
    for idx, fid in enumerate(scene_ids):
        img = dl(drive, fid, work / f"scene_{aspect}_{idx+1:02d}.png")
        clip = work / f"kb_{aspect}_{idx+1:02d}.mp4"
        if idx % 2 == 0:
            zp = f"zoompan=z='min(zoom+0.00025,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps}"
        else:
            zp = f"zoompan=z='if(lte(on,1),1.10,max(zoom-0.00025,1.00))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps}"
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},{zp},format=yuv420p"
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", str(img),
            "-vf", vf, "-t", f"{scene_d:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", str(clip),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        scene_clips.append(clip)
        print(f"[KB {aspect}] scene {idx+1}/{n_scenes} OK ({scene_d:.1f}s)", flush=True)

    # xfade chain + logo bottom-right (R07) + top CTA every 60s for 9s (R08)
    transitions = ["fade", "dissolve", "smoothleft"]
    inputs = []
    for c in scene_clips:
        inputs.extend(["-i", str(c)])
    inputs.extend(["-i", str(logo_path), "-i", str(master_audio)])
    logo_idx = n_scenes
    audio_idx = n_scenes + 1

    fparts = []
    prev = "[0:v]"
    cur_off = scene_d - xfade_d
    for i in range(1, n_scenes):
        tr = transitions[(i - 1) % len(transitions)]
        out_lbl = f"[xf{i}]"
        fparts.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={xfade_d}:offset={cur_off:.3f}{out_lbl}")
        prev = out_lbl
        cur_off += scene_d - xfade_d

    logo_w = 150 if is_16x9 else 130
    fparts.append(f"[{logo_idx}:v]scale={logo_w}:-1[lg]")
    fparts.append(f"{prev}[lg]overlay=W-w-24:H-h-24[vlg]")

    cta_txt = (
        "Dang ky kenh KONCAUHE • Thich • Chia se • koncauhe.info.vn"
        if is_16x9 else
        "Theo doi trang KONCAUHE • Thich • Chia se • koncauhe.info.vn"
    )
    if font_path:
        fs = 30 if is_16x9 else 28
        fparts.append(
            f"[vlg]drawtext=fontfile='{font_path}':text='{cta_txt}':fontsize={fs}:fontcolor=white:"
            f"box=1:boxcolor=black@0.55:boxborderw=14:x=(w-text_w)/2:y=32:"
            f"enable='between(mod(t,60),10,19)'[vfinal]"
        )
        vmap = "[vfinal]"
    else:
        vmap = "[vlg]"

    body_mp4 = work / f"body_{aspect}.mp4"
    subprocess.run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(fparts),
        "-map", vmap, "-map", f"{audio_idx}:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(body_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[BODY {aspect} OK] {body_mp4.stat().st_size} B", flush=True)

    intro_raw = dl(drive, intro_id, work / f"shared_intro_{aspect}.mp4")
    outro_raw = dl(drive, outro_id, work / f"shared_outro_{aspect}.mp4")
    intro_norm = work / f"norm_intro_{aspect}.mp4"
    outro_norm = work / f"norm_outro_{aspect}.mp4"
    normalize_clip(intro_raw, intro_norm, w, h, fps)
    normalize_clip(outro_raw, outro_norm, w, h, fps)

    final_name = f"33_DRYRUN_KONCAUHE_Dieu_Cha_Ong_Phan_I_Ky33_Thien_Chua_Ba_Ngoi_P2_{aspect}.mp4"
    final_mp4 = work / final_name
    clist = work / f"concat_{aspect}.txt"
    clist.write_text(f"file '{intro_norm}'\nfile '{body_mp4}'\nfile '{outro_norm}'\n", encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(clist),
        "-c", "copy", "-movflags", "+faststart", str(final_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Post-render QA probe
    info = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,sample_rate,bit_rate:format=duration,size",
        "-of", "json", str(final_mp4),
    ]).decode()
    print(f"[FINAL MP4 {aspect} QA] {final_mp4.name} | {info.strip()[:400]}", flush=True)
    return final_mp4


def main():
    ensure_ffmpeg()
    font_path = find_font()
    drive = build_drive()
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

    st_bgm = bgm_cat["purposes"]["ST"]
    if not st_bgm.get("verified_acoustic", False):
        raise RuntimeError("[HARD BLOCK] BGM ST chua verified_acoustic=true!")

    print(
        f"[SCREEN-FIRST LOCK] book={active_book.get('title')} | kieu_phoi={kieu_phoi} "
        f"| include_author_intro={include_author_intro} | video_types={video_types} "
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

    dur = probe_duration(voice_full)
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
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[MASTER 384K OK] {master_m4a.name} ({master_m4a.stat().st_size} B, {dur:.2f}s)", flush=True)

    media = MediaFileUpload(str(master_m4a), mimetype="audio/mp4", resumable=True)
    up_aud = drive.files().create(
        body={"name": master_m4a.name, "parents": [ASSETS_FOLDER_ID]},
        media_body=media, fields="id,name,size,webViewLink",
    ).execute()
    print(f"[AUDIO UPLOAD OK] {up_aud['name']} | id={up_aud['id']}", flush=True)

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
        "audio_master_file_id": up_aud["id"],
    }
    ok_pre, errs_pre, _ = run_preflight_gate(gate_job, stage="pre_render")
    ok_pub, errs_pub, _ = run_preflight_gate(gate_job, stage="pre_publish")
    print(f"[PREFLIGHT pre_render] ok={ok_pre} errs={errs_pre}", flush=True)
    print(f"[PREFLIGHT pre_publish] ok={ok_pub} errs={errs_pub}", flush=True)
    if not ok_pre:
        raise SystemExit(1)

    logo_path = dl(drive, manifest["brand_assets_4stage"]["logo_png"], work / "logo.png")
    brand = manifest["brand_assets_4stage"]
    vis = manifest["visual_scenes_separate_no_crop"]

    for aspect_label, aspect_key, s_ids, in_id, out_id in [
        ("16:9", "16x9", vis["scenes_16x9"], brand["shared_intro_16x9"], brand["shared_outro_16x9"]),
        ("9:16", "9x16", vis["scenes_9x16"], brand["shared_intro_9x16"], brand["shared_outro_9x16"]),
    ]:
        if aspect_label not in video_types:
            continue
        mp4_path = render_aspect(drive, work, aspect_key, s_ids, in_id, out_id, logo_path, master_m4a, dur, font_path)
        up_vid = drive.files().create(
            body={"name": mp4_path.name, "parents": [DRYRUN_FOLDER_ID]},
            media_body=MediaFileUpload(str(mp4_path), mimetype="video/mp4", resumable=True),
            fields="id,name,size,webViewLink",
        ).execute()
        print(f"[MP4 UPLOAD OK] {up_vid['name']} ({up_vid.get('size')} B) | {up_vid.get('webViewLink')}", flush=True)

    print("[KY33 DRY-RUN COMPLETE] Both MP4s uploaded to KY33_TEST (auto_publish=false).", flush=True)


if __name__ == "__main__":
    main()
