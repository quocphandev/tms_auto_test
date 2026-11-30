"""HSERP-1140 — IWS-TMS-023 설정 (공개 범위 기본값 / 업무 유형 관리) — script test tự động (CHỈ ĐỌC).

Nguồn: Google Sheet tab `HSERP- 1140 (023)` (TC_WST_001 … 011), snapshot ở evidence/testcases.json.
Khung sao chép từ test_hserp1128.py. Route đã dò: /settings/visibility, /settings/task-type.

PHẠM VI
- Tự động (chỉ đọc; màn 업무 기준 chỉ Admin/SysAdmin thấy => mặc định --account HOANGNHAT = 시스템관리자):
    002 (UI phạm vi công khai), 003 (giá trị mặc định), 008 (UI loại công việc),
    009 (nút Thêm/Sửa/Xóa disabled — chỉ đọc thuộc tính disabled, KHÔNG click),
    010 (dropdown loại ở form đăng ký — chỉ mở, không lưu).
- Làm tay (SKIP + lý do): 001 (cần 3 vai trò), 004-007, 011 (đổi cài đặt chung / tạo task / tra log).
- Tiêu chí chưa rõ (nhãn 3 lựa chọn Sheet ≠ màn thật, Sheet ghi 'confirm') => ghi `기준 확인` trong note, không FAIL.
- Lỗi selector / thiếu dữ liệu => BLOCKED.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1140/test_hserp1140.py --cases 002,003 --headless
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from playwright.sync_api import Page, sync_playwright

import sys as _sys, os as _os; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))), "common"))  # thư mục common/
from tms_auth import auto_login, load_env_creds, resolve_creds  # noqa: F401
from evidence import PerCase  # noqa: E402  (bằng chứng theo ca: video + ảnh theo Test case ID)

try:  # URL web TMS lấy từ .env (TMS_BASE_URL) qua common/tms_config.py; thiếu thì dùng giá trị mặc định
    import os as _o, sys as _s
    _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))), "common"))
    from tms_config import load as _load_cfg
    BASE = _load_cfg()["base_url"]
except Exception:  # noqa: BLE001
    BASE = "https://d36zje9iki0bfb.cloudfront.net"
KST = timezone(timedelta(hours=9))
TOKEN_KEY = "tmsiws.at"
VIS_PATH = "/settings/visibility"
TYPE_PATH = "/settings/task-type"
PREFIX = "TC_WST_"

MANUAL_CASES = {
    "001": ("Quyền truy cập menu cài đặt", "cần 3 vai trò (user/admin/sysadmin); Admin có được xem không còn 기준 확인"),
    "004": ("Lưu / Hủy", "ghi cài đặt chung (ảnh hưởng toàn hệ thống)"),
    "005": ("Áp dụng cho công việc mới", "ghi cài đặt + tạo task"),
    "006": ("Không đổi công việc đã tạo", "ghi cài đặt chung"),
    "007": ("Phạm vi riêng từng task ưu tiên", "tạo task [QA-AI] + đổi cài đặt"),
    "011": ("Log thay đổi cài đặt chung", "ghi cài đặt + tra log HSERP-1142"),
}

sys.stdout.reconfigure(encoding="utf-8")

_results: list[dict] = []
_T0 = 0.0
_cur_start = 0.0
_ctx: dict = {}
_pc = None            # PerCase (common/evidence.py): bằng chứng theo ca khi --evidence per-case
SSDIR = ""


# ---------------------------------------------------------------- helpers

def now_kst() -> datetime:
    return datetime.now(KST)


def _dump_progress():
    try:
        if SSDIR:
            with open(os.path.join(SSDIR, "data", "progress.json"), "w", encoding="utf-8") as f:
                json.dump({"updated": now_kst().isoformat(timespec="seconds"),
                           "results": [{"tc": r["tc"], "status": r["status"]} for r in _results]}, f, ensure_ascii=False)
    except OSError:
        pass


def record(tc: str, name: str, status: str, **details):
    mark = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}.get(status, "?")
    print(f"  {mark} {PREFIX}{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"{PREFIX}{tc}", "name": name, "status": status, **details,
                     "video_start_s": _cur_start, "video_end_s": round(time.time() - _T0, 1)})
    _dump_progress()


def ss(page: Page, name: str):
    if _pc is not None and _pc.shot(name):  # --evidence per-case: ảnh nằm trong screenshots/<TC>/
        return
    try:
        page.screenshot(path=f"{SSDIR}/screenshots/{name}.png", full_page=True)
        print(f"    [ss] {name}.png")
    except Exception as e:
        print(f"    [ss-err] {name}: {e}")


def api(page: Page, method: str, path: str, body=None) -> dict:
    return page.evaluate(
        """async ([method, path, body, key]) => {
            let tok = sessionStorage.getItem(key) || '';
            try { const j = JSON.parse(tok); tok = j.accessToken || j.token || j.value || tok; } catch (e) {}
            const opt = { method, headers: { 'Authorization': 'Bearer ' + tok } };
            if (body !== null) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
            const r = await fetch(path, opt);
            let data = null; const txt = await r.text();
            try { data = JSON.parse(txt); } catch (e) { data = txt; }
            return { status: r.status, data };
        }""",
        [method, path, body, TOKEN_KEY],
    )


def settle(page: Page, ms: int = 1500):
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(ms)


def wait_for_login(page: Page, timeout_s: int, creds: tuple[str, str] | None = None) -> dict | None:
    page.goto(BASE + "/my-task", wait_until="domcontentloaded")
    if creds:
        print("\n>>> Đang tự điền form đăng nhập bằng tài khoản trong .env (không in mật khẩu).")
        auto_login(page, creds)
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            has = page.evaluate(f"() => !!sessionStorage.getItem('{TOKEN_KEY}')")
        except Exception:
            has = False
        if has:
            r = api(page, "GET", "/api/auth/login", None)
            if r["status"] == 200:
                d = r["data"]
                d = d.get("data") if isinstance(d, dict) and "data" in d else d
                return d if isinstance(d, dict) else {"raw": d}
        page.wait_for_timeout(2000)
    ss(page, "00_login_timeout")
    return None


def open_route(page: Page, route: str, marker: str) -> bool:
    """Mở thẳng route (đã dò). True nếu thấy marker; tài khoản thiếu quyền bị chuyển về /settings/account."""
    try:
        page.goto(BASE + route, wait_until="domcontentloaded")
        settle(page)
        return marker in page.inner_text("body") and route in page.url
    except Exception:
        return False


def body_text(page: Page) -> str:
    return page.inner_text("body")


def _unwrap(d):
    return d.get("data") if isinstance(d, dict) and "data" in d else d


# ---------------------------------------------------------------- cases

def c002(page: Page, ctx: dict):
    if not open_route(page, VIS_PATH, "공개 범위 기본값"):
        return record("002", "UI phạm vi công khai", "BLOCKED",
                      reason="không mở được /settings/visibility (thiếu quyền? dùng --account HOANGNHAT)", url=page.url.replace(BASE, ""))
    t = body_text(page)
    ss(page, "C002_01_visibility")
    sections = [s for s in ("내 업무 공개 범위", "협업 업무 공개 범위") if s not in t]
    labels = ["전체 공개", "소속 조직 공개", "참여자만 공개"]
    counts = {l: t.count(l) for l in labels}
    missing_opt = [l for l, n in counts.items() if n < 2]
    notice = "설정 저장 후 생성되는 신규 업무부터 적용" in t
    btns = {b: page.get_by_role("button", name=re.compile(rf"^\s*{b}\s*$")).count() for b in ("취소", "저장")}
    radios = page.locator('input[type="radio"]').count()
    ok = not sections and not missing_opt and notice and all(btns.values()) and radios == 6
    record("002", "2 khu vực × 3 lựa chọn + mô tả, dòng hướng dẫn, nút 취소/저장", "PASS" if ok else "FAIL",
           missing_sections=sections, option_counts=counts, apply_notice=notice, buttons=btns, radios=radios,
           note="기준 확인: màn thật là 전체 공개 / 소속 조직 공개 / 참여자만 공개; Sheet ghi 지정 대상 공개 / 업무 생성자만 보기 "
                "(Sheet note đã nêu cần confirm map). Đối chiếu Figma xem ảnh C002_01")


def c003(page: Page, ctx: dict):
    if not open_route(page, VIS_PATH, "공개 범위 기본값"):
        return record("003", "Giá trị mặc định", "BLOCKED", reason="không mở được /settings/visibility", url=page.url.replace(BASE, ""))
    radios = page.locator('input[type="radio"]')
    n = radios.count()
    if n != 6:
        return record("003", "Giá trị mặc định", "BLOCKED", reason=f"kỳ vọng 6 radio, thấy {n}")
    states = [radios.nth(i).is_checked() for i in range(n)]
    my_ok = states[:3] == [True, False, False]
    coop_ok = states[3:] == [True, False, False]
    save_dis = page.get_by_role("button", name=re.compile(r"^\s*저장\s*$")).first.is_disabled()
    cancel_dis = page.get_by_role("button", name=re.compile(r"^\s*취소\s*$")).first.is_disabled()
    ss(page, "C003_01_defaults")
    if not (my_ok and coop_ok):
        return record("003", "Giá trị mặc định ban đầu", "BLOCKED",
                      reason="radio không phải 전체 공개 cả hai — có thể đã có người lưu trước (không chứng minh được 'chưa từng lưu')",
                      radios=states, note="기준 확인: cần xác nhận trạng thái ban đầu")
    record("003", "Cả 2 loại chọn 전체 공개; 저장 disabled khi chưa đổi", "PASS" if save_dis else "FAIL",
           radios=states, save_disabled=save_dis, cancel_disabled=cancel_dis,
           note="Chỉ xác nhận trạng thái hiện tại; không chứng minh được 'chưa từng lưu'")


def c008(page: Page, ctx: dict):
    if not open_route(page, TYPE_PATH, "업무 유형 관리"):
        return record("008", "UI loại công việc", "BLOCKED", reason="không mở được /settings/task-type", url=page.url.replace(BASE, ""))
    t = body_text(page)
    ss(page, "C008_01_task_types")
    api_r = api(page, "GET", "/api/admin/task-types", None)
    d = _unwrap(api_r["data"])
    n_api = len(d) if isinstance(d, list) else None
    miss = [s for s in ("내 업무", "협업 업무", "개인이 직접 생성하고 관리하는 업무",
                        "다른 사용자 또는 조직과 협업 요청을 통해 수행하는 업무") if s not in t]
    using = t.count("사용중")
    notice = "시스템 기본 업무 유형인 '내 업무', '협업 업무'만 사용할 수 있습니다" in t
    summary = "전체 업무 유형 2개" in t
    ok = not miss and using == 2 and notice and summary and n_api in (None, 2)
    record("008", "2 loại 내 업무/협업 업무, mô tả, cả 2 사용중, có thông báo", "PASS" if ok else "FAIL",
           missing=miss, using_count=using, notice=notice, summary_2=summary, api_status=api_r["status"], api_count=n_api,
           note="Đối chiếu Figma chưa tự động — xem ảnh C008_01")


def c009(page: Page, ctx: dict):
    if not open_route(page, TYPE_PATH, "업무 유형 관리"):
        return record("009", "Nút Thêm/Sửa/Xóa", "BLOCKED", reason="không mở được /settings/task-type", url=page.url.replace(BASE, ""))
    out = {}
    for name in ("업무 유형 추가", "수정", "삭제"):
        loc = page.get_by_role("button", name=re.compile(rf"^\s*{name}\s*$"))
        out[name] = [loc.nth(i).is_disabled() for i in range(loc.count())]
    toggles = page.locator('input[type="checkbox"], [role="switch"]').count()
    ss(page, "C009_01_buttons_disabled")
    if sum(len(v) for v in out.values()) == 0:
        return record("009", "Nút Thêm/Sửa/Xóa", "BLOCKED", reason="không tìm thấy nút nào theo nhãn")
    all_dis = all(all(v) for v in out.values())
    record("009", "Nút 추가/수정/삭제 đều disabled (đọc thuộc tính, không click)", "PASS" if all_dis else "FAIL",
           disabled_by_button=out, switch_or_checkbox=toggles,
           note="Không click để tránh đổi dữ liệu; 사용상태 là chữ '사용중' cố định (không có toggle)")


def c010(page: Page, ctx: dict):
    opts = []
    try:
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 1200)
        page.get_by_role("button", name=re.compile(r"업무\s*등록")).first.click()
        page.wait_for_timeout(1200)
        page.evaluate("() => document.querySelectorAll('body *').forEach(e => e.setAttribute('data-qa-pre', '1'))")
        page.get_by_role("button", name=re.compile(r"^\s*(내 업무|협업 업무)\s*$")).last.click()
        page.wait_for_timeout(600)
        opts = page.evaluate("""() => [...document.querySelectorAll('body *:not([data-qa-pre])')]
            .filter(e => e.children.length === 0).map(e => (e.innerText || '').trim()).filter(Boolean)""")
        ss(page, "C010_01_form_type_dropdown")
    except Exception as e:
        return record("010", "Dropdown loại ở form đăng ký", "BLOCKED", reason=f"không mở được form/dropdown: {str(e)[:120]}")
    finally:
        try:
            page.keyboard.press("Escape")
            page.keyboard.press("Escape")
        except Exception:
            pass
    if not opts:
        return record("010", "Dropdown loại ở form đăng ký", "BLOCKED", reason="không thấy mục dropdown mới xuất hiện")
    uniq = sorted(set(opts))
    ok = set(uniq) == {"내 업무", "협업 업무"}
    record("010", "Dropdown loại ở form chỉ có 내 업무 / 협업 업무", "PASS" if ok else "FAIL", options=uniq,
           note="Chỉ mở form + dropdown, không lưu. Khớp màn 업무 유형 관리 (008)")


CASES = [("002", c002), ("003", c003), ("008", c008), ("009", c009), ("010", c010)]


# ---------------------------------------------------------------- main

def main():
    global SSDIR, _T0, _pc
    ap = argparse.ArgumentParser(description="HSERP-1140 설정 — TMS QA tự động (chỉ đọc)")
    ap.add_argument("--cases", default="", help="vd 002,003 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="(không dùng — mỗi ca tự mở route của nó)")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--list-cases", action="store_true")
    ap.add_argument("--manual-login", action="store_true")
    ap.add_argument("--account", default="HOANGNHAT", help="HOANGNHAT = 시스템관리자 (mặc định); TRANG = 관리자")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--evidence", choices=("full", "per-case"), default="full",
                    help="full = một video cả màn (mặc định) · per-case = mỗi ca một video + ảnh theo Test case ID, có con trỏ và khung đỏ")
    args = ap.parse_args()
    if args.list_cases:
        print(json.dumps({"auto": [c for c, _ in CASES], "manual": list(MANUAL_CASES), "evidence": ["full", "per-case"]}))
        return

    wanted = {c.strip().replace(PREFIX, "").zfill(3) for c in args.cases.split(",") if c.strip()}
    want = lambda c: not wanted or c in wanted  # noqa: E731

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", "runs", f"{now_kst():%Y-%m-%d_%H%M}_auto")
    for sub in ("screenshots", "video", "data", "trace", "report"):
        os.makedirs(os.path.join(SSDIR, sub), exist_ok=True)
    print(f"HSERP-1140 — bằng chứng lưu ở {SSDIR}")
    _pc = PerCase(args.evidence, _results, {"width": 1280, "height": 800})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      timezone_id="Asia/Seoul",
                                      **_pc.video_kwargs(SSDIR))
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        _T0 = time.time()
        page.set_default_timeout(8000)
        try:
            creds = resolve_creds(args.manual_login, args.account)
            me = wait_for_login(page, args.login_timeout, creds)
            if not me:
                record("LOGIN", "đăng nhập", "BLOCKED", reason="hết thời gian chờ đăng nhập")
            else:
                _ctx["me"] = {k: me.get(k) for k in ("userId", "name", "role")}
                print(f"Đăng nhập: {_ctx['me']}\n")
                _pc.setup(browser, SSDIR, BASE, TOKEN_KEY, creds, page)
                run_cases(page, args, want)
        finally:
            context.tracing.stop(path=os.path.join(SSDIR, "trace", "trace.zip"))
            try:
                page.close()
                if not _pc.enabled:
                    page.video.save_as(os.path.join(SSDIR, "video", "full_run.webm"))
            except Exception as e:  # noqa: BLE001
                print(f"    [video] không lưu được: {str(e)[:100]}")
            browser.close()
            shutil.rmtree(os.path.join(SSDIR, "video", "_tmp"), ignore_errors=True)
    finish()


def run_cases(page: Page, args, want):
    global _cur_start
    for code, fn in CASES:
        if not want(code):
            continue
        _cur_start = round(time.time() - _T0, 1)
        try:
            with _pc.case(f"{PREFIX}{code}", page) as pg:
                fn(pg, _ctx)
        except Exception as e:
            record(code, "lỗi script", "BLOCKED", err=str(e)[:300])
        _pc.attach(f"{PREFIX}{code}")
    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "data", "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1140", "run_at": now_kst().isoformat(), "me": _ctx.get("me"),
                   "results": _results}, f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1140 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
