#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import datetime
import json
import os
import re
import unicodedata
import requests

ITEM_ID = os.environ.get("RECALL_ITEM_ID", "").strip()
TITLE = os.environ.get("RECALL_TITLE", "").strip()
REASON = os.environ.get("RECALL_REASON", "").strip()
CHANNELS = [c.strip().lower() for c in os.environ.get("RECALL_CHANNELS", "").split(",") if c.strip()]


def norm(s):
    s = unicodedata.normalize("NFC", str(s or "")).lower()
    s = re.sub(r"[\u2013\u2014\-|:_,.;!?()\[\]]+", " ", s)
    return " ".join(s.split())


def strip_parens(s):
    return re.sub(r"\([^)]*\)", " ", str(s or "")).strip()


def extract_ep_tags(s):
    n = norm(s)
    return set(re.findall(r"\b(kỳ|tập|chương|ep|episode)\s*(\d+)\b", n))


def title_matches(target_title, candidate_text):
    t_full = norm(target_title)
    t_clean = norm(strip_parens(target_title))
    c = norm(candidate_text)
    if not t_clean or not c:
        return False
    if t_full in c or t_clean in c:
        return True

    # Protect against deleting a different episode number
    t_eps = extract_ep_tags(target_title)
    c_eps = extract_ep_tags(candidate_text)
    if t_eps and c_eps and not (t_eps & c_eps):
        return False

    stop = {"của", "cho", "với", "các", "những", "trong", "phần", "full", "hd", "16", "9"}
    core_toks = [w for w in t_clean.split() if len(w) >= 2 and w not in stop]
    if not core_toks:
        return False

    # If episode tag (e.g. "kỳ 2") matches explicitly, require >= 2 shared core tokens (e.g. book/chapter words)
    if t_eps and (t_eps & c_eps):
        hits = sum(1 for w in core_toks if w in c)
        return hits >= 2

    # Otherwise require strong overlap (>= 65% of core tokens, minimum 3)
    hits = sum(1 for w in core_toks if w in c)
    return hits >= max(3, int(len(core_toks) * 0.65))


def fb_delete_id(obj_id, token):
    dr = requests.delete(
        f"https://graph.facebook.com/v19.0/{obj_id}",
        params={"access_token": token},
        timeout=20,
    )
    err = ""
    if dr.status_code >= 400:
        err = (dr.text or "")[:240]
    return {"id": obj_id, "http": dr.status_code, **({"error": err} if err else {})}


def recall_facebook_page(page_id, token, page_label):
    if not page_id or not token or not TITLE:
        return {"channel": page_label, "status": "skipped_no_token_or_id"}

    deleted = []
    seen = set()
    recent_preview = []
    try:
        # 1) Page Videos
        rv = requests.get(
            f"https://graph.facebook.com/v19.0/{page_id}/videos",
            params={"fields": "id,title,description,created_time", "limit": 30, "access_token": token},
            timeout=20,
        )
        v_list = rv.json().get("data", []) if rv.ok else []
        for v in v_list[:5]:
            recent_preview.append({"src": "videos", "id": v.get("id"), "text": (v.get("title") or v.get("description") or "")[:90]})
        for v in v_list:
            vid = v.get("id")
            text = f"{v.get('title', '')} {v.get('description', '')}"
            if vid and vid not in seen and title_matches(TITLE, text):
                seen.add(vid)
                res = fb_delete_id(vid, token)
                res["source"] = "videos"
                deleted.append(res)

        # 2) Page Video Reels
        rr = requests.get(
            f"https://graph.facebook.com/v19.0/{page_id}/video_reels",
            params={"fields": "id,description,created_time", "limit": 25, "access_token": token},
            timeout=20,
        )
        r_list = rr.json().get("data", []) if rr.ok else []
        for v in r_list[:3]:
            recent_preview.append({"src": "reels", "id": v.get("id"), "text": (v.get("description") or "")[:90]})
        for v in r_list:
            vid = v.get("id")
            text = v.get("description", "")
            if vid and vid not in seen and title_matches(TITLE, text):
                seen.add(vid)
                res = fb_delete_id(vid, token)
                res["source"] = "video_reels"
                deleted.append(res)

        # 3) Page Posts (fallback to object_id if post_id returns 403)
        rp = requests.get(
            f"https://graph.facebook.com/v19.0/{page_id}/posts",
            params={"fields": "id,object_id,message,created_time", "limit": 30, "access_token": token},
            timeout=20,
        )
        p_list = rp.json().get("data", []) if rp.ok else []
        for post in p_list:
            pid = post.get("id")
            oid = post.get("object_id")
            msg = post.get("message", "")
            if pid and title_matches(TITLE, msg):
                if oid and oid in seen:
                    continue
                res = fb_delete_id(pid, token)
                res["source"] = "posts"
                if res["http"] == 403 and oid and oid not in seen:
                    seen.add(oid)
                    res2 = fb_delete_id(oid, token)
                    res2["source"] = "post_object_id"
                    deleted.append(res2)
                deleted.append(res)

        out = {"channel": page_label, "status": "ok", "deleted": deleted}
        if not deleted:
            out["recent_preview"] = recent_preview[:5]
        return out
    except Exception as e:
        return {"channel": page_label, "status": "error", "error": str(e)}






def recall_facebook_exact_ids(raw_ids):
    """Chỉ xóa đúng các Facebook Video ID được chỉ định trên cả 2 Fanpage (không quét tiêu đề)."""
    fb_ids = [x.strip() for x in (raw_ids or "").split(",") if x.strip().isdigit() and len(x.strip()) >= 12]
    if not fb_ids:
        return []
    out = []
    for env_tok, label in [("FB_PAGE_TOKEN_KONCAUHE", "fb_koncauhe_exact"), ("FB_PAGE_TOKEN_DADONG", "fb_dadong_exact")]:
        tok = os.environ.get(env_tok, "").strip()
        if not tok:
            out.append({"channel": label, "status": "skipped_no_token"})
            continue
        deleted = []
        for fid in fb_ids:
            try:
                r = requests.delete(f"https://graph.facebook.com/v21.0/{fid}", params={"access_token": tok}, timeout=20)
                deleted.append({"id": fid, "http": r.status_code, "ok": r.status_code == 200})
            except Exception as e:
                deleted.append({"id": fid, "err": str(e)[:120]})
        out.append({"channel": label, "status": "ok", "deleted": deleted})
    return out

def recall_youtube_exact_ids(raw_ids):
    """Chỉ xóa đúng các Video ID được chỉ định trên cả 2 kênh YouTube (không quét tiêu đề)."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    yt_ids = [x.strip() for x in (raw_ids or "").split(",") if x.strip() and not x.strip().isdigit()]
    if not yt_ids:
        return []
    out = []
    for env_name, label in [("YT_TOKEN_JSON", "yt_channel_1"), ("YT_TOKEN_2_JSON", "yt_channel_2_giua_dai_ngan")]:
        raw_tok = os.environ.get(env_name, "").strip()
        if not raw_tok:
            out.append({"channel": label, "status": "skipped_no_token"})
            continue
        try:
            tok_data = json.loads(raw_tok)
            creds = Credentials.from_authorized_user_info(tok_data)
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            deleted = []
            for vid in yt_ids:
                try:
                    yt.videos().delete(id=vid).execute()
                    deleted.append({"video_id": vid, "status": "deleted"})
                except Exception as de:
                    deleted.append({"video_id": vid, "status": "skip_or_err", "msg": str(de)[:160]})
            out.append({"channel": label, "status": "ok", "deleted": deleted})
        except Exception as e:
            out.append({"channel": label, "status": "error", "error": str(e)[:200]})
    return out

def recall_youtube(channels):
    raw_tok = os.environ.get("YT_TOKEN_JSON", "").strip()
    if not raw_tok or not TITLE:
        return [{"channel": ch, "status": "skipped_no_yt_token"} for ch in channels]
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        info = json.loads(raw_tok)
        creds = Credentials.from_authorized_user_info(info)
        yt = build("youtube", "v3", credentials=creds)
        ch_resp = yt.channels().list(part="contentDetails", mine=True).execute()
        items = ch_resp.get("items", [])
        if not items:
            return [{"channel": ch, "status": "no_youtube_channel"} for ch in channels]
        uploads_pl = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl_resp = yt.playlistItems().list(part="snippet", playlistId=uploads_pl, maxResults=35).execute()
        deleted = []
        recent = []
        for it in pl_resp.get("items", []):
            sn = it.get("snippet", {})
            vid = sn.get("resourceId", {}).get("videoId")
            vtitle = sn.get("title", "")
            if len(recent) < 5:
                recent.append({"id": vid, "title": vtitle[:90]})
            if vid and title_matches(TITLE, vtitle):
                try:
                    yt.videos().delete(id=vid).execute()
                    deleted.append({"video_id": vid, "title": vtitle, "status": "deleted"})
                except Exception as de:
                    deleted.append({"video_id": vid, "title": vtitle, "status": "error", "error": str(de)[:200]})
        return [
            {"channel": ch, "status": "ok", "deleted": deleted, **({"recent_preview": recent} if not deleted else {})}
            for ch in channels
        ]
    except Exception as e:
        return [{"channel": ch, "status": "error", "error": str(e)[:240]} for ch in channels]


def main():
    print(f"[RECALL] Start exact-channel recall: id={ITEM_ID} | title={TITLE} | channels={CHANNELS} | reason={REASON}")
    # KCH_EXACT_ALL_MAIN_HOOK_V3
    if 'exact_all' in str(os.environ.get('RECALL_CHANNELS', '')).lower():
        _kch_run_exact_all_recall(os.environ.get('RECALL_ITEM_ID', ''))
        return
    # KCH_EXACT_ALL_DISPATCH_V2
    if 'exact_all' in CHANNELS:
        results.extend(recall_youtube_exact_ids(ITEM_ID))
        results.extend(recall_facebook_exact_ids(ITEM_ID))
        summary = []
        for r in results:
            dels = r.get('deleted') or []
            ok_c = sum(1 for x in dels if x.get('status') == 'deleted' or x.get('ok') is True)
            summary.append({'channel': r.get('channel'), 'ok': ok_c, 'total': len(dels), 'status': r.get('status')})
        print(f'[RECALL] EXACT_SUMMARY: {json.dumps(summary, ensure_ascii=False)}')
        return
    results = []
    if "fb_koncauhe" in CHANNELS:
        results.append(recall_facebook_page(os.environ.get("FB_PAGE_ID_KONCAUHE", ""), os.environ.get("FB_PAGE_TOKEN_KONCAUHE", ""), "fb_koncauhe"))
    if "fb_dadong" in CHANNELS:
        results.append(recall_facebook_page(os.environ.get("FB_PAGE_ID_DADONG", ""), os.environ.get("FB_PAGE_TOKEN_DADONG", ""), "fb_dadong"))

    yt_chs = [c for c in ("yt_main", "yt_shorts") if c in CHANNELS]
    if "exact_all" in CHANNELS:
        results.extend(recall_youtube_exact_ids(ITEM_ID))
        results.extend(recall_facebook_exact_ids(ITEM_ID))
    elif "yt_exact" in CHANNELS:
        results.extend(recall_youtube_exact_ids(ITEM_ID))
    elif yt_chs:
        results.extend(recall_youtube(yt_chs))

    for ch in ("ig_reels", "tiktok", "blogspot_main"):
        if ch in CHANNELS:
            results.append({"channel": ch, "status": "recorded_for_channel_recall", "title": TITLE})

    print("[RECALL] Results:", json.dumps(results, ensure_ascii=False))

    q_path = "social_recall_queue.json"
    if os.path.isfile(q_path):
        try:
            with open(q_path, "r", encoding="utf-8") as f:
                arr = json.load(f)
            if isinstance(arr, list):
                for x in arr:
                    if isinstance(x, dict) and (x.get("id") == ITEM_ID or norm(x.get("title")) == norm(TITLE)):
                        x["status"] = "executed_on_github"
                        x["executed_channels"] = CHANNELS
                        x["executed_at"] = datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"
                        x["results"] = results
                with open(q_path, "w", encoding="utf-8") as f:
                    json.dump(arr, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print("[WARN] Could not update social_recall_queue.json:", e)


if __name__ == "__main__":
    main()


# KCH_EXACT_ALL_HELPER_V2
def _kch_run_exact_all_recall(raw_item_id: str):
    import json as _json, os as _os, urllib.request as _ur, urllib.error as _ue, urllib.parse as _up
    FORBIDDEN_FB = {"1206117449254754", "1316484128206807"}
    tokens = [t.strip() for t in str(raw_item_id or "").split(",") if t.strip()]
    yt_list = [t[3:] for t in tokens if t.startswith("yt:")]
    fb_list = [t[3:] for t in tokens if t.startswith("fb:") and t[3:] not in FORBIDDEN_FB]

    stats = {"yt_del": 0, "yt_404": 0, "yt_err": 0, "fb_del": 0, "fb_404": 0, "fb_err": 0}

    # --- YouTube exact IDs across all YT tokens ---
    yt_clients = []
    if yt_list:
        from google.oauth2.credentials import Credentials as _Creds
        from googleapiclient.discovery import build as _build
        seen_yt = set()
        for k, v in _os.environ.items():
            if ("YT" in k.upper() or "YOUTUBE" in k.upper()) and "TOKEN" in k.upper() and v.strip().startswith("{"):
                if v in seen_yt:
                    continue
                seen_yt.add(v)
                try:
                    info = _json.loads(v)
                    creds = _Creds.from_authorized_user_info(info)
                    yt_clients.append((k, _build("youtube", "v3", credentials=creds)))
                except Exception as e:
                    print(f"[EXACT_YT] Token init fail {k}: {e}")
        print(f"[EXACT_YT] Loaded {len(yt_clients)} YT client(s) for {len(yt_list)} IDs")
        for vid in yt_list:
            deleted = False
            not_found = False
            last_err = ""
            for cname, yc in yt_clients:
                try:
                    yc.videos().delete(id=vid).execute()
                    print(f"[EXACT_YT] DELETED {vid} via {cname}")
                    deleted = True
                    break
                except Exception as e:
                    es = str(e)
                    if "404" in es or "videoNotFound" in es:
                        not_found = True
                    else:
                        last_err = f"{cname}:{es[:120]}"
            if deleted:
                stats["yt_del"] += 1
            elif not_found and not last_err:
                stats["yt_404"] += 1
            else:
                stats["yt_err"] += 1
                print(f"[EXACT_YT] ERR {vid}: {last_err or 'no_client'}")

    # --- Facebook exact IDs across all FB page tokens ---
    fb_tokens = []
    if fb_list:
        seen_fb = set()
        for k, v in _os.environ.items():
            ku = k.upper()
            if "FB" in ku and "TOKEN" in ku and v.strip() and len(v.strip()) > 20:
                tv = v.strip()
                if tv not in seen_fb:
                    seen_fb.add(tv)
                    fb_tokens.append((k, tv))
        print(f"[EXACT_FB] Loaded {len(fb_tokens)} FB token(s) for {len(fb_list)} IDs")
        for vid in fb_list:
            deleted = False
            not_found = False
            last_err = ""
            for tname, tok in fb_tokens:
                url = f"https://graph.facebook.com/v19.0/{vid}?access_token={_up.quote(tok)}"
                req = _ur.Request(url, method="DELETE")
                try:
                    with _ur.urlopen(req, timeout=20) as resp:
                        body = resp.read().decode("utf-8", errors="ignore")
                        if "true" in body.lower() or resp.status == 200:
                            print(f"[EXACT_FB] DELETED {vid} via {tname}")
                            deleted = True
                            break
                except _ue.HTTPError as he:
                    eb = he.read().decode("utf-8", errors="ignore")
                    if he.code == 404 or '"code":100' in eb or "does not exist" in eb.lower() or "unsupported delete" in eb.lower():
                        not_found = True
                    else:
                        last_err = f"{tname}:HTTP{he.code}:{eb[:120]}"
                except Exception as e:
                    last_err = f"{tname}:{str(e)[:120]}"
            if deleted:
                stats["fb_del"] += 1
            elif not_found and not last_err:
                stats["fb_404"] += 1
            else:
                stats["fb_err"] += 1
                print(f"[EXACT_FB] ERR {vid}: {last_err or 'no_token'}")

    print(f"EXACT_SUMMARY: yt_del={stats['yt_del']} yt_404={stats['yt_404']} yt_err={stats['yt_err']} | fb_del={stats['fb_del']} fb_404={stats['fb_404']} fb_err={stats['fb_err']}")
    return stats
