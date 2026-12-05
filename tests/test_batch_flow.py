"""Test luồng batch mới (không gọi Slack/Google/Claude/trình duyệt thật): tin Slack, ca SKIP, sửa BLOCKED, câu hỏi upload y/n, mã hoá is_unclear."""
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "batch"))

import pytest  # noqa: E402

import publish_evidence as pub  # noqa: E402
import publish_sheet as ps  # noqa: E402
import run_batch  # noqa: E402
import script_gen  # noqa: E402
import sheet_sync  # noqa: E402


class FakeSlack:
    def __init__(self, *a):
        self.posts = []
        self.channel = "D1"
        self.user_id = "U1"

    def post(self, text, thread_ts=None):
        self.posts.append((text, thread_ts))
        return f"ts{len(self.posts)}"

    def _call(self, *a, **k):
        return {"messages": []}


@pytest.fixture
def nt(tmp_path, monkeypatch):
    monkeypatch.setattr(run_batch.slack_notify, "load_env", lambda: ("tok", "U1"))
    monkeypatch.setattr(run_batch.slack_notify, "Slack", FakeSlack)
    cfg = {"slack": {"enabled": True, "heartbeat_min": 60}, "gen": {"auto_approve": True, "mcp": {"enabled": True}}, "windows": ["00:00-23:59"]}
    n = run_batch.Notifier(cfg, "manual", datetime(2026, 11, 30, 18, 0))
    n.store = None
    n.pubs = pub.PublishStore(str(tmp_path / "p.json"))
    return n


def texts(n):
    return "\n".join(t for t, _ in n.slack.posts)


def test_tin_bat_dau_co_danh_sach_man_va_che_do(nt):
    nt.start("Chế độ kế hoạch. ", screens=["HSERP- 1128 (011)", "HSERP- 1140 (023)"])
    nt._stop.set()
    t = texts(nt)
    assert "Sẽ chạy 2 màn" in t and "HSERP- 1140 (023)" in t and "tự duyệt script" in t and "SKIP" in t and "Jira/Figma" in t


def test_tin_man_xong_co_ca_skip_token_va_cau_hoi_upload(nt):
    res = {"status": "DONE", "plan_status": "XONG", "counts": {"PASS": 5, "FAIL": 1, "SKIPPED": 2}, "fails": ["003"], "minutes": 4.0,
           "ai_tokens": {"in": 0, "out": 0}}
    skips = {"007": "không thấy dropdown người soạn", "011": "thiếu dữ liệu cuộc họp 8 người"}
    ts = nt.screen_done(res, "HSERP-1128", "x", "8/8", skips=skips, offer_text="📤 *Đưa bằng chứng lên Drive?*\n↩️ `y` · `n`")
    t = texts(nt)
    assert ts == "ts1"
    assert "Ca bị bỏ qua (2)" in t and "007: không thấy dropdown" in t and "SKIP 2" in t
    assert "Token" in t and "📤" in t  # câu hỏi upload nằm trong cùng tin


def test_screen_done_cat_bot_danh_sach_skip_dai(nt):
    skips = {f"{i:03d}": "lý do" for i in range(1, 15)}
    nt.screen_done({"status": "DONE", "counts": {}, "fails": []}, "T", "x", skips=skips)
    assert "và 4 ca nữa" in texts(nt)


def test_tin_bao_moi_gio_va_tong_ket(nt):
    nt.state.update(total=3, done=1, current="HSERP-1140", stage="Claude sửa 2 ca BLOCKED")
    nt.state["finished"].append({"name": "HSERP-1128", "status": "XONG", "counts": {"PASS": 20, "FAIL": 1, "SKIPPED": 3}, "tokens": 12345})
    nt.issue("Jira (MCP) chưa đăng nhập")
    lines = nt.finished_lines()
    assert "SKIP" in lines[0] or "⏭️ 3" in lines[0]
    nt.finish([{"name": "HSERP-1128", "status": "DONE", "counts": {"PASS": 20}, "fails": [], "blocked": [], "ai_tokens": {"in": 0, "out": 0}}], None, ROOT)
    t = texts(nt)
    assert "Từng màn" in t and "HSERP-1128" in t and "Jira (MCP) chưa đăng nhập" in t


def test_offer_y_dua_len_theo_thread_cua_tin_man_xong(nt, monkeypatch, tmp_path):
    run = tmp_path / "runs" / "2026-11-30_1000_auto"
    (run / "video").mkdir(parents=True)
    (run / "video" / "TC_1.webm").write_bytes(b"v")
    monkeypatch.setattr(pub, "config_problem", lambda cfg: "")
    monkeypatch.setattr(pub, "load_cfg", lambda: {})
    fake = {"ok": True, "error": "", "nothing": False, "files_n": 2, "files_bytes": 2 << 20, "to_upload": ["TC_1"], "skip_upload": ["TC_2"],
            "written": 7, "overwritten": 1, "kept": 3, "missing": [], "folder_link": "https://drive/x", "sent": 2, "skipped_files": 0}
    monkeypatch.setattr(ps, "publish", lambda *a, **k: dict(fake))
    monkeypatch.setattr(ps, "load_testcases", lambda t: {"title": "Màn A"})
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    st = {"cases": {"001": "PASS"}}
    offer = nt.prepare_offer("HSERP-1", "Tab 1", st, [str(run)])
    assert offer and "Không upload lại (1 ca)" in offer["text"] and "ghi đè 1 ô" in offer["text"]
    ts = nt.screen_done({"status": "DONE", "counts": {}, "fails": []}, "HSERP-1", "x", offer_text=offer["text"])
    nt.register_offer(offer, ts)
    o = nt.pubs.find(offer["sig"])
    assert o["ts"] == ts and o["channel"] == "D1" and o["status"] == "pending"
    assert nt.pubs.apply_reply(o, "U1", "U1", "y") == "yes"
    monkeypatch.setattr(pub.PublishStore.__init__, "__defaults__", (str(tmp_path / "p.json"),))  # process_publish đọc lại kho: trỏ về kho tạm của test, không đọc kho thật
    nt.process_publish()
    o = nt.pubs.find(offer["sig"])  # kho được đọc lại -> lấy bản ghi mới
    assert o["status"] == "done"
    last, thread = nt.slack.posts[-1]
    assert thread == ts and "Thư mục bằng chứng" in last
    assert nt.prepare_offer("HSERP-1", "Tab 1", st, [str(run)]) is None  # đã hỏi đúng kết quả này rồi


def test_khong_de_nghi_upload_khi_khong_co_gi_moi(nt, monkeypatch, tmp_path):
    run = tmp_path / "r" / "2026-11-30_1000_auto"
    (run / "video").mkdir(parents=True)
    (run / "video" / "TC_1.webm").write_bytes(b"v")
    monkeypatch.setattr(pub, "config_problem", lambda cfg: "")
    monkeypatch.setattr(ps, "publish", lambda *a, **k: {"error": "", "nothing": True})
    assert nt.prepare_offer("HSERP-1", "T", {"cases": {"001": "PASS"}}, [str(run)]) is None


def test_khong_de_nghi_upload_khi_script_chua_co_bang_chung_theo_ca(nt, monkeypatch, tmp_path):
    run = tmp_path / "r" / "2026-11-30_1000_auto"
    (run / "video").mkdir(parents=True)
    (run / "video" / "full_run.webm").write_bytes(b"v")  # chỉ video cả màn
    monkeypatch.setattr(pub, "config_problem", lambda cfg: "")
    assert nt.prepare_offer("HSERP-1", "T", {"cases": {"001": "PASS"}}, [str(run)]) is None
    assert any("bằng chứng theo ca" in i for i in nt.state["issues"])


# ---------------- sửa BLOCKED một lần rồi SKIP

def _setup_repair(monkeypatch, tmp_path, rerun_cases):
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    rf = tmp_path / "res.json"
    rf.write_text('{"results":[{"tc":"TC_A_001","status":"PASS"},{"tc":"TC_A_002","status":"BLOCKED","note":"không thấy dropdown"},'
                  '{"tc":"TC_A_003","status":"BLOCKED","note":"thiếu dữ liệu"}]}', encoding="utf-8")
    calls = {"repair": [], "runs": []}
    monkeypatch.setattr(script_gen, "repair", lambda t, tab, gc, session, why, dl: calls["repair"].append(why) or {"session": "S2", "usage": {"in": 10, "out": 5, "cost": 0.0}})
    monkeypatch.setattr(script_gen, "skipped_reasons", lambda t: {"TC_A_003": "Claude: không có dữ liệu trên hệ thống"})
    monkeypatch.setattr(run_batch, "run_job", lambda job, cfg, outdir, dl, extra, tag="": calls["runs"].append(extra) or
                        {"status": "DONE", "cases": rerun_cases, "results_file": ""})
    return calls


def test_sua_blocked_mot_lan_roi_skip(monkeypatch, tmp_path, nt):
    # 002: không thấy dropdown (sửa được) · 003: thiếu dữ liệu (Claude sửa cũng vô ích -> SKIP thẳng, không tốn token)
    calls = _setup_repair(monkeypatch, tmp_path, {"002": "BLOCKED"})  # sau khi sửa 002 vẫn BLOCKED
    st = {"cases": {"001": "PASS", "002": "BLOCKED", "003": "BLOCKED"}, "gen": {"session": "S1"}}
    res = {"status": "DONE", "results_file": "res.json"}
    cfg = {"gen": {"enabled": True}, "repair": {"max_passes": 1}}
    run_batch.repair_blocked(cfg, nt, "HSERP-A", "Tab A", st, res, {"script": "s.py"}, str(tmp_path), None)
    assert len(calls["repair"]) == 1 and set(calls["repair"][0]) == {"TC_A_002"}   # chỉ ca sửa được mới gọi Claude
    assert calls["runs"] == [["--cases", "002"]]
    assert st["cases"] == {"001": "PASS", "002": "SKIPPED", "003": "SKIPPED"}
    assert "Thiếu dữ liệu test" in st["skipped"]["003"]
    assert st["gen"]["session"] == "S2" and st["gen"]["repaired"] == ["002"]
    assert any("không sửa được" in i for i in nt.state["issues"])
    # lượt sau (chế độ lặp): 002 lại BLOCKED nhưng đã sửa rồi -> SKIP thẳng, KHÔNG gọi Claude lần nữa
    st["cases"]["002"] = "BLOCKED"
    run_batch.repair_blocked(cfg, nt, "HSERP-A", "Tab A", st, res, {"script": "s.py"}, str(tmp_path), None)
    assert len(calls["repair"]) == 1 and st["cases"]["002"] == "SKIPPED"


def test_sua_blocked_thanh_cong_ghi_run_moi_vao_runs(monkeypatch, tmp_path, nt):
    calls = _setup_repair(monkeypatch, tmp_path, {"002": "PASS"})
    sub = tmp_path / "screens" / "HSERP-A" / "evidence" / "runs" / "2026-11-30_1100_auto" / "data"
    sub.mkdir(parents=True)
    (sub / "results.json").write_text('{"results":[{"tc":"TC_A_002","status":"PASS"}]}', encoding="utf-8")
    rel = "screens/HSERP-A/evidence/runs/2026-11-30_1100_auto/data/results.json"
    monkeypatch.setattr(run_batch, "run_job", lambda job, cfg, outdir, dl, extra, tag="": {"status": "DONE", "cases": {"002": "PASS"}, "results_file": rel, "counts": {"PASS": 1}})
    st = {"cases": {"002": "BLOCKED"}, "gen": {}, "runs": [{"dir": "screens/HSERP-A/evidence/runs/2026-11-30_1000_auto"}]}
    run_batch.repair_blocked({"gen": {"enabled": True}, "repair": {"max_passes": 1}}, nt, "HSERP-A", "Tab A", st, {"status": "DONE", "results_file": "res.json"},
                             {"script": "s.py"}, str(tmp_path), None)
    assert st["cases"]["002"] == "PASS"
    assert [r["dir"] for r in st["runs"]] == ["screens/HSERP-A/evidence/runs/2026-11-30_1000_auto", "screens/HSERP-A/evidence/runs/2026-11-30_1100_auto"]


def test_khong_sua_ca_login(monkeypatch, tmp_path, nt):
    calls = _setup_repair(monkeypatch, tmp_path, {})
    st = {"cases": {"LOGIN": "BLOCKED"}}
    run_batch.repair_blocked({"gen": {"enabled": True}, "repair": {"max_passes": 1}}, nt, "T", "T", st, {"status": "DONE", "results_file": "res.json"},
                             {"script": "s"}, "x", None)
    assert calls["repair"] == [] and st["cases"]["LOGIN"] == "BLOCKED"


def test_sua_blocked_tat_khi_max_passes_0(monkeypatch, tmp_path, nt):
    calls = _setup_repair(monkeypatch, tmp_path, {})
    st = {"cases": {"002": "BLOCKED"}}
    run_batch.repair_blocked({"gen": {"enabled": True}, "repair": {"max_passes": 0}}, nt, "T", "T", st, {"status": "DONE"}, {"script": "s"}, "x", None)
    assert calls["repair"] == [] and st["cases"]["002"] == "BLOCKED"


def test_note_skips_ghi_ly_do(monkeypatch, tmp_path):
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    (tmp_path / "r.json").write_text('{"results":[{"tc":"TC_A_011","status":"SKIP","note":"cần ghi dữ liệu"}]}', encoding="utf-8")
    monkeypatch.setattr(script_gen, "skipped_reasons", lambda t: {})
    st = {"cases": {"011": "SKIP", "012": "SKIPPED"}, "skipped": {"012": "đã có"}}
    run_batch.note_skips(st, {"results_file": "r.json"}, "HSERP-A")
    assert st["skipped"]["011"] == "cần ghi dữ liệu" and st["skipped"]["012"] == "đã có"


# ---------------- phân tích ca chưa rõ

def test_is_unclear():
    assert sheet_sync.is_unclear({"expected": "", "note": ""})
    assert sheet_sync.is_unclear({"expected": "ok", "note": "Cách tính thẻ chưa có trong mô tả, cần xác nhận"})
    assert sheet_sync.is_unclear({"expected": "???", "note": ""})
    assert not sheet_sync.is_unclear({"expected": "Hiển thị 5 thẻ", "note": "", "step": "mở màn"})


def test_cmd_mcp_chi_cho_tool_doc(monkeypatch):
    monkeypatch.setattr(script_gen, "mcp_status", lambda gc: {"jira": True, "figma": True, "jira_prefix": "mcp__claude_ai_Atlassian__", "figma_prefix": "mcp__plugin_figma_figma__", "note": ""})
    on = script_gen._cmd(["claude"], "HSERP-1", {"mcp": {"enabled": True}})
    allowed, deny = on[on.index("--allowedTools") + 1], on[on.index("--disallowedTools") + 1]
    assert "mcp__claude_ai_Atlassian__getJiraIssue" in allowed and "mcp__plugin_figma_figma__get_design_context" in allowed  # tiền tố theo server thật
    assert "mcp__claude_ai_Atlassian__createJiraIssue" in deny
    assert "createJiraIssue" not in allowed and "createJiraIssue" in deny and "addCommentToJiraIssue" in deny and ".env" in deny
    assert "--strict-mcp-config" not in on
    off = script_gen._cmd(["claude"], "HSERP-1", {})
    assert "--strict-mcp-config" in off and "mcp__" not in off[off.index("--allowedTools") + 1]


def test_tu_duyet_script_khi_chay_thu_dat(monkeypatch, tmp_path, nt):
    """handle_gen: auto_approve -> ĐÃ DUYỆT và trả False (chạy chính thức ngay), không hỏi Slack."""
    t = "HSERP-9"
    ev = tmp_path / "screens" / t / "evidence"
    (ev / "gen").mkdir(parents=True)
    (ev / "testcases.json").write_text("{}", encoding="utf-8")
    (tmp_path / "screens" / t / "test_hserp9.py").write_text("# x", encoding="utf-8")
    p = {"testcases": str(ev / "testcases.json"), "script": str(tmp_path / "screens" / t / "test_hserp9.py"), "script_rel": "screens/HSERP-9/test_hserp9.py",
         "summary": str(ev / "gen" / "summary.md"), "gen": str(ev / "gen")}
    monkeypatch.setattr(script_gen, "paths", lambda tk: p)
    monkeypatch.setattr(script_gen, "start", lambda *a, **k: {"ok": True, "session": "S", "usage": {"in": 1, "out": 1, "cost": 0}, "note": ""})
    monkeypatch.setattr(script_gen, "counts", lambda tk: {"auto": 3, "manual": 1, "waiting": 0, "skip": 2, "trial": {"PASS": 2, "FAIL": 1, "BLOCKED": 0}})
    monkeypatch.setattr(script_gen, "read_cases", lambda tk: {})
    monkeypatch.setattr(script_gen, "skipped_reasons", lambda tk: {"TC_9_005": "thiếu dữ liệu"})
    monkeypatch.setattr(script_gen, "mcp_status", lambda gc: {"jira": False, "figma": False, "note": ""})
    monkeypatch.setattr(run_batch.sheet_sync, "service", lambda: object())
    monkeypatch.setattr(run_batch.sheet_sync, "sync", lambda tab, svc=None: {"ok": True, "changed": False, "note": ""})
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    st = {"status": "CHƯA CHẠY", "cases": {}, "gen": {}}
    r = {"ticket": t, "tab": "HSERP- 9 (1)"}
    skip_row = run_batch.handle_gen({"gen": {"enabled": True, "auto_approve": True, "mcp": {"enabled": True}}}, r, st, nt, None, {"left": 1, "svc": None}, {t: st})
    assert skip_row is False and st["gen"]["status"] == "ĐÃ DUYỆT"
    msgs = texts(nt)
    assert "tự dùng script" in msgs.lower() or "Tự dùng script" in msgs
    assert "Jira" in msgs and "chưa đăng nhập" in msgs  # cảnh báo MCP một lần
    assert not any(c for c in [getattr(nt, "store", None)] if c)  # không có câu hỏi duyệt


def test_khong_dung_script_khi_khong_co_ca_chay_thu_dat(monkeypatch, tmp_path, nt):
    t = "HSERP-9"
    ev = tmp_path / "screens" / t / "evidence"
    (ev / "gen").mkdir(parents=True)
    (ev / "testcases.json").write_text("{}", encoding="utf-8")
    (tmp_path / "screens" / t / "test_hserp9.py").write_text("# x", encoding="utf-8")
    p = {"testcases": str(ev / "testcases.json"), "script": str(tmp_path / "screens" / t / "test_hserp9.py"), "script_rel": "s.py",
         "summary": str(ev / "gen" / "summary.md"), "gen": str(ev / "gen")}
    monkeypatch.setattr(script_gen, "paths", lambda tk: p)
    monkeypatch.setattr(script_gen, "start", lambda *a, **k: {"ok": True, "session": "S", "usage": None, "note": ""})
    monkeypatch.setattr(script_gen, "counts", lambda tk: {"auto": 2, "manual": 0, "waiting": 0, "skip": 0, "trial": {"PASS": 0, "FAIL": 0, "BLOCKED": 2}})
    monkeypatch.setattr(script_gen, "read_cases", lambda tk: {})
    monkeypatch.setattr(script_gen, "skipped_reasons", lambda tk: {})
    monkeypatch.setattr(run_batch.sheet_sync, "service", lambda: object())
    monkeypatch.setattr(run_batch.sheet_sync, "sync", lambda tab, svc=None: {"ok": True, "changed": False, "note": ""})
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    st = {"status": "CHƯA CHẠY", "cases": {}, "gen": {}}
    skip_row = run_batch.handle_gen({"gen": {"enabled": True, "auto_approve": True}}, {"ticket": t, "tab": "T"}, st, nt, None, {"left": 1, "svc": None}, {t: st})
    assert skip_row is True and st["status"] == "LỖI SINH SCRIPT"


def _prompt_for(monkeypatch, tmp_path, figma_url):
    """Dựng prompt sinh script (không gọi Claude) với FIGMA_URL cho trước; trả về prompt."""
    captured = {}
    monkeypatch.setattr(script_gen, "_call", lambda ticket, prompt, gc, session, oq, known, dl: captured.setdefault("p", prompt) and {"ok": True})
    monkeypatch.setattr(script_gen, "mcp_status", lambda gc: {"jira": True, "figma": True, "jira_prefix": "", "figma_prefix": "", "note": ""})
    sys.path.insert(0, os.path.join(ROOT, "common"))
    import tms_config
    real = tms_config.load
    monkeypatch.setattr(tms_config, "load", lambda *a, **k: {**real(), "figma_url": figma_url})
    script_gen.start("HSERP-1128", "HSERP- 1128 (011)", {"mcp": {"enabled": True}})
    return captured["p"]


def test_prompt_khong_co_link_figma_thi_bao_claude_lay_tu_jira(monkeypatch, tmp_path):
    p = _prompt_for(monkeypatch, tmp_path, "")
    assert "CHƯA cấu hình link Figma" in p and "tự lấy link Figma" in p and "specom-inc-vn.atlassian.net/browse/HSERP-1128" in p


def test_prompt_co_link_figma_thi_dung_link_cua_config(monkeypatch, tmp_path):
    p = _prompt_for(monkeypatch, tmp_path, "https://www.figma.com/design/ABC/x?node-id=1-2")
    assert "https://www.figma.com/design/ABC/x?node-id=1-2" in p and "CHƯA cấu hình link Figma" not in p


# ---------------- chạy lại mỗi lượt

def test_should_rerun():
    done, partial, fresh = {"status": "XONG", "window": "w1"}, {"status": "CHẠY DỞ"}, {"status": "CHƯA CHẠY"}
    on, off = {"plan": {"rerun_each_run": True}}, {"plan": {"rerun_each_run": False}}
    r_once, r_loop = {"repeat": "none"}, {"repeat": "window"}
    assert run_batch.should_rerun(on, r_once, done, "w1")            # mỗi lượt: màn XONG chạy lại kể cả cùng khung giờ
    assert not run_batch.should_rerun(on, r_once, partial, "w1")     # chạy dở vì bị ngắt: chạy tiếp, không làm lại
    assert not run_batch.should_rerun(on, r_once, fresh, "w1")
    assert not run_batch.should_rerun(off, r_once, done, "w2")       # tắt: màn XONG bỏ qua
    assert run_batch.should_rerun(off, r_loop, done, "w2")           # `| lặp`: chạy lại khi sang khung giờ khác
    assert not run_batch.should_rerun(off, r_loop, done, "w1")       # ...nhưng không lặp trong cùng khung giờ


# ---------------- tự quét tab Google Sheet

import plan as planmod  # noqa: E402


def _plan_file(tmp_path, text):
    p = tmp_path / "KE_HOACH_CHAY.txt"
    p.write_text(text, encoding="utf-8")
    return str(p)


PLAN_TXT = """# KẾ HOẠCH — hướng dẫn: gõ ! đầu dòng, vd  ! HSERP- 1128 (011)  (chạy lại một lần).
# Tùy chọn sau dấu |:   HSERP- 1137 (020) | ca=001,006 | lặp

HSERP- 1140 (023)    # [batch] XONG 5/5 · PASS 5
# HSERP- 1120 (003)
#HSERP- 1133 (016)
! HSERP- 1132 (015) | acc=TRANG
"""


def test_commented_tabs_chi_nhan_dong_tat_that(tmp_path):
    c = planmod.commented_tabs(_plan_file(tmp_path, PLAN_TXT))
    assert c == {"hserp- 1120 (003)", "hserp- 1133 (016)"}  # câu hướng dẫn nhắc tên tab giữa câu KHÔNG tính; dòng đang bật không tính


def test_scan_new_tabs(tmp_path):
    path = _plan_file(tmp_path, PLAN_TXT)
    rows, _ = planmod.read_plan_txt(path)
    tabs = ["스토리 색인", "GNB", "Common", "HSERP- 1140 (023)", "HSERP- 1132 (015)", "HSERP- 1120 (003)", "HSERP- 1133 (016)",
            "HSERP- 1150 (031)", "HSERP- 1151 (032)", "HSERP- 1140 (024)"]
    new, later, dup = planmod.scan_new_tabs(tabs, rows, planmod.commented_tabs(path))
    assert new == ["HSERP- 1150 (031)", "HSERP- 1151 (032)"]  # tab đang bật / đã tắt bằng # / không phải tab ticket đều không thêm
    assert dup == ["HSERP- 1140 (024)"]                          # trùng số ticket 1140 với màn đã có
    new2, later2, _ = planmod.scan_new_tabs(tabs, rows, planmod.commented_tabs(path), max_new=1)
    assert new2 == ["HSERP- 1150 (031)"] and later2 == ["HSERP- 1151 (032)"]
    assert planmod.scan_new_tabs(tabs, rows, planmod.commented_tabs(path), exclude=["1151"])[0] == ["HSERP- 1150 (031)"]


def test_append_tabs_chi_them_cuoi_file(tmp_path):
    path = _plan_file(tmp_path, PLAN_TXT.rstrip("\n"))  # file không có xuống dòng cuối
    ok, _ = planmod.append_tabs(path, ["HSERP- 1150 (031)"], "2026-11-30")
    assert ok
    text = open(path, encoding="utf-8").read()
    assert text.startswith(PLAN_TXT.rstrip("\n")) and text.rstrip().endswith("HSERP- 1150 (031)    # [batch] MỚI từ Sheet 2026-11-30")
    rows, _ = planmod.read_plan_txt(path)
    assert "HSERP- 1150 (031)" in [r["tab"] for r in rows]  # dòng mới đọc lại được như dòng bình thường
    # lần quét sau: tab này đã có trong kế hoạch -> không thêm lại
    assert planmod.scan_new_tabs(["HSERP- 1150 (031)"], rows, planmod.commented_tabs(path))[0] == []


def test_scan_sheet_them_tab_moi_va_bao_slack(monkeypatch, tmp_path, nt):
    path = _plan_file(tmp_path, PLAN_TXT)
    rows, _ = planmod.read_plan_txt(path)
    monkeypatch.setattr(run_batch.sheet_sync, "service", lambda: object())
    monkeypatch.setattr(run_batch.sheet_sync, "list_tabs", lambda svc=None: ["GNB", "HSERP- 1140 (023)", "HSERP- 1150 (031)"])
    n = run_batch.scan_sheet({"scan": {"enabled": True}}, nt, path, rows, {"svc": None})
    assert n == 1 and "HSERP- 1150 (031)" in open(path, encoding="utf-8").read()
    assert "Quét Google Sheet" in texts(nt) and "HSERP- 1150 (031)" in texts(nt)
    assert run_batch.scan_sheet({"scan": {"enabled": False}}, nt, path, rows, {"svc": None}) == 0


def test_scan_sheet_loi_google_khong_lam_hong_batch(monkeypatch, tmp_path, nt):
    path = _plan_file(tmp_path, PLAN_TXT)
    rows, _ = planmod.read_plan_txt(path)
    monkeypatch.setattr(run_batch.sheet_sync, "service", lambda: (_ for _ in ()).throw(RuntimeError("thiếu QA_SHEET_URL")))
    assert run_batch.scan_sheet({"scan": {"enabled": True}}, nt, path, rows, {"svc": None}) == 0
    assert any("không quét được" in i for i in nt.state["issues"])
    assert open(path, encoding="utf-8").read() == PLAN_TXT  # không đụng file kế hoạch
