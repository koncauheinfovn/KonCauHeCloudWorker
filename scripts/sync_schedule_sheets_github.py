
# KCH_24H_SLOT_FROM_NOTE_V1
def _kch_apply_24h_slots(data_obj):
    import re as _re
    for _k in ("rows", "schedules"):
        _arr = data_obj.get(_k)
        if not isinstance(_arr, list):
            continue
        _day_counter = {}
        for _r in _arr:
            if not isinstance(_r, dict):
                continue
            _note = str(_r.get("note") or "")
            _m = _re.search(r"Slot\s*(\d+)\s*\((\d{2}:\d{2})\)", _note)
            if _m:
                _snum = int(_m.group(1))
                _stime = _m.group(2)
            else:
                _d = str(_r.get("date") or "")
                _idx = _day_counter.get(_d, 0) % 8
                _day_counter[_d] = _idx + 1
                _snum = _idx + 1
                _stime = ["00:00","03:00","06:00","09:00","12:00","15:00","18:00","21:00"][_idx]
            _r["slot"] = f"Slot {_snum}"
            _r["time"] = _stime
            _r["slot_time"] = _stime
    return data_obj

import os, re, json
from datetime import datetime, timezone, timedelta
from pathlib import Path

SHEET_ID = "1vO-Y7GUyNph0QgjILYoZDigaBiM1XwCwqZKXfvyHskc"
TAB_NAME = "Hàng Đợi Xuất Bản"
VN_TZ = timezone(timedelta(hours=7))
SLOT_HOURS = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]

def _norm_status(progress_col, fb_col, yt_col):
    txt = f"{progress_col} {fb_col} {yt_col}".lower()
    if "đã xuất bản" in txt or "100%" in txt or ("✅" in progress_col and "đã" in txt):
        return "done", 100
    if "đang dựng" in txt or "đang render" in txt or "running" in txt:
        return "running", 50
    if "sẵn sàng" in txt:
        return "ready", 35
    if "lỗi" in txt or "thất bại" in txt or "error" in txt or "🔴" in progress_col:
        return "error", 0
    return "pending", 0

def fetch_sheets_schedule():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    roots = [Path.cwd(), Path(__file__).resolve().parent.parent, Path("/home/its/KonCauHeAuto")]
    tok = next((str(rt / p) for rt in roots for p in ("token_drive_sheets.json", "token.json") if (rt / p).exists()), None)
    base = Path(tok).resolve().parent if tok else Path.cwd()
    if not tok:
        raise FileNotFoundError("Missing token_drive_sheets.json")
    creds = Credentials.from_authorized_user_file(tok)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    svc = build("sheets", "v4", credentials=creds)

    vals = svc.spreadsheets().values().get(
        spreadsheetId=SHEET_ID,
        range=f"'{TAB_NAME}'!A2:O500",
    ).execute().get("values", [])

    rows = []
    for idx, r in enumerate(vals, 1):
        get = lambda i: str(r[i]).strip() if i < len(r) else ""
        dt, line_type, ep_code, title = get(0), get(1), get(2), get(3)
        if not title and not ep_code:
            continue
        vid_9x16, vid_16x9, voice, prog_col = get(4), get(5), get(6), get(7)
        drive_col, fb_col, yt_col = get(8), get(9), get(10)
        note = get(14)
        st, pct = _norm_status(prog_col, fb_col, yt_col)
        slot_tm = SLOT_HOURS[(idx - 1) % len(SLOT_HOURS)]
        m_num = re.search(r"(\d+)", ep_code or title)
        ep_num = int(m_num.group(1)) if m_num else idx
        rows.append({
            "id": f"sheet_{idx}",
            "row_index": idx + 1,
            "slot": f"Slot {((idx - 1) % 8) + 1}",
            "date": dt,
            "time": slot_tm,
            "slot_time": slot_tm,
            "content_line": line_type,
            "episode": ep_code,
            "ep_num": ep_num,
            "title": title,
            "render_title": title,
            "chapter_title": title,
            "file_9x16": vid_9x16,
            "file_16x9": vid_16x9,
            "status": st,
            "status_text": prog_col,
            "progress": pct,
            "yt": yt_col,
            "fb": fb_col,
            "drive_url": drive_col,
            "note": note,
            "source": "google_sheets_live",
        })

    payload = {
        "ok": True,
        "source": "google_sheets_live",
        "sheet_id": SHEET_ID,
        "tab_name": TAB_NAME,
        "updated_at": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S GMT+7"),
        "total": len(rows),
        "rows": rows,
        "schedules": rows,
    }
    for out_rel in ["data/schedule_sheet_live.json", "docs/data/schedule_sheet_live.json", "koncauhe-webapp/data/schedule_sheet_live.json"]:
        out_p = base / out_rel
        if out_p.parent.exists() or out_rel == "data/schedule_sheet_live.json":
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(_kch_apply_24h_slots(payload) if isinstance(payload, dict) and 'rows' in payload else payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload

if __name__ == "__main__":
    res = fetch_sheets_schedule()
    print(f"Synced {res['total']} live rows from Google Sheets ({res['tab_name']}) at {res['updated_at']}")
