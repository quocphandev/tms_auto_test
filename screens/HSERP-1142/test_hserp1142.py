"""HSERP-1142 — 권한 관리 / 알림 채널 / 로그·감사 (TMS/IWS, IWS-TMS-025) — script test tự động (BẢN NHÁP).

Nguồn: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1142 (025)` (TC_SYS_001 … TC_SYS_043).
Khung chung (đăng nhập tự động bằng .env + đăng nhập lại khi token hết hạn, record, ảnh, video, results.json,
--list-cases…) ở common/tms_runner.py; file này chỉ có phần riêng của màn (theo mẫu screens/HSERP-1128).

PHẠM VI — đọc trước khi tin kết quả
- Chỉ ĐỌC, không có ca ghi. Ca tự động (tài khoản mặc định HOANGNHAT = 시스템관리자):
    001 (UI Quyền mặc định theo vai trò), 003 (ô quyền mặc định disabled — chỉ kiểm thuộc tính, KHÔNG click),
    007 (UI tab Quản lý quyền theo người dùng),
    021 (UI Nhật ký / Kiểm toán), 038 (lọc vai trò có 권한 미부여), 039 (nhóm 설정 read-only — chỉ kiểm text).
- Ca còn lại vào MANUAL_CASES (ghi dữ liệu / cần nhiều tài khoản / giả lập lỗi / cần ERP / chưa chốt tiêu chí).
  008 để MANUAL: bản cũ có hàm c008 nhưng chưa dò được DOM danh sách nhóm nên luôn BLOCKED — đã bỏ hàm.
- Mỗi ca tự vào màn của nó (021: 설정 > 로그 / 감사; còn lại: 설정 > 권한 관리) — open_screen=None.
- BẢN NHÁP: selector dựa trên nhãn tiếng Hàn trong testcase, CHƯA dò DOM thật. Lỗi selector / không thấy màn
  => BLOCKED, không phải FAIL. CHỐNG PASS GIẢ: chưa kiểm được thật => BLOCKED.
- `기준 확인`: điểm chưa chốt trong Sheet ghi vào `note`, không kết luận FAIL.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1142/test_hserp1142.py [--cases 001,021] [--account HOANGNHAT] [--headless]
                                                        [--evidence per-case] [--manual-login] [--path /route]
    python -X utf8 screens/HSERP-1142/test_hserp1142.py --list-cases
KẾT QUẢ: screens/HSERP-1142/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import BASE, Runner, open_dropdown_options, settle  # noqa: E402

DEFAULT_ACCOUNT = "HOANGNHAT"   # 시스템관리자
MENU_GROUP = "설정"
MENU_PERM = "권한 관리"
MENU_LOG = "로그 / 감사"
TAB_ROLE = "역할별 기본 권한"
TAB_USER = "사용자별 권한 관리"
ROLES = ["사용자", "관리자", "시스템관리자"]
PERM_ITEMS = ["업무 등록", "업무 수정", "보고서 작성", "보고서 검토·확정", "지시사항 생성", "회의록 관리", "회의록 조회",
              "계정 / 프로필", "알림 설정", "공개 범위 기본값", "업무 유형 관리", "권한 관리", "알림 채널 관리", "로그 / 감사기준"]
# Số ô quyền ĐỔI ĐƯỢC (enabled) tối đa theo ghi chú bản trước (VD 관리자 보고서 검토·확정) — 기준 확인 nếu vượt
MAX_EDITABLE_CELLS = 2

_WHY_WRITE = "ghi dữ liệu / đổi quyền thật trên web test — chạy tay"
_WHY_ROLES = "cần đăng nhập nhiều tài khoản + (nếu có) đổi quyền — chạy tay"
MANUAL_CASES = {
    "002": ("Quyền truy cập màn theo vai trò", "cần 3 vai trò + nhập URL trực tiếp; Q&A #29/#30 phạm vi Admin còn confirm (기준 확인)"),
    "004": ("Đổi quyền mặc định và lưu", _WHY_WRITE),
    "005": ("Hủy thay đổi", "bước 3 xác nhận hủy đụng state chỉnh sửa; làm cùng 004 — chạy tay"),
    "006": ("Lịch sử thay đổi quyền", "phụ thuộc thay đổi của 004 (ghi dữ liệu)"),
    "008": ("Tìm user và lọc vai trò", "chưa dò được DOM danh sách nhóm/số lượng; cần dữ liệu user để đối chiếu — chạy tay"),
    "009": ("Cấp / thu hồi quyền bổ sung", _WHY_WRITE + " + đăng nhập user A"),
    "010": ("Đổi vai trò 1 user", _WHY_WRITE + "; 기준 확인: 'giữ cài đặt team riêng' mâu thuẫn Figma 22/10"),
    "011": ("Đổi vai trò hàng loạt", _WHY_WRITE + "; 기준 확인: phạm vi chọn khi nhóm thu gọn"),
    "012": ("Ghi log thay đổi quyền", "phụ thuộc thao tác ghi quyền (004/009/010/011)"),
    "013": ("Quản lý kênh thông báo", "bước 2 cần đăng nhập Người dùng/Admin + URL trực tiếp — chạy tay"),
    "014": ("Cài đặt kết nối Alimtalk", "ghi cài đặt dùng chung; 기준 확인: định dạng Endpoint"),
    "015": ("Ẩn / hiện thông tin bí mật", "cần kiểm response API/DB mã hóa (Q&A #44 đang mở)"),
    "016": ("Map mẫu tin Alimtalk", "ghi cài đặt + tạo sự kiện thật; 기준 확인: template chưa duyệt"),
    "017": ("Cài đặt gửi mail SMTP", "ghi cài đặt dùng chung"),
    "018": ("Kiểm tra kết nối / Gửi thử", "gửi tin thật ra ngoài + ghi cài đặt; 기준 확인: text lỗi chưa có"),
    "019": ("Tắt kênh hệ thống", "đổi cài đặt dùng chung + tạo sự kiện"),
    "020": ("Rời trang khi chưa lưu", "đổi cài đặt kênh (state chỉnh sửa) — chạy tay"),
    "022": ("Sắp xếp log", "cần dữ liệu log trùng thời điểm + so sánh nhiều trang — chạy tay"),
    "023": ("Bộ lọc Kỳ/Loại/Kết quả/từ khóa", "nhiều tổ hợp lọc cần đối chiếu số liệu thật — chạy tay"),
    "024": ("Bộ lọc chi tiết: Người thực hiện", "cần đối chiếu sơ đồ tổ chức OmniEsol — chạy tay"),
    "025": ("Bộ lọc chi tiết: Loại thao tác", "21 loại thao tác cần đối chiếu log thật — chạy tay"),
    "026": ("Log công việc", "tạo / sửa task thật"),
    "027": ("Log báo cáo, biên bản, nhiệm vụ, file", "tạo / sửa dữ liệu thật"),
    "028": ("Log đồng bộ sơ đồ tổ chức", "cần đổi dữ liệu ERP / giả lập lỗi đồng bộ"),
    "029": ("Giữ nguyên thông tin lịch sử", "cần đổi phòng ban / tên task thật"),
    "030": ("Tiêu chí ghi log", "đổi cài đặt dùng chung + upload file; 기준 확인: toggle không được tắt"),
    "031": ("Gỡ quyền Đăng ký công việc / Soạn báo cáo", _WHY_WRITE + " + vai trò test"),
    "032": ("Gỡ quyền Sửa công việc", _WHY_WRITE + " + vai trò test"),
    "033": ("Màn 'Không truy cập': ẩn menu, chặn link", _WHY_ROLES),
    "034": ("Lưu thay đổi 2 tab cùng lúc", _WHY_WRITE),
    "035": ("Chuyển tab giữ thay đổi chưa lưu", "cần tạo thay đổi chưa lưu (state chỉnh sửa) — chạy tay"),
    "036": ("Rời menu khi còn thay đổi chưa lưu", "cần tạo thay đổi chưa lưu — chạy tay"),
    "037": ("Cấp quyền cho user chưa đăng nhập", _WHY_WRITE + " + user ERP đặc biệt"),
    "040": ("Không bỏ được quyền mặc định ở tab người dùng", "cần click đổi ô quyền (state chỉnh sửa) — chạy tay"),
    "041": ("Modal xác nhận: Quay lại", "cần đổi quyền trước khi Lưu — chạy tay"),
    "042": ("Lưu thất bại", "giả lập lỗi mạng/API; 기준 확인: UI lỗi chưa có spec"),
    "043": ("Đổi vai trò hàng loạt sang Người dùng", _WHY_WRITE),
}
R = Runner("HSERP-1142", prefix="TC_SYS_", file=__file__, title="권한 관리 / 로그·감사", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_settings_menu(page, leaf: str, direct_path: str = "") -> bool:
    """Vào màn qua sidebar (nhóm 설정 -> mục `leaf`, so chữ CHÍNH XÁC vì '권한 관리' còn nằm trong chữ khác).
    Có --path thì đi thẳng route đó và kiểm thấy chữ `leaf`."""
    try:
        if direct_path:
            page.goto(BASE + direct_path, wait_until="domcontentloaded")
            settle(page)
            return page.get_by_text(leaf, exact=False).count() > 0
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 300)
        item = page.get_by_text(leaf, exact=True).first
        if item.count() == 0 or not item.is_visible():
            grp = page.get_by_text(MENU_GROUP, exact=True).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(500)
        page.get_by_text(leaf, exact=True).first.click()
        settle(page)
        return True
    except Exception:  # noqa: BLE001
        return False


def enter(page, ctx, code: str, leaf: str = MENU_PERM) -> bool:
    """Vào màn cho ca `code`; không vào được thì ghi BLOCKED và trả False."""
    if open_settings_menu(page, leaf, ctx["args"].path):
        return True
    record(code, f"Vào màn 설정 > {leaf}", "BLOCKED", reason=f"không vào được menu 설정 > {leaf} — truyền --path hoặc sửa MENU_*")
    return False


def body_text(page) -> str:
    return page.inner_text("body")


def missing(text: str, words) -> list[str]:
    return [w for w in words if w not in text]


def click_tab(page, label: str) -> bool:
    try:
        page.get_by_text(label, exact=True).first.click()
        settle(page, 300)
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- ca

def c001(page, ctx):
    if not enter(page, ctx, "001"):
        return
    t = body_text(page)
    ss(page, "C001_01_role_default_perm")
    if TAB_ROLE not in t:
        return record("001", "UI Quyền mặc định theo vai trò", "BLOCKED", reason=f"không thấy tab '{TAB_ROLE}' — kiểm menu/selector 설정 > 권한 관리")
    miss = missing(t, ["역할별 접근·동작 권한과 사용자별 추가 권한을 관리합니다.", "변경 이력", TAB_USER] + ROLES + PERM_ITEMS
                   + ["업무", "보고", "회의 및 지시", "허용", "미허용", "변경됨", "변경 사항이 없습니다.", "변경 취소", "저장"])
    record("001", "UI: mô tả, 2 tab, bảng quyền 3 vai trò, chú thích, nút Hủy/Lưu", "PASS" if not miss else "FAIL",
           missing_texts=miss, note="Khớp Figma xem ảnh C001_01 (nguồn nhóm/mục: Figma comment 15/10); chỉ kiểm text hiển thị")


def c003(page, ctx):
    if not enter(page, ctx, "003"):
        return
    if TAB_ROLE not in body_text(page):
        return record("003", "Ô quyền mặc định disabled", "BLOCKED", reason=f"không thấy tab '{TAB_ROLE}'")
    # Chỉ lấy ô QUYỀN: phần tử có chữ/aria-label đúng '허용' | '미허용', hoặc checkbox/switch — không lấy mọi <button>.
    # Mỗi ô kèm chữ ở đầu dòng (tên quyền) để biết ô nào còn đổi được.
    info = page.evaluate("""() => {
        const lab = e => ((e.innerText || '').trim() || e.getAttribute('aria-label') || '').trim();
        const isBox = e => e.matches('input[type=checkbox],[role=checkbox],[role=switch]');
        const els = [...document.querySelectorAll('button, input[type=checkbox], [role=checkbox], [role=switch]')]
            .filter(e => /^(허용|미허용)$/.test(lab(e)) || isBox(e));
        const dis = e => e.disabled || e.getAttribute('aria-disabled') === 'true' || e.hasAttribute('data-disabled');
        const rowOf = e => {
            let p = e.parentElement;
            for (let i = 0; p && i < 6; i++, p = p.parentElement) {
                const t = (p.innerText || '').trim();
                if (t && t.split('\\n').length >= 2) return t.split('\\n')[0].trim().slice(0, 30);
            }
            return '';
        };
        const enabled = els.filter(e => !dis(e)).map(e => rowOf(e) + ' | ' + lab(e));
        return { total: els.length, disabled: els.length - enabled.length, enabled };
    }""")
    ss(page, "C003_01_cells")
    if info["total"] == 0:
        return record("003", "Ô quyền mặc định disabled", "BLOCKED", reason="không tìm thấy ô quyền (허용/미허용, checkbox, switch) — cần dò DOM", info=info)
    if info["disabled"] == 0:
        return record("003", "Ô quyền mặc định bị vô hiệu hóa", "FAIL", **info,
                      note="Không ô quyền nào disabled — ô quyền mặc định phải disabled (Sheet expected)")
    if len(info["enabled"]) > MAX_EDITABLE_CELLS:
        # Không biết chắc ô nào là 'quyền mặc định' (기본 부여) và ô nào là quyền tùy chọn đổi được -> không tự kết FAIL
        return record("003", "Ô quyền mặc định bị vô hiệu hóa", "BLOCKED", **info,
                      reason=f"기준 확인: có {len(info['enabled'])} ô còn đổi được (> {MAX_EDITABLE_CELLS}) — cần xác nhận ô nào là "
                             "quyền mặc định; xem enabled + ảnh C003_01")
    # Không click thử đổi (tránh tạo state chỉnh sửa). Bước 2 'thử click' chạy tay.
    record("003", "Ô quyền mặc định disabled; chỉ ≤2 ô tùy chọn còn đổi được", "PASS", **info,
           note="Chỉ kiểm thuộc tính disabled, không click thử; ô còn enabled phải là ô đổi được theo design "
                "(VD 관리자 보고서 검토·확정) — đối chiếu danh sách enabled + ảnh C003_01. Selector ô quyền CHƯA dò DOM")


def c007(page, ctx):
    if not enter(page, ctx, "007"):
        return
    if not click_tab(page, TAB_USER):
        return record("007", "UI tab người dùng", "BLOCKED", reason=f"không bấm được tab '{TAB_USER}'")
    t = body_text(page)
    ss(page, "C007_01_user_tab")
    has_search = page.get_by_placeholder(re.compile("이름.?부서")).count() > 0
    miss = missing(t, ["전체 역할", "접기", "추가", "권한을 확인할 사용자를 선택해주세요."])
    record("007", "UI tab người dùng: ô tìm, lọc vai trò, nhóm vai trò (Thu gọn), nhắc chọn user (bước 1)",
           "PASS" if has_search and not miss else "FAIL", search_box=has_search, missing_texts=miss,
           note="Bước 2-3 (chọn user, thu gọn nhóm) chưa tự động; phân biệt nguồn quyền (역할 기본/개별 추가) cần dữ liệu user — chạy tay")


def c021(page, ctx):
    if not enter(page, ctx, "021", MENU_LOG):
        return
    t = body_text(page)
    ss(page, "C021_01_log_view")
    if "로그 조회" not in t:
        return record("021", "UI Nhật ký / Kiểm toán", "BLOCKED", reason="không thấy tab '로그 조회' sau khi vào menu")
    miss = missing(t, ["로그 조회", "기록 기준", "기간", "최근 7일", "로그 구분", "처리 결과", "검색", "조건 초기화", "상세 필터",
                       "발생 일시", "구분", "행위자", "대상", "동작", "변경 요약", "결과", "전체", "페이지당 20건"])
    record("021", "UI: 2 tab, bộ lọc (mặc định 7 ngày), cột bảng, tổng N, 20/trang", "PASS" if not miss else "FAIL",
           missing_texts=miss, note="기준 확인: quyền xem log của Admin (confirm). Đúng Figma xem ảnh C021_01; phân trang kiểm bằng mắt")


def c038(page, ctx):
    if not enter(page, ctx, "038"):
        return
    if not click_tab(page, TAB_USER):
        return record("038", "Lọc vai trò có 권한 미부여", "BLOCKED", reason=f"không bấm được tab '{TAB_USER}'")
    # Chỉ xét lựa chọn MỚI hiện ra trong dropdown (không tính chữ '권한 미부여' có sẵn ở danh sách nhóm bên trái)
    opts = open_dropdown_options(page, "전체 역할")
    ss(page, "C038_01_role_filter")
    page.keyboard.press("Escape")
    if not opts:
        return record("038", "Lọc vai trò có 권한 미부여", "BLOCKED", reason="không mở được dropdown '전체 역할' / không thấy lựa chọn nào")
    has_opt = any(o.strip() == "권한 미부여" for o in opts)
    record("038", "Dropdown vai trò có lựa chọn '권한 미부여' (bước 1)", "PASS" if has_opt else "FAIL", has_option=has_opt,
           options=opts[:12],
           note="Bước 2-3 (chia 3 nhóm có số lượng, chỉ nhóm 권한 미부여) chưa tự động — xem ảnh C038_01 / chạy tay")


def c039(page, ctx):
    if not enter(page, ctx, "039"):
        return
    t = body_text(page)
    if TAB_ROLE not in t:
        return record("039", "Nhóm 설정 read-only", "BLOCKED", reason=f"không thấy tab '{TAB_ROLE}'")
    ss(page, "C039_01_settings_group")
    need = ["본인 조회·수정", "접근 불가", "조회만", "조회·변경", "사용자 권한 부여·회수", "사용자·관리자 권한 조정", "조회·관리"]
    miss = missing(t, need)
    record("039", "Nhóm 설정 hiển thị đủ các text design (bước 2)", "PASS" if not miss else "FAIL", missing_texts=miss,
           note="Bước 3 (thử click, không mở modal, số chưa lưu không tăng) chạy tay; Figma 15–16/10 đã chốt read-only")


CASES = [("001", c001), ("003", c003), ("007", c007), ("021", c021), ("038", c038), ("039", c039)]

if __name__ == "__main__":
    # open_screen=None: mỗi ca tự vào màn (021 là màn log, khác màn 권한 관리). Tài khoản mặc định HOANGNHAT.
    R.main(CASES, None, extra_args=lambda ap: ap.set_defaults(account=DEFAULT_ACCOUNT))
