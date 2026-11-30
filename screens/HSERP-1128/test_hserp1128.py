"""HSERP-1128 — 회의 후속 조치 / Việc sau cuộc họp (TMS/IWS, IWS-TMS-011) — script test tự động.

Sinh từ testcase: Google Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1128 (011)`
(TC_FUP_001 … TC_FUP_025). Khung giống `test_hserp1132.py` / `test_hserp1120.py`
(đăng nhập thủ công, record(), results.json + trace.zip).

PHẠM VI — đọc trước khi tin kết quả
- Toàn bộ ca tự động ở đây là CHỈ ĐỌC, không tạo/sửa/xoá dữ liệu nên không có cờ --allow-create:
    001 (UI tổng thể), 002 (mở rộng dòng con), 003 (sắp xếp), 005 (tìm tên), 006 (loại họp),
    008 (danh sách trạng thái), 009 (Làm mới), 010 (rút gọn người tham dự), 012 (cột người soạn 10 ký tự),
    013 (cuộn vô hạn), 014 (click dòng họp), 024 (không có nút sửa/xóa), 025 (số liệu thẻ tóm tắt).
- Không tự động (in SKIP + lý do): 004 (chọn tuần — chưa dò selector), 007 (dropdown người soạn),
  011, 015, 016 (popover / side modal / chi tiết TMS), 017, 018 (đăng ký việc sau họp — tạo việc TMS thật),
  019 (đổi trạng thái — ghi dữ liệu, cần 2 tài khoản), 020-023 (cần nhiều tài khoản; 021-023 chờ Q&A #29).
- Nhiều ca phụ thuộc DỮ LIỆU CÓ SẴN trong tuần hiện tại (cuộc họp có việc sau họp, >20 cuộc họp cho 013,
  tên người soạn dài cho 012…). Thiếu dữ liệu => BLOCKED kèm lý do, KHÔNG phải FAIL.
- Cách tính thẻ tóm tắt chưa có trong spec (sheet note) — 025 kiểm theo suy luận trong cột Expected; nếu FAIL
  hãy hỏi PM trước khi báo lỗi.
- Selector dựa trên nhãn tiếng Hàn trong testcase, CHƯA đối chiếu DOM thật; chưa có API. Lỗi selector =>
  BLOCKED. Lần đầu chạy `--cases 001` để dò.

ĐĂNG NHẬP: script KHÔNG nhập mật khẩu; mở trình duyệt có giao diện và chờ bạn tự đăng nhập.

CÁCH CHẠY (từ thư mục screens/HSERP-1128/)
    python test_hserp1128.py
    python test_hserp1128.py --cases 001,025
    python test_hserp1128.py --path /<route>     # nếu biết route trực tiếp

KẾT QUẢ: evidence/runs/YYYY-MM-DD_HHMM_auto/
    screenshots/*.png · video/full_run.webm · data/results.json · trace/trace.zip · report/ (do make_report.py sinh)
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
from tms_auth import auto_login, load_env_creds, resolve_creds  # noqa: F401  (đăng nhập tự động bằng .env)
from evidence import PerCase  # noqa: E402  (bằng chứng theo ca: video + ảnh theo Test case ID, con trỏ + khung đỏ)

try:  # URL web TMS lấy từ .env (TMS_BASE_URL) qua common/tms_config.py; thiếu thì dùng giá trị mặc định
    import os as _o, sys as _s
    _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))), "common"))
    from tms_config import load as _load_cfg
    BASE = _load_cfg()["base_url"]
except Exception:  # noqa: BLE001
    BASE = "https://d36zje9iki0bfb.cloudfront.net"
KST = timezone(timedelta(hours=9))
TOKEN_KEY = "tmsiws.at"
MENU_GROUP = "업무 관리"
MENU_LABEL = "회의 후속조치"
DATE_RE = re.compile(r"\d{4}\.\d{2}\.\d{2}")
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

sys.stdout.reconfigure(encoding="utf-8")

_results: list[dict] = []
_T0 = 0.0          # mốc bắt đầu video (giây epoch)
_cur_start = 0.0   # giây (so với đầu video) khi ca hiện tại bắt đầu
_ctx: dict = {}
_pc = None            # PerCase (common/evidence.py): bằng chứng theo ca khi --evidence per-case
SSDIR = ""


# ---------------------------------------------------------------- helpers

def _dump_progress():
    """Ghi tiến độ sau MỖI ca vào data/progress.json để chạy dở (máy tắt, quá giờ...) vẫn biết ca nào đã xong."""
    try:
        if SSDIR:
            with open(os.path.join(SSDIR, "data", "progress.json"), "w", encoding="utf-8") as f:
                json.dump({"updated": now_kst().isoformat(timespec="seconds"),
                           "results": [{"tc": r["tc"], "status": r["status"]} for r in _results]}, f, ensure_ascii=False)
    except OSError:
        pass


def record(tc: str, name: str, status: str, **details):
    mark = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}.get(status, "?")
    print(f"  {mark} TC_FUP_{tc} [{status}] {name}", details or "")
    _results.append({"tc": f"TC_FUP_{tc}", "name": name, "status": status, **details,
                     "video_start_s": _cur_start, "video_end_s": round(time.time() - _T0, 1)})
    _dump_progress()


def ss(page: Page, name: str):
    if _pc is not None and _pc.shot(name):  # --evidence per-case: ảnh nằm trong screenshots/<TC>/
        return
    try:
        page.screenshot(path=f"{SSDIR}/screenshots/{name}.png", full_page=True)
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
        print("\n>>> Đang tự điền form đăng nhập bằng tài khoản trong .env (không in mật khẩu).")
        auto_login(page, creds)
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
            grp = page.get_by_text(MENU_GROUP).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(500)
        page.get_by_text(MENU_LABEL, exact=False).first.click()
        settle(page)
        return True
    except Exception:
        return False


def table_data(page: Page) -> dict:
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


def total_count(page: Page):
    m = re.search(r"총\s*([\d,]+)\s*건", page.inner_text("body"))
    return int(m.group(1).replace(",", "")) if m else None


def card_values(page: Page) -> dict:
    """Đọc số trên 5 thẻ tóm tắt: nhãn rồi (cùng dòng hoặc dòng kế) là số."""
    txt = page.inner_text("body")
    out = {}
    for c in CARDS:
        m = re.search(re.escape(c) + r"\s*[:：]?\s*(\d[\d,]*)", txt)
        if m:
            out[c] = int(m.group(1).replace(",", ""))
    return out


def meeting_rows(td: dict) -> list:
    """Chỉ dòng cuộc họp (Parent). Dòng con (↳) bị loại."""
    return [r for r in td["rows"] if r and not r[0].lstrip().startswith("↳")]


def child_rows(td: dict) -> list:
    return [r for r in td["rows"] if r and r[0].lstrip().startswith("↳")]


def open_dropdown_options(page: Page, label: str) -> list[str]:
    """Dropdown của app KHÔNG dùng role=option: lựa chọn là <span>/<div> thường. Đánh dấu mọi phần tử
    có sẵn trước khi bấm, rồi lấy phần tử lá MỚI xuất hiện và gắn data-qa-opt=1 để bấm lại được."""
    try:
        page.evaluate("() => document.querySelectorAll('[data-qa-opt]').forEach(e => e.removeAttribute('data-qa-opt'))")
        page.evaluate("() => document.querySelectorAll('body *').forEach(e => e.setAttribute('data-qa-pre', '1'))")
        page.get_by_role("button", name=re.compile(re.escape(label))).first.click()
        page.wait_for_timeout(600)
        return page.evaluate("""() => {
            const out = [];
            for (const e of document.querySelectorAll('body *:not([data-qa-pre])')) {
                if (e.children.length === 0 && (e.innerText || '').trim()) {
                    e.setAttribute('data-qa-opt', '1');
                    out.push(e.innerText.trim());
                }
            }
            return out;
        }""")
    except Exception:
        return []


def pick_option(page: Page, text: str):
    page.locator('[data-qa-opt="1"]').filter(has_text=re.compile(rf"^\s*{re.escape(text)}\s*$")).first.click()


# ---------------------------------------------------------------- cases

def c001(page: Page, ctx: dict):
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


def c002(page: Page, ctx: dict):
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
    page.wait_for_timeout(800)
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
    except Exception:
        pass


def c003(page: Page, ctx: dict):
    td = table_data(page)
    ci_d, ci_n = col(td, "회의일자"), col(td, "회의명")
    rows = meeting_rows(td)
    if ci_d < 0 or len(rows) < 2:
        return record("003", "Sắp xếp danh sách", "BLOCKED", reason="<2 cuộc họp hoặc không thấy cột 회의일자", rows=len(rows))
    dates = [m.group(0) for r in rows if len(r) > ci_d and (m := DATE_RE.search(r[ci_d]))]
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


def c005(page: Page, ctx: dict):
    box = page.get_by_placeholder(re.compile("회의명"))
    td = table_data(page)
    rows = meeting_rows(td)
    ci = col(td, "회의명")
    if box.count() == 0 or not rows or ci < 0:
        return record("005", "Tìm theo tên họp", "BLOCKED", reason="thiếu ô tìm / bảng trống / không thấy cột 회의명")
    kw = rows[0][ci].strip()[:2]
    box.first.fill(kw)
    box.first.press("Enter")
    settle(page, 1200)
    td1 = table_data(page)
    names = [r[ci] for r in meeting_rows(td1) if len(r) > ci]
    bad = [n for n in names if kw.lower() not in n.lower()]
    ss(page, "C005_01_keyword")
    box.first.fill("ZZ_QA_AI_KHONG_TON_TAI_9876")
    box.first.press("Enter")
    settle(page, 1200)
    empty = len(meeting_rows(table_data(page))) == 0 or total_count(page) == 0
    ss(page, "C005_02_no_match")
    box.first.fill("")
    box.first.press("Enter")
    settle(page, 1200)
    record("005", "Từ khoá khớp -> chỉ thấy họp chứa từ khoá; từ khoá lạ -> trống",
           "PASS" if names and not bad and empty else "FAIL",
           keyword=kw, rows=len(names), not_containing=bad[:3], empty_state_ok=empty,
           note="Nhấn Enter để tra cứu; nếu app chỉ nhận nút 조회 thì ca có thể BLOCKED/FAIL giả — xem ảnh")


def c006(page: Page, ctx: dict):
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
            if v != "회의" or not opts:
                rs = page.get_by_role("button", name=re.compile("초기화"))
                if rs.count():  # sau khi chọn, nút đổi tên theo giá trị -> reset để về '회의 유형'
                    rs.first.click()
                    settle(page, 800)
                opts = open_dropdown_options(page, "회의 유형")
            pick_option(page, v)
            btn = page.get_by_role("button", name=re.compile("조회"))
            if btn.count():
                btn.first.click()
            settle(page, 1000)
            td = table_data(page)
            labels = [(r[1].split("\n")[1].strip() if len(r) > 1 and "\n" in r[1] else "") for r in meeting_rows(td)]
            counts[v] = {"rows": len(labels), "total": total_count(page)}
            if set(labels) - {v}:
                bad[v] = sorted(set(labels))
            ss(page, f"C006_filter_{v}")
            if v == "회의":
                opts = []
        except Exception as e:
            bad[v] = f"lỗi: {str(e)[:80]}"
    page.keyboard.press("Escape")
    ok = not miss and not bad
    record("006", "Dropdown 회의 유형 có 전체/회의/임원회의 và lọc đúng loại", "PASS" if ok else "FAIL",
           options=first_opts, missing_options=miss, mismatches=bad, counts=counts,
           note="기준 확인: màn thật hiện 회의 / 임원회의, testcase ghi 일반 / 임원 (Sheet vòng 2 đã ghi nhận)")


def c008(page: Page, ctx: dict):
    opts = open_dropdown_options(page, "업무 상태")
    ss(page, "C008_01_status_dropdown")
    page.keyboard.press("Escape")
    need = ["전체", "해야 할 일", "진행중", "보류", "완료", "반려", "제외"]
    miss = [o for o in need if not any(o in x for x in opts)]
    if not opts:
        return record("008", "Dropdown 업무 상태", "BLOCKED", reason="không mở được dropdown")
    record("008", "Dropdown 업무 상태 đủ 7 giá trị TMS", "PASS" if not miss else "FAIL", options=opts, missing=miss,
           note="Phần lọc 'chỉ hiện họp có việc ở trạng thái đó' + dòng con hiện tất cả hay chỉ task khớp "
                "(sheet đang hỏi PM) chạy tay")


def c009(page: Page, ctx: dict):
    box = page.get_by_placeholder(re.compile("회의명"))
    reset = page.get_by_role("button", name=re.compile("초기화"))
    if box.count() == 0 or reset.count() == 0:
        return record("009", "Làm mới", "BLOCKED", reason="thiếu ô tìm hoặc nút 초기화")
    before = total_count(page)
    box.first.fill("ZZ_QA_AI_9876")
    box.first.press("Enter")
    settle(page, 1000)
    reset.first.click()
    settle(page, 1200)
    ok = box.first.input_value() == "" and total_count(page) == before
    ss(page, "C009_01_after_reset")
    record("009", "초기화 xoá điều kiện, tra cứu lại về mặc định", "PASS" if ok else "FAIL",
           total_before=before, total_after=total_count(page), search_box_value=box.first.input_value(),
           note="Chỉ kiểm điều kiện tên họp; kết hợp loại/người soạn/trạng thái chạy tay")


def c010(page: Page, ctx: dict):
    td = table_data(page)
    ci = col(td, "참석자")
    rows = meeting_rows(td)
    if ci < 0 or not rows:
        return record("010", "Rút gọn người tham dự", "BLOCKED", reason="không thấy cột 참석자 / không có dòng")
    vals = [r[ci] for r in rows if len(r) > ci]
    pat = re.compile(r"^(-|[^,]+|[^,]+,\s*[^,]+|[^,]+,\s*[^,]+\s외\s*\d+명)$")  # tên có thể chứa dấu cách/ngoặc
    bad = [v for v in vals if not pat.match(v.strip())]
    # kiểm số: '외 N명' — N = tổng - 2, không thể xác minh tổng từ danh sách => chỉ kiểm định dạng
    record("010", "Định dạng '-', 'A', 'A, B', 'A, B 외 N명' (chỉ kiểm mẫu chữ)", "PASS" if not bad else "FAIL",
           checked=len(vals), bad_format=bad[:5], sample=vals[:4],
           note="Đúng số N, thứ tự theo đăng ký, một dòng + '…', không avatar: cần đối chiếu dữ liệu — chạy tay")


def c012(page: Page, ctx: dict):
    td = table_data(page)
    ci = col(td, "작성자")
    rows = meeting_rows(td)
    vals = [r[ci] for r in rows if ci >= 0 and len(r) > ci]
    if ci < 0 or not vals:
        return record("012", "Cột 작성자 10 ký tự", "BLOCKED", reason="không thấy cột 작성자 / không có dòng")
    over = [v for v in vals if len(v) > 13]  # 10 ký tự + "..." = 13
    trunc = [v for v in vals if v.endswith("...") or v.endswith("…")]
    bad = [v for v in vals if len(v.rstrip(".…")) > 10 and not (v.endswith("...") or v.endswith("…"))]
    record("012", "작성자 chuỗi >10 ký tự bị cắt thành 10 + '...'", "PASS" if not over and not bad else "FAIL",
           samples=vals[:4], truncated_seen=len(trunc), too_long=over[:3],
           note="Tooltip khi hover bản bị cắt chạy tay; nếu không có chuỗi dài nào trong tuần thì ca chưa được kiểm thật")


def c013(page: Page, ctx: dict):
    total = total_count(page)
    if total is None or total <= 20:
        return record("013", "Cuộn vô hạn", "BLOCKED", reason="tuần hiện tại có ≤20 cuộc họp — cần tuần có >20", total=total)
    calls = []
    page.on("response", lambda r: calls.append(r.url.replace(BASE, "")[:160])
            if "/api/" in r.url and r.request.method == "GET" else None)
    page.reload()
    settle(page, 1500)
    first = len(meeting_rows(table_data(page)))
    initial_calls = list(calls)
    steps = [first]
    for _ in range(6):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); window.scrollTo(0, document.body.scrollHeight); }")
        page.wait_for_timeout(1500)  # chờ tải trang kế
        steps.append(len(meeting_rows(table_data(page))))
        if steps[-1] == steps[-2]:
            break
    ss(page, "C013_01_scrolled")
    ok = first == 20 and steps[-1] == total and all(b - a in (20, total - a) for a, b in zip(steps, steps[1:]) if b != a)
    record("013", "Tải 20 họp/lần, cuộn tải thêm tới đủ '총 N건'", "PASS" if ok else "FAIL",
           total=total, row_counts_by_scroll=steps, api_calls_initial=initial_calls[-6:], api_calls_after=calls[len(initial_calls):][-8:],
           note="Giữ trạng thái mở rộng/vị trí cuộn và việc 'không gọi API thừa' cần trace/network — chạy tay. "
                "Nếu first != 20, xem api_calls để biết page size thật (spec: 20)")


def c014(page: Page, ctx: dict):
    td = table_data(page)
    rows = meeting_rows(td)
    if not rows:
        return record("014", "Click dòng họp", "BLOCKED", reason="không có cuộc họp")
    before = page.url
    page.locator('[role="button"]').filter(has_text=DATE_RE).first.locator("div.min-w-0").first.click()
    settle(page)
    ss(page, "C014_01_after_click")
    moved = page.url != before
    body = page.inner_text("body")
    page.go_back()
    settle(page, 1000)
    back_ok = page.get_by_text(MENU_LABEL).count() > 0 and page.get_by_text("참여 회의").count() > 0
    record("014", "Click dòng họp -> màn chi tiết biên bản IWS; Back về lại", "PASS" if moved and back_ok else "FAIL",
           url_changed=moved, back_to_followup=back_ok, from_url=before,
           note="'Không sửa biên bản trực tiếp ở màn này' và quyền IWS xem ảnh C014_01 — chạy tay")
    ctx["detail_text_len"] = len(body)


def c024(page: Page, ctx: dict):
    btns = page.get_by_role("button").all_inner_texts()
    bad = [b for b in btns if re.search(r"수정|삭제|편집", b)]
    record("024", "Màn không có nút sửa/xóa (bước 1)", "PASS" if not bad else "FAIL", edit_delete_buttons=bad[:5],
           note="Bước 2-3 (xóa task ở TMS / biên bản ở IWS rồi tra cứu lại) ghi dữ liệu — chạy tay")


def c025(page: Page, ctx: dict):
    cards = card_values(page)
    if len(cards) < len(CARDS):
        return record("025", "Số liệu thẻ", "BLOCKED", reason="không đọc đủ 5 thẻ bằng regex", cards=cards)
    total = total_count(page)
    td = table_data(page)
    ci = col(td, "후속조치")
    parents = meeting_rows(td)
    loaded_all = total is not None and len(parents) == total
    fups = sum(int(re.search(r"\d+", r[ci]).group(0)) for r in parents
               if ci >= 0 and len(r) > ci and re.search(r"\d+", r[ci])) if ci >= 0 else None
    checks = {"참여 회의 == 총 N건": cards["참여 회의"] == total}
    if loaded_all and fups is not None:
        checks["후속조치 업무 == tổng cột 후속조치"] = cards["후속조치 업무"] == fups
    status_sum = cards["진행중"] + cards["지연"] + cards["완료"]
    checks["진행중+지연+완료 ≤ 후속조치 업무"] = status_sum <= cards["후속조치 업무"]
    record("025", "Thẻ tóm tắt khớp danh sách (suy luận từ cột Expected)", "PASS" if all(checks.values()) else "FAIL",
           cards=cards, total=total, followup_sum_in_table=fups, all_rows_loaded=loaded_all, checks=checks,
           note="Định nghĩa thẻ chưa có trong spec (sheet note) — FAIL cần hỏi PM trước khi báo lỗi. "
                "Nếu chưa tải hết dòng (cuộn vô hạn) thì bỏ kiểm tổng 후속조치")


# ---------------------------------------------------------------- main

def _mark_pre(page: Page):
    page.evaluate("() => document.querySelectorAll('body *').forEach(e => e.setAttribute('data-qa-pre', '1'))")


def _new_text(page: Page) -> str:
    """Văn bản của các phần tử MỚI xuất hiện sau _mark_pre (popover / modal / panel)."""
    return page.evaluate("""() => [...document.querySelectorAll('body *:not([data-qa-pre])')]
        .filter(e => e.children.length === 0).map(e => (e.innerText || '').trim()).filter(Boolean).join(' | ')""")


def c004(page: Page, ctx: dict):
    before_total = total_count(page)
    opts = open_dropdown_options(page, "주차")
    ss(page, "C004_01_week_picker")
    if not opts:
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="không mở được bộ chọn tuần (nút chứa '주차')")
    try:
        pick_option(page, "지난주")
        page.wait_for_timeout(400)
        page.get_by_role("button", name=re.compile("^\\s*적용\\s*$")).first.click()  # lịch có nút 적용 (áp dụng)
    except Exception:
        page.keyboard.press("Escape")
        return record("004", "Tra cứu theo tuần", "BLOCKED", reason="không chọn được mục '지난주'", options=opts[:20])
    settle(page, 1500)
    total = total_count(page)
    cards = card_values(page)
    # tải hết dòng để kiểm ngày họp
    for _ in range(6):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); }")
        page.wait_for_timeout(900)
    td = table_data(page)
    ci = col(td, "회의일자")
    dates = sorted({r[ci] for r in meeting_rows(td) if ci >= 0 and len(r) > ci and DATE_RE.fullmatch(r[ci].strip())})
    in_range = all("2026.11.16" <= d <= "2026.11.22" for d in dates) if dates else True
    ss(page, "C004_02_week4")
    ok = in_range and cards.get("참여 회의") == total
    record("004", "Chọn tuần -> chỉ họp trong tuần (gồm 2 đầu); thẻ và 총 N건 cập nhật cùng lúc",
           "PASS" if ok else "FAIL", week_before_total=before_total, week4_total=total, cards=cards,
           dates=dates, all_dates_in_16_22=in_range, options=opts[:12],
           note="Chỉ kiểm tuần 4 (16–22/11); tuần có cuộc họp ngày biên (Thứ Hai/Chủ Nhật) và tuần rỗng chạy tay")


def c007(page: Page, ctx: dict):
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
    except Exception as e:
        page.keyboard.press("Escape")
        return record("007", "Dropdown Người soạn", "BLOCKED", reason=f"không chọn/tra cứu được: {str(e)[:100]}", options=opts[:15])
    settle(page, 1500)
    for _ in range(6):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); }")
        page.wait_for_timeout(900)
    td = table_data(page)
    ci = col(td, "작성자")
    rows = meeting_rows(td)
    writers = [r[ci] for r in rows if ci >= 0 and len(r) > ci]
    bad = [w for w in writers if base not in w]
    total = total_count(page)
    ss(page, "C007_02_filtered")
    record("007", "Dropdown Người soạn: có ô tìm, lọc đúng người", "PASS" if has_search and writers and not bad else "FAIL",
           picked=name, search_box=has_search, rows=len(writers), total=total, other_writers=bad[:3],
           note="Tìm theo tên/tên team trong ô tìm của dropdown chạy tay; ở đây chỉ kiểm chọn 1 người rồi 조회")


def c011(page: Page, ctx: dict):
    td = table_data(page)
    ci = col(td, "참석자")
    target = next((r for r in meeting_rows(td) if ci >= 0 and len(r) > ci and re.search(r"외\s*\d+명", r[ci])), None)
    if target is None:
        return record("011", "Popover người tham dự", "BLOCKED", reason="không có cuộc họp nào hiện '외 N명'")
    name = target[1].split("\n")[0].strip()
    cell = page.locator('[role="button"]').filter(has_text=name).first.locator(":scope > *").nth(ci)
    _mark_pre(page)
    cell.hover()
    page.wait_for_timeout(800)
    txt = _new_text(page)
    how = "hover"
    if not txt:
        cell.click()
        page.wait_for_timeout(800)
        txt = _new_text(page)
        how = "click"
    ss(page, "C011_01_popover")
    m = re.search(r"참석자\s*\(?\s*\d+\s*\)?\s*명", txt)
    title = m.group(0) if m else ""
    if not txt:
        return record("011", "Popover người tham dự", "BLOCKED", reason="không thấy popover sau hover/click", meeting=name)
    ok_title = bool(re.fullmatch(r"참석자 \d+명", title))
    record("011", "Popover '참석자 {n}명' + danh sách Tên(Tổ chức)", "PASS" if ok_title else "FAIL",
           meeting=name, opened_by=how, title_found=title, popover_text=txt[:160],
           note="Sheet/Figma: tiêu đề '참석자 3명' (không có ngoặc). Thanh cuộn khi >5 người chưa kiểm (thiếu dữ liệu)")


def c015(page: Page, ctx: dict):
    icon = page.get_by_label("회의록 미리보기")
    if icon.count() == 0:
        return record("015", "Icon biên bản -> xem trước", "BLOCKED", reason="không thấy icon '회의록 미리보기'")
    before = page.url
    _mark_pre(page)
    icon.first.click()
    page.wait_for_timeout(1200)
    txt = _new_text(page)
    same = page.url == before
    ss(page, "C015_01_preview")
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    record("015", "Click icon biên bản -> side modal xem trước, không chuyển trang",
           "PASS" if same and len(txt) > 20 else "FAIL", url_unchanged=same, modal_text_len=len(txt), modal_text=txt[:160],
           note="Xem ảnh C015_01 đối chiếu nội dung xem trước với biên bản gốc")


def c016(page: Page, ctx: dict):
    td = table_data(page)
    ci = col(td, "후속조치")
    target = next((r for r in meeting_rows(td) if ci >= 0 and len(r) > ci and re.search(r"[1-9]\d*", r[ci])), None)
    if target is None:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED", reason="không có cuộc họp nào có việc sau họp")
    name = target[1].split("\n")[0].strip()
    page.locator('[role="button"]').filter(has_text=name).first.get_by_label("후속조치 펼치기").first.click()
    page.wait_for_timeout(1000)
    kids = child_rows(table_data(page))
    if not kids:
        return record("016", "Click dòng con -> chi tiết TMS", "BLOCKED", reason="không thấy dòng con sau khi mở rộng", meeting=name)
    title = kids[0][1].strip()
    before = page.url
    _mark_pre(page)
    page.locator('[role="button"]').filter(has_text=title).first.locator(":scope > *").nth(1).click()
    page.wait_for_timeout(1500)
    txt = _new_text(page)
    moved = page.url != before
    ss(page, "C016_01_task_detail")
    shown = title in txt or title in page.inner_text("body") and (moved or len(txt) > 20)
    url_now = page.url
    if moved:
        page.go_back()
        settle(page, 1000)
    else:
        page.keyboard.press("Escape")
    record("016", "Click dòng con (loại việc của tôi) -> chi tiết TMS đúng task", "PASS" if shown else "FAIL",
           task=title, url_changed=moved, url_after=url_now.replace(BASE, ""), new_text=txt[:160],
           note="Chỉ kiểm 1 dòng con. Dòng con 협업 업무, task con, quyền sửa/chỉ xem trong chi tiết chạy tay")


CASES = [("001", c001), ("002", c002), ("003", c003), ("005", c005), ("006", c006), ("008", c008),
         ("009", c009), ("010", c010), ("012", c012), ("013", c013), ("014", c014), ("024", c024), ("025", c025)]
CASES = sorted(CASES + [("004", c004), ("007", c007), ("011", c011), ("015", c015), ("016", c016)], key=lambda x: x[0])


def main():
    global SSDIR, _pc
    ap = argparse.ArgumentParser(description="HSERP-1128 회의 후속 조치 — TMS QA tự động (chỉ đọc)")
    ap.add_argument("--cases", default="", help="vd 001,025 (mặc định: tất cả)")
    ap.add_argument("--path", default="", help="route trực tiếp tới màn")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--list-cases", action="store_true", help="in danh sách ca (JSON: auto/manual) rồi thoát, không mở trình duyệt")
    ap.add_argument("--manual-login", action="store_true", help="tự đăng nhập tay (mặc định: tự đăng nhập bằng .env)")
    ap.add_argument("--account", default="HIEN", help="tiền tố khoá trong .env: HIEN, TRANG, HOANGNHAT, PHONG, PHONG2, QATEST02 (mặc định HIEN)")
    ap.add_argument("--headless", action="store_true", help="không hiện cửa sổ trình duyệt (batch dùng chế độ này; vẫn tự đăng nhập bằng .env)")
    ap.add_argument("--evidence", choices=("full", "per-case"), default="full",
                    help="full = một video cả màn (mặc định, batch dùng) · per-case = mỗi ca một video + ảnh theo Test case ID, có con trỏ và khung đỏ")
    args = ap.parse_args()
    if args.list_cases:
        print(json.dumps({"auto": [c for c, _ in CASES], "manual": list(MANUAL_CASES), "evidence": ["full", "per-case"]}))
        return

    wanted = {c.strip().zfill(3) for c in args.cases.split(",") if c.strip()}
    want = lambda c: not wanted or c in wanted  # noqa: E731

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", "runs", f"{now_kst():%Y-%m-%d_%H%M}_auto")
    _n = 1
    while os.path.exists(SSDIR):  # hai lần chạy cùng phút: không để ghi đè lên nhau (vẫn kết thúc bằng _auto cho batch)
        _n += 1
        SSDIR = os.path.join(here, "evidence", "runs", f"{now_kst():%Y-%m-%d_%H%M}_{_n}_auto")
    for sub in ("screenshots", "video", "data", "trace", "report"):
        os.makedirs(os.path.join(SSDIR, sub), exist_ok=True)
    print(f"HSERP-1128 — bằng chứng lưu ở {SSDIR}")
    _pc = PerCase(args.evidence, _results)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      timezone_id="Asia/Seoul", **_pc.video_kwargs(SSDIR))
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        global _T0
        _T0 = time.time()
        page.set_default_timeout(8000)  # không để 1 selector sai treo 30s/lần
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
        tc = f"TC_FUP_{code}"
        try:
            with _pc.case(tc, page) as pg:
                if not open_list(pg, args.path):  # mỗi ca bắt đầu từ trạng thái sạch
                    record(code, "Vào màn 회의 후속조치", "BLOCKED", reason="không bấm được menu — truyền --path hoặc sửa MENU_LABEL")
                else:
                    fn(pg, _ctx)
        except Exception as e:
            record(code, "lỗi script", "BLOCKED", err=str(e)[:300])
        _pc.attach(tc)
        continue
        # mỗi ca bắt đầu từ trạng thái sạch: tải lại màn để bỏ điều kiện/mở rộng còn sót
        if not open_list(page, args.path):
            record(code, "Vào màn 회의 후속조치", "BLOCKED", reason="không bấm được menu — truyền --path hoặc sửa MENU_LABEL")
            continue
        try:
            fn(page, _ctx)
        except Exception as e:
            record(code, "lỗi script", "BLOCKED", err=str(e)[:300])

    for code, (name, why) in MANUAL_CASES.items():
        if want(code):
            record(code, name, "SKIP", note=why)


def finish():
    with open(os.path.join(SSDIR, "data", "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1128", "run_at": now_kst().isoformat(), "me": _ctx.get("me"),
                   "results": _results}, f, ensure_ascii=False, indent=2)
    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1128 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    print(f"\n  Kết quả: {SSDIR}\\data\\results.json")
    print(f"  Trace:   npx playwright show-trace \"{SSDIR}\\trace\\trace.zip\"")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
