#!/usr/bin/env python3
"""
KONCAUHE MASTER SQL ENGINE V16.4 — Full 8-Tab Relational Schema (18 Tables + 8 Views)
Maps 1-to-1 to EVERY feature of the original 8-Tab KONCAUHE WebApp (85 Live APIs):
  Core 10 Tables (synced 1-1 with Google Sheets KONCAUHE_YT_FB_MANAGEMENT):
    1. WORKS_CATALOG         (Tab 1, 2: books, Karaoke, URL/Drive sources)
    2. EPISODES_QUEUE        (Tab 2, 3, 6: validated & deduped production queue)
    3. SCHEDULE_16SLOTS      (Tab 3: 16 interleaved slots + Quota-Safe golden switchboard)
    4. PIPELINE_RUNS         (Header + Tab 3: strictly separated SCHEDULE_16 vs RENDER_NOW)
    5. PUBLISHED_LEDGER      (Tab 3: anti-duplicate ledger + Analytics Views/Likes/Comments + 24h MP4 retention)
    6. SOCIAL_CHANNELS       (Tab 3, 5, 7: dynamic YT/FB channels + permissions + quota)
    7. WRITER_DRAFTS         (Tab 4: 10-section Writer + version history + AI diff + K'Ho QC)
    8. SOCIAL_INTERACTIONS   (Tab 5: repaired omnichannel comments + AI reply status)
    9. SYSTEM_SETTINGS       (Tab 6, 7, 8: Theme, 6 notif flags, SHA-256 PIN Lock, Quota, Retention)
   10. SYSTEM_LOGS           (Tab 1, 7, 8: cleaned system & error logs)

  Extension 8 Tables (replacing scattered JSON files across Tabs 2, 3, 5, 6, 7, 8):
   11. STUDIO_CATALOG_4GROUPS (Tab 2, 4, 6, 8: 44 Purposes, 56 Mix Styles, Rules, Standards)
   12. WORK_INTRO_CONFIGS     (Tab 2 #s2-work-intro-card: 44-purpose custom intro/outro templates)
   13. SOURCE_PRESETS         (Tab 2: saved production presets)
   14. BOOK_CHAPTERS_OCR      (Tab 2, 4: extracted TOC chapters & SIL/K'Ho OCR review status)
   15. VOICE_CLONE_PROFILES   (Tab 6: Gemini Voice Cloning Studio indigenous voice profiles)
   16. SOCIAL_REPLY_RULES     (Tab 5: AI auto-reply rules & tone presets)
   17. ERROR_RETRY_QUEUE      (Tab 3 Tier 4, Tab 7: failed render/upload retry queue)
   18. COMMAND_AUDIT_LOG      (Global FSM + Tab 8: button-logic-engine command audit)
   19. SYSTEM_GLOSSARY        (Global hover tooltips + Tab 8: smart-tooltip-glossary dictionary)
"""
import hashlib
import json
import os
from pathlib import Path
import pathlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))
ROOT = pathlib.Path("/home/its/KonCauHeAuto")
DEFAULT_DB = ROOT / "data" / "koncauhe_master.db"
SHEET_ID = "1cthpnbwCyec_bkC38hxTWcnYpLgnJLdxV6S8io-cY0M"
DRIVE_DB_ID = "1rJ-bGJzn_GC99YMYw-osu9dubYFSIz0o"

GOLDEN_SLOTS = {5, 6, 9, 13, 14, 15}  # 06:00, 07:30, 12:00, 18:00, 19:30, 21:00 VN (9,600/10,000 YT units)
JUNK_TITLES = {"youtube 16:9", "facebook 9:16", "facebook 9:16 (2 pages)", ""}

SHEETS_10_TABLES = [
    "WORKS_CATALOG",
    "EPISODES_QUEUE",
    "SCHEDULE_16SLOTS",
    "PIPELINE_RUNS",
    "PUBLISHED_LEDGER",
    "SOCIAL_CHANNELS",
    "WRITER_DRAFTS",
    "SOCIAL_INTERACTIONS",
    "SYSTEM_SETTINGS",
    "SYSTEM_LOGS",
]


def now_vn_str() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S +07:00")


def ensure_column(cur: sqlite3.Cursor, table: str, col: str, col_def: str) -> None:
    cols = {r[1] for r in cur.execute(f"PRAGMA table_info({table})")}
    if col not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


def init_db(db_path: str | pathlib.Path = DEFAULT_DB) -> sqlite3.Connection:
    p = pathlib.Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")

    # --- 10 CORE TABLES ---
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS WORKS_CATALOG (
            work_id TEXT PRIMARY KEY,
            stream_type TEXT NOT NULL,
            title TEXT NOT NULL,
            total_episodes INTEGER DEFAULT 0,
            source_ref TEXT DEFAULT '',
            status TEXT DEFAULT 'ACTIVE',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS EPISODES_QUEUE (
            episode_id TEXT PRIMARY KEY,
            work_id TEXT DEFAULT '',
            seq_no INTEGER DEFAULT 0,
            stream_type TEXT NOT NULL,
            title TEXT NOT NULL,
            drive_video_16x9 TEXT DEFAULT '',
            drive_video_9x16 TEXT DEFAULT '',
            thumb_16x9 TEXT DEFAULT '',
            lifecycle_status TEXT DEFAULT 'PENDING',
            progress INTEGER DEFAULT 0,
            excel_row INTEGER DEFAULT 0,
            created_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SCHEDULE_16SLOTS (
            slot_no INTEGER PRIMARY KEY,
            slot_time TEXT NOT NULL UNIQUE,
            stream_type TEXT NOT NULL,
            aspect_ratios TEXT DEFAULT '16:9 + 9:16',
            enabled INTEGER DEFAULT 1,
            active_episode_id TEXT DEFAULT '',
            next_run_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS PIPELINE_RUNS (
            run_id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,
            episode_id TEXT DEFAULT '',
            work_title TEXT DEFAULT '',
            gh_run_number INTEGER DEFAULT 0,
            gh_run_id TEXT DEFAULT '',
            gemini_pct INTEGER DEFAULT 0,
            drive_pct INTEGER DEFAULT 0,
            github_pct INTEGER DEFAULT 0,
            mxh_pct INTEGER DEFAULT 0,
            overall_pct INTEGER DEFAULT 0,
            stage TEXT DEFAULT '',
            status TEXT DEFAULT 'IDLE',
            started_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS PUBLISHED_LEDGER (
            publish_id TEXT PRIMARY KEY,
            episode_id TEXT UNIQUE,
            work_id TEXT DEFAULT '',
            stream_type TEXT NOT NULL,
            title TEXT NOT NULL,
            yt_status TEXT DEFAULT '',
            yt_url TEXT DEFAULT '',
            fb_status TEXT DEFAULT '',
            fb_url TEXT DEFAULT '',
            drive_cleaned TEXT DEFAULT 'YES',
            source TEXT DEFAULT '',
            published_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SOCIAL_CHANNELS (
            channel_id TEXT PRIMARY KEY,
            platform TEXT NOT NULL,
            name TEXT NOT NULL,
            ratio TEXT DEFAULT '16:9',
            enabled INTEGER DEFAULT 1,
            account_url TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS WRITER_DRAFTS (
            draft_id TEXT PRIMARY KEY,
            work_id TEXT DEFAULT '',
            episode_id TEXT DEFAULT '',
            draft_type TEXT DEFAULT 'POST_7_PARTS',
            title TEXT NOT NULL,
            status TEXT DEFAULT 'DRAFT',
            drive_ref TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SOCIAL_INTERACTIONS (
            interaction_id TEXT PRIMARY KEY,
            platform TEXT DEFAULT '',
            channel_id TEXT DEFAULT '',
            author TEXT DEFAULT '',
            content TEXT DEFAULT '',
            reply_status TEXT DEFAULT 'PENDING',
            reply_text TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SYSTEM_SETTINGS (
            setting_key TEXT PRIMARY KEY,
            tab_scope TEXT DEFAULT 'GLOBAL',
            setting_value TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SYSTEM_LOGS (
            log_id TEXT PRIMARY KEY,
            source_system TEXT DEFAULT 'UBUNTU',
            level TEXT DEFAULT 'INFO',
            run_id TEXT DEFAULT '',
            message TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        );

        -- --- 9 EXTENSION TABLES FOR FULL 8-TAB WEBAPP PARITY ---
        CREATE TABLE IF NOT EXISTS STUDIO_CATALOG_4GROUPS (
            item_code TEXT PRIMARY KEY,
            category TEXT NOT NULL,          -- PURPOSE | MIX_STYLE | RULE | STANDARD
            group_name TEXT DEFAULT '',
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'ACTIVE',    -- ACTIVE | PAUSED | ARCHIVED
            version_no INTEGER DEFAULT 1,
            config_json TEXT DEFAULT '{}',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS WORK_INTRO_CONFIGS (
            purpose_code TEXT PRIMARY KEY,
            label_prefix TEXT DEFAULT 'Kỳ',
            auto_number INTEGER DEFAULT 1,
            zero_pad INTEGER DEFAULT 2,
            include_author_intro INTEGER DEFAULT 1,
            tts_intro_text TEXT DEFAULT '',
            tts_outro_text TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SOURCE_PRESETS (
            preset_id TEXT PRIMARY KEY,
            preset_name TEXT NOT NULL,
            purpose_code TEXT DEFAULT '',
            mix_style_code TEXT DEFAULT '',
            rules_json TEXT DEFAULT '[]',
            standards_json TEXT DEFAULT '[]',
            payload_json TEXT DEFAULT '{}',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS BOOK_CHAPTERS_OCR (
            chapter_id TEXT PRIMARY KEY,
            work_id TEXT NOT NULL,
            chapter_no INTEGER DEFAULT 0,
            chapter_title TEXT NOT NULL,
            page_start INTEGER DEFAULT 0,
            page_end INTEGER DEFAULT 0,
            ocr_engine TEXT DEFAULT 'pypdf',
            sil_kho_verified INTEGER DEFAULT 0,
            content_preview TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS VOICE_CLONE_PROFILES (
            voice_id TEXT PRIMARY KEY,
            voice_name TEXT NOT NULL,
            language_code TEXT DEFAULT 'khm-VN',
            sample_path TEXT DEFAULT '',
            gemini_status TEXT DEFAULT 'READY',
            notes TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SOCIAL_REPLY_RULES (
            rule_id TEXT PRIMARY KEY,
            platform TEXT DEFAULT 'ALL',
            trigger_keywords TEXT DEFAULT '',
            ai_tone TEXT DEFAULT 'WARM_RESPECTFUL',
            auto_enabled INTEGER DEFAULT 1,
            template_text TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS ERROR_RETRY_QUEUE (
            retry_id TEXT PRIMARY KEY,
            source_tab TEXT DEFAULT 'TAB3_SCHEDULE',
            episode_id TEXT DEFAULT '',
            work_title TEXT DEFAULT '',
            platform TEXT DEFAULT '',
            error_code TEXT DEFAULT '',
            error_detail TEXT DEFAULT '',
            retry_count INTEGER DEFAULT 0,
            max_retries INTEGER DEFAULT 3,
            status TEXT DEFAULT 'PENDING',
            created_at TEXT DEFAULT '',
            updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS COMMAND_AUDIT_LOG (
            audit_id TEXT PRIMARY KEY,
            command_name TEXT NOT NULL,
            actor TEXT DEFAULT 'WEBAPP_UI',
            status TEXT DEFAULT 'SUCCESS',
            detail TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS SYSTEM_GLOSSARY (
            term_key TEXT PRIMARY KEY,
            category TEXT DEFAULT 'GENERAL',
            title TEXT NOT NULL,
            explanation TEXT NOT NULL,
            updated_at TEXT DEFAULT ''
        );
        """
    )

    # Upgrade columns on existing 10 core tables (backward-compatible)
    ensure_column(cur, "WORKS_CATALOG", "author", "TEXT DEFAULT ''")
    ensure_column(cur, "WORKS_CATALOG", "ocr_status", "TEXT DEFAULT 'PENDING'")
    ensure_column(cur, "WORKS_CATALOG", "drive_file_id", "TEXT DEFAULT ''")

    ensure_column(cur, "EPISODES_QUEUE", "content_hash", "TEXT DEFAULT ''")
    ensure_column(cur, "EPISODES_QUEUE", "qa_status", "TEXT DEFAULT 'APPROVED'")
    ensure_column(cur, "EPISODES_QUEUE", "sync_version", "INTEGER DEFAULT 1")

    ensure_column(cur, "SCHEDULE_16SLOTS", "is_golden_hour", "INTEGER DEFAULT 0")
    ensure_column(cur, "SCHEDULE_16SLOTS", "quota_weight", "INTEGER DEFAULT 1600")
    ensure_column(cur, "SCHEDULE_16SLOTS", "priority_rank", "INTEGER DEFAULT 99")
    ensure_column(cur, "SCHEDULE_16SLOTS", "write_authority", "TEXT DEFAULT 'LOCAL_UI'")

    ensure_column(cur, "PIPELINE_RUNS", "write_authority", "TEXT DEFAULT 'CLOUD_MASTER'")
    ensure_column(cur, "PIPELINE_RUNS", "error_code", "TEXT DEFAULT ''")

    ensure_column(cur, "PUBLISHED_LEDGER", "views", "INTEGER DEFAULT 0")
    ensure_column(cur, "PUBLISHED_LEDGER", "likes", "INTEGER DEFAULT 0")
    ensure_column(cur, "PUBLISHED_LEDGER", "comments_count", "INTEGER DEFAULT 0")
    ensure_column(cur, "PUBLISHED_LEDGER", "platform_error_code", "TEXT DEFAULT ''")
    ensure_column(cur, "PUBLISHED_LEDGER", "qa_status", "TEXT DEFAULT 'PUBLISHED'")
    ensure_column(cur, "PUBLISHED_LEDGER", "retention_delete_after", "TEXT DEFAULT ''")
    ensure_column(cur, "PUBLISHED_LEDGER", "write_authority", "TEXT DEFAULT 'CLOUD_MASTER'")

    ensure_column(cur, "SOCIAL_CHANNELS", "oauth_status", "TEXT DEFAULT 'CONNECTED'")
    ensure_column(cur, "SOCIAL_CHANNELS", "daily_quota_limit", "INTEGER DEFAULT 10000")
    ensure_column(cur, "SOCIAL_CHANNELS", "publish_permissions_json", "TEXT DEFAULT '{}'")

    ensure_column(cur, "WRITER_DRAFTS", "version_no", "INTEGER DEFAULT 1")
    ensure_column(cur, "WRITER_DRAFTS", "lang_code", "TEXT DEFAULT 'vi-KHO'")
    ensure_column(cur, "WRITER_DRAFTS", "qc_status", "TEXT DEFAULT 'DRAFT'")
    ensure_column(cur, "WRITER_DRAFTS", "content_body", "TEXT DEFAULT ''")
    ensure_column(cur, "WRITER_DRAFTS", "ai_revision_body", "TEXT DEFAULT ''")
    ensure_column(cur, "WRITER_DRAFTS", "applied_4groups_json", "TEXT DEFAULT '{}'")

    ensure_column(cur, "SOCIAL_INTERACTIONS", "video_title", "TEXT DEFAULT ''")
    ensure_column(cur, "SOCIAL_INTERACTIONS", "comment_time", "TEXT DEFAULT ''")
    ensure_column(cur, "SOCIAL_INTERACTIONS", "ai_tone", "TEXT DEFAULT 'WARM_RESPECTFUL'")

    conn.commit()
    return conn


def rebuild_views(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    for v in (
        "v_dashboard_kpi", "v_tab1_today_16slots", "v_tab2_queue_pending",
        "v_tab3_published", "v_tab4_render_now", "v_tab5_social_inbox",
        "v_tab6_studio_4groups", "v_tab8_health_audit",
    ):
        cur.execute(f"DROP VIEW IF EXISTS {v}")

    cur.executescript(
        """
        CREATE VIEW v_tab2_queue_pending AS
        SELECT e.*
        FROM EPISODES_QUEUE e
        LEFT JOIN PUBLISHED_LEDGER p
            ON lower(e.episode_id) = lower(p.episode_id)
            OR lower(e.title) = lower(p.title)
        WHERE p.publish_id IS NULL
          AND upper(e.lifecycle_status) NOT IN ('PUBLISHED', 'DONE', 'UPLOADED', 'COMPLETED')
          AND e.progress < 100
          AND lower(trim(e.title)) NOT IN ('youtube 16:9', 'facebook 9:16', 'facebook 9:16 (2 pages)', '')
        ORDER BY e.excel_row ASC, e.seq_no ASC;

        CREATE VIEW v_tab1_today_16slots AS
        SELECT slot_no, slot_time, stream_type, aspect_ratios, enabled, is_golden_hour,
               quota_weight, priority_rank, active_episode_id, next_run_at, updated_at
        FROM SCHEDULE_16SLOTS
        ORDER BY priority_rank ASC, slot_no ASC;

        CREATE VIEW v_tab3_published AS
        SELECT publish_id, episode_id, stream_type, title, yt_status, yt_url, fb_status, fb_url,
               views, likes, comments_count, platform_error_code, qa_status,
               drive_cleaned, retention_delete_after, published_at
        FROM PUBLISHED_LEDGER
        ORDER BY published_at DESC, publish_id DESC;

        CREATE VIEW v_tab4_render_now AS
        SELECT * FROM PIPELINE_RUNS WHERE upper(mode) = 'RENDER_NOW' ORDER BY updated_at DESC;

        CREATE VIEW v_tab5_social_inbox AS
        SELECT interaction_id, platform, video_title, author, comment_time, content,
               reply_status, reply_text, ai_tone, updated_at
        FROM SOCIAL_INTERACTIONS
        ORDER BY updated_at DESC, interaction_id DESC;

        CREATE VIEW v_tab6_studio_4groups AS
        SELECT category, COUNT(*) AS total_items,
               SUM(CASE WHEN upper(status) = 'ACTIVE' THEN 1 ELSE 0 END) AS active_items
        FROM STUDIO_CATALOG_4GROUPS
        GROUP BY category;

        CREATE VIEW v_tab8_health_audit AS
        SELECT audit_id, command_name, actor, status, detail, created_at
        FROM COMMAND_AUDIT_LOG
        ORDER BY created_at DESC LIMIT 100;

        CREATE VIEW v_dashboard_kpi AS
        SELECT
            (SELECT COUNT(*) FROM WORKS_CATALOG) AS works_count,
            (SELECT COUNT(*) FROM EPISODES_QUEUE) AS episodes_total,
            (SELECT COUNT(*) FROM v_tab2_queue_pending) AS pending_total,
            (SELECT COUNT(*) FROM v_tab2_queue_pending WHERE stream_type = 'AUDIOSTORY') AS pending_audio,
            (SELECT COUNT(*) FROM v_tab2_queue_pending WHERE stream_type = 'KARAOKE') AS pending_karaoke,
            (SELECT COUNT(*) FROM PUBLISHED_LEDGER) AS published_total,
            (SELECT COALESCE(SUM(views), 0) FROM PUBLISHED_LEDGER) AS total_views,
            (SELECT COUNT(*) FROM SCHEDULE_16SLOTS WHERE enabled = 1) AS active_slots,
            (SELECT COALESCE(SUM(quota_weight), 0) FROM SCHEDULE_16SLOTS WHERE enabled = 1) AS est_yt_quota_units,
            (SELECT COUNT(*) FROM SOCIAL_CHANNELS WHERE enabled = 1) AS active_channels,
            (SELECT COUNT(*) FROM WRITER_DRAFTS) AS drafts_total,
            (SELECT COUNT(*) FROM SOCIAL_INTERACTIONS) AS interactions_total,
            (SELECT COUNT(*) FROM ERROR_RETRY_QUEUE WHERE status = 'PENDING') AS retry_pending,
            (SELECT COUNT(*) FROM STUDIO_CATALOG_4GROUPS WHERE status = 'ACTIVE') AS catalog_active,
            (SELECT COUNT(*) FROM WORK_INTRO_CONFIGS) AS intro_configs_count,
            (SELECT COUNT(*) FROM VOICE_CLONE_PROFILES) AS voice_profiles_count,
            (SELECT COUNT(*) FROM SYSTEM_LOGS) AS logs_total;
        """
    )
    conn.commit()


def migrate_local_json_into_extensions(conn: sqlite3.Connection, root_dir: pathlib.Path = ROOT) -> dict:
    """Safely absorbs existing Ubuntu JSON configs into the new 9 extension tables."""
    ts = now_vn_str()
    cur = conn.cursor()
    stats = {"work_intro": 0, "glossary": 0, "retry_queue": 0, "reply_rules": 0}

    # 1. koncauhe_work_intro_config.json -> WORK_INTRO_CONFIGS
    wi_path = root_dir / "koncauhe_work_intro_config.json"
    if wi_path.exists():
        try:
            data = json.loads(wi_path.read_text(encoding="utf-8"))
            items = data.get("purposes", data) if isinstance(data, dict) else {}
            for code, cfg in items.items():
                if not isinstance(cfg, dict):
                    continue
                cur.execute(
                    """
                    INSERT OR REPLACE INTO WORK_INTRO_CONFIGS
                    (purpose_code, label_prefix, auto_number, zero_pad, include_author_intro, tts_intro_text, tts_outro_text, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(code),
                        str(cfg.get("label_prefix", cfg.get("label", "Kỳ"))),
                        int(cfg.get("auto_number", 1) or 1),
                        int(cfg.get("zero_pad", 2) or 2),
                        int(bool(cfg.get("include_author_intro", True))),
                        str(cfg.get("tts_intro_text", "")),
                        str(cfg.get("tts_outro_text", "")),
                        ts,
                    ),
                )
                stats["work_intro"] += 1
        except Exception:
            pass

    # 2. system_glossary.json -> SYSTEM_GLOSSARY
    gl_path = root_dir / "system_glossary.json"
    if gl_path.exists():
        try:
            data = json.loads(gl_path.read_text(encoding="utf-8"))
            items = data.get("items", data) if isinstance(data, dict) else {}
            if isinstance(items, dict):
                for k, v in items.items():
                    title = v.get("title", k) if isinstance(v, dict) else k
                    expl = v.get("desc", v.get("explanation", str(v))) if isinstance(v, dict) else str(v)
                    cat = v.get("category", "SYSTEM") if isinstance(v, dict) else "SYSTEM"
                    cur.execute(
                        "INSERT OR REPLACE INTO SYSTEM_GLOSSARY (term_key, category, title, explanation, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (str(k), str(cat), str(title), str(expl), ts),
                    )
                    stats["glossary"] += 1
        except Exception:
            pass

    # 3. error_retry_queue.json -> ERROR_RETRY_QUEUE
    eq_path = root_dir / "error_retry_queue.json"
    if eq_path.exists():
        try:
            arr = json.loads(eq_path.read_text(encoding="utf-8"))
            if isinstance(arr, list):
                for i, item in enumerate(arr):
                    if not isinstance(item, dict):
                        continue
                    rid = str(item.get("id") or f"RETRY_{i+1:04d}")
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO ERROR_RETRY_QUEUE
                        (retry_id, source_tab, episode_id, work_title, platform, error_code, error_detail, retry_count, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rid, "TAB3_SCHEDULE", str(item.get("episode_id", "")),
                            str(item.get("title", "")), str(item.get("platform", "")),
                            str(item.get("code", "")), str(item.get("error", "")),
                            int(item.get("retries", 0) or 0), str(item.get("status", "PENDING")),
                            str(item.get("created_at", ts)), ts,
                        ),
                    )
                    stats["retry_queue"] += 1
        except Exception:
            pass

    # 4. reply_rules.json -> SOCIAL_REPLY_RULES
    rr_path = root_dir / "reply_rules.json"
    if rr_path.exists():
        try:
            arr = json.loads(rr_path.read_text(encoding="utf-8"))
            if isinstance(arr, list):
                for i, item in enumerate(arr):
                    if not isinstance(item, dict):
                        continue
                    rid = str(item.get("id") or f"REPLY_RULE_{i+1:03d}")
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO SOCIAL_REPLY_RULES
                        (rule_id, platform, trigger_keywords, ai_tone, auto_enabled, template_text, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rid, str(item.get("platform", "ALL")),
                            str(item.get("keywords", "")), str(item.get("tone", "WARM_RESPECTFUL")),
                            1, str(item.get("reply", item.get("template", ""))), ts,
                        ),
                    )
                    stats["reply_rules"] += 1
        except Exception:
            pass

    # Seed baseline settings
    for k, scope, val in [
        ("db_schema_version", "GLOBAL", "V16.4_19TABLES_8VIEWS"),
        ("yt_daily_quota_limit", "TAB7_SETTINGS", "10000"),
        ("mp4_retention_hours", "TAB6_STUDIO", "24"),
        ("sync_write_authority", "GLOBAL", "CLOUD_MASTER_FOR_PUBLISHED"),
    ]:
        cur.execute(
            """
            INSERT INTO SYSTEM_SETTINGS (setting_key, tab_scope, setting_value, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, updated_at = excluded.updated_at
            """,
            (k, scope, val, ts),
        )

    conn.commit()
    return stats


def sync_sqlite_to_10_sheets(db_path: str | pathlib.Path = DEFAULT_DB) -> dict:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    tok_path = ROOT / "token_drive_cleanup.json"
    creds = Credentials.from_authorized_user_file(str(tok_path))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    sheets = build("sheets", "v4", credentials=creds)
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    counts = {}
    for t in SHEETS_10_TABLES:
        cols = [r[1] for r in cur.execute(f"PRAGMA table_info({t})")]
        rows = [list(r) for r in cur.execute(f"SELECT * FROM {t}")]
        values = [cols] + [[("" if v is None else v) for v in row] for row in rows]
        sheets.spreadsheets().values().clear(spreadsheetId=SHEET_ID, range=f"{t}!A:Z").execute()
        sheets.spreadsheets().values().update(
            spreadsheetId=SHEET_ID, range=f"{t}!A1", valueInputOption="RAW", body={"values": values}
        ).execute()
        counts[t] = len(rows)
    conn.close()

    drive = build("drive", "v3", credentials=creds)
    media = MediaFileUpload(str(db_path), mimetype="application/x-sqlite3", resumable=True)
    drive.files().update(fileId=DRIVE_DB_ID, media_body=media).execute()
    return {"ok": True, "sheets_counts": counts, "drive_db_updated": True}


def query_4tabs_from_sqlite(db_path: str | pathlib.Path = DEFAULT_DB) -> dict:
    """Backward-compatible 4-tab + 8-tab reader for dashboard_bridge.py (/api/live-schedule-rows)."""
    conn = init_db(db_path)
    try:
        kpi = dict(conn.execute("SELECT * FROM v_dashboard_kpi").fetchone() or {})
        slots = [dict(r) for r in conn.execute("SELECT * FROM v_tab1_today_16slots").fetchall()]
        ep_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM EPISODES_QUEUE ORDER BY COALESCE(seq_no, 999999) ASC, updated_at DESC"
        ).fetchall()]
        pub_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM PUBLISHED_LEDGER ORDER BY published_at DESC, publish_id DESC"
        ).fetchall()]
        runs = [dict(r) for r in conn.execute("SELECT * FROM v_tab4_render_now").fetchall()]

        queue_rows = []
        for idx, r in enumerate(ep_rows, 1):
            st = str(r.get("lifecycle_status") or "QUEUED").strip().upper()
            dt_raw = str(r.get("updated_at") or r.get("created_at") or "")
            queue_rows.append({
                "slot": f"Q{idx:02d}",
                "time": dt_raw[11:16] if len(dt_raw) >= 16 else "",
                "date": dt_raw[:10],
                "title": r.get("title") or r.get("episode_id") or "",
                "content_type": r.get("stream_type") or "AUDIOSTORY",
                "status": st,
                "progress": int(r.get("progress") or 0),
                "episode_id": r.get("episode_id") or "",
                "work_id": r.get("work_id") or "",
            })

        done_rows = []
        for idx, r in enumerate(pub_rows, 1):
            dt_raw = str(r.get("published_at") or "")
            yt_u = str(r.get("yt_url") or "").strip()
            fb_u = str(r.get("fb_url") or "").strip()
            st_lbl = "PUBLISHED"
            if yt_u and fb_u:
                st_lbl = "YT + FB"
            elif yt_u:
                st_lbl = "YOUTUBE"
            elif fb_u:
                st_lbl = "FACEBOOK"
            done_rows.append({
                "slot": f"#{idx}",
                "time": dt_raw[11:16] if len(dt_raw) >= 16 else "",
                "date": dt_raw[:10],
                "title": r.get("title") or r.get("episode_id") or "",
                "content_type": r.get("stream_type") or "AUDIOSTORY",
                "status": st_lbl,
                "progress": 100,
                "yt_url": yt_u,
                "fb_url": fb_u,
                "publish_id": r.get("publish_id") or "",
            })

        return {
            "ok": True,
            "source": "sqlite_v16_4",
            "kpi": kpi,
            "rolling_16_sql": slots,
            "queue_rows": queue_rows,
            "done_rows": done_rows,
            "queue": queue_rows,
            "done": done_rows,
            "render_now": runs,
            "updated_at": now_vn_str(),
        }
    finally:
        conn.close()


def full_sync(db_path: str | pathlib.Path = DEFAULT_DB, sync_cloud: bool = True) -> dict:
    conn = init_db(db_path)
    ext_stats = migrate_local_json_into_extensions(conn)
    rebuild_views(conn)
    kpi = dict(conn.execute("SELECT * FROM v_dashboard_kpi").fetchone())
    tables_count = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchone()[0]
    views_count = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='view'").fetchone()[0]
    conn.close()

    cloud = sync_sqlite_to_10_sheets(db_path) if sync_cloud else {"skipped": True}
    return {
        "ok": True,
        "schema_version": "V16.4",
        "tables_count": tables_count,
        "views_count": views_count,
        "migrated_extensions": ext_stats,
        "kpi": kpi,
        "cloud_sync": cloud,
    }


if __name__ == "__main__":
    import sys
    local_only = "--local-only" in sys.argv
    db_arg = next((a for a in sys.argv[1:] if not a.startswith("--")), str(DEFAULT_DB))
    print(json.dumps(full_sync(db_arg, sync_cloud=not local_only), ensure_ascii=False, indent=2))
