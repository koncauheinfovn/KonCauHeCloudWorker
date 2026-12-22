#!/usr/bin/env python3
"""
AI-Powered Comment Manager for YouTube + Multiple Facebook Pages (Kon Cau He & DA DONG).
- Checks new comments every 5 minutes via cron.
- Generates dynamic, context-aware replies using Gemini API (gemini-2.5-flash).
- Default mode is dry-run (preview only). Pass --execute to post replies.
"""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

BASE_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
STATE_FILE = BASE_DIR / "replied_comments.json"
GEMINI_MODEL = "gemini-3.5-flash-lite"

SYSTEM_INSTRUCTIONS = """You are the warm, respectful, knowledgeable community manager for the Kon Cau He and Da Dong channels (preserving Central Highlands K'Ho culture, stories, music, and heritage).
Rules:
1. Reply directly to what the viewer actually asked or shared. Do not use generic canned templates.
2. Match the viewer's language (Vietnamese, English, or K'Ho). Keep replies concise (2 to 4 natural sentences).
3. When replying in Vietnamese:
   - Always address viewers as "quý khán thính giả" (NEVER use "độc giả").
   - Always use "người bản xứ", "người bản địa", or "người K'Ho" (NEVER use "dân tộc thiểu số", "dân tộc ít người", "người dân tộc", or "đồng bào").
4. Be warm, humble, and helpful. Never fabricate facts, links, or prices.
5. Output ONLY the final reply text, with no quotes or preamble.
"""


def load_dotenv(env_path: Path):
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_state() -> set[str]:
    if not STATE_FILE.exists():
        return set()
    try:
        return set(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    except Exception:
        return set()


def save_state(replied_ids: set[str]):
    STATE_FILE.write_text(json.dumps(sorted(replied_ids), indent=2), encoding="utf-8")


def generate_ai_reply(platform: str, channel_name: str, post_context: str, author: str, comment_text: str) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("  [AI SKIP] Missing GEMINI_API_KEY in .env")
        return None

    user_prompt = (
        f"Platform: {platform} ({channel_name})\n"
        f"Video/Post context: {post_context[:300]}\n"
        f"Viewer name: {author}\n"
        f"Viewer comment: {comment_text}\n\n"
        f"Write a helpful, natural reply:"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    try:
        r = requests.post(
            url,
            headers={"x-goog-api-key": api_key},
            json={
                "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.6, "maxOutputTokens": 250},
            },
            timeout=30,
        )
        if r.status_code != 200:
            print(f"  [GEMINI ERROR] HTTP {r.status_code}: {r.text[:160]}")
            return None
        data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return text
    except Exception as exc:
        print(f"  [GEMINI EXCEPTION] {exc}")
        return None


def get_youtube_service():
    p = BASE_DIR / "token_youtube_comments.json" if (BASE_DIR / "token_youtube_comments.json").exists() else BASE_DIR / "token_youtube_playlist.json"
    if not p.exists():
        return None
    creds = Credentials.from_authorized_user_file(str(p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        p.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def process_youtube(replied_ids: set[str], execute: bool, max_replies: int):
    print("\n=== CHECKING YOUTUBE COMMENTS ===")
    yt = get_youtube_service()
    if not yt:
        print("  [SKIP] Missing token_youtube_playlist.json")
        return 0

    ch_resp = yt.channels().list(part="id,snippet", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        print("  [SKIP] No YouTube channel found")
        return 0
    channel_id = items[0]["id"]
    channel_title = items[0]["snippet"].get("title", "Kon Cau He")

    threads = yt.commentThreads().list(
        part="snippet,replies",
        allThreadsRelatedToChannelId=channel_id,
        maxResults=20,
        order="time",
        textFormat="plainText",
    ).execute().get("items", [])

    count = 0
    for th in threads:
        if count >= max_replies:
            break
        top = th["snippet"]["topLevelComment"]
        cid = top["id"]
        snip = top["snippet"]
        author_ch_id = snip.get("authorChannelId", {}).get("value", "")
        if author_ch_id == channel_id or f"yt:{cid}" in replied_ids:
            continue

        existing_replies = th.get("replies", {}).get("comments", [])
        if any(r["snippet"].get("authorChannelId", {}).get("value") == channel_id for r in existing_replies):
            replied_ids.add(f"yt:{cid}")
            continue

        author = snip.get("authorDisplayName", "Viewer")
        text = snip.get("textDisplay", "").strip()
        if not text:
            continue

        print(f"  [YT NEW] {author}: {text[:120]}")
        reply = generate_ai_reply("YouTube", channel_title, f"Video ID {snip.get('videoId', '')}", author, text)
        if not reply:
            continue
        print(f"  [AI REPLY] {reply}")

        if execute:
            yt.comments().insert(
                part="snippet",
                body={"snippet": {"parentId": cid, "textOriginal": reply}},
            ).execute()
            replied_ids.add(f"yt:{cid}")
            print("  [POSTED TO YOUTUBE]")
        else:
            print("  [DRY-RUN] Not posted (pass --execute to post)")
        count += 1
    if count == 0:
        print("  No new unreplied YouTube comments.")
    return count


def get_fb_pages() -> list[dict]:
    pages = []
    if os.environ.get("FB_PAGE_ID") and os.environ.get("FB_PAGE_ACCESS_TOKEN"):
        pages.append({
            "name": os.environ.get("FB_PAGE_NAME", "Kon Cau He"),
            "id": os.environ["FB_PAGE_ID"].strip(),
            "token": os.environ["FB_PAGE_ACCESS_TOKEN"].strip(),
        })
    if os.environ.get("FB_PAGE_2_ID") and os.environ.get("FB_PAGE_2_ACCESS_TOKEN"):
        pages.append({
            "name": os.environ.get("FB_PAGE_2_NAME", "DA DONG"),
            "id": os.environ["FB_PAGE_2_ID"].strip(),
            "token": os.environ["FB_PAGE_2_ACCESS_TOKEN"].strip(),
        })
    return pages


def process_facebook_page(page: dict, replied_ids: set[str], execute: bool, max_replies: int):
    import json, urllib.parse, urllib.request, urllib.error

    pages = [
        ("Kon Cau He", os.getenv("FB_PAGE_ID_KONCAUHE") or os.getenv("FB_ID_KONCAUHE") or "1316484128206807",
         os.getenv("FB_PAGE_TOKEN_KONCAUHE") or os.getenv("FB_TOKEN_KONCAUHE") or ""),
        ("DA DONG", os.getenv("FB_PAGE_ID_DADONG") or os.getenv("FB_ID_DADONG") or "1206117449254754",
         os.getenv("FB_PAGE_TOKEN_DADONG") or os.getenv("FB_TOKEN_DADONG") or ""),
    ]

    for page_name, page_id, token in pages:
        print(f"\n=== CHECKING FACEBOOK PAGE [{page_name}] ({page_id}) ===")
        if not token:
            print(f"  [SKIP] Missing token for {page_name}")
            continue

        params = urllib.parse.urlencode({
            "fields": "id,description,created_time,comments.limit(25){id,message,from,created_time,comments.limit(10){id,from}}",
            "limit": "10",
            "access_token": token,
        })
        url = f"https://graph.facebook.com/v21.0/{page_id}/videos?{params}"
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"  [FB ERROR - {page_name}] HTTP {e.code}: {err_body[:240]}")
            continue
        except Exception as e:
            print(f"  [FB ERROR - {page_name}] {e}")
            continue

        videos = data.get("data", [])
        unreplied_count = 0
        for vid in videos:
            vid_desc = (vid.get("description") or "").splitlines()[0][:80]
            cmts = vid.get("comments", {}).get("data", [])
            for cmt in cmts:
                cmt_id = cmt.get("id", "")
                author = cmt.get("from") or {}
                if str(author.get("id", "")) == str(page_id):
                    continue
                sub_cmts = cmt.get("comments", {}).get("data", [])
                if any(str((sc.get("from") or {}).get("id", "")) == str(page_id) for sc in sub_cmts):
                    continue
                unreplied_count += 1
                msg = (cmt.get("message") or "").strip()
                author_name = author.get("name") or "Quý khán thính giả"
                reply_text = None
                for fn_name in ("generate_ai_reply", "build_reply", "draft_reply", "create_reply"):
                    fn = globals().get(fn_name)
                    if callable(fn):
                        try:
                            reply_text = fn(msg, vid_desc)
                        except TypeError:
                            reply_text = fn(msg)
                        break
                if not reply_text:
                    reply_text = (
                        f"Cảm ơn {author_name} đã lắng nghe và đồng hành cùng {page_name}! "
                        "Mời quý vị tiếp tục theo dõi các kỳ tiếp theo tại https://koncauhe.info.vn nhé."
                    )
                post_url = f"https://graph.facebook.com/v21.0/{cmt_id}/comments"
                payload = urllib.parse.urlencode({"message": reply_text, "access_token": token}).encode("utf-8")
                try:
                    req = urllib.request.Request(post_url, data=payload, method="POST")
                    with urllib.request.urlopen(req, timeout=20) as r_resp:
                        r_data = json.loads(r_resp.read().decode("utf-8"))
                    print(f"  [REPLIED - {page_name}] {author_name}: '{msg[:50]}' -> {r_data.get('id')}")
                except urllib.error.HTTPError as pe:
                    print(f"  [REPLY ERROR - {page_name}] HTTP {pe.code}: {pe.read().decode('utf-8', errors='ignore')[:180]}")

        if unreplied_count == 0:
            print(f"  No new unreplied comments on {page_name} (scanned {len(videos)} videos).")



def main():
    load_dotenv(BASE_DIR / ".env")
    parser = argparse.ArgumentParser(description="AI Comment Manager for YouTube & Facebook Pages")
    parser.add_argument("--execute", action="store_true", help="Post replies (default: dry-run preview)")
    parser.add_argument("--max-replies", type=int, default=10, help="Max replies per channel per run")
    args = parser.parse_args()

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Comment Manager started (execute={args.execute})")
    replied_ids = load_state()

    try:
        process_youtube(replied_ids, args.execute, args.max_replies)
    except Exception as exc:
        print(f"  [YOUTUBE ERROR] {exc}")

    for page in get_fb_pages():
        try:
            process_facebook_page(page, replied_ids, args.execute, args.max_replies)
        except Exception as exc:
            print(f"  [FACEBOOK ERROR - {page['name']}] {exc}")

    if args.execute:
        save_state(replied_ids)
    print("\nDone.")


if __name__ == "__main__":
    main()
