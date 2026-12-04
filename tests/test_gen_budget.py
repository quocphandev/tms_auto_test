import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("batch", "common"):
    sys.path.insert(0, os.path.join(ROOT, d))
import script_gen as sg


def _setup(tmp_path, monkeypatch, ids, done):
    ev = tmp_path / "screens" / "HSERP-9" / "evidence"
    (ev / "gen").mkdir(parents=True)
    (ev / "testcases.json").write_text(json.dumps({"cases": [{"id": f"TC_X_{i}"} for i in ids]}), encoding="utf-8")
    (ev / "gen" / "cases.json").write_text(json.dumps({"cases": done}), encoding="utf-8")
    monkeypatch.setattr(sg, "ROOT", str(tmp_path))


def test_missing_va_not_generated(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, ["001", "002", "003"], {"TC_X_001": {"status": "auto"}})
    assert sg.missing("HSERP-9") == ["002", "003"]
    sg.mark_not_generated("HSERP-9", ["002", "003"], "het ngan sach")
    d = json.load(open(sg.paths("HSERP-9")["cases"], encoding="utf-8"))["cases"]
    assert d["TC_X_002"]["reason"].startswith("NOT_GENERATED") and d["TC_X_002"]["status"] == "skip"
    assert sg.missing("HSERP-9") == ["002", "003"]  # NOT_GENERATED vẫn tính là chưa xử lý -> lượt sau sinh tiếp
    assert "TC_X_002" in sg.skipped_reasons("HSERP-9")


def test_turns_scale_with_cases(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [f"{i:03}" for i in range(61)], {})
    gc = {"max_turns": 120, "turns_per_case": 4, "max_turns_cap": 400}
    assert sg._turns("HSERP-9", gc) == 244
    assert sg._turns("HSERP-9", {**gc, "turns_per_case": 0}) == 120
    assert sg._turns("HSERP-9", {**gc, "max_turns_cap": 150}) == 150


def test_batch_note(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [f"{i:03}" for i in range(61)], {})
    assert "tối đa 20 ca" in sg.batch_note("HSERP-9", {"batch_cases": 20})
    assert sg.batch_note("HSERP-9", {"batch_cases": 100}).startswith("Làm hết")
