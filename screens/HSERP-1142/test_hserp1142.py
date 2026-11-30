"""HSERP-1142 — 권한 관리 / 알림 채널 / 로그·감사 (TMS/IWS, IWS-TMS-025) — script test tự động (BẢN NHÁP).

Nguồn: Google Sheet `TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1142 (025)` (TC_SYS_001 … TC_SYS_043).
Khung theo `screens/HSERP-1128/test_hserp1128.py`.

PHẠM VI — đọc trước khi tin kết quả
- Chỉ ĐỌC, không có --allow-create. Ca tự động (tài khoản mặc định HOANGNHAT = 시스템관리자):
    001 (UI Quyền mặc định theo vai trò), 003 (ô quyền mặc định disabled — chỉ kiểm thuộc tính, KHÔNG click),
    007 (UI tab Quản lý quyền theo người dùng),
    021 (UI Nhật ký / Kiểm toán), 038 (lọc vai trò có 권한 미부여), 039 (nhóm 설정 read-only — chỉ kiểm text).
- Ca còn lại vào MANUAL_CASES (ghi dữ liệu / cần nhiều tài khoản / giả lập lỗi / cần ERP / chưa chốt tiêu chí).
- BẢN NHÁP: selector dựa trên nhãn tiếng Hàn trong testcase, CHƯA dò DOM thật (lượt sinh script chạy ngầm
  không chạy được probe). Lỗi selector / không thấy màn => BLOCKED, không phải FAIL.
- `기준 확인`: điểm chưa chốt trong Sheet ghi vào `note`, không kết luận FAIL.

CÁCH CHẠY (từ thư mục gốc dự án)
    python -X utf8 screens/HSERP-1142/test_hserp1142.py --cases 001 --headless [--account HOANGNHAT]
KẾT QUẢ: evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}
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
from tms_auth import auto_login, load_env_creds, resolve_creds  # noqa: F401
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
MENU_GROUP = "설정"
MENU_PERM = "권한 관리"
MENU_LOG = "로그 / 감사"
ROLES = ["사용자", "관리자", "시스템관리자"]
PERM_ITEMS = ["업무 등록", "업무 수정", "보고서 작성", "보고서 검토·확정", "지시사항 생성", "회의록 관리", "회의록 조회",
              "계정 / 프로필", "알림 설정", "공개 범위 기본값", "업무 유형 관리", "권한 관리", "알림 채널 관리", "로그 / 감사기준"]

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
    print(f"  {mark} TC_SYS_{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"TC_SYS_{tc}", "name": name, "status": status, **details,
                     "video_start_s": _cur_start, "video_end_s": round(time.time() - _T0, 1)})
    _dump_progress()


def ss(page: Page, name: str):
    if _pc is not None and _pc.shot(name):  # --evidence per-case: ảnh nằm trong screenshots/<TC>/
        return
    try:
        page.screenshot(path=f"{SSDIR}/screenshots/{name}.png", full_page=True)
        print(f"    [ss] {name}.png")
    except Exception as e:  # noqa: BLE001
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
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(ms)


def wait_for_login(page: Page, timeout_s: int, creds=None) -> dict | None:
    page.goto(BASE + "/my-task", wait_until="domcontentloaded")
    if creds:
        print("\n>>> Đang tự điền form đăng nhập bằng tài khoản trong .env (không in mật khẩu).")
        auto_login(page, creds)
    else:
        print(f"\n>>> Hãy ĐĂNG NHẬP trong cửa sổ trình duyệt (chờ tối đa {timeout_s}s).\n")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            has = page.evaluate(f"() => !!sessionStorage.getItem('{TOKEN_KEY}')")
        except Exception:  # noqa: BLE001
            has = False
        if has:
            r = api(page, "GET", "/api/auth/login", None)
            if r["status"] == 200:
                d = r["data"]
                d = d.get("data") if isinstance(d, dict) and "data" in d else d
                return d if isinstance(d, dict) else {"raw": d}
        page.wait_for_timeout(2000)
    ss(page, "00_login_timeout")
    return None


def open_menu(page: Page, leaf: str, direct_path: str = "") -> bool:
    """Vào màn qua sidebar (nhóm 설정 -> mục `leaf`). Có --path thì đi thẳng."""
    try:
        if direct_path:
            page.goto(BASE + direct_path, wait_until="domcontentloaded")
            settle(page)
            return page.get_by_text(leaf, exact=False).count() > 0
        page.goto(BASE + "/my-task", wait_until="domcontentloaded")
        settle(page, 800)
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


def body_text(page: Page) -> str:
    return page.inner_text("body")


def missing(text: str, words) -> list[str]:
    return [w for w in words if w not in text]


def click_tab(page: Page, label: str) -> bool:
    try:
        page.get_by_text(label, exact=True).first.click()
        settle(page, 1000)
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- cases

def c001(page: Page, ctx: dict):
    t = body_text(page)
    ss(page, "C001_01_role_default_perm")
    if "역할별 기본 권한" not in t:
        return record("001", "UI Quyền mặc định theo vai trò", "BLOCKED", reason="không thấy tab '역할별 기본 권한' — kiểm menu/selector 설정 > 권한 관리")
    miss = missing(t, ["역할별 접근·동작 권한과 사용자별 추가 권한을 관리합니다.", "변경 이력", "사용자별 권한 관리"] + ROLES + PERM_ITEMS
                   + ["업무", "보고", "회의 및 지시", "허용", "미허용", "변경됨", "변경 사항이 없습니다.", "변경 취소", "저장"])
    record("001", "UI: mô tả, 2 tab, bảng quyền 3 vai trò, chú thích, nút Hủy/Lưu", "PASS" if not miss else "FAIL",
           missing_texts=miss, note="Khớp Figma xem ảnh C001_01 (nguồn nhóm/mục: Figma comment 15/10); chỉ kiểm text hiển thị")


def c003(page: Page, ctx: dict):
    if "역할별 기본 권한" not in body_text(page):
        return record("003", "Ô quyền mặc định disabled", "BLOCKED", reason="không thấy tab '역할별 기본 권한'")
    info = page.evaluate("""() => {
        const els = [...document.querySelectorAll('button, input[type=checkbox], [role=checkbox], [role=switch]')];
        const cell = els.filter(e => /허용|미허용/.test((e.innerText || e.getAttribute('aria-label') || '')) || e.matches('input[type=checkbox],[role=checkbox],[role=switch]'));
        const dis = e => e.disabled || e.getAttribute('aria-disabled') === 'true' || e.hasAttribute('data-disabled');
        return { total: cell.length, disabled: cell.filter(dis).length };
    }""")
    ss(page, "C003_01_cells")
    if info["total"] == 0:
        return record("003", "Ô quyền mặc định disabled", "BLOCKED", reason="không tìm thấy phần tử ô quyền (button/checkbox) — cần dò DOM", info=info)
    # Không click thử đổi (tránh tạo state chỉnh sửa); chỉ kiểm có ô disabled. Bước 2 'thử click' chạy tay.
    record("003", "Có ô quyền mặc định bị vô hiệu hóa (thuộc tính disabled)", "PASS" if info["disabled"] > 0 else "FAIL", **info,
           note="Chỉ kiểm thuộc tính disabled, không click thử; 2 ô đổi được (VD 관리자 보고서 검토·확정) phải enabled — xem ảnh C003_01")


def c007(page: Page, ctx: dict):
    if not click_tab(page, "사용자별 권한 관리"):
        return record("007", "UI tab người dùng", "BLOCKED", reason="không bấm được tab '사용자별 권한 관리'")
    t = body_text(page)
    ss(page, "C007_01_user_tab")
    has_search = page.get_by_placeholder(re.compile("이름.?부서")).count() > 0
    miss = missing(t, ["전체 역할", "접기", "추가", "권한을 확인할 사용자를 선택해주세요."])
    record("007", "UI tab người dùng: ô tìm, lọc vai trò, nhóm vai trò (Thu gọn), nhắc chọn user (bước 1)",
           "PASS" if has_search and not miss else "FAIL", search_box=has_search, missing_texts=miss,
           note="Bước 2-3 (chọn user, thu gọn nhóm) chưa tự động; phân biệt nguồn quyền (역할 기본/개별 추가) cần dữ liệu user — chạy tay")


def c008(page: Page, ctx: dict):
    if not click_tab(page, "사용자별 권한 관리"):
        return record("008", "Tìm user / lọc vai trò", "BLOCKED", reason="không bấm được tab '사용자별 권한 관리'")
    box = page.get_by_placeholder(re.compile("이름.?부서"))
    if box.count() == 0:
        return record("008", "Tìm user / lọc vai trò", "BLOCKED", reason="không thấy ô tìm '이름·부서 검색'")
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    settle(page, 1200)
    t = body_text(page)
    ss(page, "C008_01_no_match")
    empty = not any(r in t.split("전체 역할")[-1] for r in ("명",)) or "결과" in t
    box.first.fill("")
    settle(page, 800)
    record("008", "Từ khóa lạ -> danh sách trống (kiểm một phần)", "BLOCKED",
           reason="chưa dò được cấu trúc danh sách nhóm/số lượng để kiểm lọc đúng; chỉ chụp ảnh C008_01", observed_empty_hint=bool(empty),
           note="Lọc theo tên/phòng ban khớp và lọc vai trò 관리자 cần dò DOM — chạy tay hoặc dò thêm")


def c021(page: Page, ctx: dict):
    if not open_menu(page, MENU_LOG, ctx.get("path", "")):
        return record("021", "UI Nhật ký / Kiểm toán", "BLOCKED", reason="không vào được menu 설정 > 로그 / 감사")
    t = body_text(page)
    ss(page, "C021_01_log_view")
    if "로그 조회" not in t:
        return record("021", "UI Nhật ký / Kiểm toán", "BLOCKED", reason="không thấy tab '로그 조회' sau khi vào menu")
    miss = missing(t, ["로그 조회", "기록 기준", "기간", "최근 7일", "로그 구분", "처리 결과", "검색", "조건 초기화", "상세 필터",
                       "발생 일시", "구분", "행위자", "대상", "동작", "변경 요약", "결과", "전체", "페이지당 20건"])
    record("021", "UI: 2 tab, bộ lọc (mặc định 7 ngày), cột bảng, tổng N, 20/trang", "PASS" if not miss else "FAIL",
           missing_texts=miss, note="기준 확인: quyền xem log của Admin (confirm). Đúng Figma xem ảnh C021_01; phân trang kiểm bằng mắt")


def c038(page: Page, ctx: dict):
    if not click_tab(page, "사용자별 권한 관리"):
        return record("038", "Lọc vai trò có 권한 미부여", "BLOCKED", reason="không bấm được tab '사용자별 권한 관리'")
    try:
        page.get_by_role("button", name=re.compile("전체 역할")).first.click()
        page.wait_for_timeout(700)
    except Exception:  # noqa: BLE001
        return record("038", "Lọc vai trò có 권한 미부여", "BLOCKED", reason="không mở được dropdown '전체 역할'")
    t = body_text(page)
    ss(page, "C038_01_role_filter")
    has_opt = "권한 미부여" in t
    page.keyboard.press("Escape")
    record("038", "Dropdown vai trò có lựa chọn '권한 미부여' (bước 1)", "PASS" if has_opt else "FAIL", has_option=has_opt,
           note="Bước 2-3 (chia 3 nhóm có số lượng, chỉ nhóm 권한 미부여) chưa tự động — xem ảnh C038_01 / chạy tay")


def c039(page: Page, ctx: dict):
    t = body_text(page)
    if "역할별 기본 권한" not in t:
        return record("039", "Nhóm 설정 read-only", "BLOCKED", reason="không thấy tab '역할별 기본 권한'")
    ss(page, "C039_01_settings_group")
    need = ["본인 조회·수정", "접근 불가", "조회만", "조회·변경", "사용자 권한 부여·회수", "사용자·관리자 권한 조정", "조회·관리"]
    miss = missing(t, need)
    record("039", "Nhóm 설정 hiển thị đủ các text design (bước 2)", "PASS" if not miss else "FAIL", missing_texts=miss,
           note="Bước 3 (thử click, không mở modal, số chưa lưu không tăng) chạy tay; Figma 15–16/10 đã chốt read-only")


CASES = [("001", c001), ("003", c003), ("007", c007),("021", c021), ("038", c038), ("039", c039)]
_NEEDS = {"021": MENU_LOG}


# ---------------------------------------------------------------- main

def main():
    global SSDIR, _pc
    ap = argparse.ArgumentParser(description="HSERP-1142 권한 관리 / 로그·감사 — TMS QA tự động (chỉ đọc)")
    ap.add_argument("--cases", default="", help="vd 001,021 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="route trực tiếp tới màn")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--list-cases", action="store_true")
    ap.add_argument("--manual-login", action="store_true")
    ap.add_argument("--account", default="HOANGNHAT", help="HIEN/TRANG/HOANGNHAT/PHONG/PHONG2/QATEST02 (mặc định HOANGNHAT = 시스템관리자)")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--evidence", choices=("full", "per-case"), default="full",
                    help="full = một video cả màn (mặc định) · per-case = mỗi ca một video + ảnh theo Test case ID, có con trỏ và khung đỏ")
    args = ap.parse_args()
    if args.list_cases:
        print(json.dumps({"auto": [c for c, _ in CASES], "manual": list(MANUAL_CASES), "evidence": ["full", "per-case"]}))
        return

    wanted = {c.strip().replace("TC_SYS_", "").zfill(3) for c in args.cases.split(",") if c.strip()}
    want = lambda c: not wanted or c in wanted  # noqa: E731
    _ctx["path"] = args.path

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", "runs", f"{now_kst():%Y-%m-%d_%H%M}_auto")
    for sub in ("screenshots", "video", "data", "trace", "report"):
        os.makedirs(os.path.join(SSDIR, sub), exist_ok=True)
    print(f"HSERP-1142 — bằng chứng lưu ở {SSDIR}")
    _pc = PerCase(args.evidence, _results, {"width": 1280, "height": 900})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul",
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
        leaf = _NEEDS.get(code, MENU_PERM)
        # ca 021 tự mở menu log trong hàm; các ca còn lại bắt đầu từ màn 권한 관리 (tab mặc định)
        tc_full = f"TC_SYS_{code}"
        try:
            with _pc.case(tc_full, page) as pg:
                if code != "021" and not open_menu(pg, leaf, args.path):
                    record(code, "Vào màn 권한 관리", "BLOCKED", reason="không bấm được menu 설정 > 권한 관리 — truyền --path hoặc sửa MENU_PERM")
                else:
                    fn(pg, _ctx)
        except Exception as e:  # noqa: BLE001
            record(code, "lỗi script", "BLOCKED", err=f"{type(e).__name__}: {str(e).splitlines()[-1][:250] if str(e) else ''}")
        _pc.attach(tc_full)

    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "data", "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1142", "run_at": now_kst().isoformat(), "me": _ctx.get("me"), "results": _results},
                  f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1142 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    print(f"\n  Kết quả: {SSDIR}\\data\\results.json")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
