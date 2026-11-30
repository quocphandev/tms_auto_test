"""Viết báo cáo cho MỘT màn (ticket) ngay sau khi test xong, và đo token thật đã dùng để viết nó.

Cách làm
1. Ghép kết quả các lượt chạy của màn (chạy dở rồi chạy tiếp) thành report/merged_results.json.
2. Gọi Claude Code chạy ngầm:  claude -p --output-format json ...   Claude chỉ ĐỌC kết quả/ảnh/testcase rồi GHI report/analysis.json
   (công cụ cho phép: Read, Glob, Grep, Write; không có Bash/MCP; giới hạn số lượt xử lý). Số token lấy từ phần `usage` mà chính
   lần gọi đó trả về, nên là số ĐO thật của riêng màn này (không dính token của phiên Claude Code khác bạn đang dùng).
3. build_report.py dựng report/report.html theo khung mẫu từ analysis.json (không AI).
4. Claude lỗi / hết lượt / không tìm thấy lệnh `claude` -> vẫn dựng báo cáo cơ bản (không AI) và ghi rõ lý do.

Lưu ý: Claude chạy ngầm KHÔNG có công cụ Artifact nên không tự đăng lên claude.ai; báo cáo là file HTML trên máy (dùng đường dẫn tương đối).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

import build_report

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
E2E = os.path.dirname(BATCH_DIR)


def rel(path: str, start: str = E2E) -> str:
    """Đường dẫn tương đối so với thư mục gốc dự án; khác ổ đĩa (Windows) hoặc không tính được thì trả đường dẫn đầy đủ thay vì báo lỗi."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return os.path.abspath(path)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_claude(rc: dict):
    """Trả về lệnh gọi Claude Code dạng list, hoặc None. TMS_CLAUDE_BIN dùng khi thử nghiệm (file .py sẽ chạy bằng python)."""
    env_bin = os.environ.get("TMS_CLAUDE_BIN")
    cand = env_bin or rc.get("claude_bin") or shutil.which("claude") or os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe")
    if not cand or not os.path.exists(cand if os.path.isabs(cand) else (shutil.which(cand) or "")):
        return None
    return [sys.executable, cand] if cand.lower().endswith(".py") else [cand]


def short(tc) -> str:
    return build_report.key_of(tc)


def signature(cases: dict) -> str:
    """Chữ ký trạng thái các ca: không đổi thì kết quả không đổi (dùng để khỏi viết lại báo cáo giống hệt)."""
    return hashlib.sha1(json.dumps(sorted(cases.items())).encode("utf-8")).hexdigest()[:12]


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def merge_runs(run_dirs: list, ticket: str, tab: str) -> tuple:
    """Ghép kết quả các lượt chạy (cũ -> mới, lượt sau ghi đè). Mỗi ca ghi lại `run` = thư mục lượt chạy chứa ảnh/video của ca đó."""
    merged: dict = {}
    for rd in run_dirs:
        data = (_load(os.path.join(rd, "data", "results.json")) or _load(os.path.join(rd, "data", "progress.json"))
                or _load(os.path.join(rd, "results.json")) or {})  # cuối cùng: cấu trúc cũ auto_*/results.json
        for r in data.get("results", []):
            if isinstance(r, dict) and r.get("tc"):
                e = dict(r)
                e["run"] = rel(rd).replace("\\", "/")
                merged[short(r["tc"])] = e
    last = run_dirs[-1]
    rep = os.path.join(last, "report")
    os.makedirs(rep, exist_ok=True)
    items = [merged[k] for k in sorted(merged, key=lambda k: (not k.isdigit(), int(k) if k.isdigit() else 0, k))]
    path = os.path.join(rep, "merged_results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"ticket": ticket, "tab": tab, "run_at": datetime.now().isoformat(timespec="seconds"), "results": items}, f, ensure_ascii=False, indent=1)
    return path, items


def _parse_claude_json(stdout: str):
    s = (stdout or "").strip()
    try:
        return json.loads(s)
    except ValueError:
        for line in reversed(s.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    return json.loads(line)
                except ValueError:
                    continue
    return None


def generate(ticket: str, tab: str, run_dirs: list, cfg: dict, prev_results: str = "") -> dict:
    """Trả về: ok, ai (Claude viết được không), html, usage {in,out,cache_read,cost}, turns, note, skipped."""
    rc = cfg.get("report", {})
    out = {"ok": False, "ai": False, "html": "", "usage": None, "turns": 0, "note": "", "skipped": False}
    run_dirs = [os.path.abspath(d) for d in run_dirs]
    last = run_dirs[-1]
    rep = os.path.join(last, "report")
    try:
        merged_path, items = merge_runs(run_dirs, ticket, tab)
    except Exception as e:  # noqa: BLE001
        out["note"] = f"không ghép được kết quả: {type(e).__name__}"
        return out
    analysis = os.path.join(rep, "analysis.json")
    if os.path.exists(analysis):
        os.remove(analysis)
    claude = find_claude(rc)
    ev_ticket = last
    while os.path.basename(ev_ticket).lower() != "evidence" and os.path.dirname(ev_ticket) != ev_ticket:
        ev_ticket = os.path.dirname(ev_ticket)  # thư mục evidence của ticket (cả cấu trúc mới runs/<lượt> lẫn cũ auto_*)
    if claude is None:
        out["note"] = "không tìm thấy lệnh `claude` (Claude Code) trên máy"
    else:
        tpl = open(os.path.join(BATCH_DIR, "report_prompt.md"), encoding="utf-8").read()
        # QUAN TRỌNG: Claude chạy ngầm KHÔNG đọc/ghi đúng đường dẫn có chữ "Tài liệu" (nó viết lại sang dạng Unicode NFC khác dạng NFD
        # của thư mục thật -> không thấy file, và ghi file ra thư mục "Tài liệu" song sinh). Nên cho nó làm việc trong thư mục tạm
        # thuần ASCII: chép vào đó đầu vào, chạy, rồi chép analysis.json về.
        import shutil
        import tempfile
        work = tempfile.mkdtemp(prefix="tmsqa_rep_")
        if not work.isascii():
            work = tempfile.mkdtemp(prefix="tmsqa_rep_", dir="C:\\")
        os.makedirs(os.path.join(work, "shots"), exist_ok=True)
        shutil.copy2(merged_path, os.path.join(work, "merged_results.json"))
        tcj = os.path.join(ev_ticket, "testcases.json")
        if os.path.isfile(tcj):
            shutil.copy2(tcj, os.path.join(work, "testcases.json"))
        shots_rel, used = [], set()
        for rd in run_dirs:
            sd = os.path.join(rd, "screenshots")
            if not os.path.isdir(sd):
                sd = rd  # cấu trúc cũ: ảnh nằm ngay trong thư mục lượt chạy
            for n in sorted(os.listdir(sd)):
                if n.lower().endswith(".png") and n not in used and len(shots_rel) < 120:
                    used.add(n)
                    shutil.copy2(os.path.join(sd, n), os.path.join(work, "shots", n))
                    shots_rel.append("shots/" + n)
        prev_txt = ""
        if prev_results and os.path.isfile(prev_results):
            shutil.copy2(prev_results, os.path.join(work, "previous_results.json"))
            prev_txt = "previous_results.json"
        sub = {"{{TICKET}}": ticket, "{{TAB}}": tab or ticket, "{{RESULTS}}": "merged_results.json", "{{TESTCASES}}": "testcases.json",
               "{{SHOTS}}": "shots", "{{SHOT_LIST}}": ", ".join(shots_rel) or "(không có)",
               "{{PREVIOUS}}": (f"- Kết quả lần chạy trước (để so sánh, nếu cần): {prev_txt}" if prev_txt else ""),
               "{{MAX_IMAGES}}": str(rc.get("max_images", 6)), "{{OUT}}": "analysis.json"}
        for k, v in sub.items():
            tpl = tpl.replace(k, v)
        cmd = claude + ["-p", "--output-format", "json", "--max-turns", str(rc.get("max_turns", 15)), "--no-session-persistence",
                        "--allowedTools", "Read,Glob,Grep,Write"]
        if rc.get("model"):
            cmd += ["--model", str(rc["model"])]
        t0 = time.time()
        try:
            p = subprocess.run(cmd, input=tpl, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=int(rc.get("timeout_min", 25)) * 60, creationflags=NO_WINDOW,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            d = _parse_claude_json(p.stdout)
            if d is None:
                out["note"] = "Claude không trả về kết quả đọc được (xem report/claude_stderr.txt)"
                with open(os.path.join(rep, "claude_stderr.txt"), "w", encoding="utf-8") as f:
                    f.write((p.stderr or "")[-2000:])
            else:
                u = d.get("usage") or {}
                out["usage"] = {"in": int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0),
                                "out": int(u.get("output_tokens") or 0), "cache_read": int(u.get("cache_read_input_tokens") or 0),
                                "cost": float(d.get("total_cost_usd") or 0.0)}
                out["turns"] = int(d.get("num_turns") or 0)
                if d.get("is_error") or d.get("subtype") not in (None, "success"):
                    out["note"] = f"Claude dừng sớm ({d.get('subtype') or 'lỗi'}) sau {out['turns']} lượt"
                with open(os.path.join(rep, "claude_usage.json"), "w", encoding="utf-8") as f:
                    json.dump({"when": datetime.now().isoformat(timespec="seconds"), "seconds": round(time.time() - t0), "turns": out["turns"],
                               "usage": out["usage"], "session_id": d.get("session_id"), "subtype": d.get("subtype")}, f, ensure_ascii=False, indent=1)
        except subprocess.TimeoutExpired:
            out["note"] = f"Claude chạy quá {rc.get('timeout_min', 25)} phút nên bị dừng (không đo được token của lần này)"
        except OSError as e:
            out["note"] = f"không chạy được Claude ({type(e).__name__})"
        finally:
            try:
                wa = os.path.join(work, "analysis.json")
                if os.path.isfile(wa):
                    shutil.copy2(wa, analysis)  # chép kết quả từ thư mục tạm về đúng chỗ
            except OSError:
                pass
            shutil.rmtree(work, ignore_errors=True)
    an = _load(analysis)
    out["ai"] = bool(isinstance(an, dict) and an.get("cases"))
    if claude is not None and not out["ai"] and not out["note"]:
        out["note"] = "Claude không ghi được file phân tích hợp lệ"
    try:
        out["html"] = rel(build_report.build(last, tester=rc.get("tester", "Hoàng Hiền (hien)"), usage=out["usage"], ai=out["ai"]))
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["note"] = (out["note"] + " | " if out["note"] else "") + f"không dựng được HTML ({type(e).__name__}: {str(e)[:80]})"
    return out
