"""HSERP-1133 — 회의록 관리 / Quản lý biên bản họp (TMS/IWS, IWS-TMS-016) — script test tự động.

Sinh từ testcase: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1133 (016)` (TC_MTG_001 … TC_MTG_043).
Khung chung (đăng nhập tự động bằng .env + đăng nhập lại, record, ảnh, video, results.json/progress.json,
--list-cases, --evidence per-case…) ở common/tms_runner.py; file này chỉ có phần riêng của màn.
Runner mở lại màn danh sách trước MỖI ca (open_screen), nên mỗi hàm ca tự đứng được (ca form tự bấm '+ 회의록 작성').

PHẠM VI — đọc trước khi tin kết quả
- Tự động, chỉ đọc (luôn chạy):
    001, 002, 003, 010, 013, 014 (danh sách / bộ lọc / mở form mới)
    015, 017, 018, 019, 020 (UI + giới hạn nhập trên form "회의록 작성", KHÔNG bấm lưu)
- Tự động, chỉ chạy khi có --allow-create (write):
    016 (bấm 저장 với tên trống để xem có bị chặn không — nếu app không chặn sẽ sinh biên bản KHÔNG có tiền tố [QA-AI])
    039 (임시저장 một biên bản [QA-AI] -> trạng thái 작성중). Biên bản đã tạo ghi vào results.json -> "created_minutes".
- Không tự động (SKIP + lý do): 004-008, 042, 043 (cần nhiều tài khoản / PENDING), 009, 011, 012 (spec/UI chưa chốt),
  021-038, 040, 041 (cần chọn người, popup báo cáo, nhiệm vụ, tệp, bình luận…).
- Bản chạy tay Round 1 của sheet đã ghi TC_MTG_001 = FAIL ("Thiếu phần search theo tuần"). Script kiểm có bộ chọn
  tuần hay không bằng text — nếu app đã sửa, ca sẽ PASS; nếu vẫn thiếu thì FAIL đúng như sheet.
- CHỐNG PASS GIẢ: không đọc được dữ liệu / rỗng / None => BLOCKED, không PASS. Ngày tính theo KST ngày chạy.
- Selector dựa trên nhãn tiếng Hàn trong testcase, CHƯA đối chiếu đủ DOM thật (bảng đọc bằng thead/tbody/[role=row];
  màn 1128 cùng app dùng CSS grid bằng div). Lỗi selector => BLOCKED (không phải FAIL).

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1133/test_hserp1133.py [--cases 001,015] [--account TRANG] [--headless]
                                                        [--evidence per-case] [--manual-login] [--path /route]
                                                        [--allow-create]
KẾT QUẢ: screens/HSERP-1133/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import (DATE_RE, QA_PREFIX, Runner, mark_existing, new_text, now_kst,  # noqa: E402
                        open_dropdown_options, open_menu, open_route, pick_option, settle, total_count, worst)

MENU_GROUP = "보고 / 회의"
MENU_LABEL = "회의록 관리"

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

R = Runner("HSERP-1133", prefix="TC_MTG_", file=__file__, title="회의록 관리", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_screen(page, args) -> bool:
    """Mỗi ca bắt đầu từ danh sách biên bản: route nếu có --path, không thì bấm menu."""
    if args.path:
        return open_route(page, args.path, MENU_LABEL)
    return open_menu(page, MENU_GROUP, MENU_LABEL)


def table_data(page) -> dict:
    """Bản nháp: đọc bảng theo thead/tbody/[role=row] (CHƯA đối chiếu DOM thật)."""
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
        except Exception:  # noqa: BLE001
            continue
    return None


def type_len(loc, n: int) -> int:
    """Gõ n ký tự rồi trả độ dài giá trị thực tế (kiểm giới hạn nhập)."""
    loc.click()
    loc.fill("")
    loc.fill("가" * n)
    return len(loc.input_value())


def open_new_form(page) -> bool:
    """Từ danh sách bấm '+ 회의록 작성'; True nếu thấy form soạn (có nút 임시저장)."""
    try:
        page.get_by_role("button", name=re.compile("회의록 작성")).first.click()
        settle(page)
        return page.get_by_text("임시저장").count() > 0
    except Exception:  # noqa: BLE001
        return False


def click_search(page) -> None:
    btn = page.get_by_role("button", name=re.compile(r"^\s*조회\s*$"))
    if btn.count():
        btn.first.click()
    settle(page)


# ---------------------------------------------------------------- ca danh sách (chỉ đọc)

def c001(page, ctx):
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


def c002(page, ctx):
    td = table_data(page)
    if not td["hs"]:
        return record("002", "Tiêu đề cột", "BLOCKED", reason="không đọc được thead/columnheader")
    cols = ["회의명", "회의 일자", "작성자", "참석자", "작성 상태", "지시사항 수", "연결 업무 수"]
    miss = [c for c in cols if col(td, c) < 0]
    btn = page.get_by_role("button", name=re.compile("미리보기")).count() > 0 or page.get_by_text("미리보기").count() > 0
    record("002", "7 cột + nút 미리보기", "PASS" if not miss and btn else "FAIL",
           headers=td["hs"], missing=miss, preview_button=btn)


def c003(page, ctx):
    """Hover '{Tên} 외 N명' -> Tooltip MỚI hiện ra có tiêu đề '참석자 {n}명' với n = 1 + N."""
    pat = re.compile(r"(\S+)\s외\s*(\d+)명")
    m = pat.search(page.inner_text("body"))
    if not m:
        return record("003", "Tooltip người tham dự", "BLOCKED", reason="không có dòng 'X 외 N명'")
    expected_n = int(m.group(2)) + 1
    mark_existing(page)
    page.get_by_text(pat).first.hover()
    page.wait_for_timeout(800)  # tooltip có độ trễ
    txt = new_text(page)
    ss(page, "C003_01_tooltip")
    if not txt:
        return record("003", "Tooltip người tham dự", "BLOCKED", text=m.group(0),
                      reason="không có nội dung mới hiện ra sau hover (tooltip không hiện hoặc hover trượt) — xem ảnh")
    flat = txt.replace(" | ", " ")
    h = re.search(r"참석자\s*(\d+)명", flat)
    ok = bool(h) and int(h.group(1)) == expected_n
    record("003", "Hover cột 참석자 -> Tooltip '참석자 {n}명' (n = 1 + N)", "PASS" if ok else "FAIL",
           text=m.group(0), expected_people=expected_n, title_found=h.group(0) if h else "", tooltip_text=txt[:160],
           note="Avatar + 'Tên (tổ chức)' xem ảnh C003_01. Nếu tooltip ghi '참석자 (n)명' (có ngoặc) thì ca FAIL theo "
                "đúng chữ spec — 기준 확인 với PM")


def c010(page, ctx):
    box = page.get_by_placeholder(re.compile("회의명"))
    if box.count() == 0:
        return record("010", "Tìm theo tên họp", "BLOCKED", reason="không thấy ô 회의명 검색")
    before = total_count(page)
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 800)
    none_cnt = total_count(page)
    ss(page, "C010_01_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page, 800)
    after = total_count(page)
    if before is None or none_cnt is None or after is None:  # None == None sẽ thành PASS giả
        return record("010", "Tìm theo tên họp", "BLOCKED", reason="không đọc được '총 N건'",
                      before=before, no_match=none_cnt, after_clear=after)
    record("010", "Tìm tên không khớp -> 0; xoá -> trở lại", "PASS" if none_cnt == 0 and after == before else "FAIL",
           before=before, no_match=none_cnt, after_clear=after,
           note="Tìm theo người soạn/tham dự/tham chiếu: Figma chỉ ghi '회의명 검색' → chờ PM, ca này chỉ kiểm tên họp")


def c013(page, ctx):
    """Lọc 작성 상태: chọn lần lượt 작성중 / 작성완료 -> chỉ hiện biên bản đúng trạng thái. Dropdown của app không dùng
    role=option -> open_dropdown_options/pick_option; mỗi giá trị mở lại màn (nút dropdown đổi tên sau khi chọn)."""
    opts = open_dropdown_options(page, "작성 상태")
    ss(page, "C013_01_status_dropdown")
    targets = {v: next((o for o in opts if v in o), None) for v in ("작성중", "작성완료")}
    missing_opts = [v for v, o in targets.items() if o is None]
    targets = {v: o for v, o in targets.items() if o}
    if not targets:
        page.keyboard.press("Escape")
        return record("013", "Bộ lọc 작성 상태", "BLOCKED", reason="không mở được dropdown / không thấy 작성중, 작성완료",
                      options=opts[:20])
    bad, counts = {}, {}
    for i, (v, o) in enumerate(targets.items()):
        try:
            if i > 0:
                if not open_screen(page, ctx["args"]) or not open_dropdown_options(page, "작성 상태"):
                    bad[v] = "không mở lại được màn/dropdown"
                    continue
            pick_option(page, o)
            click_search(page)
            td = table_data(page)
            ci = col(td, "작성 상태")
            vals = [r[ci] for r in td["rows"] if ci >= 0 and len(r) > ci]
            counts[v] = len(vals)
            if set(vals) - {v}:
                bad[v] = sorted(set(vals))
            ss(page, f"C013_filter_{v}")
        except Exception as e:  # noqa: BLE001
            bad[v] = f"lỗi: {str(e)[:80]}"
    page.keyboard.press("Escape")
    if not bad and sum(counts.values()) == 0:  # không dòng nào để so -> lọc chưa được kiểm thật
        return record("013", "Bộ lọc 작성 상태", "BLOCKED",
                      reason="sau khi lọc không đọc được dòng nào (thiếu dữ liệu hoặc selector bảng sai)",
                      options=opts[:20], counts=counts)
    record("013", "Lọc theo 작성 상태: chỉ hiện đúng trạng thái đã chọn", "PASS" if not bad else "FAIL",
           options=opts[:20], missing_options=missing_opts, mismatches=bad, rows_checked=counts,
           note="Giá trị dropdown suy từ Figma (sheet note: 기준 확인). Bộ lọc 작성자 chưa tự động — chạy tay")


def c014(page, ctx):
    """Bước 1 click dòng -> chi tiết; bước 2 về danh sách, '+ 회의록 작성' -> form mới. MỘT kết quả (xấu nhất)."""
    s1, d1 = "BLOCKED", {}
    if not table_data(page)["rows"]:
        d1 = {"reason": "không có dòng dữ liệu (hoặc selector bảng sai)"}
    else:
        try:
            page.locator("tbody tr, [role='row']").filter(has_text=DATE_RE).first.click()
            settle(page)
            ss(page, "C014_01_detail")
            s1 = "PASS" if page.get_by_text("목록으로").count() > 0 else "FAIL"
            d1 = {"url": page.url}
        except Exception as e:  # noqa: BLE001
            d1 = {"err": str(e)[:200]}
    s2, d2 = "BLOCKED", {}
    if not open_screen(page, ctx["args"]):
        d2 = {"reason": "không quay lại được danh sách"}
    else:
        try:
            page.get_by_role("button", name=re.compile("회의록 작성")).first.click()
            settle(page)
            ss(page, "C014_02_new_form")
            s2 = "PASS" if page.get_by_text("회의록 작성").count() > 0 and page.get_by_text("임시저장").count() > 0 else "FAIL"
            d2 = {"url": page.url}
        except Exception as e:  # noqa: BLE001
            d2 = {"err": str(e)[:200]}
    record("014", "Click dòng -> chi tiết; '+ 회의록 작성' -> form soạn mới", worst(s1, s2),
           step1={"status": s1, **d1}, step2={"status": s2, **d2})


# ---------------------------------------------------------------- ca form soạn mới

def c015(page, ctx):
    if not open_new_form(page):
        return record("015", "Form soạn biên bản", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    body = page.inner_text("body")
    ss(page, "C015_01_new_form")
    btns = [t for t in ("목록으로", "미리보기", "임시저장", "저장") if t not in body]
    areas = [t for t in ("회의 기본정보", "연결 정보", "회의록", "액션 아이템", "첨부파일") if t not in body]
    record("015", "Form soạn: nút đầu trang + 5 khu vực", "PASS" if not btns and not areas else "FAIL",
           missing_buttons=btns, missing_areas=areas, note="Khu vực 댓글/활동이력 và thứ tự 01-05 xem ảnh C015_01")


def c016(page, ctx):
    """Có bấm 저장 thật với tên trống -> ca write (chỉ khi --allow-create). Đối chiếu '총 N건' trước/sau để biết app có lỡ
    lưu biên bản trống không (không chỉ tin URL không đổi)."""
    total_before = total_count(page)
    if not open_new_form(page):
        return record("016", "회의명 bắt buộc", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    body = page.inner_text("body")
    name_f = field(page, "회의명")
    if name_f is None:
        return record("016", "회의명 bắt buộc", "BLOCKED", reason="không thấy ô 회의명")
    ph = name_f.get_attribute("placeholder")
    has_star = bool(re.search(r"회의명\s*\*|\*\s*회의명", body))
    name_f.fill("")
    before_url = page.url
    page.get_by_role("button", name=re.compile(r"^\s*저장\s*$")).first.click()
    page.wait_for_timeout(800)
    stayed = page.url == before_url and page.get_by_text("임시저장").count() > 0
    ss(page, "C016_01_save_empty")
    total_after = total_count(page) if open_screen(page, ctx["args"]) else None
    saved_new = total_before is not None and total_after is not None and total_after > total_before
    blocked = stayed and not saved_new
    ok = bool(ph and "회의명을 입력하세요" in ph) and has_star and blocked
    record("016", "회의명 bắt buộc: dấu (*), placeholder, lưu trống bị chặn", "PASS" if ok else "FAIL",
           placeholder=ph, has_star=has_star, stayed_on_form=stayed, save_blocked=blocked,
           total_before=total_before, total_after=total_after,
           note=("Không đối chiếu được '총 N건' trước/sau — save_blocked chỉ dựa vào URL/form. "
                 if total_before is None or total_after is None else "") +
                "Nếu save_blocked=False: kiểm danh sách xem có biên bản trống (không tiền tố [QA-AI]) rồi dọn tay")


def c017(page, ctx):
    if not open_new_form(page):
        return record("017", "회의명 100 ký tự", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    name_f = field(page, "회의명")
    if name_f is None:
        return record("017", "회의명 100 ký tự", "BLOCKED", reason="không thấy ô 회의명")
    a, b = type_len(name_f, 100), type_len(name_f, 101)
    ss(page, "C017_01_name_limit")
    record("017", "회의명 tối đa 100 ký tự", "PASS" if a == 100 and b == 100 else "FAIL", len_100=a, len_101=b)


def c018(page, ctx):
    me = (ctx.get("me") or {}).get("name")
    if not me:  # không biết tên tài khoản thì không so được -> không PASS
        return record("018", "작성자 tự điền", "BLOCKED", reason="không đọc được tên tài khoản đăng nhập (/api/auth/login)")
    if not open_new_form(page):
        return record("018", "작성자 tự điền", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    who = field(page, "작성자")
    if who is None:
        return record("018", "작성자 tự điền", "BLOCKED", reason="không thấy ô 작성자 dạng input")
    ro = who.is_disabled() or who.get_attribute("readonly") is not None
    val = who.input_value()
    ss(page, "C018_01_author")
    record("018", "Ngày họp (*) + 작성자 tự điền, không sửa", "PASS" if ro and me in val else "FAIL",
           author_value=val, readonly=ro, expected_name=me,
           note="Bước chọn Datepicker, xoá ngày rồi lưu, placeholder 장소 chạy tay")


def c019(page, ctx):
    if not open_new_form(page):
        return record("019", "Ngày họp mặc định", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    date_f = field(page, "회의 일자")
    if date_f is None:
        return record("019", "Ngày họp mặc định", "BLOCKED", reason="không thấy ô 회의 일자")
    today = now_kst().strftime("%Y.%m.%d")
    val = date_f.input_value()
    ss(page, "C019_01_default_date")
    record("019", "Ngày họp mặc định = hôm nay", "PASS" if val == today else "FAIL", value=val, expected=today)


def c020(page, ctx):
    if not open_new_form(page):
        return record("020", "장소 100 ký tự", "BLOCKED", reason="không mở được form '+ 회의록 작성'")
    place = field(page, "장소")
    if place is None:
        return record("020", "장소 100 ký tự", "BLOCKED", reason="không thấy ô 장소")
    a, b = type_len(place, 100), type_len(place, 101)
    ss(page, "C020_01_place_limit")
    record("020", "장소 tối đa 100 ký tự", "PASS" if a == 100 and b == 100 else "FAIL", len_100=a, len_101=b,
           note="Bước 'để trống vẫn lưu được' cần form đầy đủ — chạy tay (TC_MTG_038)")


def c039(page, ctx):
    if not open_new_form(page):
        return record("039", "Lưu tạm -> 작성중", "BLOCKED", reason="không mở được form soạn mới")
    name_f = field(page, "회의명")
    if name_f is None:
        return record("039", "Lưu tạm", "BLOCKED", reason="không thấy ô 회의명")
    title = f"{QA_PREFIX} 1133-auto {now_kst():%m%d-%H%M%S}"
    name_f.fill(title)
    page.get_by_role("button", name=re.compile("임시저장")).first.click()
    R.meta.setdefault("created_minutes", []).append(title)
    settle(page, 1000)
    ss(page, "C039_01_after_draft_save")
    if not open_screen(page, ctx["args"]):
        return record("039", "Lưu tạm", "BLOCKED", reason="không quay lại được danh sách", title=title)
    box = page.get_by_placeholder(re.compile("회의명"))
    if box.count():
        box.first.fill(title)
        box.first.press("Enter")
        settle(page, 800)
    td = table_data(page)
    ci_t, ci_s = col(td, "회의명"), col(td, "작성 상태")
    row = next((r for r in td["rows"] if ci_t >= 0 and len(r) > ci_t and title in r[ci_t]), None)
    ss(page, "C039_02_list_after_draft")
    if ci_t < 0 or ci_s < 0:
        return record("039", "Lưu tạm -> 작성중", "BLOCKED", title=title,
                      reason="không đọc được cột 회의명/작성 상태 (selector bảng) — kiểm tay danh sách")
    record("039", "임시저장 chỉ với tên -> hiện trong danh sách, trạng thái 작성중",
           "PASS" if row and "작성중" in row[ci_s] else "FAIL",
           title=title, found=bool(row), status_cell=(row[ci_s] if row else None),
           note="Spec chưa nói lưu tạm có cần đủ trường bắt buộc không (sheet note) — kết quả này là hành vi thực tế")


W = {"write": True}
CASES = [("001", c001), ("002", c002), ("003", c003), ("010", c010), ("013", c013), ("014", c014),
         ("015", c015), ("016", c016, W), ("017", c017), ("018", c018), ("019", c019), ("020", c020),
         ("039", c039, W)]

if __name__ == "__main__":
    R.main(CASES, open_screen)
