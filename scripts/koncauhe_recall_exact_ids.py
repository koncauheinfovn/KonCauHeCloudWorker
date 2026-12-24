#!/usr/bin/env python3
import json, os, urllib.error, urllib.parse, urllib.request

def refresh_yt_token(raw_json):
    d = json.loads(raw_json)
    if d.get("refresh_token") and d.get("client_id") and d.get("client_secret"):
        data = urllib.parse.urlencode({
            "client_id": d["client_id"],
            "client_secret": d["client_secret"],
            "refresh_token": d["refresh_token"],
            "grant_type": "refresh_token",
        }).encode()
        req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())["access_token"]
    return d.get("token") or d.get("access_token", "")

def delete_yt(vid):
    if not vid:
        return
    for env_k in ("YOUTUBE_TOKEN_JSON", "YOUTUBE_TOKEN_2_JSON"):
        raw = os.environ.get(env_k, "").strip()
        if not raw:
            continue
        try:
            tok = refresh_yt_token(raw)
            req = urllib.request.Request(
                f"https://www.googleapis.com/youtube/v3/videos?id={urllib.parse.quote(vid)}",
                headers={"Authorization": f"Bearer {tok}"},
                method="DELETE",
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                print(f"[YT OK] {env_k} deleted {vid} -> HTTP {r.status}")
                return
        except urllib.error.HTTPError as e:
            print(f"[YT WARN] {env_k} {vid} -> HTTP {e.code}: {e.read().decode()[:200]}")

def delete_fb(label, vid, env_keys):
    if not vid:
        return
    tok = next((os.environ.get(k, "").strip() for k in env_keys if os.environ.get(k, "").strip()), "")
    if not tok:
        print(f"[FB SKIP] {label} missing token for {vid}")
        return
    url = f"https://graph.facebook.com/v21.0/{urllib.parse.quote(vid)}?access_token={urllib.parse.quote(tok)}"
    req = urllib.request.Request(url, method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"[FB OK] {label} deleted {vid} -> HTTP {r.status} {r.read().decode()[:120]}")
    except urllib.error.HTTPError as e:
        print(f"[FB ERR] {label} {vid} -> HTTP {e.code}: {e.read().decode()[:200]}")

if __name__ == "__main__":
    print("STRICT_EXACT_ID_ONLY=true | REASON=", os.environ.get("RECALL_REASON", "EXACT_ID_RECALL"))
    delete_yt(os.environ.get("YOUTUBE_ID", "").strip())
    delete_fb("Kon Cau He", os.environ.get("FB_KCH_ID", "").strip(), ("FB_PAGE_ACCESS_TOKEN", "FB_ACCESS_TOKEN"))
    delete_fb("DA DONG", os.environ.get("FB_DD_ID", "").strip(), ("FB_PAGE_2_ACCESS_TOKEN", "FB_PAGE_ACCESS_TOKEN_2"))
