"""Auto-guard for edge-tts (close code 1006 / rate-limit) & BrokenPipeError."""
import asyncio
import builtins
import os
import random
import sys
import time

_INSTALLED = False
_VI_FALLBACK_VOICES = [
    "vi-VN-NamMinhNeural",
    "vi-VN-HoaiMyNeural",
]

def _safe_print(*args, **kwargs):
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except Exception:
            pass

_ORIG_PRINT = builtins.print

def _extract_tts_params(comm):
    cfg = getattr(comm, "tts_config", None)
    voice = getattr(cfg, "voice", None) or getattr(comm, "voice", "") or "vi-VN-NamMinhNeural"
    rate = getattr(cfg, "rate", None) or getattr(comm, "rate", "+0%") or "+0%"
    volume = getattr(cfg, "volume", None) or getattr(comm, "volume", "+0%") or "+0%"
    pitch = getattr(cfg, "pitch", None) or getattr(comm, "pitch", "+0Hz") or "+0Hz"
    text = getattr(comm, "text", None)
    if not text:
        texts = getattr(comm, "texts", None)
        if isinstance(texts, (list, tuple)):
            text = " ".join(str(t) for t in texts if t)
    return str(text or ""), str(voice), str(rate), str(volume), str(pitch)

def _gtts_fallback(text: str, audio_fname: str, voice: str) -> bool:
    if not text.strip():
        return False
    try:
        from gtts import gTTS
        lang = "vi" if "vi-" in voice.lower() else "en"
        tts = gTTS(text=text, lang=lang, slow=False)
        tts.save(audio_fname)
        return os.path.exists(audio_fname) and os.path.getsize(audio_fname) > 512
    except Exception as exc:
        _safe_print(f"[TTS-GUARD] gTTS fallback failed: {exc}", flush=True)
        return False

def install():
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True

    # 1) Chống sập tiến trình do BrokenPipeError khi ghi stdout
    builtins.print = _safe_print

    # 2) Bọc edge_tts.Communicate.save với retry + backoff + xoay giọng + fallback gTTS
    try:
        import edge_tts
    except Exception:
        return

    orig_save = edge_tts.Communicate.save

    async def _guarded_save(self, audio_fname, metadata_fname=None):
        text, voice, rate, volume, pitch = _extract_tts_params(self)
        voices_to_try = [voice]
        if "vi-vn" in voice.lower():
            for v in _VI_FALLBACK_VOICES:
                if v.lower() != voice.lower():
                    voices_to_try.append(v)

        last_err = None
        delays = [2, 4, 8, 12, 18]
        for attempt, delay in enumerate(delays, start=1):
            cur_voice = voices_to_try[(attempt - 1) % len(voices_to_try)]
            try:
                if attempt == 1:
                    await orig_save(self, audio_fname, metadata_fname)
                else:
                    fresh = edge_tts.Communicate(
                        text=text,
                        voice=cur_voice,
                        rate=rate,
                        volume=volume,
                        pitch=pitch,
                    )
                    await orig_save(fresh, audio_fname, metadata_fname)

                if os.path.exists(audio_fname) and os.path.getsize(audio_fname) > 512:
                    return
                raise RuntimeError(f"Audio output empty/too small: {audio_fname}")
            except Exception as exc:
                last_err = exc
                wait_s = delay + random.uniform(0.3, 1.5)
                _safe_print(
                    f"[TTS-GUARD] edge-tts attempt {attempt}/{len(delays)} failed ({cur_voice}): {exc} -> retry in {wait_s:.1f}s",
                    flush=True,
                )
                await asyncio.sleep(wait_s)

        _safe_print("[TTS-GUARD] edge-tts exhausted -> switching to gTTS fallback...", flush=True)
        if _gtts_fallback(text, audio_fname, voice):
            _safe_print(f"[TTS-GUARD] gTTS fallback succeeded: {audio_fname}", flush=True)
            return
        raise last_err

    edge_tts.Communicate.save = _guarded_save
