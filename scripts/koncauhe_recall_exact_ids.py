#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

"""KONCAUHE Exact-ID Social Recall (YouTube + Facebook Videos/Reels/Posts)."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request


def http_req(method, url, data=None, headers=None):
    hdrs = dict(headers or {})
    body = None
    if data is not None:
        if isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
        elif isinstance(data, str):
            body = data.encode("utf-8")
        else:
            body = data
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        return e.code, raw
    except Exception as e:
        return 0, str(e)


def recall_youtube(yt_id):
    if not yt_id:
        return
    for env_key in ("YOUTUBE_TOKEN_JSON", "YOUTUBE_TOKEN_2_JSON"):
        raw = (os.getenv(env_key) or "").strip()
        if not raw:
            continue
        try:
            tok = json.loads(raw)
        except Exception as e:
            print(f"[YT ERR] {env_key} invalid JSON: {e}")
            continue
        access_token = tok.get("token") or tok.get("access_token") or ""
        if tok.get("refresh_token") and tok.get("client_id") and tok.get("client_secret"):
            st, body = http_req(
                "POST",
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": tok["client_id"],
                    "client_secret": tok["client_secret"],
                    "refresh_token": tok["refresh_token"],
                    "grant_type": "refresh_token",
                },
            )
            if st == 200:
                access_token = json.loads(body).get("access_token", access_token)
        if not access_token:
            print(f"[YT ERR] {env_key} missing access_token")
            continue
        st, body = http_req(
            "DELETE",
            f"https://www.googleapis.com/youtube/v3/videos?id={urllib.parse.quote(yt_id)}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        print(f"[YT] {env_key} {yt_id} -> HTTP {st}: {body[:240]}")
        if st in (200, 204):
            return


def fb_graph(method, path, token, params=None, data=None):
    q = dict(params or {})
    q["access_token"] = token
    url = f"https://graph.facebook.com/v21.0/{path.lstrip('/')}?{urllib.parse.urlencode(q)}"
    return http_req(method, url, data=data)


def recall_facebook_exact(label, video_id, token):
    if not video_id:
        return
    if not token:
        print(f"[FB SKIP] {label} {video_id} -> missing page token")
        return

    st_me, body_me = fb_graph("GET", "me", token, {"fields": "id,name"})
    page_id = ""
    if st_me == 200:
        me = json.loads(body_me)
        page_id = str(me.get("id") or "")
        print(f"[FB ME] {label} -> id={page_id} name={me.get('name')}")
    else:
        print(f"[FB ME ERR] {label} -> HTTP {st_me}: {body_me[:240]}")

    candidates = []
    def add_cand(cid):
        cid = str(cid or "").strip()
        if cid and cid not in candidates:
            candidates.append(cid)

    # 1) Inspect exact video_id metadata
    st_v, body_v = fb_graph("GET", video_id, token, {"fields": "id,post_id,permalink_url,published,status"})
    print(f"[FB INSPECT] {label} {video_id} -> HTTP {st_v}: {body_v[:300]}")
    if st_v == 200:
        info = json.loads(body_v)
        post_id = str(info.get("post_id") or "")
        if post_id:
            add_cand(post_id)
            if page_id and "_" not in post_id:
                add_cand(f"{page_id}_{post_id}")

    # 2) Scan page published_posts & video_reels strictly matching exact video_id
    if page_id:
        st_p, body_p = fb_graph(
            "GET",
            f"{page_id}/published_posts",
            token,
            {"fields": "id,attachments{target{id}}", "limit": "50"},
        )
        if st_p == 200:
            for item in json.loads(body_p).get("data", []):
                pid = str(item.get("id") or "")
                atts = (item.get("attachments") or {}).get("data") or []
                matched = pid.endswith(f"_{video_id}")
                for a in atts:
                    tid = str(((a.get("target") or {}).get("id")) or "")
                    if tid == video_id:
                        matched = True
                if matched:
                    print(f"[FB MATCH POST] {label} video={video_id} -> post_id={pid}")
                    add_cand(pid)
        else:
            print(f"[FB POSTS LIST] {label} -> HTTP {st_p}: {body_p[:200]}")

        st_r, body_r = fb_graph(
            "GET",
            f"{page_id}/video_reels",
            token,
            {"fields": "id,post_id,permalink_url", "limit": "50"},
        )
        if st_r == 200:
            for item in json.loads(body_r).get("data", []):
                if str(item.get("id") or "") == video_id:
                    rpid = str(item.get("post_id") or "")
                    print(f"[FB MATCH REEL] {label} video={video_id} -> post_id={rpid}")
                    if rpid:
                        add_cand(rpid)
                        if "_" not in rpid:
                            add_cand(f"{page_id}_{rpid}")
        else:
            print(f"[FB REELS LIST] {label} -> HTTP {st_r}: {body_r[:200]}")

    if page_id:
        add_cand(f"{page_id}_{video_id}")
    add_cand(video_id)

    # 3) Attempt exact DELETE on resolved post/video IDs
    for cid in candidates:
        st_d, body_d = fb_graph("DELETE", cid, token)
        print(f"[FB DELETE] {label} {cid} -> HTTP {st_d}: {body_d[:240]}")
        if st_d == 200:
            print(f"[FB OK DELETED] {label} video={video_id} via {cid}")
            return

    # 4) Fallback: unpublish (published=false) on resolved post/video IDs
    for cid in candidates:
        st_u, body_u = fb_graph("POST", cid, token, data={"published": "false"})
        print(f"[FB UNPUBLISH] {label} {cid} -> HTTP {st_u}: {body_u[:240]}")
        if st_u == 200:
            print(f"[FB OK UNPUBLISHED] {label} video={video_id} via {cid}")
            return

    print(f"[FB FINAL FAIL] {label} video={video_id} candidates={candidates}")


def main():
    import re
    split_ids = lambda raw: list(dict.fromkeys(x.strip() for x in re.split(r"[\s,;]+", raw or "") if x.strip()))
    yt_ids = split_ids(os.getenv("YOUTUBE_ID"))
    fb_kch_ids = split_ids(os.getenv("FB_KCH_ID"))
    fb_dd_ids = split_ids(os.getenv("FB_DD_ID"))
    reason = (os.getenv("RECALL_REASON") or "EXACT_ID_RECALL").strip()
    print(f"STRICT_EXACT_ID_ONLY=true | REASON={reason} | YT={len(yt_ids)} FB_KCH={len(fb_kch_ids)} FB_DD={len(fb_dd_ids)}")
    for yid in yt_ids:
        recall_youtube(yid)
    tok_kch = (os.getenv("FB_PAGE_ACCESS_TOKEN") or os.getenv("FB_ACCESS_TOKEN") or "").strip()
    tok_dd = (os.getenv("FB_PAGE_2_ACCESS_TOKEN") or os.getenv("FB_PAGE_ACCESS_TOKEN_2") or "").strip()
    for kid in fb_kch_ids:
        recall_facebook_exact("Kon Cau He", kid, tok_kch)
    for did in fb_dd_ids:
        recall_facebook_exact("DA DONG", did, tok_dd)


if __name__ == "__main__":
    main()
