#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

"""
KONCAUHE Social Media Manager v2 (24/7 Cloud Worker)
- Multi-channel comment scanning: 2 YouTube Channels + 2 Facebook Pages (Videos & Posts)
- AI Moderation + Auto-Reply (Gemini 2.5 Flash): auto-hide spam/scam on FB, hold-for-review on YT
- Persistent Drive state (07_Comments_Management) + Google Sheets sync (COMMENTS & DASHBOARD)
"""

import argparse
import datetime
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

try:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
except Exception:
    Credentials = None
    Request = None
    build = None
    MediaIoBaseDownload = None
    MediaIoBaseUpload = None

BASE_DIR = Path(__file__).resolve().parent
LOCAL_STATE_FILE = BASE_DIR / "replied_comments.json"
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))

GEMINI_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
FB_GRAPH_VERSION = "v21.0"

COMMENTS_FOLDER_ID = os.environ.get("COMMENTS_FOLDER_ID", "1KvAI9zU2BkmP9zxNusajo-zEA3k8aoHf")
MANAGEMENT_SHEET_ID = os.environ.get("MANAGEMENT_SHEET_ID", "1cthpnbwCyec_bkC38hxTWcnYpLgnJLdxV6S8io-cY0M")
DRIVE_STATE_FILENAME = "replied_comments_cloud_state.json"
DRIVE_STATUS_FILENAME = "SOCIAL_MANAGEMENT_STATUS.json"

SPAM_PATTERNS = [
    r"(?:https?://|www\.)\S*(?:bet|casino|88|789|crypto|usdt|forex|airdrop|telegram\.me|t\.me|wa\.me|bit\.ly|tinyurl)",
    r"(?:kiếm tiền|vay vốn|lãi suất thấp|tuyển cộng tác viên|nhắn zalo|ib zalo|inbox zalo|kết bạn zalo|đầu tư sinh lời|cá độ|tài xỉu|nổ hũ|xổ số)",
    r"(?:whatsapp|telegram|dm me for|crypto recovery|forex trading|make \$?\d+\s*(?:daily|weekly|per day)|free followers|click my profile)",
]

SYSTEM_INSTRUCTION = """Bạn là quản trị viên truyền thông chính thức của hệ thống KONCAUHE (koncauhe.info.vn — văn hóa, truyện cổ, âm nhạc và thánh ca K'Ho Tây Nguyên).
Phân tích bình luận của người xem và trả về DUY NHẤT một đối tượng JSON hợp lệ (không bọc markdown, không giải thích thêm):
{"action": "reply" | "hide" | "skip", "reason": "lý do ngắn gọn", "reply": "nội dung trả lời nếu action=reply, ngược lại để rỗng"}

Quy tắc phân loại:
1. "hide": spam, quảng cáo bán hàng/cá độ/tài chính/link lạ, lừa đảo, xúc phạm nặng nề, chửi thề, kích động thù hận.
2. "skip": bình luận chỉ có ký tự vô nghĩa, tag tên bạn bè không có nội dung, hoặc không cần phản hồi.
3. "reply": bình luận góp ý, khen ngợi, đặt câu hỏi, cảm ơn, chia sẻ cảm nhận hoặc tương tác tích cực/trung tính.

Quy tắc viết câu trả lời (khi action="reply"):
- Trả lời đúng ngôn ngữ người xem (tiếng Việt, tiếng Anh hoặc tiếng K'Ho), ấm áp, chân thành, ngắn gọn 2-3 câu.
- Khi viết tiếng Việt: BẮT BUỘC xưng hô "quý khán thính giả" (TUYỆT ĐỐI KHÔNG dùng từ "độc giả", không dùng từ "thầy"/"Thầy").
- Khi nhắc đến cộng đồng bản địa: dùng "người bản xứ", "người bản địa" hoặc "người K'Ho" (TUYỆT ĐỐI KHÔNG dùng "dân tộc thiểu số", "dân tộc ít người", "người dân tộc", "đồng bào").
- Có thể nhắc nhẹ website koncauhe.info.vn khi phù hợp.
"""


def now_vn_str() -> str:
    return datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S GMT+7")


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v:
                os.environ.setdefault(k, v)
    except Exception:
        pass


def _creds_from_json_str(raw: str):
    if not raw or not raw.strip() or Credentials is None:
        return None
    try:
        info = json.loads(raw)
        creds = Credentials.from_authorized_user_info(info)
        if creds and creds.expired and creds.refresh_token and Request is not None:
            creds.refresh(Request())
        return creds
    except Exception as e:
        print(f"  [WARN] Token JSON parse/refresh error: {e}")
        return None


def _creds_from_file(path: Path):
    if not path.exists() or Credentials is None:
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(path))
        if creds and creds.expired and creds.refresh_token and Request is not None:
            creds.refresh(Request())
            try:
                path.write_text(creds.to_json(), encoding="utf-8")
            except Exception:
                pass
        return creds
    except Exception as e:
        print(f"  [WARN] Token file {path.name} error: {e}")
        return None


def get_google_services():
    """Return (drive_service, sheets_service) using env tokens or local token files."""
    if build is None:
        return None, None
    creds = None
    for env_key in ("GDRIVE_TOKEN_JSON", "GOOGLE_DRIVE_TOKEN_JSON", "TOKEN_JSON"):
        if os.environ.get(env_key, "").strip():
            creds = _creds_from_json_str(os.environ[env_key])
            if creds:
                break
    if creds is None:
        for fn in ("token_drive_sheets.json", "token.json"):
            creds = _creds_from_file(BASE_DIR / fn)
            if creds:
                break
    if creds is None:
        return None, None
    drive_svc, sheets_svc = None, None
    try:
        drive_svc = build("drive", "v3", credentials=creds, cache_discovery=False)
    except Exception as e:
        print(f"  [WARN] Drive build failed: {e}")
    try:
        sheets_svc = build("sheets", "v4", credentials=creds, cache_discovery=False)
    except Exception as e:
        print(f"  [WARN] Sheets build failed: {e}")
    return drive_svc, sheets_svc


def _find_drive_file(drive, folder_id: str, filename: str):
    if not drive or not folder_id:
        return None
    try:
        q = f"name='{filename}' and '{folder_id}' in parents and trashed=false"
        res = drive.files().list(q=q, fields="files(id,name)", pageSize=5).execute()
        files = res.get("files", [])
        return files[0]["id"] if files else None
    except Exception:
        return None


def _read_drive_json(drive, file_id: str):
    if not drive or not file_id or MediaIoBaseDownload is None:
        return None
    try:
        req = drive.files().get_media(fileId=file_id)
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
        return json.loads(buf.getvalue().decode("utf-8"))
    except Exception:
        return None


def _upsert_drive_json(drive, folder_id: str, filename: str, payload: dict) -> bool:
    if not drive or not folder_id or MediaIoBaseUpload is None:
        return False
    try:
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype="application/json", resumable=False)
        existing_id = _find_drive_file(drive, folder_id, filename)
        if existing_id:
            drive.files().update(fileId=existing_id, media_body=media).execute()
        else:
            meta = {"name": filename, "parents": [folder_id]}
            drive.files().create(body=meta, media_body=media, fields="id").execute()
        return True
    except Exception as e:
        print(f"  [WARN] Drive upsert {filename} failed: {e}")
        return False


def load_state(drive) -> set:
    ids = set()
    if LOCAL_STATE_FILE.exists():
        try:
            d = json.loads(LOCAL_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(d, list):
                ids.update(str(x) for x in d)
            elif isinstance(d, dict):
                ids.update(str(x) for x in d.get("replied_ids", []))
        except Exception:
            pass
    if drive:
        fid = _find_drive_file(drive, COMMENTS_FOLDER_ID, DRIVE_STATE_FILENAME)
        if fid:
            d = _read_drive_json(drive, fid)
            if isinstance(d, list):
                ids.update(str(x) for x in d)
            elif isinstance(d, dict):
                ids.update(str(x) for x in d.get("replied_ids", []))
    return ids


def save_state(drive, replied_ids: set) -> None:
    trimmed = sorted(replied_ids)[-5000:]
    payload = {"updated_at": now_vn_str(), "count": len(trimmed), "replied_ids": trimmed}
    try:
        LOCAL_STATE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if drive:
        _upsert_drive_json(drive, COMMENTS_FOLDER_ID, DRIVE_STATE_FILENAME, payload)


def is_obvious_spam(text: str) -> str:
    low = (text or "").lower()
    for pat in SPAM_PATTERNS:
        if re.search(pat, low, flags=re.IGNORECASE):
            return f"matched_spam_pattern"
    return ""


def _sanitize_reply(text: str) -> str:
    if not text:
        return ""
    replacements = [
        (r"\bđộc giả\b", "quý khán thính giả"),
        (r"\bĐộc giả\b", "Quý khán thính giả"),
        (r"\bdân tộc thiểu số\b", "người bản xứ"),
        (r"\bdân tộc ít người\b", "người bản xứ"),
        (r"\bngười dân tộc\b", "người bản địa"),
        (r"\bđồng bào\b", "bà con"),
    ]
    out = text.strip()
    for pat, rep in replacements:
        out = re.sub(pat, rep, out)
    return out


def analyze_and_reply(platform: str, channel_name: str, post_context: str, author: str, comment_text: str) -> dict:
    spam_hit = is_obvious_spam(comment_text)
    if spam_hit:
        return {"action": "hide", "reason": spam_hit, "reply": ""}

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        fallback = (
            f"Cảm ơn {author} đã theo dõi và để lại bình luận cùng {channel_name}! "
            f"Chúc quý khán thính giả nhiều sức khỏe và bình an. Mời ghé thăm koncauhe.info.vn để khám phá thêm nhiều tác phẩm mới."
        )
        return {"action": "reply", "reason": "no_gemini_key_fallback", "reply": fallback}

    user_prompt = (
        f"Nền tảng: {platform}\n"
        f"Kênh/Trang: {channel_name}\n"
        f"Ngữ cảnh bài đăng/video: {(post_context or '')[:300]}\n"
        f"Người bình luận: {author}\n"
        f"Nội dung bình luận: {comment_text[:600]}"
    )

    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 300},
    }

    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            r = requests.post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                json=body,
                timeout=30,
            )
            if r.status_code != 200:
                continue
            data = r.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if not raw_text:
                continue
            m = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
            parsed = json.loads(m.group(0) if m else raw_text)
            action = str(parsed.get("action", "reply")).lower().strip()
            if action not in ("reply", "hide", "skip"):
                action = "reply"
            reply = _sanitize_reply(str(parsed.get("reply", "")))
            reason = str(parsed.get("reason", f"ai:{model}"))
            if action == "reply" and not reply:
                action = "skip"
            return {"action": action, "reason": reason, "reply": reply}
        except Exception as e:
            print(f"  [WARN] Gemini {model} error: {e}")
            continue

    fallback = (
        f"Cảm ơn {author} đã đồng hành cùng {channel_name}! "
        f"Chúc quý khán thính giả nhiều niềm vui và bình an."
    )
    return {"action": "reply", "reason": "gemini_fallback", "reply": fallback}


def get_youtube_channels():
    """Load all unique YouTube channels (Channel 1 + Channel 2 Giua Dai Ngan)."""
    if build is None:
        return []
    candidates = []
    for fn in ("token_youtube_comments.json", "token_youtube_playlist.json", "token_youtube.json"):
        c = _creds_from_file(BASE_DIR / fn)
        if c:
            candidates.append((fn, c))
    for label, env_key in (
        ("YT_CH1_ENV", "YOUTUBE_TOKEN_JSON"),
        ("YT_CH2_ENV", "YOUTUBE_TOKEN_2_JSON"),
    ):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            c = _creds_from_json_str(raw)
            if c:
                candidates.append((label, c))

    seen_channel_ids = set()
    channels = []
    for src, creds in candidates:
        try:
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            res = yt.channels().list(part="id,snippet,statistics", mine=True).execute()
            items = res.get("items", [])
            if not items:
                continue
            ch = items[0]
            cid = ch["id"]
            if cid in seen_channel_ids:
                continue
            seen_channel_ids.add(cid)
            stats = ch.get("statistics", {})
            channels.append({
                "service": yt,
                "channel_id": cid,
                "name": ch.get("snippet", {}).get("title", "Kon Cau He"),
                "source": src,
                "subscribers": int(stats.get("subscriberCount", 0) or 0),
                "views": int(stats.get("viewCount", 0) or 0),
                "videos": int(stats.get("videoCount", 0) or 0),
            })
        except Exception as e:
            print(f"  [WARN] YouTube init ({src}) error: {e}")
    return channels


def process_youtube_channel(ch: dict, replied_ids: set, execute: bool, max_replies: int, event_rows: list) -> dict:
    yt = ch["service"]
    ch_id = ch["channel_id"]
    ch_name = ch["name"]
    print(f"\n=== CHECKING YOUTUBE CHANNEL [{ch_name}] ({ch_id}) ===")
    summary = {"scanned": 0, "replied": 0, "moderated": 0, "skipped": 0}
    try:
        res = yt.commentThreads().list(
            part="snippet,replies",
            allThreadsRelatedToChannelId=ch_id,
            maxResults=25,
            order="time",
        ).execute()
    except Exception as e:
        print(f"  [WARN] Cannot list commentThreads for {ch_name}: {e}")
        return summary

    actions_taken = 0
    for item in res.get("items", []):
        summary["scanned"] += 1
        top = item["snippet"]["topLevelComment"]
        cid = top["id"]
        state_key = f"yt:{cid}"
        if state_key in replied_ids:
            continue
        snip = top["snippet"]
        author_cid = snip.get("authorChannelId", {}).get("value", "")
        if author_cid == ch_id:
            continue
        existing_replies = item.get("replies", {}).get("comments", [])
        if any(r.get("snippet", {}).get("authorChannelId", {}).get("value") == ch_id for r in existing_replies):
            replied_ids.add(state_key)
            continue

        if actions_taken >= max_replies:
            break

        author = snip.get("authorDisplayName", "Bạn")
        text = snip.get("textOriginal") or snip.get("textDisplay") or ""
        vid_id = snip.get("videoId", "")
        decision = analyze_and_reply("YouTube", ch_name, f"Video ID: {vid_id}", author, text)
        act = decision["action"]

        if act == "hide":
            print(f"  [MOD-YT] Hold-for-review comment by {author}: {text[:80]} ({decision['reason']})")
            if execute:
                try:
                    yt.comments().setModerationStatus(id=cid, moderationStatus="heldForReview").execute()
                    replied_ids.add(state_key)
                    summary["moderated"] += 1
                    actions_taken += 1
                    event_rows.append([now_vn_str(), "YouTube", ch_name, author, text[:300], "HELD_FOR_REVIEW", decision["reason"], cid])
                except Exception as e:
                    print(f"  [WARN] YT moderation failed: {e}")
        elif act == "reply":
            reply_text = decision["reply"]
            print(f"  [REPLY-YT] {author}: {text[:60]} -> {reply_text[:80]}")
            if execute:
                try:
                    yt.comments().insert(
                        part="snippet",
                        body={"snippet": {"parentId": cid, "textOriginal": reply_text}},
                    ).execute()
                    replied_ids.add(state_key)
                    summary["replied"] += 1
                    actions_taken += 1
                    event_rows.append([now_vn_str(), "YouTube", ch_name, author, text[:300], "REPLIED", reply_text[:400], cid])
                    time.sleep(0.5)
                except Exception as e:
                    print(f"  [WARN] YT reply failed: {e}")
        else:
            replied_ids.add(state_key)
            summary["skipped"] += 1

    if summary["replied"] == 0 and summary["moderated"] == 0:
        print(f"  No new actionable comments on {ch_name} (scanned {summary['scanned']}).")
    return summary


def get_fb_pages() -> list:
    """Collect unique Facebook Pages from env vars (deduplicated by page_id)."""
    raw_entries = [
        (
            os.environ.get("FB_PAGE_ID") or os.environ.get("FB_PAGE_ID_KONCAUHE") or os.environ.get("FB_ID_KONCAUHE") or "1316484128206807",
            os.environ.get("FB_PAGE_ACCESS_TOKEN") or os.environ.get("FB_TOKEN_KONCAUHE") or os.environ.get("FB_PAGE_TOKEN_KONCAUHE") or "",
            os.environ.get("FB_PAGE_NAME", "Kon Cau He"),
        ),
        (
            os.environ.get("FB_PAGE_2_ID") or os.environ.get("FB_PAGE_ID_DADONG") or os.environ.get("FB_ID_DADONG") or "1206117449254754",
            os.environ.get("FB_PAGE_2_ACCESS_TOKEN") or os.environ.get("FB_TOKEN_DADONG") or os.environ.get("FB_PAGE_TOKEN_DADONG") or "",
            os.environ.get("FB_PAGE_2_NAME", "DA DONG"),
        ),
    ]
    seen = set()
    pages = []
    for pid, tok, name in raw_entries:
        pid = str(pid or "").strip()
        tok = str(tok or "").strip()
        if not pid or not tok or pid in seen:
            continue
        seen.add(pid)
        pages.append({"id": pid, "token": tok, "name": name})
    return pages


def fetch_fb_page_metrics(page: dict) -> dict:
    metrics = {"followers": 0, "fans": 0}
    try:
        r = requests.get(
            f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{page['id']}",
            params={"fields": "name,followers_count,fan_count", "access_token": page["token"]},
            timeout=15,
        )
        if r.status_code == 200:
            d = r.json()
            metrics["followers"] = int(d.get("followers_count", 0) or 0)
            metrics["fans"] = int(d.get("fan_count", 0) or 0)
            if d.get("name"):
                page["name"] = d["name"]
    except Exception:
        pass
    return metrics


def process_facebook_page(page: dict, replied_ids: set, execute: bool, max_replies: int, event_rows: list) -> dict:
    pid = page["id"]
    token = page["token"]
    pname = page["name"]
    print(f"\n=== CHECKING FACEBOOK PAGE [{pname}] ({pid}) ===")
    summary = {"scanned_objects": 0, "scanned_comments": 0, "replied": 0, "moderated": 0, "skipped": 0}

    targets = []
    seen_obj = set()
    for edge, fields in (
        ("videos", "id,title,description"),
        ("posts", "id,message"),
    ):
        try:
            r = requests.get(
                f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{pid}/{edge}",
                params={"fields": fields, "limit": 15, "access_token": token},
                timeout=20,
            )
            if r.status_code != 200:
                print(f"  [WARN] FB /{edge} HTTP {r.status_code}")
                continue
            for obj in r.json().get("data", []):
                oid = obj.get("id")
                if not oid or oid in seen_obj:
                    continue
                seen_obj.add(oid)
                ctx = obj.get("title") or obj.get("description") or obj.get("message") or ""
                targets.append((oid, ctx))
        except Exception as e:
            print(f"  [WARN] FB /{edge} error: {e}")

    summary["scanned_objects"] = len(targets)
    actions_taken = 0

    for oid, ctx in targets:
        if actions_taken >= max_replies:
            break
        try:
            r = requests.get(
                f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{oid}/comments",
                params={
                    "fields": "id,message,from,is_hidden,comments{from,id}",
                    "limit": 25,
                    "access_token": token,
                },
                timeout=20,
            )
            if r.status_code != 200:
                continue
            comments = r.json().get("data", [])
        except Exception:
            continue

        for c in comments:
            if actions_taken >= max_replies:
                break
            summary["scanned_comments"] += 1
            cid = c.get("id", "")
            if not cid:
                continue
            state_key = f"fb:{cid}"
            if state_key in replied_ids or c.get("is_hidden"):
                continue
            sender = c.get("from") or {}
            if str(sender.get("id", "")) == pid:
                continue
            sub = (c.get("comments") or {}).get("data", [])
            if any(str((sc.get("from") or {}).get("id", "")) == pid for sc in sub):
                replied_ids.add(state_key)
                continue

            author = sender.get("name", "Quý khán thính giả")
            msg = (c.get("message") or "").strip()
            if not msg:
                continue

            decision = analyze_and_reply("Facebook", pname, ctx, author, msg)
            act = decision["action"]

            if act == "hide":
                print(f"  [MOD-FB] Hide spam/toxic comment by {author}: {msg[:80]} ({decision['reason']})")
                if execute:
                    try:
                        hr = requests.post(
                            f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{cid}",
                            data={"is_hidden": "true", "access_token": token},
                            timeout=15,
                        )
                        if hr.status_code in (200, 201):
                            replied_ids.add(state_key)
                            summary["moderated"] += 1
                            actions_taken += 1
                            event_rows.append([now_vn_str(), "Facebook", pname, author, msg[:300], "HIDDEN", decision["reason"], cid])
                    except Exception as e:
                        print(f"  [WARN] FB hide failed: {e}")
            elif act == "reply":
                reply_text = decision["reply"]
                print(f"  [REPLY-FB] {author}: {msg[:60]} -> {reply_text[:80]}")
                if execute:
                    try:
                        rr = requests.post(
                            f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{cid}/comments",
                            data={"message": reply_text, "access_token": token},
                            timeout=15,
                        )
                        if rr.status_code in (200, 201):
                            replied_ids.add(state_key)
                            summary["replied"] += 1
                            actions_taken += 1
                            event_rows.append([now_vn_str(), "Facebook", pname, author, msg[:300], "REPLIED", reply_text[:400], cid])
                            time.sleep(0.5)
                    except Exception as e:
                        print(f"  [WARN] FB reply failed: {e}")
            else:
                replied_ids.add(state_key)
                summary["skipped"] += 1

    if summary["replied"] == 0 and summary["moderated"] == 0:
        print(f"  No new actionable comments on {pname} (scanned {summary['scanned_objects']} posts/videos, {summary['scanned_comments']} comments).")
    return summary


def sync_to_sheets(sheets, event_rows: list, status_report: dict) -> None:
    if not sheets or not MANAGEMENT_SHEET_ID:
        return
    if event_rows:
        try:
            sheets.spreadsheets().values().append(
                spreadsheetId=MANAGEMENT_SHEET_ID,
                range="COMMENTS!A:H",
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": event_rows},
            ).execute()
            print(f"[SHEETS] Appended {len(event_rows)} comment actions to COMMENTS tab.")
        except Exception as e:
            print(f"  [WARN] Sheets COMMENTS append skipped: {e}")

    try:
        rows = [
            ["SOCIAL_MEDIA_HEALTH_V2", status_report["updated_at"], "OK"],
            ["YOUTUBE_CHANNELS_ACTIVE", str(len(status_report["youtube"])), "; ".join(f"{c['name']}: {c['subscribers']} subs / {c['views']} views" for c in status_report["youtube"])],
            ["FACEBOOK_PAGES_ACTIVE", str(len(status_report["facebook"])), "; ".join(f"{p['name']}: {p['followers']} followers" for p in status_report["facebook"])],
            ["ACTIONS_THIS_RUN", f"replied={status_report['totals']['replied']}, moderated={status_report['totals']['moderated']}", f"scanned={status_report['totals']['scanned']}"],
        ]
        sheets.spreadsheets().values().update(
            spreadsheetId=MANAGEMENT_SHEET_ID,
            range="DASHBOARD!A20:C23",
            valueInputOption="USER_ENTERED",
            body={"values": rows},
        ).execute()
        print("[SHEETS] Updated DASHBOARD social health block.")
    except Exception as e:
        print(f"  [WARN] Sheets DASHBOARD update skipped: {e}")


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    ap = argparse.ArgumentParser(description="KONCAUHE Social Media Manager v2")
    ap.add_argument("--execute", action="store_true", help="Actually post replies and hide/hold spam")
    ap.add_argument("--max-replies", type=int, default=15, help="Max actions per channel per run")
    args = ap.parse_args()

    drive, sheets = get_google_services()
    replied_ids = load_state(drive)
    event_rows = []
    status_report = {
        "updated_at": now_vn_str(),
        "mode": "EXECUTE" if args.execute else "DRY_RUN",
        "youtube": [],
        "facebook": [],
        "totals": {"scanned": 0, "replied": 0, "moderated": 0, "skipped": 0},
    }

    # 1. YouTube Channels (Channel 1 + Channel 2)
    yt_channels = get_youtube_channels()
    if not yt_channels:
        print("[WARN] No YouTube channels authenticated.")
    for ch in yt_channels:
        res = process_youtube_channel(ch, replied_ids, args.execute, args.max_replies, event_rows)
        status_report["youtube"].append({
            "name": ch["name"],
            "channel_id": ch["channel_id"],
            "subscribers": ch["subscribers"],
            "views": ch["views"],
            "videos": ch["videos"],
            **res,
        })
        for k in ("scanned", "replied", "moderated", "skipped"):
            status_report["totals"][k] += res[k]

    # 2. Facebook Pages (Kon Cau He + DA DONG — deduplicated)
    fb_pages = get_fb_pages()
    if not fb_pages:
        print("[WARN] No Facebook pages configured.")
    for page in fb_pages:
        metrics = fetch_fb_page_metrics(page)
        res = process_facebook_page(page, replied_ids, args.execute, args.max_replies, event_rows)
        status_report["facebook"].append({
            "name": page["name"],
            "page_id": page["id"],
            "followers": metrics["followers"],
            "fans": metrics["fans"],
            **res,
        })
        status_report["totals"]["scanned"] += res["scanned_comments"]
        status_report["totals"]["replied"] += res["replied"]
        status_report["totals"]["moderated"] += res["moderated"]
        status_report["totals"]["skipped"] += res["skipped"]

    if args.execute:
        save_state(drive, replied_ids)
        if drive:
            _upsert_drive_json(drive, COMMENTS_FOLDER_ID, DRIVE_STATUS_FILENAME, status_report)
        sync_to_sheets(sheets, event_rows, status_report)

    print(f"\n[SOCIAL-V2 DONE] {json.dumps(status_report['totals'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
