"""Tổng hợp token Claude Code đã dùng, đọc từ nhật ký phiên trên máy (~/.claude/projects/**/*.jsonl).

- CHỈ cộng các con số `usage` của từng lượt trả lời; KHÔNG đọc, KHÔNG đưa nội dung hội thoại ra ngoài.
- Một lượt trả lời có thể bị ghi nhiều dòng -> loại trùng theo (message id, requestId), lấy bản có output lớn nhất.
- "Đã dùng" = đầu vào mới + tạo cache + đầu ra. "Đọc lại cache" (rẻ, rất lớn) hiển thị riêng, không cộng vào.
- "Còn lại" KHÔNG có sẵn trên máy (hạn mức của gói không được lưu): chỉ tính được khi bạn đặt ngân sách
  `tokens.monthly_budget` trong config.json (đơn vị: token, cùng cách tính với "đã dùng").
- Batch chạy Playwright nên bản thân nó dùng 0 token AI.
"""

from __future__ import annotations

import glob
import json
import os
import re
import time
from datetime import date, datetime

CLAUDE_PROJECTS = os.path.join(os.path.expanduser("~"), ".claude", "projects")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def project_dir_name(root: str = PROJECT_ROOT) -> str:
    """Tên thư mục nhật ký Claude Code của dự án: mọi ký tự không phải chữ/số thành '-' (vd D:\tms_auto_test -> D--tms-auto-test)."""
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root))
_cache: dict = {"t": 0.0, "scope": None, "val": None}


def _blank() -> dict:
    return {"in": 0, "out": 0, "cache_create": 0, "cache_read": 0, "calls": 0}


def _add(b: dict, u: dict):
    b["in"] += int(u.get("input_tokens") or 0)
    b["out"] += int(u.get("output_tokens") or 0)
    b["cache_create"] += int(u.get("cache_creation_input_tokens") or 0)
    b["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
    b["calls"] += 1


def collect(scope: str = "all") -> dict:
    """scope: 'all' = mọi dự án Claude Code trên máy; 'project' = chỉ dự án này (thư mục gốc chứa batch/)."""
    if _cache["val"] is not None and _cache["scope"] == scope and time.time() - _cache["t"] < 60:
        return _cache["val"]
    seen: dict = {}
    if os.path.isdir(CLAUDE_PROJECTS):
        for d in glob.glob(os.path.join(CLAUDE_PROJECTS, "*")):
            if scope == "project" and os.path.basename(d).lower() != project_dir_name().lower():
                continue
            for f in glob.glob(os.path.join(d, "**", "*.jsonl"), recursive=True):
                try:
                    with open(f, encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            if '"usage"' not in line:
                                continue
                            try:
                                o = json.loads(line)
                            except ValueError:
                                continue
                            m = o.get("message")
                            u = m.get("usage") if isinstance(m, dict) else None
                            if not isinstance(u, dict):
                                continue
                            key = (m.get("id"), o.get("requestId"))
                            if key == (None, None):
                                continue
                            old = seen.get(key)
                            if old is None or int(u.get("output_tokens") or 0) >= int(old[1].get("output_tokens") or 0):
                                seen[key] = (o.get("timestamp"), u)
                except OSError:
                    continue
    today, month = date.today(), (date.today().year, date.today().month)
    out = {"day": _blank(), "month": _blank(), "total": _blank(), "scope": scope}
    for ts, u in seen.values():
        _add(out["total"], u)
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone()
        except ValueError:
            continue
        if (dt.year, dt.month) == month:
            _add(out["month"], u)
            if dt.date() == today:
                _add(out["day"], u)
    _cache.update(t=time.time(), scope=scope, val=out)
    return out


def used(b: dict) -> int:
    return b["in"] + b["cache_create"] + b["out"]


def fmt(n: float) -> str:
    n = float(n)
    if n >= 1e6:
        return f"{n / 1e6:.1f}".replace(".", ",") + "M"
    if n >= 1e3:
        return f"{n / 1e3:.0f}K"
    return str(int(n))


def snapshot(cfg: dict) -> dict:
    tc = cfg.get("tokens", {})
    c = collect(tc.get("scope", "all"))
    budget = tc.get("monthly_budget")
    month_used = used(c["month"])
    snap = {"day_used": used(c["day"]), "month_used": month_used, "month_cache_read": c["month"]["cache_read"], "budget": budget,
            "remaining": (max(float(budget) - month_used, 0) if budget else None), "scope": c["scope"]}
    return snap


def footer(cfg: dict) -> str:
    """Dòng token gắn vào cuối tin Slack."""
    try:
        s = snapshot(cfg)
    except Exception:  # noqa: BLE001  (không để lỗi đọc nhật ký làm hỏng thông báo)
        return "🔢 Token: không đọc được nhật ký Claude Code."
    lines = ["🔢 *Token* — batch này dùng AI: *0* (chạy Playwright, không gọi AI)."]
    lines.append(f"Claude Code ({'mọi dự án' if s['scope'] == 'all' else 'dự án này'}): hôm nay đã dùng *{fmt(s['day_used'])}* · tháng này *{fmt(s['month_used'])}* "
                 f"(đọc lại cache: {fmt(s['month_cache_read'])}, không tính).")
    if s["budget"]:
        pct = 100 * s["remaining"] / float(s["budget"])
        lines.append(f"Ngân sách tháng {fmt(s['budget'])} → *còn lại {fmt(s['remaining'])}* ({pct:.0f}%).")
    else:
        lines.append("Còn lại: *chưa tính được* — máy không lưu hạn mức gói; đặt `tokens.monthly_budget` trong `batch/config.json` "
                     "(hạn mức thật xem bằng `/usage` trong Claude Code).")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    cfgp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    cfg = json.load(open(cfgp, encoding="utf-8")) if os.path.exists(cfgp) else {}
    print(footer(cfg))
