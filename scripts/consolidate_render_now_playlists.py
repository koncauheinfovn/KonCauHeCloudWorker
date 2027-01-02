#!/usr/bin/env python3
"""KONCAUHE YouTube Dual-Channel Render Now Playlist Consolidation -> 'Lịch sử văn hóa Kòn Cau'."""
import base64
import gzip
import io
import json
import os
import time
import unicodedata
from datetime import datetime, timezone, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

TARGET_TITLE = "Lịch sử văn hóa Kòn Cau"
TARGET_DESC = (
    "Tuyển tập chuyên đề Lịch sử, Văn hóa, Ngôn ngữ và Đời sống tinh thần Kòn Cau — Tây Nguyên "
    "do hệ thống KONCAUHE.INFO.VN biên tập và phát hành.\n\n"
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả.\n\n"
    "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc "
    "và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN.\n\n"
    "#LichSuVanHoaKonCau #KonCauHe #KonCauHeInfoVn #VanHoaKHo #TayNguyen"
)
QUEUE_FOLDER_ID = "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH"
REPORT_FILENAME = "RENDER_NOW_PLAYLIST_CONSOLIDATION_REPORT.json"

PROTECTED_KEYWORDS = (
    "dieu cha ong",
    "kien toan niem tin",
    "karaoke",
    "jongro",
    "jong ro",
    "ca tung chua",
    "hoa tau",
    "nhac cu tay nguyen",
    "khong loi",
    "truyen co k ho",
    "jonau yau",
    "yalyau",
)

MERGE_SIGNALS = (
    "koncauhe",
    "kon cau",
    "render now",
    "rn_",
    "rn ",
    "chuyen de",
    "suy niem",
    "hanh cac thanh",
    "tan van",
    "podcast",
    "binh luan",
    "van hoa",
    "lich su",
    "k iut",
    "nguoi thuong",
    "ngon ngu",
    "tieng me de",
    "dong phuc",
    "can tinh",
    "hoi nhap",
    "tin nguong",
    "chu quoc ngu",
    "ky am hoa",
    "he thong",
    "media social",
    "media-social",
    "tay nguyen",
    "k ho",
    "dournes",
    "cassaigne",
)


def norm_vi(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D").lower().strip()


def load_token_json(env_raw: str, env_b64: str):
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


def build_svc(api_name: str, version: str, token_info: dict):
    creds = Credentials.from_authorized_user_info(token_info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build(api_name, version, credentials=creds, cache_discovery=False)


def list_all_playlists(yt) -> list:
    items, token = [], None
    while True:
        res = yt.playlists().list(
            part="snippet,contentDetails,status",
            mine=True,
            maxResults=50,
            pageToken=token,
        ).execute()
        items.extend(res.get("items") or [])
        token = res.get("nextPageToken")
        if not token:
            break
    return items


def list_playlist_video_ids(yt, pl_id: str) -> list:
    vids, token = [], None
    while True:
        res = yt.playlistItems().list(
            part="snippet,contentDetails",
            playlistId=pl_id,
            maxResults=50,
            pageToken=token,
        ).execute()
        for it in res.get("items") or []:
            vid = (it.get("contentDetails") or {}).get("videoId") or (
                (it.get("snippet") or {}).get("resourceId") or {}
            ).get("videoId")
            if vid:
                vids.append(vid)
        token = res.get("nextPageToken")
        if not token:
            break
    return vids


def should_merge_playlist(title: str, desc: str) -> tuple:
    nt = norm_vi(title)
    nd = norm_vi(desc)
    target_norm = norm_vi(TARGET_TITLE)
    if nt == target_norm:
        return False, "IS_TARGET"
    for kw in PROTECTED_KEYWORDS:
        if kw in nt:
            return False, f"PROTECTED:{kw}"
    joined = f"{nt} {nd}"
    for sig in MERGE_SIGNALS:
        if sig in joined:
            return True, f"MERGE_MATCH:{sig}"
    return False, "UNRELATED_SKIPPED"


def consolidate_channel(label: str, token_info):
    if not token_info:
        return {"channel": label, "status": "NO_TOKEN_IN_ENV"}
    yt = build_svc("youtube", "v3", token_info)
    ch_resp = yt.channels().list(part="snippet", mine=True).execute()
    ch_items = ch_resp.get("items") or []
    ch_title = ch_items[0]["snippet"]["title"] if ch_items else label
    ch_id = ch_items[0]["id"] if ch_items else ""

    playlists = list_all_playlists(yt)
    target_pl = None
    for pl in playlists:
        if norm_vi(pl.get("snippet", {}).get("title", "")) == norm_vi(TARGET_TITLE):
            target_pl = pl
            break

    created_new = False
    if not target_pl:
        target_pl = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": TARGET_TITLE,
                    "description": TARGET_DESC,
                    "defaultLanguage": "vi",
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        created_new = True
        time.sleep(2.5)
    else:
        cur_t = target_pl.get("snippet", {}).get("title", "")
        if cur_t != TARGET_TITLE:
            try:
                yt.playlists().update(
                    part="snippet,status",
                    body={
                        "id": target_pl["id"],
                        "snippet": {
                            "title": TARGET_TITLE,
                            "description": target_pl.get("snippet", {}).get("description") or TARGET_DESC,
                            "defaultLanguage": "vi",
                        },
                        "status": {"privacyStatus": "public"},
                    },
                ).execute()
            except Exception:
                pass

    target_id = target_pl["id"]
    existing_target_vids = set(list_playlist_video_ids(yt, target_id))

    report = {
        "channel": label,
        "channel_title": ch_title,
        "channel_id": ch_id,
        "target_playlist_id": target_id,
        "target_playlist_title": TARGET_TITLE,
        "target_playlist_url": f"https://www.youtube.com/playlist?list={target_id}",
        "created_new_target": created_new,
        "initial_target_videos": len(existing_target_vids),
        "protected_playlists": [],
        "merged_playlists": [],
        "skipped_playlists": [],
        "videos_added_to_target": 0,
        "errors": [],
    }

    for pl in playlists:
        pl_id = pl["id"]
        if pl_id == target_id:
            continue
        pl_title = pl.get("snippet", {}).get("title", "")
        pl_desc = pl.get("snippet", {}).get("description", "")
        do_merge, reason = should_merge_playlist(pl_title, pl_desc)
        if not do_merge:
            bucket = "protected_playlists" if reason.startswith("PROTECTED") else "skipped_playlists"
            report[bucket].append({
                "id": pl_id,
                "title": pl_title,
                "itemCount": pl.get("contentDetails", {}).get("itemCount", 0),
                "reason": reason,
            })
            continue

        pl_vids = list_playlist_video_ids(yt, pl_id)
        added = []
        failed = []
        for vid in pl_vids:
            if vid in existing_target_vids:
                continue
            try:
                yt.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": target_id,
                            "resourceId": {"kind": "youtube#video", "videoId": vid},
                        }
                    },
                ).execute()
                existing_target_vids.add(vid)
                added.append(vid)
                report["videos_added_to_target"] += 1
                time.sleep(0.35)
            except Exception as e:
                err_s = str(e)
                if "videoNotFound" in err_s or "404" in err_s:
                    # Deleted/private video ghost item in old playlist; safe to ignore
                    continue
                failed.append({"video_id": vid, "error": err_s[:200]})

        deleted_old = False
        if not failed:
            try:
                yt.playlists().delete(id=pl_id).execute()
                deleted_old = True
            except Exception as e:
                report["errors"].append(f"delete_playlist {pl_id} ({pl_title}): {str(e)[:200]}")

        report["merged_playlists"].append({
            "old_id": pl_id,
            "old_title": pl_title,
            "reason": reason,
            "total_videos_in_old": len(pl_vids),
            "added_to_target": len(added),
            "failed_videos": failed,
            "deleted_old_playlist": deleted_old,
        })

    report["final_target_videos"] = len(existing_target_vids)
    return report


def upload_report_to_drive(report_obj: dict):
    tok = (
        load_token_json("GOOGLE_DRIVE_TOKEN_JSON", "KCH_TOKEN_DRIVE_B64")
        or load_token_json("GDRIVE_TOKEN_JSON", "KCH_TOKEN_DRIVE_B64")
    )
    if not tok:
        print("[CONSOLIDATE-PL] No Drive token to upload report.")
        return
    drv = build_svc("drive", "v3", tok)
    q = f"'{QUEUE_FOLDER_ID}' in parents and name='{REPORT_FILENAME}' and trashed=false"
    files = drv.files().list(q=q, fields="files(id, name)").execute().get("files") or []
    payload = json.dumps(report_obj, ensure_ascii=False, indent=2).encode("utf-8")
    media = MediaIoBaseUpload(io.BytesIO(payload), mimetype="application/json", resumable=False)
    if files:
        drv.files().update(fileId=files[0]["id"], media_body=media, fields="id").execute()
        print(f"[CONSOLIDATE-PL] Updated Drive report {REPORT_FILENAME} ({files[0]['id']})")
    else:
        created = drv.files().create(
            body={"name": REPORT_FILENAME, "parents": [QUEUE_FOLDER_ID]},
            media_body=media,
            fields="id",
        ).execute()
        print(f"[CONSOLIDATE-PL] Created Drive report {REPORT_FILENAME} ({created['id']})")


def main():
    vn_tz = timezone(timedelta(hours=7))
    out = {
        "schema_version": "KONCAUHE_RENDER_NOW_PLAYLIST_CONSOLIDATION_V1",
        "executed_at_vn": datetime.now(vn_tz).strftime("%Y-%m-%d %H:%M:%S +07:00"),
        "target_playlist_title": TARGET_TITLE,
        "channels": [],
    }
    ch1_tok = load_token_json("YOUTUBE_TOKEN_JSON", "KCH_TOKEN_YT_B64")
    ch2_tok = load_token_json("YOUTUBE_TOKEN_2_JSON", "KCH_TOKEN_YT_PL_B64")
    for label, tok in (("YT_CHANNEL_1", ch1_tok), ("YT_CHANNEL_2", ch2_tok)):
        try:
            res = consolidate_channel(label, tok)
        except Exception as e:
            res = {"channel": label, "error": str(e)[:400]}
        out["channels"].append(res)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    try:
        upload_report_to_drive(out)
    except Exception as e:
        print(f"[CONSOLIDATE-PL] Drive upload failed: {e}")


if __name__ == "__main__":
    main()
