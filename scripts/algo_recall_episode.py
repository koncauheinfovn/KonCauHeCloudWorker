#!/usr/bin/env python3
"""Strict recall algorithm: deletes ONLY exact Video IDs verified as published by KonCauHeAuto.
NEVER scans channel uploads by title or regex, protecting all user-uploaded videos.
"""
import argparse, json
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

ROOT = Path("/home/its/KonCauHeAuto")

def delete_exact_ids(tok_name: str, label: str, ids: list[str], dry_run: bool = False):
    if not ids:
        return
    p = ROOT / tok_name
    if not p.exists():
        print(f"{label}: SKIP (missing {tok_name})")
        return
    creds = Credentials.from_authorized_user_file(str(p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        p.write_text(creds.to_json(), encoding="utf-8")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    for vid in ids:
        vid = vid.strip()
        if not vid:
            continue
        if dry_run:
            print(f"DRY_RUN {label}: would delete {vid}")
            continue
        try:
            yt.videos().delete(id=vid).execute()
            print(f"DELETED_OK {label}: {vid}")
        except Exception as e:
            msg = str(e)
            if "videoNotFound" in msg or "404" in msg:
                print(f"ALREADY_GONE {label}: {vid}")
            else:
                print(f"DELETE_WARN {label} {vid}: {msg[:180]}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yt1-ids", default="", help="Comma-separated exact Video IDs for channel 1")
    ap.add_argument("--yt2-ids", default="", help="Comma-separated exact Video IDs for channel 2")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    yt1 = [x for x in args.yt1_ids.split(",") if x.strip()]
    yt2 = [x for x in args.yt2_ids.split(",") if x.strip()]
    if not yt1 and not yt2:
        raise SystemExit("REFUSED: No exact Video IDs provided. Title/regex channel scanning is strictly forbidden.")

    delete_exact_ids("token_youtube.json", "YOUTUBE_K1_TRUYEN_CO", yt1, args.dry_run)
    delete_exact_ids("token_youtube_2.json", "YOUTUBE_K2_GIUA_DAI_NGAN", yt2, args.dry_run)

if __name__ == "__main__":
    main()
