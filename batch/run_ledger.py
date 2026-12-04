"""Sổ token theo từng bước của mỗi màn (tách từ run_batch.py): ledger_*, TOKEN_STEPS, machine_today_line.

Tách NGUYÊN VĂN từ batch/run_batch.py (không đổi hành vi); run_batch.py nhập lại đúng các tên này nên mọi chỗ gọi cũ vẫn chạy.
"""
from __future__ import annotations

import tokens as tokmod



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
