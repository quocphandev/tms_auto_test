"""HSERP-1133 — 회의록 관리 / Quản lý biên bản họp (TMS/IWS, IWS-TMS-016) — script test tự động.

Sinh từ testcase: Google Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1133 (016)`
(TC_MTG_001 … TC_MTG_043). Khung giống `test_hserp1132.py` / `test_hserp1120.py`
(đăng nhập thủ công, record(), tiền tố [QA-AI], results.json + trace.zip).

PHẠM VI — đọc trước khi tin kết quả
- Tự động, chỉ đọc, không lưu gì (luôn chạy):
    001, 002, 003, 010, 013, 014 (danh sách / bộ lọc / mở form mới)
    015, 016, 017, 018, 019, 020 (kiểm UI + giới hạn nhập trên form "회의록 작성", KHÔNG bấm lưu thật —
    riêng 016 có bấm 저장 với tên trống để xem có bị chặn không; nếu app lỡ lưu bản ghi trống, ca FAIL)
- Tự động, CÓ ghi dữ liệu (chỉ khi --allow-create): 039 (임시저장 một biên bản [QA-AI] -> trạng thái 작성중)
- Không tự động (in SKIP + lý do): 004-008, 042, 043 (cần nhiều tài khoản / PENDING), 009, 011, 012 (spec/UI
  chưa chốt), 021-038, 040, 041 (cần chọn người, popup báo cáo, nhiệm vụ, tệp, bình luận…).
- Bản chạy tay Round 1 của sheet đã ghi TC_MTG_001 = FAIL ("Thiếu phần search theo tuần"). Script kiểm có
  bộ chọn tuần hay không bằng text — nếu app đã sửa, ca sẽ PASS; nếu vẫn thiếu thì FAIL đúng như sheet.
- Selector chỉ dựa trên nhãn tiếng Hàn trong testcase, CHƯA đối chiếu DOM thật; chưa có API. Lỗi selector =>
  BLOCKED (không phải FAIL). Lần đầu nên chạy `--cases 001` để dò.

ĐĂNG NHẬP: script KHÔNG nhập mật khẩu; mở trình duyệt có giao diện và chờ bạn tự đăng nhập.

CÁCH CHẠY (từ thư mục screens/HSERP-1133/)
    python test_hserp1133.py
    python test_hserp1133.py --allow-create          # thêm 039 (tạo biên bản [QA-AI] ở trạng thái 작성중)
    python test_hserp1133.py --cases 001,015
    python test_hserp1133.py --path /<route>         # nếu biết route trực tiếp

KẾT QUẢ: evidence/auto_YYYYMMDD_HHMM/ -> *.png, results.json, trace.zip
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from playwright.sync_api import Page, sync_playwright

import sys as _sys, os as _os; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))), "common"))  # thư mục common/
import tms_auth  # đăng nhập tự động bằng .env (xem tms_auth.py)

try:  # URL web TMS lấy từ .env (TMS_BASE_URL) qua common/tms_config.py; thiếu thì dùng giá trị mặc định
    import os as _o, sys as _s
    _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))), "common"))
    from tms_config import load as _load_cfg
    BASE = _load_cfg()["base_url"]
except Exception:  # noqa: BLE001
    BASE = "https://d36zje9iki0bfb.cloudfront.net"
KST = timezone(timedelta(hours=9))
QA_PREFIX = "[QA-AI]"
TOKEN_KEY = "tmsiws.at"
MENU_GROUP = "보고 / 회의"
MENU_LABEL = "회의록 관리"
DATE_RE = re.compile(r"\d{4}\.\d{2}\.\d{2}")

MANUAL_CASES = {
    "004": ("Chỉ hiện biên bản mình có vai trò + chặn URL trực tiếp", "PENDING — ma trận quyền chưa xong"),
    "005": ("Biên bản liên quan họp BLĐ: người đăng ký", "PENDING — cần tài khoản riêng"),
    "006": ("Biên bản liên quan họp BLĐ: người tham dự", "PENDING — cần tài khoản riêng"),
    "007": ("Biên bản liên quan họp BLĐ: người tham chiếu", "PENDING — cần tài khoản riêng"),
    "008": ("Biên bản liên quan họp BLĐ: người ngoài cuộc họp", "PENDING — cần tài khoản riêng"),
    "009": ("Sắp xếp mặc định mới nhất", "sắp theo ngày giờ soạn (không hiển thị) — cần dữ liệu soạn mới để so"),
    "011": ("Bộ lọc nhanh theo vai trò", "UI chưa thấy trên Figma — chờ PM confirm"),
    "012": ("Bộ lọc nhanh theo nhiệm vụ", "UI chưa thấy trên Figma — chờ PM confirm"),
    "021": ("Chọn người tham dự/tham chiếu", "org-picker chưa dò selector; kiểu tìm (LIKE) chưa có spec"),
    "022": ("Không trùng người ở 2 vai trò", "cách chặn chưa có spec; cần chọn người"),
    "023": ("Popup Liên kết báo cáo", "chạy tay — cần báo cáo đã xác nhận"),
    "024": ("Nội dung biên bản 4 mục + thanh công cụ", "rich-text editor — chạy tay"),
    "025": ("UI popup Thêm nhiệm vụ", "chạy tay"), "026": ("Thêm nhiệm vụ: bắt buộc/tùy chọn", "cần người phụ trách"),
    "027": ("Nội dung thực hiện 200 ký tự", "cần mở popup nhiệm vụ"), "028": ("Người phụ trách 1 người", "cần picker"),
    "029": ("Nội dung chi tiết 1000 ký tự", "cần popup nhiệm vụ"), "030": ("Sửa nhiệm vụ", "cần dữ liệu"),
    "031": ("Xóa nhiệm vụ", "xóa dữ liệu — chạy tay"), "032": ("Tạo/liên kết công việc TMS", "tạo việc TMS thật"),
    "033": ("Tệp đính kèm 500MB", "cần tệp lớn — chạy tay"), "034": ("Bình luận + mention", "chạy tay"),
    "035": ("Bình luận 1000 ký tự", "cần biên bản đã lưu"), "036": ("Mention theo quyền", "cần 2 tài khoản"),
    "037": ("Lịch sử hoạt động", "đối chiếu mẫu câu Figma — chạy tay"),
    "038": ("Lưu biên bản đầy đủ -> 작성완료", "cần chọn người + biên bản 4 mục"),
    "040": ("Xem trước + Về danh sách", "chờ confirm popup 'chưa lưu'"),
    "041": ("Chi tiết biên bản đã lưu", "cần biên bản có nhiệm vụ/báo cáo"),
    "042": ("Quyền sửa biên bản", "PENDING + cần 4 vai trò; sheet hỏi có cho sửa không"),
    "043": ("Quyền xóa biên bản", "PENDING + cần 2 vai trò; sheet hỏi có cho xóa không"),
}

sys.stdout.reconfigure(encoding="utf-8")

_results: list[dict] = []
_created: list[str] = []
_ctx: dict = {}
SSDIR = ""


# ---------------------------------------------------------------- helpers

def record(tc: str, name: str, status: str, **details):
    mark = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}.get(status, "?")
    print(f"  {mark} TC_MTG_{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"TC_MTG_{tc}", "name": name, "status": status, **details})


def ss(page: Page, name: str):
    try:
        page.screenshot(path=f"{SSDIR}/{name}.png", full_page=True)
        print(f"    [ss] {name}.png")
    except Exception as e:
        print(f"    [ss-err] {name}: {e}")


def now_kst() -> datetime:
    return datetime.now(KST)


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
        tms_auth.auto_login(page, creds)
    print(f"\n>>> Hãy ĐĂNG NHẬP trong cửa sổ trình duyệt vừa mở (chờ tối đa {timeout_s}s).")
    print(">>> Script không nhập mật khẩu. Đăng nhập xong nó tự chạy tiếp.\n")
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


def open_list(page: Page, direct_path: str = "") -> bool:
    if direct_path:
        page.goto(BASE + direct_path, wait_until="domcontentloaded")
        settle(page)
        return page.get_by_text(MENU_LABEL).count() > 0
    try:
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 800)
        leaf = page.get_by_text(MENU_LABEL, exact=False).first
        if leaf.count() == 0 or not leaf.is_visible():
            grp = page.get_by_text(re.compile(r"보고\s*/\s*회의")).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(500)
        page.get_by_text(MENU_LABEL, exact=False).first.click()
        settle(page)
        return True
    except Exception:
        return False


def table_data(page: Page) -> dict:
    return page.evaluate("""() => {
        const hs = [...document.querySelectorAll('thead th,[role=columnheader]')].map(e => e.innerText.trim());
        const rows = [...document.querySelectorAll('tbody tr,[role=row]')]
            .filter(r => !r.querySelector('th,[role=columnheader]'))
            .map(r => [...r.querySelectorAll('td,[role=cell]')].map(c => c.innerText.trim()));
        return { hs, rows };
    }""")


def col(td: dict, name: str) -> int:
    for i, h in enumerate(td["hs"]):
        if name in h:
            return i
    return -1


def total_count(page: Page):
    m = re.search(r"총\s*([\d,]+)\s*건", page.inner_text("body"))
    return int(m.group(1).replace(",", "")) if m else None


def field(scope, label: str):
    cands = [
        scope.get_by_label(re.compile(re.escape(label))),
        scope.get_by_placeholder(re.compile(re.escape(label))),
        scope.locator(f"xpath=.//*[normalize-space(text())[contains(.,'{label}')]]"
                      f"/following::*[self::input or self::textarea][1]"),
    ]
    for c in cands:
        try:
            if c.count() > 0:
                return c.first
        except Exception:
            continue
    return None


def type_len(loc, n: int) -> int:
    loc.click()
    loc.fill("")
    loc.fill("가" * n)
    return len(loc.input_value())


def open_dropdown_options(page: Page, label: str) -> list[str]:
    try:
        page.get_by_text(label, exact=False).first.click()
        page.wait_for_timeout(500)
        opts = page.get_by_role("option").all_inner_texts()
        return [o.strip() for o in opts if o.strip()]
    except Exception:
        return []


# ---------------------------------------------------------------- cases (danh sách, chỉ đọc)

def c001(page: Page, ctx: dict):
    body = page.inner_text("body")
    ss(page, "C001_01_list")
    need = ["회의록 관리", "작성자", "작성 상태", "회의록 작성"]
    miss = [t for t in need if t not in body]
    has_search = page.get_by_placeholder(re.compile("회의명")).count() > 0
    has_total = total_count(page) is not None
    # Bộ chọn tuần chung: sheet Round 1 báo thiếu. Dò theo mẫu ngày/tuần hoặc nút prev/next tuần.
    week_ui = bool(re.search(r"\d{4}[.\-/]\s?\d{1,2}[.\-/]\s?\d{1,2}\s*[~\-]\s*\d{1,2}[.\-/]?\s?\d{0,2}", body)
                   or re.search(r"\d+\s*주차|\d{1,2}월\s*\d주", body))
    if len(miss) == len(need):
        return record("001", "UI danh sách biên bản", "BLOCKED", reason="không thấy màn — kiểm tra menu/selector")
    ok = not miss and has_search and has_total and week_ui
    record("001", "UI danh sách: tiêu đề, bộ lọc, ô tìm, nút soạn, 총 N건, bộ chọn tuần",
           "PASS" if ok else "FAIL", missing_text=miss, search_box=has_search, total_visible=has_total,
           week_selector_found=week_ui,
           note="Sheet Round 1 = FAIL do thiếu tìm theo tuần; dò tuần chỉ bằng regex nên nếu FAIL chỉ vì "
                "week_selector_found=False hãy xem ảnh C001_01 trước khi kết luận")


def c002(page: Page, ctx: dict):
    td = table_data(page)
    cols = ["회의명", "회의 일자", "작성자", "참석자", "작성 상태", "지시사항 수", "연결 업무 수"]
    miss = [c for c in cols if col(td, c) < 0]
    btn = page.get_by_role("button", name=re.compile("미리보기")).count() > 0 or page.get_by_text("미리보기").count() > 0
    if not td["hs"]:
        return record("002", "Tiêu đề cột", "BLOCKED", reason="không đọc được thead/columnheader")
    record("002", "7 cột + nút 미리보기", "PASS" if not miss and btn else "FAIL",
           headers=td["hs"], missing=miss, preview_button=btn)


def c003(page: Page, ctx: dict):
    m = page.get_by_text(re.compile(r"\S+\s외\s*\d+명")).first
    if m.count() == 0:
        return record("003", "Tooltip người tham dự", "BLOCKED", reason="không có dòng 'X 외 N명'")
    m.hover()
    page.wait_for_timeout(700)  # tooltip có độ trễ
    ss(page, "C003_01_tooltip")
    tip = page.locator("[role='tooltip'], [class*='tooltip'], [class*='Tooltip']")
    txt = " ".join(tip.all_inner_texts()) if tip.count() else ""
    record("003", "Hover cột 참석자 -> Tooltip '참석자 {n}명'", "PASS" if re.search(r"참석자\s*\d+명", txt) else "FAIL",
           tooltip_text=txt[:120], note="Avatar + 'Tên (tổ chức)' xem ảnh C003_01")


def c010(page: Page, ctx: dict):
    box = page.get_by_placeholder(re.compile("회의명"))
    if box.count() == 0:
        return record("010", "Tìm theo tên họp", "BLOCKED", reason="không thấy ô 회의명 검색")
    before = total_count(page)
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 1200)
    none_cnt = total_count(page)
    ss(page, "C010_01_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page, 1200)
    record("010", "Tìm tên không khớp -> 0; xoá -> trở lại", "PASS" if none_cnt == 0 and total_count(page) == before else "FAIL",
           before=before, no_match=none_cnt, after_clear=total_count(page),
           note="Tìm theo người soạn/tham dự/tham chiếu: Figma chỉ ghi '회의명 검색' → chờ PM, ca này chỉ kiểm tên họp")


def c013(page: Page, ctx: dict):
    opts = open_dropdown_options(page, "작성 상태")
    ss(page, "C013_01_status_dropdown")
    want = [v for v in ("작성중", "작성완료") if any(v in o for o in opts)]
    if not want:
        page.keyboard.press("Escape")
        return record("013", "Bộ lọc 작성 상태", "BLOCKED", reason="không mở được dropdown / không thấy option", options=opts)
    bad = {}
    for v in want:
        try:
            page.get_by_role("option", name=re.compile(v)).first.click()
            settle(page, 1000)
            td = table_data(page)
            ci = col(td, "작성 상태")
            vals = {r[ci] for r in td["rows"] if ci >= 0 and len(r) > ci}
            if vals - {v}:
                bad[v] = sorted(vals)
            open_dropdown_options(page, "작성 상태")  # mở lại cho vòng sau
        except Exception as e:
            bad[v] = f"lỗi: {str(e)[:80]}"
    page.keyboard.press("Escape")
    record("013", "Lọc theo 작성 상태: chỉ hiện đúng trạng thái đã chọn", "PASS" if not bad else "FAIL",
           options=opts, mismatches=bad, note="Bộ lọc 작성자 chưa tự động (cần danh sách người) — chạy tay")


def c014(page: Page, ctx: dict):
    td = table_data(page)
    if not td["rows"]:
        record("014", "Click dòng -> chi tiết / + 회의록 작성 -> form mới", "BLOCKED", reason="không có dòng dữ liệu")
    else:
        try:
            page.locator("tbody tr, [role='row']").filter(has_text=DATE_RE).first.click()
            settle(page)
            ss(page, "C014_01_detail")
            ok1 = page.get_by_text("목록으로").count() > 0
        except Exception as e:
            ok1 = None
            record("014", "Click dòng", "BLOCKED", err=str(e)[:200])
        if ok1 is not None:
            record("014", "Bước 1: click dòng -> màn chi tiết", "PASS" if ok1 else "FAIL", url=page.url)
        try:
            page.get_by_text("목록으로").first.click()
            settle(page, 1000)
        except Exception:
            open_list(page, ctx.get("path", ""))
    try:
        page.get_by_role("button", name=re.compile("회의록 작성")).first.click()
        settle(page)
        ss(page, "C014_02_new_form")
        record("014", "Bước 2: '+ 회의록 작성' -> form soạn mới",
               "PASS" if page.get_by_text("회의록 작성").count() > 0 and page.get_by_text("임시저장").count() > 0 else "FAIL",
               url=page.url)
    except Exception as e:
        record("014", "Bước 2: '+ 회의록 작성'", "BLOCKED", err=str(e)[:200])


# ---------------------------------------------------------------- cases (form soạn mới)

def open_new_form(page: Page, ctx: dict) -> bool:
    if page.get_by_text("임시저장").count() > 0 and page.get_by_text("회의명").count() > 0:
        return True
    if not open_list(page, ctx.get("path", "")):
        return False
    try:
        page.get_by_role("button", name=re.compile("회의록 작성")).first.click()
        settle(page)
        return True
    except Exception:
        return False


def form_cases(page: Page, ctx: dict, want):
    if not open_new_form(page, ctx):
        for c in ("015", "016", "017", "018", "019", "020"):
            if want(c):
                record(c, "Form soạn biên bản", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
        return
    body = page.inner_text("body")
    ss(page, "C015_01_new_form")

    if want("015"):
        btns = [t for t in ("목록으로", "미리보기", "임시저장", "저장") if t not in body]
        areas = [t for t in ("회의 기본정보", "연결 정보", "회의록", "액션 아이템", "첨부파일") if t not in body]
        record("015", "Form soạn: nút đầu trang + 5 khu vực", "PASS" if not btns and not areas else "FAIL",
               missing_buttons=btns, missing_areas=areas,
               note="Khu vực 댓글/활동이력 và thứ tự 01-05 xem ảnh C015_01")

    name_f = field(page, "회의명")
    if want("016"):
        ph = name_f.get_attribute("placeholder") if name_f else None
        has_star = bool(re.search(r"회의명\s*\*|\*\s*회의명", body))
        blocked = None
        if name_f:
            name_f.fill("")
            before_url = page.url
            page.get_by_role("button", name=re.compile(r"^\s*저장\s*$")).first.click()
            page.wait_for_timeout(800)
            blocked = page.url == before_url and page.get_by_text("임시저장").count() > 0
            ss(page, "C016_01_save_empty")
        ok = bool(ph and "회의명을 입력하세요" in ph) and has_star and blocked
        record("016", "회의명 bắt buộc: dấu (*), placeholder, lưu trống bị chặn",
               "PASS" if ok else ("BLOCKED" if name_f is None else "FAIL"),
               placeholder=ph, has_star=has_star, save_blocked=blocked,
               note="Nếu FAIL vì save_blocked=False, kiểm DB/danh sách xem có sinh biên bản trống không rồi dọn")

    if want("017"):
        if name_f:
            a, b = type_len(name_f, 100), type_len(name_f, 101)
            record("017", "회의명 tối đa 100 ký tự", "PASS" if a == 100 and b == 100 else "FAIL", len_100=a, len_101=b)
        else:
            record("017", "회의명 100 ký tự", "BLOCKED", reason="không thấy ô 회의명")

    date_f = field(page, "회의 일자")
    if want("018") or want("019"):
        today = now_kst().strftime("%Y.%m.%d")
        val = date_f.input_value() if date_f else None
        if want("019"):
            record("019", "Ngày họp mặc định = hôm nay", "PASS" if val == today else ("BLOCKED" if val is None else "FAIL"),
                   value=val, expected=today)
        if want("018"):
            who = field(page, "작성자")
            me = ctx.get("me", {}).get("name")
            ro = None
            if who is not None:
                ro = who.is_disabled() or who.get_attribute("readonly") is not None
            record("018", "Ngày họp (*) + 작성자 tự điền, không sửa",
                   "PASS" if ro and (not me or me in who.input_value()) else ("BLOCKED" if who is None else "FAIL"),
                   author_value=(who.input_value() if who is not None else None), readonly=ro, expected_name=me,
                   note="Bước chọn Datepicker, xoá ngày rồi lưu, placeholder 장소 chạy tay")

    if want("020"):
        place = field(page, "장소")
        if place:
            a, b = type_len(place, 100), type_len(place, 101)
            record("020", "장소 tối đa 100 ký tự", "PASS" if a == 100 and b == 100 else "FAIL", len_100=a, len_101=b,
                   note="Bước 'để trống vẫn lưu được' cần form đầy đủ — chạy tay (TC_MTG_038)")
        else:
            record("020", "장소 100 ký tự", "BLOCKED", reason="không thấy ô 장소")


def c039(page: Page, ctx: dict):
    if not open_new_form(page, ctx):
        return record("039", "Lưu tạm -> 작성중", "BLOCKED", reason="không mở được form soạn mới")
    title = f"{QA_PREFIX} 1133-auto {now_kst():%m%d-%H%M%S}"
    name_f = field(page, "회의명")
    if not name_f:
        return record("039", "Lưu tạm", "BLOCKED", reason="không thấy ô 회의명")
    name_f.fill(title)
    page.get_by_role("button", name=re.compile("임시저장")).first.click()
    settle(page, 1500)
    ss(page, "C039_01_after_draft_save")
    _created.append(title)
    if not open_list(page, ctx.get("path", "")):
        return record("039", "Lưu tạm", "BLOCKED", reason="không quay lại được danh sách", title=title)
    box = page.get_by_placeholder(re.compile("회의명"))
    if box.count():
        box.first.fill(title)
        box.first.press("Enter")
        settle(page, 1200)
    td = table_data(page)
    ci_t, ci_s = col(td, "회의명"), col(td, "작성 상태")
    row = next((r for r in td["rows"] if ci_t >= 0 and len(r) > ci_t and title in r[ci_t]), None)
    ss(page, "C039_02_list_after_draft")
    record("039", "임시저장 chỉ với tên -> hiện trong danh sách, trạng thái 작성중",
           "PASS" if row and ci_s >= 0 and "작성중" in row[ci_s] else "FAIL",
           title=title, found=bool(row), status_cell=(row[ci_s] if row and ci_s >= 0 else None),
           note="Spec chưa nói lưu tạm có cần đủ trường bắt buộc không (sheet note) — kết quả này là hành vi thực tế")


# ---------------------------------------------------------------- main

def main():
    global SSDIR
    ap = argparse.ArgumentParser(description="HSERP-1133 회의록 관리 — TMS QA tự động")
    ap.add_argument("--allow-create", action="store_true", help="cho phép tạo biên bản [QA-AI] (ca 039)")
    ap.add_argument("--cases", default="", help="vd 001,015 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="route trực tiếp tới màn danh sách")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--manual-login", action="store_true", help="tự đăng nhập tay (mặc định: tự đăng nhập bằng .env)")
    ap.add_argument("--account", default="HIEN", help="tiền tố khoá trong .env: HIEN, TRANG, HOANGNHAT, PHONG, PHONG2, QATEST02 (mặc định HIEN)")
    ap.add_argument("--headless", action="store_true", help="không hiện cửa sổ trình duyệt (batch dùng chế độ này; vẫn tự đăng nhập bằng .env)")
    args = ap.parse_args()

    wanted = {c.strip().zfill(3) for c in args.cases.split(",") if c.strip()}
    want = lambda c: not wanted or c in wanted  # noqa: E731

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", f"auto_{now_kst():%Y%m%d_%H%M}")
    os.makedirs(SSDIR, exist_ok=True)
    print(f"HSERP-1133 — bằng chứng lưu ở {SSDIR}")
    _ctx["path"] = args.path

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      timezone_id="Asia/Seoul")
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        try:
            me = wait_for_login(page, args.login_timeout, tms_auth.resolve_creds(args.manual_login, args.account))
            if not me:
                record("LOGIN", "đăng nhập", "BLOCKED", reason="hết thời gian chờ đăng nhập")
            else:
                _ctx["me"] = {k: me.get(k) for k in ("userId", "name", "role")}
                print(f"Đăng nhập: {_ctx['me']}\n")
                run_cases(page, args, want)
        finally:
            context.tracing.stop(path=os.path.join(SSDIR, "trace.zip"))
            browser.close()
    finish()


def run_cases(page: Page, args, want):
    list_cases = [("001", c001), ("002", c002), ("003", c003), ("010", c010), ("013", c013), ("014", c014)]
    if any(want(c) for c, _ in list_cases):
        if not open_list(page, args.path):
            record("001", "Vào màn 회의록 관리", "BLOCKED", reason="không bấm được menu — truyền --path hoặc sửa MENU_LABEL")
        else:
            for code, fn in list_cases:
                if want(code):
                    try:
                        fn(page, _ctx)
                    except Exception as e:
                        record(code, "lỗi script", "BLOCKED", err=str(e)[:300])

    if any(want(c) for c in ("015", "016", "017", "018", "019", "020")):
        try:
            form_cases(page, _ctx, want)
        except Exception as e:
            record("015-020", "lỗi script", "BLOCKED", err=str(e)[:300])

    if want("039"):
        if args.allow_create:
            try:
                c039(page, _ctx)
            except Exception as e:
                record("039", "lỗi script", "BLOCKED", err=str(e)[:300])
        else:
            record("039", "cần tạo dữ liệu", "SKIP", note="chạy lại với --allow-create")

    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1133", "run_at": now_kst().isoformat(), "me": _ctx.get("me"),
                   "created_minutes": _created, "results": _results}, f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1133 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    if _created:
        print(f"\n  Biên bản {QA_PREFIX} đã tạo (chưa xoá): {_created}")
    print(f"\n  Kết quả: {SSDIR}\\results.json")
    print(f"  Trace:   npx playwright show-trace \"{SSDIR}\\trace.zip\"")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
