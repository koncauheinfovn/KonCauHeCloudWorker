#!/usr/bin/env python3
import hashlib, json, pathlib, subprocess, sys

def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_asset_manifest(manifest_path: pathlib.Path) -> list[str]:
    errs = []
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in data.get("assets", []):
        p = pathlib.Path(item.get("path", ""))
        if not p.exists() or p.stat().st_size == 0:
            errs.append(f"Missing or empty asset: {p}")
            continue
        expected = item.get("sha256", "").strip().lower()
        if expected and sha256_file(p) != expected:
            errs.append(f"SHA-256 mismatch: {p}")
    return errs

def probe_video(video_path: pathlib.Path, expected_ratio: str = "") -> list[str]:
    errs = []
    if not video_path.exists() or video_path.stat().st_size == 0:
        return [f"Missing or empty video: {video_path}"]
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video_path)]
    out = subprocess.check_output(cmd, text=True)
    info = json.loads(out)
    streams = info.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not v_streams:
        errs.append("No video stream found")
    if not a_streams:
        errs.append("No audio stream found")
    if v_streams and expected_ratio in ("16:9", "9:16"):
        w, h = int(v_streams[0].get("width", 0)), int(v_streams[0].get("height", 0))
        if expected_ratio == "16:9" and not (w > h):
            errs.append(f"Invalid 16:9 dimensions: {w}x{h}")
        if expected_ratio == "9:16" and not (h > w):
            errs.append(f"Invalid 9:16 dimensions: {w}x{h}")
    return errs

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: koncauhe_quality_gate.py [assets <manifest.json> | video <file.mp4> [16:9|9:16]]")
        sys.exit(0)
    mode, target = sys.argv[1], pathlib.Path(sys.argv[2])
    errors = verify_asset_manifest(target) if mode == "assets" else probe_video(target, sys.argv[3] if len(sys.argv) > 3 else "")
    if errors:
        for e in errors:
            print("[QA FAIL]", e)
        sys.exit(1)
    print(f"[QA PASS] {mode}: {target}")
