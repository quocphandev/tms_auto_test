"""HSERP-1132 — 임원회의 보고 / Báo cáo họp ban lãnh đạo (TMS/IWS, IWS-TMS-015) — script test tự động.

Sinh từ testcase: Google Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1132 (015)`
(TC_EXE_001 … TC_EXE_061). Khung (đăng nhập thủ công, record(), --allow-create, tiền tố [QA-AI],
results.json + trace.zip) lấy từ `test_hserp1120.py` / `.claude/commands/tms-qa-test.md`.

PHẠM VI — đọc trước khi tin kết quả
- Tự động, chỉ đọc (luôn chạy):  001, 003, 004, 006, 007, 010, 011, 052
- Tự động, CÓ ghi dữ liệu (chỉ khi --allow-create; tạo cuộc họp tiền tố [QA-AI]):
      012-020 (popup đăng ký + validate), 022, 023, 053
- Không tự động (in SKIP + lý do, vẫn phải chạy tay): các ca còn lại — cần nhiều tài khoản/vai trò
  (002, 009, 035, 049, 051, 060), dữ liệu báo cáo "최종 통과" có sẵn (024-030, 061), popup ý kiến /
  nhiệm vụ / liên kết TMS (031-048), lịch sử hoạt động (054-059), bình luận (050), nút sao chép
  người tham dự (021 — Figma chưa vẽ nút).
- Các ca ⏸ PENDING trong sheet (002, 049, 060) và ca còn hỏi PM (003 đồng hạng, 004 LIKE, 005 Refresh,
  017/018 tùy chọn, 019 cách chặn…) được ghi nhận nhưng KHÔNG kết luận FAIL khi spec chưa chốt.
- Selector UI dựa HOÀN TOÀN vào nhãn tiếng Hàn trong testcase, CHƯA đối chiếu DOM thật và CHƯA có API
  endpoint cho màn này. Lỗi selector => BLOCKED (không phải FAIL). Lần chạy đầu: dùng --cases 001 để
  dò rồi sửa selector.

ĐĂNG NHẬP
Script KHÔNG nhập mật khẩu: mở trình duyệt có giao diện, chờ bạn tự đăng nhập (token trong
sessionStorage `tmsiws.at`). Tài khoản cần quyền thấy cuộc họp (người đăng ký / tham dự / tham chiếu).

CÁCH CHẠY (từ thư mục screens/HSERP-1132/)
    python test_hserp1132.py                          # các ca chỉ đọc
    python test_hserp1132.py --allow-create           # + các ca tạo cuộc họp [QA-AI]
    python test_hserp1132.py --cases 001,011
    python test_hserp1132.py --path /executive-meeting   # nếu biết route trực tiếp (bỏ bước bấm menu)

KẾT QUẢ
    evidence/auto_YYYYMMDD_HHMM/ -> *.png, results.json, trace.zip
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
MENU_LABEL = "임원회의 보고"
DATE_RE = re.compile(r"\d{4}\.\d{2}\.\d{2}")

# Ca chưa tự động hoá: mã -> (tên ngắn, lý do)
MANUAL_CASES = {
    "002": ("조회 권한 (3 vai trò + admin)", "cần nhiều tài khoản; sheet đánh PENDING (Q&A #40 mâu thuẫn)"),
    "005": ("Khoảng ngày họp + Làm mới", "Refresh chưa thấy trên Figma — chờ PM; bộ chọn tuần chung chưa dò selector"),
    "008": ("Số nhiệm vụ / công việc sau họp", "cần dữ liệu cuộc họp có nhiệm vụ đã tạo/liên kết việc"),
    "009": ("Nhãn 참조", "cần đăng nhập tài khoản chỉ là 참조자"),
    "021": ("Sao chép người tham dự từ họp trước", "nút chưa vẽ trên Figma (sheet ghi cần confirm)"),
    "024": ("Popup Thêm báo cáo", "chạy tay — cần báo cáo 최종 통과 có sẵn"),
    "025": ("Tìm báo cáo trong popup", "spec mâu thuẫn tên phòng ban / tên báo cáo"),
    "026": ("Chọn nhiều báo cáo + Thêm/Hủy", "cần báo cáo 최종 통과"),
    "027": ("Không thêm lại báo cáo đã có", "chờ PM: ẩn hay vô hiệu hoá"),
    "028": ("Danh sách báo cáo đã thêm", "cần dữ liệu"),
    "029": ("Xem trước báo cáo", "cần dữ liệu"),
    "030": ("Đổi thứ tự / loại trừ báo cáo", "kéo-thả + spec chưa rõ"),
    "031": ("UI popup Viết ý kiến", "cần báo cáo đã thêm vào họp"),
    "032": ("Người phát biểu", "cần báo cáo đã thêm"), "033": ("Nội dung ý kiến 1000 ký tự", "cần báo cáo đã thêm"),
    "034": ("Đăng ký ý kiến / Hủy", "cần báo cáo đã thêm"), "035": ("Sửa/xóa ý kiến + quyền tác giả", "cần 2 tài khoản"),
    "036": ("Đổi người phát biểu giữ tác giả", "cần dữ liệu"), "037": ("Nhiệm vụ từ ý kiến: tự chọn báo cáo", "cần dữ liệu"),
    "038": ("UI popup Thêm nhiệm vụ", "chạy tay"), "039": ("Nội dung thực hiện 200 ký tự", "chạy tay"),
    "040": ("Người phụ trách (1 người)", "gán người khác sinh thông báo — chạy tay"),
    "041": ("Hạn tùy chọn", "date picker chưa dò selector"), "042": ("Báo cáo liên quan", "spec chưa rõ 1/nhiều"),
    "043": ("Nội dung chi tiết 1000 ký tự", "chạy tay"), "044": ("Sửa nhiệm vụ", "chạy tay"),
    "045": ("Xóa nhiệm vụ", "chạy tay — tránh xóa việc TMS gốc"), "046": ("Tạo công việc TMS từ nhiệm vụ", "tạo việc TMS thật — chạy tay"),
    "047": ("UI popup Liên kết công việc", "chạy tay"), "048": ("Liên kết công việc TMS hiện có", "chạy tay"),
    "049": ("Quyền sửa nhiệm vụ", "PENDING — ma trận quyền chưa xong"),
    "050": ("Bình luận 1000 ký tự", "chạy tay"), "051": ("Mention theo quyền", "cần 2 tài khoản"),
    "054": ("Lịch sử: thứ tự + timestamp", "chạy tay"), "055": ("Lịch sử: đăng ký/sửa họp", "đối chiếu 14 mẫu câu Figma"),
    "056": ("Lịch sử: người tham dự/tham chiếu", "đối chiếu 14 mẫu câu Figma"), "057": ("Lịch sử: báo cáo", "cần báo cáo"),
    "058": ("Lịch sử: ý kiến + nhiệm vụ", "cần dữ liệu"), "059": ("Lịch sử: tạo/liên kết/hủy liên kết việc", "Figma chưa có nút hủy liên kết"),
    "060": ("Quyền sửa thông tin / đổi người", "PENDING — ma trận quyền chưa xong"),
    "061": ("Popup chỉ hiện báo cáo 최종 통과", "cần đủ 4 trạng thái báo cáo (nguồn: comment 47257)"),
}

sys.stdout.reconfigure(encoding="utf-8")

_results: list[dict] = []
_created: list[str] = []
_ctx: dict = {}
SSDIR = ""


# ---------------------------------------------------------------- helpers

def record(tc: str, name: str, status: str, **details):
    """status: PASS | FAIL | BLOCKED | SKIP"""
    mark = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}.get(status, "?")
    print(f"  {mark} TC_EXE_{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"TC_EXE_{tc}", "name": name, "status": status, **details})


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
    """Vào màn danh sách: route trực tiếp nếu có, nếu không thì bấm menu theo nhãn."""
    if direct_path:
        page.goto(BASE + direct_path, wait_until="domcontentloaded")
        settle(page)
        return page.get_by_text(MENU_LABEL).count() > 0 or page.get_by_text("임원회의명").count() > 0
    try:
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 800)
        item = page.get_by_text(MENU_LABEL, exact=False).first
        if item.count() == 0 or not item.is_visible():
            # menu cha thường thu gọn: thử mở nhóm "보고 / 회의"
            grp = page.get_by_text(re.compile("보고\\s*/\\s*회의")).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(500)
        page.get_by_text(MENU_LABEL, exact=False).first.click()
        settle(page)
        return True
    except Exception:
        return False


def dialog(page: Page):
    loc = page.locator("[role='dialog'], .modal, [class*='modal'], [class*='Modal'], [class*='popup']")
    return loc.last


def field(scope, label: str):
    """Tìm input/textarea gắn với nhãn tiếng Hàn: label liên kết -> placeholder -> phần tử kề nhãn."""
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


def table_dates(page: Page) -> list[str]:
    """Các chuỗi YYYY.MM.DD theo thứ tự xuất hiện trong bảng danh sách."""
    txt = page.evaluate(
        "() => Array.from(document.querySelectorAll('tbody tr, [role=row]')).map(r => r.innerText).join('\\n')")
    return DATE_RE.findall(txt or "")


def total_count(page: Page):
    m = re.search(r"총\s*([\d,]+)\s*건", page.inner_text("body"))
    return int(m.group(1).replace(",", "")) if m else None


def type_len(loc, n: int) -> int:
    """Gõ n ký tự rồi trả độ dài giá trị thực tế (kiểm giới hạn nhập)."""
    loc.click()
    loc.fill("")
    loc.fill("가" * n)
    return len(loc.input_value())


# ---------------------------------------------------------------- cases đọc

def c001(page: Page, ctx: dict):
    tc = "001"
    body = page.inner_text("body")
    ss(page, "C001_01_list")
    need = ["임원회의명 검색", "임원회의 등록"]
    missing = [t for t in need if t not in body and page.get_by_placeholder(t).count() == 0]
    cols = ["임원회의명", "회의일자", "회의 등록자", "참석자", "액션 아이템", "후속조치"]
    miss_cols = [c for c in cols if c not in body]
    has_total = total_count(page) is not None
    if missing == need:
        return record(tc, "UI danh sách", "BLOCKED", reason="không thấy màn danh sách — kiểm tra menu/selector")
    ok = not missing and has_total
    record(tc, "UI danh sách — ô tìm, nút đăng ký, tổng số 총 N건",
           "PASS" if ok else "FAIL", missing_controls=missing, total_visible=has_total,
           columns_not_found_as_text=miss_cols,
           note="Tên 6 cột suy từ TC_EXE_006/007/008; đối chiếu Figma vẫn phải xem mắt")


def c003(page: Page, ctx: dict):
    dates = table_dates(page)
    if len(dates) < 2:
        return record("003", "Sắp xếp ngày họp mới nhất", "BLOCKED",
                      reason="<2 ngày đọc được từ bảng", found=len(dates))
    inv = sum(1 for a, b in zip(dates, dates[1:]) if a < b)
    record("003", "Ngày họp giảm dần (YYYY.MM.DD, so chuỗi)", "PASS" if inv == 0 else "FAIL",
           inversions=inv, first=dates[:5],
           note="Cột ngày đọc theo regex trên mọi ô của dòng — nếu dòng có ngày khác (tạo…) kết quả có thể nhiễu; "
                "đồng hạng chưa có spec")


def c004_c010(page: Page, ctx: dict):
    before = total_count(page)
    box = page.get_by_placeholder(re.compile("임원회의명"))
    if box.count() == 0:
        record("004", "Tìm theo tên họp", "BLOCKED", reason="không thấy ô 임원회의명 검색")
        record("010", "Tổng số mục", "BLOCKED", reason="phụ thuộc 004")
        return
    # Dùng chuỗi chắc chắn không khớp => kỳ vọng 0 mục; kiểm tra thêm 1 từ khoá thật nếu có dòng
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 1200)
    none_count = total_count(page)
    ss(page, "C004_01_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page, 1200)
    restored = total_count(page)
    ok004 = none_count == 0
    record("004", "Tìm tên không khớp -> 0 mục; xoá từ khoá -> trở lại", "PASS" if ok004 and restored == before else "FAIL",
           total_before=before, total_no_match=none_count, total_after_clear=restored,
           note="Kiểu tìm (LIKE) chưa có spec — ca này chỉ kiểm âm tính, chưa kiểm khớp một phần")
    record("010", "Tổng số mục đổi theo điều kiện tìm kiếm",
           "PASS" if (before is not None and none_count is not None and none_count <= before) else "BLOCKED",
           before=before, filtered=none_count,
           note="Phần 'khớp quyền xem' cần so với dữ liệu thật — chạy tay")


def c006(page: Page, ctx: dict):
    dates = table_dates(page)
    if not dates:
        return record("006", "Cột ngày họp / người đăng ký", "BLOCKED", reason="không có ngày nào trong bảng")
    bad = [d for d in dates if not DATE_RE.fullmatch(d)]
    has_time = bool(re.search(r"\d{4}\.\d{2}\.\d{2}\s+\d{1,2}:\d{2}",
                              page.evaluate("() => document.body.innerText")))
    record("006", "Ngày họp dạng YYYY.MM.DD, không có giờ", "PASS" if not bad and not has_time else "FAIL",
           sample=dates[:3], has_time_pattern=has_time,
           note="Phần 'người đăng ký đúng người' cần so DB/phiên — chạy tay")


def c007(page: Page, ctx: dict):
    txt = page.inner_text("body")
    m = re.search(r"\S+\s외\s*\d+명", txt)
    if not m:
        return record("007", "Cột người tham dự '… 외 N명'", "BLOCKED",
                      reason="không thấy mẫu 'X 외 N명' — có thể chưa có cuộc họp nhiều người")
    try:
        page.get_by_text(re.compile(r"\S+\s외\s*\d+명")).first.hover()
        page.wait_for_timeout(700)  # Tooltip có độ trễ
        ss(page, "C007_01_tooltip")
        tip = page.locator("[role='tooltip'], [class*='tooltip'], [class*='Tooltip']")
        record("007", "'외 N명' + Tooltip danh sách đầy đủ", "PASS" if tip.count() > 0 else "FAIL",
               text=m.group(0), tooltip_nodes=tip.count(),
               note="Nội dung Tooltip (tên, tổ chức, avatar) xem ảnh C007_01")
    except Exception as e:
        record("007", "Tooltip", "BLOCKED", err=str(e)[:200])


def c011_c052(page: Page, ctx: dict):
    dates = table_dates(page)
    row = page.locator("tbody tr, [role='row']").filter(has_text=DATE_RE).first
    if not dates or row.count() == 0:
        record("011", "Click tên họp -> chi tiết", "BLOCKED", reason="không có dòng dữ liệu")
        record("052", "UI chi tiết", "BLOCKED", reason="phụ thuộc 011")
        return
    try:
        row.get_by_role("link").first.click()
    except Exception:
        try:
            row.locator("td, [role='cell']").first.click()
        except Exception as e:
            record("011", "Click tên họp", "BLOCKED", err=str(e)[:200])
            return
    settle(page)
    ss(page, "C011_01_detail")
    body = page.inner_text("body")
    in_detail = "목록으로" in body
    record("011", "Click tên họp -> màn xem chi tiết", "PASS" if in_detail else "FAIL", url=page.url)
    need = ["회의일자", "장소", "등록자", "참석자", "참조자", "설명", "보고자료 및 보고서별 의견", "액션 아이템"]
    miss = [t for t in need if t not in body]
    record("052", "UI chi tiết — các khu vực/nhãn chính", "PASS" if in_detail and not miss else "FAIL",
           missing_text=miss, note="Khu vực 댓글/활동이력 và avatar xem ảnh C011_01")
    ctx["detail_url"] = page.url


# ---------------------------------------------------------------- cases ghi

def open_register(page: Page):
    page.get_by_role("button", name=re.compile("임원회의 등록")).first.click()
    page.wait_for_timeout(800)  # popup có animation


def cancel_popup(page: Page):
    try:
        dialog(page).get_by_role("button", name=re.compile("취소")).first.click()
    except Exception:
        page.keyboard.press("Escape")
    page.wait_for_timeout(500)


def create_group(page: Page, ctx: dict, direct_path: str):
    if not open_list(page, direct_path):
        return record("012", "Popup đăng ký", "BLOCKED", reason="không vào được danh sách")
    try:
        open_register(page)
    except Exception as e:
        return record("012", "Popup đăng ký", "BLOCKED", reason="không mở được '+ 임원회의 등록'", err=str(e)[:200])
    dlg = dialog(page)
    ss(page, "C012_01_popup")
    text = dlg.inner_text()
    labels = ["임원회의명", "회의일자", "장소", "등록자", "참석자", "참조자", "설명"]
    miss = [x for x in labels if x not in text]
    btns = [b for b in ("취소", "등록") if dlg.get_by_role("button", name=re.compile(b)).count() == 0]
    record("012", "Popup đăng ký đủ 7 trường + nút Hủy/Đăng ký",
           "PASS" if not miss and not btns else "FAIL", missing_fields=miss, missing_buttons=btns)

    name_f = field(dlg, "임원회의명")
    place_f = field(dlg, "장소")
    date_f = field(dlg, "회의일자")
    desc_f = field(dlg, "설명")

    # 013 — tên: trống không đăng ký được; 100 ok; 101 bị cắt
    if name_f:
        name_f.fill("")
        dlg.get_by_role("button", name=re.compile("등록")).last.click()
        page.wait_for_timeout(600)
        still_open = dialog(page).count() > 0 and dialog(page).is_visible()
        n100, n101 = type_len(name_f, 100), type_len(name_f, 101)
        record("013", "Tên họp: bắt buộc, tối đa 100 ký tự",
               "PASS" if still_open and n100 == 100 and n101 == 100 else "FAIL",
               popup_still_open_when_empty=still_open, len_after_100=n100, len_after_101=n101)
    else:
        record("013", "Tên họp", "BLOCKED", reason="không tìm thấy ô 임원회의명")

    # 014 — ngày mặc định hôm nay YYYY.MM.DD
    if date_f:
        val = date_f.input_value()
        today = now_kst().strftime("%Y.%m.%d")
        record("014", "Ngày họp mặc định hôm nay (YYYY.MM.DD)", "PASS" if val == today else "FAIL",
               value=val, expected=today, note="Bước Datepicker + xoá ngày chạy tay")
    else:
        record("014", "Ngày họp", "BLOCKED", reason="không tìm thấy ô 회의일자")

    # 015 / 020 — giới hạn ký tự
    for tc, f, lim, nm in (("015", place_f, 100, "Địa điểm"), ("020", desc_f, 500, "Mô tả")):
        if f:
            a, b = type_len(f, lim), type_len(f, lim + 1)
            extra = {}
            if tc == "020":
                extra["counter_visible"] = bool(re.search(rf"\d+\s*/\s*{lim}", dialog(page).inner_text()))
            record(tc, f"{nm}: tối đa {lim} ký tự", "PASS" if a == lim and b == lim else "FAIL",
                   len_at_limit=a, len_over=b, **extra,
                   note="Bước 'để trống vẫn đăng ký được' kiểm ở TC_EXE_022" +
                        ("; bộ đếm ký tự Figma chưa vẽ (confirm)" if tc == "020" else ""))
        else:
            record(tc, nm, "BLOCKED", reason="không tìm thấy ô")

    # 016 — người đăng ký tự điền, không sửa
    reg = field(dlg, "등록자")
    me = ctx.get("me", {}).get("name")
    if reg is not None:
        try:
            ro = reg.is_disabled() or (reg.get_attribute("readonly") is not None)
            record("016", "Người đăng ký = tài khoản đăng nhập, không sửa được",
                   "PASS" if ro and (not me or me in reg.input_value()) else "FAIL",
                   value=reg.input_value(), expected_name=me, readonly=ro)
        except Exception as e:
            record("016", "Người đăng ký", "BLOCKED", err=str(e)[:200])
    else:
        record("016", "Người đăng ký", "BLOCKED", reason="không tìm thấy ô 등록자 dạng input")

    # 017-019: cần chọn người bằng org chart / tìm kiếm — chưa dò selector
    for tc in ("017", "018", "019"):
        record(tc, "Chọn người tham dự/tham chiếu", "SKIP", note="org-chart picker chưa dò selector — chạy tay")

    # 022 / 023 — tạo họp, sang màn đăng ký chi tiết
    title = f"{QA_PREFIX} 1132-auto {now_kst():%m%d-%H%M%S}"
    try:
        name_f.fill("")
        name_f.fill(title)
        dlg.get_by_role("button", name=re.compile("등록")).last.click()
    except Exception as e:
        record("022", "Đăng ký -> màn chi tiết", "BLOCKED", err=str(e)[:200])
        return
    settle(page)
    ss(page, "C022_01_after_register")
    body = page.inner_text("body")
    moved = "목록으로" in body and title in body
    ctx["created_title"] = title
    _created.append(title)
    zero_areas = len(re.findall(r"\(0건\)|0건", body))
    record("022", "Đăng ký -> sang màn chi tiết của họp vừa tạo", "PASS" if moved else "FAIL",
           title=title, zero_count_markers=zero_areas,
           note="Luồng này do người viết TC xác nhận, Figma/spec chưa ghi (sheet có note confirm)")
    need = ["추가된 보고자료가 없습니다", "등록된 액션 아이템이 없습니다", "댓글"]
    miss = [t for t in need if t not in body]
    record("023", "UI chi tiết khi chưa có dữ liệu (empty state)", "PASS" if moved and not miss else "FAIL",
           missing_text=miss)


def c053(page: Page, ctx: dict, direct_path: str):
    if "목록으로" not in page.inner_text("body"):
        return record("053", "Về danh sách", "BLOCKED", reason="không ở màn chi tiết")
    page.get_by_text("목록으로").first.click()
    settle(page)
    back = page.get_by_placeholder(re.compile("임원회의명")).count() > 0
    record("053", "Nút '← 목록으로' quay về danh sách", "PASS" if back else "FAIL",
           note="Bước 2-3 ('… 외 N명' ở chi tiết) cần họp nhiều người — chạy tay")


# ---------------------------------------------------------------- main

READ_CASES = [("001", c001), ("003", c003), ("004", c004_c010), ("006", c006), ("007", c007), ("011", c011_c052)]
WRITE_CODES = {"012", "013", "014", "015", "016", "017", "018", "019", "020", "022", "023", "053"}


def main():
    global SSDIR
    ap = argparse.ArgumentParser(description="HSERP-1132 임원회의 보고 — TMS QA tự động")
    ap.add_argument("--allow-create", action="store_true", help="cho phép tạo cuộc họp tiền tố [QA-AI]")
    ap.add_argument("--cases", default="", help="vd 001,011 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="route trực tiếp tới màn danh sách (bỏ bước bấm menu)")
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
    print(f"HSERP-1132 — bằng chứng lưu ở {SSDIR}")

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
    if not open_list(page, args.path):
        record("001", "Vào màn 임원회의 보고", "BLOCKED",
               reason="không bấm được menu — truyền --path hoặc sửa MENU_LABEL")
    else:
        for code, fn in READ_CASES:
            if want(code) or (code == "004" and want("010")) or (code == "011" and want("052")):
                try:
                    fn(page, _ctx)
                except Exception as e:
                    record(code, "lỗi script", "BLOCKED", err=str(e)[:300])

    if any(want(c) for c in WRITE_CODES):
        if args.allow_create:
            try:
                create_group(page, _ctx, args.path)
                if want("053"):
                    c053(page, _ctx, args.path)
            except Exception as e:
                record("012-023", "lỗi script", "BLOCKED", err=str(e)[:300])
        else:
            for c in sorted(WRITE_CODES):
                if want(c):
                    record(c, "cần tạo dữ liệu", "SKIP", note="chạy lại với --allow-create")

    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1132", "run_at": now_kst().isoformat(),
                   "me": _ctx.get("me"), "created_meetings": _created, "results": _results},
                  f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1132 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    if _created:
        print(f"\n  Cuộc họp {QA_PREFIX} đã tạo (chưa xoá): {_created}")
    print(f"\n  Kết quả: {SSDIR}\\results.json")
    print(f"  Trace:   npx playwright show-trace \"{SSDIR}\\trace.zip\"")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
