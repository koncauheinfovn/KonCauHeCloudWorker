
KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    s = "" if text is None else str(text)
    if "Minh bạch nguồn AI" in s or "containsSyntheticMedia" in s:
        return s
    return (s.rstrip() + "\n\n" + KCH_AI_DISCLOSURE_LINE).strip()

import json, os, re, subprocess, urllib.parse, urllib.request
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

ROOT = Path("/home/its/KonCauHeAuto")

FULL_TITLE = "Justin Martyr và Hạt giống Lời — Học thuyết Logos Spermatikos | KONCAUHE.INFO.VN"
SHORT_TITLE = "🎧🔥 Justin Martyr và Hạt giống Lời — Học thuyết Logos Spermatikos #Shorts"

TAGS = [
    "Justin Martyr", "Hạt giống Lời", "Logos Spermatikos", "Semina Verbi",
    "Giáo phụ sơ khai", "Thần học Công giáo", "Triết học cổ đại",
    "Công đồng Vatican II", "Đối thoại liên tôn", "Hội nhập văn hóa",
    "KonCauHe", "koncauhe.info.vn",
]

CORE_BODY = """✨ Justin Martyr và Hạt giống Lời: Cầu nối giữa Lý trí Nhân loại và Ánh sáng Mặc khải

Trong lịch sử tư tưởng Kitô giáo thế kỷ thứ II, Thánh Justinô Tử Đạo (Justin Martyr) là vị triết gia khoác áo choàng pallium đã mở ra một chân trời đối thoại phi thường: học thuyết Logos Spermatikos — Hạt giống Lời.

Kính mời quý khán thính giả cùng bước vào hành trình khám phá:
• Con đường tầm đạo của Justin qua các trường phái Khắc kỷ, Tiêu dao, Pythagoras, Platon và cuộc gặp gỡ định mệnh bên bờ biển Êphêsô.
• Ý nghĩa sâu xa của học thuyết Hạt giống Lời dựa trên Lời tựa Tin Mừng Thánh Gioan: mọi chân lý đích thực ở bất cứ nền văn minh nào đều phản chiếu ánh sáng của Ngôi Lời duy nhất.
• Chứng tá tử đạo can đảm tại Rôma năm 165 và sức sống ngàn năm của tư tưởng Semina Verbi trong Sắc lệnh Ad Gentes, Hiến chế Lumen Gentium và Tuyên ngôn Nostra Aetate của Công đồng Vatican II.

💬 Quý khán thính giả tâm đắc nhất điều gì trong tư tưởng đối thoại của Justin Martyr? Hãy chia sẻ suy nghĩ của mình bên dưới phần bình luận, nhấn thích, đăng ký kênh và lan tỏa chuyên đề này đến bạn bè nhé!

🌐 Khám phá thêm nhiều chuyên đề nghiên cứu tại: https://koncauhe.info.vn"""

VIRAL_TAGS_VN_INTL = (
    "#JustinMartyr #HatGiongLoi #LogosSpermatikos #SeminaVerbi #ThanHocGiaoPhu "
    "#TrietHocCoDai #CongDongVaticanII #DoiThoaiLienTon #HoiNhapVanHoa #KonCauHe "
    "#Patristics #EarlyChristianity #ChristianPhilosophy #Theology #DialogueOfCultures"
)

FB_DESC = f"#JustinMartyr #HatGiongLoi #LogosSpermatikos\n\n{CORE_BODY}\n\n{VIRAL_TAGS_VN_INTL}"
YT_FULL_DESC = f"{CORE_BODY}\n\n{VIRAL_TAGS_VN_INTL}"

def make_short_desc(full_url: str) -> str:
    return (
        f"▶️ Xem trọn bộ video đầy đủ tại đây: {full_url}\n\n"
        f"{CORE_BODY}\n\n"
        f"#Shorts #YouTubeShorts {VIRAL_TAGS_VN_INTL}"
    )

def load_yt(tok_name: str):
    p = ROOT / tok_name
    if not p.exists():
        raise FileNotFoundError(f"Missing {p}")
    creds = Credentials.from_authorized_user_file(str(p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        p.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)

def update_yt_video(yt, vid: str, title: str, desc: str, tags: list[str], label: str):
    cur = yt.videos().list(part="snippet", id=vid).execute()
    items = cur.get("items") or []
    if not items:
        print(f"{label}_ERR: video {vid} not found")
        return
    sn = items[0]["snippet"]
    body = {
        "id": vid,
        "snippet": {
            "title": title[:100],
            "description": _kch_with_ai_disclosure(desc[:4900]),
            "tags": tags[:25],
            "categoryId": sn.get("categoryId") or "27",
        },
    }
    yt.videos().update(part="snippet", body=body).execute()
    print(f"{label}_OK: {vid} -> {title[:80]}")

# 1. Update YouTube Channel 1 (Truyện cổ)
try:
    yt1 = load_yt("token_youtube.json")
    update_yt_video(yt1, "RrJKuCjib44", FULL_TITLE, YT_FULL_DESC, TAGS, "YT1_FULL")
    update_yt_video(yt1, "71CVervsOPk", SHORT_TITLE, make_short_desc("https://youtu.be/RrJKuCjib44"), TAGS + ["Shorts", "YouTubeShorts"], "YT1_SHORT")
except Exception as e:
    print("YT1_ERR:", e)

# 2. Update YouTube Channel 2 (Giữa Đại Ngàn)
try:
    yt2 = load_yt("token_youtube_2.json")
    update_yt_video(yt2, "H55jmYrcyEA", FULL_TITLE, YT_FULL_DESC, TAGS, "YT2_FULL")
    update_yt_video(yt2, "Edd6afOToKM", SHORT_TITLE, make_short_desc("https://youtu.be/H55jmYrcyEA"), TAGS + ["Shorts", "YouTubeShorts"], "YT2_SHORT")
except Exception as e:
    print("YT2_ERR:", e)

# 3. Find local Facebook Page Tokens & update both Facebook videos
def find_fb_tokens() -> dict[str, str]:
    found = {}
    cand_files = [
        ROOT / ".env", ROOT / "data/.env", ROOT / "fb_tokens.json",
        ROOT / "data/fb_tokens.json", ROOT / "KONCAUHE_CONTROL_CONFIG.json",
        ROOT / "data/social_tokens.json", ROOT / "config.json",
    ]
    for p in cand_files:
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for pid, key_hint in [("1316484128206807", "koncauhe"), ("1206117449254754", "dadong")]:
            if pid in found:
                continue
            m = re.search(rf"{pid}[^\n]{{0,120}}(EAA[A-Za-z0-9]{{40,}})", txt)
            if m:
                found[pid] = m.group(1)
        if p.suffix == ".json":
            try:
                data = json.loads(txt)
                def walk(obj):
                    if isinstance(obj, dict):
                        pid = str(obj.get("page_id") or obj.get("id") or "")
                        tok = str(obj.get("access_token") or obj.get("token") or obj.get("page_token") or "")
                        if pid in ("1316484128206807", "1206117449254754") and tok.startswith("EAA"):
                            found.setdefault(pid, tok)
                        for v in obj.values():
                            walk(v)
                    elif isinstance(obj, list):
                        for v in obj:
                            walk(v)
                walk(data)
            except Exception:
                pass
    for env_k, pid in [("FB_TOKEN_KONCAUHE", "1316484128206807"), ("FB_PAGE_TOKEN_1", "1316484128206807"), ("FB_TOKEN_DADONG", "1206117449254754"), ("FB_PAGE_TOKEN_2", "1206117449254754")]:
        if os.environ.get(env_k) and pid not in found:
            found[pid] = os.environ[env_k].strip()
    return found

fb_tokens = find_fb_tokens()
for label, pid, vid in [
    ("FB_KONCAUHE", "1316484128206807", "1748292733574152"),
    ("FB_DADONG", "1206117449254754", "1188140560336428"),
]:
    tok = fb_tokens.get(pid)
    if not tok:
        print(f"{label}_SKIP: local page token not found (stored in GitHub Secrets only)")
        continue
    try:
        data = urllib.parse.urlencode({
            "title": "✨ Justin Martyr và Hạt giống Lời — Học thuyết Logos Spermatikos",
            "description": _kch_with_ai_disclosure(FB_DESC),
            "access_token": tok,
        }).encode("utf-8")
        req = urllib.request.Request(f"https://graph.facebook.com/v21.0/{vid}", data=data, method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            print(f"{label}_OK: {vid} -> {resp.read().decode('utf-8', errors='ignore')}")
    except Exception as e:
        print(f"{label}_ERR: {e}")

# 4. Push reusable script to origin/main
def sh(cmd, check=True):
    r = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"CMD FAILED: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return (r.stdout + "\n" + r.stderr).strip()

sh(["git", "add", "scripts/force_sync_published_post.py"], check=False)
if sh(["git", "diff", "--cached", "--name-only"], check=False):
    sh(["git", "commit", "-m", "feat(social): add force_sync_published_post.py to update published YT/Shorts/FB metadata"])
    sh(["git", "pull", "--rebase", "--autostash", "origin", "main"])
    sh(["git", "push", "origin", "main"])
    print("GIT_PUSH_OK:", sh(["git", "rev-parse", "--short", "HEAD"]))
