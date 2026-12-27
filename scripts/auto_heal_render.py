#!/usr/bin/env python3
"""KONCAUHE Render Auto-Heal Engine (GitHub Actions)."""
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

REPO = os.environ.get("GITHUB_REPOSITORY", "koncauheinfovn/KonCauHeCloudWorker").strip()
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
FAILED_RUN_ID = os.environ.get("FAILED_RUN_ID", "").strip()
FAILED_WF_ID = os.environ.get("FAILED_WORKFLOW_ID", "").strip()
FAILED_WF_NAME = os.environ.get("FAILED_WORKFLOW_NAME", "").strip()

NON_CODE_PATTERNS = [
    "invalid_grant",
    "Token has been expired or revoked",
    "quotaExceeded",
    "rateLimitExceeded",
    "uploadLimitExceeded",
    "401 Unauthorized",
    "insufficientPermissions",
]

def run_cmd(cmd, check=False):
    p = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return p

def gh_request(url, method="GET", payload=None, binary=False):
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "KONCAUHE-AutoHeal/1.0",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read()
        return raw if binary else json.loads(raw.decode("utf-8") or "{}")

def check_loop_guard():
    p = run_cmd("git log -n 2 --pretty=%s")
    commits = [c.strip() for c in (p.stdout or "").splitlines() if c.strip()]
    if len(commits) >= 2 and all("[auto-heal]" in c for c in commits[:2]):
        print("[AUTO-HEAL STOP] Đã đạt giới hạn 2 commit [auto-heal] liên tiếp. Dừng để tránh vòng lặp vô hạn.")
        return False
    return True

def fetch_failed_log(run_id):
    url = f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/logs"
    raw_zip = gh_request(url, binary=True)
    chunks = []
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        for name in sorted(zf.namelist()):
            if not name.endswith(".txt"):
                continue
            txt = zf.read(name).decode("utf-8", errors="replace")
            if any(k in txt for k in ("Traceback", "Error", "Exception", "Process completed with exit code", "FAILED")):
                lines = txt.splitlines()
                chunks.append(f"=== {name} ===\n" + "\n".join(lines[-120:]))
    return "\n\n".join(chunks)[-12000:]

def find_target_script(log_text):
    matches = re.findall(r'File "[^"]*(scripts/[A-Za-z0-9_.-]+\.py)", line (\d+)', log_text)
    for rel_path, line_str in reversed(matches):
        if os.path.isfile(rel_path):
            return rel_path, int(line_str)
    if os.path.isfile("scripts/koncauhe_cloud_render.py"):
        return "scripts/koncauhe_cloud_render.py", 1
    return None, 1

def call_gemini_fix(log_text, rel_path, err_line, code_window):
    prompt = (
        "Bạn là kỹ sư Python sửa lỗi tự động cho pipeline render video KONCAUHE.\n"
        "Chỉ đề xuất bản vá tối thiểu, an toàn, đúng cú pháp Python 3.11 cho đúng lỗi trong log.\n"
        "Nếu lỗi do hết quota, sai token, thiếu tệp trên Drive, hoặc không chắc chắn 100%, trả can_fix=false.\n"
        "Trả về DUY NHẤT JSON hợp lệ theo schema:\n"
        '{"can_fix": true/false, "root_cause": "mô tả ngắn <= 70 ký tự không dấu ngoặc kép", '
        '"file": "scripts/...", "old_snippet": "đoạn mã gốc khớp chính xác từng ký tự", '
        '"new_snippet": "đoạn mã mới sau khi sửa"}\n\n'
        f"WORKFLOW LỖI: {FAILED_WF_NAME}\n"
        f"TỆP MỤC TIÊU: {rel_path} (quanh dòng {err_line})\n\n"
        f"--- LOG LỖI ---\n{log_text[-6000:]}\n\n"
        f"--- MÃ NGUỒN ({rel_path}) ---\n{code_window}\n"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    last_err = None
    for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_KEY}"
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(txt)
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Gemini API error: {last_err}")

def main():
    if not GH_TOKEN or not FAILED_RUN_ID:
        print("[AUTO-HEAL SKIP] Thiếu GITHUB_TOKEN hoặc FAILED_RUN_ID.")
        return 0
    if not check_loop_guard():
        return 0

    print(f"[AUTO-HEAL] Đang tải log lỗi cho run #{FAILED_RUN_ID} ({FAILED_WF_NAME})...")
    log_text = fetch_failed_log(FAILED_RUN_ID)
    if not log_text.strip():
        print("[AUTO-HEAL SKIP] Không tìm thấy log lỗi chi tiết.")
        return 0

    for pat in NON_CODE_PATTERNS:
        if pat.lower() in log_text.lower():
            print(f"[AUTO-HEAL STOP] Phát hiện lỗi cấu hình/token/quota ({pat}) — không tự sửa mã nguồn.")
            return 0

    if not GEMINI_KEY:
        print("[AUTO-HEAL STOP] Chưa cấu hình GEMINI_API_KEY trong GitHub Secrets.")
        return 0

    rel_path, err_line = find_target_script(log_text)
    if not rel_path:
        print("[AUTO-HEAL SKIP] Không xác định được tệp trong scripts/*.py.")
        return 0

    full_lines = open(rel_path, encoding="utf-8").read().splitlines()
    start = max(0, err_line - 65)
    end = min(len(full_lines), err_line + 65)
    window = "\n".join(f"{i+1:4d}: {full_lines[i]}" for i in range(start, end))

    fix = call_gemini_fix(log_text, rel_path, err_line, window)
    if not fix.get("can_fix"):
        print(f"[AUTO-HEAL NO-PATCH] Không đủ điều kiện tự vá: {fix.get('root_cause', '')}")
        return 0

    target_file = str(fix.get("file") or "").strip()
    old_snip = str(fix.get("old_snippet") or "")
    new_snip = str(fix.get("new_snippet") or "")
    cause = re.sub(r'["\n\r]+', " ", str(fix.get("root_cause") or "auto fix render")).strip()[:70]

    if not target_file.startswith("scripts/") or not target_file.endswith(".py") or ".." in target_file:
        print(f"[AUTO-HEAL BLOCKED] Đường dẫn ngoài vùng cho phép: {target_file}")
        return 0
    if not old_snip.strip() or not os.path.isfile(target_file):
        print("[AUTO-HEAL BLOCKED] Thiếu đoạn mã gốc hợp lệ.")
        return 0

    orig = open(target_file, encoding="utf-8").read()
    if old_snip not in orig:
        print("[AUTO-HEAL BLOCKED] old_snippet không khớp chính xác trong tệp.")
        return 0

    patched = orig.replace(old_snip, new_snip, 1)
    open(target_file, "w", encoding="utf-8").write(patched)

    chk = run_cmd(f"python3 -m py_compile {target_file}")
    if chk.returncode != 0:
        open(target_file, "w", encoding="utf-8").write(orig)
        print(f"[AUTO-HEAL ROLLBACK] Lỗi cú pháp sau khi vá:\n{chk.stderr}")
        return 1

    run_cmd('git config user.name "KONCAUHE Auto-Heal Bot"', check=True)
    run_cmd('git config user.email "koncauhe@gmail.com"', check=True)
    run_cmd(f"git add {target_file}", check=True)
    run_cmd(f'git commit -m "fix(auto-heal): {cause} [auto-heal]"', check=True)
    run_cmd("git push origin main", check=True)
    print(f"[AUTO-HEAL PUSHED] Đã vá {target_file}: {cause}")

    if FAILED_WF_ID:
        try:
            disp_url = f"https://api.github.com/repos/{REPO}/actions/workflows/{FAILED_WF_ID}/dispatches"
            gh_request(disp_url, method="POST", payload={"ref": "main"}, binary=True)
            print(f"[AUTO-HEAL RETRIGGERED] Đã kích hoạt chạy lại workflow ID {FAILED_WF_ID} trên nhánh main.")
        except Exception as e:
            print(f"[AUTO-HEAL WARN] Đã push bản vá nhưng không tự dispatch lại được ({e}).")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
