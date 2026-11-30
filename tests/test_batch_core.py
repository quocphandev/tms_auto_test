"""Test các hàm thuần của batch (không gọi mạng, Slack, Google, Claude, trình duyệt).

Chạy từ thư mục gốc dự án:   python -m pytest tests -q
Mục tiêu: chặn lại các lỗi đã gặp ngày 2026-11-29 (thư mục lượt chạy sai với cấu trúc cũ auto_*, ghi Sheet ghi đè/0 ca,
báo cáo rỗng, upload nhầm file).
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "batch"))

import plan as planmod  # noqa: E402
import publish_evidence as pub  # noqa: E402
import report_gen  # noqa: E402
import run_batch  # noqa: E402


# ------------------------------------------------------------ thư mục lượt chạy (lỗi số 1 của 29/11)
def test_run_dir_new_structure():
    f = os.path.join("screens", "HSERP-1128", "evidence", "runs", "x_auto", "data", "results.json")
    assert run_batch.run_dir_from_file(f) == os.path.join("screens", "HSERP-1128", "evidence", "runs", "x_auto")


def test_run_dir_legacy_structure():
    f = os.path.join("screens", "HSERP-1133", "evidence", "auto_20261129_1240", "results.json")
    assert run_batch.run_dir_from_file(f) == os.path.join("screens", "HSERP-1133", "evidence", "auto_20261129_1240")


def test_run_dir_empty():
    assert run_batch.run_dir_from_file("") == ""


# ------------------------------------------------------------ ghép kết quả cho báo cáo
def _write(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f)


RESULTS = {"results": [{"tc": "TC_X_001", "status": "PASS"}, {"tc": "TC_X_002", "status": "BLOCKED"}]}


@pytest.mark.parametrize("rel", [os.path.join("data", "results.json"), "results.json"])
def test_merge_runs_reads_both_structures(tmp_path, rel):
    root = tmp_path / "screens" / "HSERP-9000" / "evidence" / "auto_1"
    _write(str(root / rel), RESULTS)
    path, items = report_gen.merge_runs([str(root)], "HSERP-9000", "tab")
    assert len(items) == 2 and os.path.exists(path)


def test_merge_runs_later_run_overrides(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _write(str(a / "results.json"), {"results": [{"tc": "TC_X_001", "status": "BLOCKED"}]})
    _write(str(b / "results.json"), {"results": [{"tc": "TC_X_001", "status": "PASS"}]})
    _, items = report_gen.merge_runs([str(a), str(b)], "HSERP-9000", "tab")
    assert [i["status"] for i in items] == ["PASS"]


# ------------------------------------------------------------ dữ liệu ghi vào Sheet
def test_build_updates_columns_per_status():
    cases = {"TC_1": {"status": "PASS", "name": "n1", "note": ""}, "TC_2": {"status": "FAIL", "name": "n2", "note": "lệch"},
             "TC_3": {"status": "BLOCKED", "name": "n3", "note": "thiếu dữ liệu"}, "TC_4": {"status": "SKIP", "name": "n4", "note": ""}}
    u = {x["tc"]: x for x in pub.build_updates(cases, "LINK")}
    assert u["TC_1"]["round"] == "PASS" and u["TC_1"]["result"] == "" and u["TC_1"]["evidence"] == "LINK" and u["TC_1"]["date"]
    assert u["TC_2"]["round"] == "FAIL" and u["TC_2"]["result"].startswith("[QA-AI") and "lệch" in u["TC_2"]["result"]
    assert u["TC_3"]["round"] == "" and "BLOCKED" in u["TC_3"]["result"] and u["TC_3"]["evidence"] == "LINK"
    assert u["TC_4"] == {"tc": "TC_4", "status": "SKIP", "round": "", "result": "", "evidence": "", "date": ""}


def test_build_updates_result_is_capped():
    u = pub.build_updates({"TC_1": {"status": "FAIL", "name": "x", "note": "a" * 1000}}, "L")[0]
    assert len(u["result"]) <= 300


HEADER = ["No", "Category", "Test case ID", "Test Scenario", "Step", "Expected Result", "Role", "Round 1", "Round 2",
          "Actual Result", "Evidence", "Note", "Executed date", "TYPE"]


def _sheet(extra_header=None, rows=None):
    head = HEADER + (extra_header or [])
    body = rows if rows is not None else [["1", "", "TC_1"], ["2", "", "TC_2"], ["3", "", "TC_3"]]
    return [["title"], [], head] + body


def _updates():
    cases = {"TC_1": {"status": "PASS", "name": "", "note": ""}, "TC_2": {"status": "FAIL", "name": "", "note": "x"},
             "TC_3": {"status": "SKIP", "name": "", "note": ""}}
    return pub.build_updates(cases, "LINK")


def test_sheet_never_overwrites_existing_cells():
    rows = [["1", "", "TC_1", "", "", "", "", "", "", "đã có chữ", "", "", "", ""], ["2", "", "TC_2"], ["3", "", "TC_3"]]
    plan = pub.plan_sheet_writes(_sheet(rows=rows), _updates(), "tab")
    ranges = [w["range"] for w in plan["writes"]]
    assert "'tab'!J4" not in ranges  # ô Actual Result (J) dòng TC_1 đã có chữ: không bao giờ bị ghi
    assert "'tab'!K4" in ranges  # ô Evidence (K) của TC_1 còn trống thì được ghi


def test_sheet_existing_text_counts_as_kept():
    rows = [["1", "", "TC_2", "", "", "", "", "", "", "chữ cũ"]]
    plan = pub.plan_sheet_writes(_sheet(rows=rows), _updates(), "tab")
    assert plan["kept"] == 1
    assert not any(w["range"] == "'tab'!J4" for w in plan["writes"])


def test_sheet_no_round_column_skips_round_only():
    plan = pub.plan_sheet_writes(_sheet(), _updates(), "tab", "Round 3")
    assert plan["no_round"] is True and plan["writes"]


def test_sheet_with_round_column_writes_round():
    plan = pub.plan_sheet_writes(_sheet(["Round 3"]), _updates(), "tab", "Round 3")
    assert plan["no_round"] is False
    col = pub.col_letter(len(HEADER))  # cột Round 3 là cột ngay sau TYPE
    assert any(w["range"] == f"'tab'!{col}4" and w["values"] == [["PASS"]] for w in plan["writes"])


def test_sheet_missing_case_is_reported_not_written():
    plan = pub.plan_sheet_writes(_sheet(rows=[["1", "", "TC_1"]]), _updates(), "tab")
    assert "TC_2" in plan["missing"]


def test_sheet_skip_status_writes_nothing():
    plan = pub.plan_sheet_writes(_sheet(rows=[["3", "", "TC_3"]]), _updates(), "tab")
    assert plan["writes"] == []


def test_sheet_error_without_header_or_columns():
    assert pub.plan_sheet_writes([["a"], ["b"]], _updates(), "tab")["error"]
    rows = [["Test case ID", "Round 1"], ["TC_1", ""]]
    assert "thiếu cột" in pub.plan_sheet_writes(rows, _updates(), "tab")["error"]


def test_col_letter():
    assert [pub.col_letter(i) for i in (0, 25, 26, 51, 52)] == ["A", "Z", "AA", "AZ", "BA"]


# ------------------------------------------------------------ chỉ upload ảnh/video
def test_collect_files_only_images_and_videos(tmp_path):
    run = tmp_path / "auto_1"
    for name in ("a.png", "b.JPG", "video/full_run.webm", "results.json", "trace/trace.zip", "report/report.html", "data/progress.json", ".keep"):
        p = run / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    got = sorted(rel for _ap, rel, _sz, _r in pub.collect_files([str(run)]))
    assert got == ["a.png", "b.JPG", "video/full_run.webm"]


# ------------------------------------------------------------ y/n trên Slack
@pytest.mark.parametrize("text,want", [("y", "yes"), (" Y ", "yes"), ("n", "no"), ("N\n", "no"),
                                       ("yes", None), ("ok", None), ("y, làm đi", None), ("", None), (None, None)])
def test_parse_yes_no_matches_whole_message_only(text, want):
    assert pub.parse_yes_no(text) == want


def test_publish_ids_from_links():
    assert pub.parse_id("https://docs.google.com/spreadsheets/d/ABC_def-123/edit?gid=1", "sheet") == "ABC_def-123"
    assert pub.parse_id("https://drive.google.com/drive/folders/XYZ789?usp=sharing", "folder") == "XYZ789"
    assert pub.parse_id("", "sheet") == ""


# ------------------------------------------------------------ file kế hoạch
def test_plan_txt_parsing(tmp_path):
    f = tmp_path / "plan.txt"
    f.write_text("# chú thích\nHSERP- 1133 (016)\n! HSERP- 1128 (011) | ca=001,006 | lặp\n#HSERP- 1120\n\nHSERP- 1137 (020)  # [batch] XONG\n",
                 encoding="utf-8")
    rows, err = planmod.read_plan_txt(str(f))
    assert err is None
    assert [r["ticket"] for r in rows] == ["HSERP-1133", "HSERP-1128", "HSERP-1137"]
    r1128 = rows[1]
    assert r1128["rerun"] is True and r1128["repeat"] and r1128["cases"] == ["001", "006"]


def test_plan_txt_dedupes_and_missing_file(tmp_path):
    f = tmp_path / "plan.txt"
    f.write_text("HSERP- 1133 (016)\nHSERP- 1133 (016)\n", encoding="utf-8")
    rows, _ = planmod.read_plan_txt(str(f))
    assert len(rows) == 1
    rows, err = planmod.read_plan_txt(str(tmp_path / "nope.txt"))
    assert rows == [] and err


@pytest.mark.parametrize("tab,ticket", [("HSERP- 1128 (011)", "HSERP-1128"), ("HSERP- 1138", "HSERP-1138"),
                                        ("HSERP-1121 ~ 1124", "HSERP-1121")])
def test_ticket_of(tab, ticket):
    assert planmod.ticket_of(tab) == ticket


def test_known_limitation_two_tabs_same_ticket():
    """Ghi lại giới hạn đã biết: hai tab cùng số ticket cho cùng mã ticket (tiến độ bị lẫn)."""
    assert planmod.ticket_of("HSERP- 1137 (020)") == planmod.ticket_of("HSERP- 1137 (022)")
