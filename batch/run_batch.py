"""Chạy batch TMS QA theo lịch (Task Scheduler gọi file này). CHỈ ĐỌC — không tạo/sửa dữ liệu.

- Đọc danh sách job trong config.json (bật/tắt từng ticket bằng "enabled").
- Chỉ chạy khi giờ hiện tại nằm trong một khung "windows" (mặc định 18:00-22:00 và 04:00-06:00, giờ máy),
  trừ khi có --force. Job nào chưa kịp bắt đầu trước khi hết khung thì bỏ qua.
- Mỗi job chạy script test với --headless (không bật cửa sổ), tự đăng nhập bằng .env (tms_auth.py).
- Kết quả: batch/runs/<ngày_giờ>_<slot>/{summary.md, summary.json, job_<tên>.log}
  và bản mới nhất ở batch/runs/LATEST.md. Có so sánh với lượt batch trước (ca mới lỗi / ca đã sửa).
- Ảnh/video/trace của từng script vẫn nằm trong thư mục evidence của ticket đó như bình thường.

Chạy tay:   python batch/run_batch.py --slot manual --force
Chỉ 1 job:  python batch/run_batch.py --slot manual --force --only HSERP-1128
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # thư mục gốc dự án
BATCH_DIR = os.path.join(HERE, "batch")
OUT_ROOT = os.path.join(BATCH_DIR, "runs")
LOCK = os.path.join(BATCH_DIR, ".lock")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

sys.path.insert(0, BATCH_DIR)
import slack_notify  # noqa: E402  (gửi/hỏi qua Slack, xem slack_notify.py)
import plan as planmod  # noqa: E402  (file kế hoạch Excel + tiến độ)
import tokens as tokmod  # noqa: E402  (token Claude Code đã dùng)
import report_gen  # noqa: E402  (viết báo cáo sau mỗi màn bằng Claude chạy ngầm)
import slack_conflicts as conflicts  # noqa: E402  (hỏi ý kiến qua Slack khi ca không tự chạy được)
import report_server  # noqa: E402  (link báo cáo bấm được trong Slack, chỉ mở trên máy này)
import publish_evidence as pub  # noqa: E402  (hỏi y/n rồi đưa bằng chứng lên Drive + cập nhật Google Sheet)
import publish_sheet as psheet  # noqa: E402  (đưa bằng chứng theo ca lên Drive + ghi Sheet, dùng chung với /tms-publish)
import sheet_sync  # noqa: E402  (bước ①: đọc testcase từ Google Sheet -> testcases.json)
import script_gen  # noqa: E402  (bước ②: Claude chạy ngầm sinh script, hỏi từng ca qua Slack)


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


def acquire_lock() -> bool:
    if os.path.exists(LOCK):
        if time.time() - os.path.getmtime(LOCK) < 3 * 3600:
            return False  # lượt trước còn chạy (hoặc vừa chết < 3h)
    with open(LOCK, "w", encoding="utf-8") as f:
        f.write(f"{os.getpid()} {datetime.now().isoformat()}")
    return True


def release_lock():
    try:
        os.remove(LOCK)
    except OSError:
        pass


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


def case_detail(ticket: str, tc: str) -> dict:
    """Tên ca và dòng đầu của bước kiểm tra, lấy từ screens/<ticket>/evidence/testcases.json (đọc từ Sheet). Không có thì rỗng."""
    try:
        with open(os.path.join(HERE, "screens", ticket, "evidence", "testcases.json"), encoding="utf-8") as f:
            d = json.load(f)
        for c in d.get("cases", []):
            if str(c.get("id")) == str(tc):
                first = lambda t: next((ln.strip() for ln in str(t or "").splitlines() if ln.strip()), "")  # noqa: E731
                return {"name": first(c.get("title")), "step": first(c.get("step"))}
    except (OSError, ValueError, AttributeError):
        pass
    return {"name": "", "step": ""}


def eff_account(cfg: dict, job: dict | None, row: dict | None = None) -> str:
    """Tài khoản batch THỰC SỰ dùng cho màn này: `| acc=` trong file kế hoạch > `--account` trong args của job > account trong config.json."""
    if row and row.get("account"):
        return row["account"].upper()
    args = (job or {}).get("args", [])
    for i in range(len(args) - 1, -1, -1):
        if args[i] == "--account" and i + 1 < len(args):
            return str(args[i + 1]).upper()
    return str(cfg.get("account", "HIEN")).upper()


def raise_blocked_conflicts(nt, ticket: str, st: dict, res: dict, limit: int = 8, tab: str = "", account: str = ""):
    """Mỗi ca BLOCKED (thiếu dữ liệu / không thấy element / không rõ tiêu chí) -> 1 câu hỏi Slack, không đứng chờ.
    Tin nêu rõ: ca nào (mã + tên + nội dung kiểm), vì sao bị chặn (+ loại nguyên nhân, gợi ý), đã chạy bằng tài khoản nào, và cho chọn `t` = test tay."""
    if not nt.enabled:
        return
    info = read_case_info(os.path.join(HERE, res["results_file"])) if res.get("results_file") else {}
    roles = {**conflicts.ACCOUNT_ROLES, **{k.upper(): v for k, v in (nt.cfg.get("account_roles") or {}).items()}}
    n = 0
    for key in res.get("blocked", []):
        if n >= limit:
            nt.say(f"ℹ️ {ticket}: còn {len(res['blocked']) - n} ca BLOCKED khác, chưa hỏi để tránh dồn tin. Xem báo cáo của màn.")
            break
        i = info.get(key, {"tc": key, "name": "", "note": ""})
        problem = i["note"] or (f"Ca BLOCKED: {i['name']}" if i["name"] else "Ca BLOCKED, script không ghi rõ lý do")
        det = case_detail(ticket, i["tc"])
        label, hint = conflicts.diagnose(i["note"], account, roles)
        who = account.upper() + (f" ({roles[account.upper()]})" if account and roles.get(account.upper()) else "") if account else ""
        # script thường tự gợi ý tài khoản đúng trong ghi chú (vd "dùng --account HOANGNHAT"): lấy làm tài khoản gợi ý cho test tay
        m_acc = re.search(r"--account\s+([A-Za-z0-9_]+)", i["note"] or "")
        sug = m_acc.group(1).upper() if m_acc else ""
        if sug and sug != (account or "").upper():
            hint += f" Script gợi ý dùng tài khoản {sug}" + (f" ({roles[sug]})" if roles.get(sug) else "") + "."
        acc_for_manual = sug or account
        manual_cmd = (f'/tms-qa-test {ticket} "{tab}"' + (f" {acc_for_manual.lower()}" if acc_for_manual else "")) if tab else f"/tms-qa-test {ticket}"
        extra = {"name": det["name"] or i["name"], "step": det["step"], "account": who, "kind_label": label, "hint": hint, "manual_cmd": manual_cmd}
        c = nt.raise_conflict(ticket, i["tc"], problem,
                              "Script đã đăng nhập, mở màn hình và thử chạy ca này nhưng không kết luận được.",
                              "Chọn: test tay (t) · cho thông tin để chạy lại · bỏ qua (b) · dừng (d).", extra=extra)
        n += 1 if c else 0


def attach_report(cfg: dict, nt, res: dict, label: str, tab: str, run_dirs: list, st: dict | None = None):
    """Sau khi một màn (ticket) test xong: viết báo cáo (Claude chạy ngầm) và đo token thật đã dùng. Lỗi ở đây KHÔNG làm hỏng batch.
    Chế độ kế hoạch + when='on_change': kết quả không đổi so với báo cáo trước thì không viết lại (đỡ tốn token)."""
    rc = cfg.get("report", {})
    if not rc.get("enabled"):
        return
    run_dirs = [d for d in run_dirs if d and os.path.isdir(d)]
    if not run_dirs:
        return
    if st is not None and rc.get("when", "on_change") == "on_change":
        if st.get("report_sig") == report_gen.signature(st["cases"]) and st.get("report_path"):
            res["report"] = {"skipped": True, "ok": True, "ai": False, "html": st["report_path"], "usage": None,
                             "note": "kết quả không đổi so với báo cáo trước nên không viết lại (tiết kiệm token)"}
            _ledger(nt, label, "report", None, note="kết quả không đổi, không viết lại")
            return
    nt.state["current"] = f"{label} (đang viết báo cáo)"
    t0 = time.time()
    try:
        r = report_gen.generate(label, tab, run_dirs, cfg)
    except Exception as e:  # noqa: BLE001
        r = {"ok": False, "ai": False, "html": "", "usage": None, "turns": 0, "note": f"lỗi khi viết báo cáo: {type(e).__name__}"}
    res["report"] = r
    u = r.get("usage")
    _ledger(nt, label, "report", u, r.get("turns", 0), "" if u else (r.get("note") or "")[:80], time.time() - t0)
    if u:
        base = res.get("ai_tokens") or {"in": 0, "out": 0}
        res["ai_tokens"] = {"in": base["in"] + u["in"], "out": base["out"] + u["out"]}
    if st is not None and r.get("ok"):
        st["report_sig"], st["report_path"] = report_gen.signature(st["cases"]), r["html"]


def run_dir_of(res: dict) -> str:
    rf = res.get("results_file") or ""
    return os.path.join(HERE, run_dir_from_file(rf)) if rf else ""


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


def run_job(job: dict, cfg: dict, outdir: str, deadline: datetime | None, extra_args: list | None = None, tag: str = "") -> dict:
    name = job["name"]
    started = datetime.now()
    res = {"name": name, "script": job["script"], "started": started.isoformat(timespec="seconds"),
           "status": "RUN", "counts": {}, "fails": [], "blocked": [], "results_file": "", "note": "", "partial": False, "log": ""}
    if deadline and started >= deadline:
        res.update(status="SKIPPED", note="đã hết khung giờ trước khi kịp bắt đầu")
        return res
    cmd = [sys.executable, "-X", "utf8", "-u", job["script"], "--headless", "--account", cfg.get("account", "HIEN")] + job.get("args", []) + list(extra_args or [])
    if (cfg.get("create_data") or {}).get("enabled") and "--allow-create" not in cmd:  # người dùng cho phép 2026-12-01: batch chạy cả ca ghi dữ liệu [QA-AI]
        try:
            with open(os.path.join(HERE, job["script"]), encoding="utf-8") as _f:
                _src = _f.read()
        except OSError:
            _src = ""
        if "allow-create" in _src or "tms_runner" in _src:  # chỉ khi script hỗ trợ cờ này (tránh lỗi argparse)
            cmd.append("--allow-create")
    if "--evidence" not in cmd:  # bằng chứng THEO CA (video + ảnh theo Test case ID, có con trỏ/khung đỏ) nếu script hỗ trợ — để đưa lên Drive theo ca
        try:
            if "per-case" in ((script_cases(job) or {}).get("evidence") or []):
                cmd += ["--evidence", "per-case"]
        except Exception:  # noqa: BLE001
            pass
    logpath = os.path.join(outdir, f"job_{name}{tag}.log")
    res["log"] = os.path.basename(logpath)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", TMS_QA_HINTS_FILE=conflicts.STATE_PATH)
    log(f"▶ {name}: {' '.join(cmd[3:])}")
    try:
        with open(logpath, "w", encoding="utf-8") as lf:
            p = subprocess.run(cmd, cwd=HERE, stdout=lf, stderr=subprocess.STDOUT, env=env,
                               timeout=int(cfg.get("job_timeout_min", 60)) * 60, creationflags=NO_WINDOW)
        res["exit_code"] = p.returncode
    except subprocess.TimeoutExpired:
        res.update(status="TIMEOUT", note=f"quá {cfg.get('job_timeout_min', 60)} phút")
    ended = datetime.now()
    res["ended"] = ended.isoformat(timespec="seconds")
    res["minutes"] = round((ended - started).total_seconds() / 60, 1)
    try:
        text = open(logpath, encoding="utf-8", errors="replace").read()
    except OSError:
        text = ""
    # kết quả cuối (results.json) hoặc, nếu chạy dở, tiến độ (progress.json) do chính lượt này sinh ra
    files = [f for f in glob.glob(os.path.join(HERE, job["results_glob"])) if os.path.getmtime(f) >= started.timestamp()]
    pfiles = [f for f in glob.glob(os.path.join(HERE, job["results_glob"].replace("results.json", "progress.json"))) if os.path.getmtime(f) >= started.timestamp()]
    src = max(files, key=os.path.getmtime) if files else (max(pfiles, key=os.path.getmtime) if pfiles else None)
    if src:
        res["results_file"] = os.path.relpath(src, HERE)
        res["partial"] = not files
        cases = read_cases(src)
        res["cases"] = cases
        for st in cases.values():
            res["counts"][st] = res["counts"].get(st, 0) + 1
        res["fails"] = sorted(k for k, v in cases.items() if v == "FAIL")
        res["blocked"] = sorted(k for k, v in cases.items() if v == "BLOCKED")
        res["ai_tokens"] = read_ai_tokens(src)
    if res["status"] == "RUN":
        if re.search(r"LOGIN.*BLOCKED|đăng nhập không thành công|hết thời gian chờ đăng nhập", text):
            res.update(status="LOGIN_FAILED", note="không đăng nhập được (kiểm tra .env / form đăng nhập)")
        elif not files:
            res.update(status="ERROR", note=(f"chạy dở: đã xong {len(res.get('cases', {}))} ca rồi dừng — xem file log của job" if pfiles
                                              else "script không sinh results.json — xem file log của job"))
        else:
            res["status"] = "DONE"
    return res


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


def prune(cfg: dict, dry: bool = False) -> dict:
    """Xoá video/trace cũ hơn keep_days ngày. CHỈ động vào file nằm trong thư mục tên video / trace / _video
    dưới screens/*/evidence/. Lượt chạy có file .keep được giữ nguyên. Không bao giờ đụng ảnh, data, report, log."""
    rc = cfg.get("retention", {})
    days = int(rc.get("keep_days", 14))
    res = {"enabled": days > 0, "keep_days": days, "dry_run": dry, "files": 0, "mb": 0.0, "protected": [], "removed": []}
    if days <= 0:
        return res
    names = set(rc.get("dirs", ["video", "trace", "_video"]))
    cutoff = time.time() - days * 86400
    freed = 0
    for dp, dn, fn in os.walk(os.path.join(HERE, "screens")):
        if os.path.basename(dp) not in names:
            continue
        run = os.path.dirname(dp)
        if os.path.exists(os.path.join(run, ".keep")):
            rel = os.path.relpath(run, HERE)
            if rel not in res["protected"]:
                res["protected"].append(rel)
            dn[:] = []
            continue
        for f in fn:
            p = os.path.join(dp, f)
            try:
                if os.path.getmtime(p) >= cutoff:
                    continue
                size = os.path.getsize(p)
                if not dry:
                    os.remove(p)
                freed += size
                res["files"] += 1
                res["removed"].append(os.path.relpath(p, HERE))
            except OSError:
                continue
    res["mb"] = round(freed / 1048576, 1)
    return res


def write_summary(outdir: str, slot: str, started: datetime, jobs: list, pr: dict | None = None, overview: list | None = None, cfg: dict | None = None,
                  ledger: list | None = None):
    prev = previous_cases(outdir)
    lines = [f"# Batch TMS QA — {started:%Y-%m-%d %H:%M} ({slot})", "",
             "Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.", "",
             "| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |", "|---|---|---|---|---|---|---|---|"]
    for j in jobs:
        c = j.get("counts", {})
        lines.append(f"| {j['name']} | {j['status']} | {c.get('PASS', 0)} | {c.get('FAIL', 0)} | {c.get('BLOCKED', 0)} | {c.get('SKIP', 0)} | "
                     f"{j.get('minutes', '')} | `{run_dir_from_file(j['results_file']) or '-'}` |")
    lines.append("")
    for j in jobs:
        lines.append(f"## {j['name']}")
        if j["note"]:
            lines.append(f"- Ghi chú: {j['note']}")
        if j["fails"]:
            lines.append(f"- Ca FAIL: {', '.join(j['fails'])}")
        if j["blocked"]:
            lines.append(f"- Ca BLOCKED: {', '.join(j['blocked'])}")
        before, now = prev.get(j["name"], {}), {case_key(k): v for k, v in j.get("cases", {}).items()}
        if before and now:
            worse = sorted(k for k, v in now.items() if v in ("FAIL", "BLOCKED") and before.get(k) == "PASS")
            better = sorted(k for k, v in now.items() if v == "PASS" and before.get(k) in ("FAIL", "BLOCKED"))
            lines.append(f"- So với lượt trước: xấu đi {worse or 'không có'}; tốt lên {better or 'không có'}")
        elif not before:
            lines.append("- So với lượt trước: chưa có lượt trước để so.")
        lines.append(f"- Log chi tiết: `{j.get('log') or 'job_' + j['name'] + '.log'}`")
        lines.append("")
    if overview:
        lines += ["## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)", "", "| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |", "|---|---|---|---|---|"]
        for o in overview:
            lines.append(f"| {o['ticket']} | {'Có' if o['enabled'] else 'Không'} | {o['status']} | {o.get('done_text', '')} | {o.get('note', '')} |")
        lines.append("")
    if cfg is not None:
        led = ledger if ledger is not None else []
        ledger_fill(led, jobs)
        lines += ["## Token theo từng bước (lượt này)", "",
                  "Số đo thật từ `usage` của từng lần gọi `claude -p`. Bước không gọi AI (đọc Sheet, chạy Playwright, upload Drive/Sheet) luôn là 0.", ""]
        for t in dict.fromkeys(e["ticket"] for e in led):
            lines.append(f"### {t}")
            lines += [x.strip() for x in ledger_screen_lines(led, t, md=True)]
            lines.append("")
        lines += ["### Cả lượt", ""] + ledger_run_lines(led, md=True) + [""]
    if pr is not None:
        lines.append("## Dọn dẹp video/trace cũ")
        if not pr.get("enabled"):
            lines.append("- Đang tắt (keep_days = 0).")
        else:
            verb = "sẽ xoá (chạy thử)" if pr.get("dry_run") else "đã xoá"
            lines.append(f"- Quy tắc: video/trace cũ hơn {pr['keep_days']} ngày. Lượt này {verb} {pr['files']} file, {pr['mb']} MB.")
            if pr.get("protected"):
                lines.append(f"- Được giữ nguyên (có .keep): {', '.join(pr['protected'])}")
        lines.append("")
    md = "\n".join(lines)
    with open(os.path.join(outdir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"slot": slot, "started": started.isoformat(timespec="seconds"), "jobs": jobs}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT_ROOT, "LATEST.md"), "w", encoding="utf-8") as f:
        f.write(md)


# Các bước của một màn, theo thứ tự hiển thị trong bảng token: (khoá, tên, có gọi Claude không).
# Bước không gọi AI luôn hiện 0 để người đọc thấy rõ chỗ nào tốn, chỗ nào không.
TOKEN_STEPS = [
    ("sheet", "Đọc Google Sheet", False),
    ("gen", "Sinh script (phân tích Jira/Figma + viết + chạy thử)", True),
    ("run", "Chạy test (Playwright)", False),
    ("repair", "Sửa ca BLOCKED", True),
    ("report", "Viết báo cáo", True),
    ("upload", "Upload Drive + ghi Sheet", False),
]
STEP_NAME = {k: n for k, n, _ in TOKEN_STEPS}


def _blank_tok() -> dict:
    return {"in": 0, "out": 0, "cache_read": 0, "cost": 0.0, "turns": 0, "calls": 0, "sec": 0.0, "note": ""}


def fmt_dur(sec: float) -> str:
    sec = int(round(sec or 0))
    h, rem = divmod(sec, 3600)
    m, s_ = divmod(rem, 60)
    return (f"{h} giờ {m} phút" if h else f"{m} phút {s_} giây" if m else f"{s_} giây")


def ledger_add(ledger: list, ticket: str, step: str, usage: dict | None, turns: int = 0, note: str = "", sec: float = 0.0) -> dict:
    """Ghi token của MỘT lần gọi Claude vào sổ của lượt (cùng ticket + bước thì cộng dồn). usage = {in, out, cache_read, cost}."""
    e = next((x for x in ledger if x["ticket"] == ticket and x["step"] == step), None)
    if e is None:
        e = {"ticket": ticket, "step": step, **_blank_tok()}
        ledger.append(e)
    u = usage or {}
    e["in"] += int(u.get("in", 0) or 0)
    e["out"] += int(u.get("out", 0) or 0)
    e["cache_read"] += int(u.get("cache_read", 0) or 0)
    e["cost"] = round(e["cost"] + float(u.get("cost", 0.0) or 0.0), 4)
    e["turns"] += int(turns or 0)
    e["sec"] = round(e.get("sec", 0.0) + float(sec or 0.0), 1)
    e["calls"] += 1 if usage else 0
    if note:
        e["note"] = note
    return e


def ledger_sum(entries: list) -> dict:
    s = _blank_tok()
    for e in entries:
        for k in ("in", "out", "cache_read", "turns", "calls"):
            s[k] += e.get(k, 0)
        s["sec"] = round(s["sec"] + e.get("sec", 0.0), 1)
        s["cost"] = round(s["cost"] + e.get("cost", 0.0), 4)
    return s


def _tok_text(s: dict, md: bool = False) -> str:
    b = "**" if md else "*"
    t = f"{b}{tokmod.fmt(s['in'] + s['out'])}{b} (vào {tokmod.fmt(s['in'])} · ra {tokmod.fmt(s['out'])})"
    if s.get("cost"):
        t += f" · ≈ ${s['cost']:.2f}"
    if s.get("turns"):
        t += f" · {s['turns']} lượt xử lý"
    t += f" · ⏱ {fmt_dur(s.get('sec', 0))}"
    return t


def ledger_screen_lines(ledger: list, ticket: str, md: bool = False) -> list:
    """Bảng token MỘT màn trong lượt này: đủ mọi bước (bước không dùng AI ghi 0) + dòng tổng màn."""
    mine = [e for e in ledger if e["ticket"] == ticket]
    out = []
    for key, name, ai in TOKEN_STEPS:
        e = next((x for x in mine if x["step"] == key), None)
        used = (e["in"] + e["out"]) if e else 0
        dur = f" · ⏱ {fmt_dur(e.get('sec', 0))}" if e else " · ⏱ 0 giây"
        if used:
            out.append(f"   • {name}: {_tok_text(e, md)}" + (f" — {e['note']}" if e.get("note") else ""))
        elif e and e.get("note"):
            out.append(f"   • {name}: 0 ({e['note']}){dur}")
        else:
            out.append(f"   • {name}: 0 ({'lượt này không cần' if ai else 'không dùng AI'}){dur}")
    out.append(f"   = Tổng màn này: {_tok_text(ledger_sum(mine), md)}")
    return out


def ledger_run_lines(ledger: list, md: bool = False) -> list:
    """Bảng token CẢ LƯỢT: từng màn (chỉ bước tốn token), cộng theo bước, rồi dòng tổng."""
    out = []
    tickets = list(dict.fromkeys(e["ticket"] for e in ledger))
    for t in tickets:
        mine = [e for e in ledger if e["ticket"] == t and e["in"] + e["out"]]
        if not mine:
            out.append(f"• {t}: 0 (không gọi AI)")
            continue
        parts = [f"{STEP_NAME.get(e['step'], e['step'])} {tokmod.fmt(e['in'] + e['out'])}" for e in
                 sorted(mine, key=lambda x: [k for k, _, _ in TOKEN_STEPS].index(x["step"]) if x["step"] in STEP_NAME else 99)]
        out.append(f"• {t}: " + " · ".join(parts) + f" → {tokmod.fmt(ledger_sum(mine)['in'] + ledger_sum(mine)['out'])}")
    by_step = []
    for key, name, _ in TOKEN_STEPS:
        s = ledger_sum([e for e in ledger if e["step"] == key])
        by_step.append(f"{name}: {tokmod.fmt(s['in'] + s['out'])}")
    out.append("Theo bước: " + " · ".join(by_step))
    b = "**" if md else "*"
    tot = ledger_sum(ledger)
    out.append(f"🔢 {b}Tổng token cả lượt: {tokmod.fmt(tot['in'] + tot['out'])}{b} (vào {tokmod.fmt(tot['in'])} · ra {tokmod.fmt(tot['out'])})"
               + (f" · ≈ ${tot['cost']:.2f} (quy đổi theo giá API)" if tot["cost"] else "")
               + (f" · đọc lại cache {tokmod.fmt(tot['cache_read'])} (không tính)" if tot["cache_read"] else ""))
    return out


def ledger_fill(ledger: list, jobs: list):
    """Màn không qua sổ (chế độ không kế hoạch / job cũ): ghi số token script tự báo vào bước chạy test để màn vẫn có dòng trong bảng."""
    for j in jobs:
        if not any(e["ticket"] == j["name"] for e in ledger):
            t = j.get("ai_tokens") or {}
            ledger_add(ledger, j["name"], "run", t if sum(t.values()) else None)


def machine_today_line(cfg: dict, batch_total: int) -> str:
    """Dòng riêng: token Claude Code trên máy hôm nay (đọc nhật ký phiên, ước tính, đã gồm cả batch). KHÔNG cộng vào tổng batch."""
    try:
        day = tokmod.used(tokmod.collect("project")["day"])
    except Exception:  # noqa: BLE001
        return ""
    if not day:
        return ""
    return (f"🖥️ Claude Code dự án này trên máy hôm nay (ước tính từ nhật ký, gồm cả batch): {tokmod.fmt(day)}"
            f" → chạy tay ≈ {tokmod.fmt(max(day - batch_total, 0))}. Không cộng vào tổng batch.")


def _ledger(nt, ticket: str, step: str, usage: dict | None, turns: int = 0, note: str = "", sec: float = 0.0):
    led = getattr(nt, "tok_steps", None)
    if led is not None:
        ledger_add(led, ticket, step, usage, turns, note, sec)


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


def spawn_publish_watcher():
    """Bật tiến trình nền --watch nếu chưa có (không cửa sổ, ưu tiên thấp). Lỗi thì bỏ qua: tác vụ Task Scheduler vẫn quét dự phòng."""
    try:
        with FileLock(os.path.join(BATCH_DIR, ".watch.lock"), wait_s=0) as got:
            if not got:
                return  # đã có watcher
        exe = sys.executable
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        subprocess.Popen([pyw if os.path.exists(pyw) else exe, os.path.join(BATCH_DIR, "run_batch.py"), "--watch"], cwd=HERE,
                         creationflags=NO_WINDOW | 0x00004000 | 0x00000008, stdin=subprocess.DEVNULL,  # BELOW_NORMAL | DETACHED
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:  # noqa: BLE001
        log(f"Không bật được tiến trình nền upload ({type(e).__name__})")


def watch_publish(once: bool, poll_s: float = 20.0) -> int:
    """--process-publish (once) / --watch: đọc y/n trong Slack và upload; --watch lặp đến khi không còn offer nào chờ."""
    cfg = json.load(open(os.path.join(BATCH_DIR, "config.json"), encoding="utf-8"))
    if not once:
        lk = FileLock(os.path.join(BATCH_DIR, ".watch.lock"), wait_s=0, stale_s=600)
        if not lk.__enter__():
            return 0  # đã có watcher khác
    try:
        idle = 0
        while True:
            try:
                st = pub.PublishStore()
                busy = [o for o in st.data["offers"].values() if o["status"] in ("pending", "yes", "no", "running")]
                if busy:
                    idle = 0
                    nt = Notifier(cfg, "publish", datetime.now())
                    nt.process_publish()
                else:
                    idle += 1
                if not once:
                    try:
                        os.utime(os.path.join(BATCH_DIR, ".watch.lock"))  # giữ khoá còn "tươi"
                    except OSError:
                        pass
            except Exception as e:  # noqa: BLE001  (lỗi mạng/Slack: ngủ rồi thử lại, không sập)
                log(f"watch: {type(e).__name__}")
            if once or idle >= 2:
                return 0
            time.sleep(poll_s)
    finally:
        if not once:
            lk.__exit__()


class Notifier:
    """Thông báo & hỏi-đáp qua Slack (DM). Lỗi Slack KHÔNG BAO GIỜ làm hỏng batch; không cấu hình thì im lặng.
    Mỗi tin chính (bắt đầu, tiến độ, câu hỏi, tổng kết) kèm dòng Token."""

    def __init__(self, cfg: dict, slot: str, started: datetime):
        sc = cfg.get("slack", {})
        self.cfg = cfg
        self.slack = None
        self.slot, self.started = slot, started
        self.hb = max(0.05, float(sc.get("heartbeat_min", 60))) * 60
        self.ask_min = float(sc.get("ask_timeout_min", 30))
        self.state = {"total": 0, "done": 0, "current": "", "glob": "", "since": 0.0, "finished": [], "stage": "", "issues": []}
        self._stop = threading.Event()
        if sc.get("enabled", False):
            creds = slack_notify.load_env()
            if creds:
                self.slack = slack_notify.Slack(*creds)
            else:
                log("Slack: đã bật trong config nhưng thiếu SLACK_BOT_TOKEN / SLACK_USER_ID trong .env -> chạy không có Slack.")
        self.store = conflicts.ConflictStore() if self.slack else None  # câu hỏi "case không tự chạy được" đang chờ trả lời
        self.pubs = pub.PublishStore() if self.slack else None  # lời đề nghị "đưa lên Drive + cập nhật Sheet" đang chờ y/n
        self._warned_google = False
        self.tok_steps: list = []  # sổ token của lượt này: mỗi dòng {ticket, step, in, out, cache_read, cost, turns, calls, note}
        self.windows =cfg.get("windows", ["18:00-22:00", "04:00-06:00"])
        self._clock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.slack is not None

    def say(self, text: str, thread_ts: str | None = None, footer: bool = False) -> str | None:
        if not self.slack:
            return None
        if footer and self.cfg.get("slack", {}).get("token_footer"):  # mặc định TẮT: token được báo theo từng màn
            text = text + "\n\n" + tokmod.footer(self.cfg)
        try:
            ts = self.slack.post(text, thread_ts)
        except Exception as e:  # noqa: BLE001
            ts = None
            log(f"Slack: lỗi khi gửi ({type(e).__name__})")
        if ts is None:
            log("Slack: gửi tin thất bại (kiểm tra token / quyền / SLACK_USER_ID).")
        return ts

    def start(self, note: str = "", screens: list | None = None):
        if not self.enabled:
            return
        gc = self.cfg.get("gen", {})
        modes = [("tự duyệt script khi chạy thử đạt" if gc.get("auto_approve", True) else "script chờ bạn duyệt y/n"),
                 ("Claude đọc Jira/Figma (MCP chỉ-đọc) để phân tích ca chưa rõ" if gc.get("mcp", {}).get("enabled") else "không dùng Jira/Figma"),
                 "ca không giải quyết được -> SKIP (không hỏi)"]
        lst = ("\n📋 Sẽ chạy " + str(len(screens)) + " màn: " + " · ".join(screens[:12]) + (" …" if len(screens) > 12 else "")) if screens else ""
        self.say(f"🚀 *Batch TMS QA ({self.slot})* bắt đầu lúc {self.started:%H:%M}. Chỉ đọc. {note}{lst}\n"
                 f"⚙️ {'; '.join(modes)}.\nMỗi {round(self.hb / 60)} phút tôi báo tiến độ 1 lần, xong sẽ gửi tổng kết.", footer=True)
        threading.Thread(target=self._beat, daemon=True).start()

    def stage(self, text: str):
        """Giai đoạn đang làm (hiện trong tin báo mỗi giờ): đọc Sheet / phân tích / sinh script / chạy / sửa BLOCKED / viết báo cáo."""
        self.state["stage"] = text

    def issue(self, text: str):
        if text not in self.state["issues"]:
            self.state["issues"].append(text)

    def finished_lines(self) -> list:
        out = []
        for f in self.state.get("finished", []):
            c = f.get("counts", {})
            out.append(f"  • {f['name']} — {f['status']}: ✅ {c.get('PASS', 0)} · ❌ {c.get('FAIL', 0)} · ⛔ {c.get('BLOCKED', 0)} · ⏭️ {c.get('SKIP', 0) + c.get('SKIPPED', 0)}"
                       f" · 🔢 {tokmod.fmt(f.get('tokens', 0))}")
        return out

    def _progress_text(self) -> str:
        st = self.state
        if not st.get("glob"):
            return ""
        try:
            files = [f for f in glob.glob(os.path.join(HERE, st["glob"])) if os.path.getmtime(f) >= st["since"]]
            if files:
                return f" · ca đã xong trong lượt chạy hiện tại: {len(read_cases(max(files, key=os.path.getmtime)))}"
        except OSError:
            pass
        return ""

    def _beat(self):
        while not self._stop.wait(self.hb):
            st = self.state
            mins = int((datetime.now() - self.started).total_seconds() // 60)
            self.poll_conflicts()  # kiểm tra câu trả lời ở mỗi lần báo hằng giờ
            self.poll_publish()
            msg = (f"⏳ *Batch ({self.slot})* đang chạy {mins} phút · đã chạy *{st['done']}/{st['total']} màn*.\n"
                   f"Đang chạy: {st.get('current') or '-'}" + (f" — {st['stage']}" if st.get("stage") else "") + f"{self._progress_text()}")
            fl = self.finished_lines()
            if fl:
                msg += "\nĐã xong:\n" + "\n".join(fl)
            if st.get("issues"):
                msg += "\n⚠️ Vấn đề: " + " | ".join(st["issues"][-5:])
            if self.pending_line():
                msg += "\n" + self.pending_line()
            self.say(msg, footer=True)

    def ask(self, text: str, options: list, until_ts: float) -> str | None:
        """Hỏi qua Slack và chờ trả lời tới `until_ts`. Trả về continue/skip/stop/retry hoặc None (hết hạn / không có Slack)."""
        if not self.slack:
            return None
        hint = " / ".join(f"`{LABEL[o]}` {EMOJI[o]}" for o in options)
        wait_min = max(1, round((until_ts - time.time()) / 60))
        ts = self.say(f"❓ {text}\nTrả lời trong thread hoặc bấm reaction: {hint}\n_(chờ tối đa khoảng {wait_min} phút)_", footer=True)
        if ts is None:
            return None
        try:
            d = self.slack.wait_decision(ts, until_ts)
        except Exception as e:  # noqa: BLE001
            log(f"Slack: lỗi khi chờ trả lời ({type(e).__name__})")
            return None
        self.say(f"Đã nhận: *{LABEL.get(d, '(hết hạn, không có trả lời)')}*" if d else "⌛ Hết hạn chờ, không có trả lời.", ts)
        return d if d in options else None

    # ---- câu hỏi "case không tự chạy được" (KHÔNG đứng chờ; trả lời được thu ở mỗi lần báo hằng giờ và trước khi sang ticket khác)
    def raise_conflict(self, ticket: str, tc: str, problem: str, tried: str, need: str, kind: str = "run", extra: dict | None = None) -> dict | None:
        """kind: run (ca BLOCKED khi chạy) · gen (Claude hỏi khi viết script) · gen_approve (hỏi y/n dùng script)."""
        if not self.slack or not self.store:
            return None
        with self._clock:
            if self.store.find_open(ticket, tc, kind):
                return None  # đã có câu hỏi đang mở cho ca này
            c = self.store.create(ticket, tc, problem, tried, need, kind=kind, extra=extra)
            try:
                ok = conflicts.post_conflict(self.store, self.slack, c)
            except Exception as e:  # noqa: BLE001
                ok = False
                log(f"Slack: lỗi khi gửi câu hỏi ({type(e).__name__})")
            if not ok:
                c["status"] = "unsent"
                self.store.save()
                return None
            return c

    def poll_conflicts(self):
        """Thu trả lời (chỉ từ đúng SLACK_USER_ID). Ngoài khung giờ chạy: báo 🕓 và để khung kế tiếp xử lý."""
        if not self.slack or not self.store:
            return
        with self._clock:
            try:
                got = conflicts.collect_replies(self.store, self.slack, self.slack.user_id)
            except Exception as e:  # noqa: BLE001
                log(f"Slack: lỗi khi đọc trả lời ({type(e).__name__})")
                return
            now = datetime.now()
            if got and not conflicts.in_window(now, self.windows):
                nxt = conflicts.next_window_text(now, self.windows)
                for c, _a, _i in got:
                    self.say(conflicts.build_ack_message("deferred", next_window=nxt), c["ts"])

    # ---- đưa bằng chứng lên Drive + cập nhật Sheet (chỉ khi bạn trả lời `y`) — dùng chung logic với /tms-publish (batch/publish_sheet.py)
    def prepare_offer(self, ticket: str, tab: str, st: dict, run_dirs: list):
        """Tính trước (chỉ ĐỌC Sheet) việc sẽ làm nếu bạn trả lời `y`, trả về {"text", ...} để gắn vào tin "Màn hoàn thành"; None nếu không có gì để đề nghị."""
        if not self.slack or not self.pubs:
            return None
        why = pub.config_problem(pub.load_cfg())
        if why:
            if not self._warned_google:
                self._warned_google = True
                self.issue(f"chưa upload được Drive/Sheet: {why}")
            return None
        sig = pub.PublishStore.signature(ticket, st.get("cases", {}))
        if self.pubs.find(sig):
            return None  # đã hỏi cho đúng kết quả này
        usable = [d for d in run_dirs if d and psheet.has_case_evidence(d)]
        if not usable:
            self.issue(f"{ticket}: chưa có bằng chứng theo ca (script chưa hỗ trợ --evidence per-case) nên không đề nghị upload")
            return None
        screen = psheet.load_testcases(ticket).get("title") or ticket
        exclude = sorted(k for k, v in st.get("cases", {}).items() if v in ("SKIP", "SKIPPED", "NOT_RUN"))
        try:
            r = psheet.publish(ticket, tab, screen, usable, apply=False, exclude=set(exclude))
        except Exception as e:  # noqa: BLE001
            r = {"error": type(e).__name__}
        if r.get("error"):
            self.issue(f"{ticket}: chưa xem trước được upload ({str(r['error'])[:80]})")
            return None
        if r["nothing"]:
            return None  # không có gì mới (đã ghi rồi / mọi ca không có trong Sheet): khỏi hỏi vô ích
        return {"sig": sig, "ticket": ticket, "tab": tab, "screen": screen, "run_dirs": usable, "exclude": exclude, "text": psheet.build_offer_text(tab, screen, r)}

    def register_offer(self, offer: dict, ts):
        """Gắn lời đề nghị vào tin "Màn hoàn thành" vừa gửi: `y`/`n` trả lời trong thread của chính tin đó."""
        if not offer or not self.pubs:
            return
        ts = ts or ""
        self.pubs.create(offer["sig"], offer["ticket"], offer["tab"], [os.path.relpath(d, HERE) for d in offer["run_dirs"]],
                         channel=(self.slack.channel or "") if ts else "", ts=ts, status="pending" if ts else "unsent",
                         screen=offer["screen"], exclude=offer.get("exclude", []))
        if ts:
            spawn_publish_watcher()  # gõ y -> tiến trình nền thấy trong vài chục giây và tự upload

    def poll_publish(self):
        """Chỉ THU câu trả lời y/n (an toàn gọi từ luồng báo hằng giờ); việc upload làm ở process_publish() trong luồng chính."""
        if not self.slack or not self.pubs:
            return
        with self._clock:
            try:
                pub.collect_answers(self.pubs, self.slack, self.slack.user_id)
            except Exception as e:  # noqa: BLE001
                log(f"Slack: lỗi khi đọc trả lời y/n ({type(e).__name__})")

    def process_publish(self):
        if not self.slack or not self.pubs:
            return
        with FileLock(os.path.join(BATCH_DIR, ".publish.lock"), wait_s=0) as got:
            if got:  # tiến trình khác (batch/watcher) đang upload -> bỏ qua, khỏi upload hai lần
                self._process_publish_locked()

    def _process_publish_locked(self):
        self.pubs = pub.PublishStore()  # đọc lại: tiến trình khác có thể vừa đổi trạng thái
        self.poll_publish()
        for o in self.pubs.answered():
            t = o["ticket"]
            if o["status"] == "no":
                self.say(pub.build_ack_message("no", ticket=t), o["ts"])
                o["status"] = "declined"
                self.pubs.save()
                continue
            o["status"] = "running"
            self.pubs.save()
            self.say(pub.build_ack_message("yes_start"), o["ts"])
            started = datetime.now().isoformat(timespec="seconds")

            def prog(stage, done=0, total=0, sent=0, skipped=0, cur="", detail="", t=t, o=o, started=started):
                # tiến độ cho web theo dõi (monitor_server.py): chỉ tên ticket/số file/đường dẫn tương đối, không có dữ liệu nhạy cảm
                try:
                    pp = os.path.join(BATCH_DIR, "publish_progress.json")
                    with open(pp + ".tmp", "w", encoding="utf-8") as pf:
                        json.dump({"ticket": t, "tab": o["tab"], "stage": stage, "files_done": done, "files_total": total, "sent": sent,
                                   "skipped": skipped, "current": cur, "detail": detail, "started": started,
                                   "updated": datetime.now().isoformat(timespec="seconds")}, pf, ensure_ascii=False)
                    os.replace(pp + ".tmp", pp)
                except OSError:
                    pass
            try:
                run_dirs = [os.path.join(HERE, d) for d in o["run_dirs"]]
                screen = o.get("screen") or psheet.load_testcases(t).get("title") or t
                prog("drive", 0, 0)
                r = psheet.publish(t, o["tab"], screen, run_dirs, apply=True, progress=lambda d, n, rel: prog("drive", d, n, cur=rel),
                                   exclude=set(o.get("exclude") or []))
                if r["error"]:
                    raise RuntimeError(r["error"])
                self.say(psheet.build_done_message(t, r), o["ts"])
                o["status"] = "done"
                prog("done", r["files_n"], r["files_n"], r["sent"], r["skipped_files"], "", f"Sheet: ghi {r['written']} ô")
            except Exception as e:  # noqa: BLE001  (không đưa chi tiết lỗi có thể chứa thông tin nhạy cảm; chỉ tên lỗi + lý do cấu hình)
                why = str(e) if isinstance(e, RuntimeError) else type(e).__name__
                self.say(pub.build_ack_message("error", ticket=t, why=why[:150]), o["ts"])
                o["status"] = "failed"
                prog("error", detail=why[:150])
                log(f"Publish {t}: lỗi {type(e).__name__}")
            self.pubs.save()

    def pending_line(self) -> str:
        return conflicts.pending_line(self.store.pending()) if self.store else ""

    def apply_answers(self, state: dict):
        """Áp các trả lời đã thu vào tiến độ ticket: skip -> SKIPPED; stop -> dừng ticket; thông tin -> chạy lại ca với thông tin đó."""
        if not self.store:
            return
        with self._clock:
            for c in self.store.answered():
                st = state.get(c["ticket"])
                key = case_key(c["tc"])
                if st is None:
                    self.store.mark_done(c)
                    continue
                if (c.get("kind") or "run") != "run":
                    self._apply_gen_answer(c, st)
                    self.store.mark_done(c)
                    continue
                if c["action"] == conflicts.MANUAL:
                    st["cases"][key] = "SKIPPED"  # không chạy lại; ghi nhận là làm tay
                    st.setdefault("manual", {})[key] = (c.get("extra") or {}).get("manual_cmd", "")
                    self.say(conflicts.build_ack_message(conflicts.MANUAL, tc=c["tc"], cmd=(c.get("extra") or {}).get("manual_cmd", "")), c["ts"])
                elif c["action"] == conflicts.SKIP:
                    st["cases"][key] = "SKIPPED"
                    self.say(conflicts.build_ack_message(conflicts.SKIP, tc=c["tc"]), c["ts"])
                elif c["action"] == conflicts.STOP:
                    st["stopped"] = True
                    rem = [x for x in st.get("target", []) if st["cases"].get(x) not in TERMINAL]
                    self.say(conflicts.build_ack_message(conflicts.STOP, ticket=c["ticket"], remaining=len(rem)), c["ts"])
                else:
                    st["cases"].pop(key, None)  # bỏ kết quả cũ -> ca này nằm trong danh sách còn lại, chạy lại ở lần sau
                    st.setdefault("hints", {})[key] = c["answer"]  # dữ liệu, không phải lệnh; script đọc qua TMS_QA_HINTS_FILE nếu hỗ trợ
                    if st.get("status") == "XONG":
                        st["status"] = "CHẠY DỞ"
                    now = datetime.now()
                    when = f"{now:%H:%M}" if conflicts.in_window(now, self.windows) else conflicts.next_window_text(now, self.windows)
                    self.say(conflicts.build_ack_message(conflicts.INFO, tc=c["tc"], rerun_time=when), c["ts"])
                self.store.mark_done(c)

    def _apply_gen_answer(self, c: dict, st: dict):
        """Trả lời cho câu hỏi lúc sinh script (kind gen) hoặc câu hỏi duyệt script (kind gen_approve). Nội dung là DỮ LIỆU."""
        g = st.setdefault("gen", {})
        ans = g.setdefault("answers", {})
        if c.get("kind") == "gen_approve":
            word = (c.get("answer") or "").strip().lower()
            if c["action"] == conflicts.INFO and word in ("y", "yes", "ok", "có", "co"):
                g["status"] = "ĐÃ DUYỆT"
                st.update(status="CHƯA CHẠY", note="script do Claude sinh, đã duyệt")
                self.say(f"✅ {c['ticket']} · dùng script này, chạy chính thức ở lượt batch kế tiếp", c["ts"])
            elif c["action"] in (conflicts.SKIP, conflicts.STOP, conflicts.MANUAL) or word in ("n", "no", "không", "khong"):
                g["status"] = "TỪ CHỐI"
                st.update(status="SCRIPT BỊ TỪ CHỐI", note="bạn trả lời n; làm tay bằng /tms-new-ticket")
                self.say(f"⏭️ {c['ticket']} · không dùng script tự sinh. Làm tay bằng `/tms-new-ticket {c['ticket']}`", c["ts"])
            else:
                ans["SCRIPT"] = c.get("answer", "")
                self.say(f"✏️ {c['ticket']} · đã nhận góp ý, Claude sửa script ở lượt tới rồi hỏi lại", c["ts"])
            return
        if c["action"] == conflicts.STOP:  # dừng hỏi: mọi ca đang chờ của màn này -> làm tay
            for o in self.store.pending():
                if o["ticket"] == c["ticket"] and o.get("kind") == "gen":
                    ans[o["tc"]] = script_gen.MANUAL
                    o.update(status="answered", action=conflicts.SKIP, answer="")
                    self.store.mark_done(o)
            ans[c["tc"]] = script_gen.MANUAL
            self.say(f"🔴 {c['ticket']} · dừng hỏi; các ca đang chờ để làm tay", c["ts"])
        elif c["action"] in (conflicts.SKIP, conflicts.MANUAL):
            ans[c["tc"]] = script_gen.MANUAL
            self.say(f"⏭️ {c['tc']} · để làm tay", c["ts"])
        else:
            ans[c["tc"]] = c.get("answer", "")
            self.say(f"🛠️ {c['tc']} · đã nhận, Claude viết ca này ở lượt tới (các ca khác không bị ảnh hưởng)", c["ts"])

    def screen_done(self, res: dict, label: str, outdir: str, done_txt: str = "", cum: dict | None = None,
                    skips: dict | None = None, offer_text: str = ""):
        """Gửi NGAY khi chạy xong một màn (ticket): kết quả, ca bị bỏ qua + lý do, báo cáo, token và (nếu có) câu hỏi upload. Trả về ts của tin."""
        if not self.enabled:
            return None
        c = res.get("counts", {})
        tk = res.get("ai_tokens") or {"in": 0, "out": 0}
        used = tk["in"] + tk["out"]
        ok = res["status"] == "DONE" and not res.get("fails")
        icon = "✅" if ok else ("⚠️" if res["status"] == "DONE" else "❌")
        lines = [f"{icon} *Màn {label}* xong — {res.get('plan_status') or res['status']}" + (f" ({done_txt} ca)" if done_txt else "")
                 + f" · mất {res.get('minutes', '?')} phút.",
                 f"✅ {c.get('PASS', 0)} · ❌ {c.get('FAIL', 0)} · ⛔ {c.get('BLOCKED', 0)} · ⏭️ SKIP {c.get('SKIP', 0) + c.get('SKIPPED', 0)}"
                 + (f" — FAIL: {', '.join(res['fails'])}" if res.get("fails") else "")]
        if skips:
            lines.append(f"⏭️ *Ca bị bỏ qua ({len(skips)}):*")
            for k, why in list(skips.items())[:10]:
                lines.append(f"   • {k}: {why}")
            if len(skips) > 10:
                lines.append(f"   …và {len(skips) - 10} ca nữa (xem báo cáo)")
        if res.get("note"):
            lines.append(f"Ghi chú: {res['note']}")
        waiting = [c for c in (self.store.pending() if self.store else []) if c["ticket"] == label]
        if waiting:  # ca đang chờ trả lời được tính vào "Chưa chạy"
            lines.append(f"⏳ Chưa chạy: {len(waiting)} ca (đang chờ bạn trả lời)")
            lines.append(self.pending_line())
        try:
            before, now = previous_cases(outdir).get(label, {}), {case_key(k): v for k, v in res.get("cases", {}).items()}
            if before and now:
                worse = sorted(k for k, v in now.items() if v in ("FAIL", "BLOCKED") and before.get(k) == "PASS")
                better = sorted(k for k, v in now.items() if v == "PASS" and before.get(k) in ("FAIL", "BLOCKED"))
                if worse:
                    lines.append(f"⚠️ Mới xấu đi so với lượt trước: {', '.join(worse)}")
                if better:
                    lines.append(f"👍 Đã tốt lên: {', '.join(better)}")
        except Exception:  # noqa: BLE001
            pass
        rp = res.get("report")
        if rp:
            path = os.path.join(HERE, rp["html"]) if rp.get("html") else ""
            link = report_link(self.cfg, path)
            if rp.get("skipped"):
                lines.append(f"📄 Không viết báo cáo mới: {rp['note']}. Báo cáo hiện có: " + (f"👉 {link}" if link else f"`{path}`"))
            elif path:
                kind = "do Claude viết" if rp.get("ai") else "bản cơ bản, không AI"
                lines.append(f"📄 *Báo cáo* ({kind}): " + (f"👉 {link} (bấm được khi đang dùng máy này)" if link else f"`{path}` (mở trên máy này)"))
                lines.append("   (Muốn link Artifact trên claude.ai: nhờ Claude Code \"publish báo cáo mới nhất\".)")
            if rp.get("note") and not rp.get("skipped"):
                lines.append(f"   ⚠️ {rp['note']}")
        mine = [e for e in self.tok_steps if e["ticket"] == label]
        if not mine and used:  # gọi screen_done mà không qua sổ (job cũ): vẫn ghi số script tự báo vào bước chạy test
            ledger_add(self.tok_steps, label, "run", tk)
        lines.append("🔢 *Token theo từng bước (lượt này):*")
        lines += ledger_screen_lines(self.tok_steps, label)
        used = sum(e["in"] + e["out"] for e in self.tok_steps if e["ticket"] == label)
        if cum and (cum["in"] + cum["out"]) != used:
            lines.append(f"   Tích lũy qua các lượt chạy của màn này (phân tích + sinh script + báo cáo): {tokmod.fmt(cum['in'] + cum['out'])}.")
        if offer_text:
            # Dòng token ngay trong câu hỏi upload: tổng token màn này đã tốn (0 nếu không gọi AI); bước upload tự nó luôn là 0
            tot = ledger_sum([e for e in self.tok_steps if e["ticket"] == label])
            n = tot["in"] + tot["out"]
            tok_line = (f"• 🔢 Token đã tốn cho màn này: *{tokmod.fmt(n)}* (vào {tokmod.fmt(tot['in'])} · ra {tokmod.fmt(tot['out'])})" if n
                        else "• 🔢 Token đã tốn cho màn này: *0*") + " · riêng bước upload: *0* (không gọi AI)" + f" · ⏱ Tổng thời gian xử lý màn này: *{fmt_dur(tot.get('sec', 0))}*"
            head, sep, tail = offer_text.rpartition("\n\n↩️")
            offer_text = (head + "\n" + tok_line + "\n\n↩️" + tail) if sep else (offer_text + "\n" + tok_line)
            lines += ["", offer_text]
        return self.say("\n".join(lines))

    def finish(self, jobs: list, pr: dict | None, outdir: str, overview: list | None = None):
        if not self.enabled:
            return
        self._stop.set()
        prev = previous_cases(outdir)
        mins = round((datetime.now() - self.started).total_seconds() / 60)
        lines = [f"🏁 *Batch TMS QA ({self.slot})* xong lúc {datetime.now():%H:%M} (mất {mins} phút)."]
        for j in jobs:
            c = j.get("counts", {})
            lines.append(f"• *{j['name']}* — {j.get('plan_status') or j['status']}: ✅ {c.get('PASS', 0)} · ❌ {c.get('FAIL', 0)} · ⛔ {c.get('BLOCKED', 0)} · ⏭️ {c.get('SKIP', 0)}"
                         + (f"\n   FAIL: {', '.join(j['fails'])}" if j.get("fails") else "")
                         + (f"\n   Ghi chú: {j['note']}" if j.get("note") else ""))
            before, now = prev.get(j["name"], {}), {case_key(k): v for k, v in j.get("cases", {}).items()}
            if before and now:
                worse = sorted(k for k, v in now.items() if v in ("FAIL", "BLOCKED") and before.get(k) == "PASS")
                better = sorted(k for k, v in now.items() if v == "PASS" and before.get(k) in ("FAIL", "BLOCKED"))
                if worse:
                    lines.append(f"   ⚠️ Mới xấu đi so với lượt trước: {', '.join(worse)}")
                if better:
                    lines.append(f"   👍 Đã tốt lên: {', '.join(better)}")
        fl = self.finished_lines()
        if fl:
            lines.append("🧾 *Từng màn:*\n" + "\n".join(fl))
        if overview:
            lines.append("📋 *Kế hoạch:* " + " · ".join(f"{o['ticket']} {o['status']}" + (f" ({o['done_text']})" if o.get("done_text") else "") for o in overview if o["enabled"]))
        if self.pending_line():
            lines.append(self.pending_line())
        if pr and pr.get("enabled") and pr.get("files"):
            lines.append(f"🧹 Dọn video/trace cũ: {pr['files']} file, {pr['mb']} MB.")
        lines.append(f"Chi tiết: `{os.path.relpath(os.path.join(outdir, 'summary.md'), HERE)}`")
        ledger_fill(self.tok_steps, jobs)
        lines.append("🔢 *Token theo từng bước (lượt này):*")
        lines += ledger_run_lines(self.tok_steps)
        tot = ledger_sum(self.tok_steps)
        mline = machine_today_line(self.cfg, tot["in"] + tot["out"])
        if mline:
            lines.append(mline)
        if self.state.get("issues"):
            lines.append("⚠️ Vấn đề trong lượt: " + " | ".join(self.state["issues"][-6:]))
        self.say("\n".join(lines), footer=True)

    def close(self):
        self._stop.set()


def _stub(job: dict, status: str, note: str) -> dict:
    return {"name": job["name"], "script": job["script"], "started": datetime.now().isoformat(timespec="seconds"), "status": status,
            "counts": {}, "fails": [], "blocked": [], "results_file": "", "note": note, "log": ""}


def log_tail(path: str, n: int = 3, width: int = 220) -> str:
    try:
        lines = [x.strip() for x in open(path, encoding="utf-8", errors="replace") if x.strip()]
    except OSError:
        return ""
    return " ⏎ ".join(x[:width] for x in lines[-n:])


def run_with_asking(job: dict, cfg: dict, outdir: str, dl: datetime | None, nt: Notifier, extra_args: list | None = None,
                    context=None) -> tuple:
    """Chạy 1 job; nếu lỗi (không đăng nhập được / timeout / không có kết quả) thì hỏi qua Slack.
    Trả về (kết quả, có_nên_dừng_cả_batch)."""
    name = job["name"]
    tries, stop = 0, False
    while True:
        res = run_job(job, cfg, outdir, dl, extra_args, tag=(f"_thu{tries}" if tries else ""))
        if res["status"] in ("LOGIN_FAILED", "TIMEOUT", "ERROR") and nt.enabled and tries < 2:
            blocking = res["status"] == "LOGIN_FAILED"
            limit = time.time() + 170 * 60  # tác vụ Windows bị giới hạn 3 giờ
            soft = time.time() + nt.ask_min * 60  # tính NGAY LÚC HỎI (job có thể đã chạy rất lâu)
            until = min(dl.timestamp(), limit) if (blocking and dl) else (min(limit, soft) if blocking else soft)
            tail = log_tail(os.path.join(outdir, res["log"])) if res.get("log") else ""
            ctx = context(res) if callable(context) else (context or "")  # tính SAU khi chạy để số liệu đúng thực tế
            d = nt.ask(f"Job *{name}* gặp vấn đề.\n• Lỗi: {res['status']} — {res['note']}{ctx}\n"
                       f"• Lượt chạy vừa rồi làm được: {len(res.get('cases', {}))} ca\n"
                       + (f"• Log cuối: `{tail}`\n" if tail else "") + "Làm gì tiếp?", ["retry", "skip", "stop"], until)
            if d == "retry":
                tries += 1
                continue
            if d == "stop" or (d is None and blocking):
                res["note"] += " | " + ("dừng theo yêu cầu qua Slack" if d == "stop" else "hết hạn chờ xác nhận nên dừng")
                stop = True
        break
    return res, stop


def orchestrate(cfg: dict, args, outdir: str, deadline: datetime | None, nt: Notifier) -> list:
    """CHẾ ĐỘ CŨ (không có file kế hoạch): chạy các job bật trong config.json lần lượt; hỏi qua Slack khi cần.
    - Việc ở mức testcase/job (cần xác nhận trước khi chạy, job lỗi/timeout): hết hạn không trả lời -> BỎ QUA, chạy job kế tiếp.
    - Việc không thể đi tiếp (không đăng nhập được): chờ trả lời tới hết khung giờ rồi mới dừng."""
    jobs = [j for j in cfg.get("jobs", []) if j.get("enabled", False) and (not args.only or j["name"] == args.only)]
    nt.state.update(total=len(jobs), done=0, current="")
    out: list = []
    stop = False
    for job in jobs:
        name = job["name"]
        if stop:
            out.append(_stub(job, "NOT_RUN", "batch đã dừng trước khi tới job này"))
            continue
        dl = None if args.force else deadline
        if job.get("confirm_before") or "--allow-create" in job.get("args", []):
            if not nt.enabled:
                out.append(_stub(job, "SKIPPED", "cần xác nhận trước khi chạy nhưng chưa cấu hình Slack"))
                continue
            d = nt.ask(f"Job *{name}* cần xác nhận trước khi chạy (có thể ghi dữ liệu `[QA-AI]`). Chạy không?", ["continue", "skip", "stop"],
                       time.time() + nt.ask_min * 60)
            if d == "stop":
                out.append(_stub(job, "SKIPPED", "dừng theo yêu cầu qua Slack"))
                stop = True
                continue
            if d != "continue":
                out.append(_stub(job, "SKIPPED", "không được xác nhận qua Slack -> bỏ qua, chạy job kế tiếp"))
                continue
        nt.state.update(current=name, glob=job["results_glob"].replace("results.json", "progress.json"), since=time.time())
        res, stop_now = run_with_asking(job, cfg, outdir, dl, nt)
        stop = stop or stop_now
        out.append(res)
        if res["status"] == "DONE":
            attach_report(cfg, nt, res, name, name, [run_dir_of(res)])
        nt.screen_done(res, name, outdir)
        nt.state.update(done=nt.state["done"] + 1, current="")
    return out


# ---------------------------------------------------------------- CHẾ ĐỘ KẾ HOẠCH (file Excel)
_cases_cache: dict = {}


def script_cases(job: dict):
    """Hỏi script có những ca nào (--list-cases). None nếu script chưa hỗ trợ (khi đó chạy cả ticket, không chạy tiếp từng ca được)."""
    s = job["script"]
    if s in _cases_cache:
        return _cases_cache[s]
    info = None
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", s, "--list-cases"], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=90, creationflags=NO_WINDOW, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        for line in reversed(p.stdout.strip().splitlines()):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and "auto" in d:
                info = {"auto": [str(x) for x in d["auto"]], "manual": [str(x) for x in d.get("manual", [])],
                        "evidence": [str(x) for x in d.get("evidence", [])]}
                break
    except (subprocess.TimeoutExpired, OSError):
        pass
    _cases_cache[s] = info
    return info


def merge_cases(st: dict, cases: dict):
    for k, v in cases.items():
        if v in TERMINAL:
            st["cases"][case_key(k)] = v


def counts_of(cases: dict) -> dict:
    c: dict = {}
    for v in cases.values():
        c[v] = c.get(v, 0) + 1
    return c


def recover_interrupted(st: dict, job: dict) -> bool:
    """Lượt trước bị ngắt giữa chừng (máy tắt / bị tắt tiến trình): lấy các ca đã xong từ progress.json (hoặc results.json nếu kịp ghi)."""
    since = st.get("run_started") or 0
    rf = [f for f in glob.glob(os.path.join(HERE, job["results_glob"])) if os.path.getmtime(f) >= since]
    pf = [f for f in glob.glob(os.path.join(HERE, job["results_glob"].replace("results.json", "progress.json"))) if os.path.getmtime(f) >= since]
    best = rf or pf
    if best:
        merge_cases(st, read_cases(max(best, key=os.path.getmtime)))
    return bool(best)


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


def find_job(cfg: dict, ticket: str):
    """Job của ticket: khối trong config.json (ưu tiên), nếu không có thì tự tìm theo quy ước screens/<ticket>/test_hserp<số>.py."""
    for j in cfg.get("jobs", []):
        if j["name"] == ticket:
            # job khai trong config mà file script không còn (vd nhánh chưa có màn nào) -> coi như chưa có script để batch sinh
            if os.path.isfile(os.path.join(HERE, j["script"])):
                return j
            break
    m = re.fullmatch(r"HSERP-(\d+)", ticket)
    if m:
        rel = f"screens/{ticket}/test_hserp{m.group(1)}.py"
        if os.path.isfile(os.path.join(HERE, rel)):
            return {"name": ticket, "script": rel, "args": [],
                    "results_glob": f"screens/{ticket}/evidence/runs/*_auto/data/results.json", "enabled": True, "auto": True}
    return None


def job_for_row(cfg: dict, r: dict):
    """Job của một dòng kế hoạch; nếu dòng có `| acc=TÊN` thì ép dùng tài khoản đó (đặt sau --account mặc định nên thắng)."""
    j = find_job(cfg, r["ticket"])
    if j is not None and r.get("account"):
        j = {**j, "args": list(j.get("args", [])) + ["--account", r["account"]]}
    return j


def append_log(row: list):
    """Nhật ký đơn giản (thay cho sheet Nhật ký trong Excel): batch/runs/NHAT_KY.csv"""
    import csv
    p = os.path.join(OUT_ROOT, "NHAT_KY.csv")
    new = not os.path.exists(p)
    try:
        with open(p, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["Thời điểm", "Lượt", "Ticket", "Kết quả lượt", "Trạng thái sau lượt", "Token AI (lượt này)", "Token AI (tích lũy)", "Ghi chú"])
            w.writerow(row)
    except OSError:
        pass


def note_skips(st: dict, res: dict, ticket: str):
    """Ghi lý do các ca SKIP/SKIPPED vào st["skipped"] (lý do script ghi > lý do Claude ghi ở gen/cases.json), để báo cáo/Slack liệt kê."""
    info = read_case_info(os.path.join(HERE, res["results_file"])) if res.get("results_file") else {}
    gen = script_gen.skipped_reasons(ticket)
    sk = st.setdefault("skipped", {})
    for k, v in st["cases"].items():
        if v in ("SKIP", "SKIPPED") and k not in sk:
            i = info.get(k) or {}
            sk[k] = " ".join((i.get("note") or gen.get(i.get("tc", ""), "") or gen.get(k, "") or "không tự động hoá được").split())[:160]


UNREPAIRABLE = ("Thiếu dữ liệu test", "Chưa rõ tiêu chí", "Không vào được màn")  # nhãn của conflicts.diagnose: Claude sửa script cũng không giải quyết được


def repair_blocked(cfg: dict, nt, ticket: str, tab: str, st: dict, res: dict, job: dict, outdir: str, dl):
    """Ca BLOCKED sau lượt chạy chính thức: Claude sửa MỘT lần (repair.max_passes), chạy lại đúng các ca đó; ca vẫn BLOCKED -> SKIPPED + lý do. Không hỏi Slack.
    Không tốn token vô ích: ca BLOCKED vì thiếu dữ liệu / chưa rõ tiêu chí / thiếu quyền, hoặc đã được sửa ở lượt trước mà vẫn BLOCKED -> SKIP thẳng."""
    rc = cfg.get("repair", {})
    passes = int(rc.get("max_passes", 1))
    if passes <= 0 or res.get("status") != "DONE" or not cfg.get("gen", {}).get("enabled"):
        return
    g = st.setdefault("gen", {})
    repaired = g.setdefault("repaired", [])
    info = read_case_info(os.path.join(HERE, res["results_file"])) if res.get("results_file") else {}
    gen = script_gen.skipped_reasons(ticket)
    sk = st.setdefault("skipped", {})

    def skip(k: str, why: str):
        st["cases"][k] = "SKIPPED"
        sk[k] = " ".join(why.split())[:160]

    for attempt in range(1, passes + 1):
        blocked = sorted(k for k, v in st["cases"].items() if v == "BLOCKED" and k.upper() != "LOGIN")
        fixable = []
        for k in blocked:
            i = info.get(k) or {}
            note = i.get("note") or ""
            label = conflicts.diagnose(note)[0]
            if label in UNREPAIRABLE:
                skip(k, f"{label}: {note}" if note else label)
            elif k in repaired:
                skip(k, gen.get(i.get("tc", ""), "") or note or "BLOCKED dù Claude đã sửa ở lượt trước")
            else:
                fixable.append(k)
        if not fixable or (dl and datetime.now() >= dl):
            break
        why = {info.get(k, {}).get("tc", k): (info.get(k, {}).get("note") or "BLOCKED, script không ghi rõ lý do") for k in fixable}
        nt.stage(f"Claude sửa {len(fixable)} ca BLOCKED (lượt {attempt}/{passes})")
        gcfg = {**cfg.get("gen", {}), "max_turns": rc.get("max_turns", 30), "timeout_min": rc.get("timeout_min", 20)}  # sửa ít ca: giới hạn lượt/thời gian nhỏ hơn sinh script
        t_rep = time.time()
        out = script_gen.repair(ticket, tab, gcfg, g.get("session", ""), why, dl.timestamp() if dl else None)
        g["session"] = out.get("session") or g.get("session", "")
        _gen_tokens(st, g, out, nt, ticket, "repair", time.time() - t_rep)
        repaired.extend(k for k in fixable if k not in repaired)
        _cases_cache.pop(job["script"], None)
        nt.stage(f"chạy lại {len(fixable)} ca đã sửa")
        res2 = run_job(job, cfg, outdir, dl, ["--cases", ",".join(fixable)], tag=f"_sua{attempt}")
        if res2.get("cases"):
            merge_cases(st, res2["cases"])
            if res2.get("results_file"):  # lượt chạy lại là một run mới: ghi vào st["runs"] để báo cáo và upload thấy kết quả/bằng chứng mới của ca đã sửa
                st["runs"] = (st.get("runs", []) + [{"dir": run_dir_from_file(res2["results_file"]), "when": planmod.now_text(),
                                                     "status": res2["status"], "counts": res2.get("counts", {})}])[-20:]
                info.update(read_case_info(os.path.join(HERE, res2["results_file"])))
    for k in sorted(k for k, v in st["cases"].items() if v == "BLOCKED" and k.upper() != "LOGIN"):
        i = info.get(k) or {}
        skip(k, gen.get(i.get("tc", ""), "") or i.get("note") or "BLOCKED sau khi Claude đã sửa 1 lần")
    left = [k for k, v in sk.items() if st["cases"].get(k) == "SKIPPED" and k in repaired]
    if left:
        nt.issue(f"{ticket}: {len(left)} ca BLOCKED không sửa được -> SKIP")


GEN_HOLD = ("ĐANG SINH", "CHỜ DUYỆT", "TỪ CHỐI", "LỖI")  # trạng thái sinh script khiến màn CHƯA được chạy chính thức


def _gen_tokens(st: dict, g: dict, res: dict, nt=None, ticket: str = "", step: str = "gen", sec: float = 0.0) -> str:
    """Cộng token của một lần gọi Claude (sinh script / sửa BLOCKED) vào tích lũy của màn và vào sổ token của lượt (bước `step`)."""
    if ticket:
        _ledger(nt, ticket, step, res.get("usage"), res.get("turns", 0), sec=sec)
    u = res.get("usage") or {}
    tin, tout = int(u.get("in", 0)), int(u.get("out", 0))
    cum = st.get("ai_tokens") or {"in": 0, "out": 0}
    st["ai_tokens"] = {"in": cum["in"] + tin, "out": cum["out"] + tout}
    gu = g.get("usage") or {"in": 0, "out": 0, "cost": 0.0}
    g["usage"] = {"in": gu["in"] + tin, "out": gu["out"] + tout, "cost": round(gu.get("cost", 0.0) + float(u.get("cost", 0.0)), 4)}
    return (f"🔢 Token AI lần này: {tokmod.fmt(tin + tout)} (vào {tokmod.fmt(tin)} · ra {tokmod.fmt(tout)}) · "
            f"cộng dồn sinh script màn này: {tokmod.fmt(g['usage']['in'] + g['usage']['out'])}")


def handle_gen(cfg: dict, r: dict, st: dict, nt, dl, gctx: dict, state: dict) -> bool:
    """Bước ① (đọc Sheet) + ② (Claude sinh script, hỏi từng ca qua Slack, không đứng chờ) cho một dòng kế hoạch.
    Trả về True nếu lượt này KHÔNG chạy chính thức màn đó (đang chờ trả lời / chờ duyệt / lỗi)."""
    gc = cfg.get("gen", {})
    t, tab = r["ticket"], r["tab"]
    g = st.setdefault("gen", {})
    g.setdefault("asked", {})
    g.setdefault("answers", {})
    p = script_gen.paths(t)
    deadline = dl.timestamp() if dl else None
    nt.stage("đọc Sheet")
    if gc.get("mcp", {}).get("enabled") and not gctx.get("mcp_checked"):  # kiểm tra MỘT lần/lượt (không tốn token)
        gctx["mcp_checked"] = True
        ms = script_gen.mcp_status(gc)
        bad = [n for n, k in (("Jira", "jira"), ("Figma", "figma")) if not ms.get(k)]
        if bad:
            nt.issue(f"{' + '.join(bad)} (MCP) chưa đăng nhập/không dùng được: ca chưa rõ sẽ SKIP")
            nt.say(f"⚠️ {' + '.join(bad)} (MCP) chưa đăng nhập hoặc không dùng được trên máy chạy batch nên Claude không đọc được Jira/Figma: ca chưa rõ tiêu chí sẽ bị SKIP. "
                   "Để bật: mở `claude` trên máy này, gõ `/mcp` và đăng nhập connector Atlassian + Figma."
                   + (f" (chi tiết kiểm tra: {ms['note']})" if ms.get("note") else ""))
    # ---- ① đọc Sheet -> testcases.json (chỉ đọc, không tốn token)
    if gc.get("sheet_sync", True):
        try:
            if gctx["svc"] is None:
                gctx["svc"] = sheet_sync.service()
            sy = sheet_sync.sync(tab, svc=gctx["svc"])
        except Exception as e:  # noqa: BLE001
            sy = {"ok": False, "note": str(e)[:150] if isinstance(e, RuntimeError) else f"không đọc được Sheet ({type(e).__name__})", "changed": False}
        if sy["ok"] and sy["changed"] and g.get("status") == "ĐÃ DUYỆT":
            nt.say(f"ℹ️ {t}: testcase trên Sheet (tab \"{tab}\") vừa đổi. Script không tự sửa; cần thì sửa bằng `/tms-new-ticket {t}`.")
        if not sy["ok"]:
            log(f"{t}: đọc Sheet lỗi — {sy['note']}")
    if not os.path.isfile(p["testcases"]):
        st.update(status="THIẾU SCRIPT", note="chưa có testcases.json (đọc Sheet lỗi: " + (sy.get("note") if gc.get("sheet_sync", True) else "tắt đọc Sheet") + ")")
        return True
    status = g.get("status", "")
    if status == "TỪ CHỐI":
        st.update(status="SCRIPT BỊ TỪ CHỐI", note="không dùng script tự sinh; làm tay bằng /tms-new-ticket")
        return True
    if dl and datetime.now() >= dl:
        st["note"] = "hết khung giờ trước khi kịp sinh script — lượt sau làm tiếp"
        return True

    def on_question(q: dict) -> bool:  # chỉ dùng khi gen.ask_questions=true
        c = nt.raise_conflict(t, q["tc"], q.get("problem", ""), q.get("tried", ""), q.get("need", ""), kind="gen")
        if c:
            g["asked"][q["tc"]] = c["id"]
        return bool(c)

    known = set(g["asked"])
    answers = dict(g.get("answers") or {})
    nt.state.update(current=f"{t} (sinh script)", glob="", since=time.time())
    nt.stage("Claude phân tích ca chưa rõ + sinh script")
    t_gen = time.time()
    if answers and g.get("session"):
        # ---- có câu trả lời: chạy tiếp ĐÚNG phiên cũ, chỉ cho các ca được trả lời
        log(f"{t}: chạy tiếp phiên sinh script với {len(answers)} câu trả lời")
        res = script_gen.resume(t, gc, g["session"], answers, (on_question if gc.get("ask_questions") else None), known, deadline)
        g["answers"] = {k: v for k, v in g.get("answers", {}).items() if k not in answers} if res["ok"] else g.get("answers", {})
    elif status in ("", "LỖI", "ĐANG SINH") and not (status == "CHỜ DUYỆT"):
        if gctx["left"] <= 0:
            st.update(status="CHỜ SINH SCRIPT", note=f"đã đủ {gc.get('max_screens_per_run', 1)} màn sinh script trong lượt này — lượt sau làm")
            return True
        gctx["left"] -= 1
        g["status"] = "ĐANG SINH"
        st.update(status="ĐANG SINH SCRIPT", note="")
        planmod.save_state(state)
        nt.say(f"🛠️ {t} (tab \"{tab}\"): chưa có script, Claude bắt đầu sinh script. Câu hỏi (nếu có) sẽ đến từng câu, Claude vẫn viết các ca khác.")
        if status == "ĐANG SINH" and g.get("session"):
            res = script_gen.resume(t, gc, g["session"], {}, (on_question if gc.get("ask_questions") else None), known, deadline)  # lượt trước bị ngắt: làm tiếp
        else:
            res = script_gen.start(t, tab, gc, (on_question if gc.get("ask_questions") else None), known, deadline)
    else:
        # CHỜ DUYỆT / ĐÃ DUYỆT mà không có câu trả lời mới: không gọi Claude
        if status == "CHỜ DUYỆT":
            st.update(status="CHỜ DUYỆT SCRIPT", note="chờ bạn trả lời y/n trong Slack")
            return True
        return False
    g["session"] = res.get("session") or g.get("session", "")
    tok = _gen_tokens(st, g, res, nt, t, "gen", time.time() - t_gen)
    _cases_cache.pop(p["script_rel"], None)  # script vừa đổi: hỏi lại danh sách ca
    k = script_gen.counts(t)
    waiting = [tc for tc, v in script_gen.read_cases(t).items() if (v or {}).get("status") == "waiting"]
    line = (f"{k['auto']} ca tự động (chạy thử PASS {k['trial']['PASS']} · FAIL {k['trial']['FAIL']} · BLOCKED {k['trial']['BLOCKED']}), "
            f"{k['manual']} ca làm tay, {k['skip']} ca SKIP" + (f", {k['waiting']} ca chờ trả lời" if k["waiting"] else ""))
    if not os.path.isfile(p["script"]):
        g["status"] = "LỖI"
        st.update(status="LỖI SINH SCRIPT", note=(res.get("note") or "Claude không tạo được script")[:120])
        nt.say(f"⚠️ {t}: chưa sinh được script — {st['note']}\n{tok}")
        return True
    if g.get("status") == "ĐÃ DUYỆT":
        nt.say(f"🛠️ {t}: Claude đã xử lý câu trả lời ({', '.join(answers) or 'tiếp phần dở'}). Hiện có {line}. "
               f"Ca mới được thêm sẽ chạy chính thức cùng lượt.\n{tok}" + (f"\n⚠️ {res['note']}" if res.get("note") else ""))
        return False
    if gc.get("auto_approve", True):  # tự duyệt nếu có ca chạy thử ra kết quả thật (PASS/FAIL); không thì không dùng
        if k["auto"] > 0 and (k["trial"]["PASS"] + k["trial"]["FAIL"]) > 0:
            g["status"] = "ĐÃ DUYỆT"
            st.update(status="CHƯA CHẠY", note="script do Claude sinh, tự duyệt vì chạy thử đạt")
            sk = script_gen.skipped_reasons(t)
            nt.say(f"🛠️ {t}: Claude sinh script xong — {line}. Tự dùng script (chạy thử đạt), chạy chính thức ngay.\n{tok}"
                   + (f"\n⏭️ SKIP/làm tay: {', '.join(list(sk)[:8])}" if sk else "") + (f"\n⚠️ {res['note']}" if res.get("note") else ""))
            return False
        g["status"] = "LỖI"
        st.update(status="LỖI SINH SCRIPT", note="không có ca nào chạy thử ra kết quả thật nên không dùng script")
        nt.issue(f"{t}: sinh script không có ca nào chạy thử đạt")
        nt.say(f"⚠️ {t}: sinh script xong nhưng không có ca nào chạy thử ra kết quả thật — {line}. Không dùng script này.\n{tok}")
        return True
    g["status"] = "CHỜ DUYỆT"
    st.update(status="CHỜ DUYỆT SCRIPT", note=line[:120])
    rel_sum = os.path.relpath(p["summary"], HERE).replace("\\", "/")
    c = nt.raise_conflict(t, "SCRIPT", line, f"Claude đã viết {p['script_rel']} và chạy thử từng ca; tóm tắt: {rel_sum}",
                          "y = dùng script (ca chờ trả lời sẽ được thêm sau khi bạn trả lời) · n = không dùng · hoặc gõ góp ý", kind="gen_approve")
    if c is None and not nt.enabled:
        st["note"] = f"{line} · chưa có Slack: duyệt bằng `python batch/run_batch.py --approve-gen {t}`"
    nt.say(f"📄 {t}: sinh script xong lượt này — {line}." + (f" Đang chờ: {', '.join(waiting[:10])}." if waiting else "")
           + f"\n{tok}" + (f"\n⚠️ {res['note']}" if res.get("note") else ""))
    return True


def sheet_svc(gctx: dict):
    """(dịch vụ Sheets, ID Sheet) dùng chung trong lượt batch; dựng một lần."""
    if gctx.get("svc") is None:
        gctx["svc"] = sheet_sync.service()
    return gctx["svc"]


def scan_sheet(cfg: dict, nt, plan_path: str, rows: list, gctx: dict) -> int:
    """Tự quét danh sách tab của Google Sheet; tab mới (chưa có và chưa bị tắt bằng # trong KE_HOACH_CHAY.txt) được THÊM vào cuối file kế hoạch.
    Trả về số tab đã thêm. Lỗi (Sheet/Google) không làm hỏng batch: ghi vào mục "vấn đề" của tin Slack."""
    sc = cfg.get("scan", {})
    if not sc.get("enabled", False):
        return 0
    try:
        tabs = sheet_sync.list_tabs(sheet_svc(gctx))
    except Exception as e:  # noqa: BLE001
        nt.issue(f"không quét được danh sách tab Sheet ({str(e)[:80] if isinstance(e, RuntimeError) else type(e).__name__})")
        return 0
    new, later, dup = planmod.scan_new_tabs(tabs, rows, planmod.commented_tabs(plan_path), sc.get("pattern", r"HSERP\s*-\s*\d+"),
                                            sc.get("exclude", []), int(sc.get("max_new_per_run", 5)))
    if not (new or later or dup):
        return 0
    ok, why = planmod.append_tabs(plan_path, new, f"{datetime.now():%Y-%m-%d}")
    if not ok:
        nt.issue(f"quét Sheet thấy {len(new)} tab mới nhưng không ghi được vào file kế hoạch ({why})")
        return 0
    parts = []
    if new:
        parts.append(f"đã thêm {len(new)} tab mới vào KE_HOACH_CHAY.txt: " + " · ".join(new))
    if later:
        parts.append(f"{len(later)} tab nữa để lượt sau (giới hạn {sc.get('max_new_per_run', 5)}/lượt): " + " · ".join(later[:6]))
    if dup:
        parts.append(f"bỏ qua {len(dup)} tab trùng số ticket với màn đã có: " + " · ".join(dup[:6]))
    nt.say("🔎 *Quét Google Sheet:* " + "; ".join(parts) + ". Muốn tắt một màn: thêm `#` đầu dòng trong file kế hoạch.")
    return len(new)


def should_rerun(cfg: dict, r: dict, st: dict, window_id: str) -> bool:
    """Màn đã XONG ở lượt trước có phải chạy lại từ đầu không.
    - `plan.rerun_each_run=true` (mặc định): MỖI lượt batch chạy lại mọi màn đã XONG (màn CHẠY DỞ vì bị ngắt vẫn chạy tiếp, không làm lại).
    - Dòng có `| lặp`: chạy lại mỗi khung giờ (window_id đổi)."""
    if st.get("status") != "XONG":
        return False
    if cfg.get("plan", {}).get("rerun_each_run", False):
        return True
    return r.get("repeat") == "window" and st.get("window") != window_id


def orchestrate_plan(cfg: dict, args, outdir: str, deadline: datetime | None, nt: Notifier, window_id: str, plan_path: str):
    """Đọc file kế hoạch (TXT); mỗi dòng: CHƯA CHẠY -> chạy hết; CHẠY DỞ -> chạy tiếp các ca còn thiếu; XONG -> bỏ qua; `!` đầu dòng -> chạy lại một lần.
    Trả về (kết quả các job đã chạy, tổng quan toàn bộ dòng kế hoạch)."""
    rows, err = planmod.read_plan_txt(plan_path)
    if err:
        log("Kế hoạch: " + err)
        nt.say(f"⚠️ Batch ({nt.slot}) không đọc được file kế hoạch: {err}. Lượt này không chạy gì.", footer=True)
        return [], []
    gctx = {"left": int(cfg.get("gen", {}).get("max_screens_per_run", 1)), "svc": None}  # số màn được SINH MỚI trong lượt này
    if not args.only and scan_sheet(cfg, nt, plan_path, rows, gctx):  # --only: lượt nhắm đích, không tự thêm tab vào kế hoạch
        rows, err = planmod.read_plan_txt(plan_path)
    state = planmod.load_state()
    only_ok = lambda r: not args.only or args.only in (r["ticket"], r["tab"])  # noqa: E731  (--only nhận mã ticket hoặc tên tab)
    rows = sorted(rows, key=lambda r: (r["priority"], r["row"]))
    pend = [r for r in rows if r["enabled"] and only_ok(r)]
    nt.state.update(total=len(pend), done=0, current="")
    dl = None if args.force else deadline
    out, overview, updates, log_rows = [], [], {}, []
    stop = False
    for r in rows:
        t = r["ticket"]
        st = state.setdefault(t, planmod.new_state())
        job = job_for_row(cfg, r)
        nt.poll_conflicts()  # kiểm tra câu trả lời trước khi chuyển sang ticket
        nt.apply_answers(state)
        nt.process_publish()
        ov = {"ticket": t, "enabled": r["enabled"], "status": st["status"], "done_text": "", "note": ""}
        overview.append(ov)
        if not r["enabled"] or not only_ok(r):
            ov["note"] = "tắt" if not r["enabled"] else "không nằm trong --only"
            ov["done_text"] = done_text(st, r["cases"])
            continue
        g_ = st.get("gen") or {}
        if cfg.get("gen", {}).get("enabled") and (job is None or g_.get("status") in GEN_HOLD or g_.get("answers")):
            skip_row = handle_gen(cfg, r, st, nt, dl, gctx, state)
            job = job_for_row(cfg, r)
            if skip_row or job is None:
                ov.update(status=st["status"], note=st.get("note", ""))
                updates[r["row"]] = row_updates(st, r["cases"])
                planmod.save_state(state)
                continue
        if job is not None and cfg.get("scan", {}).get("sync_existing", True) and cfg.get("gen", {}).get("sheet_sync", True):
            try:  # màn đã có script: đọc lại tab (không tốn token), báo khi testcase trên Sheet đổi so với lần đọc trước
                sy = sheet_sync.sync(r["tab"], svc=sheet_svc(gctx))
                if sy["ok"] and sy["changed"] and not sy.get("new"):
                    nt.issue(f"{t}: testcase trên Sheet đã đổi")
                    nt.say(f"ℹ️ {t} (tab \"{r['tab']}\"): testcase trên Sheet vừa đổi so với lần đọc trước. Script không tự sửa; cần thì chạy `/tms-new-ticket {t}` hoặc nhờ Claude cập nhật script.")
            except Exception as e:  # noqa: BLE001
                log(f"{t}: không đồng bộ lại được Sheet ({type(e).__name__})")
        if job is None:
            st.update(status="THIẾU SCRIPT", note=f"chưa có screens/{t}/test_hserp*.py (xem docs/QUY_TRINH_BATCH.md mục 6)")
            ov.update(status=st["status"], note=st["note"])
            updates[r["row"]] = row_updates(st, r["cases"])
            if not st.get("missing_notified"):
                st["missing_notified"] = True
                nt.say(f"ℹ️ Tab \"{r['tab']}\" ({t}): chưa có script nên bỏ qua. Làm khung bằng `/tms-new-ticket {t}`.")
            continue
        # dấu `!` đầu dòng = chạy lại từ đầu MỘT lần (nhớ đã xử lý, dấu ! còn đó cũng không reset lặp lại)
        if r.get("rerun") and not st.get("bang_applied"):
            state[t] = st = planmod.new_state()
            st["bang_applied"] = True
            log(f"{t}: dòng có dấu ! -> chạy lại từ đầu")
        elif not r.get("rerun") and st.get("bang_applied"):
            st["bang_applied"] = False
        if st.get("missing_notified") and job is not None:
            st["missing_notified"] = False
        # chạy lại: mỗi lượt batch (plan.rerun_each_run) hoặc dòng có `| lặp` (mỗi khung giờ) -> màn đã XONG thì làm lại từ đầu
        if should_rerun(cfg, r, st, window_id):
            st.update(status="CHƯA CHẠY", cases={}, note="", runs=[], skipped={}, target=[])
            log(f"{t}: đã xong ở lượt trước -> chạy lại từ đầu")
        # lượt trước bị ngắt giữa chừng
        if st["status"] == "ĐANG CHẠY":
            got = recover_interrupted(st, job)
            st.update(status="CHẠY DỞ" if st["cases"] else "CHƯA CHẠY", note="lượt trước bị ngắt giữa chừng" + (", đã lấy lại tiến độ" if got else ""))
        info = script_cases(job)
        target = r["cases"] or (info["auto"] if info else None)
        if r["cases"] and info:
            unknown = [c for c in r["cases"] if c not in info["auto"] + info["manual"]]
            if unknown:
                st["note"] = f"ca không có trong script: {', '.join(unknown)}"
        st["target"] = list(target) if target is not None else []
        if st.get("stopped"):  # người dùng trả lời "dừng" qua Slack: các ca còn lại ghi NOT_RUN
            for c_ in st["target"]:
                if st["cases"].get(c_) not in TERMINAL:
                    st["cases"][c_] = "NOT_RUN"
            st.update(status="XONG", note="dừng theo yêu cầu qua Slack; ca còn lại ghi NOT_RUN")
            ov.update(status=st["status"], done_text=done_text(st, target), note=st["note"])
            updates[r["row"]] = row_updates(st, target)
            continue
        done = {c for c, s in st["cases"].items() if s in TERMINAL}
        remaining = [c for c in target if c not in done] if target is not None else None
        ov["done_text"] = done_text(st, target)
        if st["status"] == "XONG" and (remaining is None or not remaining):
            ov.update(status="XONG", note="đã xong — bỏ qua")
            updates[r["row"]] = row_updates(st, target)
            continue
        if remaining is not None and not remaining and st["cases"]:
            st.update(status="XONG", window=window_id)
            ov.update(status="XONG", note="mọi ca đã có kết quả")
            updates[r["row"]] = row_updates(st, target)
            continue
        if stop or (dl and datetime.now() >= dl):
            ov.update(status=st["status"], note="chưa kịp chạy (hết khung giờ/đã dừng) — lượt sau chạy tiếp")
            updates[r["row"]] = row_updates(st, target)
            continue
        # job cần xác nhận trước (ghi dữ liệu)
        if job.get("confirm_before") or "--allow-create" in job.get("args", []):
            if not nt.enabled:
                ov.update(status=st["status"], note="cần xác nhận qua Slack nhưng chưa cấu hình Slack — bỏ qua")
                continue
            d = nt.ask(f"Ticket *{t}* (tab Sheet: {r['tab'] or '-'}) cần xác nhận trước khi chạy (có thể ghi dữ liệu `[QA-AI]`).\n"
                       f"• Ca còn lại: {', '.join(remaining[:15]) if remaining else 'tất cả'}\nChạy không?", ["continue", "skip", "stop"], time.time() + nt.ask_min * 60)
            if d == "stop":
                stop = True
            if d != "continue":
                ov.update(status=st["status"], note="không được xác nhận qua Slack — bỏ qua")
                continue
        # ---- chạy
        resume = bool(st["cases"]) or bool(r["cases"])
        extra = ["--cases", ",".join(remaining)] if (resume and remaining) else []
        st.update(status="ĐANG CHẠY", run_started=time.time(), window=window_id, note="")
        planmod.save_state(state)
        planmod.write_back_txt(plan_path, {r["tab"]: "ĐANG CHẠY"})
        nt.state.update(current=t, glob=job["results_glob"].replace("results.json", "progress.json"), since=time.time())
        nt.stage("chạy test")
        def ctx(res, t=t, st=st, target=target, tab=r["tab"]):
            got = {c for c, s_ in st["cases"].items() if s_ in TERMINAL} | {case_key(k) for k, v in res.get("cases", {}).items() if v in TERMINAL}
            rem = [c for c in target if c not in got] if target is not None else None
            n = len([c for c in target if c in got]) if target else len(got)
            return (f"\n• Ticket: {t} (tab Sheet: {tab or '-'})\n• Tiến độ ticket: {n}/{len(target) if target else '?'} ca"
                    + (f"; còn lại: {', '.join(rem[:15])}" if rem else ""))
        t_run = time.time()
        res, stop_now = run_with_asking(job, cfg, outdir, dl, nt, extra, ctx)
        run_sec = time.time() - t_run
        stop = stop or stop_now
        rt = res.get("ai_tokens") or {}
        _ledger(nt, t, "run", rt if sum(rt.values()) else None, sec=run_sec)  # Playwright không gọi AI: thường 0 (số do script tự báo nếu có)
        if res["status"] == "SKIPPED":
            st["status"] = "CHẠY DỞ" if st["cases"] else "CHƯA CHẠY"
            st["note"] = res["note"]
        else:
            merge_cases(st, res.get("cases", {}))
            st["last_run"] = planmod.now_text()
            st["runs"] = (st.get("runs", []) + [{"dir": run_dir_from_file(res["results_file"]),
                                                 "when": st["last_run"], "status": res["status"], "counts": res["counts"]}])[-20:]
            done = {c for c, s in st["cases"].items() if s in TERMINAL}
            remaining = [c for c in target if c not in done] if target is not None else None
            if res["status"] == "LOGIN_FAILED" and not done:
                st["status"] = "LỖI"
            elif (remaining is not None and not remaining) or (remaining is None and res["status"] == "DONE"):
                st["status"] = "XONG"
            else:
                st["status"] = "CHẠY DỞ" if done else "LỖI"
            st["note"] = res["note"] or ("còn thiếu: " + ", ".join(remaining[:15]) if remaining else "")
        repair_blocked(cfg, nt, t, r["tab"], st, res, job, outdir, dl)
        note_skips(st, res, t)
        res["plan_status"] = st["status"]
        res["counts"], res["cases"] = counts_of(st["cases"]), dict(st["cases"])
        res["fails"] = sorted(k for k, v in st["cases"].items() if v == "FAIL")
        res["blocked"] = sorted(k for k, v in st["cases"].items() if v == "BLOCKED")
        out.append(res)
        if cfg.get("conflicts", {}).get("ask_blocked", False):  # mặc định TẮT: ca BLOCKED được Claude sửa 1 lần rồi SKIP, không hỏi
            raise_blocked_conflicts(nt, t, st, res, tab=r["tab"], account=eff_account(cfg, job, r))
        if st["status"] == "XONG" and res["status"] == "DONE":
            nt.stage("viết báo cáo")
            attach_report(cfg, nt, res, t, r["tab"], [os.path.join(HERE, x["dir"]) for x in st.get("runs", []) if x.get("dir")], st)
        tk = res.get("ai_tokens") or {"in": 0, "out": 0}
        cum = st.get("ai_tokens") or {"in": 0, "out": 0}
        st["ai_tokens"] = {"in": cum["in"] + tk["in"], "out": cum["out"] + tk["out"]}
        run_dirs_all = [os.path.join(HERE, x["dir"]) for x in st.get("runs", []) if x.get("dir")]
        offer = None
        if st["status"] == "XONG" and res["status"] == "DONE":
            nt.stage("tính việc upload Drive/Sheet")
            t_up = time.time()
            offer = nt.prepare_offer(t, r["tab"], st, run_dirs_all)
            _ledger(nt, t, "upload", None, sec=time.time() - t_up, note="mới tính trước, upload thật chạy sau khi bạn trả lời y")
        skips = {k: why for k, why in (st.get("skipped") or {}).items() if st["cases"].get(k) in ("SKIP", "SKIPPED")}
        all_tok = {"in": (st.get("ai_tokens") or {}).get("in", 0), "out": (st.get("ai_tokens") or {}).get("out", 0)}
        ts_done = nt.screen_done(res, t, outdir, done_text(st, target), all_tok if (len(st.get("runs", [])) > 1 or sum(all_tok.values()) != sum(tk.values())) else None,
                                 skips=skips, offer_text=offer["text"] if offer else "")
        if offer:
            nt.register_offer(offer, ts_done)
        nt.state["finished"].append({"name": t, "status": st["status"], "counts": counts_of(st["cases"]),
                                      "tokens": sum(e["in"] + e["out"] for e in nt.tok_steps if e["ticket"] == t)})  # token của LƯỢT NÀY (không cộng dồn)
        nt.stage("")
        nt.state.update(done=nt.state["done"] + 1, current="")
        ov.update(status=st["status"], done_text=done_text(st, target), note=st["note"])
        updates[r["row"]] = row_updates(st, target)
        append_log([planmod.now_text(), nt.slot, t, f"PASS {res['counts'].get('PASS', 0)} · FAIL {res['counts'].get('FAIL', 0)} · BLOCKED {res['counts'].get('BLOCKED', 0)}",
                         st["status"], tokmod.fmt(tk["in"] + tk["out"]), tokmod.fmt(sum((st.get("ai_tokens") or {}).values())), st["note"]])
        planmod.save_state(state)
    # ghi trạng thái cuối mỗi dòng của file kế hoạch (đọc lại file trước khi vá nên không mất chỉnh sửa của bạn)
    row_tab = {r["row"]: r["tab"] for r in rows}
    ok, why = planmod.write_back_txt(plan_path, {row_tab[k]: v for k, v in updates.items() if k in row_tab})
    if not ok:
        log(f"Kế hoạch: chưa ghi lại được trạng thái vào file kế hoạch — {why}")
        nt.say(f"ℹ️ Chưa ghi trạng thái vào file kế hoạch: {why}. Tiến độ vẫn lưu ở plan_state.json.")
    planmod.save_state(state)
    return out, overview


def main() -> int:
    ap = argparse.ArgumentParser(description="Batch TMS QA theo lịch (chỉ đọc)")
    ap.add_argument("--slot", default="manual", help="nhãn lượt chạy: evening / morning / manual")
    ap.add_argument("--force", action="store_true", help="bỏ qua kiểm tra khung giờ")
    ap.add_argument("--only", default="", help="chỉ chạy job có tên này (vd HSERP-1128)")
    ap.add_argument("--config", default=os.path.join(BATCH_DIR, "config.json"))
    ap.add_argument("--prune-only", action="store_true", help="chỉ dọn video/trace cũ, không chạy test")
    ap.add_argument("--dry-run", action="store_true", help="với --prune-only: chỉ liệt kê, không xoá")
    ap.add_argument("--plan-init", action="store_true", help="tạo file kế hoạch TXT mẫu nếu chưa có")
    ap.add_argument("--scan-tabs", action="store_true", help="chỉ quét Google Sheet và in ra tab mới sẽ được thêm vào kế hoạch (không ghi file)")
    ap.add_argument("--reset", default="", help="xóa tiến độ một màn (mã ticket hoặc tên tab) để chạy lại từ đầu ở lượt sau")
    ap.add_argument("--plan-status", action="store_true", help="in tình trạng kế hoạch rồi thoát")
    ap.add_argument("--no-plan", action="store_true", help="bỏ qua file kế hoạch, chạy các job bật trong config.json")
    ap.add_argument("--approve-gen", default="", help="duyệt script Claude đã sinh cho ticket này (thay cho trả lời y trong Slack)")
    ap.add_argument("--reject-gen", default="", help="không dùng script Claude đã sinh cho ticket này")
    ap.add_argument("--process-publish", action="store_true", help="một lần: đọc y/n trong Slack và upload Drive + ghi Sheet cho lời đề nghị đang chờ, rồi thoát")
    ap.add_argument("--watch", action="store_true", help="như --process-publish nhưng lặp mỗi 20 giây đến khi hết lời đề nghị chờ (tiến trình nền nhẹ)")
    args = ap.parse_args()
    if args.process_publish or args.watch:
        return watch_publish(once=args.process_publish)

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    pc = cfg.get("plan", {})
    plan_path = os.path.join(HERE, pc.get("file", "batch/KE_HOACH_CHAY.txt"))
    if args.plan_init:
        if os.path.exists(plan_path):
            print("File kế hoạch đã có, không ghi đè:", plan_path)
        else:
            planmod.build_template_txt(plan_path)
            print("Đã tạo file kế hoạch mẫu:", plan_path)
        return 0
    if args.scan_tabs:
        rows, err = planmod.read_plan_txt(plan_path)
        sc = cfg.get("scan", {})
        try:
            tabs = sheet_sync.list_tabs(None)
        except Exception as e:  # noqa: BLE001
            print("Không đọc được danh sách tab Sheet:", str(e)[:150] if isinstance(e, RuntimeError) else type(e).__name__)
            return 1
        new, later, dup = planmod.scan_new_tabs(tabs, rows or [], planmod.commented_tabs(plan_path), sc.get("pattern", r"HSERP\s*-\s*\d+"),
                                                sc.get("exclude", []), int(sc.get("max_new_per_run", 5)))
        print(f"Sheet có {len(tabs)} tab; {len(rows or [])} tab đang bật trong kế hoạch.")
        print("Tab MỚI sẽ được thêm:", " · ".join(new) or "(không có)")
        if later:
            print("Để lượt sau (vượt giới hạn):", " · ".join(later))
        if dup:
            print("Bỏ qua (trùng số ticket):", " · ".join(dup))
        return 0
    if args.reset:
        key = planmod.ticket_of(args.reset)
        st = planmod.load_state()
        if key in st:
            st[key] = planmod.new_state()
            planmod.save_state(st)
            print(f"Đã xóa tiến độ của {key}; lượt batch sau sẽ chạy lại từ đầu.")
        else:
            print(f"Không có tiến độ nào của {key} (chưa chạy lần nào).")
        return 0
    if args.approve_gen or args.reject_gen:
        key = planmod.ticket_of(args.approve_gen or args.reject_gen)
        st = planmod.load_state()
        g = (st.get(key) or {}).get("gen") or {}
        if g.get("status") != "CHỜ DUYỆT":
            print(f"{key}: không có script nào đang chờ duyệt (trạng thái sinh script: {g.get('status') or '-'}).")
            return 1
        if args.approve_gen:
            g["status"] = "ĐÃ DUYỆT"
            st[key].update(status="CHƯA CHẠY", note="script do Claude sinh, đã duyệt")
        else:
            g["status"] = "TỪ CHỐI"
            st[key].update(status="SCRIPT BỊ TỪ CHỐI", note="không dùng script tự sinh")
        planmod.save_state(st)
        print(f"{key}: {g['status']}")
        return 0
    if args.plan_status:
        rows, err = planmod.read_plan_txt(plan_path)
        st = planmod.load_state()
        print("Lỗi:", err) if err else None
        for r in rows:
            s = st.get(r["ticket"], planmod.new_state())
            has = "có script" if find_job(cfg, r["ticket"]) else "THIẾU SCRIPT"
            print(f"{r['priority']:>2}. {r['tab']:<22} {'! ' if r['rerun'] else '  '}{s['status']:<13} {done_text(s, r['cases']):<8} {has}  {s.get('note', '')}")
        return 0
    if args.prune_only:
        r = prune(cfg, dry=args.dry_run)
        log(f"Dọn dẹp ({'chạy thử' if args.dry_run else 'thật'}): {r['files']} file, {r['mb']} MB; giữ nguyên: {r['protected'] or 'không có'}")
        for p in r["removed"]:
            log("  - " + p)
        return 0
    windows = parse_windows(cfg.get("windows", ["18:00-22:00", "04:00-06:00"]))
    now = datetime.now()
    deadline = current_window_end(now, windows)
    if not args.force and deadline is None:
        log("Ngoài khung giờ cho phép -> bỏ qua (dùng --force để chạy tay).")
        return 0
    if not acquire_lock():
        log("Đang có lượt batch khác chạy -> bỏ qua.")
        return 0
    started = datetime.now()
    outdir = os.path.join(OUT_ROOT, f"{started:%Y-%m-%d_%H%M}_{args.slot}")
    os.makedirs(outdir, exist_ok=True)
    jobs_out: list = []
    overview = None
    use_plan = bool(pc.get("enabled")) and not args.no_plan and os.path.exists(plan_path)
    window_id = f"{started:%Y-%m-%d}_{args.slot}"
    nt = Notifier(cfg, args.slot, started)
    try:
        screens = [x["tab"] for x in (planmod.read_plan_txt(plan_path)[0] if use_plan else []) if x.get("enabled")]
        nt.start("Chế độ kế hoạch (file KE_HOACH_CHAY.txt). " if use_plan else "", screens=screens)
        if use_plan:
            jobs_out, overview = orchestrate_plan(cfg, args, outdir, deadline, nt, window_id, plan_path)
        else:
            jobs_out = orchestrate(cfg, args, outdir, deadline, nt)
        pr = prune(cfg)  # dọn SAU khi các job đã xong, không đụng lượt đang chạy
        write_summary(outdir, args.slot, started, jobs_out, pr, overview, cfg, nt.tok_steps)
        nt.finish(jobs_out, pr, outdir, overview)
    finally:
        nt.close()
        release_lock()
    log(f"Xong. Tóm tắt: {os.path.join(outdir, 'summary.md')}")
    bad = [j for j in jobs_out if j["status"] in ("TIMEOUT", "ERROR", "LOGIN_FAILED")]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
