"""Hàm/hằng thuần (không đụng HERE/run_job) tách từ run_batch.py: log, đọc results.json, trạng thái ca, FileLock…

Tách NGUYÊN VĂN từ batch/run_batch.py (không đổi hành vi); run_batch.py nhập lại đúng các tên này nên mọi chỗ gọi cũ vẫn chạy.
"""
from __future__ import annotations

from datetime import datetime
import glob
import json
import os
import re
import report_server
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BATCH_DIR = os.path.join(HERE, "batch")
OUT_ROOT = os.path.join(BATCH_DIR, "runs")


def log(msg: str):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def parse_windows(specs):
    out = []
    for s in specs:
        a, b = s.split("-")
        out.append((datetime.strptime(a.strip(), "%H:%M").time(), datetime.strptime(b.strip(), "%H:%M").time()))
    return out


def current_window_end(now: datetime, windows):
    """Trả về mốc kết thúc của khung chứa `now`, hoặc None nếu ngoài mọi khung."""
    for start, end in windows:
        s = now.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
        e = now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
        if s <= now < e:
            return e
    return None


def run_dir_from_file(results_file: str) -> str:
    """Thư mục của lượt chạy từ đường dẫn results.json: cấu trúc mới runs/<lượt>/data/results.json -> lên 2 cấp;
    cấu trúc cũ auto_*/results.json -> lên 1 cấp (trước đây luôn lên 2 cấp nên màn cũ bị tính nhầm thành cả thư mục evidence)."""
    if not results_file:
        return ""
    d = os.path.dirname(results_file)
    return os.path.dirname(d) if os.path.basename(d).lower() == "data" else d


def read_cases(path: str) -> dict:
    """Đọc results.json của script test -> {mã ca: trạng thái}. Chịu được vài kiểu khoá khác nhau."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    items = d.get("results") if isinstance(d, dict) else d
    out = {}
    sev = {"SKIP": 0, "PASS": 1, "BLOCKED": 2, "FAIL": 3}  # cùng một ca ghi nhiều lần -> giữ trạng thái xấu nhất, không để FAIL bị đè
    for r in items or []:
        if isinstance(r, dict):
            key = r.get("tc") or r.get("id") or r.get("case") or r.get("name")
            st = r.get("status")
            if key and st:
                k, s = str(key), str(st)
                if k not in out or sev.get(s, 2) > sev.get(out[k], 2):
                    out[k] = s
    return out


def report_link(cfg: dict, path: str) -> str:
    """Link bấm được trong Slack tới file báo cáo: <http://localhost:PORT/...|Mở báo cáo>. Không tạo được link -> '' (dùng đường dẫn thường)."""
    rs = cfg.get("report_server", {})
    if not rs.get("enabled", True) or not path:
        return ""
    port = int(rs.get("port", report_server.DEFAULT_PORT))
    url = report_server.url_for(path, port)
    if not url or not report_server.ensure_running(port):
        return ""
    return f"<{url}|Mở báo cáo>"


def read_case_info(path: str) -> dict:
    """results.json -> {mã ca ngắn: {"tc": mã đầy đủ, "name": tên, "note": ghi chú}} (để soạn câu hỏi)."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for r in (d.get("results") if isinstance(d, dict) else d) or []:
        if isinstance(r, dict) and (r.get("tc") or r.get("id")):
            tc = str(r.get("tc") or r.get("id"))
            out[case_key(tc)] = {"tc": tc, "name": str(r.get("name") or ""), "note": str(r.get("note") or r.get("reason") or "")}
    return out


def eff_account(cfg: dict, job: dict | None, row: dict | None = None) -> str:
    """Tài khoản batch THỰC SỰ dùng cho màn này: `| acc=` trong file kế hoạch > `--account` trong args của job > account trong config.json."""
    if row and row.get("account"):
        return row["account"].upper()
    args = (job or {}).get("args", [])
    for i in range(len(args) - 1, -1, -1):
        if args[i] == "--account" and i + 1 < len(args):
            return str(args[i + 1]).upper()
    return str(cfg.get("account", "HIEN")).upper()


def read_ai_tokens(path: str) -> dict:
    """Token AI mà script tự báo trong results.json (khoá "ai_tokens": {"in": N, "out": M}). Không có khoá = 0:
    batch chạy Playwright, không gọi AI nên không tốn token. Con số này là số ĐO được, không phải ước lượng."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        t = d.get("ai_tokens") if isinstance(d, dict) else None
        if isinstance(t, dict):
            return {"in": int(t.get("in") or 0), "out": int(t.get("out") or 0)}
    except (OSError, ValueError, TypeError):
        pass
    return {"in": 0, "out": 0}


def case_key(tc) -> str:
    """'TC_FUP_001' -> '001'; '1120-01' -> '01' (để so sánh/ghép kết quả giữa các lượt)."""
    m = re.search(r"([0-9A-Za-z]+)$", str(tc))
    return m.group(1) if m else str(tc)


def previous_cases(current_dir: str) -> dict:
    """Trạng thái từng ca ở lượt batch trước (để so sánh)."""
    dirs = sorted(d for d in glob.glob(os.path.join(OUT_ROOT, "*_*")) if os.path.isdir(d) and d != current_dir)
    for d in reversed(dirs):
        f = os.path.join(d, "summary.json")
        if os.path.exists(f):
            try:
                return {j["name"]: {case_key(k): v for k, v in j.get("cases", {}).items()} for j in json.load(open(f, encoding="utf-8"))["jobs"]}
            except (OSError, ValueError, KeyError):
                continue
    return {}


LABEL = {"continue": "tiếp", "skip": "bỏ qua", "stop": "dừng", "retry": "thử lại"}


EMOJI = {"continue": "✅", "skip": "⏭️", "stop": "🛑", "retry": "🔁"}


TERMINAL = ("PASS", "FAIL", "BLOCKED", "SKIP", "SKIPPED", "NOT_RUN")


class FileLock:
    """Khoá file đơn giản (O_EXCL). Khoá cũ hơn stale_s coi như treo và bị chiếm. wait_s=0: không đợi, got=False nếu đang bị giữ."""

    def __init__(self, path: str, wait_s: float = 0, stale_s: float = 1800):
        self.path, self.wait_s, self.stale_s, self.got = path, wait_s, stale_s, False

    def __enter__(self):
        end = time.time() + self.wait_s
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.got = True
                return True
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > self.stale_s:
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
                if time.time() >= end:
                    return False
                time.sleep(1)
            except OSError:
                return False

    def __exit__(self, *a):
        if self.got:
            try:
                os.remove(self.path)
            except OSError:
                pass


def _stub(job: dict, status: str, note: str) -> dict:
    return {"name": job["name"], "script": job["script"], "started": datetime.now().isoformat(timespec="seconds"), "status": status,
            "counts": {}, "fails": [], "blocked": [], "results_file": "", "note": note, "log": ""}


def log_tail(path: str, n: int = 3, width: int = 220) -> str:
    try:
        lines = [x.strip() for x in open(path, encoding="utf-8", errors="replace") if x.strip()]
    except OSError:
        return ""
    return " ⏎ ".join(x[:width] for x in lines[-n:])


def merge_cases(st: dict, cases: dict):
    for k, v in cases.items():
        if v in TERMINAL:
            st["cases"][case_key(k)] = v


def counts_of(cases: dict) -> dict:
    c: dict = {}
    for v in cases.values():
        c[v] = c.get(v, 0) + 1
    return c


def done_text(st: dict, target) -> str:
    done = {c for c, s in st["cases"].items() if s in TERMINAL}
    if target:
        return f"{len([c for c in target if c in done])}/{len(target)}"
    return f"{len(done)}/?" if done else ""


def row_updates(st: dict, target) -> str:
    """Chuỗi trạng thái ghi cuối dòng trong file kế hoạch: 'XONG 25/25 · 2026-11-29 18:20 · PASS 15 FAIL 2 BLOCKED 1'."""
    c = counts_of(st["cases"])
    parts = [f"{st['status']} {done_text(st, target)}".strip()]
    if st.get("last_run"):
        parts.append(st["last_run"])
    if c:
        parts.append(f"PASS {c.get('PASS', 0)} FAIL {c.get('FAIL', 0)} BLOCKED {c.get('BLOCKED', 0)}")
    if st["status"] in ("THIẾU SCRIPT", "LỖI", "LỖI SINH SCRIPT", "CHỜ DUYỆT SCRIPT", "ĐANG SINH SCRIPT", "CHỜ SINH SCRIPT", "SCRIPT BỊ TỪ CHỐI") and st.get("note"):
        parts.append(st["note"][:80])
    return " · ".join(parts)


UNREPAIRABLE = ("Thiếu dữ liệu test", "Chưa rõ tiêu chí", "Không vào được màn")  # nhãn của conflicts.diagnose: Claude sửa script cũng không giải quyết được


def unrepairable(cfg: dict) -> tuple:
    """Khi create_data bật, "Thiếu dữ liệu test" sửa được (Claude dựng dữ liệu [QA-AI] bằng R.fixture) nên không SKIP thẳng."""
    if (cfg.get("create_data") or {}).get("enabled"):
        return tuple(x for x in UNREPAIRABLE if x != "Thiếu dữ liệu test")
    return UNREPAIRABLE


GEN_HOLD = ("ĐANG SINH", "CHỜ DUYỆT", "TỪ CHỐI", "LỖI")  # trạng thái sinh script khiến màn CHƯA được chạy chính thức


def should_rerun(cfg: dict, r: dict, st: dict, window_id: str) -> bool:
    """Màn đã XONG ở lượt trước có phải chạy lại từ đầu không.
    - `plan.rerun_each_run=true` (mặc định): MỖI lượt batch chạy lại mọi màn đã XONG (màn CHẠY DỞ vì bị ngắt vẫn chạy tiếp, không làm lại).
    - Dòng có `| lặp`: chạy lại mỗi khung giờ (window_id đổi)."""
    if st.get("status") != "XONG":
        return False
    if cfg.get("plan", {}).get("rerun_each_run", False):
        return True
    return r.get("repeat") == "window" and st.get("window") != window_id
