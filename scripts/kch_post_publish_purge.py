"""Xóa toàn bộ tệp/tài nguyên tạm sau khi GitHub Actions render & upload MXH thành công, chỉ giữ lại mã ID."""
import datetime
import os
import shutil

PROTECTED_IDS = {
    "1k05zcE6CNbTjCnyz7M0r46CATsxLRaIY",
    "16soMowERg-tN7K8sXY8BwqUFpUzFekmY",
    "1HqRCgCCUUxFFHJRNfT6Qd5E-BoeM8i9-",
    "14Du3MwWQ8VZqaBvxDTL6b26jazmA9HSn",
    "1KbODz4vKvIME64AdM6QlDKAJA_t9eZZL",
    "13I2UvqPbKWVQecxWGbapqRWIkNUjfsoq",
    "159J9w-F9PCVXOmVg4ImS73V8PmXdYChM",
    "1Xcj1Dy5WpXFMqamROdIDCmPbONKXTZ-N",
    "1FIL6eTEhbB3SsWxvRsRZ2JmToVpAoItx",
    "1wHRzr6lgzHl6MMRcErWeBanHfnAUhJqX",
    "136ctV_VRCcklmW4OL4j5Zk81D7a9ORey",
    "1xoB2SdxAvQZSaqIhgwCI77TxZN_JKWJH",
    "1pHJdbtxP-rzaxkrsE25RgJDAwOPEkgQC",
    "1n1Emf_aw2NY3SF1g1nwm4_Jr1BBHK5sD",
}

def _safe_delete_drive_id(drive_service, file_id):
    if not file_id or file_id in PROTECTED_IDS:
        return False
    try:
        drive_service.files().delete(fileId=file_id, supportsAllDrives=True).execute()
        return True
    except Exception:
        try:
            drive_service.files().update(fileId=file_id, body={"trashed": True}, supportsAllDrives=True).execute()
            return True
        except Exception:
            return False

def purge_after_publish_keep_id_only(drive_service, job_payload, published_ids, extra_drive_ids=None, local_paths=None):
    """Chỉ chạy khi đã có ít nhất 1 mã ID xuất bản MXH thành công; xóa sạch tệp Drive + cục bộ và trả về bản ghi ID gọn nhẹ."""
    yt_id = (published_ids or {}).get("youtube_video_id") or ""
    fb_kch = (published_ids or {}).get("fb_koncauhe_video_id") or ""
    fb_dd = (published_ids or {}).get("fb_dadong_video_id") or ""
    if not (yt_id or fb_kch or fb_dd):
        return {"purged": False, "reason": "no_confirmed_social_id"}

    targets = set(extra_drive_ids or [])
    if isinstance(job_payload, dict):
        if job_payload.get("assets_folder_id"):
            targets.add(job_payload["assets_folder_id"])
        if job_payload.get("queue_file_id"):
            targets.add(job_payload["queue_file_id"])
        bgm_custom = (job_payload.get("brand_assets_lock") or {}).get("bgm_custom_unique")
        if bgm_custom:
            targets.add(bgm_custom)
        for sc in ((job_payload.get("stages") or {}).get("stage_C_scenes") or []):
            for k in ("image_16x9_drive_id", "image_9x16_drive_id", "audio_drive_id"):
                if sc.get(k):
                    targets.add(sc[k])

    deleted_drive = 0
    if drive_service is not None:
        for fid in list(targets):
            if _safe_delete_drive_id(drive_service, fid):
                deleted_drive += 1

    deleted_local = 0
    for lp in (local_paths or []):
        try:
            if os.path.isdir(lp):
                shutil.rmtree(lp, ignore_errors=True)
                deleted_local += 1
            elif os.path.isfile(lp):
                os.remove(lp)
                deleted_local += 1
        except Exception:
            pass

    return {
        "job_id": (job_payload or {}).get("job_id", ""),
        "stem": (published_ids or {}).get("stem", ""),
        "youtube_video_id": yt_id,
        "fb_koncauhe_video_id": fb_kch,
        "fb_dadong_video_id": fb_dd,
        "purged": True,
        "deleted_drive_items": deleted_drive,
        "deleted_local_items": deleted_local,
        "purged_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
