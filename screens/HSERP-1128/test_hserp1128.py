"""HSERP-1128 — 회의 후속 조치 / Việc sau cuộc họp (TMS/IWS, IWS-TMS-011) — script test tự động.

Sinh từ testcase: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1128 (011)` (TC_FUP_001 … TC_FUP_025).
Khung chung (đăng nhập + đăng nhập lại, record, ảnh, video, results.json, --list-cases…) ở common/tms_runner.py;
file này chỉ có phần riêng của màn. Đây là KHUNG MẪU cho script sinh mới.

PHẠM VI — đọc trước khi tin kết quả
- Toàn bộ ca tự động là CHỈ ĐỌC: 001 (UI tổng thể), 002 (mở rộng dòng con), 003 (sắp xếp), 004 (chọn tuần trước),
  005 (tìm tên), 006 (loại họp), 007 (dropdown người soạn), 008 (danh sách trạng thái), 009 (Làm mới),
  010 (rút gọn người tham dự), 011 (popover người tham dự), 012 (cột người soạn 10 ký tự), 013 (cuộn vô hạn),
  014 (click dòng họp), 015 (side modal biên bản), 016 (chi tiết TMS từ dòng con), 024 (không có nút sửa/xóa),
  025 (số liệu thẻ tóm tắt).
- Không tự động (SKIP + lý do): 017, 018 (đăng ký việc sau họp — tạo việc TMS thật), 019 (đổi trạng thái — ghi dữ liệu,
  cần 2 tài khoản), 020-023 (cần nhiều tài khoản; 021-023 chờ Q&A #29).
- CHỐNG PASS GIẢ: không đọc được dữ liệu / dữ liệu rỗng nên điều kiện không được kiểm thật => BLOCKED, không PASS.
  Ngày tháng tính theo ngày chạy (KST), không viết cứng.
- Nhiều ca phụ thuộc DỮ LIỆU CÓ SẴN trong tuần hiện tại (cuộc họp có việc sau họp, >20 cuộc họp cho 013,
  tên người soạn dài cho 012…). Thiếu dữ liệu => BLOCKED kèm lý do, KHÔNG phải FAIL.
- Cách tính thẻ tóm tắt chưa có trong spec (sheet note) — 025 kiểm theo suy luận trong cột Expected; nếu FAIL
  hãy hỏi PM trước khi báo lỗi.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1128/test_hserp1128.py [--cases 001,025] [--account TRANG] [--headless]
                                                        [--evidence per-case] [--manual-login] [--path /route]
KẾT QUẢ: screens/HSERP-1128/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import (BASE, DATE_RE, Runner, card_values, last_line, mark_existing, new_text,  # noqa: E402
                        open_dropdown_options, open_menu, open_route, pick_option, settle, strip_ellipsis,
                        total_count, week_range)

MENU_GROUP = "업무 관리"
MENU_LABEL = "회의 후속조치"
CARDS = ["참여 회의", "후속조치 업무", "진행중", "지연", "완료"]

MANUAL_CASES = {
    "017": ("Đăng ký việc sau họp", "tạo việc TMS thật — chạy tay"),
    "018": ("Hủy đăng ký việc sau họp", "phụ thuộc 017"),
    "019": ("Đổi trạng thái ngay trên danh sách", "ghi dữ liệu + cần 2 vai trò"),
    "020": ("Quyền xem cuộc họp và việc sau họp", "cần dữ liệu quyền riêng; chờ confirm 'N건' có tính Z"),
    "021": ("Phạm vi xem — user thường", "bước 3 trong sheet còn '???'"),
    "022": ("Phạm vi xem — Admin", "chờ trang Phân quyền (Q&A #29)"),
    "023": ("Phạm vi xem — System Admin", "chờ trang Phân quyền (Q&A #29); cần tài khoản riêng"),
}

R = Runner("HSERP-1128", prefix="TC_FUP_", file=__file__, title="회의 후속 조치", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_screen(page, args) -> bool:
    """Mỗi ca bắt đầu từ trạng thái sạch: vào lại màn (route nếu có --path, không thì bấm menu)."""
    if args.path:
        return open_route(page, args.path, MENU_LABEL)
    return open_menu(page, MENU_GROUP, MENU_LABEL)


def table_data(page) -> dict:
    """Bảng của app là CSS grid bằng <div> (không có <table>/role=row). Đã dò DOM 2026-11-28:
    - Tiêu đề: div.grid 'grid-cols-[44px...' không phải role=button, có ô '회의명'.
    - Hàng cuộc họp (Parent) và hàng việc con (Child) đều là div[role=button] cùng class grid;
      Parent có nút aria-label '후속조치 펼치기/접기' ở ô đầu, Child thì không (đánh dấu '↳').
    Chỉ số ô: 0 = nút mở rộng, 1 = 회의명 (+ nhãn loại ở dòng 2 của ô), 2 = 회의일자 ... 7 = 등록."""
    return page.evaluate("""() => {
        const G = 'div[class*="grid-cols-[44px"]';
        const cells = el => [...el.children].map(c => c.innerText.trim());
        const all = [...document.querySelectorAll(G)];
        const header = all.find(e => e.getAttribute('role') !== 'button' && cells(e).some(t => t === '회의명'));
        const hs = header ? cells(header) : [];
        const rows = [];
        for (const r of document.querySelectorAll(G + '[role=button]')) {
            const c = cells(r);
            const isParent = !!r.querySelector(':scope > :first-child button[aria-label^="후속조치"]');
            if (!isParent) c[0] = '↳ ' + c[0];
            rows.push(c);
        }
        return { hs, rows };
    }""")


def col(td: dict, name: str) -> int:
    for i, h in enumerate(td["hs"]):
        if name in h:
            return i
    return -1


def meeting_rows(td: dict) -> list:
    """Chỉ dòng cuộc họp (Parent). Dòng con (↳) bị loại."""
    return [r for r in td["rows"] if r and not r[0].lstrip().startswith("↳")]


def child_rows(td: dict) -> list:
    return [r for r in td["rows"] if r and r[0].lstrip().startswith("↳")]


def scroll_to_end(page, times: int = 6) -> None:
    """Cuộn vô hạn: cuộn xuống cuối vài lần để tải thêm dòng."""
    for _ in range(times):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); }")
        settle(page, 300)


# ---------------------------------------------------------------- ca

def c001(page, ctx):
    body = page.inner_text("body")
    ss(page, "C001_01_overview")
    cards = [c for c in CARDS if c not in body]
    filters = [t for t in ("회의 유형", "작성자", "업무 상태", "조회", "초기화") if t not in body]
    has_search = page.get_by_placeholder(re.compile("회의명")).count() > 0
    td = table_data(page)
    cols = ["회의명", "회의일자", "작성자", "참석자", "후속조치"]  # 유형 = nhãn dưới tên, không có cột riêng
    miss_cols = [c for c in cols if col(td, c) < 0]
    has_total = total_count(page) is not None
    if len(cards) == len(CARDS) and len(filters) == 5:
        return record("001", "UI tổng thể", "BLOCKED", reason="không thấy màn — kiểm tra menu/selector")
    if not td["hs"]:
        return record("001", "UI tổng thể", "BLOCKED", reason="không đọc được tiêu đề bảng — selector table_data sai", cards_missing=cards)
    ok = not cards and not filters and has_search and not miss_cols and has_total
    record("001", "UI tổng thể: 5 thẻ, bộ lọc, bảng 7 cột, 총 N건", "PASS" if ok else "FAIL",
           missing_cards=cards, missing_filters=filters, search_box=has_search,
           missing_columns=miss_cols, headers=td["hs"], total_visible=has_total,
           note="Cột '등록' (nút +) và khớp Figma xem ảnh C001_01")


def c002(page, ctx):
    td = table_data(page)
    ci = col(td, "후속조치")
    parents = meeting_rows(td)
    target = next((r for r in parents if ci >= 0 and len(r) > ci and re.search(r"[1-9]\d*", r[ci])), None)
    if target is None:
        return record("002", "Mở rộng/thu gọn dòng con", "BLOCKED", reason="không có cuộc họp nào có việc sau họp (>0)")
    n = int(re.search(r"\d+", target[ci]).group(0))
    name = target[1].split("\n")[0].strip()
    row = page.locator('[role="button"]').filter(has_text=name).first
    row.get_by_label("후속조치 펼치기").first.click()
    settle(page, 300)
    td2 = table_data(page)
    kids = len(child_rows(td2))
    ss(page, "C002_01_expanded")
    late = bool(re.search(r"\d{2}\.\d{2}\.\d{2}\(D\+\d+\)", " ".join(" ".join(r) for r in child_rows(td2))))
    record("002", "Số dòng con = số '후속조치 N건'", "PASS" if kids == n else "FAIL",
           meeting=name, expected_children=n, children_found=kids, late_format_seen=late,
           note="Dòng con nhận diện bằng ký tự '↳' ở đầu dòng; nếu app dùng icon khác thì kids=0. "
                "Định dạng trễ hạn YY.MM.DD(D+n) chỉ ghi nhận nếu có task trễ")
    try:  # thu gọn lại
        row.get_by_label("후속조치 접기").first.click()
    except Exception:  # noqa: BLE001
        pass


def c003(page, ctx):
    td = table_data(page)
    ci_d, ci_n = col(td, "회의일자"), col(td, "회의명")
    rows = meeting_rows(td)
    if ci_d < 0 or len(rows) < 2:
        return record("003", "Sắp xếp danh sách", "BLOCKED", reason="<2 cuộc họp hoặc không thấy cột 회의일자", rows=len(rows))
    dates = [m.group(0) for r in rows if len(r) > ci_d and (m := DATE_RE.search(r[ci_d]))]
    if len(dates) < 2:  # không đọc được ngày thì không có gì để so — không được coi là "đúng thứ tự"
        return record("003", "Sắp xếp danh sách", "BLOCKED", reason="đọc được <2 ngày họp dạng YYYY.MM.DD",
                      rows=len(rows), dates=dates)
    inv = sum(1 for a, b in zip(dates, dates[1:]) if a < b)
    tie_bad = []
    if ci_n >= 0:
        for a, b in zip(rows, rows[1:]):
            if len(a) > ci_d and len(b) > ci_d and a[ci_d] == b[ci_d] and a[ci_n] > b[ci_n]:
                tie_bad.append((a[ci_n], b[ci_n]))
    record("003", "Ngày họp giảm dần (so chuỗi YYYY.MM.DD)", "PASS" if inv == 0 else "FAIL",
           inversions=inv, first=dates[:5],
           note="Thứ tự 2 (giờ bắt đầu) không hiển thị nên không kiểm; "
                f"cặp cùng ngày mà tên giảm dần (tham khảo, có thể do giờ khác): {tie_bad[:3]}")


def c004(page, ctx):
    before_total = total_count(page)
    opts = open_dropdown_options(page, "주차")
    ss(page, "C004_01_week_picker")
    if not opts:
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="không mở được bộ chọn tuần (nút chứa '주차')")
    try:
        pick_option(page, "지난주")
        page.wait_for_timeout(400)
        page.get_by_role("button", name=re.compile(r"^\s*적용\s*$")).first.click()  # lịch có nút 적용 (áp dụng)
    except Exception:  # noqa: BLE001
        page.keyboard.press("Escape")
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="không chọn được mục '지난주'", options=opts[:20])
    settle(page, 800)
    total = total_count(page)
    cards = card_values(page, CARDS)
    scroll_to_end(page)  # tải hết dòng để kiểm ngày họp
    td = table_data(page)
    ci = col(td, "회의일자")
    dates = sorted({m.group(0) for r in meeting_rows(td) if ci >= 0 and len(r) > ci and (m := DATE_RE.search(r[ci]))})
    lo, hi = week_range(1)  # '지난주' = tuần trước tính theo ngày chạy (KST), không viết cứng ngày
    ss(page, "C004_02_last_week")
    if total is None or "참여 회의" not in cards:
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="không đọc được '총 N건' hoặc thẻ 참여 회의 sau khi chọn tuần",
                      total=total, cards=cards)
    if total == 0:
        return record("004", "Tra cứu theo tuần", "BLOCKED",
                      reason=f"tuần trước ({lo}~{hi}) không có cuộc họp — thiếu dữ liệu để kiểm lọc theo tuần", cards=cards)
    if not dates:  # có họp mà không đọc được ngày -> chưa kiểm được phạm vi, không PASS
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="có cuộc họp nhưng không đọc được cột 회의일자",
                      total=total, week=f"{lo}~{hi}")
    out = [d for d in dates if not lo <= d <= hi]
    ok = not out and cards["참여 회의"] == total
    record("004", "Chọn tuần -> chỉ họp trong tuần (gồm 2 đầu); thẻ và 총 N건 cập nhật cùng lúc",
           "PASS" if ok else "FAIL", week=f"{lo}~{hi}", week_before_total=before_total, week_total=total, cards=cards,
           dates=dates, out_of_week=out, options=opts[:12],
           note="Kiểm tuần trước so với ngày chạy; tuần có họp ở ngày biên (Thứ Hai/Chủ Nhật) và tuần rỗng chạy tay")


def c005(page, ctx):
    box = page.get_by_placeholder(re.compile("회의명"))
    td = table_data(page)
    rows = meeting_rows(td)
    ci = col(td, "회의명")
    if box.count() == 0 or not rows or ci < 0:
        return record("005", "Tìm theo tên họp", "BLOCKED", reason="thiếu ô tìm / bảng trống / không thấy cột 회의명")
    kw = rows[0][ci].strip()[:2]
    box.first.fill(kw)
    box.first.press("Enter")
    settle(page)
    names = [r[ci] for r in meeting_rows(table_data(page)) if len(r) > ci]
    bad = [n for n in names if kw.lower() not in n.lower()]
    ss(page, "C005_01_keyword")
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page)
    empty = len(meeting_rows(table_data(page))) == 0 or total_count(page) == 0
    ss(page, "C005_02_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page)
    record("005", "Từ khoá khớp -> chỉ thấy họp chứa từ khoá; từ khoá lạ -> trống",
           "PASS" if names and not bad and empty else "FAIL",
           keyword=kw, rows=len(names), not_containing=bad[:3], empty_state_ok=empty,
           note="Nhấn Enter để tra cứu; nếu app chỉ nhận nút 조회 thì ca có thể FAIL giả — xem ảnh")


def c006(page, ctx):
    opts = open_dropdown_options(page, "회의 유형")
    ss(page, "C006_01_type_dropdown")
    if not opts:
        page.keyboard.press("Escape")
        return record("006", "Dropdown 회의 유형", "BLOCKED", reason="không mở được dropdown")
    # Màn thật dùng 회의 / 임원회의 (sheet testcase ghi 일반 / 임원) -> chênh nhãn là 기준 확인, không tự kết FAIL
    need = ["전체", "회의", "임원회의"]
    miss = [o for o in need if o not in opts]
    first_opts = list(opts)
    bad, counts = {}, {}
    for v in ("회의", "임원회의"):
        try:
            if v != "회의":
                rs = page.get_by_role("button", name=re.compile("초기화"))
                if rs.count():  # sau khi chọn, nút đổi tên theo giá trị -> reset để về '회의 유형'
                    rs.first.click()
                    settle(page)
                open_dropdown_options(page, "회의 유형")
            pick_option(page, v)
            btn = page.get_by_role("button", name=re.compile("조회"))
            if btn.count():
                btn.first.click()
            settle(page)
            labels = [(r[1].split("\n")[1].strip() if len(r) > 1 and "\n" in r[1] else "") for r in meeting_rows(table_data(page))]
            counts[v] = {"rows": len(labels), "total": total_count(page), "unreadable_labels": labels.count("")}
            seen = set(labels) - {""}  # nhãn không đọc được -> không tính là sai loại (xem unreadable_labels)
            if seen - {v}:
                bad[v] = sorted(seen)
            ss(page, f"C006_filter_{v}")
        except Exception as e:  # noqa: BLE001
            bad[v] = f"lỗi: {str(e)[:80]}"
    page.keyboard.press("Escape")
    # Lọc chỉ được kiểm thật khi có ít nhất một dòng đọc được nhãn loại; không có -> BLOCKED, không PASS rỗng
    checked = sum(c["rows"] - c["unreadable_labels"] for c in counts.values())
    if not miss and not bad and checked == 0:
        return record("006", "Dropdown 회의 유형 lọc đúng loại", "BLOCKED",
                      reason="sau khi lọc không có dòng nào đọc được nhãn loại — thiếu dữ liệu hoặc selector nhãn sai",
                      options=first_opts, counts=counts)
    record("006", "Dropdown 회의 유형 có 전체/회의/임원회의 và lọc đúng loại", "PASS" if not miss and not bad else "FAIL",
           options=first_opts, missing_options=miss, mismatches=bad, counts=counts,
           note="기준 확인: màn thật hiện 회의 / 임원회의, testcase ghi 일반 / 임원 (Sheet vòng 2 đã ghi nhận)")


def c007(page, ctx):
    opts = open_dropdown_options(page, "작성자")
    ss(page, "C007_01_writer_dropdown")
    has_search = page.get_by_placeholder(re.compile("이름 또는 조직")).count() > 0
    cand = [o for o in opts if "(" in o and ")" in o]
    if not opts or not cand:
        page.keyboard.press("Escape")
        return record("007", "Dropdown Người soạn", "BLOCKED", reason="không mở được dropdown / không thấy mục Tên(Tổ chức)",
                      options=opts[:15])
    name = cand[0]
    base = re.split(r"[(（]", name)[0].strip()
    try:
        pick_option(page, name)
        page.get_by_role("button", name=re.compile("조회")).first.click()
    except Exception as e:  # noqa: BLE001
        page.keyboard.press("Escape")
        return record("007", "Dropdown Người soạn", "BLOCKED", reason=f"không chọn/tra cứu được: {str(e)[:100]}", options=opts[:15])
    settle(page)
    scroll_to_end(page)
    td = table_data(page)
    ci = col(td, "작성자")
    writers = [last_line(r[ci]) for r in meeting_rows(td) if ci >= 0 and len(r) > ci]
    bad = [w for w in writers if base not in w]
    ss(page, "C007_02_filtered")
    if not writers:  # người được chọn không có cuộc họp nào -> chưa kiểm được lọc
        return record("007", "Dropdown Người soạn", "BLOCKED", reason=f"lọc theo '{name}' không ra dòng nào — thiếu dữ liệu",
                      picked=name, search_box=has_search, total=total_count(page))
    record("007", "Dropdown Người soạn: có ô tìm, lọc đúng người", "PASS" if has_search and not bad else "FAIL",
           picked=name, search_box=has_search, rows=len(writers), total=total_count(page), other_writers=bad[:3],
           note="Tìm theo tên/tên team trong ô tìm của dropdown chạy tay; ở đây chỉ kiểm chọn 1 người rồi 조회")


def c008(page, ctx):
    opts = open_dropdown_options(page, "업무 상태")
    ss(page, "C008_01_status_dropdown")
    page.keyboard.press("Escape")
    if not opts:
        return record("008", "Dropdown 업무 상태", "BLOCKED", reason="không mở được dropdown")
    need = ["전체", "해야 할 일", "진행중", "보류", "완료", "반려", "제외"]
    miss = [o for o in need if not any(o in x for x in opts)]
    record("008", "Dropdown 업무 상태 đủ 7 giá trị TMS", "PASS" if not miss else "FAIL", options=opts, missing=miss,
           note="Phần lọc 'chỉ hiện họp có việc ở trạng thái đó' + dòng con hiện tất cả hay chỉ task khớp "
                "(sheet đang hỏi PM) chạy tay")


def c009(page, ctx):
    box = page.get_by_placeholder(re.compile("회의명"))
    reset = page.get_by_role("button", name=re.compile("초기화"))
    if box.count() == 0 or reset.count() == 0:
        return record("009", "Làm mới", "BLOCKED", reason="thiếu ô tìm hoặc nút 초기화")
    before = total_count(page)
    if before is None:  # None == None sau reset sẽ cho PASS giả
        return record("009", "Làm mới", "BLOCKED", reason="không đọc được '총 N건' trước khi tra cứu")
    box.first.fill("ZZ_QA_AI_9876")
    box.first.press("Enter")
    settle(page)
    reset.first.click()
    settle(page)
    after = total_count(page)
    ok = box.first.input_value() == "" and after == before
    ss(page, "C009_01_after_reset")
    record("009", "초기화 xoá điều kiện, tra cứu lại về mặc định", "PASS" if ok else "FAIL",
           total_before=before, total_after=after, search_box_value=box.first.input_value(),
           note="Chỉ kiểm điều kiện tên họp; kết hợp loại/người soạn/trạng thái chạy tay")


def c010(page, ctx):
    td = table_data(page)
    ci = col(td, "참석자")
    rows = meeting_rows(td)
    if ci < 0 or not rows:
        return record("010", "Rút gọn người tham dự", "BLOCKED", reason="không thấy cột 참석자 / không có dòng")
    vals = [r[ci] for r in rows if len(r) > ci]
    pat = re.compile(r"^(-|[^,]+|[^,]+,\s*[^,]+|[^,]+,\s*[^,]+\s외\s*\d+명)$")  # tên có thể chứa dấu cách/ngoặc
    bad = [v for v in vals if not pat.match(v.strip())]
    record("010", "Định dạng '-', 'A', 'A, B', 'A, B 외 N명' (chỉ kiểm mẫu chữ)", "PASS" if not bad else "FAIL",
           checked=len(vals), bad_format=bad[:5], sample=vals[:4],
           note="Đúng số N, thứ tự theo đăng ký, một dòng + '…', không avatar: cần đối chiếu dữ liệu — chạy tay")


def c011(page, ctx):
    td = table_data(page)
    ci = col(td, "참석자")
    target = next((r for r in meeting_rows(td) if ci >= 0 and len(r) > ci and re.search(r"외\s*\d+명", r[ci])), None)
    if target is None:
        return record("011", "Popover người tham dự", "BLOCKED", reason="không có cuộc họp nào hiện '외 N명'")
    name = target[1].split("\n")[0].strip()
    cell = page.locator('[role="button"]').filter(has_text=name).first.locator(":scope > *").nth(ci)
    mark_existing(page)
    cell.hover()
    page.wait_for_timeout(800)
    txt, how = new_text(page), "hover"
    if not txt:
        cell.click()
        page.wait_for_timeout(800)
        txt, how = new_text(page), "click"
    ss(page, "C011_01_popover")
    if not txt:
        return record("011", "Popover người tham dự", "BLOCKED", reason="không thấy popover sau hover/click", meeting=name)
    m = re.search(r"참석자\s*\(?\s*\d+\s*\)?\s*명", txt)
    title = m.group(0) if m else ""
    record("011", "Popover '참석자 {n}명' + danh sách Tên(Tổ chức)", "PASS" if re.fullmatch(r"참석자 \d+명", title) else "FAIL",
           meeting=name, opened_by=how, title_found=title, popover_text=txt[:160],
           note="Sheet/Figma: tiêu đề '참석자 3명' (không có ngoặc). Thanh cuộn khi >5 người chưa kiểm (thiếu dữ liệu)")


def c012(page, ctx):
    td = table_data(page)
    ci = col(td, "작성자")
    # ô có avatar chữ cái ở dòng đầu ('석\n석현(한성ERP프로…') -> chỉ lấy dòng cuối, nếu không độ dài bị cộng sai
    vals = [v for v in (last_line(r[ci]) for r in meeting_rows(td) if ci >= 0 and len(r) > ci) if v]
    if ci < 0 or not vals:
        return record("012", "Cột 작성자 10 ký tự", "BLOCKED", reason="không thấy cột 작성자 / không có dòng")
    is_trunc = lambda v: v.endswith("...") or v.endswith("…")  # noqa: E731
    trunc = [v for v in vals if is_trunc(v)]
    not_cut = [v for v in vals if not is_trunc(v) and len(v) > 10]          # dài >10 mà không bị cắt
    wrong_cut = [v for v in trunc if len(strip_ellipsis(v)) != 10]           # bị cắt nhưng không đúng 10 ký tự
    if not trunc and not not_cut:  # không có tên nào >10 ký tự -> quy tắc cắt chưa được kiểm
        return record("012", "Cột 작성자 10 ký tự", "BLOCKED",
                      reason="không có 작성자 nào dài >10 ký tự trong danh sách — thiếu dữ liệu để kiểm cắt chuỗi",
                      samples=vals[:4])
    record("012", "작성자 chuỗi >10 ký tự bị cắt thành 10 + '...'", "PASS" if not not_cut and not wrong_cut else "FAIL",
           samples=vals[:4], truncated_seen=len(trunc), not_truncated=not_cut[:3], wrong_length=wrong_cut[:3],
           note="Tooltip khi hover bản bị cắt chạy tay")


def c013(page, ctx):
    total = total_count(page)
    if total is None or total <= 20:
        return record("013", "Cuộn vô hạn", "BLOCKED", reason="tuần hiện tại có ≤20 cuộc họp — cần tuần có >20", total=total)
    calls = []
    page.on("response", lambda r: calls.append(r.url.replace(BASE, "")[:160])
            if "/api/" in r.url and r.request.method == "GET" else None)
    page.reload()
    settle(page)
    first = len(meeting_rows(table_data(page)))
    initial_calls = list(calls)
    steps = [first]
    for _ in range(6):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); window.scrollTo(0, document.body.scrollHeight); }")
        settle(page, 300)  # chờ tải trang kế
        steps.append(len(meeting_rows(table_data(page))))
        if steps[-1] == steps[-2]:
            break
    ss(page, "C013_01_scrolled")
    ok = first == 20 and steps[-1] == total and all(b - a in (20, total - a) for a, b in zip(steps, steps[1:]) if b != a)
    record("013", "Tải 20 họp/lần, cuộn tải thêm tới đủ '총 N건'", "PASS" if ok else "FAIL",
           total=total, row_counts_by_scroll=steps, api_calls_initial=initial_calls[-6:], api_calls_after=calls[len(initial_calls):][-8:],
           note="Giữ trạng thái mở rộng/vị trí cuộn và việc 'không gọi API thừa' cần trace/network — chạy tay. "
                "Nếu first != 20, xem api_calls để biết page size thật (spec: 20)")


def c014(page, ctx):
    if not meeting_rows(table_data(page)):
        return record("014", "Click dòng họp", "BLOCKED", reason="không có cuộc họp")
    before = page.url
    page.locator('[role="button"]').filter(has_text=DATE_RE).first.locator("div.min-w-0").first.click()
    settle(page)
    ss(page, "C014_01_after_click")
    moved = page.url != before
    page.go_back()
    settle(page)
    back_ok = page.get_by_text(MENU_LABEL).count() > 0 and page.get_by_text("참여 회의").count() > 0
    record("014", "Click dòng họp -> màn chi tiết biên bản IWS; Back về lại", "PASS" if moved and back_ok else "FAIL",
           url_changed=moved, back_to_followup=back_ok, from_url=before,
           note="'Không sửa biên bản trực tiếp ở màn này' và quyền IWS xem ảnh C014_01 — chạy tay")


def c015(page, ctx):
    icon = page.get_by_label("회의록 미리보기")
    if icon.count() == 0:
        return record("015", "Icon biên bản -> xem trước", "BLOCKED", reason="không thấy icon '회의록 미리보기'")
    before = page.url
    mark_existing(page)
    icon.first.click()
    settle(page, 500)
    txt = new_text(page)
    same = page.url == before
    ss(page, "C015_01_preview")
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    record("015", "Click icon biên bản -> side modal xem trước, không chuyển trang",
           "PASS" if same and len(txt) > 20 else "FAIL", url_unchanged=same, modal_text_len=len(txt), modal_text=txt[:160],
           note="Xem ảnh C015_01 đối chiếu nội dung xem trước với biên bản gốc")


def c016(page, ctx):
    td = table_data(page)
    ci = col(td, "후속조치")
    target = next((r for r in meeting_rows(td) if ci >= 0 and len(r) > ci and re.search(r"[1-9]\d*", r[ci])), None)
    if target is None:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED", reason="không có cuộc họp nào có việc sau họp")
    name = target[1].split("\n")[0].strip()
    page.locator('[role="button"]').filter(has_text=name).first.get_by_label("후속조치 펼치기").first.click()
    settle(page, 300)
    kids = child_rows(table_data(page))
    if not kids:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED", reason="không thấy dòng con sau khi mở rộng", meeting=name)
    title = kids[0][1].split("\n")[0].strip()
    # tên trong danh sách có thể bị cắt '…' -> so phần đầu (tối đa 20 ký tự) với phần MỚI hiện ra sau khi bấm
    probe = strip_ellipsis(title)[:20]
    if not probe:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED", reason="không đọc được tên task ở dòng con", meeting=name)
    before = page.url
    mark_existing(page)
    page.locator('[role="button"]').filter(has_text=title).first.locator(":scope > *").nth(1).click()
    settle(page, 500)
    txt = new_text(page)
    moved = page.url != before
    ss(page, "C016_01_task_detail")
    url_now = page.url
    if moved:
        page.go_back()
        settle(page)
    else:
        page.keyboard.press("Escape")
    if not txt and not moved:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED",
                      reason="bấm dòng con không thấy gì mới hiện ra (selector ô bấm có thể sai)", task=title)
    # tên task phải nằm trong phần MỚI hiện ra (trang chi tiết / side modal), không tính danh sách cũ
    record("016", "Click dòng con (loại việc của tôi) -> chi tiết TMS đúng task", "PASS" if probe in txt else "FAIL",
           task=title, url_changed=moved, url_after=url_now.replace(BASE, ""), new_text=txt[:160],
           note="Chỉ kiểm 1 dòng con. Dòng con 협업 업무, task con, quyền sửa/chỉ xem trong chi tiết chạy tay")


def c024(page, ctx):
    if not table_data(page)["hs"]:  # màn chưa hiện thì "không có nút sửa/xóa" là PASS giả
        return record("024", "Màn không có nút sửa/xóa", "BLOCKED", reason="không đọc được bảng — màn chưa hiển thị")
    bad = [b for b in page.get_by_role("button").all_inner_texts() if re.search(r"수정|삭제|편집", b)]
    record("024", "Màn không có nút sửa/xóa (bước 1)", "PASS" if not bad else "FAIL", edit_delete_buttons=bad[:5],
           note="Bước 2-3 (xóa task ở TMS / biên bản ở IWS rồi tra cứu lại) ghi dữ liệu — chạy tay")


def c025(page, ctx):
    cards = card_values(page, CARDS)
    if len(cards) < len(CARDS):
        return record("025", "Số liệu thẻ", "BLOCKED", reason="không đọc đủ 5 thẻ bằng regex", cards=cards)
    total = total_count(page)
    if total is None:
        return record("025", "Số liệu thẻ", "BLOCKED", reason="không đọc được '총 N건'", cards=cards)
    td = table_data(page)
    ci = col(td, "후속조치")
    parents = meeting_rows(td)
    loaded_all = len(parents) == total
    fups = sum(int(re.search(r"\d+", r[ci]).group(0)) for r in parents
               if len(r) > ci and re.search(r"\d+", r[ci])) if ci >= 0 else None
    checks = {"참여 회의 == 총 N건": cards["참여 회의"] == total}
    if loaded_all and fups is not None:
        checks["후속조치 업무 == tổng cột 후속조치"] = cards["후속조치 업무"] == fups
    checks["진행중+지연+완료 ≤ 후속조치 업무"] = cards["진행중"] + cards["지연"] + cards["완료"] <= cards["후속조치 업무"]
    record("025", "Thẻ tóm tắt khớp danh sách (suy luận từ cột Expected)", "PASS" if all(checks.values()) else "FAIL",
           cards=cards, total=total, followup_sum_in_table=fups, all_rows_loaded=loaded_all, checks=checks,
           note="Định nghĩa thẻ chưa có trong spec (sheet note) — FAIL cần hỏi PM trước khi báo lỗi. "
                "Nếu chưa tải hết dòng (cuộn vô hạn) thì bỏ kiểm tổng 후속조치")


CASES = [("001", c001), ("002", c002), ("003", c003), ("004", c004), ("005", c005), ("006", c006), ("007", c007),
         ("008", c008), ("009", c009), ("010", c010), ("011", c011), ("012", c012), ("013", c013), ("014", c014),
         ("015", c015), ("016", c016), ("024", c024), ("025", c025)]

if __name__ == "__main__":
    R.main(CASES, open_screen)
