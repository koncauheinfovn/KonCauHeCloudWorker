# -*- coding: utf-8 -*-
"""
Kiem tra toan ven luong H.264/AAC cua tep MP4 truoc khi dang Facebook / cat YouTube Shorts.
Neu phat hien loi bitstream (Invalid NAL unit, missing picture, AAC bands), tu dong re-encode sach.
"""
import os, subprocess

BAD_MARKERS = (
    "invalid nal unit",
    "missing picture in access unit",
    "error while decoding",
    "exceeds limit",
    "moov atom not found",
    "non-existing pps",
    "decode_slice_header error",
)

def verify_or_repair_mp4(mp4_path) -> str:
    mp4_path = str(mp4_path) if mp4_path else ''
    if not mp4_path or not os.path.exists(mp4_path):
        return mp4_path
    # Quet loi giai ma nhanh bang ffmpeg
    chk = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", mp4_path, "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    err_low = (chk.stderr or "").lower()
    is_corrupt = (chk.returncode != 0) or any(m in err_low for m in BAD_MARKERS)
    if not is_corrupt:
        return mp4_path

    print(f"[MP4-GUARD] Phat hien loi bitstream trong {os.path.basename(mp4_path)} -> tu dong sua sach...", flush=True)
    fixed_path = mp4_path + ".repaired.mp4"
    rep = subprocess.run(
        [
            "ffmpeg", "-y",
            "-fflags", "+genpts+discardcorrupt",
            "-err_detect", "ignore_err",
            "-i", mp4_path,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-profile:v", "high", "-level", "4.1",
            "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            fixed_path,
        ],
        capture_output=True,
        text=True,
    )
    if rep.returncode == 0 and os.path.exists(fixed_path) and os.path.getsize(fixed_path) > 100000:
        os.replace(fixed_path, mp4_path)
        print(f"[MP4-GUARD] Sua sach thanh cong {os.path.basename(mp4_path)}!", flush=True)
    else:
        if os.path.exists(fixed_path):
            os.remove(fixed_path)
        print(f"[MP4-GUARD] WARN sua that bai rc={rep.returncode}: {(rep.stderr or '')[:240]}", flush=True)
    return mp4_path
