"""HSERP-1140 — IWS-TMS-023 설정 (공개 범위 기본값 / 업무 유형 관리) — script test tự động (CHỈ ĐỌC).

Nguồn: Google Sheet tab `HSERP- 1140 (023)` (TC_WST_001 … 011), snapshot ở evidence/testcases.json.
Khung chung (đăng nhập tự động bằng .env + đăng nhập lại khi token hết hạn, record, ảnh, video, results.json,
--list-cases…) ở common/tms_runner.py; file này chỉ có phần riêng của màn (theo mẫu screens/HSERP-1128).
Route đã dò: /settings/visibility, /settings/task-type — mỗi ca tự mở route của nó (không dùng --path).

PHẠM VI
- Tự động (chỉ đọc; màn 업무 기준 chỉ Admin/SysAdmin thấy => mặc định --account HOANGNHAT = 시스템관리자):
    002 (UI phạm vi công khai), 003 (giá trị mặc định), 008 (UI loại công việc),
    009 (nút Thêm/Sửa/Xóa disabled — chỉ đọc thuộc tính disabled, KHÔNG click),
    010 (dropdown loại ở form đăng ký — chỉ mở, không lưu).
- Làm tay (SKIP + lý do): 001 (cần 3 vai trò), 004-007, 011 (đổi cài đặt chung / tạo task / tra log).
- Tiêu chí chưa rõ (nhãn 3 lựa chọn Sheet ≠ màn thật, Sheet ghi 'confirm') => ghi `기준 확인` trong note, không FAIL.
- CHỐNG PASS GIẢ: lỗi selector / thiếu dữ liệu / không tìm thấy phần tử cần kiểm => BLOCKED, không PASS.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1140/test_hserp1140.py [--cases 002,003] [--account TRANG] [--headless]
                                                        [--evidence per-case] [--manual-login]
    python -X utf8 screens/HSERP-1140/test_hserp1140.py --list-cases
KẾT QUẢ: screens/HSERP-1140/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import BASE, Runner, api, mark_existing, open_route, settle, unwrap  # noqa: E402

VIS_PATH = "/settings/visibility"
TYPE_PATH = "/settings/task-type"
DEFAULT_ACCOUNT = "HOANGNHAT"   # 시스템관리자 — màn cài đặt chung chỉ Admin/SysAdmin thấy

MANUAL_CASES = {
    "001": ("Quyền truy cập menu cài đặt", "cần 3 vai trò (user/admin/sysadmin); Admin có được xem không còn 기준 확인"),
    "004": ("Lưu / Hủy", "ghi cài đặt chung (ảnh hưởng toàn hệ thống)"),
    "005": ("Áp dụng cho công việc mới", "ghi cài đặt + tạo task"),
    "006": ("Không đổi công việc đã tạo", "ghi cài đặt chung"),
    "007": ("Phạm vi riêng từng task ưu tiên", "tạo task [QA-AI] + đổi cài đặt"),
    "011": ("Log thay đổi cài đặt chung", "ghi cài đặt + tra log HSERP-1142"),
}

R = Runner("HSERP-1140", prefix="TC_WST_", file=__file__, title="설정 (공개 범위 기본값 / 업무 유형 관리)", manual=MANUAL_CASES)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def open_settings(page, route: str, marker: str) -> bool:
    """Mở thẳng route cài đặt. True khi vẫn ở đúng route VÀ thấy marker — tài khoản thiếu quyền bị chuyển về
    /settings/account nên phải kiểm cả URL (open_route của tms_runner chỉ kiểm chữ)."""
    return open_route(page, route) and route in page.url and marker in page.inner_text("body")


def body_text(page) -> str:
    return page.inner_text("body")


# ---------------------------------------------------------------- ca (mỗi ca tự mở route của nó)

def c002(page, ctx):
    if not open_settings(page, VIS_PATH, "공개 범위 기본값"):
        return record("002", "UI phạm vi công khai", "BLOCKED",
                      reason="không mở được /settings/visibility (thiếu quyền? dùng --account HOANGNHAT)", url=page.url.replace(BASE, ""))
    t = body_text(page)
    ss(page, "C002_01_visibility")
    sections = [s for s in ("내 업무 공개 범위", "협업 업무 공개 범위") if s not in t]
    labels = ["전체 공개", "소속 조직 공개", "참여자만 공개"]
    counts = {lb: t.count(lb) for lb in labels}
    missing_opt = [lb for lb, n in counts.items() if n < 2]
    notice = "설정 저장 후 생성되는 신규 업무부터 적용" in t
    btns = {b: page.get_by_role("button", name=re.compile(rf"^\s*{b}\s*$")).count() for b in ("취소", "저장")}
    radios = page.locator('input[type="radio"]').count()
    ok = not sections and not missing_opt and notice and all(btns.values()) and radios == 6
    record("002", "2 khu vực × 3 lựa chọn + mô tả, dòng hướng dẫn, nút 취소/저장", "PASS" if ok else "FAIL",
           missing_sections=sections, option_counts=counts, apply_notice=notice, buttons=btns, radios=radios,
           note="기준 확인: màn thật là 전체 공개 / 소속 조직 공개 / 참여자만 공개; Sheet ghi 지정 대상 공개 / 업무 생성자만 보기 "
                "(Sheet note đã nêu cần confirm map). Đối chiếu Figma xem ảnh C002_01")


def c003(page, ctx):
    if not open_settings(page, VIS_PATH, "공개 범위 기본값"):
        return record("003", "Giá trị mặc định", "BLOCKED", reason="không mở được /settings/visibility", url=page.url.replace(BASE, ""))
    radios = page.locator('input[type="radio"]')
    n = radios.count()
    if n != 6:
        return record("003", "Giá trị mặc định", "BLOCKED", reason=f"kỳ vọng 6 radio, thấy {n}")
    states = [radios.nth(i).is_checked() for i in range(n)]
    my_ok = states[:3] == [True, False, False]
    coop_ok = states[3:] == [True, False, False]
    save = page.get_by_role("button", name=re.compile(r"^\s*저장\s*$"))
    cancel = page.get_by_role("button", name=re.compile(r"^\s*취소\s*$"))
    ss(page, "C003_01_defaults")
    if save.count() == 0:
        return record("003", "Giá trị mặc định", "BLOCKED", reason="không thấy nút '저장'", radios=states)
    save_dis = save.first.is_disabled()
    cancel_dis = cancel.first.is_disabled() if cancel.count() else None
    if not (my_ok and coop_ok):
        return record("003", "Giá trị mặc định ban đầu", "BLOCKED",
                      reason="radio không phải 전체 공개 cả hai — có thể đã có người lưu trước (không chứng minh được 'chưa từng lưu')",
                      radios=states, note="기준 확인: cần xác nhận trạng thái ban đầu")
    record("003", "Cả 2 loại chọn 전체 공개; 저장 disabled khi chưa đổi", "PASS" if save_dis else "FAIL",
           radios=states, save_disabled=save_dis, cancel_disabled=cancel_dis,
           note="Chỉ xác nhận trạng thái hiện tại; không chứng minh được 'chưa từng lưu'")


def c008(page, ctx):
    if not open_settings(page, TYPE_PATH, "업무 유형 관리"):
        return record("008", "UI loại công việc", "BLOCKED", reason="không mở được /settings/task-type", url=page.url.replace(BASE, ""))
    t = body_text(page)
    ss(page, "C008_01_task_types")
    api_r = api(page, "GET", "/api/admin/task-types")
    d = unwrap(api_r.get("data"))
    n_api = len(d) if isinstance(d, list) else None
    miss = [s for s in ("내 업무", "협업 업무", "개인이 직접 생성하고 관리하는 업무",
                        "다른 사용자 또는 조직과 협업 요청을 통해 수행하는 업무") if s not in t]
    using = t.count("사용중")
    notice = "시스템 기본 업무 유형인 '내 업무', '협업 업무'만 사용할 수 있습니다" in t
    summary = "전체 업무 유형 2개" in t
    # Kiểm chính là chữ trên màn (cụ thể); API chỉ đối chiếu thêm: đọc được thì phải = 2, không đọc được thì ghi chú
    ok = not miss and using == 2 and notice and summary and n_api in (None, 2)
    record("008", "2 loại 내 업무/협업 업무, mô tả, cả 2 사용중, có thông báo", "PASS" if ok else "FAIL",
           missing=miss, using_count=using, notice=notice, summary_2=summary, api_status=api_r.get("status"), api_count=n_api,
           note="Đối chiếu Figma chưa tự động — xem ảnh C008_01"
                + ("; API /api/admin/task-types không trả danh sách nên chỉ kiểm theo màn hình" if n_api is None else ""))


def c009(page, ctx):
    if not open_settings(page, TYPE_PATH, "업무 유형 관리"):
        return record("009", "Nút Thêm/Sửa/Xóa", "BLOCKED", reason="không mở được /settings/task-type", url=page.url.replace(BASE, ""))
    out = {}
    for name in ("업무 유형 추가", "수정", "삭제"):
        loc = page.get_by_role("button", name=re.compile(rf"^\s*{name}\s*$"))
        out[name] = [loc.nth(i).is_disabled() for i in range(loc.count())]
    toggles = page.locator('input[type="checkbox"], [role="switch"]').count()
    using = body_text(page).count("사용중")
    ss(page, "C009_01_buttons_disabled")
    not_found = [k for k, v in out.items() if not v]
    if not_found:  # nút không tìm thấy mà tính là 'disabled' (all([]) == True) là PASS giả
        return record("009", "Nút Thêm/Sửa/Xóa", "BLOCKED", reason=f"không tìm thấy nút theo nhãn: {not_found}",
                      disabled_by_button=out)
    enabled = [k for k, v in out.items() if not all(v)]
    record("009", "Nút 추가/수정/삭제 đều disabled (đọc thuộc tính, không click); 2 loại 사용중",
           "PASS" if not enabled and using == 2 else "FAIL",
           disabled_by_button=out, enabled_buttons=enabled, using_count=using, switch_or_checkbox=toggles,
           note="Không click để tránh đổi dữ liệu; 사용상태 là chữ '사용중' cố định (không có toggle)")


def c010(page, ctx):
    opts = []
    try:
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page)
        page.get_by_role("button", name=re.compile(r"업무\s*등록")).first.click()
        settle(page, 600)
        mark_existing(page)  # lựa chọn dropdown là phần tử thường (không role=option) -> lấy phần tử lá MỚI hiện ra
        page.get_by_role("button", name=re.compile(r"^\s*(내 업무|협업 업무)\s*$")).last.click()
        page.wait_for_timeout(600)
        opts = page.evaluate("""() => [...document.querySelectorAll('body *:not([data-qa-pre])')]
            .filter(e => e.children.length === 0).map(e => (e.innerText || '').trim()).filter(Boolean)""")
        ss(page, "C010_01_form_type_dropdown")
    except Exception as e:  # noqa: BLE001
        return record("010", "Dropdown loại ở form đăng ký", "BLOCKED", reason=f"không mở được form/dropdown: {str(e)[:120]}")
    finally:
        try:  # đóng dropdown + form, KHÔNG lưu
            page.keyboard.press("Escape")
            page.keyboard.press("Escape")
        except Exception:  # noqa: BLE001
            pass
    if not opts:
        return record("010", "Dropdown loại ở form đăng ký", "BLOCKED", reason="không thấy mục dropdown mới xuất hiện")
    uniq = sorted(set(opts))
    ok = set(uniq) == {"내 업무", "협업 업무"}
    record("010", "Dropdown loại ở form chỉ có 내 업무 / 협업 업무", "PASS" if ok else "FAIL", options=uniq,
           note="Chỉ mở form + dropdown, không lưu. Khớp màn 업무 유형 관리 (008)")


CASES = [("002", c002), ("003", c003), ("008", c008), ("009", c009), ("010", c010)]

if __name__ == "__main__":
    # open_screen=None: mỗi ca tự mở route riêng (2 màn khác nhau). Tài khoản mặc định HOANGNHAT (vẫn đổi được bằng --account).
    R.main(CASES, None, extra_args=lambda ap: ap.set_defaults(account=DEFAULT_ACCOUNT))
