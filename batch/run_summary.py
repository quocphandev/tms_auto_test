"""Ghi summary.md/summary.json/LATEST.md của một lượt batch (tách từ run_batch.py).

Tách NGUYÊN VĂN từ batch/run_batch.py (không đổi hành vi); run_batch.py nhập lại đúng các tên này nên mọi chỗ gọi cũ vẫn chạy.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from run_helpers import (case_key, previous_cases, run_dir_from_file)
from run_ledger import (ledger_fill, ledger_run_lines, ledger_screen_lines)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BATCH_DIR = os.path.join(HERE, "batch")
OUT_ROOT = os.path.join(BATCH_DIR, "runs")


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
