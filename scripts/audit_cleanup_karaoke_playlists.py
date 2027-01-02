#!/usr/bin/env python3
"""KONCAUHE YouTube Dual-Channel Old Karaoke Playlist Audit & Exact-ID Cleanup."""
import base64
import gzip
import json
import os
import sys

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


def load_token_json(env_raw: str, env_b64: str) -> dict | None:
    raw = os.environ.get(env_raw, "").strip()
    if not raw:
        b64_val = os.environ.get(env_b64, "").strip()
        if b64_val:
            try:
                raw_bytes = base64.b64decode(b64_val)
                try:
                    raw = gzip.decompress(raw_bytes).decode("utf-8")
                except Exception:
                    raw = raw_bytes.decode("utf-8")
            except Exception:
                raw = ""
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def build_yt(token_info: dict):
    creds = Credentials.from_authorized_user_info(token_info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def clean_channel(label: str, token_info: dict | None) -> dict:
    if not token_info:
        return {"channel": label, "status": "NO_TOKEN_IN_ENV"}
    yt = build_yt(token_info)
    ch_resp = yt.channels().list(part="snippet", mine=True).execute()
    ch_items = ch_resp.get("items") or []
    ch_title = ch_items[0]["snippet"]["title"] if ch_items else label
    ch_id = ch_items[0]["id"] if ch_items else ""

    playlists = []
    page_token = None
    while True:
        resp = yt.playlists().list(
            part="snippet,contentDetails",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        playlists.extend(resp.get("items") or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    report = {
        "channel": label,
        "channel_title": ch_title,
        "channel_id": ch_id,
        "total_playlists": len(playlists),
        "karaoke_playlists_found": [],
        "deleted_videos": [],
        "deleted_playlists": [],
        "errors": [],
    }

    for pl in playlists:
        pl_id = pl["id"]
        pl_title = pl.get("snippet", {}).get("title", "")
        pl_pub = pl.get("snippet", {}).get("publishedAt", "")
        if "karaoke" not in pl_title.lower():
            continue
        item_count = pl.get("contentDetails", {}).get("itemCount", 0)
        pl_entry = {
            "playlist_id": pl_id,
            "title": pl_title,
            "publishedAt": pl_pub,
            "itemCount": item_count,
            "videos": [],
        }

        # List videos inside this Karaoke playlist
        v_token = None
        while True:
            v_resp = yt.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=pl_id,
                maxResults=50,
                pageToken=v_token,
            ).execute()
            for it in v_resp.get("items") or []:
                vid = it.get("contentDetails", {}).get("videoId", "")
                vtitle = it.get("snippet", {}).get("title", "")
                vpub = it.get("contentDetails", {}).get("videoPublishedAt") or it.get("snippet", {}).get("publishedAt", "")
                pl_entry["videos"].append({"video_id": vid, "title": vtitle, "publishedAt": vpub})
                # Delete strictly pre-2027-01-02 old Karaoke videos
                if vid and (not vpub or vpub < "2027-01-02T00:00:00Z"):
                    try:
                        yt.videos().delete(id=vid).execute()
                        report["deleted_videos"].append({"video_id": vid, "title": vtitle})
                    except Exception as exc:
                        report["errors"].append(f"video_delete({vid}): {exc}")
            v_token = v_resp.get("nextPageToken")
            if not v_token:
                break

        report["karaoke_playlists_found"].append(pl_entry)

        # Delete strictly pre-2027-01-02 old Karaoke playlist
        if not pl_pub or pl_pub < "2027-01-02T00:00:00Z":
            try:
                yt.playlists().delete(id=pl_id).execute()
                report["deleted_playlists"].append({"playlist_id": pl_id, "title": pl_title})
            except Exception as exc:
                report["errors"].append(f"playlist_delete({pl_id}): {exc}")

    return report


def main():
    tok1 = load_token_json("YOUTUBE_TOKEN_JSON", "KCH_TOKEN_YT_B64")
    tok2 = load_token_json("YOUTUBE_TOKEN_2_JSON", "KCH_TOKEN_YT_PL_B64")
    if not tok1 and not tok2:
        print(json.dumps({"status": "NO_YOUTUBE_TOKENS_IN_BRIDGE_ENV"}, ensure_ascii=False))
        return 0
    res = {
        "status": "COMPLETED",
        "channel_1": clean_channel("youtube_ch1_truyen_co", tok1),
        "channel_2": clean_channel("youtube_ch2_giua_dai_ngan", tok2),
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
