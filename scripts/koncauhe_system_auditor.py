#!/usr/bin/env python3
"""KONCAUHE Gatekeeper: kiểm chuẩn tách rời HTML/CSS/JS, 0 inline style/script, 0 hardcode."""
import json, os, re, shutil
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(REPO, "KONCAUHE_LICH_BIEU_DIEU_PHOI_MASTER_V3.html")
CSS = os.path.join(REPO, "assets", "css", "koncauhe.css")
JS = os.path.join(REPO, "assets", "js", "koncauhe.js")
REPORT = os.path.join(REPO, "data", "hardcode_audit_report.json")
DOCS_REPORT = os.path.join(REPO, "docs", "data", "hardcode_audit_report.json")

html = open(HTML, "r", encoding="utf-8").read()
js = open(JS, "r", encoding="utf-8").read()
inline_styles = len(re.findall(r"<style\b", html, re.I))
inline_scripts = len(re.findall(r"<script(?![^>]*\bsrc=)", html, re.I))
hc_dco = len(re.findall(r"Điều Cha Ông", html + js, re.I))
hc_gkm = len(re.findall(r"Gioan K'?\s*Minh", html + js, re.I))

status = "CLEAN_MODULAR_ZERO_HARDCODE" if (inline_styles == 0 and inline_scripts == 0 and hc_dco == 0 and hc_gkm == 0) else "NEEDS_REVIEW"
report = {
    "audited_at": datetime.now(timezone.utc).isoformat(),
    "status": status, "architecture": "modular_html_css_js",
    "inline_style_blocks": inline_styles, "inline_script_blocks": inline_scripts,
    "hardcoded_dieu_cha_ong": hc_dco, "hardcoded_gioan_k_minh": hc_gkm,
    "sizes_bytes": {"html": os.path.getsize(HTML), "css": os.path.getsize(CSS), "js": os.path.getsize(JS)}
}
os.makedirs(os.path.dirname(REPORT), exist_ok=True)
json.dump(report, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
os.makedirs(os.path.dirname(DOCS_REPORT), exist_ok=True)
shutil.copy2(REPORT, DOCS_REPORT)
shutil.copy2(HTML, os.path.join(REPO, "docs", "index.html"))
shutil.copy2(CSS, os.path.join(REPO, "docs", "assets", "css", "koncauhe.css"))
shutil.copy2(JS, os.path.join(REPO, "docs", "assets", "js", "koncauhe.js"))
print(json.dumps(report, ensure_ascii=False, indent=2))
