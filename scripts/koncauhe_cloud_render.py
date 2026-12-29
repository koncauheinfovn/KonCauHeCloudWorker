
# === KCH_44_PURPOSES_GEMINI_ONLY_IMAGE_LOCK ===
KCH_ALLOW_GITHUB_IMAGE_GEN = False
KCH_PRESERVE_USER_IMAGES = True
# === END KCH_44_PURPOSES_GEMINI_ONLY_IMAGE_LOCK ===
try:
    from scripts.gemini_ocr_checker import discover_live_gemini_models, proofread_ocr_with_gemini, extract_tts_and_display_from_draft
except Exception:
    from gemini_ocr_checker import discover_live_gemini_models, proofread_ocr_with_gemini, extract_tts_and_display_from_draft

#!/usr/bin/env python3
# KCH_TTS_BROKENPIPE_GUARD_V1
try:
    import _kch_tts_guard as _kch_tg; _kch_tg.install()
except Exception:
    try:
        from scripts import _kch_tts_guard as _kch_tg; _kch_tg.install()
    except Exception:
        pass

# === KCH_RESILIENT_UPLOAD_SHIM_V1_START ===
def _kch_install_resilient_google_upload():
    try:
        import time, ssl
        import googleapiclient.http as _ghttp
        if getattr(_ghttp, "_kch_resilient_patched", False):
            return
        _orig_mfu_init = _ghttp.MediaFileUpload.__init__
        def _patched_mfu_init(self, filename, mimetype=None, chunksize=8 * 1024 * 1024, resumable=True):
            # Force 8MB resumable chunks for reliability on GitHub Actions
            cs = chunksize if (isinstance(chunksize, int) and chunksize >= 256 * 1024) else (8 * 1024 * 1024)
            cs = (cs // (256 * 1024)) * (256 * 1024)
            return _orig_mfu_init(self, filename, mimetype=mimetype, chunksize=cs, resumable=True)
        _ghttp.MediaFileUpload.__init__ = _patched_mfu_init

        _orig_execute = _ghttp.HttpRequest.execute
        _RETRY_EXCS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, ssl.SSLError, OSError)

        def _clear_conns(req, http_arg):
            for h in (http_arg, getattr(req, "http", None)):
                if h is not None and hasattr(h, "connections") and isinstance(h.connections, dict):
                    try:
                        h.connections.clear()
                    except Exception:
                        pass

        def _patched_execute(self, http=None, num_retries=0):
            if getattr(self, "resumable", None) is not None:
                resp = None
                for attempt in range(1, 7):
                    try:
                        if attempt > 1:
                            self.resumable_uri = None
                            self.resumable_progress = 0
                            _clear_conns(self, http)
                        while resp is None:
                            status, resp = self.next_chunk(http=http, num_retries=5)
                            if status is not None:
                                print(f"[DriveResumable] Upload {int(status.progress() * 100)}%", flush=True)
                        return resp
                    except _RETRY_EXCS as exc:
                        print(f"[DriveResumable] Socket/SSL error (attempt {attempt}/6): {exc}", flush=True)
                        if attempt >= 6:
                            raise
                        time.sleep(min(60, 5 * attempt))
            else:
                nr = max(int(num_retries or 0), 5)
                for attempt in range(1, 6):
                    try:
                        return _orig_execute(self, http=http, num_retries=nr)
                    except _RETRY_EXCS as exc:
                        print(f"[GoogleAPI] Socket/SSL retry ({attempt}/5): {exc}", flush=True)
                        if attempt >= 5:
                            raise
                        _clear_conns(self, http)
                        time.sleep(min(30, 3 * attempt))

        _ghttp.HttpRequest.execute = _patched_execute
        _ghttp._kch_resilient_patched = True
        print("[KCH] Resilient Drive Resumable Upload (8MB chunks + 6x retry) enabled.", flush=True)
    except Exception as _e:
        print(f"[KCH] Resilient upload shim skipped: {_e}", flush=True)

_kch_install_resilient_google_upload()
# === KCH_RESILIENT_UPLOAD_SHIM_V1_END ===

"""KONCAUHE Cloud Render Engine — Chay 100% tren GitHub Actions (OCR 300 DPI -> TTS -> FFmpeg 16:9 & 9:16 -> Drive)."""
import os, re, sys, json, tempfile, argparse, subprocess, asyncio
try:
    from khomain_tts_normalizer import apply_khomain_tts
except ImportError:
    from scripts.khomain_tts_normalizer import apply_khomain_tts
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from koncauhe_doc_hub_ocr import ocr_page, build_drive_service, download_drive_file

FORBIDDEN_REPLACE = [
    (r"\bdân tộc thiểu số\b", "người bản địa"),
    (r"\bít người\b", "bản xứ"),
    (r"\bngười dân tộc\b", "người bản địa"),
    (r"\bđồng bào\b", "cộng đồng bản địa"),
    (r"\bđộc giả\b", "khán thính giả"),
]

import sys as _kch_sys, os as _kch_os
_kch_root = _kch_os.path.dirname(_kch_os.path.dirname(_kch_os.path.abspath(__file__)))
if _kch_root not in _kch_sys.path:
    _kch_sys.path.insert(0, _kch_root)
from scripts.koho_tts_preprocessor import preprocess_koho_tts, ascii_slug as _kch_ascii_slug
import sys as _wib_sys
from pathlib import Path as _WibPath
_WIB_ROOT = str(_WibPath(__file__).resolve().parent.parent)
if _WIB_ROOT not in _wib_sys.path:
    _wib_sys.path.insert(0, _WIB_ROOT)
try:
    import work_intro_builder as _wib
except Exception:
    _wib = None


BRAND_FOLDER_ID = "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY"
YT_FOLDER_ID = "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"
FB_FOLDER_ID = "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"
POSTS_FOLDER_ID = "1OiogHwNNiRQA12gTnoqEq9QmEJuqOtzT"


import unicodedata as _kch_ud

def _kch_ascii_slug(title: str, maxlen: int = 44) -> str:
    s = (title or "KONCAUHE_Book").replace("Đ", "D").replace("đ", "d")
    s = _kch_ud.normalize("NFD", s)
    s = "".join(ch for ch in s if _kch_ud.category(ch) != "Mn")
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_")
    return s[:maxlen] or "active_book"

def apply_koho_khomain_tts(text: str) -> str:
    """Chuan hoa OCR, loc so trang PDF va chuyen phien am K'Ho chuan khomain/SIL cho TTS."""
    s = text or ""
    # 1. Loai bo so trang dung rieng o dau/cuoi dong hoac cuoi cau
    s = re.sub(r"(?m)^\s*\d{1,4}\s*$", "", s)
    s = re.sub(r"(?m)^\s*[\-–—]\s*\d{1,4}\s*[\-–—]\s*$", "", s)
    s = re.sub(r"([a-zA-ZÀ-ỹ])\s+\d{1,3}\s*([\.\!\?])", r"\1\2", s)
    # 2. Sua ky tu ngoac kep / OCR vo hay gap
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    s = re.sub(r"\bPhần\s+I\b", "Phần Một", s)
    s = re.sub(r"\bPhần\s+II\b", "Phần Hai", s)
    s = re.sub(r"\bPhần\s+III\b", "Phần Ba", s)
    # 3. Tu dien phien am khomain/SIL uu tien cao (tu dai truoc, tu ngan sau)
    exact_map = [
        (r"koncauhe\.info\.vn", "Con Chau He, chấm in phô, chấm vê en"),
        (r"Kòn\s+Cau\s+He", "Còn Chau He"),
        (r"Kòn\s+Cau", "Còn Chau"),
        (r"Kon\s+Cau", "Còn Chau"),
        (r"K['’]\s*Kồng\s+Dam\s+Jăk", "Cơ Cồng Đam Giắc"),
        (r"K['’]\s*Kồng", "Cơ Cồng"),
        (r"K['’]\s*Sồng", "Cơ Sồng"),
        (r"K['’]\s*Ho\b", "Cơ Ho"),
        (r"K['’]\s*Minh\b", "Cơ Minh"),
        (r"Dăm\s+Bò", "Đăm Vò"),
        (r"Dam\s+Bò", "Đăm Vò"),
        (r"Dam\s+Jăk", "Đam Giắc"),
        (r"Git\s+kah\s+tơngai,\s*git\s+kis\s+sơnrài", "Ghit ca tơ ngai, ghit kis sơn rài"),
        (r"\bEmmanuel\b", "Em-ma-nu-en"),
        (r"\bKitô\b", "Ki-tô"),
        (r"\bGiêsu\b", "Giê-su"),
    ]
    for pat, rep in exact_map:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    # 4. Tien to K' truoc ten rieng K'Ho bat ky -> Co ...
    s = re.sub(r"\bK['’]\s*([A-ZÀ-Ỹ])", r"Cơ \1", s)
    # 5. Ky tu dac biet K'Ho SIL con sot -> am doc chuan khomain
    s = s.replace("Ƀ", "B").replace("ƀ", "b").replace("Ñ", "Nh").replace("ñ", "nh")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


from pathlib import Path
# === KCH_STUDIO_GEMINI_TTS_ORUS ===
def _kch_clean_text_for_tts(text: str) -> str:
    import re as _re
    t = str(text or "")
    t = _re.sub(r"koncauhe\.info\.vn", "con chau he chấm info chấm vn", t, flags=_re.I)
    t = _re.sub(r"https?://\S+", "", t)
    t = _re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", t)
    t = _re.sub(r"[ \t]+", " ", t)
    t = _re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _kch_split_tts_chunks(text: str, max_chars: int = 1100):
    import re as _re
    paras = [p.strip() for p in _re.split(r"\n+", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 <= max_chars:
            cur = (cur + "\n" + p).strip()
        else:
            if cur:
                chunks.append(cur)
            if len(p) <= max_chars:
                cur = p
            else:
                # Cắt theo câu nếu đoạn quá dài
                sents = _re.split(r"(?<=[.!?…])\s+", p)
                cur = ""
                for s in sents:
                    if len(cur) + len(s) + 1 <= max_chars:
                        cur = (cur + " " + s).strip()
                    else:
                        if cur:
                            chunks.append(cur)
                        cur = s[:max_chars]
    if cur:
        chunks.append(cur)
    return chunks or [text[:max_chars]]


def _kch_gemini_tts_to_wav(text: str, out_wav: Path, voice_name: str = "Orus") -> bool:
    import base64, json, os, urllib.request, wave, subprocess as _sp
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        return False
    chunks = _kch_split_tts_chunks(_kch_clean_text_for_tts(text), max_chars=1100)
    pcm_all = bytearray()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    for idx, ch in enumerate(chunks, 1):
        payload = {
            "contents": [{
                "parts": [{
                    "text": (
                        "Hãy đọc truyền cảm, rõ ràng, chuẩn giọng miền Bắc Việt Nam, "
                        "nhịp điệu ấm áp tự nhiên như phát thanh viên sách nói chuyên nghiệp:\n\n" + ch
                    )
                }]
            }],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_name}
                    }
                },
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        ok_chunk = False
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                for pt in parts:
                    inl = pt.get("inlineData") or {}
                    if inl.get("data"):
                        pcm_all.extend(base64.b64decode(inl["data"]))
                        ok_chunk = True
                        break
                if ok_chunk:
                    break
            except Exception as e:
                print(f"  [Gemini TTS chunk {idx}/{len(chunks)} try {attempt+1} WARN] {e}")
        if not ok_chunk:
            return False

    if len(pcm_all) < 4000:
        return False
    raw_wav = out_wav.with_suffix(".gemini_24k.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(bytes(pcm_all))
    # Chuyển sang đúng định dạng đích (mp3/wav 48kHz stereo 192k)
    cmd = ["ffmpeg", "-y", "-i", str(raw_wav), "-ar", "48000", "-ac", "2", "-b:a", "384k", str(out_wav)]
    r = _sp.run(cmd, capture_output=True, text=True)
    try:
        raw_wav.unlink(missing_ok=True)
    except Exception:
        pass
    if r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 2048:
        print(f"  [TTS ENGINE: Gemini 2.5 Flash TTS ({voice_name}) OK] chunks={len(chunks)} size={out_wav.stat().st_size}")
        return True
    return False


def sanitize_text(txt: str) -> str:
    s = txt or ""
    for pat, rep in FORBIDDEN_REPLACE:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    return re.sub(r"\n{3,}", "\n\n", s).strip()

async def synth_tts(text: str, out_mp3: str):
    text = apply_khomain_tts(text)  # KHOMAIN_MANDATORY_LOCK
    import edge_tts
    text = _kch_clean_text_for_tts(text)
    if _kch_gemini_tts_to_wav(text, Path(out_mp3) if "out_mp3" in locals() else Path(out_path), voice_name="Orus"):
        return
    print("  [TTS FALLBACK: edge-tts chunked + retry vi-VN-NamMinhNeural +0%]")
    import asyncio as _aio, subprocess as _sp, tempfile as _tf, os as _os
    words, chunks, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > 900 and cur:
            chunks.append(cur.strip()); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        chunks.append(cur.strip())
    with _tf.TemporaryDirectory() as _td:
        parts = []
        for idx, ch in enumerate(chunks):
            part = _os.path.join(_td, f"p{idx:03d}.mp3")
            ok = False
            last_e = None
            for att in range(1, 3):
                try:
                    voice = "vi-VN-NamMinhNeural" if att == 1 else "vi-VN-HoaiMyNeural"
                    comm = edge_tts.Communicate(ch, voice=voice, rate="+0%")
                    await comm.save(part)
                    if _os.path.exists(part) and _os.path.getsize(part) > 512:
                        ok = True; break
                except Exception as _e:
                    last_e = _e
                    print(f"    [edge-tts chunk {idx+1}/{len(chunks)} att {att}/2 err]: {_e}")
                    await _aio.sleep(1)
            if not ok:
                print(f"    [TTS TIER 3: gTTS fallback chunk {idx+1}/{len(chunks)}]")
                try:
                    from gtts import gTTS
                except ImportError:
                    import sys as _sys
                    _sp.run([_sys.executable, "-m", "pip", "install", "-q", "gTTS"], check=True)
                    from gtts import gTTS
                gTTS(text=ch, lang="vi").save(part)
                if not (_os.path.exists(part) and _os.path.getsize(part) > 512):
                    raise RuntimeError(f"edge-tts & gTTS failed chunk {idx+1}/{len(chunks)}: {last_e}")
            parts.append(part)
        lst = _os.path.join(_td, "list.txt")
        with open(lst, "w", encoding="utf-8") as _lf:
            for _p in parts:
                _lf.write(f"file '{_p}'\n")
        _sp.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out_mp3], check=True)
    print(f"  [TTS FALLBACK OK] chunks={len(chunks)} size={_os.path.getsize(out_mp3)}")

def upload_to_drive(drive, local_path: str, parent_id: str, mime_type: str) -> str:
    import time
    from googleapiclient.http import MediaFileUpload
    size_mb = os.path.getsize(local_path) / (1024 * 1024)
    meta = {"name": os.path.basename(local_path), "parents": [parent_id]}
    last_err = None
    for attempt in range(1, 7):
        try:
            media = MediaFileUpload(local_path, mimetype=mime_type, chunksize=8 * 1024 * 1024, resumable=True)
            req = drive.files().create(body=meta, media_body=media, fields="id")
            resp = None
            while resp is None:
                status, resp = req.next_chunk(num_retries=5)
                if status:
                    print(f"    [Drive upload {os.path.basename(local_path)}] {int(status.progress() * 100)}% ({size_mb:.1f} MB)")
            print(f"    [Drive upload OK] {os.path.basename(local_path)} id={resp['id']}")
            return resp["id"]
        except Exception as e:
            last_err = e
            wait = min(30, 5 * attempt)
            print(f"    [Drive upload WARN att {attempt}/6] {type(e).__name__}: {e} -> retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"Drive upload failed after 6 attempts for {local_path}: {last_err}")

def download_brand_assets(drive, dest_dir: str) -> dict:
    from googleapiclient.http import MediaIoBaseDownload
    os.makedirs(dest_dir, exist_ok=True)
    res = drive.files().list(q=f"'{BRAND_FOLDER_ID}' in parents and trashed=false", fields="files(id,name)").execute()
    paths = {}
    for item in res.get("files", []):
        p = os.path.join(dest_dir, item["name"])
        req = drive.files().get_media(fileId=item["id"])
        with open(p, "wb") as fh:
            dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                _, done = dl.next_chunk(num_retries=5)
        paths[item["name"]] = p
    return paths

def build_video(audio_mp3: str, title_text: str, out_mp4: str, size: str, intro: str = "", outro: str = "", bgm: str = "", logo: str = "", gong: str = ""):
    w, h = size.split("x")
    body_mp4 = out_mp4.replace(".mp4", "_body.mp4")
    # Render theo dung bo tai nguyen 00_Brand_Assets da luu trong Google Drive (Logo tron + Cong chieng + Nhac nen Binh Ca)
    inputs = ["-f", "lavfi", "-i", f"color=c=#14110f:s={w}x{h}:r=30", "-i", audio_mp3]
    v_map, a_map, f_parts = "0:v", "1:a", []
    idx = 2
    if logo and os.path.exists(logo):
        inputs += ["-i", logo]
        f_parts.append(f"[{idx}:v]scale=130:-1[lg];[0:v][lg]overlay=W-w-40:40[vout]")
        v_map = "[vout]"
        idx += 1
    if bgm and os.path.exists(bgm):
        inputs += ["-stream_loop", "-1", "-i", bgm]
        if gong and os.path.exists(gong):
            inputs += ["-i", gong]
            f_parts.append(f"[1:a]highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=15:release=180,volume=1.35[v];[{idx}:a]volume=0.08[b];[{idx+1}:a]volume=0.22[g];[v][b][g]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        else:
            f_parts.append(f"[1:a]highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=15:release=180,volume=1.35[v];[{idx}:a]volume=0.08[b];[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        a_map = "[aout]"
    cmd = ["ffmpeg", "-y"] + inputs
    if f_parts:
        cmd += ["-filter_complex", ";".join(f_parts)]
    cmd += ["-map", v_map, "-map", a_map, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "384k", "-shortest", body_mp4]
    subprocess.run(cmd, check=True, capture_output=True)

    parts = [p for p in [intro, body_mp4, outro] if p and os.path.exists(p)]
    if len(parts) == 1:
        os.replace(body_mp4, out_mp4)
        return
    # Chuan hoa cung thong so 30fps / 48kHz truoc khi ghep Intro + Body + Outro
    norm_parts = []
    for idx, p in enumerate(parts):
        np = out_mp4.replace(".mp4", f"_p{idx}.ts")
        subprocess.run([
            "ffmpeg", "-y", "-i", p,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
            "-f", "mpegts", np
        ], check=True, capture_output=True)
        norm_parts.append(np)
    concat_str = "concat:" + "|".join(norm_parts)
    subprocess.run(["ffmpeg", "-y", "-fflags", "+genpts", "-i", concat_str, "-c:v", "libx264", "-preset", "ultrafast", "-threads", "0", "-crf", "21", "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "384k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out_mp4], check=True, capture_output=True)

def _load_gemini_pro_draft_from_drive(drive, target_ky: int, work_dir: str):
    """Uu tien doc ban thao da do Gemini Pro soan & kiem dinh san tren Google Drive (RENDER_NOW_KY{ky:02d}*.json)."""
    # === KCH_HISTORY_AND_QUEUE_GUARD_V1_START ===
    _qfid = (os.environ.get("QUEUE_FILE_ID") or "").strip()
    if _qfid:
        try:
            _qname = (os.environ.get("QUEUE_FILE_NAME") or f"QUEUE_{_qfid}.json").strip()
            _raw_q = drive.files().get_media(fileId=_qfid).execute()
            _pkg_q = json.loads(_raw_q.decode("utf-8"))
            _ntts, _ndisp = extract_tts_and_display_from_draft(_pkg_q)
            if not _ntts or len(_ntts) < 50:
                _scs = (_pkg_q.get("stages") or {}).get("stage_C_scenes") or _pkg_q.get("stage_C_scenes") or _pkg_q.get("scenes") or []
                _ntts = "\n\n".join(str(s.get("tts_text") or s.get("narration") or s.get("lyrics") or s.get("lyric") or s.get("text") or "").strip() for s in _scs if isinstance(s, dict) and str(s.get("tts_text") or s.get("narration") or s.get("lyrics") or s.get("lyric") or s.get("text") or "").strip())
            if not _ntts and isinstance(_pkg_q.get("karaoke_lyrics_timed"), list):
                _ntts = "\n".join(str(x.get("text") or "").strip() for x in _pkg_q["karaoke_lyrics_timed"] if isinstance(x, dict) and str(x.get("text") or "").strip())
            if not _ntts:
                _ntts = str(_pkg_q.get("lyrics_full") or _pkg_q.get("full_script") or _pkg_q.get("script") or _pkg_q.get("body_text") or _pkg_q.get("song_title_original") or _pkg_q.get("song_title") or _pkg_q.get("title") or "").strip()
            if not _ntts:
                raise RuntimeError(f"QUEUE_FILE_ID={_qfid} khong co noi dung tts_text hop le")
            print(f"[QUEUE-LOCK] Loaded exact QUEUE_FILE_ID={_qfid} ({_qname}, {len(_ntts)} chars)", flush=True)
            return _ntts, _qname, _pkg_q
        except Exception as _qe:
            raise RuntimeError(f"[QUEUE-LOCK ABORT] Khong doc duoc QUEUE_FILE_ID={_qfid} (cam fallback ve Ky 01): {_qe}")
    if target_ky and int(target_ky) >= 1 and not _qfid:
        try:
            _hq = "'1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH' in parents and name='PUBLISHED_HISTORY.json' and trashed=false"
            _hf = drive.files().list(q=_hq, fields="files(id)").execute().get("files", [])
            if _hf:
                _hd = json.loads(drive.files().get_media(fileId=_hf[0]["id"]).execute().decode("utf-8"))
                if int(target_ky) in set(int(x) for x in (_hd.get("published_kys") or [])):
                    print(f"[HISTORY-LOCK] Ky {int(target_ky):02d} DA XUAT BAN -> CHAN RENDER TRUNG!")
                    raise SystemExit(0)
        except SystemExit:
            raise
        except Exception as _he:
            print(f"[HISTORY-LOCK WARN] {_he}")
    # === KCH_HISTORY_AND_QUEUE_GUARD_V1_END ===
    try:
        from googleapiclient.http import MediaIoBaseDownload
        prefix = f"RENDER_NOW_KY{target_ky:02d}"
        q = f"name contains '{prefix}' and trashed=false"
        res = drive.files().list(
            q=q,
            pageSize=20,
            orderBy="modifiedTime desc",
            fields="files(id,name,mimeType,modifiedTime)",
        ).execute()
        files = res.get("files", []) or []
        pat = re.compile(rf"^RENDER_NOW_KY{target_ky:02d}.*\.json$", re.IGNORECASE)
        matched = next((f for f in files if pat.match(str(f.get("name") or ""))), None)
        if not matched:
            print(f"[DRAFT CHECK] Khong tim thay tep {prefix}*.json tren Drive; chuyen sang nhanh OCR PDF.")
            return None, None, None
        fname = str(matched["name"])
        local_json = os.path.join(work_dir, fname)
        req = drive.files().get_media(fileId=matched["id"])
        with open(local_json, "wb") as fh:
            dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                _, done = dl.next_chunk(num_retries=5)
        with open(local_json, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        intro_tts = str(data.get("stage_B_work_intro_tts") or "").strip()
        scenes = data.get("stage_C_scenes") or []
        scene_tts = [str(sc.get("tts_text") or "").strip() for sc in scenes if isinstance(sc, dict) and str(sc.get("tts_text") or "").strip()]
        next_ep_tts = str(data.get("stage_C_next_episode_tts") or "").strip()
        parts = [p for p in [intro_tts] + scene_tts + [next_ep_tts] if p]
        if not parts:
            _ntts, _ndisp = extract_tts_and_display_from_draft(data)
            if _ntts and len(_ntts) >= 80:
                print(f"[DRAFT CHECK] Doc thanh cong ban thao Gemini Pro (nested scenes): {fname} ({len(_ntts)} chars)", flush=True)
                return _ntts, fname, data
            print(f"[DRAFT CHECK] Tep {fname} khong co noi dung TTS hop le; chuyen sang nhanh OCR PDF.")
            return None, None, None
        sep = chr(10) + chr(10)
        return sep.join(parts), fname, data
    except Exception as exc:
        print(f"[DRAFT CHECK WARN] Loi khi tim/doc ban thao Gemini Pro tren Drive: {type(exc).__name__}: {exc}")
        return None, None, None


def _ocr_page_with_gemini_fallback(pdf_path: str, pno: int):
    """Nhanh du phong OCR: uu tien gemini-2.5-pro -> gemini-2.5-flash (thay gemini-2.0-flash HTTP_404) truoc khi roi ve tesseract."""
    import base64, urllib.request
    os.environ["GEMINI_OCR_MODEL"] = "gemini-2.5-pro"
    os.environ["GEMINI_OCR_FALLBACK_MODEL"] = "gemini-2.5-flash"
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    img_bytes = None
    try:
        with tempfile.TemporaryDirectory(prefix="kch_ocr_") as td:
            out_prefix = os.path.join(td, "page")
            r = subprocess.run(["pdftoppm", "-png", "-r", "250", "-f", str(pno), "-l", str(pno), pdf_path, out_prefix], capture_output=True)
            if r.returncode == 0:
                pngs = sorted([f for f in os.listdir(td) if f.endswith(".png")])
                if pngs:
                    with open(os.path.join(td, pngs[0]), "rb") as fh:
                        img_bytes = fh.read()
    except Exception:
        img_bytes = None
    if img_bytes is None:
        try:
            import fitz
            doc = fitz.open(pdf_path)
            pix = doc[pno - 1].get_pixmap(dpi=250)
            img_bytes = pix.tobytes("png")
            doc.close()
        except Exception:
            img_bytes = None
    if api_key and img_bytes:
        b64_img = base64.b64encode(img_bytes).decode("ascii")
        prompt = "Chép nguyên văn toàn bộ chữ tiếng Việt và tiếng K'Ho trong trang sách này, giữ đúng dấu và thứ tự đoạn, không bình luận thêm, bỏ số trang đơn lẻ."
        for model_name in discover_live_gemini_models()[:5]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            payload = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/png", "data": b64_img}}]}]}
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=90) as resp:
                    resp_data = json.loads(resp.read().decode("utf-8"))
                cands = resp_data.get("candidates") or []
                parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                text_out = "".join(str(pt.get("text") or "") for pt in parts).strip()
                if text_out:
                    return text_out, model_name
            except Exception as exc:
                print(f"  [OCR {model_name} WARN p{pno}] {type(exc).__name__}: {exc}")
    _ocr_out = ocr_page(pdf_path, pno)
    if isinstance(_ocr_out, str) and len(_ocr_out.strip()) > 30:
        _ocr_out, _ocr_meta = proofread_ocr_with_gemini(_ocr_out)
        print(f"[GEMINI-OCR-AUDIT] {_ocr_meta}", flush=True)
    return _ocr_out



def _kch_emergency_tts_chunked(text_str, out_wav):
    import tempfile as _tf, subprocess as _sp, re as _re
    if not out_wav:
        return False
    chunks = [c.strip() for c in _re.split(r"(?<=[.!?;:\n])\s+", str(text_str or "").strip()) if c.strip()]
    if not chunks:
        chunks = [str(text_str or "Kon Cau He")[:200]]
    packed, buf = [], ""
    for c in chunks:
        if len(buf) + len(c) + 1 <= 240:
            buf = (buf + " " + c).strip()
        else:
            if buf: packed.append(buf)
            buf = c[:240]
    if buf: packed.append(buf)
    try:
        from gtts import gTTS
        parts, td = [], _tf.mkdtemp(prefix="kch_gtts_")
        for idx, ck in enumerate(packed):
            mp3p = os.path.join(td, f"p_{idx:03d}.mp3")
            gTTS(text=ck, lang="vi", slow=False).save(mp3p)
            if os.path.exists(mp3p) and os.path.getsize(mp3p) > 500:
                parts.append(mp3p)
        if parts:
            lst = os.path.join(td, "list.txt")
            with open(lst, "w", encoding="utf-8") as lf:
                for p in parts:
                    lf.write(f"file '{p}'\n")
            _sp.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out_wav], check=True, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
            if os.path.exists(out_wav) and os.path.getsize(out_wav) > 2000:
                print(f"[TTS EMERGENCY OK] gTTS chunked ({len(parts)} chunks) -> {out_wav}")
                return True
    except Exception as _ge:
        print(f"[TTS EMERGENCY gTTS ERR] {_ge}")
    try:
        _sp.run(["espeak-ng", "-v", "vi", "-w", out_wav, str(text_str or "Kon Cau He")[:1500]], check=True, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
        if os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000:
            print(f"[TTS EMERGENCY OK] espeak-ng offline -> {out_wav}")
            return True
    except Exception as _ee:
        print(f"[TTS EMERGENCY espeak ERR] {_ee}")
    return False



# === KCH_RENDER_STEM_LOCK_V1 ===
def _kch_abort_if_stem_already_published(drive, candidate_names):
    import json as _json, re as _re
    try:
        res = drive.files().list(
            q="name = 'PUBLISHED_HISTORY.json' and trashed = false",
            fields="files(id,modifiedTime)",
            orderBy="modifiedTime desc",
            pageSize=5,
        ).execute()
        files = res.get("files", [])
        if not files:
            return
        raw = drive.files().get_media(fileId=files[0]["id"]).execute().decode("utf-8", errors="ignore")
        obj = _json.loads(raw)
        locked = set()
        for st in (obj.get("published_stems") or []):
            if st:
                s = _re.sub(r"\.(mp4|txt|json)$", "", str(st).strip(), flags=_re.I)
                locked.add(s.lower())
                locked.add(_re.sub(r"_(16x9|9x16)$", "", s, flags=_re.I).lower())
        for nm in (candidate_names or []):
            if not nm:
                continue
            s = _re.sub(r"\.(mp4|txt|json)$", "", str(nm).strip(), flags=_re.I)
            base = _re.sub(r"_(16x9|9x16)$", "", s, flags=_re.I).lower()
            if s.lower() in locked or base in locked:
                print(f"[KCH_RENDER_STEM_LOCK_V1] Video '{nm}' da xuat ban trong PUBLISHED_HISTORY.json -> CAM RENDER LAN 2!")
                sys.exit(0)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"[KCH_RENDER_STEM_LOCK_V1 WARN] {_e}")
# === END KCH_RENDER_STEM_LOCK_V1 ===

def main():
    def _kch_dl_prebuilt(drv_svc, fid, dest_path):
        fid = str(fid or "").strip()
        if not fid:
            return False
        try:
            import io as _io_mod
            from googleapiclient.http import MediaIoBaseDownload as _MIDL
            req = drv_svc.files().get_media(fileId=fid)
            with _io_mod.FileIO(str(dest_path), "wb") as fh:
                dl = _MIDL(fh, req)
                done = False
                while not done:
                    _, done = dl.next_chunk()
            return os.path.exists(str(dest_path)) and os.path.getsize(str(dest_path)) > 1000
        except Exception as _ex_dl:
            print(f"[PREBUILT-DL WARN] fid={fid}: {_ex_dl}")
            return False


    ap = argparse.ArgumentParser()
    ap.add_argument("--book-id", default="")
    ap.add_argument("--ky", type=int, default=0, help="0 = tu dong lay Ky tiep theo trong data/progress.json")
    ap.add_argument("--max-pages", type=int, default=40, help="Doc tron de muc (khong rut ngan)")
    ap.add_argument("--aspect", choices=["both", "16:9", "9:16"], default="both", help="Ti le khung hinh: both, 16:9, 9:16"); args = ap.parse_args()

    prog_path = "data/progress.json"
    os.makedirs(os.path.dirname(prog_path), exist_ok=True)
    prog = json.load(open(prog_path, encoding="utf-8")) if os.path.exists(prog_path) else {"last_completed_ky": 0, "failed_queue": []}

    # Dong bo GOOGLE_DRIVE_TOKEN_JSON tu bat ky secret Drive nao co san
    if not os.environ.get("GOOGLE_DRIVE_TOKEN_JSON"):
        for _ek in ("GDRIVE_TOKEN_JSON", "GOOGLE_TOKEN_JSON", "DRIVE_TOKEN_JSON", "TOKEN_DRIVE_JSON", "GDRIVE_CREDENTIALS_JSON"):
            if os.environ.get(_ek):
                os.environ["GOOGLE_DRIVE_TOKEN_JSON"] = os.environ[_ek]
                break

    book = None
    reg_path = "data/books/registry.json"
    if os.path.exists(reg_path):
        try:
            reg = json.load(open(reg_path, encoding="utf-8"))
            books_list = reg.get("books") or []
            if books_list:
                book_meta = next((b for b in books_list if b.get("book_id") == args.book_id), books_list[0])
                jp = str(book_meta.get("json_path") or "").strip()
                if jp and os.path.exists(jp):
                    book = json.load(open(jp, encoding="utf-8"))
        except Exception:
            book = None

    # Fallback dong sang active_book_state.json (nguon sach & muc luc OCR that tu he thong)
    if book is None:
        abs_path = "data/books/active_book_state.json" if os.path.exists("data/books/active_book_state.json") else "active_book_state.json"
        if not os.path.exists(abs_path):
            print("Khong tim thay active_book_state.json hoac registry json_path hop le!")
            sys.exit(1)
        ab = json.load(open(abs_path, encoding="utf-8"))
        drive_id = str(ab.get("active_book_drive_id") or "").strip()
        if not drive_id:
            m_id = re.search(r"/d/([a-zA-Z0-9_-]{15,})", str(ab.get("active_book_url") or ""))
            drive_id = m_id.group(1) if m_id else ""
        raw_toc = ab.get("toc_entries") or ab.get("episodes") or ab.get("toc") or ab.get("chapters") or []
        clean_chs = ab.get("all_chapters") or []
        norm_toc = []
        for idx_i, item in enumerate(raw_toc):
            if not isinstance(item, dict):
                continue
            p_start = int(item.get("page_start") or item.get("pdf_page") or (idx_i + 1))
            if item.get("page_end"):
                p_end = max(p_start, int(item.get("page_end")))
            elif idx_i + 1 < len(raw_toc) and isinstance(raw_toc[idx_i + 1], dict):
                next_p = int(raw_toc[idx_i + 1].get("page_start") or raw_toc[idx_i + 1].get("pdf_page") or (p_start + 3))
                p_end = max(p_start, next_p - 1)
            else:
                p_end = p_start + 5
            raw_name = str(item.get("name") or item.get("title") or f"Muc {idx_i + 1}").strip()
            if idx_i < len(clean_chs) and isinstance(clean_chs[idx_i], str):
                clean_name = re.sub(r"^Kỳ\s*\d+\s*[:\-–—]\s*", "", clean_chs[idx_i]).strip()
                if clean_name:
                    raw_name = clean_name
            norm_toc.append({
                "ky_number": idx_i + 1,
                "name": raw_name,
                "page_start": p_start,
                "page_end": p_end,
                "is_group": False,
            })
        book_title = str(ab.get("active_book_title") or ab.get("active_book_name") or ab.get("book_title") or "KONCAUHE Book").strip()
        book_slug = _kch_ascii_slug(book_title, 44)
        book = {
            "book_id": book_slug,
            "book_title": book_title,
            "include_author_intro": bool(ab.get("include_author_intro") is True),
            "author": (str(ab.get("author") or "").strip() if (ab.get("include_author_intro") is True) else ""),
            "drive_file_id": drive_id,
            "toc_entries": norm_toc,
        }
        print(f"Loaded dynamic active book: {book_title} (drive_id={drive_id}, entries={len(norm_toc)})")

    # Uu tien doc goi QUEUE_FILE_ID truoc (ho tro Karaoke 3.1 & Render Now doc lap)
    _pre_ky = args.ky if args.ky > 0 else (int(prog["failed_queue"][0]) if prog.get("failed_queue") else 0)
    work = tempfile.mkdtemp(prefix=f"kch_ky{_pre_ky}_")
    drive = build_drive_service()
    assets = download_brand_assets(drive, os.path.join(work, "assets"))
    _draft_text, _draft_name, _draft_data = _load_gemini_pro_draft_from_drive(drive, _pre_ky, work)
    _is_karaoke_pre = isinstance(_draft_data, dict) and (
        "KARAOKE" in str(_draft_data.get("mode") or _draft_data.get("content_type") or "").upper()
        or isinstance(_draft_data.get("karaoke_lyrics_timed"), list)
    )
    _json_ep = None
    if isinstance(_draft_data, dict):
        for _cand in (
            (_draft_data.get("episode") or {}).get("number") if isinstance(_draft_data.get("episode"), dict) else None,
            _draft_data.get("episode_number"),
            _draft_data.get("ky"),
        ):
            if _cand not in (None, "", 0, "0") and str(_cand).strip().isdigit():
                _json_ep = int(str(_cand).strip())
                break
    if _json_ep:
        target_ky = _json_ep
    elif _pre_ky > 0:
        target_ky = _pre_ky
    elif _draft_text and isinstance(_draft_data, dict):
        target_ky = 0
    else:
        raise RuntimeError("MISSING_PACKAGE_ID: Khong co tham so --ky, khong co QUEUE_FILE_ID hop le va khong co failed_queue.")

    entry = next((e for e in book["toc_entries"] if not e.get("is_group") and int(e.get("ky_number", 0)) == target_ky), None)
    if not entry:
        if _draft_text and isinstance(_draft_data, dict):
            _fb_title = str(
                _draft_data.get("song_title_original")
                or _draft_data.get("episode_title")
                or _draft_data.get("title")
                or (f"Bài {target_ky:02d}" if _is_karaoke_pre else f"Kỳ {target_ky}")
            ).strip()
            entry = {"ky_number": target_ky, "name": _fb_title, "page_start": 1, "page_end": 1}
        else:
            print(f"Khong tim thay Ky {target_ky} trong {book['book_title']}")
            sys.exit(1)

    if _draft_text:
        print(f"[DRAFT PRIORITY] Using Gemini Pro verified draft from Drive: {_draft_name} ({len(_draft_text)} chars) — skipping PDF OCR / Tesseract.")
        _ep_ttl = str(
            (_draft_data.get("song_title_original") or _draft_data.get("episode_title") or _draft_data.get("title") or "")
            if isinstance(_draft_data, dict) else ""
        ).strip()
        if _ep_ttl:
            entry["name"] = _ep_ttl
        _ep_tag = (f"Bài {target_ky:02d}" if _is_karaoke_pre else (f"Kỳ {target_ky}" if target_ky > 0 else "Render Now"))
        full_script = sanitize_text(_draft_text)
    else:
        pdf_path = os.path.join(work, "source.pdf")
        download_drive_file(book["drive_file_id"], pdf_path)
        # [KCH_OCR_FALLBACK_BLOCK]

        p_start = int(entry["page_start"])
        p_end = min(int(entry["page_end"]), p_start + args.max_pages - 1)
        ocr_chunks = []
        for pno in range(p_start, p_end + 1):
            txt, eng = _ocr_page_with_gemini_fallback(pdf_path, pno)
            ocr_chunks.append(txt)
            print(f"OCR page {pno} ({eng}): {len(txt)} chars")

        body_text = sanitize_text("\n\n".join(ocr_chunks))
        _wi = _wib.build_work_intro_script(
            book.get("book_title", ""),
            episode_num=target_ky,
            work_intro=book.get("work_intro") if isinstance(book.get("work_intro"), dict) else None,
            include_author_intro=bool(book.get("include_author_intro") is True),
            author_name=str(book.get("author") or ""),
            purpose_code=str(book.get("purpose_code") or os.environ.get("KCH_PURPOSE_CODE", "") or "ST"),
        ) if _wib else {"episode_tag": f"Kỳ {target_ky}", "tts_intro_text": f"Kính mời quý khán thính giả lắng nghe Kỳ {target_ky}: {book.get('book_title', '')}"}
        _ep_tag = _wi["episode_tag"]
        _wi_line = _wi["tts_intro_text"]
        _ep_name = str(entry.get("name") or "").strip()
        _ep_suffix = (f" — {_ep_name}" if (_ep_name and _ep_name.lower() not in _wi_line.lower()) else "")
        intro_script = f"Kính chào quý khán thính giả của Kòn Cau He chấm in pho chấm vê en. {_wi_line}{_ep_suffix}."
        _std_outro_fixed = "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
        _raw_outro = str(_wi.get("tts_outro_text") or "").strip()
        outro_script = f"Quý khán thính giả vừa lắng nghe {_ep_tag}: {entry['name']}. {_std_outro_fixed}" if not _raw_outro else (_raw_outro if "Git kah tơngai" in _raw_outro else f"{_raw_outro} {_std_outro_fixed}")
        full_script = f"{intro_script}\n\n{body_text}\n\n{outro_script}"

    # === KCH_PRO_ENGINE_WIRED_V1 ===
    if "enforce_kho_sil_render_gate" in globals():
        enforce_kho_sil_render_gate(full_script, doc_state=str(book.get("doc_state") or "TEXT_APPROVED"))

    from scripts.koncauhe_pro_engine import (
        split_text_no_truncation as _pro_split,
        generate_tts_orus_pro as _pro_tts,
        generate_scene_image_pro as _pro_img,
        build_scene_video_pro as _pro_build_video,
        build_smart_dual_posts_pro as _pro_posts,
    )

    _gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    import re as _re_nm, unicodedata as _ud_nm, datetime as _dt_nm
    def _kch_slug_nm(txt):
        s = _ud_nm.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode("ascii")
        s = _re_nm.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
        return s[:64]

    _dd_nm = _draft_data if isinstance(_draft_data, dict) else {}
    _of = _dd_nm.get("output_filenames") or {}
    _custom_v16 = str(_of.get("video_16x9") or "").strip()
    _explicit_stem = str(
        _dd_nm.get("output_stem")
        or _dd_nm.get("file_stem")
        or _dd_nm.get("song_slug")
        or _dd_nm.get("kch_video_id")
        or ""
    ).strip()
    if _custom_v16:
        base_name = _custom_v16.removesuffix(".mp4").removesuffix("_16x9")
    elif _explicit_stem:
        base_name = _explicit_stem.removesuffix(".mp4").removesuffix("_16x9")
    elif int(target_ky or 0) <= 0:
        _raw_t = (
            _dd_nm.get("song_title")
            or _dd_nm.get("title")
            or _dd_nm.get("work_title")
            or _dd_nm.get("youtube_title")
            or (entry.get("name") if isinstance(entry, dict) else "")
            or ""
        )
        _slug = _kch_slug_nm(_raw_t)
        _kind = "KARAOKE" if ("karaoke" in str(_dd_nm.get("mode") or _dd_nm.get("type") or _dd_nm.get("format") or "").lower() or _dd_nm.get("karaoke_assets")) else "RN"
        base_name = f"KONCAUHE_{_kind}_{_slug}" if _slug else f"KONCAUHE_{_kind}_{_dt_nm.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    else:
        base_name = f"{target_ky:02d}_KONCAUHE_{book['book_id']}_Ky{target_ky:02d}"
    mp4_16x9 = os.path.join(work, f"{base_name}_16x9.mp4")
    mp4_9x16 = os.path.join(work, f"{base_name}_9x16.mp4")
    # KCH_YOUTUBE_ONLY_GUARD: enforce 16:9-only when package sets youtube_only or disables Facebook
    _dd_chk = locals().get("_draft_data") if isinstance(locals().get("_draft_data"), dict) else {}
    _vc_chk = _dd_chk.get("video_config") if isinstance(_dd_chk.get("video_config"), dict) else {}
    if (
        _dd_chk.get("youtube_only") is True
        or _dd_chk.get("allow_facebook_publish") is False
        or _vc_chk.get("formats") == ["16:9"]
    ):
        args.aspect = "16:9"
        print("[YOUTUBE-ONLY LOCK] Package locked to 16:9 YouTube only — skipping 9:16 & Facebook.", flush=True)

    bgm = assets.get("KONCAUHE_BGM_BINHCA_TAYNGUYEN_48k.m4a", "")
    logo = assets.get("koncauhe_logo.png", "")
    if not logo or not os.path.exists(logo):
        for _lk, _lv in assets.items():
            if "logo" in str(_lk).lower() and _lv and os.path.exists(str(_lv)):
                logo = str(_lv)
                break
    if not logo or not os.path.exists(logo):
        _lg_fb = os.path.join(work, "assets", "koncauhe_logo.png")
        os.makedirs(os.path.dirname(_lg_fb), exist_ok=True)
        if _kch_dl_prebuilt(drive, "1Xcj1Dy5WpXFMqamROdIDCmPbONKXTZ-N", _lg_fb):
            logo = _lg_fb
            print("[LOGO OK] Downloaded official round logo", flush=True)
    gong = assets.get("KONCAUHE_GONG_3S_48k.m4a", "")

    # Build scene list (100% verbatim, 0 truncation)
    _pro_scenes = []
    _d_st = (_draft_data.get("stages") if isinstance(_draft_data, dict) and isinstance(_draft_data.get("stages"), dict) else _draft_data) if isinstance(_draft_data, dict) else {}
    _sc_cand = (_d_st.get("stage_C_scenes") if isinstance(_d_st, dict) else None) or (_draft_data.get("scenes") if isinstance(_draft_data, dict) else None)
    if isinstance(_sc_cand, list) and len(_sc_cand) > 0:
        _sc_raw = _sc_cand
        _wi_tts = str(_d_st.get("stage_B_work_intro_tts") or "").strip()
        if _wi_tts:
            _p0 = _sc_raw[0] if isinstance(_sc_raw[0], dict) else {}
            _pro_scenes.append({
                "text": _wi_tts,
                "prompt_16x9": str(_p0.get("prompt_16x9") or _p0.get("image_prompt") or f"Central Highlands Vietnam K'Ho traditional oil painting, {book['book_title']}, warm morning light, no text"),
                "prompt_9x16": str(_p0.get("prompt_9x16") or _p0.get("image_prompt") or f"Vertical Central Highlands Vietnam K'Ho traditional oil painting, {book['book_title']}, warm morning light, no text"), "audio_drive_id": str(_d_st.get("stage_B_work_intro_audio_id") or ((_draft_data.get("audio_config") or {}) if isinstance(_draft_data, dict) else {}).get("work_intro_audio_id") or _d_st.get("intro_audio_drive_id") or _d_st.get("work_intro_audio_drive_id") or _p0.get("prebuilt_audio_file_id") or _p0.get("audio_file_id") or _p0.get("audio_drive_id") or _p0.get("voice_audio_drive_id") or _p0.get("prebuilt_audio_drive_id") or _p0.get("tts_audio_drive_id") or "").strip(), "audio_filename": str(_d_st.get("intro_audio_filename") or _p0.get("audio_filename") or "").strip(),
            })
        for _idx_s, _sc in enumerate(_sc_raw):
            if not isinstance(_sc, dict):
                continue
            _st = str(_sc.get("tts_text") or _sc.get("narration") or _sc.get("lyrics") or _sc.get("lyric") or _sc.get("text") or "").strip()
            if not _st:
                continue
            _base_p = f"Central Highlands Vietnam K'Ho cultural heritage oil painting illustration, scene {_idx_s + 1} for {entry['name']}, warm natural lighting, painterly brushwork, no text, no watermark"
            _pro_scenes.append({
                "text": _st,
                "prompt_16x9": str(_sc.get("prompt_16x9") or _sc.get("image_prompt") or _base_p),
                "prompt_9x16": str(_sc.get("prompt_9x16") or _sc.get("image_prompt") or _base_p),
                "audio_drive_id": str(_sc.get("prebuilt_audio_file_id") or _sc.get("audio_file_id") or _sc.get("audio_drive_id") or _sc.get("voice_audio_drive_id") or _sc.get("prebuilt_audio_drive_id") or _sc.get("tts_audio_drive_id") or "").strip(), "prebuilt_audio_file_id": str(_sc.get("prebuilt_audio_file_id") or "").strip(), "audio_file_id": str(_sc.get("audio_file_id") or "").strip(), "voice_audio_drive_id": str(_sc.get("voice_audio_drive_id") or "").strip(), "prebuilt_audio_drive_id": str(_sc.get("prebuilt_audio_drive_id") or "").strip(), "tts_audio_drive_id": str(_sc.get("tts_audio_drive_id") or "").strip(), "audio_filename": str(_sc.get("audio_filename") or "").strip(),
                "image_drive_id": str(_sc.get("image_drive_id") or _sc.get("image_16x9_drive_id") or _sc.get("image_16_9_drive_id") or _sc.get("image_16x9_id") or "").strip(),
                "image_9x16_drive_id": str(_sc.get("image_9x16_drive_id") or _sc.get("image_9_16_drive_id") or _sc.get("image_9x16_id") or "").strip(),
                "voice_name": str(_sc.get("voice_name") or "Orus").strip(),
            })
        _nxt_tts = str(_d_st.get("stage_C_next_episode_tts") or "").strip()
        if _nxt_tts:
            _plast = _sc_raw[-1] if isinstance(_sc_raw[-1], dict) else {}
            _pro_scenes.append({
                "text": _nxt_tts,
                "prompt_16x9": str(_plast.get("prompt_16x9") or _plast.get("image_prompt") or f"Sunset over Central Highlands Vietnam mountains, serene oil painting, no text"),
                "prompt_9x16": str(_plast.get("prompt_9x16") or _plast.get("image_prompt") or f"Vertical sunset over Central Highlands Vietnam mountains, serene oil painting, no text"), "audio_drive_id": str(_d_st.get("stage_D_outro_audio_id") or ((_draft_data.get("audio_config") or {}) if isinstance(_draft_data, dict) else {}).get("outro_blessing_audio_id") or ((_draft_data.get("outro_blessing") or {}) if isinstance(_draft_data, dict) else {}).get("prebuilt_audio_file_id") or ((_draft_data.get("outro_blessing") or {}) if isinstance(_draft_data, dict) else {}).get("audio_file_id") or _d_st.get("outro_audio_drive_id") or _d_st.get("next_episode_audio_drive_id") or _draft_data.get("outro_audio_drive_id") or _plast.get("prebuilt_audio_file_id") or _plast.get("audio_file_id") or _plast.get("audio_drive_id") or _plast.get("voice_audio_drive_id") or _plast.get("prebuilt_audio_drive_id") or _plast.get("tts_audio_drive_id") or "").strip(), "audio_filename": str(_d_st.get("outro_audio_filename") or _draft_data.get("outro_audio_filename") or _plast.get("audio_filename") or "").strip(),
            })
    else:
        _chunks = _pro_split(full_script, max_chars=820)
        for _idx_c, _ch in enumerate(_chunks):
            _bp = f"Central Highlands Vietnam K'Ho cultural heritage oil painting, chapter {entry['name']}, part {_idx_c + 1}, warm golden light, rich forest scenery, no text, no watermark"
            _pro_scenes.append({"text": _ch, "prompt_16x9": _bp, "prompt_9x16": _bp})

    print(f"[PRO ENGINE] Total scenes to render: {len(_pro_scenes)}")
    _scene_dir = os.path.join(work, "pro_scenes")
    os.makedirs(_scene_dir, exist_ok=True)
    _items_16 = []
    _items_9 = []
    _ok_img_16 = 0
    _ok_img_9 = 0

    # KCH_GEMINI_PREBUILT_FFMPEG_ONLY_V1
    _is_true_karaoke = isinstance(_draft_data, dict) and ("KARAOKE" in str(_draft_data.get("mode") or _draft_data.get("content_type") or "").upper() or (isinstance(_draft_data.get("karaoke_lyrics_timed"), list) and len(_draft_data.get("karaoke_lyrics_timed")) > 0))
    _has_prebuilt_mix = isinstance(_draft_data, dict) and isinstance(_draft_data.get("audio_config"), dict) and bool(str(_draft_data["audio_config"].get("bgm_karaoke_drive_id") or "").strip())
    _is_karaoke_pkg = _is_true_karaoke or _has_prebuilt_mix
    if _is_karaoke_pkg:
        print("[KARAOKE FFMPEG-ONLY] Detected Karaoke package — rendering directly with prebuilt 48kHz BGM, 16:9/9:16 images, and synced ASS lyrics (zero TTS)!", flush=True)
        _acfg = _draft_data.get("audio_config") if isinstance(_draft_data.get("audio_config"), dict) else {}
        _kassets = _draft_data.get("karaoke_assets") if isinstance(_draft_data.get("karaoke_assets"), dict) else {}
        _kbgm_id = str(_acfg.get("bgm_karaoke_drive_id") or _draft_data.get("bgm_drive_id") or _kassets.get("audio_single_m4a_id") or _kassets.get("bgm_karaoke_drive_id") or _kassets.get("bgm_drive_id") or "").strip()
        _kbgm_path = os.path.join(_scene_dir, "karaoke_bgm.m4a")
        if not _kch_dl_prebuilt(drive, _kbgm_id, _kbgm_path):
            raise RuntimeError(f"[KARAOKE ERR] Khong tai duoc nhac nen Karaoke Drive ID={_kbgm_id}")
        _k_scenes = _draft_data.get("scenes") if isinstance(_draft_data.get("scenes"), list) else []
        _k_lyrics = _draft_data.get("karaoke_lyrics_timed") if isinstance(_draft_data.get("karaoke_lyrics_timed"), list) else []
        if not _k_lyrics and str(_kassets.get("manifest_json_id") or "").strip():
            _kman_path = os.path.join(_scene_dir, "karaoke_manifest.json")
            if _kch_dl_prebuilt(drive, str(_kassets.get("manifest_json_id")).strip(), _kman_path):
                try:
                    with open(_kman_path, "r", encoding="utf-8") as _mf:
                        _mdata = json.load(_mf)
                    if isinstance(_mdata.get("karaoke_lyrics_timed"), list):
                        _k_lyrics = _mdata["karaoke_lyrics_timed"]
                        print(f"[KARAOKE MANIFEST] Loaded {len(_k_lyrics)} timed lyric events from manifest_json_id", flush=True)
                except Exception as _me:
                    print(f"[KARAOKE MANIFEST WARN] {_me}", flush=True)
        def _fmt_ass_t(sec):
            sec = max(0.0, float(sec))
            hh = int(sec // 3600); mm = int((sec % 3600) // 60); ss = sec % 60
            return f"{hh}:{mm:02d}:{ss:05.2f}"
        def _build_karaoke_mp4(out_path, w, h, img_key, include_lyrics: bool = True):
            import re as _re_k
            _ac = _draft_data.get("audio_config") or {}
            _sf = str(_ac.get("soundfont") or "").lower()
            _is_prebuilt_pkg = bool(_draft_data.get("strict_gemini_prebuilt_audio")) or str(_draft_data.get("pipeline_mode") or "").upper() == "FFMPEG_ONLY_ZERO_GEN"
            if (not _is_prebuilt_pkg) and ("fluidr3" in _sf or "musescore" not in _sf or not _ac.get("omr_musicxml_verified")):
                raise RuntimeError("BLOCKED_BY_CODE_LOCK: Karaoke bat buoc dung Audiveris OMR MusicXML (.mxl) + MuseScore_General.sf3, cam MIDI thu cong FluidR3_GM.sf2!")
            _ass_p = os.path.join(_scene_dir, f"karaoke_{w}x{h}.ass")
            _is_land = (w >= h)
            _fs = 54 if _is_land else 42
            _fs_dot = 42 if _is_land else 34
            _fs_cta = 30 if _is_land else 24
            _max_ch = 38 if _is_land else 22
            _y_a = 790 if _is_land else 1285
            _y_b = 880 if _is_land else 1380
            _y_dot = (_y_a - 64) if _is_land else 1215
            _x_l = 140 if _is_land else 70
            _x_r = (w - 140) if _is_land else (w - 70)
            _x_c = w // 2
            _box_y = 708 if _is_land else 1230
            _box_h = 212 if _is_land else 220

            _hdr = (
                f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\n\n"
                "[V4+ Styles]\n"
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                f"Style: RowA,DejaVu Sans,{_fs},&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,{1 if _is_land else 2},{_x_l if _is_land else 70},{80 if _is_land else 70},40,1\n"
                f"Style: RowB,DejaVu Sans,{_fs},&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,{3 if _is_land else 2},{80 if _is_land else 70},{_x_l if _is_land else 70},40,1\n"
                f"Style: Dots,DejaVu Sans,{_fs_dot},&H004FD5FF,&H004FD5FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,{1 if _is_land else 2},{_x_l if _is_land else 70},{80 if _is_land else 70},40,1\n"
                f"Style: TopCTA,DejaVu Sans,{_fs_cta},&H004FD5FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,3,2,0,8,60,60,36,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            )

            def _mk_kf(clean_txt, dur_s):
                words = [w0 for w0 in clean_txt.split() if w0]
                if not words:
                    return clean_txt
                tot_cs = max(20, int(round(dur_s * 100)))
                tot_len = sum(max(1, len(w0)) for w0 in words)
                parts = []
                used = 0
                for wi, w0 in enumerate(words):
                    cs = max(8, int(round(tot_cs * max(1, len(w0)) / tot_len))) if wi < len(words) - 1 else max(8, tot_cs - used)
                    used += cs
                    parts.append(f"{{\\kf{cs}}}{w0}")
                return " ".join(parts)

            def _mk_kf_from_words(word_objs):
                if not word_objs:
                    return ""
                parts = []
                prev_e = float(word_objs[0].get("s", 0.0))
                for wi, wo in enumerate(word_objs):
                    w_txt = str(wo.get("w") or "")
                    ws = float(wo.get("s", prev_e))
                    we = max(ws + 0.08, float(wo.get("e", ws + 0.12)))
                    sp = bool(wo.get("sp", True))
                    gap = ws - prev_e
                    if wi > 0 and gap >= 0.05:
                        gap_cs = int(round(gap * 100))
                        if gap_cs > 0:
                            parts.append(f"{{\\k{gap_cs}}}")
                    dur_cs = max(8, int(round((we - ws) * 100)))
                    parts.append(f"{{\\kf{dur_cs}}}{w_txt}{' ' if sp and wi < len(word_objs) - 1 else ''}")
                    prev_e = max(prev_e, we)
                return "".join(parts).rstrip()

            def _join_words_plain(word_objs):
                return "".join(
                    f"{str(wo.get('w') or '')}{' ' if bool(wo.get('sp', True)) and wi < len(word_objs) - 1 else ''}"
                    for wi, wo in enumerate(word_objs)
                ).rstrip()

            def _wrap_words_smart(word_objs, lim):
                plain = _join_words_plain(word_objs)
                if len(plain) <= lim or len(word_objs) <= 1:
                    return [word_objs]
                mid = len(word_objs) // 2
                best_split = mid
                if not bool(word_objs[mid - 1].get("sp", True)):
                    for offset in range(1, len(word_objs)):
                        for cand in (mid - offset, mid + offset):
                            if 1 <= cand < len(word_objs) and bool(word_objs[cand - 1].get("sp", True)):
                                best_split = cand
                                break
                        if best_split != mid:
                            break
                return [word_objs[:best_split], word_objs[best_split:]]

            def _split_short(txt, lim):
                txt = _re_k.sub(r"\{[^}]*\}", "", txt).replace("\\N", " ").strip()
                txt = " ".join(txt.split())
                if len(txt) <= lim:
                    return [txt]
                words = txt.split()
                mid = len(words) // 2
                return [" ".join(words[:mid]), " ".join(words[mid:])]

            _lyric_items = []
            _ev = []
            for _ln in _k_lyrics:
                if not isinstance(_ln, dict):
                    continue
                _t0 = float(_ln.get("start", 0.0))
                _t1 = max(_t0 + 0.4, float(_ln.get("end", _t0 + 3.0)))
                if _ln.get("type") == "countdown":
                    _dots = str(_ln.get("dots") or "● ● ●")
                    _ev.append(f"Dialogue: 2,{_fmt_ass_t(_t0)},{_fmt_ass_t(_t1)},Dots,,0,0,0,,{{{chr(92)}an{1 if _is_land else 2}{chr(92)}pos({_x_l if _is_land else _x_c},{_y_dot})\\t(0,120,\\fscx122\\fscy122)\\t(120,280,\\fscx100\\fscy100)}}{_dots}")
                    continue
                _raw_tx = str(_ln.get("text") or "").strip()
                _word_objs = _ln.get("words") if isinstance(_ln.get("words"), list) else []
                if not _raw_tx and not _word_objs:
                    continue
                if "●" in _raw_tx and "\\N" in _raw_tx:
                    _dpart = _re_k.sub(r"\{[^}]*\}", "", _raw_tx.split("\\N")[0]).strip()
                    _ev.append(f"Dialogue: 2,{_fmt_ass_t(_t0)},{_fmt_ass_t(_t1)},Dots,,0,0,0,,{{{chr(92)}an{1 if _is_land else 2}{chr(92)}pos({_x_l if _is_land else _x_c},{_y_dot})\\t(0,120,\\fscx122\\fscy122)\\t(120,280,\\fscx100\\fscy100)}}{_dpart}")
                    continue
                if _word_objs:
                    _w_chunks = _wrap_words_smart(_word_objs, _max_ch)
                    for _ch_words in _w_chunks:
                        if not _ch_words:
                            continue
                        _c_t0 = float(_ch_words[0].get("s", _t0))
                        _c_t1 = max(_c_t0 + 0.15, float(_ch_words[-1].get("e", _t1)))
                        _ch_plain = _join_words_plain(_ch_words)
                        _lyric_items.append((_c_t0, _c_t1, _ch_plain, _ch_words))
                else:
                    _first_line = _raw_tx.split("\\N")[0]
                    _chunks = _split_short(_first_line, _max_ch)
                    _span = (_t1 - _t0) / max(1, len(_chunks))
                    for _ci, _ch in enumerate(_chunks):
                        _lyric_items.append((_t0 + _ci * _span, _t0 + (_ci + 1) * _span, _ch, None))

            # Build strictly 2-line alternating A/B stationary karaoke (NEVER 3 rows!)
            for _idx, (_t0, _t1, _ch, _ch_words) in enumerate(_lyric_items):
                _is_a = (_idx % 2 == 0)
                _style = "RowA" if _is_a else "RowB"
                _pos = (f"{{{chr(92)}an1{chr(92)}pos({_x_l},{_y_a})}}" if _is_a else f"{{{chr(92)}an3{chr(92)}pos({_x_r},{_y_b})}}") if _is_land else (f"{{{chr(92)}an2{chr(92)}pos({_x_c},{_y_a})}}" if _is_a else f"{{{chr(92)}an2{chr(92)}pos({_x_c},{_y_b})}}")
                _pre = max(0.0, _t0 - 1.1)
                if _idx >= 2:
                    _pre = max(_pre, _lyric_items[_idx - 2][1] + 0.08)
                _is_last_lyric = (_idx == len(_lyric_items) - 1)
                _post = _t1 + (1.25 if _is_last_lyric else 0.35)
                if _idx + 2 < len(_lyric_items):
                    _post = min(_post, _lyric_items[_idx + 2][0] - 0.10)
                if _pre < _t0 - 0.05:
                    _ev.append(f"Dialogue: 1,{_fmt_ass_t(_pre)},{_fmt_ass_t(_t0)},{_style},,0,0,0,,{_pos}{{\\fad(180,0)\\c&H00FFFFFF&\\alpha&H40&}}{_ch}")
                _kf_tx = _mk_kf_from_words(_ch_words) if _ch_words else _mk_kf(_ch, max(0.3, _t1 - _t0))
                _ev.append(f"Dialogue: 1,{_fmt_ass_t(_t0)},{_fmt_ass_t(_t1)},{_style},,0,0,0,,{_pos}{{\\fscx104\\fscy104}}{_kf_tx}")
                if _post > _t1 + 0.05:
                    _fade_ms = 800 if _is_last_lyric else 180
                    _ev.append(f"Dialogue: 1,{_fmt_ass_t(_t1)},{_fmt_ass_t(_post)},{_style},,0,0,0,,{_pos}{{\\fad(0,{_fade_ms})\\c&H004FD5FF&}}{_ch}")

            # Every 60s TopCTA interaction banner
            _max_t = max((x[1] for x in _lyric_items), default=180.0)
            _cta_t = 60.0
            while _cta_t < _max_t - 10.0:
                _ev.append(f"Dialogue: 3,{_fmt_ass_t(_cta_t)},{_fmt_ass_t(_cta_t + 8.0)},TopCTA,,0,0,0,,{{\\fad(400,400)}}KONCAUHE.INFO.VN  •  Nhấn Thích, Bình luận & Đăng ký kênh để đón nghe Thánh Ca K'Ho")
                _cta_t += 60.0

            open(_ass_p, "w", encoding="utf-8").write(_hdr + "\n".join(_ev) + "\n")
            # [KCH-OMR-ASS-OVERRIDE]
            _vc_ass = (_draft_data.get("video_config") or {}).get("ass_content_16x9" if _is_land else "ass_content_9x16")
            if isinstance(_vc_ass, str) and "[Events]" in _vc_ass:
                open(_ass_p, "w", encoding="utf-8").write(_vc_ass)
                print(f"[KCH-OMR-ASS] Nap ASS 2 hang A/B khop tung not ({w}x{h}, {len(_vc_ass)}B)", flush=True)
            # [KCH-ASS-FAILFAST]
            if not (isinstance(_vc_ass, str) and "[Events]" in _vc_ass):
                _ass_did = str(_ac.get("karaoke_ass_16x9_drive_id" if _is_land else "karaoke_ass_9x16_drive_id") or _ac.get("karaoke_ass_drive_id") or "").strip()
                if _ass_did:
                    _dl_ass = os.path.join(_scene_dir, f"karaoke_dl_{w}x{h}.ass")
                    if _kch_dl_prebuilt(drive, _ass_did, _dl_ass) and "[Events]" in open(_dl_ass, encoding="utf-8", errors="ignore").read():
                        shutil.copyfile(_dl_ass, _ass_p)
                        print(f"[KCH-ASS-FALLBACK] Tai ASS tu Drive ({w}x{h})", flush=True)
            if include_lyrics and "Dialogue:" not in open(_ass_p, encoding="utf-8", errors="ignore").read():
                raise RuntimeError(f"[KCH-ASS-FAILFAST] File ASS rong (0 dong Dialogue) cho {w}x{h} — dung render tranh xuat video khong chu!")
            _segs = []
            for _ki, _ks in enumerate(_k_scenes, 1):
                _fid = str(_ks.get(img_key) or _ks.get("image_drive_id") or "").strip()
                _ip = os.path.join(_scene_dir, f"k_{w}x{h}_{_ki:02d}.png")
                if not _kch_dl_prebuilt(drive, _fid, _ip): continue
                _dur = max(2.0, float(_ks.get("end_sec", _ki * 35)) - float(_ks.get("start_sec", (_ki - 1) * 35)))
                _sp = os.path.join(_scene_dir, f"k_{w}x{h}_{_ki:02d}.mp4")
                subprocess.run(["ffmpeg", "-y", "-loop", "1", "-t", f"{_dur:.2f}", "-i", _ip, "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p", _sp], check=True, capture_output=True)
                _segs.append(_sp)
            if not _segs:
                raise RuntimeError(f"[KARAOKE ERR] Khong tai duoc anh {w}x{h}")
            _cl = os.path.join(_scene_dir, f"klist_{w}x{h}.txt")
            open(_cl, "w", encoding="utf-8").write("\n".join(f"file '{p}'" for p in _segs) + "\n")
            _raw_v = os.path.join(_scene_dir, f"kraw_{w}x{h}.mp4")
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", _cl, "-c", "copy", _raw_v], check=True, capture_output=True)
            def _probe_dur_sec(fpath):
                try:
                    _pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(fpath)], capture_output=True, text=True, check=True)
                    return float((_pr.stdout or "0").strip() or "0")
                except Exception:
                    return 0.0
            _a_dur, _v_dur = _probe_dur_sec(_kbgm_path), _probe_dur_sec(_raw_v)
            _fin_dur = min(_a_dur, _v_dur) if (_a_dur > 5.0 and _v_dur > 5.0) else max(_a_dur, _v_dur)
            _vf_fade = f",fade=t=out:st={max(1.0, _fin_dur - 3.0):.2f}:d=3.0" if _fin_dur > 6.0 else ""
            _af_fade = f"afade=t=out:st={max(1.0, _fin_dur - 2.8):.2f}:d=2.8:curve=exp" if _fin_dur > 6.0 else "anull"
            if include_lyrics and _fin_dur > 14.0:
                _cur_ass = open(_ass_p, "r", encoding="utf-8").read()
                if "KONCAUHE.INFO.VN" not in _cur_ass.split("[Events]")[-1][-300:]:
                    _song_ttl = str(_draft_data.get("song_title_original") or _draft_data.get("title") or "").strip()
                    _ec_s, _ec_e = max(0.0, _fin_dur - 5.8), max(1.5, _fin_dur - 0.4)
                    _ec_fs, _ec_sub = (54, 32) if _is_land else (42, 26)
                    open(_ass_p, "a", encoding="utf-8").write(f"Dialogue: 4,{_fmt_ass_t(_ec_s)},{_fmt_ass_t(_ec_e)},TopCTA,,0,0,0,,{{\\an5\\pos({w//2},{h//2})\\fad(800,1200)\\bord4\\shad2\\3c&H00000000&\\4c&H80000000&\\c&H004FD5FF&\\fs{_ec_fs}}}{_song_ttl}\\N{{\\r\\fs{_ec_sub}\\c&H00FFFFFF&\\bord3\\shad1.5}}KONCAUHE.INFO.VN\n")
            _ass_esc = _ass_p.replace("\\", "/").replace(":", "\\:")
            _lg_s = 156 if _is_land else 142
            _lg_rx = 85 if _is_land else 65
            if logo and os.path.exists(logo):
                _fc = (
                    (f"[0:v]ass='{_ass_esc}'[vsub];" if include_lyrics else "[0:v]null[vsub];") +
                    f"[2:v]scale={_lg_s}:{_lg_s},format=rgba,split[lg_rgb][lg_a];"
                    f"[lg_rgb]eq=brightness='0.18*sin(2*PI*t/1.4)':saturation='1.0+0.25*sin(2*PI*t/1.4)':eval=frame,format=rgba[lg_p];"
                    f"[lg_a]alphaextract[lg_mask];"
                    f"[lg_p][lg_mask]alphamerge[lg];"
                    f"[vsub][lg]overlay=W-w-{_lg_rx}:H-h-30:shortest=1:format=auto{_vf_fade},format=yuv420p[vout];"
                    f"[1:a]{_af_fade}[aout]"
                )
                subprocess.run(["ffmpeg", "-y", "-i", _raw_v, "-i", _kbgm_path, "-framerate", "30", "-loop", "1", "-i", logo, "-filter_complex", _fc, "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k", "-shortest", "-movflags", "+faststart", out_path], check=True, capture_output=True)
            else:
                subprocess.run(["ffmpeg", "-y", "-i", _raw_v, "-i", _kbgm_path, "-vf", ((f"ass='{_ass_esc}'{_vf_fade},format=yuv420p") if include_lyrics else f"null{_vf_fade},format=yuv420p"), "-af", _af_fade, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k", "-shortest", "-movflags", "+faststart", out_path], check=True, capture_output=True)
            print(f"[KARAOKE OK] Built {out_path} ({w}x{h}) — Modern 2-Line A/B + Pulsing Logo", flush=True)
        def _wrap_shared_io(body_mp4, intro_p, outro_p, w, h):
            parts = [x for x in (intro_p, body_mp4, outro_p) if x and os.path.exists(str(x))]
            if len(parts) <= 1:
                return
            norm_ts = []
            for pi, src_p in enumerate(parts):
                tp = os.path.join(_scene_dir, f"wio_{w}x{h}_{pi}.ts")
                subprocess.run([
                    "ffmpeg", "-y", "-i", str(src_p),
                    "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                    "-f", "mpegts", tp
                ], check=True, capture_output=True)
                norm_ts.append(tp)
            tmp_out = body_mp4 + ".wio.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-fflags", "+genpts", "-i", "concat:" + "|".join(norm_ts),
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "384k",
                "-movflags", "+faststart", tmp_out
            ], check=True, capture_output=True)
            os.replace(tmp_out, body_mp4)
            print(f"[SHARED-IO OK] Attached SHARED_INTRO + SHARED_OUTRO ({w}x{h}, 384k) for non-Karaoke", flush=True)

        if args.aspect in ("both", "16:9"):
            _build_karaoke_mp4(mp4_16x9, 1920, 1080, "image_16x9_id")
            if _is_true_karaoke:
                inst_16x9 = os.path.join(work, f"{base_name}_INSTRUMENTAL_16x9.mp4")
                _build_karaoke_mp4(inst_16x9, 1920, 1080, "image_16x9_id", include_lyrics=False)
            if not _is_true_karaoke:
                _wrap_shared_io(mp4_16x9, assets.get("SHARED_INTRO_KONCAUHE_16x9_MASTER_OFFICIAL.mp4", ""), assets.get("SHARED_OUTRO_KONCAUHE_16x9_MASTER_OFFICIAL.mp4", ""), 1920, 1080)
        if args.aspect in ("both", "9:16"):
            _build_karaoke_mp4(mp4_9x16, 1080, 1920, "image_9x16_id")
            if _is_true_karaoke:
                inst_9x16 = os.path.join(work, f"{base_name}_INSTRUMENTAL_9x16.mp4")
                _build_karaoke_mp4(inst_9x16, 1080, 1920, "image_9x16_id", include_lyrics=False)
            if not _is_true_karaoke:
                _wrap_shared_io(mp4_9x16, assets.get("SHARED_INTRO_KONCAUHE_9x16_MASTER_OFFICIAL.mp4", ""), assets.get("SHARED_OUTRO_KONCAUHE_9x16_MASTER_OFFICIAL.mp4", ""), 1080, 1920)
    if not _is_karaoke_pkg:
        for _i, _sc in enumerate(_pro_scenes, 1):
            _wav = Path(_scene_dir) / f"scene_{_i:02d}.wav"
            _ok_t = False; _pre_aid = str(_sc.get("prebuilt_audio_file_id") or _sc.get("audio_file_id") or _sc.get("audio_drive_id") or _sc.get("voice_audio_drive_id") or _sc.get("prebuilt_audio_drive_id") or _sc.get("tts_audio_drive_id") or "").strip(); _pre_afn = str(_sc.get("audio_filename") or "").strip(); _strict_gemini_audio = isinstance(_draft_data, dict) and ((_draft_data.get("allow_github_tts_gen") is False) or bool(_draft_data.get("strict_gemini_prebuilt_audio")))
            if _pre_aid or (_pre_afn and isinstance(assets, dict) and assets.get(_pre_afn) and os.path.exists(str(assets[_pre_afn]))):
                _ok_t = (_kch_dl_prebuilt(drive, _pre_aid, _wav) if _pre_aid else (bool(__import__("shutil").copy2(str(assets[_pre_afn]), str(_wav))) and _wav.exists() and _wav.stat().st_size > 1000))
                if _ok_t:
                    print(f"[FFMPEG-ONLY] Scene {_i}: dung audio da vai co san tu Gemini Drive ({_pre_aid or _pre_afn})")
            if not _ok_t and not _strict_gemini_audio:
                _tts_text = preprocess_koho_tts(_sc["text"])
                _ok_t = _pro_tts(_tts_text, _wav, _gemini_key, voice_name=str(_sc.get("voice_name") or "Orus"), scene=_sc, package=_draft_data)
            if not _ok_t or not _wav.exists() or _wav.stat().st_size < 1000:
                if _strict_gemini_audio: raise RuntimeError("STRICT_GEMINI_AUDIO_REQUIRED: Refusing single-voice edge-tts fallback.")  # KCH_EDGE_NEURAL_FALLBACK_V1
                try:
                    import asyncio as _a_fb, edge_tts as _et_fb, tempfile as _tf_fb, subprocess as _sp_fb, re as _re_fb
                    _clean_fb = _re_fb.sub(r'[“”"<>]', ' ', preprocess_koho_tts(_sc["text"])).strip()
                    _clean_fb = _re_fb.sub(r"\s+", " ", _clean_fb)
                    _sents_fb = _re_fb.split(r"(?<=[.!?;:])\s+", _clean_fb)
                    _cks_fb, _cur_fb = [], ""
                    for _sf in _sents_fb:
                        if not _sf: continue
                        if len(_cur_fb) + len(_sf) + 1 <= 450:
                            _cur_fb = f"{_cur_fb} {_sf}".strip()
                        else:
                            if _cur_fb: _cks_fb.append(_cur_fb)
                            _cur_fb = _sf[:450]
                    if _cur_fb: _cks_fb.append(_cur_fb)
                    async def _run_et_fb(_ck_list, _td_fb):
                        _pws = []
                        for _ci, _ch in enumerate(_ck_list, 1):
                            _mp3 = os.path.join(_td_fb, f"c{_ci:02d}.mp3")
                            _pw = os.path.join(_td_fb, f"c{_ci:02d}.wav")
                            _done_c = False
                            for _vc in ("vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural"):
                                for _at in range(2):
                                    try:
                                        await _et_fb.Communicate(_ch, voice=_vc, rate="+0%").save(_mp3)
                                        if os.path.exists(_mp3) and os.path.getsize(_mp3) > 512:
                                            _done_c = True; break
                                    except Exception:
                                        await _a_fb.sleep(1.0)
                                if _done_c: break
                            if not _done_c:
                                return []
                            _sp_fb.run(["ffmpeg", "-y", "-i", _mp3, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", _pw], stdout=_sp_fb.DEVNULL, stderr=_sp_fb.DEVNULL, check=True)
                            _pws.append(_pw)
                        return _pws
                    with _tf_fb.TemporaryDirectory() as _td_fb:
                        _pws = _a_fb.run(_run_et_fb(_cks_fb, _td_fb))
                        if _pws:
                            _lf = os.path.join(_td_fb, "list.txt")
                            open(_lf, "w", encoding="utf-8").write("\n".join(f"file '{p}'" for p in _pws))
                            _sp_fb.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", _lf, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(_wav)], stdout=_sp_fb.DEVNULL, stderr=_sp_fb.DEVNULL, check=True)
                            if _wav.exists() and _wav.stat().st_size > 1000:
                                _ok_t = True
                                print(f"[TTS FALLBACK NEURAL] Scene {_i}: edge-tts vi-VN-NamMinhNeural OK ({len(_cks_fb)} chunks)")
                except Exception as _ef:
                    print(f"[TTS FALLBACK NEURAL WARN] Scene {_i}: {_ef}")
            if not _ok_t or not _wav.exists() or _wav.stat().st_size < 1000:
                if not _kch_emergency_tts_chunked(preprocess_koho_tts(_sc["text"]), str(_wav)):
                    raise RuntimeError(f"[PRO GUARDRAIL] Gemini TTS Orus & Neural fallback failed at scene {_i}!")
    
            if args.aspect in ("both", "16:9"):
                _img16 = Path(_scene_dir) / f"scene_{_i:02d}_16x9.png"
                _got16 = False
                if _sc.get("image_drive_id"):
                    _got16 = _kch_dl_prebuilt(drive, _sc["image_drive_id"], _img16)
                    if _got16:
                        print(f"[FFMPEG-ONLY] Scene {_i}: dung anh 16:9 co san tu Gemini Drive")
                if not _got16:
                    _got16 = _pro_img(_sc["prompt_16x9"], _img16, _gemini_key, aspect="16:9", seed=100 + target_ky * 31 + _i)
                if _got16:
                    _ok_img_16 += 1
                _items_16.append({"audio": _wav, "image": _img16, "text": _sc["text"]})
    
            if args.aspect in ("both", "9:16"):
                _img9 = Path(_scene_dir) / f"scene_{_i:02d}_9x16.png"
                _img16_ref = Path(_scene_dir) / f"scene_{_i:02d}_16x9.png"
                _got9 = False
                if _sc.get("image_9x16_drive_id"):
                    _got9 = _kch_dl_prebuilt(drive, _sc["image_9x16_drive_id"], _img9)
                    if _got9:
                        print(f"[FFMPEG-ONLY] Scene {_i}: dung anh 9:16 co san tu Gemini Drive")
                if not _got9 and _img16_ref.exists() and _img16_ref.stat().st_size > 15000:
                    try:
                        from scripts.koncauhe_pro_engine import _smart_crop_image as _sc_crop
                        _got9 = _sc_crop(_img16_ref, _img9, target_aspect="9:16")
                    except Exception:
                        _got9 = False
                if not _got9:
                    _got9 = _pro_img(_sc["prompt_9x16"], _img9, _gemini_key, aspect="9:16", seed=500 + target_ky * 31 + _i)
                if _got9:
                    _ok_img_9 += 1
                _items_9.append({"audio": _wav, "image": _img9, "text": _sc["text"]})
    
        # Hard image coverage guardrail (>= 80% real images)
        if args.aspect in ("both", "16:9") and _ok_img_16 < max(1, int(0.8 * len(_pro_scenes))):
            raise RuntimeError(f"[PRO GUARDRAIL] Only {_ok_img_16}/{len(_pro_scenes)} real 16:9 images generated — aborting black-screen video!")
        if args.aspect in ("both", "9:16") and _ok_img_9 < max(1, int(0.8 * len(_pro_scenes))):
            raise RuntimeError(f"[PRO GUARDRAIL] Only {_ok_img_9}/{len(_pro_scenes)} real 9:16 images generated — aborting black-screen video!")
    
        print(f"[PRO ENGINE] Media ready: 16x9 imgs={_ok_img_16}/{len(_pro_scenes)} | 9x16 imgs={_ok_img_9}/{len(_pro_scenes)}")
    
        if args.aspect in ("both", "16:9"):
            _pro_build_video(
                _items_16, Path(mp4_16x9), "1920x1080",
                intro=assets.get("SHARED_INTRO_KONCAUHE_16x9_MASTER_OFFICIAL.mp4", ""),
                outro=assets.get("SHARED_OUTRO_KONCAUHE_16x9_MASTER_OFFICIAL.mp4", ""),
                bgm=bgm, logo=logo, gong=gong,
            )
        if args.aspect in ("both", "9:16"):
            _pro_build_video(
                _items_9, Path(mp4_9x16), "1080x1920",
                intro=assets.get("SHARED_INTRO_KONCAUHE_9x16_MASTER_OFFICIAL.mp4", ""),
                outro=assets.get("SHARED_OUTRO_KONCAUHE_9x16_MASTER_OFFICIAL.mp4", ""),
                bgm=bgm, logo=logo, gong=gong,
            )

    # Smart AI Dual-Channel Professional Posts (YouTube SEO 16:9 + Facebook 9:16)
    _next_entry = next((e for e in book.get("toc_entries", []) if not e.get("is_group") and int(e.get("ky_number", 0)) == target_ky + 1), None)
    _next_title = str(_next_entry.get("name") or "") if _next_entry else "Kỳ tiếp theo"
    _sp_top = (_draft_data.get("social_posts") if isinstance(_draft_data, dict) and isinstance(_draft_data.get("social_posts"), dict) else {})
    _pre_yt = str((_d_st.get("yt_post_text") if isinstance(locals().get("_d_st"), dict) else "") or ((_sp_top.get("youtube_16x9") or {}).get("description") if isinstance(_sp_top.get("youtube_16x9"), dict) else "") or _sp_top.get("youtube_post") or "").strip()
    _fb_obj = (_sp_top.get("facebook_9x16") if isinstance(_sp_top.get("facebook_9x16"), dict) else {})
    _pre_fb = str((_d_st.get("fb_post_text") if isinstance(locals().get("_d_st"), dict) else "") or _fb_obj.get("post_text") or _fb_obj.get("caption") or _fb_obj.get("description") or _sp_top.get("facebook_post") or "").strip()
    if _pre_yt and _pre_fb:
        _yt_post, _fb_post = _pre_yt, _pre_fb
        print(f"[FFMPEG-ONLY] Dung bai dang 7 phan co san tu Gemini (0 API call)")
    else:
        _dual = _pro_posts(target_ky, book["book_title"], entry["name"], full_script, _next_title, _gemini_key)
        if isinstance(_dual, dict):
            _yt_post = str(_dual.get("yt_post") or _dual.get("youtube") or "").strip()
            _fb_post = str(_dual.get("fb_post") or _dual.get("facebook") or "").strip()
        elif isinstance(_dual, (tuple, list)) and len(_dual) >= 2:
            _yt_post, _fb_post = str(_dual[0]).strip(), str(_dual[1]).strip()
        else:
            _yt_post = _fb_post = str(_dual).strip()

    post_16_txt = os.path.join(work, f"{base_name}_16x9.txt")
    post_9_txt  = os.path.join(work, f"{base_name}_9x16.txt")
    with open(post_16_txt, "w", encoding="utf-8") as f:
        f.write(_yt_post)
    with open(post_9_txt, "w", encoding="utf-8") as f:
        f.write(_fb_post)
    print(f"[PRO POSTS] YT_16x9={len(_yt_post)} chars | FB_9x16={len(_fb_post)} chars")

    id_16 = upload_to_drive(drive, mp4_16x9, YT_FOLDER_ID, "video/mp4") if args.aspect in ("both", "16:9") else ""
    id_9 = upload_to_drive(drive, mp4_9x16, FB_FOLDER_ID, "video/mp4") if args.aspect in ("both", "9:16") else ""
    id_post_16 = upload_to_drive(drive, post_16_txt, POSTS_FOLDER_ID, "text/plain")
    id_post_9  = upload_to_drive(drive, post_9_txt, POSTS_FOLDER_ID, "text/plain")
    id_post = f"{id_post_16},{id_post_9}"
    _i16 = locals().get("inst_16x9", "")
    _bgm_inst = str(locals().get("bgm", "") or "")
    if (not _i16 or not os.path.exists(_i16)) and args.aspect in ("both", "16:9") and mp4_16x9 and os.path.exists(mp4_16x9) and _bgm_inst and os.path.exists(_bgm_inst):
        _i16_cand = os.path.join(work, f"{base_name}_INSTRUMENTAL_16x9.mp4")
        try:
            import subprocess as _subp
            _subp.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
                "-i", mp4_16x9, "-stream_loop", "-1", "-i", _bgm_inst,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "384k", "-ar", "48000", "-ac", "2",
                "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
                "-shortest", "-movflags", "+faststart", _i16_cand
            ], check=True)
            if os.path.exists(_i16_cand) and os.path.getsize(_i16_cand) > 100000:
                _i16 = _i16_cand
                print(f"[INSTRUMENTAL AUTO] Da tao ban Khong Loi 16:9: {os.path.basename(_i16)}")
        except Exception as _inst_err:
            print(f"[INSTRUMENTAL AUTO WARN] Khong tao duoc ban Khong Loi 16:9: {_inst_err}")
    if _i16 and os.path.exists(_i16):
        _inst_title = f"Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — {entry['name']}"
        _inst_body = (
            _inst_title + chr(10) + chr(10)
            + "Giai điệu hòa tấu nhạc cụ Tây Nguyên êm dịu, không lời, thích hợp nghe tĩnh tâm, cầu nguyện và thưởng thức âm hưởng đại ngàn." + chr(10)
            + "Sản xuất bởi KONCAUHE.INFO.VN." + chr(10) + chr(10)
            + "#NhacKhongLoi #HoaTauTayNguyen #NhacCuTayNguyen #KonCauHe"
        )
        _inst_txt_16 = os.path.join(work, f"{base_name}_INSTRUMENTAL_16x9.txt")
        with open(_inst_txt_16, "w", encoding="utf-8") as f:
            f.write(_inst_body)
        upload_to_drive(drive, _i16, YT_FOLDER_ID, "video/mp4")
        upload_to_drive(drive, _inst_txt_16, POSTS_FOLDER_ID, "text/plain")

    if target_ky in prog.get("failed_queue", []):
        prog["failed_queue"].remove(target_ky)
    prog.update({
        "active": False, "status": "COMPLETED", "book_id": book["book_id"], "book_title": book["book_title"],
        "last_completed_ky": max(int(prog.get("last_completed_ky", 0)), target_ky),
        "last_title": entry["name"], "last_drive_16x9": id_16, "last_drive_9x16": id_9, "last_drive_post": id_post,
        "updated_at": datetime.now(timezone.utc).isoformat()
    })
    with open(prog_path, "w", encoding="utf-8") as f:
        json.dump(prog, f, ensure_ascii=False, indent=2)
    print(f"DONE Ky {target_ky}: 16x9={id_16} | 9x16={id_9} | post={id_post}")

if __name__ == "__main__":
    main()


# === KONCAUHE OCR K'HO SIL v5 RENDER GATE ===
try:
    from text_audio_guard import audit_before_tts as _kch_audit_before_tts
except Exception:
    _kch_audit_before_tts = None

def enforce_kho_sil_render_gate(text: str, doc_state: str = "TEXT_APPROVED") -> dict:
    if _kch_audit_before_tts is None:
        return {"ok": False, "state": "NEEDS_HUMAN_REVIEW", "reason": "Missing text_audio_guard"}
    res = _kch_audit_before_tts(text, doc_state=doc_state, require_approved=True)
    if not res.get("ok"):
        raise RuntimeError(res.get("reason", "BLOCKED_BY_KHO_SIL_GATE"))
    return res
