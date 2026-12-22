#!/usr/bin/env python3
import os, sys, json, argparse, smtplib, urllib.request, urllib.parse
from email.mime.text import MIMEText
from datetime import datetime, timezone

def push_notification(title: str, message: str, level: str = "info", out_paths=None):
    now = datetime.now(timezone.utc).isoformat()
    entry = {"id": f"ntf_{int(datetime.now(timezone.utc).timestamp())}", "time": now, "level": level, "title": title, "message": message}
    for p in (out_paths or ["data/notifications.json", "docs/data/notifications.json"]):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        items = []
        if os.path.exists(p):
            try:
                items = json.load(open(p, encoding="utf-8")).get("items", [])
            except Exception:
                items = []
        items.insert(0, entry)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"updated_at": now, "items": items[:50]}, f, ensure_ascii=False, indent=2)

    # Telegram (neu co secrets TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID)
    tg_tok, tg_chat = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    if tg_tok and tg_chat:
        try:
            text = f"🔔 *{title}*\n{message}"
            url = f"https://api.telegram.org/bot{tg_tok}/sendMessage"
            data = urllib.parse.urlencode({"chat_id": tg_chat, "text": text, "parse_mode": "Markdown"}).encode()
            urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=15)
        except Exception as e:
            print("Telegram notify err:", e)

    # Email SMTP (neu co secrets SMTP_USER, SMTP_PASS, NOTIFY_EMAIL)
    # KCH_EMAIL_DISABLED_GUARD
    s_user, s_pass, to_mail = "", "", ""
    os.makedirs("logs", exist_ok=True)
    open("logs/ubuntu_app_notifications.jsonl", "a", encoding="utf-8").write(json.dumps({"src": "koncauhe_notify", "email_suppressed": True}, ensure_ascii=False) + "\n")
    if s_user and s_pass and to_mail:
        try:
            msg = MIMEText(message, "plain", "utf-8")
            msg["Subject"] = f"[KONCAUHE] {title}"
            msg["From"] = s_user
            msg["To"] = to_mail
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as srv:
                srv.login(s_user, s_pass)
                srv.sendmail(s_user, [to_mail], msg.as_string())
        except Exception as e:
            print("Email notify err:", e)
    print(f"[NOTIFY:{level.upper()}] {title} — {message}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--message", required=True)
    ap.add_argument("--level", default="info")
    a = ap.parse_args()
    push_notification(a.title, a.message, a.level)
