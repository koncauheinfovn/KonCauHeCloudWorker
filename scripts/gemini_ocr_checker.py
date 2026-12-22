#!/usr/bin/env python3
"""KONCAUHE Gemini OCR Checker & Draft JSON Extractor."""
import os, json, urllib.request

PREFERRED_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-flash-latest",
    "gemini-pro-latest",
    "gemini-2.0-flash-001",
    "gemini-1.5-flash",
]
_CACHED_MODELS = None

def discover_live_gemini_models(api_key=None):
    global _CACHED_MODELS
    if _CACHED_MODELS is not None:
        return _CACHED_MODELS
    key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        _CACHED_MODELS = []
        return _CACHED_MODELS
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"
    live = []
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            name = (m.get("name") or "").replace("models/", "")
            if "generateContent" in methods and "gemini" in name and "tts" not in name and "embedding" not in name:
                live.append(name)
    except Exception:
        live = []
    ordered = [m for m in PREFERRED_MODELS if m in live]
    for m in live:
        if m not in ordered:
            ordered.append(m)
    _CACHED_MODELS = ordered if ordered else PREFERRED_MODELS[:4]
    return _CACHED_MODELS

def proofread_ocr_with_gemini(raw_text, api_key=None):
    if not raw_text or not raw_text.strip():
        return raw_text, {"status": "EMPTY"}
    key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        return raw_text, {"status": "NO_API_KEY"}
    models = discover_live_gemini_models(key)
    prompt = (
        "Bạn là chuyên gia hiệu đính OCR tiếng Việt và ngôn ngữ K'Ho Tây Nguyên.\n"
        "NHIỆM VỤ: Kiểm tra và sửa triệt để 100% lỗi dấu tiếng Việt, lỗi OCR "
        "('trẻ tui'->'trẻ tuổi', 'một phan không thế thiếu'->'một phần không thể thiếu', "
        "'bản cha con người'->'bản chất con người', 'một gian duy nha'->'một Yàng duy nhất').\n"
        "QUY TẮC:\n"
        "1. Giữ nguyên văn 100%, tuyệt đối không tóm tắt hay thêm lời bình.\n"
        "2. Giữ chuẩn danh xưng: K’ Kồng, Kòn Cau, kòn cau, Dăm Bò, Yàng, K'Ho, Jro, M'Nông, Emmanuel, Kitô giáo.\n"
        "3. CHỈ trả về văn bản đã sửa sạch, không markdown, không giải thích.\n\n"
        "VĂN BẢN:\n" + raw_text
    )
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0}
    }).encode("utf-8")
    last_err = None
    for model in models[:5]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            cands = data.get("candidates") or []
            if cands:
                parts = (cands[0].get("content") or {}).get("parts") or []
                fixed = "".join(p.get("text", "") for p in parts).strip()
                if fixed and len(fixed) >= max(20, int(len(raw_text) * 0.6)):
                    return fixed, {"status": "OK", "model": model, "in_len": len(raw_text), "out_len": len(fixed)}
        except Exception as e:
            last_err = f"{model}: {e}"
    return raw_text, {"status": "FALLBACK_RAW", "error": last_err}

def extract_tts_and_display_from_draft(draft_obj):
    if not isinstance(draft_obj, dict):
        return "", ""
    tts = (draft_obj.get("tts_text") or draft_obj.get("body_tts") or draft_obj.get("narration_tts") or "").strip()
    disp = (draft_obj.get("display_text") or draft_obj.get("body_text") or draft_obj.get("text") or "").strip()
    if tts or disp:
        return tts or disp, disp or tts
    stages = draft_obj.get("stages") or {}
    scenes = stages.get("stage_C_scenes") or draft_obj.get("scenes") or []
    tts_parts, disp_parts = [], []
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        t = (sc.get("tts_text") or sc.get("narration_tts") or sc.get("audio_text") or "").strip()
        d = (sc.get("display_text") or sc.get("text") or sc.get("narration_text") or "").strip()
        if t or d:
            tts_parts.append(t or d)
            disp_parts.append(d or t)
    return "\n\n".join(tts_parts).strip(), "\n\n".join(disp_parts).strip()
