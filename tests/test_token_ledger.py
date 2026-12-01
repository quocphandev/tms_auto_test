"""Sổ token theo từng bước của một lượt batch (không gọi mạng/Slack/Claude)."""
import os
import sys
from datetime import datetime

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "batch"))

import run_batch  # noqa: E402
import tokens  # noqa: E402


class FakeSlack:
    def __init__(self, *a, **k):
        self.posts = []
        self.channel, self.user_id = "D1", "U1"

    def post(self, text, thread_ts=None):
        self.posts.append((text, thread_ts))
        return f"ts{len(self.posts)}"

    def _call(self, *a, **k):
        return {"messages": []}


@pytest.fixture
def nt(monkeypatch):
    monkeypatch.setattr(run_batch.slack_notify, "load_env", lambda: ("tok", "U1"))
    monkeypatch.setattr(run_batch.slack_notify, "Slack", FakeSlack)
    monkeypatch.setattr(run_batch, "machine_today_line", lambda cfg, total: "")
    n = run_batch.Notifier({"slack": {"enabled": True}, "windows": ["00:00-23:59"]}, "manual", datetime(2026, 12, 1, 18, 0))
    n.store = n.pubs = None
    return n


def text(n):
    return "\n".join(t for t, _ in n.slack.posts)


def test_cong_don_cung_man_cung_buoc():
    led = []
    run_batch.ledger_add(led, "HSERP-1", "gen", {"in": 1000, "out": 200, "cost": 0.5, "cache_read": 50}, 10)
    run_batch.ledger_add(led, "HSERP-1", "gen", {"in": 500, "out": 100, "cost": 0.25}, 5)
    run_batch.ledger_add(led, "HSERP-1", "report", {"in": 300, "out": 30}, 3)
    assert len(led) == 2
    g = led[0]
    assert (g["in"], g["out"], g["cache_read"], g["cost"], g["turns"], g["calls"]) == (1500, 300, 50, 0.75, 15, 2)
    s = run_batch.ledger_sum(led)
    assert s["in"] + s["out"] == 2130


def test_bang_mot_man_du_buoc_va_dong_tong():
    led = []
    run_batch.ledger_add(led, "HSERP-1", "gen", {"in": 1_000_000, "out": 200_000}, 40)
    run_batch.ledger_add(led, "HSERP-1", "report", None, note="kết quả không đổi, không viết lại")
    lines = run_batch.ledger_screen_lines(led, "HSERP-1")
    joined = "\n".join(lines)
    for _, name, _ in run_batch.TOKEN_STEPS:  # đủ mọi bước, kể cả bước không dùng AI
        assert name in joined
    assert "Sinh script" in joined and "1,2M" in joined
    assert "Upload Drive + ghi Sheet: 0 (không dùng AI)" in joined
    assert "Sửa ca BLOCKED: 0 (lượt này không cần)" in joined
    assert "Viết báo cáo: 0 (kết quả không đổi" in joined
    assert lines[-1].strip().startswith("= Tổng màn này") and "1,2M" in lines[-1]


def test_bang_ca_luot_theo_man_theo_buoc_va_tong():
    led = []
    run_batch.ledger_add(led, "A", "gen", {"in": 100_000, "out": 20_000, "cost": 1.0})
    run_batch.ledger_add(led, "A", "repair", {"in": 30_000, "out": 5_000, "cost": 0.2})
    run_batch.ledger_add(led, "B", "report", {"in": 10_000, "out": 2_000})
    run_batch.ledger_add(led, "C", "run", None)
    lines = run_batch.ledger_run_lines(led)
    joined = "\n".join(lines)
    assert "• A: Sinh script" in joined and "Sửa ca BLOCKED 35K" in joined and "→ 155K" in joined
    assert "• B: Viết báo cáo 12K" in joined
    assert "• C: 0 (không gọi AI)" in joined
    assert "Theo bước:" in joined and "Upload Drive + ghi Sheet: 0" in joined
    assert lines[-1].startswith("🔢 *Tổng token cả lượt: 167K*") and "$1.20" in lines[-1]


def test_gen_tokens_va_repair_ghi_vao_so(nt):
    st, g = {}, {}
    run_batch._gen_tokens(st, g, {"usage": {"in": 10, "out": 5}, "turns": 2}, nt, "HSERP-9", "gen")
    run_batch._gen_tokens(st, g, {"usage": {"in": 4, "out": 1}}, nt, "HSERP-9", "repair")
    steps = {e["step"]: e["in"] + e["out"] for e in nt.tok_steps}
    assert steps == {"gen": 15, "repair": 5}
    assert st["ai_tokens"] == {"in": 14, "out": 6}


def test_tin_man_xong_co_bang_buoc(nt):
    run_batch.ledger_add(nt.tok_steps, "HSERP-9", "gen", {"in": 50_000, "out": 10_000})
    run_batch.ledger_add(nt.tok_steps, "HSERP-9", "report", {"in": 8_000, "out": 2_000})
    nt.screen_done({"status": "DONE", "counts": {"PASS": 1}, "fails": [], "ai_tokens": {"in": 8_000, "out": 2_000}}, "HSERP-9", "x")
    t = text(nt)
    assert "Token theo từng bước" in t and "Sinh script" in t and "60K" in t and "Tổng màn này: *70K*" in t


def test_tong_ket_khong_lay_so_cong_don_qua_cac_luot(nt):
    run_batch.ledger_add(nt.tok_steps, "HSERP-9", "report", {"in": 1_000, "out": 500})
    nt.state["finished"].append({"name": "HSERP-9", "status": "XONG", "counts": {}, "tokens": 1_500})
    # số tích lũy cũ của màn (nhiều lượt) rất lớn: không được lấy làm tổng của lượt này
    nt.finish([{"name": "HSERP-9", "status": "DONE", "counts": {}, "fails": [], "blocked": [], "ai_tokens": {"in": 9_000_000, "out": 0}}], None, ROOT)
    t = text(nt)
    assert "Tổng token cả lượt: 2K" in t and "9,0M" not in t


def test_ten_thu_muc_du_an_cua_claude_code():
    assert tokens.project_dir_name(r"D:\tms_auto_test") == "D--tms-auto-test"
