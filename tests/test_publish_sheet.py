"""Test hàm thuần của batch/publish_sheet.py (không gọi Google/mạng): chọn Round, không ghi đè, Role/Note/TYPE, link từng file."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "batch"))

import publish_sheet as ps  # noqa: E402

HEAD = ["No", "Test case ID", "Role", "Round 1", "Round 2", "Round 3", "Actual Result", "Evidence", "Note", "Executed date", "TYPE"]


def item(tc="TC_1", status="PASS", files=None, **kw):
    d = {"tc": tc, "status": status, "role": "hien (USER)", "result": "", "note": "n", "type": "", "date": "2026.11.30",
         "files": files or ["video/TC_1.webm", "screenshots/TC_1/TC_1_01_a.png"], "run_dir": ""}
    d.update(kw)
    return d


def rows_with(*data):
    return [["Project"], HEAD, *data]


def cols(plan):
    return sorted(w["range"].split("!")[1] for w in plan["writes"])


def test_round_trong_ke_tiep():
    r = ["1", "TC_1", "", "PASS", "", "", "", "", "", "", ""]
    p = ps.plan_case_writes(rows_with(r), [item()], "T")
    assert "E3" in cols(p)  # Round 2 (cột E) = trống kế tiếp sau Round 1 có chữ
    assert "D3" not in cols(p)


def test_round_khong_lap_o_trong_truoc_round_da_co():
    head = HEAD
    row = ["1", "TC_1", "", "", "FAIL", "", "", "", "", "", ""]  # Round 1 trống nhưng Round 2 đã có
    i, _ = ps.pick_round_col([h.lower() for h in head], row)
    assert head[i] == "Round 3"


def test_round_het_cot():
    row = ["1", "TC_1", "", "PASS", "PASS", "PASS", "", "", "", "", ""]
    i, why = ps.pick_round_col([h.lower() for h in HEAD], row)
    assert i == -1 and "Round" in why


def test_ep_round_va_khong_ghi_de():
    row = ["1", "TC_1", "", "", "PASS", "", "", "", "", "", ""]
    i, why = ps.pick_round_col([h.lower() for h in HEAD], row, force=2)
    assert i == -1 and "giữ nguyên" in why
    i, _ = ps.pick_round_col([h.lower() for h in HEAD], row, force=1)
    assert HEAD[i] == "Round 1"


def test_khong_ghi_de_o_co_chu():
    r = ["1", "TC_1", "QA cũ", "", "", "", "", "link cũ", "note cũ", "2026.01.01", "UI"]
    p = ps.plan_case_writes(rows_with(r), [item()], "T")
    got = cols(p)
    assert not any(c.startswith(x) for c in got for x in ("C", "H", "I", "J", "K"))  # Role (không còn ghi từ 2026-12-05)/Evidence/Note/Date/TYPE giữ
    assert "D3" in got  # Round 1 trống thì ghi
    assert p["kept"] >= 3  # Evidence/Note/Date/TYPE đã có chữ; Role không còn nằm trong danh sách ghi


def test_link_tung_file_va_actual_result_chi_cho_fail():
    r = ["1", "TC_1"] + [""] * 9
    links = {"video/TC_1.webm": "https://drive/v", "screenshots/TC_1/TC_1_01_a.png": "https://drive/i"}
    p = ps.plan_case_writes(rows_with(r), [item(status="FAIL", result="[QA-AI] FAIL — x")], "T", links=links)
    ev = next(w for w in p["writes"] if w["range"].endswith("H3"))["values"][0][0]
    assert ev == "https://drive/v\nhttps://drive/i"  # chỉ link, không ghi tên file
    assert any(w["range"].endswith("G3") for w in p["writes"])
    p2 = ps.plan_case_writes(rows_with(r), [item(status="PASS")], "T", links=links)
    assert not any(w["range"].endswith("G3") for w in p2["writes"])  # PASS không có Actual Result


def test_blocked_khong_ghi_round():
    r = ["1", "TC_1"] + [""] * 9
    p = ps.plan_case_writes(rows_with(r), [item(status="BLOCKED", result="r")], "T")
    assert not any(w["range"][-2:] in ("D3", "E3", "F3") for w in p["writes"])


def test_thieu_cot_tuy_chon_va_thieu_ca():
    head = ["Test case ID", "Actual Result", "Evidence", "Executed date"]  # không Role/Note/TYPE/Round
    p = ps.plan_case_writes([head, ["TC_1", "", "", ""]], [item(), item(tc="TC_X")], "T")
    assert p["missing"] == ["TC_X"] and not p["error"]
    assert {c["action"] for pv in p["preview"] for c in pv["cells"]} >= {"ghi", "bỏ qua"}


def test_thieu_header():
    assert ps.plan_case_writes([["a"]], [item()], "T")["error"]


def test_ten_thu_muc_man_hinh():
    assert "/" not in ps.safe_folder("a/b:c") and ps.safe_folder("") == "man-hinh"


# ---------------- luật Round 2 trở đi (người dùng chốt 2026-11-30) + chống ghi thừa + placeholder

def test_round2_khac_round1_thi_ghi_de():
    r = ["1", "TC_1", "QA", "FAIL", "", "", "lỗi cũ", "link cũ", "note cũ", "2026.11.20", "UI"]
    p = ps.plan_case_writes(rows_with(r), [item(status="PASS")], "T")
    got = cols(p)
    assert "E3" in got                                   # Round 2 = PASS
    assert all(any(c == x for c in got) for x in ("G3", "H3", "I3", "J3"))  # Actual Result/Evidence/Note/Date bị ghi đè
    assert not any(c in ("C3", "K3") for c in got)       # Role/TYPE vẫn giữ
    assert p["overwritten"] == 4


def test_round2_giong_round1_khong_dung_cot_khac():
    r = ["1", "TC_1", "QA", "PASS", "", "", "", "link cũ", "note cũ", "2026.11.20", "UI"]
    p = ps.plan_case_writes(rows_with(r), [item(status="PASS")], "T")
    assert cols(p) == ["E3"] and p["overwritten"] == 0   # chỉ ghi ô Round 2


def test_chay_lai_dung_lan_vua_ghi_khong_ghi_round_thua():
    r = ["1", "TC_1", "QA", "PASS", "", "", "", "link", "note", "2026.11.30", "UI"]
    p = ps.plan_case_writes(rows_with(r), [item(status="PASS", date="2026.11.30")], "T")
    assert p["writes"] == [] and "đã ghi hôm nay" in p["preview"][0]["cells"][0]["why"]
    p2 = ps.plan_case_writes(rows_with(r), [item(status="PASS", date="2026.11.30")], "T", force_round=2)
    assert "E3" in cols(p2)                              # --round ép được


def test_blocked_khong_ghi_de_bang_chung_cu():
    r = ["1", "TC_1", "QA", "PASS", "", "", "", "link cũ", "note cũ", "2026.11.20", "UI"]
    p = ps.plan_case_writes(rows_with(r), [item(status="BLOCKED", result="r")], "T")
    assert p["overwritten"] == 0 and not any(c in ("H3", "I3", "J3") for c in cols(p))


def test_khong_ghi_placeholder_khi_ghi_that():
    r = ["1", "TC_1"] + [""] * 9
    its = [item(files=["video/TC_1.webm", "screenshots/TC_1/TC_1_01_a.png"], run_dir="/x/2026-11-30_1700_auto")]
    p = ps.plan_case_writes(rows_with(r), its, "T", links={"video/TC_1.webm": "https://d/v"}, preview=False)
    ev = next(w for w in p["writes"] if w["range"].endswith("H3"))["values"][0][0]
    assert "sẽ có sau" not in ev and "https://d/v" in ev and "TC_1_01_a.png" not in ev
    pv = ps.plan_case_writes(rows_with(r), its, "T")
    assert "(sẽ có sau upload)" in next(w for w in pv["writes"] if w["range"].endswith("H3"))["values"][0][0]


def test_ten_file_drive_co_tien_to_lan_chay():
    assert ps.drive_name("/a/b/2026-11-30_1700_auto", "video/TC_1.webm") == "2026-11-30_1700_auto_TC_1.webm"
    assert ps.drive_name("/a/b/2026-11-30_1700_auto/", "screenshots/TC_1/x.png") == "2026-11-30_1700_auto_x.png"


def test_executed_date_la_ngay_chay_khong_phai_ngay_publish(tmp_path, monkeypatch):
    run = tmp_path / "evidence" / "runs" / "2026-11-20_0900_auto"
    (run / "data").mkdir(parents=True)
    (run / "data" / "results.json").write_text(
        '{"run_at":"2026-11-20T09:00:00+09:00","me":{"name":"hien","role":"USER"},"results":[{"tc":"TC_1","status":"PASS","name":"x"}]}', encoding="utf-8")
    its = ps.collect_items("HSERP-X", [str(run)])
    assert its and its[0]["date"] == "2026.11.20" and "2026-11-20" in its[0]["note"]


# ---------------- luật không upload lại (PASS→PASS, FAIL→FAIL khi Evidence đã có)

def test_skip_upload_pass_pass_va_fail_fail():
    for st in ("PASS", "FAIL"):
        r = ["1", "TC_1", "QA", st, "", "", "x", "link cũ", "note", "2026.11.20", "UI"]
        p = ps.plan_case_writes(rows_with(r), [item(status=st, date="2026.11.30")], "T")
        assert p["skip_upload"] == ["TC_1"], st
        assert "E3" in cols(p)  # vẫn ghi ô Round mới


def test_khong_skip_upload_khi_doi_ket_qua_hoac_thieu_evidence():
    r = ["1", "TC_1", "QA", "FAIL", "", "", "x", "link cũ", "note", "2026.11.20", "UI"]
    assert ps.plan_case_writes(rows_with(r), [item(status="PASS")], "T")["skip_upload"] == []       # đổi kết quả -> upload
    r2 = ["1", "TC_1", "QA", "PASS", "", "", "", "", "", "", ""]
    assert ps.plan_case_writes(rows_with(r2), [item(status="PASS")], "T")["skip_upload"] == []      # chưa có Evidence -> upload
    r3 = ["1", "TC_1"] + [""] * 9
    assert ps.plan_case_writes(rows_with(r3), [item()], "T")["skip_upload"] == []                   # Round 1: upload


class FakeGoogle:
    def __init__(self):
        self.uploaded, self.written, self.rich = [], [], []
        self.cfg = {"sheet": "S", "folder": "F"}

        class _V:
            def __init__(s, outer):
                s.o = outer

            def batchUpdate(s, spreadsheetId, body):
                s.o.written += body["data"]

                class _E:
                    def execute(self_):
                        return {}
                return _E()
        class _S:
            def __init__(s, outer):
                s.o = outer

            def spreadsheets(s):
                class _E:
                    def __init__(self_, v=None):
                        self_.v = v

                    def execute(self_):
                        return self_.v or {}

                class _SS:
                    def values(_s):
                        return _V(s.o)

                    def get(_s, **k):
                        return _E({"sheets": [{"properties": {"sheetId": 5, "title": "T"}}]})

                    def batchUpdate(_s, spreadsheetId, body):
                        s.o.rich += body["requests"]
                        return _E()
                return _SS()
        self.sheets = _S(self)

    def upload_cases(self, screen, items, progress=None):
        self.uploaded += [i["tc"] for i in items]
        return {"links": {r: "https://d/" + os.path.basename(r) for i in items for r in i["files"]}, "sent": len(items), "skipped": 0, "folder_link": "https://d/F"}


def test_publish_end_to_end_voi_google_gia(tmp_path, monkeypatch):
    run = tmp_path / "screens" / "HSERP-9" / "evidence" / "runs" / "2026-11-30_1000_auto"
    for sub in ("data", "video", "screenshots/TC_1", "screenshots/TC_2"):
        (run / sub).mkdir(parents=True)
    (run / "video" / "TC_1.webm").write_bytes(b"v")
    (run / "video" / "TC_2.webm").write_bytes(b"v")
    (run / "screenshots/TC_1/TC_1_01_a.png").write_bytes(b"i")
    (run / "data" / "results.json").write_text(
        '{"run_at":"2026-11-30T10:00:00+09:00","me":{"name":"hien","role":"USER"},"results":['
        '{"tc":"TC_1","status":"PASS","name":"a","evidence":["video/TC_1.webm","screenshots/TC_1/TC_1_01_a.png"]},'
        '{"tc":"TC_2","status":"PASS","name":"b","evidence":["video/TC_2.webm"]}]}', encoding="utf-8")
    rows = [["x"], HEAD,
            ["1", "TC_1", "", "PASS", "", "", "", "link cũ", "", "2026.11.20", ""],   # Round 1 PASS + Evidence -> PASS→PASS: không upload
            ["2", "TC_2"] + [""] * 9]                                                 # chưa có gì -> upload
    monkeypatch.setattr(ps.pub, "load_cfg", lambda: {"sheet": "S", "folder": "F", "oauth": ("a", "b")})
    monkeypatch.setattr(ps.pub, "config_problem", lambda cfg: "")
    monkeypatch.setattr(ps, "read_tab", lambda g, tab: rows)
    g = FakeGoogle()
    r = ps.publish("HSERP-9", "T", "Màn 9", [str(run)], apply=True, g=g)
    assert r["ok"] and r["skip_upload"] == ["TC_1"] and r["to_upload"] == ["TC_2"] and g.uploaded == ["TC_2"]
    got = sorted(w["range"].split("!")[1] for w in g.written)
    assert "E3" in got and "D4" in got   # TC_1: chỉ Round 2 · TC_2: Round 1 + Evidence
    assert len(g.rich) == 1 and g.rich[0]["updateCells"]["start"]["rowIndex"] == 3   # Evidence TC_2 là link thật (updateCells)
    assert "H4" not in got   # Evidence đi đường updateCells, không qua values.batchUpdate
    assert not any(c in ("H3",) for c in got)           # Evidence cũ của TC_1 giữ nguyên
    r2 = ps.publish("HSERP-9", "T", "Màn 9", [str(run)], apply=False, g=g)
    assert r2["ok"] and r2["files_n"] == 1


def test_exclude_bo_ca_da_skip_khoi_publish(tmp_path):
    run = tmp_path / "evidence" / "runs" / "2026-11-30_0900_auto"
    (run / "data").mkdir(parents=True)
    (run / "data" / "results.json").write_text('{"run_at":"2026-11-30","results":[{"tc":"TC_1","status":"PASS"},{"tc":"TC_2","status":"BLOCKED","note":"x"}]}', encoding="utf-8")
    assert [i["tc"] for i in ps.collect_items("HSERP-X", [str(run)])] == ["TC_1", "TC_2"]
    assert [i["tc"] for i in ps.collect_items("HSERP-X", [str(run)], exclude={"2"})] == ["TC_1"]


def test_evidence_runs_link_tung_dong():
    files = ["video/TC_1.webm", "screenshots/TC_1/a.png"]
    links = {"video/TC_1.webm": "https://d/v", "screenshots/TC_1/a.png": "https://d/a"}
    text = ps.evidence_text(files, links, "runs/R1", preview=False)
    runs = ps.evidence_runs(files, links, "runs/R1")
    assert [text[s:s + n] for s, n, _ in runs] == text.split("\n")
    assert [u for _, _, u in runs] == ["https://d/v", "https://d/a"]


def test_write_cells_dung_updatecells_cho_evidence():
    class Rq:
        def __init__(s, v=None): s.v = v
        def execute(s): return s.v
    calls = {}
    class Sp:
        def get(s, **k): return Rq({"sheets": [{"properties": {"sheetId": 7, "title": "T"}}]})
        def batchUpdate(s, **k): calls["rich"] = k["body"]; return Rq()
        def values(s): return s
    class Vals:
        def batchUpdate(s, **k): calls["plain"] = k["body"]; return Rq()
    sp = Sp(); sp.values = lambda: Vals()
    g = type("G", (), {"sheets": type("S", (), {"spreadsheets": lambda self: sp})()})()
    ps.write_cells(g, "SID", "T", [
        {"range": "'T'!A1", "values": [["x"]]},
        {"range": "'T'!H3", "values": [["n: https://d/v"]], "runs": [(0, 14, "https://d/v")], "row": 2, "col": 7}])
    assert calls["plain"]["data"] == [{"range": "'T'!A1", "values": [["x"]]}]
    u = calls["rich"]["requests"][0]["updateCells"]
    assert u["start"] == {"sheetId": 7, "rowIndex": 2, "columnIndex": 7}
    assert u["rows"][0]["values"][0]["textFormatRuns"] == [{"startIndex": 0, "format": {"link": {"uri": "https://d/v"}}}]


# ---- mỗi ca chỉ MỘT loại bằng chứng (ảnh HOẶC video) ----
def _mk(tmp_path, names):
    for n in names:
        f = tmp_path / n
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    return str(tmp_path)


def test_case_files_never_both(tmp_path):
    rd = _mk(tmp_path, ["video/TC_1.webm", "screenshots/TC_1/TC_1_01_a.png", "screenshots/TC_1/TC_1_02_b.png"])
    lst = ["video/TC_1.webm", "screenshots/TC_1/TC_1_01_a.png", "screenshots/TC_1/TC_1_02_b.png"]
    out = ps.case_files(rd, "TC_1", lst, "PASS")
    assert out == ["video/TC_1.webm"]


def test_case_files_blocked_and_marked_prefer_image(tmp_path):
    rd = _mk(tmp_path, ["video/TC_1.webm", "screenshots/TC_1/TC_1_01_a.png", "screenshots/TC_1/TC_1_02_LOI_x.png"])
    out = ps.case_files(rd, "TC_1", [], "FAIL")
    assert out == ["screenshots/TC_1/TC_1_02_LOI_x.png"]
    assert ps.case_files(rd, "TC_1", [], "BLOCKED") == ["screenshots/TC_1/TC_1_02_LOI_x.png"]


def test_finalize_files_one_kind(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "common"))
    import evidence as ev
    files = ["screenshots/TC_1/TC_1_01_a.png", "screenshots/TC_1/TC_1_02_LOI_x.png", "video/TC_1.webm"]
    rd = _mk(tmp_path, files)
    assert ev.finalize_files(rd, files, [files[1]], "FAIL", "auto", 1) == [files[1]]          # tĩnh -> ảnh khoanh đỏ
    assert not (tmp_path / "video" / "TC_1.webm").exists()
    rd = _mk(tmp_path, files)
    assert ev.finalize_files(rd, files, [], "PASS", "auto", 5) == ["video/TC_1.webm"]          # động -> video
    assert not (tmp_path / "screenshots" / "TC_1" / "TC_1_01_a.png").exists()
