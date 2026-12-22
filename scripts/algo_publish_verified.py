#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

ROOT = Path("/home/its/KonCauHeAuto")
REPO = "koncauheinfovn/KonCauHeAuto"

def verify_rules() -> list[str]:
    errs = []
    # 1. Check author intro gate in config
    cfg_p = ROOT / "KONCAUHE_CONTROL_CONFIG.json"
    if cfg_p.exists():
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        ab = cfg.get("active_book") or {}
        if ab.get("include_author_intro") is True:
            print("INFO: include_author_intro=True (user ticked)")
        else:
            print("CHECK_OK: include_author_intro=False (author name blocked)")
    else:
        errs.append("Missing KONCAUHE_CONTROL_CONFIG.json")

    # 2. Check github_drive_to_social.py invariants
    gs = ROOT / "github_drive_to_social.py"
    if not gs.exists():
        errs.append("Missing github_drive_to_social.py")
    else:
        txt = gs.read_text(encoding="utf-8")
        checks = {
            "cross_aspect_post_match": "_clean_base" in txt and "16x9|9x16" in txt,
            "clean_title_prefix": "TITLE|TIÊU" in txt,
            "shorts_emoji_prefix": "🎧🔥" in txt,
            "format_based_render_now_playlist": "Phim Tài Liệu" in txt and "Chuyên Đề Nghiên Cứu" in txt,
            "dual_youtube_channel": "Giữa Đại Ngàn" in txt,
        }
        for k, ok in checks.items():
            print(f"CHECK_{'OK' if ok else 'FAIL'}: {k}")
            if not ok:
                errs.append(f"Rule check failed: {k}")

    # 3. Check koncauhe_cloud_render.py author gate
    cr = ROOT / "scripts/koncauhe_cloud_render.py"
    if cr.exists():
        ctxt = cr.read_text(encoding="utf-8")
        ok = 'ab.get("include_author_intro") is True' in ctxt
        print(f"CHECK_{'OK' if ok else 'FAIL'}: cloud_render_author_gate")
        if not ok:
            errs.append("Missing author gate in scripts/koncauhe_cloud_render.py")
    return errs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispatch", action="store_true", help="Trigger koncauhe-15m-sync.yml after verification")
    args = ap.parse_args()

    errs = verify_rules()
    if errs:
        print("PUBLISH_VERIFY_FAILED:", errs)
        sys.exit(1)
    print("ALL_PUBLISH_RULES_VERIFIED_OK")

    if args.dispatch:
        r = subprocess.run(
            ["gh", "workflow", "run", "koncauhe-15m-sync.yml", "--repo", REPO, "--ref", "main"],
            text=True, capture_output=True,
        )
        print(f"DISPATCH_SYNC_RC={r.returncode} {r.stdout.strip()} {r.stderr.strip()}")
        if r.returncode != 0:
            sys.exit(r.returncode)

if __name__ == "__main__":
    main()
