"""HSERP-1119 — 홈 / 통합 대시보드 (Trang chủ / Dashboard, TMS/IWS, IWS-TMS-002) — script test tự động (BẢN NHÁP do batch sinh).

Sinh từ testcase: Google Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1119 (002)`
(TC_HOME_001 … TC_HOME_028), qua evidence/testcases.json.
Khung chung (đăng nhập tự động bằng .env + đăng nhập lại khi token hết hạn, record, ảnh, video, results.json,
--list-cases…) ở common/tms_runner.py; file này chỉ có phần riêng của màn (theo mẫu screens/HSERP-1128).

PHẠM VI — đọc trước khi tin kết quả
- Mọi ca tự động ở đây CHỈ ĐỌC (không tạo/sửa/xoá dữ liệu, không có ca ghi):
    001 (UI tổng thể), 003 (ngày tham chiếu/giờ cập nhật), 004 (nút Làm mới, chỉ phần UI),
    013 (chọn thẻ / bỏ điều kiện), 014 (UI danh sách), 015 (sắp xếp, nếu có dữ liệu),
    016 (phân trang, cần >5 mục), 017 (kết quả trống, cần thẻ có 0 mục),
    018 (click dòng → màn gốc, bước 4 không có nút xử lý), 019 (lịch hôm nay, chỉ UI),
    020 (liên kết "주요 일정 전체 보기"), 024 (thẻ nộp báo cáo, chỉ định dạng).
- Không tự động (SKIP + lý do): các ca cần ghi dữ liệu, nhiều vai trò/tài khoản, chuẩn bị dữ liệu mẫu,
  giả lập mạng/API, đổi giờ máy, hoặc đang chờ trả lời (005).
- CHỐNG PASS GIẢ: không đọc được dữ liệu / rỗng / None => BLOCKED, không PASS. Ngày tính theo ngày chạy (KST).
- Ca phụ thuộc DỮ LIỆU CÓ SẴN của tài khoản test; thiếu dữ liệu => BLOCKED kèm lý do, KHÔNG phải FAIL.
- Selector dựa trên nhãn tiếng Hàn trong testcase; khối '내가 처리할 항목' đã dò DOM 2026-11-29, phần còn lại
  CHƯA đối chiếu DOM thật (xem `evidence/gen/summary.md`). Lỗi selector => BLOCKED.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1119/test_hserp1119.py [--cases 001,003] [--account TRANG] [--headless]
                                                        [--evidence per-case] [--manual-login] [--path /dashboard]
    python -X utf8 screens/HSERP-1119/test_hserp1119.py --list-cases
KẾT QUẢ: screens/HSERP-1119/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import BASE, KST, Runner, card_values, now_kst, settle  # noqa: E402

HOME_PATHS = ["/", "/home", "/dashboard"]
CARDS = ["내 미완료 업무", "오늘 마감", "보고 처리"]
TABS = ["전체", "내 업무", "협업 업무", "보고"]
LIST_COLS = ["유형", "제목", "필요한 처리", "기한", "현재 상태"]
LIST_TITLE = "내가 처리할 항목"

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

R = Runner("HSERP-1119", prefix="TC_HOME_", file=__file__, title="홈 / 통합 대시보드", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def is_dashboard(page) -> bool:
    try:
        body = page.inner_text("body")
    except Exception:  # noqa: BLE001
        return False
    return sum(1 for c in CARDS if c in body) >= 2


def open_screen(page, args) -> bool:
    """Vào Dashboard: --path nếu có → menu '홈' → các route thường gặp. Đã vào = thấy ≥2/3 thẻ."""
    try:
        if args.path:
            page.goto(BASE + args.path, wait_until="domcontentloaded")
            settle(page)
            return is_dashboard(page)
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 300)
        try:
            page.get_by_text(re.compile(r"^\s*(홈|통합 대시보드|홈\s*/\s*통합 대시보드)\s*$")).first.click(timeout=3000)
            settle(page)
            if is_dashboard(page):
                return True
        except Exception:  # noqa: BLE001
            pass
        for p in HOME_PATHS:
            page.goto(BASE + p, wait_until="domcontentloaded")
            settle(page)
            if is_dashboard(page):
                return True
        return False
    except Exception:  # noqa: BLE001
        return False


def body_text(page) -> str:
    return page.inner_text("body")


def total_result(page):
    """Số trong '전체 결과 N건' của danh sách xử lý; None nếu không thấy."""
    m = re.search(r"전체\s*결과\s*([\d,]+)\s*건", body_text(page))
    return int(m.group(1).replace(",", "")) if m else None


def list_section(page):
    return page.locator("section").filter(has=page.locator("h3", has_text=LIST_TITLE)).first


def list_rows(page) -> list[list[str]]:
    """Dòng của danh sách '내가 처리할 항목' (bảng là CSS grid; không có <table>).
    Đã dò DOM 2026-11-29: mỗi dòng là <a class="grid grid-cols-[112px_...]" href="/dashboard?task=N"> trong <section>
    có <h3>내가 처리할 항목</h3>; ô: 유형 · 제목 · 필요한 처리 · 기한 · 현재 상태 · 상세."""
    return page.evaluate("""(title) => {
        const sec = [...document.querySelectorAll('section')].find(s => (s.querySelector('h3') || {}).innerText === title);
        if (!sec) return [];
        return [...sec.querySelectorAll('a[class*="grid-cols-[112px"]')].map(a => [...a.children].map(c => c.innerText.trim()));
    }""", LIST_TITLE)


def list_section_buttons(page) -> list[str]:
    return page.evaluate("""(title) => {
        const sec = [...document.querySelectorAll('section')].find(s => (s.querySelector('h3') || {}).innerText === title);
        return sec ? [...sec.querySelectorAll('button')].map(b => (b.getAttribute('aria-label') || '') + '|' + b.innerText.trim() + '|' + b.disabled) : [];
    }""", LIST_TITLE)


def click_text(page, text: str, exact: bool = True) -> bool:
    try:
        page.get_by_text(text, exact=exact).first.click(timeout=3000)
        return True
    except Exception:  # noqa: BLE001
        return False


def updated_stamp(page):
    """Chuỗi '마지막 갱신 YYYY.MM.DD HH:MM' (None nếu không thấy)."""
    m = re.search(r"마지막\s*갱신\s*[\d.]+\s+\d{2}:\d{2}", body_text(page))
    return m.group(0) if m else None


# ---------------------------------------------------------------- ca

def c001(page, ctx):
    body = body_text(page)
    ss(page, "C001_01_overview")
    need = {"tiêu đề/ngày tham chiếu": "기준", "giờ cập nhật": "마지막 갱신", "làm mới": "새로고침",
            "đăng ký công việc": "업무 등록", "danh sách xử lý": LIST_TITLE, "lịch hôm nay": "오늘 일정"}
    missing = [k for k, v in need.items() if v not in body]
    cards_missing = [c for c in CARDS if c not in body]
    if len(cards_missing) == len(CARDS):
        return record("001", "UI tổng thể Dashboard", "BLOCKED", reason="không thấy 3 thẻ — kiểm tra menu/selector (chưa đối chiếu DOM thật)")
    ok = not missing and not cards_missing
    record("001", "UI tổng thể: tiêu đề, ngày, giờ cập nhật, 새로고침, + 업무 등록, 3 thẻ, danh sách, 오늘 일정",
           "PASS" if ok else "FAIL", missing=missing, cards_missing=cards_missing, cards=card_values(page, CARDS),
           note="Bước 1 và 4 (chuẩn bị mẫu, đối chiếu menu gốc) và 'đúng Figma' chạy tay — xem ảnh C001_01")


def c003(page, ctx):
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


def c004(page, ctx):
    btn = page.get_by_role("button", name=re.compile("새로고침"))
    if btn.count() == 0:
        return record("004", "Làm mới", "BLOCKED", reason="không thấy nút '새로고침'")
    sel = next((c for c in ("오늘 마감", "보고 처리") if click_text(page, c, exact=False)), "")
    settle(page, 300)
    before_txt = updated_stamp(page)
    before_total = total_result(page)
    # '마지막 갱신' chỉ hiện tới PHÚT (HH:MM) — ràng buộc định dạng hiển thị, không phải yêu cầu nghiệp vụ.
    # Phải sang phút mới (KST) thì giờ cập nhật mới đổi được; chờ tới mốc phút kế + 2s (≤62s, trước đây chờ cứng 61s).
    page.wait_for_timeout((62 - now_kst().second) * 1000)
    btn.first.click()
    settle(page, 500)
    after_txt = updated_stamp(page)
    after_total = total_result(page)
    ss(page, "C004_01_after_refresh")
    if not before_txt or not after_txt:
        return record("004", "Làm mới", "BLOCKED", reason="không đọc được '마지막 갱신' trước/sau khi bấm")
    if not sel or before_total is None or after_total is None:  # None == None sẽ cho 'giữ điều kiện' PASS giả
        return record("004", "Làm mới", "BLOCKED",
                      reason="không chọn được thẻ hoặc không đọc được '전체 결과 N건' — chưa kiểm được 'giữ điều kiện'",
                      selected_card=sel, total_before=before_total, total_after=after_total,
                      updated_before=before_txt, updated_after=after_txt)
    changed = before_txt != after_txt
    kept_total = after_total == before_total
    record("004", "Bấm 새로고침: giữ điều kiện đang chọn, giờ cập nhật đổi", "PASS" if changed and kept_total else "FAIL",
           selected_card=sel, updated_before=before_txt, updated_after=after_txt,
           total_before=before_total, total_after=after_total,
           note="Chỉ kiểm phần UI (bước 1, 3). Bước 2 (đổi dữ liệu ở tab khác) chạy tay; "
                "giữ điều kiện đo qua 'tổng kết quả' nên kém chắc chắn")


def c013(page, ctx):
    if not click_text(page, "오늘 마감", exact=False):
        return record("013", "Chọn thẻ / bỏ điều kiện", "BLOCKED", reason="không bấm được thẻ '오늘 마감'")
    settle(page, 300)
    t1 = total_result(page)
    ss(page, "C013_01_card_selected")
    has_clear = "조건 해제" in body_text(page)
    second = click_text(page, "보고 처리", exact=False)
    settle(page, 300)
    t2 = total_result(page)
    ss(page, "C013_02_second_card")
    if not has_clear:
        return record("013", "Chọn thẻ / bỏ điều kiện", "FAIL", reason="không thấy nút '조건 해제' sau khi chọn thẻ",
                      total_card1=t1, total_card2=t2)
    cleared = click_text(page, "조건 해제", exact=False)
    settle(page, 300)
    ss(page, "C013_03_cleared")
    if not second or not cleared:
        return record("013", "Chọn thẻ / bỏ điều kiện", "BLOCKED",
                      reason="không bấm được thẻ '보고 처리'" if not second else "không bấm được '조건 해제'",
                      total_card1=t1, total_card2=t2)
    gone = "조건 해제" not in body_text(page)
    record("013", "Chọn thẻ → hiện 조건 해제; chọn thẻ khác thay điều kiện; bỏ → hết điều kiện",
           "PASS" if gone else "FAIL", total_after_card1=t1, total_after_card2=t2, clear_gone=gone,
           note="Highlight, về trang 1, giữ tab loại, số thẻ không đổi theo tab: xem ảnh C013_01..03, chạy tay")


def c014(page, ctx):
    body = body_text(page)
    ss(page, "C014_01_list_ui")
    if LIST_TITLE not in body:
        return record("014", "UI danh sách xử lý", "BLOCKED", reason=f"không thấy khối '{LIST_TITLE}'")
    tabs_missing = [t for t in TABS if t not in body]
    cols_missing = [c for c in LIST_COLS if c not in body]
    total = total_result(page)
    ok = not tabs_missing and not cols_missing and total is not None
    record("014", "Danh sách: 4 tab, cột Loại/Tiêu đề/Việc cần xử lý/Hạn/Trạng thái, 전체 결과 N건",
           "PASS" if ok else "FAIL", tabs_missing=tabs_missing, cols_missing=cols_missing, total=total,
           note="기준 확인: hiển thị (D+n) còn áp dụng không (sheet đang hỏi PM) — không kiểm; mặc định tab '전체' xem ảnh")


def c015(page, ctx):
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


def c016(page, ctx):
    total = total_result(page)
    if total is None or total <= 5:
        return record("016", "Phân trang 5 dòng", "BLOCKED", reason="tài khoản có ≤5 mục — cần ≥6 mục (sheet dùng 14)", total=total)
    m = re.search(r"1\s*[–-]\s*5\s*/\s*([\d,]+)\s*건", body_text(page))
    page_rows = len(list_rows(page))
    if page_rows == 0:  # 0 dòng thì '≤5 dòng/trang' đúng một cách rỗng — không được PASS
        return record("016", "Phân trang 5 dòng", "BLOCKED", reason="có 전체 결과 >5 nhưng không đọc được dòng nào (selector list_rows)",
                      total=total)
    sec = list_section(page)
    nxt = sec.get_by_role("button", name=re.compile("다음"))
    prev = sec.get_by_role("button", name=re.compile("이전"))
    if nxt.count() == 0 or prev.count() == 0:
        return record("016", "Phân trang 5 dòng", "BLOCKED", reason="không thấy nút '다음'/'이전' trong khối danh sách",
                      total=total, buttons=list_section_buttons(page)[:15])
    prev_disabled = prev.first.is_disabled()
    expect_pages = -(-total // 5)
    pages = 1
    while not nxt.first.is_disabled() and pages < expect_pages + 2:
        nxt.first.click()
        settle(page, 300)
        pages += 1
    last_disabled = nxt.first.is_disabled()
    ss(page, "C016_01_last_page")
    ok = bool(m) and page_rows <= 5 and prev_disabled and last_disabled and pages == expect_pages
    record("016", "Mỗi trang 5 dòng; '1–5 / N건'; Trước disable ở trang 1, Tiếp disable ở trang cuối",
           "PASS" if ok else "FAIL", total=total, range_text_found=bool(m), rows_page1=page_rows,
           prev_disabled_p1=prev_disabled, next_disabled_last=last_disabled, pages=pages, expected_pages=expect_pages,
           note="Giữ điều kiện/thứ tự khi chuyển trang chạy tay")


def c017(page, ctx):
    msg = "현재 조건에 해당하는 처리 항목이 없습니다"
    found, tried = "", []
    for t in ("오늘 마감", "내 미완료 업무", "보고 처리"):  # thẻ là <button aria-pressed>; 오늘 마감 = 0 trên tài khoản hien
        try:
            page.locator("button[aria-pressed]").filter(has_text=t).first.click(timeout=3000)
        except Exception:  # noqa: BLE001
            continue
        tried.append(t)
        settle(page, 300)
        if msg in body_text(page):
            found = t
            break
    ss(page, "C017_01_empty")
    if not found:
        sec_txt = list_section(page).inner_text() if list_section(page).count() else ""
        return record("017", "Kết quả trống", "BLOCKED",
                      reason=f"không thấy câu thông báo trống ở thẻ nào đã thử ({', '.join(tried) or 'không bấm được thẻ nào'}) "
                             "— thiếu dữ liệu thẻ 0 mục",
                      list_text_tail=sec_txt[-300:], total=total_result(page))
    record("017", "Thẻ không có dữ liệu → câu '현재 조건에 해당하는 처리 항목이 없습니다.'", "PASS", selected=found,
           note="Đã dùng điều kiện tự tìm được; chỉ kiểm có câu thông báo")


def c018(page, ctx):
    rows = list_rows(page)
    if not rows:
        return record("018", "Click dòng → màn gốc", "BLOCKED", reason="không có dòng nào trong danh sách xử lý")
    btns = page.get_by_role("button").all_inner_texts()
    direct = [b for b in btns if re.search(r"삭제|상태 변경|검토 완료|승인|반려", b)]
    before = page.url
    try:
        page.locator('section a[class*="grid-cols-[112px"]').first.click(timeout=4000)
    except Exception:  # noqa: BLE001
        return record("018", "Click dòng → màn gốc", "BLOCKED", reason="không bấm được dòng đầu tiên", first_row=rows[0][:3])
    settle(page)
    moved = page.url != before
    ss(page, "C018_01_after_row_click")
    url_after = page.url.replace(BASE, "")
    page.go_back()
    settle(page)
    record("018", "Click dòng đầu → URL đổi sang chi tiết (?task=N); Dashboard không có nút duyệt/xóa/đổi trạng thái",
           "PASS" if moved and not direct else "FAIL", url_after=url_after, first_row=rows[0][:3], direct_buttons=direct[:5],
           note="기준 확인: dòng task mở '/dashboard?task=N' (vẫn trên route dashboard, xem ảnh C018_01 là drawer hay màn gốc). "
                "Báo cáo nộp/duyệt và Chi tiết = click dòng chạy tay")


def c019(page, ctx):
    body = body_text(page)
    if "오늘 일정" not in body:
        return record("019", "Lịch hôm nay", "BLOCKED", reason="không thấy khu vực '오늘 일정'")
    sched = body.split("오늘 일정", 1)[1]  # chỉ xét phần từ tiêu đề '오늘 일정' trở xuống, không lẫn cột của danh sách xử lý
    m = re.search(r"^[\s\S]{0,80}?전체\s*([\d,]+)\s*건", sched)
    empty = "오늘 등록된 업무 및 회의 일정이 없습니다" in body
    ss(page, "C019_01_today_schedule")
    if empty:
        return record("019", "Lịch hôm nay", "BLOCKED", reason="tài khoản không có lịch hôm nay — thiếu dữ liệu để kiểm cột/thứ tự/giới hạn 5", empty_message_seen=True)
    n = int(m.group(1).replace(",", "")) if m else None
    cols_missing = [c for c in ("구분", "제목", "상세") if c not in sched[:600]]
    no_time_place = not re.search(r"장소|\d{2}:\d{2}\s*[-~]", sched[:600])
    record("019", "Lịch hôm nay: có 전체 N건, cột Loại/Tiêu đề/Chi tiết, không hiện giờ/địa điểm",
           "PASS" if n is not None and not cols_missing and no_time_place else "FAIL", total=n, cols_missing=cols_missing,
           no_time_place=no_time_place,
           note="Thứ tự Công việc→Cuộc họp, tối đa 5 dòng, click Chi tiết mở đúng màn chạy tay; "
                "기준 확인: cuộc họp mở màn nào (sheet đang hỏi)")


def c020(page, ctx):
    link = page.get_by_text("주요 일정 전체 보기", exact=False)
    if link.count() == 0:
        return record("020", "Xem toàn bộ lịch", "BLOCKED", reason="không thấy liên kết '주요 일정 전체 보기' (có thể chỉ hiện khi lịch trống)")
    before = page.url
    link.first.click()
    settle(page)
    ss(page, "C020_01_major_schedule")
    moved = page.url != before
    record("020", "Click '주요 일정 전체 보기' → màn Lịch chính", "PASS" if moved else "FAIL", url_after=page.url.replace(BASE, ""),
           note="기준 확인: mô tả còn nhắc 'lịch tuần' trong khi design là '오늘 일정'. Chỉ kiểm URL đổi — route đích "
                "đúng màn 주요 일정 xem ảnh C020_01. Chọn sẵn hôm nay và câu lịch trống chạy tay")


def c024(page, ctx):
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


CASES = [("001", c001), ("003", c003), ("004", c004), ("013", c013), ("014", c014), ("015", c015),
         ("016", c016), ("017", c017), ("018", c018), ("019", c019), ("020", c020), ("024", c024)]

if __name__ == "__main__":
    R.main(CASES, open_screen)
