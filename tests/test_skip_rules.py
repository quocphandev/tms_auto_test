import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("batch", "common"):
    sys.path.insert(0, os.path.join(ROOT, d))
import plan, run_batch, slack_conflicts as sc, skip_audit


def test_regen_option():
    assert plan._regen("sinh lại | ca=001") and plan._regen("regen") and not plan._regen("lặp")


def test_unrepairable_depends_on_create_data():
    assert "Thiếu dữ liệu test" not in run_batch.unrepairable({"create_data": {"enabled": True}})
    assert "Thiếu dữ liệu test" in run_batch.unrepairable({"create_data": {"enabled": False}})


def test_diagnose_nhan_ma_chuan():
    assert "Dựng dữ liệu" in sc.diagnose("NEED_DATA_FAILED: dựng 'm' lỗi")[0]
    assert "tài khoản" in sc.diagnose("NEED_ACCOUNT: x")[0]


def test_skip_audit_classify():
    assert skip_audit.classify("SPEC_PENDING: chờ PM") == "SPEC_PENDING"
    assert skip_audit.classify("ca ghi dữ liệu — chạy lại với --allow-create") == "NEED_WRITE_FLAG"
    assert skip_audit.classify("cần 2 tài khoản") == "NEED_ACCOUNT"


def test_acquire_lock_theo_pid(tmp_path, monkeypatch):
    lock = tmp_path / ".lock"
    monkeypatch.setattr(run_batch, "LOCK", str(lock))
    assert run_batch.acquire_lock() and lock.exists()          # chưa có khoá -> lấy được
    assert not run_batch.acquire_lock()                        # PID của chính mình còn sống -> không chạy chồng
    lock.write_text("999999 2026-12-04T00:00:00")              # PID đã chết -> lấy lại ngay dù khoá mới
    monkeypatch.setattr(run_batch, "_pid_alive", lambda pid: False)
    assert run_batch.acquire_lock()
    run_batch.release_lock()
    lock.write_text("abc")                                     # không đọc được PID, khoá mới -> coi là đang chạy
    assert not run_batch.acquire_lock()
