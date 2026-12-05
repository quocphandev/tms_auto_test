import json, os, sys
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("batch", "common"):
    sys.path.insert(0, os.path.join(ROOT, d))
import run_batch, script_gen, skip_audit


class NT:
    def __init__(self): self.issues = []
    def stage(self, *a, **k): pass
    def issue(self, m): self.issues.append(m)


def test_classify_feature_missing_va_publish_khong_ghi_role():
    assert skip_audit.classify("FEATURE_MISSING: chua co tren web") == "FEATURE_MISSING"
    import publish_sheet as ps
    assert "Role" not in open(ps.__file__, encoding="utf-8").read().split("cells += [")[1].split("]")[0]


def test_latest_results_uu_tien_merged(tmp_path):
    ev = tmp_path / "HSERP-9" / "evidence" / "runs"
    (ev / "a" / "data").mkdir(parents=True); (ev / "a" / "data" / "results.json").write_text("{}")
    (ev / "a" / "report").mkdir(); m = ev / "a" / "report" / "merged_results.json"; m.write_text("{}")
    assert skip_audit.latest_results(str(tmp_path), "HSERP-9") == str(m)


def _setup(monkeypatch, tmp_path, rerun_status):
    monkeypatch.setattr(run_batch, "HERE", str(tmp_path))
    monkeypatch.setattr(run_batch, "read_case_info", lambda p: {"025": {"tc": "TC_1", "note": "NEED_DATA_FAILED: popup rong"},
                                                                 "005": {"tc": "TC_2", "note": "SPEC_PENDING: cho PM"}})
    calls = {"rem": 0, "run": []}
    def fake_rem(ticket, tab, gc, session, skipped, deadline=None):
        calls["rem"] += 1; calls["skipped"] = dict(skipped)
        return {"ok": True, "session": "s", "usage": None, "turns": 1}
    monkeypatch.setattr(script_gen, "remediate", fake_rem)
    def fake_run(job, cfg, outdir, dl, extra=None, tag=""):
        calls["run"].append(list(extra)); return {"status": "DONE", "cases": {"025": rerun_status}, "counts": {}, "results_file": ""}
    monkeypatch.setattr(run_batch, "run_job", fake_run)
    monkeypatch.setattr(run_batch, "_gen_tokens", lambda *a, **k: "")
    return calls


def test_remediate_chi_dieu_tra_ca_khong_phai_spec_pending(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path, "PASS")
    st = {"cases": {"025": "SKIPPED", "005": "SKIPPED", "001": "PASS"}}
    cfg = {"gen": {"enabled": True, "skip_remediation": {"max_passes": 2}}}
    run_batch.remediate_skips(cfg, NT(), "HSERP-9", "tab", st, {"status": "DONE", "results_file": "x"}, {"script": "s.py", "name": "HSERP-9"}, str(tmp_path), None)
    assert calls["rem"] == 1 and list(calls["skipped"]) == ["TC_1"]       # SPEC_PENDING (Q&A) giữ nguyên
    assert calls["run"] == [["--cases", "025"]]
    assert st["cases"]["025"] == "PASS" and st["cases"]["005"] == "SKIPPED"


def test_remediate_toi_da_max_passes_roi_bao_issue(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path, "SKIPPED")
    st = {"cases": {"025": "SKIPPED"}}
    nt = NT()
    cfg = {"gen": {"enabled": True, "skip_remediation": {"max_passes": 2}}}
    run_batch.remediate_skips(cfg, nt, "HSERP-9", "tab", st, {"status": "DONE", "results_file": "x"}, {"script": "s.py", "name": "HSERP-9"}, str(tmp_path), None)
    assert calls["rem"] == 2 and st["gen"]["skip_n"]["025"] == 2 and nt.issues
    assert "đã điều tra 1 lần" in calls["skipped"]["TC_1"]  # vòng 2 nhắc thử cách khác


def test_remediate_tat_bang_config(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path, "PASS")
    st = {"cases": {"025": "SKIPPED"}}
    cfg = {"gen": {"enabled": True, "skip_remediation": {"enabled": False}}}
    run_batch.remediate_skips(cfg, NT(), "HSERP-9", "tab", st, {"status": "DONE", "results_file": "x"}, {"script": "s.py", "name": "HSERP-9"}, str(tmp_path), None)
    assert calls["rem"] == 0
