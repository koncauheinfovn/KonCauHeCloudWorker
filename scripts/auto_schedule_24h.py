#!/usr/bin/env python3
"""KONCAUHE Auto-Scheduler 24h — 16 evenly spaced slots/day (every 90m)."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

ROOT = Path("/home/its/KonCauHeAuto")
BOOK_STATE = ROOT / "active_book_state.json"
KARAOKE_STATE = ROOT / "data" / "karaoke_state.json"
HASH_FILE = ROOT / "data" / ".auto_schedule_last_hash"
LIVE_JSON = ROOT / "data" / "schedule_sheet_live.json"
TOKEN_PATH = ROOT / "token_drive_sheets.json"
SYNC_PY = ROOT / "scripts" / "sync_schedule_sheets_github.py"

SHEET_ID = "1vO-Y7GUyNph0QgjILYoZDigaBiM1XwCwqZKXfvyHskc"
TAB_NAME = "Hàng Đợi Xuất Bản"

# 16 khung giờ chia đều 24h (90 phút/slot)
SLOTS_24H = [
    "00:00", "01:30", "03:00", "04:30",
    "06:00", "07:30", "09:00", "10:30",
    "12:00", "13:30", "15:00", "16:30",
    "18:00", "19:30", "21:00", "22:30",
]
DEFAULT_KARAOKE_HOURS = [
    "01:30", "04:30", "07:30", "10:30",
    "13:30", "16:30", "19:30", "22:30",
]


def compute_signature(b_state: dict, k_state: dict, today_str: str) -> str:
    payload = {
        "mode": "16slots_90m",
        "today": today_str,
        "book": b_state.get("active_book_title") or b_state.get("book_title") or b_state.get("title"),
        "ep_done": b_state.get("episode") or b_state.get("current_episode") or 0,
        "ep_next": b_state.get("next_episode") or 0,
        "k_series": k_state.get("series"),
        "k_done": k_state.get("last_done_bai", 0),
        "k_next": k_state.get("next_bai", 1),
        "k_hours": k_state.get("slot_hours_24h", DEFAULT_KARAOKE_HOURS),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_rows(b_state: dict, k_state: dict, now: datetime) -> list:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    now_hm = now.strftime("%H:%M")
    n_slots = len(SLOTS_24H)

    book_title = (
        b_state.get("active_book_title")
        or b_state.get("book_title")
        or b_state.get("title")
        or "Điều Cha Ông Không Thể Ngờ Tới"
    )
    ep_done = int(b_state.get("episode") or b_state.get("current_episode") or 3)
    toc_list = b_state.get("all_chapters") or b_state.get("toc_entries") or []
    toc_map = {}
    for idx, ch in enumerate(toc_list, start=1):
        if isinstance(ch, dict):
            t = ch.get("title") or ch.get("heading") or ch.get("name") or ch.get("chapter_title") or f"Kỳ {idx:02d}"
            toc_map[idx] = str(t).strip()
        elif isinstance(ch, str):
            toc_map[idx] = ch.strip()
    total_kys = max(len(toc_map), 47)

    k_series = k_state.get("series") or "Jơngrơ Yàng – Ca Tụng Chúa (Tập 3)"
    k_hours = set(k_state.get("slot_hours_24h") or DEFAULT_KARAOKE_HOURS)
    k_slot_idxs = {i for i, h in enumerate(SLOTS_24H) if h in k_hours}
    k_done_items = k_state.get("done_items") or []
    next_bai = int(k_state.get("next_bai") or (len(k_done_items) + 1))

    rows = []

    # 1) Audio Story đã hoàn tất (Kỳ 01..ep_done)
    for ky_n in range(1, ep_done + 1):
        raw_ch = toc_map.get(ky_n, f"Kỳ {ky_n:02d}")
        full_title = raw_ch if book_title.lower() in raw_ch.lower() else f"Kỳ {ky_n:02d}. {book_title} — {raw_ch}"
        s_idx = ((ky_n - 1) * 2) % n_slots
        rows.append([
            (today - timedelta(days=1)).strftime("%d/%m/%Y"),
            "Truyện Kể Âm Thanh",
            f"Kỳ {ky_n:02d}",
            full_title,
            f"AudioStory_DieuChaOng_Ky{ky_n:02d}_9x16.mp4",
            f"AudioStory_DieuChaOng_Ky{ky_n:02d}_16x9.mp4",
            "Gemini: Chuẩn hóa phát âm K'Ho [khomain]",
            "✅ Đã render (100%)",
            "✅ Đã lưu kho",
            "✅ Đã đăng",
            "✅ Đã đăng",
            "", "", "",
            f"Slot {s_idx+1} ({SLOTS_24H[s_idx]}) • 16 khung/24h • Đã hoàn tất Audio Story Kỳ {ky_n:02d}",
        ])

    # 2) Karaoke Thánh Ca đã hoàn tất trên Drive
    for item in k_done_items:
        bai_n = int(item.get("bai") or 0)
        if bai_n <= 0:
            continue
        k_mp4 = str(item.get("file_16x9") or f"Karaoke_Bai{bai_n:02d}_16x9.mp4")
        s_idx = (((bai_n - 1) * 2) + 1) % n_slots
        rows.append([
            (today - timedelta(days=1)).strftime("%d/%m/%Y"),
            "Karaoke Thánh Ca",
            f"Bài {bai_n:02d}",
            str(item.get("title") or f"Bài {bai_n:02d}. {k_series}"),
            k_mp4.replace("_16x9.mp4", "_9x16.mp4"),
            k_mp4,
            "Karaoke nhạc nền không lời • Phụ đề K'Ho chuẩn khomain",
            "✅ Đã render (100%)",
            "✅ Đã lưu kho",
            "✅ Đã đăng",
            "✅ Đã đăng",
            "", "", "",
            f"Slot {s_idx+1} ({SLOTS_24H[s_idx]}) • 16 khung/24h • Đã hoàn tất Karaoke Bài {bai_n:02d}",
        ])

    # 3) Xếp xen kẽ 1-1 từ khung 16-slot kế tiếp so với giờ thực
    start_slot_idx = next((i for i, s in enumerate(SLOTS_24H) if s > now_hm), 0)
    day_offset = 0 if any(s > now_hm for s in SLOTS_24H) else 1

    next_ky = ep_done + 1
    abs_slot = start_slot_idx
    first_audio = True
    first_karaoke = True

    while next_ky <= total_kys:
        dt = today + timedelta(days=day_offset + (abs_slot // n_slots))
        s_idx = abs_slot % n_slots
        s_num = s_idx + 1
        s_time = SLOTS_24H[s_idx]

        if s_idx in k_slot_idxs:
            bai_n = next_bai
            next_bai += 1
            prog = "🟡 Sẵn sàng tạo (0%)" if first_karaoke else "⏳ Chờ soạn thảo (0%)"
            first_karaoke = False
            rows.append([
                dt.strftime("%d/%m/%Y"),
                "Karaoke Thánh Ca",
                f"Bài {bai_n:02d}",
                f"Bài {bai_n:02d}. {k_series} | Karaoke Thánh Ca K'Ho",
                f"{bai_n:02d}_KONCAUHE_Jongro_Yang_Tap3_Bai{bai_n:02d}_Karaoke_9x16.mp4",
                f"{bai_n:02d}_KONCAUHE_Jongro_Yang_Tap3_Bai{bai_n:02d}_Karaoke_16x9.mp4",
                "Karaoke nhạc nền không lời • Phụ đề K'Ho chuẩn khomain",
                prog,
                "", "", "", "", "", "",
                f"Slot {s_num} ({s_time}) • 16 khung/24h • Tự động Karaoke",
            ])
        else:
            ky_n = next_ky
            next_ky += 1
            raw_ch = toc_map.get(ky_n, f"Kỳ {ky_n:02d}")
            full_title = raw_ch if book_title.lower() in raw_ch.lower() else f"Kỳ {ky_n:02d}. {book_title} — {raw_ch}"
            prog = "🟡 Sẵn sàng tạo (0%)" if first_audio else "⏳ Chờ soạn thảo (0%)"
            first_audio = False
            rows.append([
                dt.strftime("%d/%m/%Y"),
                "Truyện Kể Âm Thanh",
                f"Kỳ {ky_n:02d}",
                full_title,
                f"AudioStory_DieuChaOng_Ky{ky_n:02d}_9x16.mp4",
                f"AudioStory_DieuChaOng_Ky{ky_n:02d}_16x9.mp4",
                "Gemini: Chuẩn hóa phát âm K'Ho [khomain]",
                prog,
                "", "", "", "", "", "",
                f"Slot {s_num} ({s_time}) • 16 khung/24h • Tự động Audio Story",
            ])
        abs_slot += 1

    return rows


def main():
    force = "--force" in sys.argv
    now = datetime.now()
    b_state = json.loads(BOOK_STATE.read_text(encoding="utf-8")) if BOOK_STATE.exists() else {}
    k_state = json.loads(KARAOKE_STATE.read_text(encoding="utf-8")) if KARAOKE_STATE.exists() else {}

    sig = compute_signature(b_state, k_state, now.strftime("%Y-%m-%d"))
    old_sig = HASH_FILE.read_text(encoding="utf-8").strip() if HASH_FILE.exists() else ""
    if not force and sig == old_sig:
        print(f"[AUTO-SCHED] No state change (sig={sig[:10]}), skip rewrite.")
        return

    rows = build_rows(b_state, k_state, now)

    creds = Credentials.from_authorized_user_file(str(TOKEN_PATH))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    svc = build("sheets", "v4", credentials=creds)

    svc.spreadsheets().values().clear(spreadsheetId=SHEET_ID, range=f"'{TAB_NAME}'!A2:O300").execute()
    upd = svc.spreadsheets().values().update(
        spreadsheetId=SHEET_ID,
        range=f"'{TAB_NAME}'!A2",
        valueInputOption="USER_ENTERED",
        body={"values": rows},
    ).execute()
    print(f"[AUTO-SCHED] Google Sheets updated (16 slots/24h): rows={upd.get('updatedRows')} | range={upd.get('updatedRange')}")

    if SYNC_PY.exists():
        subprocess.run(["/usr/bin/python3", str(SYNC_PY)], cwd=ROOT, check=False)

    if LIVE_JSON.exists():
        live = json.loads(LIVE_JSON.read_text(encoding="utf-8"))
        for key in ("rows", "schedules"):
            arr = live.get(key)
            if isinstance(arr, list):
                for r in arr:
                    if not isinstance(r, dict):
                        continue
                    m = re.search(r"Slot\s*(\d+)\s*\((\d{2}:\d{2})\)", str(r.get("note") or ""))
                    if m:
                        r["slot"] = f"Slot {int(m.group(1))}"
                        r["time"] = m.group(2)
                        r["slot_time"] = m.group(2)
        LIVE_JSON.write_text(json.dumps(live, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for mirror in [ROOT / "docs/data/schedule_sheet_live.json", ROOT / "koncauhe-webapp/data/schedule_sheet_live.json"]:
            if mirror.parent.is_dir():
                shutil.copy2(LIVE_JSON, mirror)

    HASH_FILE.write_text(sig + "\n", encoding="utf-8")
    print(f"[AUTO-SCHED] DONE (16 slots/24h, sig={sig[:10]}, total_rows={len(rows)})")


if __name__ == "__main__":
    main()
