"""Dọn sạch 3 tầng (GitHub + Google Drive + temp cục bộ) sau khi render & upload MXH thành công — chỉ giữ mã ID bài đăng trên Drive."""
import datetime
import json
# KCH_POST_UID_AUTO_STAMP
try:
    from kch_post_id_registry import ensure_history_post_uids as _kch_stamp_uids
except Exception:
    def _kch_stamp_uids(x): return x

import os
import shutil
import urllib.request

PROTECTED_IDS = {
    "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY",  # 00_Brand_Assets
    "16soMowERg-tN7K8sXY8BwqUFpUzFekmY",
    "1HqRCgCCUUxFFHJRNfT6Qd5E-BoeM8i9-",
    "14Du3MwWQ8VZqaBvxDTL6b26jazmA9HSn",
    "1KbODz4vKvIME64AdM6QlDKAJA_t9eZZL",
    "13I2UvqPbKWVQecxWGbapqRWIkNUjfsoq",
    "159J9w-F9PCVXOmVg4ImS73V8PmXdYChM",
    "1Xcj1Dy5WpXFMqamROdIDCmPbONKXTZ-N",
    "1FIL6eTEhbB3SsWxvRsRZ2JmToVpAoItx",  # PUBLISHED_HISTORY.json
    "1wHRzr6lgzHl6MMRcErWeBanHfnAUhJqX",  # LIVE_PIPELINE_PROGRESS.json
    "136ctV_VRCcklmW4OL4j5Zk81D7a9ORey",  # SCREEN_COMMAND_CONFIG.json
    "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH",
    "1pHJdbtxP-rzaxkrsE25RgJDAwOPEkgQC",
    "1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD",
}

def _del_drive(drive_service, fid):
    if not fid or fid in PROTECTED_IDS:
        return False
    try:
        drive_service.files().delete(fileId=fid, supportsAllDrives=True).execute()
        return True
    except Exception:
        try:
            drive_service.files().update(fileId=fid, body={"trashed": True}, supportsAllDrives=True).execute()
            return True
        except Exception:
            return False

def _purge_github_artifacts_and_caches(repo, token):
    if not (repo and token):
        return 0
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "KonCauHe-PostPublish-Purge",
    }
    removed = 0
    for kind, key in (("artifacts", "artifacts"), ("caches", "actions_caches")):
        try:
            req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/{kind}?per_page=50", headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(b"".join(resp.readlines()).decode("utf-8", "ignore"))
            for item in data.get(key, []):
                iid = item.get("id")
                if not iid:
                    continue
                dreq = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/{kind}/{iid}", headers=headers, method="DELETE")
                try:
                    with urllib.request.urlopen(dreq, timeout=15):
                        removed += 1
                except Exception:
                    pass
        except Exception:
            pass
    return removed

def purge_all_3_tiers_keep_post_id_only(drive_service, job_payload, published_ids, extra_drive_ids=None, local_paths=None):
    yt_id = (published_ids or {}).get("youtube_video_id") or ""
    fb_kch = (published_ids or {}).get("fb_koncauhe_video_id") or ""
    fb_dd = (published_ids or {}).get("fb_dadong_video_id") or ""
    if not (yt_id or fb_kch or fb_dd):
        return {"purged": False, "reason": "upload_not_confirmed"}

    # 1. Xóa sạch trên Google Drive (MP4, chunks, thư mục ảnh/âm thanh tạm, JSON/TXT)
    targets = set(extra_drive_ids or [])
    if isinstance(job_payload, dict):
        for k in ("assets_folder_id", "queue_file_id", "video_16x9_file_id", "video_9x16_file_id"):
            if job_payload.get(k):
                targets.add(job_payload[k])
        bgm_u = (job_payload.get("brand_assets_lock") or {}).get("bgm_custom_unique")
        if bgm_u:
            targets.add(bgm_u)
        for sc in ((job_payload.get("stages") or {}).get("stage_C_scenes") or []):
            for k in ("image_16x9_drive_id", "image_9x16_drive_id", "audio_drive_id"):
                if sc.get(k):
                    targets.add(sc[k])

    drive_deleted = sum(1 for fid in targets if drive_service and _del_drive(drive_service, fid))

    # 2. Xóa sạch trên GitHub Actions (workspace tạm + artifacts + caches)
    local_deleted = 0
    for lp in (local_paths or []):
        try:
            if os.path.isdir(lp):
                shutil.rmtree(lp, ignore_errors=True)
                local_deleted += 1
            elif os.path.isfile(lp):
                os.remove(lp)
                local_deleted += 1
        except Exception:
            pass
    gh_deleted = _purge_github_artifacts_and_caches(
        os.environ.get("GITHUB_REPOSITORY", ""),
        os.environ.get("GITHUB_TOKEN", ""),
    )

    # 3. Chỉ giữ lại duy nhất bản ghi mã ID bài đăng trên Drive
    return {
        "job_id": (job_payload or {}).get("job_id", ""),
        "stem": (published_ids or {}).get("stem", ""),
        "youtube_video_id": yt_id,
        "fb_koncauhe_video_id": fb_kch,
        "fb_dadong_video_id": fb_dd,
        "purged_3_tiers": True,
        "drive_deleted": drive_deleted,
        "github_artifacts_caches_deleted": gh_deleted,
        "local_deleted": local_deleted,
        "purged_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

def sweep_after_publish_from_env():
    """Chạy tự động ở bước cuối GitHub Actions sau khi upload MXH thành công: dọn sạch Drive + GitHub, chỉ giữ mã ID bài đăng."""
    import base64
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token_b64 = os.environ.get("GOOGLE_TOKEN_B64") or os.environ.get("GDRIVE_TOKEN_B64") or ""
    token_json = os.environ.get("GOOGLE_TOKEN_JSON") or ""
    drive_service = None
    try:
        if token_b64:
            info = json.loads(base64.b64decode(token_b64).decode("utf-8"))
            drive_service = build("drive", "v3", credentials=Credentials.from_authorized_user_info(info))
        elif token_json:
            info = json.loads(token_json)
            drive_service = build("drive", "v3", credentials=Credentials.from_authorized_user_info(info))
        elif os.path.isfile("token_drive_sheets.json"):
            drive_service = build("drive", "v3", credentials=Credentials.from_authorized_user_file("token_drive_sheets.json"))
    except Exception as e:
        print("[PURGE_WARN] Drive auth skipped:", e)

    deleted_drive = 0
    if drive_service:
        # 1. Xóa toàn bộ DONE_RENDER_NOW_*.json trong thư mục hàng đợi (giữ nguyên tệp hệ thống)
        q_queue = "'1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH' in parents and name contains 'DONE_' and trashed = false"
        for it in drive_service.files().list(q=q_queue, fields="files(id,name)").execute().get("files", []):
            if _del_drive(drive_service, it["id"]):
                deleted_drive += 1
        # 2. Xóa các tệp MP4 đã có mã đăng trong PUBLISHED_HISTORY.json
        try:
            raw = drive_service.files().get_media(fileId="1FIL6eTEhbB3SsWxvRsRZ2JmToVpAoItx").execute()
            hist = json.loads(raw.decode("utf-8", "ignore"))
            for rec in hist.get("records", []):
                if rec.get("url") and rec.get("file_id") and not rec.get("purged"):
                    if _del_drive(drive_service, rec["file_id"]):
                        deleted_drive += 1
                        rec["purged"] = True
            # 3. Xóa thư mục tài nguyên tạm RN_*_Assets đã xử lý
            q_assets = "'1pHJdbtxP-rzaxkrsE25RgJDAwOPEkgQC' in parents and name contains '_Assets' and trashed = false"
            for fol in drive_service.files().list(q=q_assets, fields="files(id,name)").execute().get("files", []):
                if _del_drive(drive_service, fol["id"]):
                    deleted_drive += 1
            # 4. Xóa phân mảnh 6MB trong 00_Video_Chunks
            q_chunks = "'1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD' in parents and trashed = false"
            for ch in drive_service.files().list(q=q_chunks, fields="files(id,name)").execute().get("files", []):
                if _del_drive(drive_service, ch["id"]):
                    deleted_drive += 1
        except Exception as e:
            print("[PURGE_WARN] History sweep:", e)

    gh_deleted = _purge_github_artifacts_and_caches(
        os.environ.get("GITHUB_REPOSITORY", ""),
        os.environ.get("GITHUB_TOKEN", ""),
    )
    print(f"[3TIER_PURGE_DONE] drive_deleted={deleted_drive} github_artifacts_caches_deleted={gh_deleted}")

if __name__ == "__main__":
    sweep_after_publish_from_env()
