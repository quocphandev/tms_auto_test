"""HSERP-1137 — 공통 > 주요 일정 / Lịch quan trọng (TMS/IWS, IWS-TMS-020) — script test tự động.

Nguồn
- Testcase: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1137 (020)` (TC_SCH_001 … TC_SCH_035).
  (Tab `HSERP- 1137 (022)` là màn 알림 설정 — KHÔNG thuộc script này.)
- Figma: file 5uJVvthp5rJQsxjj72yppq, node 301:336 (공통 > 주요 일정). Jira HSERP-1137 không có mô tả,
  nên đặc tả lấy từ testcase + ghi chú trên Figma.
- Khung chung (đăng nhập + đăng nhập lại, record, ảnh, video, results.json, progress.json, --list-cases,
  --evidence…) ở common/tms_runner.py; file này chỉ có phần riêng của màn (theo mẫu test_hserp1128.py).

PHẠM VI — đọc trước khi tin kết quả
- Mọi ca tự động ở đây đều CHỈ ĐỌC (màn này không có chức năng thêm/sửa/xóa lịch), nên không có ca --allow-create:
    001 (UI vào lần đầu), 004 (không có nút thêm lịch / click ô ngày trống không mở form),
    005 (thứ tự CN→T7, chọn ngày), 006 (chuyển tháng + nút 오늘), 010 (+N건 더보기), 012 (danh sách theo ngày),
    013 (ngày không có lịch), 014 (bộ lọc 구분), 015 (tìm theo tiêu đề), 016 (초기화), 017 (click lịch -> màn gốc),
    025 (chuyển tháng qua năm), 027 (nút 오늘 khi đang ở tháng hiện tại), 029 (ngưỡng nút +N건).
- Không tự động (in SKIP + lý do): 002, 003, 008, 009, 018-024, 030-035 (cần dữ liệu / nhiều tài khoản / ghi dữ liệu
  ở màn khác), 007, 011, 026, 028, 033 (màu sắc, tooltip, ranh giới tháng, giờ KST — phải xem mắt hoặc đổi
  giờ máy).
- Ca phụ thuộc DỮ LIỆU có sẵn trong tháng hiện tại (010, 014, 015, 017, 029): thiếu dữ liệu => BLOCKED kèm lý do,
  KHÔNG phải FAIL. Không đọc được giá trị cần so (None / rỗng) => BLOCKED, không PASS.
- Selector chỉ dựa trên nhãn tiếng Hàn trong testcase/Figma, CHƯA đối chiếu DOM thật; chưa có API. Lỗi selector
  => BLOCKED. Lần đầu nên chạy `--cases 001` để dò. Dropdown 구분 dùng open_dropdown_options/pick_option của
  tms_runner (app không dùng role=option) — cần nút có chữ '구분'; nếu nút chỉ hiện giá trị ('전체') thì 014 BLOCKED.
- "Hôm nay" tính theo giờ Hàn Quốc (KST) ngay trong script, không dựa múi giờ máy.

CÁCH CHẠY (từ thư mục gốc dự án; tự đăng nhập bằng .env, mặc định tài khoản hien)
    python -X utf8 screens/HSERP-1137/test_hserp1137.py [--cases 001,006] [--path /<route>] [--account TRANG]
                                                        [--headless] [--evidence per-case] [--manual-login]
KẾT QUẢ: screens/HSERP-1137/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import (BASE, Runner, now_kst, open_dropdown_options, open_route, pick_option,  # noqa: E402
                        settle)

MENU_GROUP = "공통"
MENU_LABEL = "주요 일정"
WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"]
TYPE_OPTIONS = ["전체", "내 업무", "협업 업무", "회의록", "임원회의"]
LIST_HEADER_RE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})\s*\(([일월화수목금토])\)")
MORE_RE = re.compile(r"\+\s*(\d+)\s*건\s*더보기")
DAY_RE = re.compile(r"^(?:[1-9]|[12]\d|3[01])$")  # số ngày 1–31 (không bắt '0', '45', '99'…)
CHIP_TYPE_RE = re.compile(r"^(내 업무|협업 업무|회의록|임원회의)$")

MANUAL_CASES = {
    "002": ("Nguồn dữ liệu + ngày hiển thị", "cần chuẩn bị task/biên bản/họp BLĐ; chờ confirm task hoàn thành/họp hủy"),
    "003": ("Admin/System admin chỉ xem lịch của mình", "cần tài khoản System admin"),
    "007": ("Màu theo loại lịch", "kiểm màu #CCFBF1/#0F766E… xem mắt trên ảnh; cần đủ 4 loại lịch"),
    "008": ("Sắp xếp trong ngày + tối đa 3 mục", "cần ngày có 5 mục thuộc 4 loại"),
    "009": ("Không hiện trùng", "cần biên bản liên kết họp BLĐ"),
    "011": ("Tiêu đề dài: rút gọn + tooltip", "cần dữ liệu tiêu đề dài; tooltip sát mép phải xem mắt"),
    "018": ("Sửa/xóa ở màn gốc rồi quay lại", "ghi dữ liệu ở màn khác — chạy tay"),
    "019": ("Vào từ Dashboard", "xuất phát từ Dashboard — chạy tay"),
    "020": ("Áp dụng phạm vi công khai", "cần gỡ quyền xem của task — chạy tay"),
    "021": ("Task bắt đầu≠hạn chỉ hiện ngày hạn", "cần task cụ thể"),
    "022": ("Biên bản: chỉ người tham dự thấy", "cần 2 tài khoản"),
    "023": ("Họp BLĐ: chỉ người tham dự thấy", "cần 2 tài khoản; chờ confirm người tham chiếu"),
    "024": ("Đổi người phụ trách giữ loại task", "cần 2 tài khoản"),
    "026": ("Tháng 6 hàng tuần / tháng 2 (28/29 ngày)", "cần đối chiếu lịch thật qua nhiều tháng — chạy tay"),
    "028": ("Hôm nay theo giờ KST", "phải đặt giờ máy VN 22:30-23:59 — chạy tay"),
    "030": ("Tìm chỉ theo tiêu đề", "cần task có từ khoá chỉ trong mô tả/người phụ trách"),
    "031": ("Nhập từ khoá nhưng chưa tra cứu", "chờ confirm ô tìm giữ chữ khi chuyển tháng"),
    "032": ("Loại + từ khoá đồng thời", "cần dữ liệu có từ khoá chung giữa task và cuộc họp"),
    "033": ("Tiêu đề dài trong danh sách dưới", "cần dữ liệu — chạy tay"),
    "034": ("Task hoàn thành / cuộc họp hủy", "chưa có mô tả (chờ PM)"),
    "035": ("Ranh giới cuối/đầu tháng", "cần tạo lịch 30/4 và 1/5 — chạy tay"),
}

R = Runner("HSERP-1137", prefix="TC_SCH_", file=__file__, title="주요 일정", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_screen(page, args) -> bool:
    """Mỗi ca bắt đầu từ màn sạch (tháng hiện tại, chưa lọc). Menu bấm theo chữ KHỚP ĐÚNG ('주요 일정' còn xuất hiện
    ở chỗ khác như Dashboard) nên không dùng open_menu (khớp một phần) của tms_runner."""
    if args.path:
        return open_route(page, args.path, MENU_LABEL)
    try:
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 300)
        leaf = page.get_by_text(MENU_LABEL, exact=True).first
        if leaf.count() == 0 or not leaf.is_visible():
            grp = page.get_by_text(MENU_GROUP, exact=True).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(500)
        page.get_by_text(MENU_LABEL, exact=True).first.click()
        settle(page)
        return True
    except Exception:  # noqa: BLE001
        return False


def get_month(page):
    """(năm, tháng) đọc từ tiêu đề lịch: '2026년 10월' hoặc '2026.10' / '2026-10'."""
    txt = page.inner_text("body")
    m = re.search(r"(\d{4})\s*년\s*(\d{1,2})\s*월", txt) or re.search(r"(\d{4})[.\-/]\s?(\d{1,2})(?![\d.\-/])", txt)
    return (int(m.group(1)), int(m.group(2))) if m else None


def shift_month(ym, delta: int):
    y, m = ym
    t = y * 12 + (m - 1) + delta
    return (t // 12, t % 12 + 1)


def click_nav(page, direction: str) -> bool:
    names = {"prev": r"이전|prev|previous|<|‹", "next": r"다음|next|>|›"}[direction]
    btn = page.get_by_role("button", name=re.compile(names, re.I))
    if btn.count() == 0:
        btn = page.get_by_label(re.compile(names, re.I))
    if btn.count() == 0:
        return False
    btn.first.click()
    settle(page, 900)
    return True


def day_cells(page):
    """Ô ngày trên lịch. Lịch là lưới div (không có gridcell/td): dùng chính số ngày hiển thị trong ô (click số =
    chọn ngày). Chỉ nhận số 1–31 và ưu tiên trong <main> để bớt khớp nhầm số ở thanh đầu/menu (vẫn chưa dò DOM thật:
    số '총 N건' hay badge 1–31 vẫn có thể lọt — xem ảnh nếu 004/005/027 lạ)."""
    root = page.locator("main")
    scope = root.first if root.count() else page
    return scope.get_by_text(DAY_RE, exact=True)


def chip_labels(page):
    """Nhãn loại ('내 업무', '회의록'…) của các lịch trên calendar; phần tử cha chứa cả tiêu đề."""
    return page.get_by_text(CHIP_TYPE_RE, exact=True)


def chip_titles(page) -> list[str]:
    labels = chip_labels(page)
    return [labels.nth(i).locator("xpath=..").inner_text().strip().replace("\n", " ") for i in range(labels.count())]


def selected_header(page):
    """Dòng tiêu đề danh sách dưới lịch: YYYY.MM.DD (thứ) -> (date, weekday, text_quanh)."""
    txt = page.inner_text("body")
    m = LIST_HEADER_RE.search(txt)
    if not m:
        return None
    y, mo, d, w = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
    return datetime(y, mo, d).date(), w, txt[m.start(): m.end() + 40]


def search_box(page):
    # Placeholder thật: "업무명·회의명 검색". KHÔNG dùng "검색" trần — sẽ khớp nhầm ô tìm kiếm tổng
    # ở thanh đầu trang (dẫn tới trang 통합 검색 결과), từng gây FAIL giả ở 013/016 lần chạy 27/11.
    return page.get_by_placeholder(re.compile("업무명.*회의명"))


def open_more(page):
    """Bấm nút '+N건 더보기' đầu tiên. Trả None nếu tháng hiện tại không có, không thì
    (n, header, số popover, tổng trong tiêu đề danh sách | None)."""
    m = MORE_RE.search(page.inner_text("body"))
    if not m:
        return None
    n = int(m.group(1))
    page.get_by_text(MORE_RE).first.click()
    settle(page, 900)
    hdr = selected_header(page)
    pop = page.locator("[role='dialog'], [class*='popover'], [class*='Popover']").count()
    tot = re.search(r"총\s*(\d+)\s*건|(\d+)\s*건", hdr[2]) if hdr else None
    total = int(next(g for g in tot.groups() if g)) if tot else None
    return n, hdr, pop, total


# ---------------------------------------------------------------- ca

def c001(page, ctx):
    body = page.inner_text("body")
    ss(page, "C001_01_initial")
    need = ["구분", "조회", "초기화", "주요 일정"]
    miss = [t for t in need if t not in body]
    has_search = search_box(page).count() > 0
    ym = get_month(page)
    today = now_kst().date()
    hdr = selected_header(page)
    if len(miss) == len(need):
        return record("001", "UI vào lần đầu", "BLOCKED", reason="không thấy màn — kiểm tra menu/selector")
    ok_month = ym == (today.year, today.month)
    ok_sel = bool(hdr and hdr[0] == today and "오늘" in body)
    ok = not miss and has_search and ok_month and ok_sel
    record("001", "UI lần đầu: bộ lọc, tháng hiện tại (KST), hôm nay được chọn, danh sách hôm nay",
           "PASS" if ok else "FAIL", missing_text=miss, search_box=has_search, month_shown=ym,
           month_expected=(today.year, today.month), selected=str(hdr[0]) if hdr else None,
           today_label_present="오늘" in body,
           note="Mặc định 구분 = 전체 và khớp Figma xem ảnh C001_01")


def c004(page, ctx):
    btns = page.get_by_role("button").all_inner_texts()
    add = [b for b in btns if re.search(r"일정\s*(등록|추가)|추가|등록|\+", b) and "더보기" not in b]
    cells = day_cells(page)
    if cells.count() < 28:
        return record("004", "Không thêm/sửa/xóa lịch", "BLOCKED", reason="không tìm đủ ô ngày (số 1–31)", cells=cells.count())
    before_dialog = page.locator("[role='dialog'], .modal, [class*='modal']").count()
    cells.nth(min(10, cells.count() - 1)).click()
    page.wait_for_timeout(700)
    after_dialog = page.locator("[role='dialog'], .modal, [class*='modal']").count()
    ss(page, "C004_01_click_cell")
    record("004", "Không có nút thêm lịch; click ô ngày chỉ chọn ngày, không mở form",
           "PASS" if not add and after_dialog <= before_dialog else "FAIL",
           suspicious_buttons=add[:5], dialogs_before=before_dialog, dialogs_after=after_dialog,
           note="Nếu suspicious_buttons chỉ là nút tra cứu/menu ngoài vùng lịch thì là nhiễu — xem ảnh")


def c005(page, ctx):
    body = page.inner_text("body")
    pos = [body.find(w) for w in WEEKDAYS]
    # thứ tự xuất hiện CN→T7 trong tiêu đề cột: tìm chuỗi 7 thứ liên tiếp trong text hàng đầu
    row_ok = bool(re.search(r"일\s*\n?\s*월\s*\n?\s*화\s*\n?\s*수\s*\n?\s*목\s*\n?\s*금\s*\n?\s*토", body))
    cells = day_cells(page)
    if cells.count() < 28:
        return record("005", "Hiển thị ngày trên lịch", "BLOCKED", reason="không đủ ô ngày", cells=cells.count())
    before = selected_header(page)
    other = cells.nth(min(20, cells.count() - 1))
    clicked = int(other.inner_text().strip())
    other.click()
    settle(page, 700)
    hdr = selected_header(page)
    ss(page, "C005_01_other_day_selected")
    if before and before[0].day == clicked:
        return record("005", "Hiển thị ngày trên lịch", "BLOCKED",
                      reason=f"ô bấm thử ({clicked}) trùng ngày đang chọn — không kiểm được việc đổi ngày",
                      weekday_row_ok=row_ok)
    # danh sách phải đổi sang ĐÚNG ngày vừa bấm (bản cũ chỉ cần có tiêu đề — tiêu đề hôm nay có sẵn nên luôn đúng)
    sel_ok = bool(hdr and hdr[0].day == clicked)
    record("005", "Thứ tự CN→T7; chọn ngày khác thì danh sách đổi sang ngày đó", "PASS" if row_ok and sel_ok else "FAIL",
           weekday_row_ok=row_ok, clicked_day=clicked, selected_after_click=str(hdr[0]) if hdr else None,
           selected_before=str(before[0]) if before else None, weekday_positions=pos,
           note="Chỉ so số ngày (ô ngày tháng trước/sau hiển thị mờ có thể khác tháng). Màu chữ CN đỏ / T7 xanh, "
                "nền tròn đỏ hôm nay, viền ngày chọn: xem mắt ảnh C005_01")


def c006(page, ctx):
    start = get_month(page)
    if start is None:
        return record("006", "Chuyển tháng + nút 오늘", "BLOCKED", reason="không đọc được tháng từ tiêu đề")
    if not click_nav(page, "next"):
        return record("006", "Chuyển tháng", "BLOCKED", reason="không thấy nút Sau (다음)")
    nxt = get_month(page)
    ok_next = nxt == shift_month(start, 1)
    hidden = selected_header(page) is None
    ss(page, "C006_01_next_month")
    if not click_nav(page, "prev"):
        return record("006", "Chuyển tháng", "BLOCKED", reason="không thấy nút Trước (이전)")
    ok_prev = get_month(page) == start
    click_nav(page, "next")
    today_btn = page.get_by_role("button", name=re.compile("오늘"))
    if today_btn.count() == 0:
        return record("006", "Nút 오늘", "BLOCKED", reason="không thấy nút 오늘")
    today_btn.first.click()
    settle(page, 900)
    t = now_kst().date()
    back = get_month(page) == (t.year, t.month)
    hdr = selected_header(page)
    ss(page, "C006_02_today")
    record("006", "Sau -> +1 tháng và ẩn danh sách; Trước -> về lại; 오늘 -> tháng hiện tại, chọn hôm nay",
           "PASS" if ok_next and hidden and ok_prev and back and hdr and hdr[0] == t else "FAIL",
           next_ok=ok_next, list_hidden_after_move=hidden, prev_ok=ok_prev, today_back=back,
           selected_after_today=str(hdr[0]) if hdr else None,
           note="Giữ loại + từ khoá khi chuyển tháng: kiểm ở TC_SCH_016/031 (chạy tay)")


def c010(page, ctx):
    got = open_more(page)
    if got is None:
        return record("010", "+N건 더보기", "BLOCKED", reason="tháng hiện tại không có ô nào >3 lịch")
    n, hdr, pop, total = got
    ss(page, "C010_01_more_clicked")
    if total is None:  # không đọc được tổng thì '≥3+N' chưa được kiểm
        return record("010", "+N건 더보기", "BLOCKED", reason="không đọc được 'N건' trong tiêu đề danh sách sau khi bấm",
                      more=n, selected=str(hdr[0]) if hdr else None, popovers=pop)
    record("010", "Click '+N건 더보기' -> chọn ngày đó, danh sách dưới hiện đủ (≥3+N), không popover",
           "PASS" if hdr and pop == 0 and total >= 3 + n else "FAIL",
           more=n, selected=str(hdr[0]) if hdr else None, total_in_header=total, popovers=pop,
           note="Tự cuộn xuống danh sách và '+1건' sau khi lọc loại (bước 3) chạy tay")


def c029(page, ctx):
    got = open_more(page)
    if got is None:
        return record("029", "Ngưỡng nút 더보기", "BLOCKED", reason="tháng hiện tại không có ô nào >3 lịch")
    n, hdr, _, total = got
    ss(page, "C029_01_more_clicked")
    if total is None:
        return record("029", "Ngưỡng nút 더보기", "BLOCKED",
                      reason="không đọc được 'N건' trong tiêu đề danh sách — không kiểm được số lịch của ngày", more=n)
    # Bản cũ chỉ kiểm N≥1 (luôn đúng vì regex đã bắt được số). Giờ kiểm phía dữ liệu: ngày có nút thì phải >3 lịch.
    ok = n >= 1 and total > 3
    record("029", "Nút 더보기 chỉ xuất hiện khi >3 lịch (N≥1)", "PASS" if ok else "FAIL",
           more=n, total_in_header=total, n_equals_total_minus_3=total == 3 + n,
           selected=str(hdr[0]) if hdr else None,
           note="n_equals_total_minus_3 chỉ để tham khảo (기준 확인 — cần xác nhận tiêu chí: 'N = tổng − 3' suy từ "
                "'tối đa 3 mục/ô'). Biên đúng 3 lịch không có nút và biên sau tìm kiếm cần ngày cụ thể — chạy tay")


def c012(page, ctx):
    today = now_kst().date()
    page.get_by_role("button", name=re.compile("오늘")).first.click()
    settle(page, 900)
    hdr = selected_header(page)
    if not hdr:
        return record("012", "Danh sách dưới lịch", "BLOCKED", reason="không đọc được tiêu đề danh sách (YYYY.MM.DD (thứ))")
    body = page.inner_text("body")
    wd_ok = hdr[1] == WEEKDAYS[(today.weekday() + 1) % 7]
    cols = [c for c in ("구분", "제목", "상세") if c not in body]
    ss(page, "C012_01_today_list")
    record("012", "Tiêu đề: ngày · thứ đúng · 'tổng số'; hôm nay có chữ 오늘; có cột 구분/제목/상세",
           "PASS" if hdr[0] == today and wd_ok and "오늘" in body and not cols else "FAIL",
           header=hdr[2][:50], date_ok=hdr[0] == today, weekday_ok=wd_ok, today_label="오늘" in body,
           missing_columns=cols,
           note="Cột trong Figma ghi '구분 / 제목 / 상세 이동'; 'gồm cả mục bị ẩn trên lịch' và đổi ngày khác chạy tay")


def c013(page, ctx):
    box = search_box(page)
    if box.count() == 0:
        return record("013", "Ngày không có lịch", "BLOCKED", reason="không thấy ô tìm tiêu đề")
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 1200)
    body = page.inner_text("body")
    ss(page, "C013_01_empty_state")
    msg = "해당 날짜의 업무 및 회의 일정이 없습니다" in body
    hdr = selected_header(page)
    zero = bool(hdr and re.search(r"0\s*건", hdr[2]))
    record("013", "Từ khoá lạ: giữ danh sách + tiêu đề ngày · 0건 + thông báo trống",
           "PASS" if msg and hdr and zero else "FAIL", empty_message=msg, header_zero=zero,
           header=hdr[2][:50] if hdr else None,
           note="Viền chọn ngày và 'tháng trống vẫn giữ cấu trúc' xem ảnh C013_01")
    box.first.fill("")


def c014(page, ctx):
    before_chips = chip_titles(page)
    opts = open_dropdown_options(page, "구분")
    ss(page, "C014_01_type_dropdown")
    if not opts:
        page.keyboard.press("Escape")
        return record("014", "Bộ lọc 구분", "BLOCKED", reason="không mở được dropdown (nút có chữ '구분')")
    miss = [o for o in TYPE_OPTIONS if not any(o in x for x in opts)]
    record("014", "Dropdown 구분 đủ 5 giá trị", "PASS" if not miss else "FAIL", options=opts[:20], missing=miss)
    try:
        pick_option(page, "임원회의")
        page.wait_for_timeout(600)
    except Exception as e:  # noqa: BLE001
        page.keyboard.press("Escape")
        return record("014", "Chọn 임원회의", "BLOCKED", err=str(e)[:150], options=opts[:20])
    after_chips = chip_titles(page)
    if not before_chips:  # [] == [] là PASS giả: không có lịch nào thì 'chưa đổi' chưa được kiểm
        record("014", "Chọn xong chưa bấm 조회 thì kết quả chưa đổi", "BLOCKED",
               reason="tháng hiện tại không đọc được lịch nào trên calendar — thiếu dữ liệu hoặc selector chip sai")
    else:
        record("014", "Chọn xong chưa bấm 조회 thì kết quả chưa đổi", "PASS" if after_chips == before_chips else "FAIL",
               chips_before=len(before_chips), chips_after=len(after_chips))
    page.get_by_role("button", name=re.compile(r"^\s*조회\s*$")).first.click()
    settle(page, 1200)
    ss(page, "C014_02_after_search")
    record("014", "Sau 조회", "SKIP", note="Sau 조회 chỉ hiện họp BLĐ: nhìn ảnh C014_02 (màu #CCFBF1) — chưa tự xác nhận")


def c015(page, ctx):
    box = search_box(page)
    chips = chip_titles(page)
    # bỏ phần nhãn loại ở đầu chuỗi để lấy tiêu đề
    titles = [t for t in (c.split(" ", 1)[-1] for c in chips) if len(t.strip()) >= 2]
    if box.count() == 0 or not titles:
        return record("015", "Tìm theo tiêu đề", "BLOCKED", reason="không có ô tìm hoặc không đọc được tiêu đề lịch", chips=len(chips))
    kw = titles[0].strip()[:2]
    box.first.fill(kw)
    box.first.press("Enter")
    settle(page, 1200)
    after = [c.split(" ", 1)[-1] for c in chip_titles(page)]
    bad = [t for t in after if kw not in t]
    ss(page, "C015_01_keyword")
    record("015", "Từ khoá lấy từ một lịch có thật -> các lịch còn lại đều chứa từ khoá", "PASS" if after and not bad else "FAIL",
           keyword=kw, shown=len(after), not_containing=bad[:3],
           note="Selector chip lịch dựa vào nhãn loại (내 업무/협업 업무/회의록/임원회의); nếu sai ca sẽ BLOCKED/FAIL giả — xem ảnh")
    box.first.fill("")


def c016(page, ctx):
    t = now_kst().date()
    box = search_box(page)
    if box.count() == 0:  # không có ô tìm thì 'bỏ từ khoá' đúng vô điều kiện
        return record("016", "초기화", "BLOCKED", reason="không thấy ô tìm tiêu đề")
    if not click_nav(page, "next"):  # không chuyển được tháng thì 'về tháng hiện tại' đúng vô điều kiện
        return record("016", "초기화", "BLOCKED", reason="không thấy nút Sau (다음) để đổi tháng trước khi reset")
    box.first.fill("ZZ_QA_AI_9876")
    reset = page.get_by_role("button", name=re.compile("초기화"))
    if reset.count() == 0:
        return record("016", "초기화", "BLOCKED", reason="không thấy nút 초기화")
    reset.first.click()
    settle(page, 1200)
    hdr = selected_header(page)
    ss(page, "C016_01_after_reset")
    month, kw = get_month(page), box.first.input_value()
    ok = month == (t.year, t.month) and kw == "" and bool(hdr and hdr[0] == t)
    record("016", "초기화: về tháng hiện tại, bỏ từ khoá, chọn hôm nay", "PASS" if ok else "FAIL",
           month=month, keyword_value=kw, selected=str(hdr[0]) if hdr else None,
           note="Loại về 전체 chỉ kiểm bằng mắt (ảnh C016_01)")


def c017(page, ctx):
    chip = chip_labels(page).first
    if chip.count() == 0:
        return record("017", "Click lịch -> màn gốc", "BLOCKED", reason="không tìm thấy lịch nào để click")
    before = page.url
    chip.click()
    settle(page, 1200)
    ss(page, "C017_01_after_click")
    moved = page.url != before
    record("017", "Click một lịch trên calendar -> chuyển sang màn gốc", "PASS" if moved else "FAIL",
           from_url=before, to_url=page.url,
           note="Đúng loại màn (task/biên bản/Họp BLĐ) và dòng ở danh sách dưới cùng dẫn về 1 nguồn: chạy tay")


def c025(page, ctx):
    ym = get_month(page)
    if ym is None:
        return record("025", "Chuyển tháng qua năm", "BLOCKED", reason="không đọc được tháng")
    for _ in range((12 - ym[1]) + 1):
        if not click_nav(page, "next"):
            return record("025", "Chuyển tháng qua năm", "BLOCKED", reason="không thấy nút Sau")
    fw = get_month(page)
    ss(page, "C025_01_next_year")
    ok_fw = fw == (ym[0] + 1, 1)
    if not click_nav(page, "prev"):
        return record("025", "Chuyển tháng qua năm", "BLOCKED", reason="không thấy nút Trước")
    bw = get_month(page)
    record("025", "Tháng 12 → Sau = tháng 1 năm sau; tháng 1 → Trước = tháng 12 năm trước",
           "PASS" if ok_fw and bw == (ym[0], 12) else "FAIL", start=ym, after_forward=fw, after_back=bw,
           note="Dữ liệu của tháng mới đúng: chạy tay")


def c027(page, ctx):
    cells = day_cells(page)
    today_btn = page.get_by_role("button", name=re.compile("오늘"))
    if cells.count() < 28 or today_btn.count() == 0:
        return record("027", "Nút 오늘 ở tháng hiện tại", "BLOCKED", reason="thiếu ô ngày hoặc nút 오늘", cells=cells.count())
    t = now_kst().date()
    cells.nth(min(18, cells.count() - 1)).click()
    settle(page, 600)
    other = selected_header(page)
    if not other or other[0] == t:  # vẫn đang ở hôm nay thì bấm 오늘 không chứng minh gì
        return record("027", "Nút 오늘 ở tháng hiện tại", "BLOCKED",
                      reason="không chọn được một ngày khác hôm nay trước khi bấm 오늘",
                      before=str(other[0]) if other else None)
    today_btn.first.click()
    settle(page, 900)
    hdr = selected_header(page)
    record("027", "Đang chọn ngày khác -> bấm 오늘 -> chọn lại hôm nay, danh sách đổi", "PASS" if hdr and hdr[0] == t else "FAIL",
           before=str(other[0]), after=str(hdr[0]) if hdr else None,
           note="Giữ loại + từ khoá: chạy tay")


CASES = [("001", c001), ("004", c004), ("005", c005), ("006", c006), ("010", c010), ("012", c012),
         ("013", c013), ("014", c014), ("015", c015), ("016", c016), ("017", c017), ("025", c025), ("027", c027),
         ("029", c029)]

if __name__ == "__main__":
    R.main(CASES, open_screen)
