"""Web nhỏ để QUAN SÁT quá trình chạy batch (chỉ chạy trên máy này, chỉ ĐỌC).

  python batch/monitor_server.py [--port 8766] [--open]     rồi mở http://localhost:8766

Hiển thị (tự làm mới 3 giây): batch có đang chạy không · lịch Task Scheduler · từng màn trong KE_HOACH_CHAY.txt
(trạng thái, tiến độ ca, PASS/FAIL/BLOCKED/SKIP, link báo cáo) · đuôi log mới nhất.
Chỉ lắng nghe 127.0.0.1; không đọc .env; không sửa file nào; không gửi gì ra ngoài.
"""
from __future__ import annotations

import argparse
import glob
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BATCH_DIR)
sys.path.insert(0, BATCH_DIR)
import plan as planmod  # noqa: E402

RUNS = os.path.join(BATCH_DIR, "runs")
LOCK = os.path.join(BATCH_DIR, ".lock")
PLAN = os.path.join(BATCH_DIR, "KE_HOACH_CHAY.txt")
REPORT_PORT = 8765
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_sched = {"t": 0.0, "v": []}


def _read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _tail(p, n=60):
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 24000))
            txt = f.read().decode("utf-8", "replace")
        return txt.splitlines()[-n:]
    except OSError:
        return []


def _pid_alive(pid):
    if not pid:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=5).stdout
        return str(pid) in out
    except Exception:
        return False


def lock_info():
    if not os.path.exists(LOCK):
        return {"running": False}
    try:
        txt = open(LOCK, encoding="utf-8").read().split()
        pid = int(txt[0])
    except (OSError, ValueError, IndexError):
        pid, txt = 0, []
    age = time.time() - os.path.getmtime(LOCK)
    alive = _pid_alive(pid)
    return {"running": alive and age < 3 * 3600, "pid": pid, "age_min": round(age / 60, 1), "stale": not alive}


def scheduler():
    if time.time() - _sched["t"] < 30:
        return _sched["v"]
    ps = ("Get-ScheduledTask -TaskName 'TMS_QA_Batch_*' -ErrorAction SilentlyContinue | ForEach-Object { $i=$_ | Get-ScheduledTaskInfo; "
          "[pscustomobject]@{name=$_.TaskName; next=if($i.NextRunTime){$i.NextRunTime.ToString('yyyy-MM-dd HH:mm')}else{''}; "
          "last=if($i.LastRunTime){$i.LastRunTime.ToString('yyyy-MM-dd HH:mm')}else{''}; result=$i.LastTaskResult} } | ConvertTo-Json -Compress")
    v = []
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=20).stdout.strip()
        if out:
            d = json.loads(out)
            v = d if isinstance(d, list) else [d]
    except Exception:
        pass
    _sched["t"], _sched["v"] = time.time(), v
    return v


def latest_results(ticket):
    base = os.path.join(ROOT, "screens", ticket, "evidence")
    cands = []
    for pat in ("runs/*/data/progress.json", "runs/*/data/results.json", "auto_*/results.json"):
        cands += glob.glob(os.path.join(base, pat))
    cands = [c for c in cands if "_superseded" not in c]
    if not cands:
        return {}, 0
    p = max(cands, key=os.path.getmtime)
    d = _read_json(p, {}) or {}
    res = d.get("results", []) if isinstance(d, dict) else []
    return {r.get("tc", "?"): r.get("status", "?") for r in res if isinstance(r, dict)}, os.path.getmtime(p)


def total_cases(ticket):
    d = _read_json(os.path.join(ROOT, "screens", ticket, "evidence", "testcases.json"), {}) or {}
    c = d.get("cases") if isinstance(d, dict) else None
    return len(c) if isinstance(c, list) else 0


def report_link(ticket, rel):
    if not rel:
        return ""
    rel = rel.replace("\\", "/")
    rel = re.sub(r"^evidence/", ticket + "/evidence/", rel)
    return "http://localhost:%d/%s" % (REPORT_PORT, rel)


def newest_log():
    cands = glob.glob(os.path.join(RUNS, "*", "*.log"))
    if not cands:
        return "", []
    p = max(cands, key=os.path.getmtime)
    return os.path.relpath(p, BATCH_DIR).replace("\\", "/"), _tail(p)


PUB_STATE = os.path.join(BATCH_DIR, "publish_state.json")
PUB_PROGRESS = os.path.join(BATCH_DIR, "publish_progress.json")
PUB_TEXT = {"pending": "chờ bạn trả lời y/n trên Slack", "yes": "đã trả lời y — sẽ upload ở lượt batch kế tiếp", "no": "đã trả lời n",
            "running": "đang upload Drive / ghi Sheet", "done": "xong", "failed": "lỗi", "declined": "đã từ chối"}


def publish_info():
    offers = []
    d = _read_json(PUB_STATE, {}) or {}
    for o in (d.get("offers") or {}).values():
        if isinstance(o, dict):
            offers.append({"ticket": o.get("ticket", ""), "tab": o.get("tab", ""), "status": o.get("status", ""),
                           "text": PUB_TEXT.get(o.get("status", ""), o.get("status", "")), "created": o.get("created", "")})
    offers.sort(key=lambda x: x["created"], reverse=True)
    prog = _read_json(PUB_PROGRESS)
    if isinstance(prog, dict):
        try:
            prog["age_s"] = int(time.time() - os.path.getmtime(PUB_PROGRESS))
        except OSError:
            pass
    return {"offers": offers[:12], "progress": prog if isinstance(prog, dict) else None}


def status():
    rows, err = planmod.read_plan_txt(PLAN)
    state = planmod.load_state()
    now = time.time()
    screens = []
    for r in rows:
        t = r["ticket"]
        st = state.get(t, {}) if isinstance(state.get(t), dict) else {}
        cases, mt = latest_results(t)
        counts = {}
        for s in cases.values():
            counts[s] = counts.get(s, 0) + 1
        screens.append({
            "tab": r["tab"], "ticket": t, "rerun": r["rerun"], "status": st.get("status", "CHƯA CHẠY"), "note": st.get("note", ""),
            "has_script": bool(glob.glob(os.path.join(ROOT, "screens", t, "test_hserp*.py"))), "total": total_cases(t),
            "done": len(cases), "counts": counts, "updated_s": int(now - mt) if mt else None,
            "report": report_link(t, st.get("report_path")), "cases": dict(sorted(cases.items())),
        })
    lp, tail = newest_log()
    return {"now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "lock": lock_info(), "scheduler": scheduler(),
            "plan_error": err, "publish": publish_info(), "screens": screens, "log_file": lp, "log": tail}



class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            page = open(os.path.join(BATCH_DIR, "monitor_page.html"), "rb").read()
            self._send(200, page, "text/html; charset=utf-8")
        elif path == "/api/status":
            try:
                body = json.dumps(status(), ensure_ascii=False).encode("utf-8")
            except Exception as e:
                body = json.dumps({"error": type(e).__name__}).encode()
            self._send(200, body, "application/json; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")


def main():
    ap = argparse.ArgumentParser(description="Theo doi batch TMS QA")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--open", action="store_true", help="mở trình duyệt")
    a = ap.parse_args()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = "http://localhost:%d" % a.port
    print("Theo dõi batch: " + url + "  (Ctrl+C để dừng)")
    if a.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
