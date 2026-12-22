import os
#!/usr/bin/env python3
import io, json, os, subprocess, tempfile
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
import media_fx_selector as mfx

KW_FOLDER = "1d9JnfExC9hc0S9PTzzkVjdQKF5qcUZfw"
VIDEO_FOLDERS = [
    ("16:9", "1OFCV9HhT0osJFJ7Ea68oZcPwC2oyF6AB"),
    ("9:16", "1ekmPG73rJq3xhx0zjEm29v8wsZnnW2fD"),
]

def get_drive():
    raw = os.environ.get("GOOGLE_DRIVE_TOKEN_JSON")
    if raw:
        creds = Credentials.from_authorized_user_info(json.loads(raw))
    else:
        _tok_cands = [
            os.environ.get("KCH_TOKEN_DRIVE_SHEETS", ""),
            os.path.join(os.getcwd(), "token_drive_sheets.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_drive_sheets.json"),
            "/home/its/KonCauHeAuto/token_drive_sheets.json",
        ]
        _tok = next((p for p in _tok_cands if p and os.path.exists(p)), "")
        if not _tok:
            print("[ENHANCE_FX] token_drive_sheets.json not found -> skip cleanly.")
            return
        creds = Credentials.from_authorized_user_file(_tok)
    return build("drive", "v3", credentials=creds)

def load_drive_profile(service):
    q = f"name='MEDIA_FX_PROFILE.json' and '{KW_FOLDER}' in parents and trashed=false"
    files = service.files().list(q=q, fields="files(id,name)").execute().get("files", [])
    if not files:
        return mfx.load_profile()
    buf = io.BytesIO()
    dl = MediaIoBaseDownload(buf, service.files().get_media(fileId=files[0]["id"]))
    done = False
    while not done:
        _, done = dl.next_chunk()
    return json.loads(buf.getvalue().decode("utf-8"))

def main():
    try:
        service = get_drive()
        prof = load_drive_profile(service)
        engine = prof.get("engine", "remotion_combo")
        print(f"[ENHANCE_FX] engine={engine}, mode={prof.get('mode')}")
        if engine == "gemini" and "gemini_ffmpeg_audio_clean" not in prof.get("gemini_options", []):
            print("[ENHANCE_FX] Gemini native mode without FFmpeg audio clean -> skip.")
            return
        for ratio, folder_id in VIDEO_FOLDERS:
            q = f"'{folder_id}' in parents and mimeType='video/mp4' and trashed=false"
            vids = service.files().list(q=q, fields="files(id,name,description)", pageSize=10).execute().get("files", [])
            for f in vids:
                desc = f.get("description") or ""
                if "[FX_OK]" in desc:
                    continue
                resolved = mfx.select_media_fx(title=f["name"], ratio=ratio, profile=prof)
                with tempfile.TemporaryDirectory() as td:
                    src, dst = Path(td) / "in.mp4", Path(td) / "out.mp4"
                    with open(src, "wb") as fp:
                        dl = MediaIoBaseDownload(fp, service.files().get_media(fileId=f["id"]))
                        done = False
                        while not done:
                            _, done = dl.next_chunk()
                    if engine == "gemini":
                        af = mfx.AUDIO_MODES["autoduck_gong"]["af"]
                        cmd = ["ffmpeg", "-y", "-i", str(src), "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)]
                    else:
                        vf, crf, preset = resolved["ffmpeg"]["vf"], str(resolved["ffmpeg"]["crf"]), resolved["ffmpeg"]["preset"]
                        af, ab = resolved["audio"]["af"], resolved["audio"]["bitrate"]
                        cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-crf", crf, "-preset", preset, "-af", af, "-c:a", "aac", "-b:a", ab, "-movflags", "+faststart", str(dst)]
                    cp = subprocess.run(cmd, capture_output=True, text=True)
                    if cp.returncode == 0 and dst.exists() and dst.stat().st_size > 10000:
                        media = MediaFileUpload(str(dst), mimetype="video/mp4", resumable=True)
                        service.files().update(fileId=f["id"], body={"description": (desc + " [FX_OK]").strip()}, media_body=media).execute()
                        print("[ENHANCE_FX] Enhanced:", f["name"])
    except Exception as e:
        print("[ENHANCE_FX] Non-blocking warning:", e)

if __name__ == "__main__":
    main()
