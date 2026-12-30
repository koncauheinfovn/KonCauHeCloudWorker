from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AudioStoryBroadcastConfig:
    """Broadcast-grade audio mastering and mixing parameters for AudioStory."""

    sample_rate: int = 48000
    channels: int = 2
    audio_bitrate: str = "384k"
    target_lufs: float = -16.0
    true_peak_db: float = -1.5
    lra: float = 11.0
    highpass_hz: int = 80
    denoise_nf_db: float = -25.0
    enable_denoise: bool = True
    enable_loudnorm: bool = True
    bgm_volume: float = 0.11
    bgm_lowpass_hz: int = 2800
    gong_volume: float = 0.22
    gong_fade_in_sec: float = 0.08
    gong_fade_out_sec: float = 1.2
    enable_ducking: bool = True
    enable_closing_gong: bool = True
    segment_microfade_sec: float = 0.015

    @classmethod
    def from_job(cls, ac: dict) -> "AudioStoryBroadcastConfig":
        if not isinstance(ac, dict):
            return cls()
        raw_gong = float(ac.get("gong_volume") or 0.22)
        raw_bgm = float(ac.get("bgm_volume") or 0.11)
        return cls(
            sample_rate=int(ac.get("sample_rate_hz") or 48000),
            channels=int(ac.get("channels") or 2),
            audio_bitrate=str(ac.get("audio_bitrate") or "384k").strip() or "384k",
            target_lufs=float(ac.get("target_lufs") or -16.0),
            true_peak_db=float(ac.get("true_peak_db") or -1.5),
            lra=float(ac.get("lra") or 11.0),
            highpass_hz=max(40, min(140, int(ac.get("highpass_hz") or 80))),
            denoise_nf_db=float(ac.get("denoise_nf_db") or -25.0),
            enable_denoise=bool(ac.get("enable_denoise", True)),
            enable_loudnorm=bool(ac.get("enable_loudnorm", True)),
            bgm_volume=max(0.04, min(0.22, raw_bgm)),
            bgm_lowpass_hz=max(1800, min(4000, int(ac.get("bgm_lowpass_hz") or 2800))),
            gong_volume=max(0.10, min(0.35, raw_gong)),
            gong_fade_in_sec=max(0.02, min(0.25, float(ac.get("gong_fade_in_sec") or 0.08))),
            gong_fade_out_sec=max(0.4, min(2.5, float(ac.get("gong_fade_out_sec") or 1.2))),
            enable_ducking=bool(ac.get("bgm_auto_ducking", True)),
            enable_closing_gong=bool(ac.get("enable_closing_gong", True)),
            segment_microfade_sec=max(0.005, min(0.05, float(ac.get("segment_microfade_sec") or 0.015))),
        )


def _run_ffmpeg(cmd: list[str], label: str) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        err_tail = (res.stderr or res.stdout or "")[-1200:]
        raise RuntimeError(f"[AUDIO_ENGINE FFMPEG FAIL:{label}] rc={res.returncode}\n{err_tail}")


def probe_audio_stream(media_path: Path) -> dict:
    """Inspect primary audio stream metadata using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_name,sample_rate,channels,bit_rate,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return {}
    try:
        data = json.loads(res.stdout or "{}")
    except Exception:
        return {}
    streams = data.get("streams") or []
    st = streams[0] if streams else {}
    fmt = data.get("format") or {}
    dur = float(st.get("duration") or fmt.get("duration") or 0.0)
    return {
        "codec_name": str(st.get("codec_name") or ""),
        "sample_rate": int(st.get("sample_rate") or 0),
        "channels": int(st.get("channels") or 0),
        "bit_rate": int(st.get("bit_rate") or 0),
        "duration": dur,
    }


def validate_audio_quality(media_path: Path, min_duration_sec: float = 1.0) -> dict:
    """Quality gate: reject missing, empty, corrupt, or invalid audio files before rendering."""
    if not media_path or not media_path.exists() or media_path.stat().st_size < 1000:
        raise RuntimeError(f"[AUDIO_QUALITY_GATE] Missing or too small audio file: {media_path}")
    info = probe_audio_stream(media_path)
    if not info or info.get("sample_rate", 0) < 16000 or info.get("channels", 0) < 1:
        raise RuntimeError(f"[AUDIO_QUALITY_GATE] Invalid audio stream in {media_path.name}: {info}")
    if info.get("duration", 0.0) < min_duration_sec:
        raise RuntimeError(
            f"[AUDIO_QUALITY_GATE] Audio too short ({info.get('duration', 0.0):.2f}s < {min_duration_sec:.2f}s): {media_path.name}"
        )
    print(
        f"[AUDIO GATE OK] {media_path.name} | codec={info['codec_name']} "
        f"sr={info['sample_rate']}Hz ch={info['channels']} dur={info['duration']:.2f}s",
        flush=True,
    )
    return info


def prepare_intact_voice_track(
    master_audio_path: Path | None,
    seg_wavs: list[Path],
    out_wav: Path,
    cfg: AudioStoryBroadcastConfig,
) -> tuple[float, list[float]]:
    """Build a 100% intact 48kHz stereo PCM voice track with zero speech slicing or acrossfade overlap."""
    if master_audio_path is not None and master_audio_path.exists():
        info = validate_audio_quality(master_audio_path, min_duration_sec=1.5)
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(master_audio_path),
                "-vn",
                "-ar",
                str(cfg.sample_rate),
                "-ac",
                str(cfg.channels),
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            "decode_intact_master_voice",
        )
        final_info = probe_audio_stream(out_wav)
        total_dur = max(1.5, final_info.get("duration") or info["duration"])
        print(f"[VOICE INTACT OK] Continuous master voice decoded without slicing ({total_dur:.2f}s)", flush=True)
        return total_dur, []

    if not seg_wavs:
        raise ValueError("prepare_intact_voice_track requires either master_audio_path or seg_wavs.")

    seg_durs: list[float] = []
    for wav in seg_wavs:
        info = validate_audio_quality(wav, min_duration_sec=0.5)
        seg_durs.append(max(0.5, info["duration"]))

    if len(seg_wavs) == 1:
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(seg_wavs[0]),
                "-vn",
                "-ar",
                str(cfg.sample_rate),
                "-ac",
                str(cfg.channels),
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            "decode_single_segment_voice",
        )
        return seg_durs[0], seg_durs

    mf = cfg.segment_microfade_sec
    cmd = ["ffmpeg", "-y"]
    for wav in seg_wavs:
        cmd.extend(["-i", str(wav)])

    fc_parts: list[str] = []
    concat_inputs: list[str] = []
    for idx, dur in enumerate(seg_durs):
        fade_out_st = max(0.0, dur - mf)
        lbl = f"vs{idx}"
        fc_parts.append(
            f"[{idx}:a]aformat=sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
            f"afade=t=in:st=0:d={mf:.3f},afade=t=out:st={fade_out_st:.3f}:d={mf:.3f}[{lbl}]"
        )
        concat_inputs.append(f"[{lbl}]")

    fc_parts.append("".join(concat_inputs) + f"concat=n={len(seg_wavs)}:v=0:a=1[vout]")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(fc_parts),
            "-map",
            "[vout]",
            "-ar",
            str(cfg.sample_rate),
            "-ac",
            str(cfg.channels),
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
    )
    _run_ffmpeg(cmd, "concat_segments_zero_overlap")
    total_dur = max(1.5, probe_audio_stream(out_wav).get("duration") or sum(seg_durs))
    print(
        f"[VOICE CONCAT OK] {len(seg_wavs)} segments joined sequentially with {int(mf * 1000)}ms micro-fades ({total_dur:.2f}s)",
        flush=True,
    )
    return total_dur, seg_durs


def compute_synced_scene_durations(
    raw_durations: list[float],
    target_total_dur: float,
    xfade_sec: float,
) -> list[float]:
    """Compute per-scene video durations so xfade-joined video matches intact voice duration exactly."""
    n = len(raw_durations)
    if n == 0:
        return []
    if n == 1:
        return [max(2.0, round(target_total_dur, 3))]

    eff_xf = max(0.0, float(xfade_sec))
    needed_sum = max(n * (eff_xf + 0.6), target_total_dur + (n - 1) * eff_xf)
    cleaned = [float(d) if (d and float(d) > 0.1) else 0.0 for d in raw_durations]
    pos_vals = [d for d in cleaned if d > 0.0]
    fallback = (sum(pos_vals) / len(pos_vals)) if pos_vals else (needed_sum / n)
    weights = [d if d > 0.0 else fallback for d in cleaned]
    w_sum = sum(weights) or float(n)

    min_scene = max(2.0, eff_xf + 0.6)
    durs = [max(min_scene, round(needed_sum * (w / w_sum), 3)) for w in weights]

    diff = round(needed_sum - sum(durs), 3)
    if abs(diff) > 0.001:
        if durs[-1] + diff >= min_scene:
            durs[-1] = round(durs[-1] + diff, 3)
        else:
            scale = needed_sum / sum(durs)
            durs = [round(d * scale, 3) for d in durs]
            durs[-1] = round(durs[-1] + (needed_sum - sum(durs)), 3)
    return durs


def master_audiostory_audio(
    voice_wav: Path,
    transition_offsets: list[float],
    gong_path: Path | None,
    bgm_path: Path | None,
    out_wav: Path,
    cfg: AudioStoryBroadcastConfig,
) -> float:
    """Apply broadcast vocal mastering, optional sidechain-ducked BGM, and calibrated Gong SFX."""
    info = validate_audio_quality(voice_wav, min_duration_sec=1.0)
    total_dur = max(1.5, info["duration"])
    has_gong = bool(gong_path and gong_path.exists() and gong_path.stat().st_size > 500)
    has_bgm = bool(bgm_path and bgm_path.exists() and bgm_path.stat().st_size > 500)

    gong_cues: list[float] = []
    if has_gong:
        for off in transition_offsets:
            gong_cues.append(max(0.15, round(off - 0.25, 3)))
        if cfg.enable_closing_gong and total_dur > 4.0:
            closing_t = round(max(1.0, total_dur - 2.40), 3)
            if not gong_cues or abs(closing_t - gong_cues[-1]) > 2.5:
                gong_cues.append(closing_t)

    cmd = ["ffmpeg", "-y", "-i", str(voice_wav)]
    next_idx = 1
    bgm_idx = -1
    gong_idx = -1
    if has_bgm:
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_dur:.3f}", "-i", str(bgm_path)])
        bgm_idx = next_idx
        next_idx += 1
    if has_gong and gong_cues:
        cmd.extend(["-i", str(gong_path)])
        gong_idx = next_idx
        next_idx += 1

    vocal_chain = [
        f"aformat=sample_rates={cfg.sample_rate}:channel_layouts=stereo",
        f"highpass=f={cfg.highpass_hz}",
    ]
    if cfg.enable_denoise:
        vocal_chain.append(f"afftdn=nf={cfg.denoise_nf_db:.1f}:tn=1")
    vocal_chain.append("acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180:makeup=1.5")
    if cfg.enable_loudnorm:
        vocal_chain.append(f"loudnorm=I={cfg.target_lufs:.1f}:TP={cfg.true_peak_db:.1f}:LRA={cfg.lra:.1f}")

    fc_parts: list[str] = [f"[0:a]{','.join(vocal_chain)},asplit=2[v_main][v_sc]"]
    mix_inputs = ["[v_main]"]

    if bgm_idx >= 0:
        fade_out_st = max(0.5, total_dur - 2.5)
        fc_parts.append(
            f"[{bgm_idx}:a]aformat=sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
            f"lowpass=f={cfg.bgm_lowpass_hz},volume={cfg.bgm_volume:.3f},"
            f"afade=t=in:st=0:d=1.8,afade=t=out:st={fade_out_st:.3f}:d=2.5[bgm_raw]"
        )
        if cfg.enable_ducking:
            fc_parts.append(
                "[bgm_raw][v_sc]sidechaincompress=threshold=0.025:ratio=4.5:attack=100:release=700:makeup=1[bgm_duck]"
            )
            mix_inputs.append("[bgm_duck]")
        else:
            mix_inputs.append("[bgm_raw]")
    else:
        fc_parts.append("[v_sc]anullsink")

    if gong_idx >= 0 and gong_cues:
        n_cues = len(gong_cues)
        split_labels = [f"gs{i}" for i in range(n_cues)]
        fc_parts.append(
            f"[{gong_idx}:a]aformat=sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
            f"volume={cfg.gong_volume:.3f},afade=t=in:st=0:d={cfg.gong_fade_in_sec:.2f},"
            f"afade=t=out:st=1.6:d={cfg.gong_fade_out_sec:.2f},"
            f"asplit={n_cues}" + "".join(f"[{lbl}]" for lbl in split_labels)
        )
        delayed_labels: list[str] = []
        for i, cue_sec in enumerate(gong_cues):
            ms = max(0, int(round(cue_sec * 1000)))
            dlbl = f"gd{i}"
            fc_parts.append(f"[{split_labels[i]}]adelay={ms}|{ms}[{dlbl}]")
            delayed_labels.append(f"[{dlbl}]")
        if n_cues == 1:
            mix_inputs.append(delayed_labels[0])
        else:
            fc_parts.append(
                "".join(delayed_labels) + f"amix=inputs={n_cues}:duration=longest:normalize=0[gong_bus]"
            )
            mix_inputs.append("[gong_bus]")

    if len(mix_inputs) == 1:
        fc_parts.append(f"{mix_inputs[0]}alimiter=limit=0.89:attack=5:release=60[aout]")
    else:
        fc_parts.append(
            "".join(mix_inputs)
            + f"amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=2:normalize=0,"
            + "alimiter=limit=0.89:attack=5:release=60[aout]"
        )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(fc_parts),
            "-map",
            "[aout]",
            "-ar",
            str(cfg.sample_rate),
            "-ac",
            str(cfg.channels),
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
    )
    _run_ffmpeg(cmd, "broadcast_master_mix")
    print(
        f"[BROADCAST MASTER OK] dur={total_dur:.1f}s | LUFS={cfg.target_lufs:.1f} TP={cfg.true_peak_db:.1f} | "
        f"gong_cues={len(gong_cues)} vol={cfg.gong_volume:.2f} | "
        f"bgm={'ducked' if (has_bgm and cfg.enable_ducking) else has_bgm} vol={cfg.bgm_volume:.2f}",
        flush=True,
    )
    return total_dur


def wrap_audiostory_single_pass(
    body_video: Path,
    master_wav: Path,
    logo_path: Path | None,
    intro_p: Path | None,
    outro_p: Path | None,
    out_mp4: Path,
    w: int,
    h: int,
    fps: int,
    cfg: AudioStoryBroadcastConfig,
    tmp_dir: Path,
) -> None:
    """Mux body video + lossless PCM master audio, then wrap Intro/Outro with single-pass AAC encoding."""
    body_lossless = tmp_dir / f"as_body_lossless_{w}x{h}.mkv"
    if logo_path and logo_path.exists():
        lg_s = 148 if w >= h else 132
        lg_rx = 72 if w >= h else 54
        fc = (
            f"[2:v]scale={lg_s}:{lg_s},format=rgba[lg];"
            f"[0:v][lg]overlay=W-w-{lg_rx}:H-h-30:shortest=1:format=auto,format=yuv420p[vout]"
        )
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(body_video),
                "-i",
                str(master_wav),
                "-framerate",
                str(fps),
                "-loop",
                "1",
                "-i",
                str(logo_path),
                "-filter_complex",
                fc,
                "-map",
                "[vout]",
                "-map",
                "1:a",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "pcm_s16le",
                "-shortest",
                str(body_lossless),
            ],
            f"body_lossless_logo_{w}x{h}",
        )
    else:
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(body_video),
                "-i",
                str(master_wav),
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c:v",
                "copy",
                "-c:a",
                "pcm_s16le",
                "-shortest",
                str(body_lossless),
            ],
            f"body_lossless_mux_{w}x{h}",
        )

    parts = [p for p in (intro_p, body_lossless, outro_p) if p and p.exists() and p.stat().st_size > 1000]
    if len(parts) == 1:
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(body_lossless),
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-ar",
                str(cfg.sample_rate),
                "-ac",
                str(cfg.channels),
                "-b:a",
                cfg.audio_bitrate,
                "-movflags",
                "+faststart",
                str(out_mp4),
            ],
            f"single_pass_aac_direct_{w}x{h}",
        )
        return

    ts_files: list[Path] = []
    for idx, src in enumerate(parts):
        ts_p = tmp_dir / f"as_wrap_{w}x{h}_{idx}.ts"
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-vf",
                f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-ar",
                str(cfg.sample_rate),
                "-ac",
                str(cfg.channels),
                "-b:a",
                cfg.audio_bitrate,
                "-bsf:v",
                "h264_mp4toannexb",
                "-f",
                "mpegts",
                str(ts_p),
            ],
            f"single_pass_ts_{idx}",
        )
        ts_files.append(ts_p)

    concat_str = "concat:" + "|".join(str(p) for p in ts_files)
    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-i",
            concat_str,
            "-c",
            "copy",
            "-bsf:a",
            "aac_adtstoasc",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        f"single_pass_concat_{w}x{h}",
    )
