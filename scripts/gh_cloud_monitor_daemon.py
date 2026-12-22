#!/usr/bin/env python3
import json, os, re, subprocess, time, urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path("/home/its/KonCauHeAuto")
REPO = "koncauheinfovn/KonCauHeAuto"
WF_NAME = "koncauhe_cloud_render.yml"

def get_token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    env_f = ROOT / ".env"
    if not t and env_f.exists():
        for ln in env_f.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^\s*(?:GITHUB_TOKEN|GH_TOKEN)\s*=\s*['\"]?([^'\"#\s]+)", ln)
            if m:
                return m.group(1).strip()
    if not t:
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
    return t

def gh_api(url, token, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "KonCauHeAuto-CloudMonitorDaemon",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read().decode("utf-8", errors="ignore")
        return r.status, (json.loads(raw) if raw.strip() else {})

def push_screen(percent, stage, status="RUNNING", active=True, title="Điều Cha Ông Không Thể Ngờ Tới (Phần I) — Kỳ 02: Lời tựa", run_url=""):
    percent = max(0, min(100, int(percent)))
    payload = {
        "active": active,
        "updated_at": datetime.now().isoformat(),
        "job_id": "rn_ky02_loi_tua_20261222",
        "active_job_id": "rn_ky02_loi_tua_20261222",
        "title": title,
        "active_title": title,
        "episode": "Kỳ 02",
        "mode": "AUDIOSTORY",
        "engine": "github",
        "aspect": "16:9 & 9:16",
        "percent": percent,
        "stage": stage,
        "status": status,
        "run_url": run_url,
    }
    for p in [
        ROOT / "GEMINI_RENDER_PROGRESS.json",
        ROOT / "state" / "GEMINI_RENDER_PROGRESS.json",
        ROOT / "koncauhe-webapp" / "GEMINI_RENDER_PROGRESS.json",
    ]:
        try:
            if p.parent.exists():
                p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    for ep in ["/api/render-progress", "/api/progress"]:
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:8765{ep}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=1.5).read()
            break
        except Exception:
            pass

def main():
    last_completed_id = None
    while True:
        try:
            token = get_token()
            if not token:
                time.sleep(15)
                continue
            runs_url = f"https://api.github.com/repos/{REPO}/actions/workflows/{WF_NAME}/runs?branch=main&per_page=1"
            _, data = gh_api(runs_url, token)
            runs = data.get("workflow_runs", [])
            if not runs:
                time.sleep(15)
                continue
            r0 = runs[0]
            run_id = r0.get("id")
            st = r0.get("status", "")
            concl = r0.get("conclusion")
            run_url = r0.get("html_url", "")
            title = r0.get("display_title") or "Kỳ 02: Lời tựa — Điều Cha Ông Không Thể Ngờ Tới (Phần I)"

            if st == "queued":
                push_screen(12, "☁️ GitHub Cloud đang xếp hàng cấp runner (Render trên Drive & đẩy MXH)...", "QUEUED", True, title, run_url)
                time.sleep(5)
            elif st == "in_progress":
                _, j_info = gh_api(f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/jobs", token)
                steps = j_info["jobs"][0].get("steps", []) if j_info.get("jobs") else []
                total = max(1, len(steps))
                done = sum(1 for s in steps if s.get("status") == "completed")
                cur = next((s.get("name") for s in steps if s.get("status") == "in_progress"), "Đang xử lý trên GitHub Cloud...")
                pct = min(98, max(18, int(18 + (done / total) * 80)))
                push_screen(pct, f"☁️ GitHub Cloud [{done}/{total}]: {cur}", "RUNNING", True, title, run_url)
                time.sleep(5)
            elif st == "completed":
                if last_completed_id != run_id:
                    if concl == "success":
                        push_screen(100, "✅ GitHub Cloud đã render trên Drive & đẩy MXH xong!", "COMPLETED", False, title, run_url)
                    else:
                        push_screen(99, f"❌ GitHub kết thúc: {concl}", "ERROR", False, title, run_url)
                    last_completed_id = run_id
                time.sleep(15)
            else:
                time.sleep(12)
        except Exception:
            time.sleep(10)

if __name__ == "__main__":
    main()
