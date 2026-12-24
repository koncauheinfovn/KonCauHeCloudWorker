# -*- coding: utf-8 -*-
"""KONCAUHE Pro Render Engine:
1) Gemini TTS Orus (5-model rotation, NEVER gTTS robot)
2) Multi-tier Scene Image Gen (Gemini Image -> Pollinations Flux nologo, NEVER blank screen)
3) Per-scene Ken Burns video builder synced 1-to-1 with scene audio
4) Smart AI Dual-Channel Post SEO Builder (separate YouTube 16:9 & Facebook 9:16 posts, 7 parts, >=1100 chars)
"""
import base64, json, os, re, time, urllib.error, urllib.parse, urllib.request, wave
from pathlib import Path
from subprocess import run as exec_cmd

GEMINI_TTS_MODELS = [
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
    "gemini-2.5-pro-preview-tts",
]
GEMINI_IMG_MODELS = [
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-2.5-flash-image",
    "gemini-3-pro-image",
]
GEMINI_TEXT_MODELS = [
    "gemini-2.5-flash",
    "gemini-flash-lite-latest",
    "gemini-2.5-pro",
]
FIXED_CLOSING = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

def split_text_no_truncation(text: str, max_chars: int = 850):
    """Split text at paragraph/sentence/word boundaries without EVER dropping a single character."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    sents = re.split(r"(?<=[.!?…:;—])\s+", text)
    chunks, cur = [], ""
    for s in sents:
        s = s.strip()
        if not s:
            continue
        if len(s) > max_chars:
            words = s.split()
            for w in words:
                if len(cur) + len(w) + 1 <= max_chars:
                    cur = (cur + " " + w).strip()
                else:
                    if cur:
                        chunks.append(cur)
                    cur = w
        elif len(cur) + len(s) + 1 <= max_chars:
            cur = (cur + " " + s).strip()
        else:
            if cur:
                chunks.append(cur)
            cur = s
    if cur:
        chunks.append(cur)
    return chunks

def _pcm_to_wav(pcm_bytes: bytes, out_wav: Path, rate: int = 24000):
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm_bytes)

def generate_tts_orus_pro(text: str, out_wav: Path, api_key: str, voice_name: str = "Orus") -> bool:
    """Generate natural Vietnamese narration via 5-model Gemini TTS Orus rotation. Never falls back to gTTS."""
    chunks = split_text_no_truncation(text, max_chars=850)
    if not chunks:
        return False
    pcm_all = bytearray()
    for idx, ch in enumerate(chunks):
        ok = False
        for m in GEMINI_TTS_MODELS:
            payload = {
                "contents": [{"parts": [{"text": ch}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
                },
            }
            for att in range(2):
                try:
                    req = urllib.request.Request(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        d = json.loads(resp.read().decode("utf-8"))
                    b64 = d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                    raw = base64.b64decode(b64)
                    if len(raw) > 2000:
                        pcm_all.extend(raw)
                        ok = True
                        break
                except urllib.error.HTTPError as e:
                    if e.code == 429:
                        time.sleep(3 + att * 4)
                    else:
                        break
                except Exception:
                    time.sleep(2)
            if ok:
                break
        if not ok:
            print(f"[PRO TTS ERR] Chunk {idx+1}/{len(chunks)} failed on all 5 Gemini TTS models", flush=True)
            return False
        time.sleep(0.5)
    _pcm_to_wav(bytes(pcm_all), out_wav, rate=24000)
    return out_wav.exists() and out_wav.stat().st_size > 4000

def generate_scene_image_pro(prompt: str, out_png: Path, api_key: str, aspect: str = "16:9", seed: int = 101) -> bool:
    """Generate real scene illustration: Tier 1 Gemini Image -> Tier 2 Pollinations Flux/Turbo (nologo)."""
    from PIL import Image
    import io

    target_w, target_h = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    gen_w, gen_h = (1280, 720) if aspect == "16:9" else (720, 1280)

    # Tier 1: Gemini Image
    if api_key:
        for m in GEMINI_IMG_MODELS:
            payload = {
                "contents": [{"parts": [{"text": f"{prompt}. Aspect ratio {aspect}. Pure full-bleed artwork, zero text, zero watermark."}]}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            }
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                parts = d["candidates"][0]["content"]["parts"]
                b64 = next((p["inlineData"]["data"] for p in parts if "inlineData" in p), "")
                if b64:
                    img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
                    # Slight 3% edge crop to remove any corner watermark, then resize Full HD
                    cw, ch = img.size
                    img = img.crop((int(cw*0.02), int(ch*0.02), int(cw*0.98), int(ch*0.96)))
                    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
                    img.save(str(out_png), "PNG")
                    return True
            except Exception:
                continue

    # Tier 2: Pollinations Flux / Turbo (free, nologo)
    clean_p = urllib.parse.quote(prompt[:420], safe="")
    for model in ["flux", "turbo"]:
        for att in range(2):
            url = f"https://image.pollinations.ai/prompt/{clean_p}?width={gen_w}&height={gen_h}&model={model}&nologo=true&seed={seed + att}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 KONCAUHE/2.0"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read()
                if len(raw) > 15000:
                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
                    img.save(str(out_png), "PNG")
                    return True
            except Exception:
                time.sleep(3)
    return False

def _probe_duration(media_path: Path) -> float:
    r = exec_cmd(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
        capture_output=True, text=True
    )
    try:
        return max(1.0, float((r.stdout or "0").strip()))
    except Exception:
        return 5.0

def build_scene_video_pro(scene_items, out_mp4: Path, size: str, intro: str = "", outro: str = "", bgm: str = "", logo: str = "", gong: str = ""):
    # KCH_MISSING_IMG_FALLBACK_V1
    if isinstance(img_paths, (list, tuple)):
        _valid_imgs = [p for p in img_paths if p and os.path.isfile(str(p)) and os.path.getsize(str(p)) > 1000]
        if _valid_imgs:
            img_paths = [
                (p if (p and os.path.isfile(str(p)) and os.path.getsize(str(p)) > 1000) else _valid_imgs[idx % len(_valid_imgs)])
                for idx, p in enumerate(img_paths)
            ]
    """Build Full HD video from per-scene (image_path, audio_wav, motion) synced 1-to-1 with Ken Burns motion."""
    w, h = map(int, size.split("x"))
    work = out_mp4.parent / f"work_{out_mp4.stem}"
    work.mkdir(parents=True, exist_ok=True)
    ts_parts = []

    if intro and os.path.exists(intro):
        ip = work / "00_intro.ts"
        exec_cmd([
            "ffmpeg", "-y", "-i", intro,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-f", "mpegts", str(ip)
        ], check=True, capture_output=True)
        ts_parts.append(str(ip))

    # Concatenate all scene audios into one master body audio, and build matching Ken Burns visual clips
    body_clips = []
    for idx, item in enumerate(scene_items):
        img_p = Path(item["image"])
        aud_p = Path(item["audio"])
        dur = _probe_duration(aud_p)
        frames = max(30, int(dur * 30) + 2)
        motion = item.get("motion", "slow_zoom_in")
        if motion == "slow_zoom_out":
            zp = f"zoompan=z='max(1.0,1.12-0.12*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"
        elif motion == "pan_right_slow":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"
        elif motion == "pan_left_slow":
            zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"
        else:
            zp = f"zoompan=z='min(1.12,1.0+0.12*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"

        clip_ts = work / f"sc_{idx:02d}.ts"
        inputs = ["-loop", "1", "-t", f"{dur:.3f}", "-i", str(img_p), "-i", str(aud_p)]
        if logo and os.path.exists(logo):
            inputs += ["-i", logo]
            vf = f"[0:v]scale={w*2}:{h*2},{zp},format=yuv420p[bg];[2:v]scale=130:-1[lg];[bg][lg]overlay=W-w-40:40[vout]"
            vmap = "[vout]"
        else:
            vf = f"[0:v]scale={w*2}:{h*2},{zp},format=yuv420p[vout]"
            vmap = "[vout]"

        exec_cmd([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", vf,
            "-map", vmap, "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-shortest", "-f", "mpegts", str(clip_ts)
        ], check=True, capture_output=True)
        body_clips.append(str(clip_ts))

    body_raw = work / "body_raw.mp4"
    exec_cmd([
        "ffmpeg", "-y", "-fflags", "+genpts", "-i", "concat:" + "|".join(body_clips),
        "-c", "copy", "-movflags", "+faststart", str(body_raw)
    ], check=True, capture_output=True)

    # Mix BGM + Gong + Loudnorm onto body_raw
    body_final = work / "body_final.ts"
    if bgm and os.path.exists(bgm):
        minp = ["-i", str(body_raw), "-stream_loop", "-1", "-i", bgm]
        if gong and os.path.exists(gong):
            minp += ["-i", gong]
            af = "[0:a]highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=15:release=180,volume=1.25[v];[1:a]volume=0.07[b];[2:a]volume=0.20[g];[v][b][g]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        else:
            af = "[0:a]highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=15:release=180,volume=1.25[v];[1:a]volume=0.07[b];[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        exec_cmd([
            "ffmpeg", "-y", *minp, "-filter_complex", af,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-shortest", "-f", "mpegts", str(body_final)
        ], check=True, capture_output=True)
        ts_parts.append(str(body_final))
    else:
        ts_parts.extend(body_clips)

    if outro and os.path.exists(outro):
        op = work / "99_outro.ts"
        exec_cmd([
            "ffmpeg", "-y", "-i", outro,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-f", "mpegts", str(op)
        ], check=True, capture_output=True)
        ts_parts.append(str(op))

    exec_cmd([
        "ffmpeg", "-y", "-fflags", "+genpts", "-i", "concat:" + "|".join(ts_parts),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-profile:v", "high", "-level", "4.1",
        "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(out_mp4)
    ], check=True, capture_output=True)

def build_smart_dual_posts_pro(ep_num: int, book_title: str, ep_title: str, full_text: str, next_ep_title: str, api_key: str):
    """Automatically generate two distinct, SEO-optimized professional posts (YouTube 16:9 & Facebook 9:16) via Gemini AI."""
    prompt = f"""Bạn là chuyên gia nội dung truyền thông & SEO cho hệ thống KONCAUHE.INFO.VN.
Hãy viết 2 bài đăng chuyên nghiệp, tách riêng hoàn toàn phong cách cho YouTube và Facebook, trả về JSON thuần gồm đúng 2 khóa: "youtube_post" và "facebook_post".

Thông tin tập:
- Số thứ tự: {ep_num:02d}
- Tác phẩm: {book_title}
- Đề mục kỳ này: {ep_title}
- Đề mục kỳ kế tiếp: {next_ep_title}
- Nội dung kỳ này (tóm lược để nắm ý chính): {full_text[:3500]}

Yêu cầu BẮT BUỘC cho CẢ HAI bài (UTF-8 sạch, không lỗi font, tối thiểu 1.250 ký tự mỗi bài, dùng "quý khán thính giả", không dùng "độc giả"):
1. youtube_post (cho YouTube 16:9 & Shorts):
   - Dòng 1 là tiêu đề có emoji + số thứ tự "{ep_num:02d}." + chuẩn SEO YouTube.
   - Đoạn giới thiệu giàu cảm xúc chứa từ khóa SEO trong 160 ký tự đầu + 3 gạch đầu dòng điểm nhấn nội dung kỳ này.
   - Mục giới thiệu hấp dẫn kỳ kế tiếp ({next_ep_title}).
   - Mục mời gọi hành động (Like, bình luận, chia sẻ, Đăng ký + bật chuông).
   - Mục các kênh chính thức: Website https://koncauhe.info.vn, YouTube @koncauhechannel, Fanpage Kon Cau He & DÀ DỜNG.
   - Câu kết cố định nguyên văn: "{FIXED_CLOSING}"
   - Cuối bài có 15 hashtag SEO YouTube song ngữ Việt-Anh chuyên nghiệp.
2. facebook_post (cho Fanpage Kon Cau He & DÀ DỜNG 9:16):
   - Dòng 1 là 4 hashtag mở đầu viral (#KonCauHe ...).
   - Dòng 2 là tiêu đề có emoji + số thứ tự "{ep_num:02d}.".
   - Mở đầu bằng 1 câu hook chạm cảm xúc, tiếp theo là tóm tắt lôi cuốn dễ đọc trên điện thoại.
   - Giới thiệu hấp dẫn kỳ kế tiếp ({next_ep_title}).
   - Câu hỏi thảo luận khơi gợi bình luận + CTA Facebook (thả tim, chia sẻ, Theo dõi trang).
   - Kênh chính thức + câu kết cố định nguyên văn: "{FIXED_CLOSING}"
   - Cuối bài có 12-15 hashtag viral Facebook/Reels riêng biệt.
"""
    yt_post, fb_post = "", ""
    if api_key:
        for m in GEMINI_TEXT_MODELS:
            try:
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
                }
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=35) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                raw = d["candidates"][0]["content"]["parts"][0]["text"]
                obj = json.loads(raw)
                yt_post = str(obj.get("youtube_post") or "").strip()
                fb_post = str(obj.get("facebook_post") or "").strip()
                if len(yt_post) >= 900 and len(fb_post) >= 900:
                    break
            except Exception:
                continue

    if FIXED_CLOSING not in yt_post and yt_post:
        yt_post += "\n\n" + FIXED_CLOSING
    if FIXED_CLOSING not in fb_post and fb_post:
        fb_post += "\n\n" + FIXED_CLOSING
    return yt_post, fb_post


# === KCH_FB_TITLE_LINE1_LOCK ===
def _kch_ensure_title_line1(post_text: str, ep_num: int, book_title: str, ep_title: str, is_fb: bool = False) -> str:
    txt = str(post_text or "").strip()
    lines = [ln.rstrip() for ln in txt.splitlines()]
    first = ""
    for ln in lines:
        if ln.strip():
            first = ln.strip()
            break
    if not first or first.startswith("#"):
        icon = "🌿" if is_fb else "📌"
        hdr = f"{icon} {ep_num:02d}. {ep_title} — {book_title} | KONCAUHE"
        return hdr + "\n\n" + txt
    return txt

_orig_build_dual_pro = build_smart_dual_posts_pro
def build_smart_dual_posts_pro(ep_num: int, book_title: str, ep_title: str, full_text: str, next_ep_title: str, api_key: str):
    res = _orig_build_dual_pro(ep_num, book_title, ep_title, full_text, next_ep_title, api_key)
    if isinstance(res, dict):
        if "yt_post" in res:
            res["yt_post"] = _kch_ensure_title_line1(res["yt_post"], ep_num, book_title, ep_title, is_fb=False)
        if "fb_post" in res:
            res["fb_post"] = _kch_ensure_title_line1(res["fb_post"], ep_num, book_title, ep_title, is_fb=True)
    elif isinstance(res, (tuple, list)) and len(res) >= 2:
        yt_p = _kch_ensure_title_line1(res[0], ep_num, book_title, ep_title, is_fb=False)
        fb_p = _kch_ensure_title_line1(res[1], ep_num, book_title, ep_title, is_fb=True)
        return (yt_p, fb_p)
    return res


# === KCH_IMG_SMART_RETRY_V1 ===
_orig_gen_img_pro = generate_scene_image_pro

def _smart_crop_image(src_png, dst_png, target_aspect="9:16"):
    from PIL import Image
    im = Image.open(src_png).convert("RGB")
    w, h = im.size
    if target_aspect == "9:16":
        tw, th = 1080, 1920
    else:
        tw, th = 1920, 1080
    target_ratio = tw / float(th)
    cur_ratio = w / float(h)
    if cur_ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = max(0, (w - new_w) // 2)
        im = im.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = max(0, (h - new_h) // 2)
        im = im.crop((0, top, w, top + new_h))
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    im.save(dst_png, format="PNG")
    return True

def generate_scene_image_pro(prompt, out_png, api_key, aspect="16:9", seed=101):
    import time as _t, urllib.parse as _up, urllib.request as _ur
    from pathlib import Path as _P
    out_p = _P(out_png)
    # Try original (Gemini + Pollinations) with up to 3 polite retries
    for attempt in range(3):
        if attempt > 0:
            _t.sleep(3.5 * attempt)
        try:
            ok = _orig_gen_img_pro(prompt, out_p, api_key, aspect=aspect, seed=seed + attempt * 7)
            if ok and out_p.exists() and out_p.stat().st_size > 15000:
                return True
        except Exception:
            pass
    # Extra Pollinations fallback with model rotation (flux -> flux-realism -> turbo)
    w, h = (1280, 720) if aspect == "16:9" else (720, 1280)
    enc = _up.quote(str(prompt)[:420])
    for m_idx, model in enumerate(["flux", "flux-realism", "turbo"]):
        url = f"https://image.pollinations.ai/prompt/{enc}?width={w}&height={h}&seed={seed + 99 + m_idx}&model={model}&nologo=true"
        try:
            _t.sleep(2.5)
            req = _ur.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; KonCauHeBot/1.0)"})
            with _ur.urlopen(req, timeout=45) as resp:
                data = resp.read()
            if data and len(data) > 15000:
                out_p.write_bytes(data)
                return True
        except Exception:
            continue
    return False

# === KCH_PRO_ENGINE_V3_4FIXES ===
def _kch_v3_resolve_logo(logo_arg: str = "") -> str:
    if logo_arg and os.path.exists(logo_arg) and os.path.getsize(logo_arg) > 5000:
        return logo_arg
    candidates = [
        "assets/logo_koncauhe_info_vn.png",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "logo_koncauhe_info_vn.png"),
        "logo_koncauhe_info_vn.png",
        "logo.png",
    ]
    for c in candidates:
        if os.path.exists(c) and os.path.getsize(c) > 5000:
            return c
    return ""

def _kch_v3_enrich_highlands_prompt(prompt: str) -> str:
    p = str(prompt or "").strip()
    low = p.lower()
    anchor = (
        "Authentic Southern Central Highlands of Vietnam (Tay Nguyen, Lam Dong plateau), "
        "red basalt hills, misty tropical pine forests and deep jungle valleys, "
        "traditional K'Ho and Ma wooden stilt longhouses with thatched roofs, "
        "indigenous Vietnamese highland people with warm tan skin wearing traditional black-red-white brocade (tho cam), "
        "warm cinematic oil painting style, zero text, zero watermark, no snow, no European mountains, no Western castles."
    )
    if "tay nguyen" not in low and "central highlands" not in low and "lam dong" not in low:
        return f"{p}. Setting: {anchor}"
    if "no snow" not in low:
        return f"{p}. {anchor}"
    return p

_kch_v3_prev_gen_img = generate_scene_image_pro
def generate_scene_image_pro(prompt, out_png, api_key, aspect="16:9", seed=101):
    enriched = _kch_v3_enrich_highlands_prompt(prompt)
    return _kch_v3_prev_gen_img(enriched, out_png, api_key, aspect=aspect, seed=seed)

def build_scene_video_pro(scene_items, out_mp4, size, intro="", outro="", bgm="", logo="", gong=""):
    """V3 Broadcast Engine: bottom-right circular logo, smooth fades, lossless PCM intermediate (zero hiss), single AAC encode."""
    from pathlib import Path as _P
    from subprocess import run as _exec_ff
    out_mp4 = _P(out_mp4)
    w, h = map(int, size.split("x"))
    work = out_mp4.parent / f"work_v3_{out_mp4.stem}"
    work.mkdir(parents=True, exist_ok=True)
    logo_path = _kch_v3_resolve_logo(logo)
    lg_size = 124 if w >= h else 112
    lg_x = f"W-w-36" if w >= h else f"W-w-28"
    lg_y = f"H-h-36" if w >= h else f"H-h-32"

    body_mkvs = []
    valid_imgs = [_P(it["image"]) if isinstance(it, dict) else _P(it[0]) for it in scene_items]
    valid_imgs = [p for p in valid_imgs if p.exists() and p.stat().st_size >= 1000]
    for idx, item in enumerate(scene_items):
        img_p = _P(item["image"]) if isinstance(item, dict) else _P(item[0])
        if (not img_p.exists() or img_p.stat().st_size < 1000) and valid_imgs:
            img_p = valid_imgs[min(idx, len(valid_imgs) - 1)]
        aud_p = _P(item["audio"]) if isinstance(item, dict) else _P(item[1])
        dur = max(1.8, _probe_duration(aud_p) + 0.45)
        frames = max(30, int(dur * 30))
        # Ken Burns muot, khong rung
        if idx % 2 == 0:
            zp = f"zoompan=z='min(zoom+0.00045,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"
        else:
            zp = f"zoompan=z='if(lte(zoom,1.0),1.10,max(1.0,zoom-0.00045))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps=30"

        fade_out_v = max(0.2, dur - 0.55)
        fade_out_a = max(0.1, dur - 0.18)
        inputs = ["-i", str(img_p), "-i", str(aud_p)]

        if logo_path:
            inputs += ["-i", logo_path]
            vf = (
                f"[0:v]scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=increase,crop={int(w*1.12)}:{int(h*1.12)},{zp},"
                f"fade=t=in:st=0:d=0.55,fade=t=out:st={fade_out_v:.3f}:d=0.55,format=yuv420p[bg];"
                f"[2:v]scale={lg_size}:-1,format=rgba[lg];"
                f"[bg][lg]overlay={lg_x}:{lg_y}:format=auto,format=yuv420p[vout]"
            )
        else:
            vf = (
                f"[0:v]scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=increase,crop={int(w*1.12)}:{int(h*1.12)},{zp},"
                f"fade=t=in:st=0:d=0.55,fade=t=out:st={fade_out_v:.3f}:d=0.55,format=yuv420p[vout]"
            )

        # Loc nhieu triet de tren tung clip + giu PCM lossless 48kHz Stereo (chong xi xot)
        af = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"highpass=f=85,lowpass=f=11000,afftdn=nf=-25,"
            f"apad=pad_dur=0.45,atrim=0:{dur:.3f},"
            f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_out_a:.3f}:d=0.18[aout]"
        )

        clip_mkv = work / f"scene_{idx:03d}.mkv"
        _exec_ff([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", f"{vf};{af}",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
          "-t", f"{dur:.3f}",   str(clip_mkv)
        ], check=True, capture_output=True)
        body_mkvs.append(clip_mkv)
        print(f"[FFMPEG V3] {size} Scene {idx+1}/{len(scene_items)} OK ({dur:.1f}s)", flush=True)
        
    # Ghep than bai bang concat demuxer (0 giat, 0 tieng tach ranh gioi)
    body_list = work / "body_list.txt"
    body_list.write_text("\n".join(f"file '{p.resolve()}'" for p in body_mkvs) + "\n", encoding="utf-8")
    body_raw = work / "body_raw.mkv"
    _exec_ff(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(body_list), "-c", "copy", str(body_raw)], check=True, capture_output=True)

    # Tron BGM em (-26dB, lowpass 3200Hz) + Gong 3s + Loudnorm chuan phat song (PCM lossless)
    body_mixed = work / "body_mixed.mkv"
    if bgm and os.path.exists(bgm):
        minp = ["-i", str(body_raw), "-stream_loop", "-1", "-i", bgm]
        if gong and os.path.exists(gong):
            minp += ["-i", gong]
            af_mix = (
                "[0:a]aresample=48000,aformat=channel_layouts=stereo[v];"
                "[1:a]aresample=48000,aformat=channel_layouts=stereo,lowpass=f=3200,volume=0.055[b];"
                "[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.22[g];"
                "[v][b][g]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.92[aout]"
            )
        else:
            af_mix = (
                "[0:a]aresample=48000,aformat=channel_layouts=stereo[v];"
                "[1:a]aresample=48000,aformat=channel_layouts=stereo,lowpass=f=3200,volume=0.055[b];"
                "[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.92[aout]"
            )
        _exec_ff([
            "ffmpeg", "-y", *minp, "-filter_complex", af_mix,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            str(body_mixed)
        ], check=True, capture_output=True)
    else:
        body_mixed = body_raw

    # Chuan hoa Intro & Outro chung sang MKV + PCM 48kHz roi ghep 1 lan duy nhat ra MP4 AAC 256k
    final_parts = []
    if intro and os.path.exists(intro):
        ip = work / "intro_norm.mkv"
        _exec_ff([
            "ffmpeg", "-y", "-i", intro,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-af", "aresample=48000,aformat=channel_layouts=stereo",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            str(ip)
        ], check=True, capture_output=True)
        final_parts.append(ip)

    final_parts.append(body_mixed)

    if outro and os.path.exists(outro):
        op = work / "outro_norm.mkv"
        _exec_ff([
            "ffmpeg", "-y", "-i", outro,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
            "-af", "aresample=48000,aformat=channel_layouts=stereo",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            str(op)
        ], check=True, capture_output=True)
        final_parts.append(op)

    flist = work / "final_list.txt"
    flist.write_text("\n".join(f"file '{p.resolve()}'" for p in final_parts) + "\n", encoding="utf-8")
    _exec_ff([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(flist),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(out_mp4)
    ], check=True, capture_output=True)

_kch_v3_prev_posts = build_smart_dual_posts_pro
def build_smart_dual_posts_pro(ep_num, book_title, ep_title, full_text, next_ep_title, api_key):
    res = _kch_v3_prev_posts(ep_num, book_title, ep_title, full_text, next_ep_title, api_key)
    if isinstance(res, dict):
        for k in ("yt_post", "youtube_post"):
            if k in res and res[k]:
                lns = str(res[k]).splitlines()
                if lns and len(lns[0]) > 95:
                    t = lns[0][:95].rsplit(" ", 1)[0].rstrip(" -|—:")
                    lns[0] = t
                    res[k] = "\n".join(lns)
    return res
# === KCH_PRO_ENGINE_V32_TTS_BACKOFF ===
_kch_v32_prev_tts = generate_tts_orus_pro
def generate_tts_orus_pro(text, out_wav, api_key, voice_name="Orus"):
    import time as _t32
    from pathlib import Path as _P32
    out_p = _P32(out_wav)
    for wait_s in (0, 15, 35, 65, 95):
        if wait_s > 0:
            print(f"[PRO TTS V3.2] RPM backoff {wait_s}s before retry...", flush=True)
            _t32.sleep(wait_s)
        try:
            ok = _kch_v32_prev_tts(text, out_p, api_key, voice_name=voice_name)
            if ok and out_p.exists() and out_p.stat().st_size > 4000:
                _t32.sleep(3.0)
                return True
        except Exception as _e:
            print(f"[PRO TTS V3.2] retryable err: {_e}", flush=True)
    return False
# === KCH_PRO_ENGINE_V4_PERMANENT_TTS ===
GEMINI_TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-2.5-pro-preview-tts",
]
def generate_tts_orus_pro(text, out_wav, api_key, voice_name="Orus"):
    """V4 Permanent TTS: verified 2.5 TTS models, 520-char safe chunks, 90s timeout, fail-fast HTTP_429 -> edge-tts."""
    if globals().get("_GEMINI_TTS_DISABLED_FOR_RUN", False):
        print("[PRO TTS V4] Gemini TTS disabled for this run (HTTP_429), falling back immediately to edge-tts", flush=True)
        return False
    import time as _t4, json as _j4, base64 as _b4, urllib.request as _ur4, urllib.error as _ue4
    from pathlib import Path as _P4

    out_p = _P4(out_wav)
    chunks = split_text_no_truncation(text, max_chars=520)
    if not chunks:
        return False

    keys = [k.strip() for k in [api_key, os.environ.get("GEMINI_API_KEY_2", ""), os.environ.get("GEMINI_API_KEY_3", "")] if k and k.strip()]
    pcm_all = bytearray()

    for idx, ch in enumerate(chunks):
        ok = False
        last_err = ""
        for round_idx, wait_s in enumerate((0, 2)):
            if wait_s > 0:
                print(f"[PRO TTS V4] Chunk {idx+1}/{len(chunks)} backoff {wait_s}s (last={last_err})", flush=True)
                _t4.sleep(wait_s)
            for m in GEMINI_TTS_MODELS:
                for k in keys:
                    prompt_txt = ch if round_idx % 2 == 0 else f"Đọc đúng nguyên văn đoạn sau, không thêm bớt:\n{ch}"
                    payload = {
                        "contents": [{"parts": [{"text": prompt_txt}]}],
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
                        },
                    }
                    try:
                        req = _ur4.Request(
                            f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={k}",
                            data=_j4.dumps(payload).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                        )
                        with _ur4.urlopen(req, timeout=90) as resp:
                            d = _j4.loads(resp.read().decode("utf-8"))
                        parts = d.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        raw = b""
                        for pt in parts:
                            b64 = pt.get("inlineData", {}).get("data", "")
                            if b64:
                                raw = _b4.b64decode(b64)
                                break
                        if len(raw) > 1500:
                            pcm_all.extend(raw)
                            ok = True
                            break
                        last_err = f"{m}:empty_audio"
                    except _ue4.HTTPError as e:
                        last_err = f"{m}:HTTP_{e.code}"
                        if e.code == 429:
                            if m == "gemini-2.5-pro-preview-tts":
                                _t4.sleep(2)
                                globals()["_GEMINI_TTS_DISABLED_FOR_RUN"] = True
                                print(f"[PRO TTS V4 ERR] Chunk {idx+1}/{len(chunks)} {last_err} -> disabling Gemini TTS for this run, falling back immediately to edge-tts", flush=True)
                                return False
                            _t4.sleep(2)
                    except Exception as e:
                        last_err = f"{m}:{str(e)[:60]}"
                        _t4.sleep(2)
                if ok:
                    break
            if ok:
                break
        if not ok:
            print(f"[PRO TTS V4 ERR] Chunk {idx+1}/{len(chunks)} failed after all retries (last={last_err})", flush=True)
            return False
        _t4.sleep(2.5)

    _pcm_to_wav(bytes(pcm_all), out_p, rate=24000)
    return out_p.exists() and out_p.stat().st_size > 4000
# === KCH_PRO_ENGINE_V5_PREBUILT_AUDIO_LOCK ===
PREBUILT_AUDIO_ID_FIELDS = (
    "audio_drive_id",
    "voice_audio_drive_id",
    "prebuilt_audio_drive_id",
    "tts_audio_drive_id",
)
STRICT_GEMINI_AUDIO_ERROR = (
    "STRICT_GEMINI_AUDIO_REQUIRED: Missing prebuilt audio from Drive; "
    "GitHub TTS/edge-tts is disabled."
)
_kch_v4_prev_tts = generate_tts_orus_pro


def _is_strict_gemini_audio(package=None, scene=None) -> bool:
    for src in (scene, package):
        if isinstance(src, dict):
            if src.get("strict_gemini_prebuilt_audio") is True:
                return True
            if "allow_github_tts_gen" in src and src.get("allow_github_tts_gen") is False:
                return True
    return False


def _extract_prebuilt_audio_drive_id(item=None) -> str:
    if not isinstance(item, dict):
        return ""
    for field in PREBUILT_AUDIO_ID_FIELDS:
        val = str(item.get(field) or "").strip()
        if val:
            return val
    return ""


def _normalize_audio_to_48k_stereo(src_path: Path, out_wav: Path) -> bool:
    import shutil as _sh5
    if not src_path.exists() or src_path.stat().st_size < 1000:
        return False
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(src_path),
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    res = exec_cmd(cmd, capture_output=True)
    if res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000:
        return True
    if src_path.suffix.lower() == ".wav" and src_path.resolve() != out_wav.resolve():
        _sh5.copyfile(str(src_path), str(out_wav))
        return out_wav.exists() and out_wav.stat().st_size > 1000
    return False


def _download_prebuilt_audio_from_drive(file_id: str, dest_path: Path, drive_downloader=None) -> bool:
    fid = str(file_id or "").strip()
    if not fid:
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if callable(drive_downloader):
        ok = drive_downloader(fid, str(dest_path))
        if ok is not False and dest_path.exists() and dest_path.stat().st_size > 1000:
            return True
    for mod_name in ("koncauhe_doc_hub_ocr", "scripts.koncauhe_doc_hub_ocr"):
        try:
            import importlib as _il5
            _mod = _il5.import_module(mod_name)
            _dl_fn = getattr(_mod, "download_drive_file", None)
            if callable(_dl_fn):
                _dl_fn(fid, str(dest_path))
                if dest_path.exists() and dest_path.stat().st_size > 1000:
                    return True
        except Exception as _e5:
            print(f"[PREBUILT AUDIO V5 WARN] {mod_name}.download_drive_file({fid}): {_e5}", flush=True)
    return False


def resolve_prebuilt_scene_audio(item, out_wav, package=None, prebuilt_dir=None, drive_downloader=None) -> bool:
    from pathlib import Path as _P5
    out_p = _P5(out_wav)
    if not isinstance(item, dict):
        return False
    fid = _extract_prebuilt_audio_drive_id(item)
    audio_filename = str(item.get("audio_filename") or "").strip()
    local_candidates = []
    if prebuilt_dir and audio_filename:
        local_candidates.append(_P5(prebuilt_dir) / audio_filename)
    if isinstance(package, dict) and package.get("prebuilt_assets_folder_id") and audio_filename:
        local_candidates.append(_P5(str(package.get("prebuilt_assets_folder_id"))) / audio_filename)
        if prebuilt_dir:
            local_candidates.append(_P5(prebuilt_dir) / str(package.get("prebuilt_assets_folder_id")) / audio_filename)
    for cand in local_candidates:
        if cand.exists() and cand.is_file() and cand.suffix.lower() in (".wav", ".mp3", ".m4a"):
            if _normalize_audio_to_48k_stereo(cand, out_p):
                print(f"[PREBUILT AUDIO V5] Using local prebuilt audio: {cand}", flush=True)
                return True
    if fid:
        ext = _P5(audio_filename).suffix.lower() if audio_filename else ".wav"
        if ext not in (".wav", ".mp3", ".m4a"):
            ext = ".wav"
        raw_p = out_p.with_suffix(f".raw{ext}")
        if _download_prebuilt_audio_from_drive(fid, raw_p, drive_downloader=drive_downloader):
            if _normalize_audio_to_48k_stereo(raw_p, out_p):
                try:
                    raw_p.unlink(missing_ok=True)
                except Exception:
                    pass
                print(f"[PREBUILT AUDIO V5] Using Drive prebuilt audio ({fid}) -> {out_p}", flush=True)
                return True
    return False


def generate_tts_orus_pro(text, out_wav, api_key, voice_name="Orus", scene=None, package=None, prebuilt_dir=None, drive_downloader=None):
    """V5 Prebuilt Audio Lock: prefer Gemini prebuilt Drive/local audio, block edge-tts/GitHub TTS when locked."""
    from pathlib import Path as _P5
    out_p = _P5(out_wav)
    if resolve_prebuilt_scene_audio(scene, out_p, package=package, prebuilt_dir=prebuilt_dir, drive_downloader=drive_downloader):
        return True
    if _is_strict_gemini_audio(package=package, scene=scene):
        raise RuntimeError(STRICT_GEMINI_AUDIO_ERROR)
    return _kch_v4_prev_tts(text, out_p, api_key, voice_name=voice_name)
    
