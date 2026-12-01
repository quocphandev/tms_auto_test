"""HSERP-1132 — 임원회의 보고 / Báo cáo họp ban lãnh đạo (TMS/IWS, IWS-TMS-015) — script test tự động.

Sinh từ testcase: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1132 (015)` (TC_EXE_001 … TC_EXE_061).
Khung chung (đăng nhập tự động bằng .env + đăng nhập lại, record, ảnh, video, results.json/progress.json,
--list-cases, --evidence per-case…) ở common/tms_runner.py; file này chỉ có phần riêng của màn.
Runner mở lại màn trước MỖI ca (open_screen), nên mỗi hàm ca tự đứng được.

PHẠM VI — đọc trước khi tin kết quả
- Tự động, chỉ đọc (luôn chạy): 001, 003, 004, 006, 007, 010, 011, 052
- Tự động, chỉ chạy khi có --allow-create (write): 012-016, 020 (popup đăng ký: mở popup, kiểm nhãn/giới hạn nhập
  rồi 취소 — 013 có bấm 등록 với tên trống), 022, 023 (tạo cuộc họp tiền tố [QA-AI]), 053.
  Cuộc họp đã tạo ghi vào results.json -> "created_meetings" (chưa tự xoá).
- Không tự động (SKIP + lý do, chạy tay): xem MANUAL_CASES — cần nhiều tài khoản/vai trò, dữ liệu báo cáo
  "최종 통과", popup ý kiến/nhiệm vụ/liên kết TMS, lịch sử hoạt động, chọn người bằng org chart (017-019)…
- Ca ⏸ PENDING trong sheet (002, 049, 060) và ca còn hỏi PM (003 đồng hạng, 004 LIKE, 005 Refresh, 017/018 tùy chọn,
  019 cách chặn…) được ghi nhận nhưng KHÔNG kết luận FAIL khi spec chưa chốt.
- CHỐNG PASS GIẢ: không đọc được dữ liệu / rỗng / None => BLOCKED, không PASS. Ngày tính theo KST ngày chạy.
- Selector dựa vào nhãn tiếng Hàn trong testcase, CHƯA đối chiếu đủ DOM thật (bảng đọc bằng tbody/[role=row] —
  lượt 2026-11-29 không đọc được dòng nên 003/006/011 BLOCKED). Lỗi selector => BLOCKED (không phải FAIL).

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1132/test_hserp1132.py [--cases 001,011] [--account TRANG] [--headless]
                                                        [--evidence per-case] [--manual-login] [--path /route]
                                                        [--allow-create]
KẾT QUẢ: screens/HSERP-1132/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import (DATE_RE, QA_PREFIX, Runner, mark_existing, new_text, now_kst,  # noqa: E402
                        open_menu, open_route, settle, total_count)

MENU_GROUP = "보고 / 회의"
MENU_LABEL = "임원회의 보고"
REG_BTN = re.compile(r"^\s*등록\s*$")  # nút 등록 trong popup (khác nút '+ 임원회의 등록' ở danh sách)

# Ca chưa tự động hoá: mã -> (tên ngắn, lý do)
MANUAL_CASES = {
    "002": ("조회 권한 (3 vai trò + admin)", "cần nhiều tài khoản; sheet đánh PENDING (Q&A #40 mâu thuẫn)"),
    "005": ("Khoảng ngày họp + Làm mới", "Refresh chưa thấy trên Figma — chờ PM; bộ chọn tuần chung chưa dò selector"),
    "008": ("Số nhiệm vụ / công việc sau họp", "cần dữ liệu cuộc họp có nhiệm vụ đã tạo/liên kết việc"),
    "009": ("Nhãn 참조", "cần đăng nhập tài khoản chỉ là 참조자"),
    "017": ("Chọn người tham dự", "org-chart picker chưa dò selector — chạy tay"),
    "018": ("Chọn người tham chiếu", "org-chart picker chưa dò selector — chạy tay"),
    "019": ("Không trùng người tham dự/tham chiếu", "org-chart picker chưa dò selector; cách chặn chưa có spec"),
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

R = Runner("HSERP-1132", prefix="TC_EXE_", file=__file__, title="임원회의 보고", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_screen(page, args) -> bool:
    """Mỗi ca bắt đầu từ danh sách: route nếu có --path, không thì bấm menu."""
    if args.path:
        return open_route(page, args.path) and (page.get_by_text(MENU_LABEL).count() > 0
                                                or page.get_by_text("임원회의명").count() > 0)
    return open_menu(page, MENU_GROUP, MENU_LABEL)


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


def table_dates(page) -> list[str]:
    """Các chuỗi YYYY.MM.DD theo thứ tự xuất hiện trong bảng danh sách."""
    txt = page.evaluate(
        "() => Array.from(document.querySelectorAll('tbody tr, [role=row]')).map(r => r.innerText).join('\\n')")
    return DATE_RE.findall(txt or "")


def type_len(loc, n: int) -> int:
    """Gõ n ký tự rồi trả độ dài giá trị thực tế (kiểm giới hạn nhập)."""
    loc.click()
    loc.fill("")
    loc.fill("가" * n)
    return len(loc.input_value())


def search_no_match(page, code: str) -> tuple:
    """Tìm tên chắc chắn không khớp rồi xoá từ khoá. Trả (trước, khi không khớp, sau khi xoá) hoặc None nếu thiếu ô tìm."""
    box = page.get_by_placeholder(re.compile("임원회의명"))
    if box.count() == 0:
        return None
    before = total_count(page)
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 800)
    none_count = total_count(page)
    ss(page, f"C{code}_01_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page, 800)
    return before, none_count, total_count(page)


def open_first_detail(page) -> str:
    """Từ danh sách bấm tên cuộc họp đầu tiên. Trả '' nếu đã bấm, ngược lại lý do không bấm được."""
    row = page.locator("tbody tr, [role='row']").filter(has_text=DATE_RE).first
    if not table_dates(page) or row.count() == 0:
        return "không có dòng dữ liệu (hoặc selector bảng tbody/[role=row] sai)"
    try:
        row.get_by_role("link").first.click(timeout=3000)
    except Exception:  # noqa: BLE001
        try:
            row.locator("td, [role='cell']").first.click()
        except Exception as e:  # noqa: BLE001
            return f"không bấm được tên họp: {str(e)[:150]}"
    settle(page)
    return ""


def register_dialog(page):
    """Popup đăng ký. Ưu tiên role=dialog/aria-modal có '임원회의명'; không có thì lấy phần tử NHỎ NHẤT chứa nút 취소 +
    nút 등록 (đúng chữ) + nhãn 임원회의명/회의일자 — không dò bằng class rộng kiểu [class*='modal'] (dễ trúng phần tử
    khác). Không thấy -> None."""
    d = page.locator("[role='dialog'], [aria-modal='true']").filter(has_text="임원회의명")
    if d.count():
        return d.last
    found = page.evaluate("""() => {
        document.querySelectorAll('[data-qa-dlg]').forEach(e => e.removeAttribute('data-qa-dlg'));
        const has = (e, t) => [...e.querySelectorAll('button')].some(b => (b.innerText || '').trim() === t);
        let best = null;
        for (const b of document.querySelectorAll('button')) {
            if ((b.innerText || '').trim() !== '취소') continue;
            for (let e = b.parentElement; e && e !== document.body; e = e.parentElement) {
                const t = e.innerText || '';
                if (t.includes('임원회의명') && t.includes('회의일자') && has(e, '등록')) {
                    if (!best || t.length < best.innerText.length) best = e;
                    break;
                }
            }
        }
        if (best) best.setAttribute('data-qa-dlg', '1');
        return !!best;
    }""")
    return page.locator('[data-qa-dlg="1"]') if found else None


def open_register(page):
    """Bấm '+ 임원회의 등록' rồi trả popup (None nếu không mở được)."""
    try:
        page.get_by_role("button", name=re.compile("임원회의 등록")).first.click()
    except Exception:  # noqa: BLE001
        return None
    page.wait_for_timeout(800)  # popup có animation
    return register_dialog(page)


def cancel_popup(page, dlg) -> None:
    try:
        dlg.get_by_role("button", name=re.compile(r"^\s*취소\s*$")).first.click()
    except Exception:  # noqa: BLE001
        page.keyboard.press("Escape")
    page.wait_for_timeout(500)


def create_meeting(page, ctx) -> tuple:
    """Tạo cuộc họp [QA-AI] qua popup. Trả (title, body sau khi đăng ký, lý do lỗi)."""
    dlg = open_register(page)
    if dlg is None:
        return None, "", "không mở được popup '+ 임원회의 등록'"
    name_f = field(dlg, "임원회의명")
    if name_f is None:
        cancel_popup(page, dlg)
        return None, "", "không thấy ô 임원회의명"
    title = f"{QA_PREFIX} 1132-auto {now_kst():%m%d-%H%M%S}"
    name_f.fill(title)
    dlg.get_by_role("button", name=REG_BTN).last.click()
    R.meta.setdefault("created_meetings", []).append(title)
    settle(page)
    body = page.inner_text("body")
    if "목록으로" in body and title in body:
        ctx["created_detail_url"], ctx["created_title"] = page.url, title
    return title, body, ""


# ---------------------------------------------------------------- ca chỉ đọc

def c001(page, ctx):
    body = page.inner_text("body")
    ss(page, "C001_01_list")
    need = ["임원회의명 검색", "임원회의 등록"]
    missing = [t for t in need if t not in body and page.get_by_placeholder(t).count() == 0]
    cols = ["임원회의명", "회의일자", "회의 등록자", "참석자", "액션 아이템", "후속조치"]
    miss_cols = [c for c in cols if c not in body]
    has_total = total_count(page) is not None
    if missing == need:
        return record("001", "UI danh sách", "BLOCKED", reason="không thấy màn danh sách — kiểm tra menu/selector")
    ok = not missing and has_total
    record("001", "UI danh sách — ô tìm, nút đăng ký, tổng số 총 N건", "PASS" if ok else "FAIL",
           missing_controls=missing, total_visible=has_total, columns_not_found_as_text=miss_cols,
           note="Tên 6 cột suy từ TC_EXE_006/007/008; đối chiếu Figma vẫn phải xem mắt")


def c003(page, ctx):
    dates = table_dates(page)
    if len(dates) < 2:
        return record("003", "Sắp xếp ngày họp mới nhất", "BLOCKED", reason="<2 ngày đọc được từ bảng", found=len(dates))
    inv = sum(1 for a, b in zip(dates, dates[1:]) if a < b)
    record("003", "Ngày họp giảm dần (YYYY.MM.DD, so chuỗi)", "PASS" if inv == 0 else "FAIL",
           inversions=inv, first=dates[:5],
           note="Cột ngày đọc theo regex trên mọi ô của dòng — nếu dòng có ngày khác (tạo…) kết quả có thể nhiễu; "
                "đồng hạng chưa có spec")


def c004(page, ctx):
    res = search_no_match(page, "004")
    if res is None:
        return record("004", "Tìm theo tên họp", "BLOCKED", reason="không thấy ô 임원회의명 검색")
    before, none_count, restored = res
    if before is None or none_count is None or restored is None:  # None == None sẽ thành PASS giả
        return record("004", "Tìm theo tên họp", "BLOCKED", reason="không đọc được '총 N건'",
                      total_before=before, total_no_match=none_count, total_after_clear=restored)
    record("004", "Tìm tên không khớp -> 0 mục; xoá từ khoá -> trở lại",
           "PASS" if none_count == 0 and restored == before else "FAIL",
           total_before=before, total_no_match=none_count, total_after_clear=restored,
           note="Kiểu tìm (LIKE) chưa có spec — ca này chỉ kiểm âm tính, chưa kiểm khớp một phần")


def c006(page, ctx):
    dates = table_dates(page)
    if not dates:
        return record("006", "Cột ngày họp / người đăng ký", "BLOCKED", reason="không có ngày nào trong bảng")
    bad = [d for d in dates if not DATE_RE.fullmatch(d)]
    has_time = bool(re.search(r"\d{4}\.\d{2}\.\d{2}\s+\d{1,2}:\d{2}", page.evaluate("() => document.body.innerText")))
    record("006", "Ngày họp dạng YYYY.MM.DD, không có giờ", "PASS" if not bad and not has_time else "FAIL",
           sample=dates[:3], has_time_pattern=has_time,
           note="Phần 'người đăng ký đúng người' cần so DB/phiên — chạy tay")


def c007(page, ctx):
    """Bước 1 '{Tên} 외 N명'; bước 2 hover -> Tooltip danh sách ĐẦY ĐỦ (tên, tổ chức, avatar).
    Kiểm nội dung tooltip MỚI hiện ra sau hover: có tên người đầu, và số người = 1 + N (theo tiêu đề '참석자 (n)명'
    lượt 2026-11-29 thấy trên ảnh, hoặc số mục 'Tên(Tổ chức)')."""
    pat = re.compile(r"(\S+)\s외\s*(\d+)명")
    m = pat.search(page.inner_text("body"))
    if not m:
        return record("007", "Cột người tham dự '… 외 N명'", "BLOCKED",
                      reason="không thấy mẫu 'X 외 N명' — có thể chưa có cuộc họp nhiều người")
    first, expected_n = m.group(1), int(m.group(2)) + 1
    mark_existing(page)
    page.get_by_text(pat).first.hover()
    page.wait_for_timeout(800)  # Tooltip có độ trễ
    txt = new_text(page)
    ss(page, "C007_01_tooltip")
    if not txt:
        return record("007", "'외 N명' + Tooltip danh sách đầy đủ", "BLOCKED", text=m.group(0),
                      reason="không có nội dung mới hiện ra sau hover (tooltip không hiện hoặc hover trượt) — xem ảnh")
    flat = txt.replace(" | ", " ")
    h = re.search(r"참석자\s*\(?\s*(\d+)\s*\)?\s*명", flat)
    entries = re.findall(r"[^|()]+\([^()|]+\)", txt)  # mục 'Tên(Tổ chức)'
    shown = int(h.group(1)) if h else (len(entries) or None)
    if shown is None:
        return record("007", "'외 N명' + Tooltip danh sách đầy đủ", "BLOCKED", text=m.group(0), tooltip_text=txt[:200],
                      reason="기준 확인 (cần xác nhận tiêu chí): tooltip có nội dung nhưng không đếm được số người "
                             "(không có '참석자 n명' / mục 'Tên(Tổ chức)') — xem ảnh C007_01")
    ok = shown == expected_n and first in flat
    record("007", "'외 N명' + Tooltip đủ 1+N người (tên, tổ chức)", "PASS" if ok else "FAIL",
           text=m.group(0), expected_people=expected_n, tooltip_people=shown, first_name_in_tooltip=first in flat,
           counted_by="tiêu đề 참석자" if h else "số mục Tên(Tổ chức)", entries=entries[:6], tooltip_text=txt[:200],
           note="Avatar xem ảnh C007_01")


def c010(page, ctx):
    """Tổng số mục = số cuộc họp thoả điều kiện tìm kiếm: có dữ liệu (>0) -> tìm không khớp phải về 0 -> xoá từ khoá về lại."""
    res = search_no_match(page, "010")
    if res is None:
        return record("010", "Tổng số mục", "BLOCKED", reason="không thấy ô 임원회의명 검색")
    before, none_count, restored = res
    if before is None or none_count is None or restored is None:
        return record("010", "Tổng số mục", "BLOCKED", reason="không đọc được '총 N건'",
                      before=before, filtered=none_count, after_clear=restored)
    if before == 0:  # 0 -> 0 không chứng minh tổng số đổi theo điều kiện
        return record("010", "Tổng số mục", "BLOCKED", reason="danh sách đang 0 mục — thiếu dữ liệu để kiểm tổng số đổi")
    record("010", "Tổng số mục đổi theo điều kiện tìm kiếm", "PASS" if none_count == 0 and restored == before else "FAIL",
           before=before, filtered=none_count, after_clear=restored,
           note="Phần 'khớp quyền xem' cần so với dữ liệu thật — chạy tay")


def c011(page, ctx):
    why = open_first_detail(page)
    if why:
        return record("011", "Click tên họp -> chi tiết", "BLOCKED", reason=why)
    ss(page, "C011_01_detail")
    in_detail = "목록으로" in page.inner_text("body")
    record("011", "Click tên họp -> màn xem chi tiết", "PASS" if in_detail else "FAIL", url=page.url)


def c052(page, ctx):
    why = open_first_detail(page)
    if why:
        return record("052", "UI chi tiết", "BLOCKED", reason=why)
    body = page.inner_text("body")
    ss(page, "C052_01_detail")
    if "목록으로" not in body:
        return record("052", "UI chi tiết", "BLOCKED", reason="bấm tên họp nhưng không vào màn chi tiết (xem TC_EXE_011)",
                      url=page.url)
    need = ["회의일자", "장소", "등록자", "참석자", "참조자", "설명", "보고자료 및 보고서별 의견", "액션 아이템"]
    miss = [t for t in need if t not in body]
    record("052", "UI chi tiết — các khu vực/nhãn chính", "PASS" if not miss else "FAIL",
           missing_text=miss, note="Khu vực 댓글/활동이력 và avatar xem ảnh C052_01")


# ---------------------------------------------------------------- ca popup đăng ký (write: chỉ khi --allow-create)

def c012(page, ctx):
    dlg = open_register(page)
    if dlg is None:
        return record("012", "Popup đăng ký", "BLOCKED", reason="không mở được popup '+ 임원회의 등록'")
    ss(page, "C012_01_popup")
    text = dlg.inner_text()
    labels = ["임원회의명", "회의일자", "장소", "등록자", "참석자", "참조자", "설명"]
    miss = [x for x in labels if x not in text]
    btns = [b for b in ("취소", "등록") if dlg.get_by_role("button", name=re.compile(rf"^\s*{b}\s*$")).count() == 0]
    record("012", "Popup đăng ký đủ 7 trường + nút Hủy/Đăng ký", "PASS" if not miss and not btns else "FAIL",
           missing_fields=miss, missing_buttons=btns)
    cancel_popup(page, dlg)


def c013(page, ctx):
    """Tên trống bấm 등록 -> không đăng ký được (popup vẫn mở, không sang màn chi tiết); 100 ký tự nhập được; 101 bị chặn.
    Có bấm 등록 thật nên là ca write (nếu app không chặn sẽ sinh cuộc họp không tiền tố — xem note)."""
    dlg = open_register(page)
    if dlg is None:
        return record("013", "Tên họp: bắt buộc, tối đa 100 ký tự", "BLOCKED", reason="không mở được popup")
    name_f = field(dlg, "임원회의명")
    if name_f is None:
        cancel_popup(page, dlg)
        return record("013", "Tên họp", "BLOCKED", reason="không tìm thấy ô 임원회의명")
    name_f.fill("")
    dlg.get_by_role("button", name=REG_BTN).last.click()
    page.wait_for_timeout(800)
    ss(page, "C013_01_register_empty")
    dlg2 = register_dialog(page)
    still_open = dlg2 is not None and dlg2.is_visible() and "목록으로" not in page.inner_text("body")
    if not still_open:
        return record("013", "Tên họp: bắt buộc", "FAIL", popup_still_open_when_empty=False,
                      note="Bấm 등록 với tên trống mà popup đóng/sang chi tiết — kiểm danh sách xem có cuộc họp "
                           "không tên (không có tiền tố [QA-AI]) rồi dọn tay")
    name_f = field(dlg2, "임원회의명")
    n100, n101 = type_len(name_f, 100), type_len(name_f, 101)
    record("013", "Tên họp: bắt buộc, tối đa 100 ký tự", "PASS" if n100 == 100 and n101 == 100 else "FAIL",
           popup_still_open_when_empty=True, len_after_100=n100, len_after_101=n101)
    cancel_popup(page, dlg2)


def c014(page, ctx):
    dlg = open_register(page)
    if dlg is None:
        return record("014", "Ngày họp mặc định", "BLOCKED", reason="không mở được popup")
    date_f = field(dlg, "회의일자")
    if date_f is None:
        cancel_popup(page, dlg)
        return record("014", "Ngày họp", "BLOCKED", reason="không tìm thấy ô 회의일자")
    val = date_f.input_value()
    today = now_kst().strftime("%Y.%m.%d")
    ss(page, "C014_01_default_date")
    record("014", "Ngày họp mặc định hôm nay (YYYY.MM.DD)", "PASS" if val == today else "FAIL",
           value=val, expected=today, note="Bước Datepicker + xoá ngày chạy tay")
    cancel_popup(page, dlg)


def _limit_case(page, code: str, label: str, lim: int, nm: str, counter: bool = False):
    dlg = open_register(page)
    if dlg is None:
        return record(code, f"{nm}: tối đa {lim} ký tự", "BLOCKED", reason="không mở được popup")
    f = field(dlg, label)
    if f is None:
        cancel_popup(page, dlg)
        return record(code, nm, "BLOCKED", reason=f"không tìm thấy ô {label}")
    a, b = type_len(f, lim), type_len(f, lim + 1)
    extra = {"counter_visible": bool(re.search(rf"\d+\s*/\s*{lim}", dlg.inner_text()))} if counter else {}
    ss(page, f"C{code}_01_limit")
    record(code, f"{nm}: tối đa {lim} ký tự", "PASS" if a == lim and b == lim else "FAIL",
           len_at_limit=a, len_over=b, **extra,
           note="Bước 'để trống vẫn đăng ký được' kiểm ở TC_EXE_022" +
                ("; bộ đếm ký tự Figma chưa vẽ (confirm)" if counter else ""))
    cancel_popup(page, dlg)


def c015(page, ctx):
    _limit_case(page, "015", "장소", 100, "Địa điểm")


def c020(page, ctx):
    _limit_case(page, "020", "설명", 500, "Mô tả", counter=True)


def c016(page, ctx):
    me = (ctx.get("me") or {}).get("name")
    if not me:  # không biết tên tài khoản thì không so được -> không PASS
        return record("016", "Người đăng ký", "BLOCKED", reason="không đọc được tên tài khoản đăng nhập (/api/auth/login)")
    dlg = open_register(page)
    if dlg is None:
        return record("016", "Người đăng ký", "BLOCKED", reason="không mở được popup")
    reg = field(dlg, "등록자")
    if reg is None:
        cancel_popup(page, dlg)
        return record("016", "Người đăng ký", "BLOCKED", reason="không tìm thấy ô 등록자 dạng input")
    ro = reg.is_disabled() or (reg.get_attribute("readonly") is not None)
    val = reg.input_value()
    ss(page, "C016_01_registrant")
    record("016", "Người đăng ký = tài khoản đăng nhập, không sửa được", "PASS" if ro and me in val else "FAIL",
           value=val, expected_name=me, readonly=ro)
    cancel_popup(page, dlg)


def c022(page, ctx):
    title, body, why = create_meeting(page, ctx)
    if title is None:
        return record("022", "Đăng ký -> màn chi tiết", "BLOCKED", reason=why)
    ss(page, "C022_01_after_register")
    moved = "목록으로" in body and title in body
    record("022", "Đăng ký -> sang màn chi tiết của họp vừa tạo", "PASS" if moved else "FAIL",
           title=title, zero_count_markers=len(re.findall(r"\(0건\)|0건", body)),
           note="Luồng này do người viết TC xác nhận, Figma/spec chưa ghi (sheet có note confirm)")


def c023(page, ctx):
    """Màn chi tiết của họp VỪA TẠO (chưa có dữ liệu): dùng lại họp của 022 trong lượt này, chưa có thì tự tạo."""
    if ctx.get("created_detail_url"):
        page.goto(ctx["created_detail_url"], wait_until="domcontentloaded")
        settle(page)
        title = ctx["created_title"]
    else:
        title, _, why = create_meeting(page, ctx)
        if title is None:
            return record("023", "UI chi tiết khi chưa có dữ liệu", "BLOCKED", reason=why)
    body = page.inner_text("body")
    ss(page, "C023_01_empty_detail")
    if not ("목록으로" in body and title in body):
        return record("023", "UI chi tiết khi chưa có dữ liệu", "BLOCKED", title=title,
                      reason="không ở màn chi tiết của họp vừa tạo (xem TC_EXE_022)")
    need = ["추가된 보고자료가 없습니다", "등록된 액션 아이템이 없습니다", "댓글"]
    miss = [t for t in need if t not in body]
    record("023", "UI chi tiết khi chưa có dữ liệu (empty state)", "PASS" if not miss else "FAIL",
           title=title, missing_text=miss)


def c053(page, ctx):
    """'← 목록으로' ở màn chi tiết quay về danh sách. Dùng họp vừa tạo trong lượt (nếu có), không thì họp đầu danh sách."""
    if ctx.get("created_detail_url"):
        page.goto(ctx["created_detail_url"], wait_until="domcontentloaded")
        settle(page)
    else:
        why = open_first_detail(page)
        if why:
            return record("053", "Về danh sách", "BLOCKED", reason=why)
    if "목록으로" not in page.inner_text("body"):
        return record("053", "Về danh sách", "BLOCKED", reason="không ở màn chi tiết")
    page.get_by_text("목록으로").first.click()
    settle(page)
    ss(page, "C053_01_back_to_list")
    back = page.get_by_placeholder(re.compile("임원회의명")).count() > 0
    record("053", "Nút '← 목록으로' quay về danh sách", "PASS" if back else "FAIL",
           note="Bước 2-3 ('… 외 N명' ở chi tiết) cần họp nhiều người — chạy tay")


W = {"write": True}
CASES = [("001", c001), ("003", c003), ("004", c004), ("006", c006), ("007", c007), ("010", c010), ("011", c011),
         ("012", c012, W), ("013", c013, W), ("014", c014, W), ("015", c015, W), ("016", c016, W), ("020", c020, W),
         ("022", c022, W), ("023", c023, W), ("052", c052), ("053", c053, W)]

if __name__ == "__main__":
    R.main(CASES, open_screen)
