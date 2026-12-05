"""Test tin hỏi Slack cho ca BLOCKED (nêu rõ ca nào / vì sao / tài khoản / lựa chọn test tay) và tùy chọn `| acc=` của kế hoạch."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "batch"))

import plan as planmod  # noqa: E402
import run_batch  # noqa: E402
import slack_conflicts as sc  # noqa: E402


# ------------------------------------------------------------ trả lời `t` = test tay
@pytest.mark.parametrize("text,want", [("t", sc.MANUAL), (" T ", sc.MANUAL), ("b", sc.SKIP), ("d", sc.STOP),
                                       ("test tay", sc.INFO), ("t, làm tay", sc.INFO), ("dùng HOANGNHAT", sc.INFO)])
def test_parse_reply_actions(text, want):
    assert sc.parse_reply(text)[0] == want


def test_parse_reply_empty():
    assert sc.parse_reply("  ") is None


# ------------------------------------------------------------ chẩn đoán nguyên nhân
@pytest.mark.parametrize("note,label_part", [
    ("không mở được /settings/visibility (thiếu quyền? dùng --account HOANGNHAT)", "thiếu quyền"),
    ("không có dòng dữ liệu", "Thiếu dữ liệu"),
    ("Sheet ghi 기준 확인", "tiêu chí"),
    ("không mở được dropdown / không thấy option", "phần tử"),
    ("", "không ghi rõ"),
])
def test_diagnose_label(note, label_part):
    label, hint = sc.diagnose(note, "HIEN")
    assert label_part in label and hint


def test_diagnose_permission_hint_names_account_and_role():
    _, hint = sc.diagnose("thiếu quyền", "HIEN")
    assert "HIEN" in hint and "사용자" in hint and "acc=" in hint


# ------------------------------------------------------------ nội dung tin
def _conflict(**extra):
    return {"id": "C-021", "ticket": "HSERP-1140", "tc": "TC_WST_002", "kind": "run", "problem": "không mở được /settings/visibility",
            "tried": "x", "need": "y",
            "extra": {"name": "UI - Phạm vi công khai mặc định", "step": "1. Vào Cài đặt", "account": "HIEN (사용자)", "kind_label": "Không vào được màn",
                      "hint": "dùng tài khoản khác", "manual_cmd": '/tms-qa-test HSERP-1140 "HSERP- 1140 (023)" hoangnhat', **extra}}


def test_blocked_message_says_which_case_why_and_offers_manual():
    m = sc.build_question_message(_conflict())
    for needle in ("TC_WST_002", "UI - Phạm vi công khai mặc định", "Vì sao bị chặn", "không mở được /settings/visibility",
                   "Đã chạy bằng tài khoản", "HIEN", "`t`", "test tay", "/tms-qa-test HSERP-1140", "`b`", "`d`"):
        assert needle in m, needle


def test_old_style_conflict_without_extra_still_renders():
    c = {"id": "C-001", "ticket": "HSERP-1128", "tc": "TC_FUP_011", "kind": "run", "problem": "p", "tried": "t", "need": "n"}
    m = sc.build_question_message(c)
    assert "Vấn đề" in m and "TC_FUP_011" in m


def test_other_kinds_are_unchanged():
    c = {"id": "C-002", "ticket": "HSERP-1119", "tc": "SCRIPT", "kind": "gen_approve", "problem": "p", "tried": "t", "need": "n"}
    m = sc.build_question_message(c)
    assert "`y`" in m and "`n`" in m and "`t`" not in m


def test_manual_ack_contains_command():
    m = sc.build_ack_message(sc.MANUAL, tc="TC_WST_002", cmd="/tms-qa-test HSERP-1140")
    assert "test tay" in m and "/tms-qa-test HSERP-1140" in m


def test_store_keeps_extra(tmp_path):
    st = sc.ConflictStore(str(tmp_path / "c.json"))
    c = st.create("HSERP-1140", "TC_WST_002", "p", "t", "n", extra={"name": "N"})
    assert c["extra"]["name"] == "N"
    assert "extra" not in st.create("HSERP-1140", "TC_WST_003", "p", "t", "n")


# ------------------------------------------------------------ tài khoản theo màn: `| acc=`
@pytest.mark.parametrize("line,acc", [("HSERP- 1140 (023) | acc=HOANGNHAT", "HOANGNHAT"), ("HSERP- 1140 (023) | tk=trang | ca=001", "TRANG"),
                                      ("HSERP- 1140 (023) | account = hoangnhat", "HOANGNHAT"), ("HSERP- 1140 (023)", ""),
                                      ("HSERP- 1140 (023) | ca=001,002", "")])
def test_plan_account_option(tmp_path, line, acc):
    f = tmp_path / "plan.txt"
    f.write_text(line + "\n", encoding="utf-8")
    rows, _ = planmod.read_plan_txt(str(f))
    assert rows[0]["account"] == acc


def test_plan_account_option_does_not_break_cases(tmp_path):
    f = tmp_path / "plan.txt"
    f.write_text("HSERP- 1140 (023) | acc=HOANGNHAT | ca=002,003 | lặp\n", encoding="utf-8")
    r = planmod.read_plan_txt(str(f))[0][0]
    assert r["account"] == "HOANGNHAT" and r["cases"] == ["002", "003"] and r["repeat"] == "window"


def test_job_for_row_account_wins_over_default(tmp_path, monkeypatch):
    (tmp_path / "s.py").write_text("")
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))  # find_job chỉ nhận job có file script thật
    cfg = {"account": "HIEN", "jobs": [{"name": "HSERP-1140", "script": "s.py", "args": [], "results_glob": "g", "enabled": True}]}
    j = run_batch.job_for_row(cfg, {"ticket": "HSERP-1140", "account": "HOANGNHAT"})
    assert j["args"][-2:] == ["--account", "HOANGNHAT"]  # đứng SAU --account mặc định trong lệnh => argparse lấy giá trị này
    assert run_batch.job_for_row(cfg, {"ticket": "HSERP-1140", "account": ""})["args"] == []


def test_effective_account_priority():
    cfg = {"account": "HIEN"}
    assert run_batch.eff_account(cfg, None, None) == "HIEN"
    assert run_batch.eff_account(cfg, {"args": ["--account", "TRANG"]}, {"account": ""}) == "TRANG"
    assert run_batch.eff_account(cfg, {"args": ["--account", "TRANG"]}, {"account": "hoangnhat"}) == "HOANGNHAT"


def test_command_line_puts_plan_account_last(monkeypatch, tmp_path):
    (tmp_path / "s.py").write_text("")
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    """run_job ghép: [... --account <mặc định>] + job.args => `--account` của dòng kế hoạch đứng sau cùng."""
    cfg = {"account": "HIEN"}
    job = run_batch.job_for_row({"account": "HIEN", "jobs": [{"name": "HSERP-1140", "script": "s.py", "args": [], "results_glob": "g", "enabled": True}]},
                                {"ticket": "HSERP-1140", "account": "HOANGNHAT"})
    cmd = ["--account", cfg["account"]] + job["args"]
    assert cmd[-1] == "HOANGNHAT" and cmd.index("--account") == 0
