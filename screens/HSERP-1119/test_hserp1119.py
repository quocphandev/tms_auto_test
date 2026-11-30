"""HSERP-1119 — 홈 / 통합 대시보드 (Trang chủ / Dashboard, TMS/IWS, IWS-TMS-002) — script test tự động (BẢN NHÁP do batch sinh).

Sinh từ testcase: Google Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1119 (002)`
(TC_HOME_001 … TC_HOME_028), qua evidence/testcases.json. Khung theo `test_hserp1128.py`.

PHẠM VI — đọc trước khi tin kết quả
- Mọi ca tự động ở đây CHỈ ĐỌC (không tạo/sửa/xoá dữ liệu, không có --allow-create):
    001 (UI tổng thể), 003 (ngày tham chiếu/giờ cập nhật), 004 (nút Làm mới, chỉ phần UI),
    013 (chọn thẻ / bỏ điều kiện), 014 (UI danh sách), 015 (sắp xếp, nếu có dữ liệu),
    016 (phân trang, cần >5 mục), 017 (kết quả trống, cần thẻ/tab có 0 mục),
    018 (click dòng → màn gốc, bước 4 không có nút xử lý), 019 (lịch hôm nay, chỉ UI),
    020 (liên kết "주요 일정 전체 보기"), 024 (thẻ nộp báo cáo, chỉ định dạng).
- Không tự động (SKIP + lý do): các ca cần ghi dữ liệu, nhiều vai trò/tài khoản, chuẩn bị dữ liệu mẫu,
  giả lập mạng/API, đổi giờ máy, hoặc đang chờ trả lời (005).
- Ca phụ thuộc DỮ LIỆU CÓ SẴN của tài khoản test; thiếu dữ liệu => BLOCKED kèm lý do, KHÔNG phải FAIL.
- Selector dựa trên nhãn tiếng Hàn trong testcase, CHƯA đối chiếu DOM thật (xem `gen/summary.md`). Lỗi selector => BLOCKED.

CÁCH CHẠY (từ thư mục gốc dự án hoặc screens/HSERP-1119/)
    python -X utf8 screens/HSERP-1119/test_hserp1119.py --cases 001,003 --headless
    python -X utf8 screens/HSERP-1119/test_hserp1119.py --list-cases

KẾT QUẢ: evidence/runs/YYYY-MM-DD_HHMM_auto/
    screenshots/*.png · video/full_run.webm · data/results.json · trace/trace.zip · report/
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
from tms_auth import auto_login, load_env_creds, resolve_creds  # noqa: F401  (đăng nhập tự động bằng .env)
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
MENU_LABEL = "홈"          # menu Trang chủ / Dashboard (chưa đối chiếu DOM thật)
HOME_PATHS = ["/", "/home", "/dashboard"]
CARDS = ["내 미완료 업무", "오늘 마감", "보고 처리"]
TABS = ["전체", "내 업무", "협업 업무", "보고"]
LIST_COLS = ["유형", "제목", "필요한 처리", "기한", "현재 상태"]
TC_PREFIX = "TC_HOME_"

MANUAL_CASES = {
    "002": ("Khu vực team theo vai trò", "cần đăng nhập lần lượt 3 vai trò (user/admin/system admin)"),
    "005": ("Bộ chọn tuần chung không ảnh hưởng thẻ cá nhân", "chờ trả lời"),
    "006": ("Nút + Đăng ký công việc", "tạo công việc thật (ghi dữ liệu)"),
    "007": ("Thẻ Việc chưa hoàn thành của tôi", "cần chuẩn bị dữ liệu mẫu và đối chiếu menu gốc"),
    "008": ("Thẻ Hết hạn hôm nay", "cần chuẩn bị dữ liệu mẫu nhiều dạng hạn"),
    "009": ("Thẻ Xử lý báo cáo", "cần chuẩn bị dữ liệu báo cáo mẫu"),
    "010": ("Nộp báo cáo xong thì biến khỏi thẻ", "ghi dữ liệu (nộp báo cáo)"),
    "011": ("Duyệt báo cáo xong thì biến khỏi thẻ", "ghi dữ liệu (duyệt báo cáo)"),
    "012": ("Hoàn thành task xong thì biến khỏi thẻ", "ghi dữ liệu (đổi trạng thái task)"),
    "021": ("Chọn team theo vai trò", "cần nhiều vai trò; phạm vi team Admin chờ Q&A #29, #30"),
    "022": ("Thẻ Công việc chưa hoàn thành của team", "cần so với màn Tình hình toàn công ty + dữ liệu team"),
    "023": ("Thẻ Công việc quá hạn của team", "cần chuẩn bị dữ liệu và đối chiếu màn khác"),
    "025": ("Loading và lỗi tải dữ liệu", "cần giả lập mạng chậm / lỗi API"),
    "026": ("Mất quyền xem thì bị loại khỏi Dashboard", "đổi quyền (ghi dữ liệu) + 2 tài khoản"),
    "027": ("Dữ liệu thiếu không bị suy đoán", "cần dữ liệu mẫu thiếu giá trị (ghi dữ liệu)"),
    "028": ("Dashboard trống", "chờ trả lời — cần biết tài khoản QA nào không có dữ liệu"),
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
    print(f"  {mark} {TC_PREFIX}{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"{TC_PREFIX}{tc}", "name": name, "status": status, **details,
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
    page.wait_for_timeout(ms)  # SPA không có tín hiệu "render xong" ổn định


def wait_for_login(page: Page, timeout_s: int, creds: tuple[str, str] | None = None) -> dict | None:
    page.goto(BASE + "/my-task", wait_until="domcontentloaded")
    if creds:
        print("\n>>> Đang tự điền form đăng nhập bằng tài khoản trong .env (không in mật khẩu).")
        auto_login(page, creds)
    print(f"\n>>> Hãy ĐĂNG NHẬP trong cửa sổ trình duyệt vừa mở (chờ tối đa {timeout_s}s).")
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
        page.wait_for_timeout(2000)  # vòng chờ người dùng
    ss(page, "00_login_timeout")
    return None


def is_dashboard(page: Page) -> bool:
    try:
        body = page.inner_text("body")
    except Exception:
        return False
    return sum(1 for c in CARDS if c in body) >= 2


def open_home(page: Page, direct_path: str = "") -> bool:
    """Vào Dashboard: đường dẫn truyền vào → menu '홈' → các route thường gặp."""
    try:
        if direct_path:
            page.goto(BASE + direct_path, wait_until="domcontentloaded")
            settle(page)
            return is_dashboard(page)
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 800)
        try:
            page.get_by_text(re.compile(r"^\s*(홈|통합 대시보드|홈\s*/\s*통합 대시보드)\s*$")).first.click(timeout=3000)
            settle(page)
            if is_dashboard(page):
                return True
        except Exception:
            pass
        for p in HOME_PATHS:
            page.goto(BASE + p, wait_until="domcontentloaded")
            settle(page, 1200)
            if is_dashboard(page):
                return True
        return False
    except Exception:
        return False


def body_text(page: Page) -> str:
    return page.inner_text("body")


def card_values(page: Page) -> dict:
    txt = body_text(page)
    out = {}
    for c in CARDS:
        m = re.search(re.escape(c) + r"\s*[:：]?\s*(\d[\d,]*)", txt)
        if m:
            out[c] = int(m.group(1).replace(",", ""))
    return out


def total_result(page: Page):
    m = re.search(r"전체\s*결과\s*([\d,]+)\s*건", body_text(page))
    return int(m.group(1).replace(",", "")) if m else None


def list_rows(page: Page) -> list[list[str]]:
    """Dòng của danh sách '내가 처리할 항목' (bảng là CSS grid; không có <table>). Nhận diện: phần tử có
    chứa nút/ô '상세' trong khối có tiêu đề '내가 처리할 항목'. Trả về danh sách ô (innerText) từng dòng."""
    # Đã dò DOM 2026-11-29: mỗi dòng là <a class="grid grid-cols-[112px_...]" href="/dashboard?task=N"> trong <section>
    # có <h3>내가 처리할 항목</h3>; ô: 유형 · 제목 · 필요한 처리 · 기한 · 현재 상태 · 상세.
    return page.evaluate("""() => {
        const sec = [...document.querySelectorAll('section')].find(s => (s.querySelector('h3') || {}).innerText === '내가 처리할 항목');
        if (!sec) return [];
        return [...sec.querySelectorAll('a[class*="grid-cols-[112px"]')].map(a => [...a.children].map(c => c.innerText.trim()));
    }""")


def list_section_buttons(page: Page) -> list[str]:
    return page.evaluate("""() => {
        const sec = [...document.querySelectorAll('section')].find(s => (s.querySelector('h3') || {}).innerText === '내가 처리할 항목');
        return sec ? [...sec.querySelectorAll('button')].map(b => (b.getAttribute('aria-label') || '') + '|' + b.innerText.trim() + '|' + b.disabled) : [];
    }""")


def click_text(page: Page, text: str, exact: bool = True) -> bool:
    try:
        page.get_by_text(text, exact=exact).first.click(timeout=3000)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- cases

def c001(page: Page, ctx: dict):
    body = body_text(page)
    ss(page, "C001_01_overview")
    need = {"tiêu đề/ngày tham chiếu": "기준", "giờ cập nhật": "마지막 갱신", "làm mới": "새로고침",
            "đăng ký công việc": "업무 등록", "danh sách xử lý": "내가 처리할 항목", "lịch hôm nay": "오늘 일정"}
    missing = [k for k, v in need.items() if v not in body]
    cards_missing = [c for c in CARDS if c not in body]
    if len(cards_missing) == len(CARDS):
        return record("001", "UI tổng thể Dashboard", "BLOCKED", reason="không thấy 3 thẻ — kiểm tra menu/selector (chưa đối chiếu DOM thật)")
    ok = not missing and not cards_missing
    record("001", "UI tổng thể: tiêu đề, ngày, giờ cập nhật, 새로고침, + 업무 등록, 3 thẻ, danh sách, 오늘 일정",
           "PASS" if ok else "FAIL", missing=missing, cards_missing=cards_missing, cards=card_values(page),
           note="Bước 1 và 4 (chuẩn bị mẫu, đối chiếu menu gốc) và 'đúng Figma' chạy tay — xem ảnh C001_01")


def c003(page: Page, ctx: dict):
    body = body_text(page)
    m1 = re.search(r"오늘\s*기준\s*(\d{4})\.(\d{2})\.(\d{2})\s*\(([월화수목금토일])\)", body)
    m2 = re.search(r"마지막\s*갱신\s*(\d{4})\.(\d{2})\.(\d{2})\s+(\d{2}):(\d{2})", body)
    ss(page, "C003_01_date_line")
    if not m1 or not m2:
        return record("003", "Ngày tham chiếu / giờ cập nhật", "BLOCKED",
                      reason="không đọc được '오늘 기준 YYYY.MM.DD (요일)' hoặc '마지막 갱신 YYYY.MM.DD HH:MM' bằng regex",
                      found_date=bool(m1), found_updated=bool(m2))
    today = now_kst()
    y, mo, d = (int(x) for x in m1.groups()[:3])
    wd = "월화수목금토일"[datetime(y, mo, d).weekday()]
    date_ok = (y, mo, d) == (today.year, today.month, today.day)
    wd_ok = wd == m1.group(4)
    upd = datetime(*(int(x) for x in m2.groups()), tzinfo=KST)
    upd_ok = abs((today - upd).total_seconds()) <= 600
    record("003", "오늘 기준 = hôm nay giờ KST (đúng thứ); 마지막 갱신 ≈ lúc tải xong",
           "PASS" if date_ok and wd_ok and upd_ok else "FAIL",
           shown_date=f"{y}.{mo:02d}.{d:02d}", kst_today=f"{today:%Y.%m.%d}", weekday_ok=wd_ok,
           shown_updated=f"{upd:%Y.%m.%d %H:%M}", kst_now=f"{today:%Y.%m.%d %H:%M}",
           note="Ngưỡng 10 phút cho 'giờ cập nhật'. Test lúc giờ VN/KR khác ngày chạy tay")


def c004(page: Page, ctx: dict):
    btn = page.get_by_role("button", name=re.compile("새로고침"))
    if btn.count() == 0:
        return record("004", "Làm mới", "BLOCKED", reason="không thấy nút '새로고침'")
    sel = ""
    for c in ("오늘 마감", "보고 처리"):
        if click_text(page, c, exact=False):
            sel = c
            break
    page.wait_for_timeout(800)
    before_txt = re.search(r"마지막\s*갱신\s*[\d.]+\s+\d{2}:\d{2}", body_text(page))
    before_total = total_result(page)
    page.wait_for_timeout(61000)  # giờ cập nhật tính theo phút → chờ sang phút mới để thấy thay đổi
    btn.first.click()
    settle(page, 1500)
    after_txt = re.search(r"마지막\s*갱신\s*[\d.]+\s+\d{2}:\d{2}", body_text(page))
    ss(page, "C004_01_after_refresh")
    if not before_txt or not after_txt:
        return record("004", "Làm mới", "BLOCKED", reason="không đọc được '마지막 갱신' trước/sau khi bấm")
    changed = before_txt.group(0) != after_txt.group(0)
    kept_total = total_result(page) == before_total
    record("004", "Bấm 새로고침: giữ điều kiện đang chọn, giờ cập nhật đổi", "PASS" if changed and kept_total else "FAIL",
           selected_card=sel, updated_before=before_txt.group(0), updated_after=after_txt.group(0),
           total_before=before_total, total_after=total_result(page),
           note="Chỉ kiểm phần UI (bước 1, 3). Bước 2 (đổi dữ liệu ở tab khác) chạy tay; "
                "giữ điều kiện đo qua 'tổng kết quả' nên kém chắc chắn")


def c013(page: Page, ctx: dict):
    ok1 = click_text(page, "오늘 마감", exact=False)
    page.wait_for_timeout(800)
    if not ok1:
        return record("013", "Chọn thẻ / bỏ điều kiện", "BLOCKED", reason="không bấm được thẻ '오늘 마감'")
    t1 = total_result(page)
    ss(page, "C013_01_card_selected")
    has_clear = "조건 해제" in body_text(page)
    click_text(page, "보고 처리", exact=False)
    page.wait_for_timeout(800)
    t2 = total_result(page)
    ss(page, "C013_02_second_card")
    cleared = click_text(page, "조건 해제", exact=False)
    page.wait_for_timeout(800)
    ss(page, "C013_03_cleared")
    if not has_clear or not cleared:
        return record("013", "Chọn thẻ / bỏ điều kiện", "FAIL" if not has_clear else "BLOCKED",
                      reason="không thấy nút '조건 해제' sau khi chọn thẻ" if not has_clear else "không bấm được '조건 해제'",
                      total_card1=t1, total_card2=t2)
    gone = "조건 해제" not in body_text(page)
    record("013", "Chọn thẻ → hiện 조건 해제; chọn thẻ khác thay điều kiện; bỏ → hết điều kiện",
           "PASS" if gone else "FAIL", total_after_card1=t1, total_after_card2=t2, clear_gone=gone,
           note="Highlight, về trang 1, giữ tab loại, số thẻ không đổi theo tab: xem ảnh C013_01..03, chạy tay")


def c014(page: Page, ctx: dict):
    body = body_text(page)
    tabs_missing = [t for t in TABS if t not in body]
    cols_missing = [c for c in LIST_COLS if c not in body]
    has_total = total_result(page) is not None
    ss(page, "C014_01_list_ui")
    if "내가 처리할 항목" not in body:
        return record("014", "UI danh sách xử lý", "BLOCKED", reason="không thấy khối '내가 처리할 항목'")
    ok = not tabs_missing and not cols_missing and has_total
    record("014", "Danh sách: 4 tab, cột Loại/Tiêu đề/Việc cần xử lý/Hạn/Trạng thái, 전체 결과 N건",
           "PASS" if ok else "FAIL", tabs_missing=tabs_missing, cols_missing=cols_missing, total=total_result(page),
           note="기준 확인: hiển thị (D+n) còn áp dụng không (sheet đang hỏi PM) — không kiểm; mặc định tab '전체' xem ảnh")


def c015(page: Page, ctx: dict):
    rows = list_rows(page)
    if len(rows) < 2:
        return record("015", "Sắp xếp danh sách xử lý", "BLOCKED", reason="<2 dòng đọc được trong danh sách (thiếu dữ liệu hoặc selector)",
                      rows=len(rows), buttons=list_section_buttons(page)[:12])
    di = next((i for i, c in enumerate(rows[0]) if re.search(r"\d{4}\.\d{2}\.\d{2}", c)), -1)
    if di < 0:
        return record("015", "Sắp xếp danh sách xử lý", "BLOCKED", reason="không tìm thấy cột ngày hạn trong dòng đã đọc", sample=rows[0])
    today = f"{now_kst():%Y.%m.%d}"

    def key(c):
        m = re.search(r"\d{4}\.\d{2}\.\d{2}", c[di]) if len(c) > di else None
        if not m:
            return (3, "")
        d = m.group(0)
        if d < today:
            return (0, d)
        return (1, d) if d == today else (2, d)
    keys = [key(r) for r in rows]
    bad = [i for i in range(len(keys) - 1) if keys[i] > keys[i + 1]]
    ss(page, "C015_01_sorted")
    record("015", "Thứ tự: quá hạn (cũ trước) → hôm nay → tương lai (gần trước) → không ngày (chỉ trang 1)",
           "PASS" if not bad else "FAIL", rows_checked=len(rows), inversions_at=bad[:5], dates=[r[di] for r in rows[:8]],
           note="Chỉ kiểm trang hiện tại; tie-break theo nguồn/ID và không đổi sau làm mới chạy tay")


def c016(page: Page, ctx: dict):
    total = total_result(page)
    if total is None or total <= 5:
        return record("016", "Phân trang 5 dòng", "BLOCKED", reason="tài khoản có ≤5 mục — cần ≥6 mục (sheet dùng 14)", total=total)
    body = body_text(page)
    m = re.search(r"1\s*[–-]\s*5\s*/\s*([\d,]+)\s*건", body)
    page_rows = len(list_rows(page))
    sec = page.locator("section").filter(has=page.locator("h3", has_text="내가 처리할 항목")).first
    nxt = sec.get_by_role("button", name=re.compile("다음"))
    prev = sec.get_by_role("button", name=re.compile("이전"))
    if nxt.count() == 0 or prev.count() == 0:
        return record("016", "Phân trang 5 dòng", "BLOCKED", reason="không thấy nút '다음'/'이전' trong khối danh sách",
                      total=total, buttons=list_section_buttons(page)[:15])
    prev_disabled = prev.first.is_disabled()
    pages = 1
    while not nxt.first.is_disabled() and pages < -(-total // 5) + 2:
        nxt.first.click()
        page.wait_for_timeout(600)
        pages += 1
    last_disabled = nxt.first.is_disabled()
    ss(page, "C016_01_last_page")
    expect_pages = -(-total // 5)
    ok = bool(m) and page_rows <= 5 and prev_disabled and last_disabled and pages == expect_pages
    record("016", "Mỗi trang 5 dòng; '1–5 / N건'; Trước disable ở trang 1, Tiếp disable ở trang cuối",
           "PASS" if ok else "FAIL", total=total, range_text_found=bool(m), rows_page1=page_rows,
           prev_disabled_p1=prev_disabled, next_disabled_last=last_disabled, pages=pages, expected_pages=expect_pages,
           note="Giữ điều kiện/thứ tự khi chuyển trang chạy tay")


def c017(page: Page, ctx: dict):
    msg = "현재 조건에 해당하는 처리 항목이 없습니다"
    found = ""
    for t in ("오늘 마감", "내 미완료 업무", "보고 처리"):  # thẻ là <button aria-pressed>; 오늘 마감 = 0 trên tài khoản hien
        try:
            page.locator("button[aria-pressed]").filter(has_text=t).first.click(timeout=3000)
        except Exception:
            continue
        page.wait_for_timeout(900)
        if msg in body_text(page):
            found = t
            break
    ss(page, "C017_01_empty")
    if not found:
        sec_txt = page.locator("section").filter(has=page.locator("h3", has_text="내가 처리할 항목")).first.inner_text()
        return record("017", "Kết quả trống", "BLOCKED", reason="không thấy câu thông báo trống ở thẻ/tab nào đã thử (협업 업무, 보고, 내 업무, 오늘 마감, 보고 처리)",
                      list_text_tail=sec_txt[-300:], total=total_result(page))
    record("017", "Thẻ/tab không có dữ liệu → câu '현재 조건에 해당하는 처리 항목이 없습니다.'", "PASS", selected=found,
           note="Đã dùng điều kiện tự tìm được; chỉ kiểm có câu thông báo")


def c018(page: Page, ctx: dict):
    rows = list_rows(page)
    if not rows:
        return record("018", "Click dòng → màn gốc", "BLOCKED", reason="không có dòng nào trong danh sách xử lý")
    btns = page.get_by_role("button").all_inner_texts()
    direct = [b for b in btns if re.search(r"삭제|상태 변경|검토 완료|승인|반려", b)]
    before = page.url
    try:
        page.locator('section a[class*="grid-cols-[112px"]').first.click(timeout=4000)
    except Exception:
        return record("018", "Click dòng → màn gốc", "BLOCKED", reason="không bấm được dòng đầu tiên", first_row=rows[0][:3])
    settle(page, 1200)
    moved = page.url != before
    ss(page, "C018_01_after_row_click")
    url_after = page.url.replace(BASE, "")
    page.go_back()
    settle(page, 1000)
    record("018", "Click dòng đầu → URL đổi sang chi tiết (?task=N); Dashboard không có nút duyệt/xóa/đổi trạng thái",
           "PASS" if moved and not direct else "FAIL", url_after=url_after, first_row=rows[0][:3], direct_buttons=direct[:5],
           note="기준 확인: dòng task mở '/dashboard?task=N' (vẫn trên route dashboard, xem ảnh C018_01 là drawer hay màn gốc). "
                "Báo cáo nộp/duyệt và Chi tiết = click dòng chạy tay")


def c019(page: Page, ctx: dict):
    body = body_text(page)
    if "오늘 일정" not in body:
        return record("019", "Lịch hôm nay", "BLOCKED", reason="không thấy khu vực '오늘 일정'")
    m = re.search(r"오늘 일정[\s\S]{0,80}?전체\s*([\d,]+)\s*건", body)
    empty = "오늘 등록된 업무 및 회의 일정이 없습니다" in body
    ss(page, "C019_01_today_schedule")
    if empty:
        return record("019", "Lịch hôm nay", "BLOCKED", reason="tài khoản không có lịch hôm nay — thiếu dữ liệu để kiểm cột/thứ tự/giới hạn 5", empty_message_seen=True)
    n = int(m.group(1)) if m else None
    cols_missing = [c for c in ("구분", "제목", "상세") if c not in body]
    no_time_place = not re.search(r"장소|\d{2}:\d{2}\s*[-~]", body.split("오늘 일정")[-1][:600])
    record("019", "Lịch hôm nay: có 전체 N건, cột Loại/Tiêu đề/Chi tiết, không hiện giờ/địa điểm",
           "PASS" if n is not None and not cols_missing and no_time_place else "FAIL", total=n, cols_missing=cols_missing,
           no_time_place=no_time_place,
           note="Thứ tự Công việc→Cuộc họp, tối đa 5 dòng, click Chi tiết mở đúng màn chạy tay; "
                "기준 확인: cuộc họp mở màn nào (sheet đang hỏi)")


def c020(page: Page, ctx: dict):
    link = page.get_by_text("주요 일정 전체 보기", exact=False)
    if link.count() == 0:
        return record("020", "Xem toàn bộ lịch", "BLOCKED", reason="không thấy liên kết '주요 일정 전체 보기' (có thể chỉ hiện khi lịch trống)")
    before = page.url
    link.first.click()
    settle(page, 1500)
    ss(page, "C020_01_major_schedule")
    moved = page.url != before
    record("020", "Click '주요 일정 전체 보기' → màn Lịch chính", "PASS" if moved else "FAIL", url_after=page.url.replace(BASE, ""),
           note="기준 확인: mô tả còn nhắc 'lịch tuần' trong khi design là '오늘 일정'. Chọn sẵn hôm nay và câu lịch trống chạy tay")


def c024(page: Page, ctx: dict):
    body = body_text(page)
    m = re.search(r"제출\s*(\d+)\s*건\s*/\s*대상\s*(\d+)\s*건", body)
    ss(page, "C024_01_report_status")
    if not m:
        return record("024", "Thẻ Tình hình nộp báo cáo", "BLOCKED", reason="không thấy mẫu '제출 N건 / 대상 M건' (khu vực team có thể cần chọn team)")
    n, t = int(m.group(1)), int(m.group(2))
    period = re.search(r"집계\s*기간", body) is not None
    record("024", "Định dạng '제출 N건 / 대상 M건' (N ≤ M) và có dòng 집계 기간", "PASS" if n <= t and period else "FAIL",
           submitted=n, target=t, period_line=period,
           note="기준 확인: Figma không có dropdown kỳ tổng hợp (sheet đang hỏi). Đổi kỳ, click thẻ, cách tính chạy tay")


# ---------------------------------------------------------------- main

CASES = [("001", c001), ("003", c003), ("004", c004), ("013", c013), ("014", c014), ("015", c015),
         ("016", c016), ("017", c017), ("018", c018), ("019", c019), ("020", c020), ("024", c024)]


def main():
    global SSDIR, _pc
    ap = argparse.ArgumentParser(description="HSERP-1119 홈 / 통합 대시보드 — TMS QA tự động (chỉ đọc)")
    ap.add_argument("--cases", default="", help="vd 001,003 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="route trực tiếp tới Dashboard")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--list-cases", action="store_true", help="in danh sách ca (JSON: auto/manual) rồi thoát, không mở trình duyệt")
    ap.add_argument("--manual-login", action="store_true", help="tự đăng nhập tay (mặc định: tự đăng nhập bằng .env)")
    ap.add_argument("--account", default="HIEN", help="tiền tố khoá trong .env (mặc định HIEN)")
    ap.add_argument("--headless", action="store_true", help="không hiện cửa sổ trình duyệt")
    ap.add_argument("--evidence", choices=("full", "per-case"), default="full",
                    help="full = một video cả màn (mặc định) · per-case = mỗi ca một video + ảnh theo Test case ID, có con trỏ và khung đỏ")
    args = ap.parse_args()
    if args.list_cases:
        print(json.dumps({"auto": [c for c, _ in CASES], "manual": list(MANUAL_CASES), "evidence": ["full", "per-case"]}))
        return

    wanted = {c.strip().zfill(3) for c in args.cases.split(",") if c.strip()}
    want = lambda c: not wanted or c in wanted  # noqa: E731

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", "runs", f"{now_kst():%Y-%m-%d_%H%M}_auto")
    for sub in ("screenshots", "video", "data", "trace", "report"):
        os.makedirs(os.path.join(SSDIR, sub), exist_ok=True)
    print(f"HSERP-1119 — bằng chứng lưu ở {SSDIR}")
    _pc = PerCase(args.evidence, _results, {"width": 1280, "height": 800})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      timezone_id="Asia/Seoul",
                                      **_pc.video_kwargs(SSDIR))
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        global _T0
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
        tc_full = f"{TC_PREFIX}{code}"
        try:
            with _pc.case(tc_full, page) as pg:
                if not open_home(pg, args.path):
                    record(code, "Vào Dashboard", "BLOCKED", reason="không vào được Dashboard (không thấy 3 thẻ) — truyền --path hoặc sửa MENU_LABEL/HOME_PATHS")
                else:
                    fn(pg, _ctx)
        except Exception as e:
            record(code, "lỗi script", "BLOCKED", err=f"{type(e).__name__}: {str(e).splitlines()[-1][:250] if str(e) else ''}")
        _pc.attach(tc_full)

    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "data", "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1119", "run_at": now_kst().isoformat(), "me": _ctx.get("me"),
                   "results": _results}, f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1119 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    print(f"\n  Kết quả: {SSDIR}\\data\\results.json")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
