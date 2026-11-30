"""HSERP-1120 — 내 업무 메뉴 화면 (TMS/IWS, IWS-TMS-003) — script test tự động.

Dựng lại từ báo cáo QA ngày 2026-11-26 (`screenshots_hserp1120/report.html`) và quy trình
`.claude/commands/tms-qa-test.md`. Lần chạy đó làm tay trên Browser pane, nên script này
là bản tự động hoá đầu tiên.

PHẠM VI (đọc trước khi tin kết quả)
- Tự động, chỉ đọc (luôn chạy): 01, 03, 04, 06, 07 — kiểm bằng API của chính trang
  (`/api/tasks/my`, `/api/tasks/my/summary`) và chụp ảnh UI theo URL.
- Tự động, CÓ ghi dữ liệu (chỉ khi truyền --allow-create): 05, 13, 10 — tạo đúng 1 task
  tiền tố `[QA-AI]`, upload 1 file test vài byte.
- Chưa tự động (in SKIP, vẫn phải chạy tay): 02, 08, 09, 11, 12, 14, 15, 16 — cần thao tác
  date picker / dropdown / editor mà selector chưa được dò trên DOM thật.
- Selector UI (nút 업무 등록, ô tiêu đề, nút 창 닫기) dựa trên nhãn tiếng Hàn trong báo cáo,
  CHƯA được đối chiếu với DOM thật. Lỗi selector được ghi là BLOCKED, không phải FAIL.
- Tên trường API (dueDate, taskType, createdAt...) đoán theo báo cáo; nếu không thấy trường,
  ca đó ghi BLOCKED kèm danh sách key thực tế để sửa.

ĐĂNG NHẬP
Script KHÔNG nhập mật khẩu. Nó mở trình duyệt có giao diện tới trang TMS Test và chờ bạn tự
đăng nhập (token nằm trong sessionStorage `tmsiws.at`, chỉ sống trong đúng tab đó).

CÁCH CHẠY (từ thư mục screens/HSERP-1120/)
    python test_hserp1120.py                       # chỉ các ca đọc
    python test_hserp1120.py --allow-create        # thêm 05, 13, 10 (tạo task [QA-AI])
    python test_hserp1120.py --cases 01,06         # chọn ca
    python test_hserp1120.py --org-id 128          # 팀/부서 cho ca 03 (128 = 한성ERP프로젝트)

KẾT QUẢ
    evidence/auto_YYYYMMDD_HHMM/  -> *.png, results.json, trace.zip
    Xem trace: npx playwright show-trace evidence/auto_.../trace.zip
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
ALL_STATUSES = ["TODO", "IN_PROGRESS", "ON_HOLD", "REJECTED", "COMPLETED", "EXCLUDED"]
DONE_STATUSES = {"COMPLETED", "EXCLUDED"}
MANUAL_CASES = {
    "02": "업무 등록·수정 — đổi tiêu đề + hạn rồi đóng không lưu nội dung",
    "08": "담당자 지정·교체·해제 즉시 저장",
    "09": "날짜·상태·공개 범위·빈도·유형 즉시 저장",
    "11": "미저장 본문과 다른 필드 저장 분리",
    "12": "본문 전용 저장",
    "14": "저장 실패·재시도와 연속 변경 (chặn PATCH /tasks/{id}/status)",
    "15": "첨부 추가·삭제 즉시 반영",
    "16": "첨부 업로드 중 닫기와 실패 복구",
}

sys.stdout.reconfigure(encoding="utf-8")

_results: list[dict] = []
_created_ids: list = []
_ctx: dict = {}
SSDIR = ""


# ---------------------------------------------------------------- helpers

def record(tc: str, name: str, status: str, **details):
    """status: PASS | FAIL | BLOCKED | SKIP"""
    mark = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}.get(status, "?")
    print(f"  {mark} {tc} [{status}] {name}", details or "")
    _results.append({"tc": tc, "name": name, "status": status, **details})


def ss(page: Page, name: str):
    try:
        page.screenshot(path=f"{SSDIR}/{name}.png", full_page=True)
        print(f"    [ss] {name}.png")
    except Exception as e:
        print(f"    [ss-err] {name}: {e}")


def today_kst() -> datetime:
    return datetime.now(KST)


def week_range(d: datetime) -> tuple[str, str]:
    mon = d - timedelta(days=d.weekday())
    return mon.strftime("%Y-%m-%d"), (mon + timedelta(days=6)).strftime("%Y-%m-%d")


def pick(d: dict, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def items_of(body) -> list:
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ("content", "items", "data", "list", "tasks"):
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                inner = items_of(v)
                if inner:
                    return inner
    return []


def children_of(task: dict) -> list:
    v = pick(task, "children", "subTasks", "childTasks", default=[])
    return v if isinstance(v, list) else []


def api(page: Page, method: str, path: str, body=None) -> dict:
    """Gọi API trong chính tab đã đăng nhập, header Bearer lấy từ sessionStorage."""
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


def payload(r: dict):
    """API TMS bọc kết quả: {success, statusCode, code, message, data, ...} -> trả phần data."""
    d = r.get("data")
    if isinstance(d, dict) and "success" in d and "data" in d:
        return d["data"]
    return d


def list_query(scope="ALL", frm="", to="", sort="DEFAULT", statuses=None, extra="") -> str:
    q = f"scope={scope}&from={frm}&to={to}&sort={sort}"
    for s in statuses or ALL_STATUSES:
        q += f"&statuses={s}"
    return q + extra


def fetch_all(page: Page, query: str, size: int = 100, max_pages: int = 30) -> tuple[list, int]:
    """Lấy hết các trang của /api/tasks/my. Trả (items, http_status)."""
    out, status = [], 0
    for p in range(max_pages):
        r = api(page, "GET", f"/api/tasks/my?{query}&page={p}&size={size}", None)
        status = r["status"]
        if status != 200:
            break
        d = payload(r)
        chunk = items_of(d)
        out.extend(chunk)
        last = d.get("last") if isinstance(d, dict) else None
        if len(chunk) < size or last is True:
            break
    return out, status


def summary(page: Page, frm: str, to: str, scope="ALL") -> dict:
    r = api(page, "GET", f"/api/tasks/my/summary?scope={scope}&from={frm}&to={to}", None)
    d = payload(r)
    return d if r["status"] == 200 and isinstance(d, dict) else {}


def goto(page: Page, path: str, settle_ms: int = 2500):
    page.goto(BASE + path, wait_until="domcontentloaded")
    # SPA không có tín hiệu "đã render xong" ổn định -> đợi network rảnh rồi thêm chút cho bảng vẽ lại
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(settle_ms)


def toast_visible(page: Page, text: str, timeout: int = 4000) -> bool:
    try:
        page.get_by_text(text).first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:
        return False


def find_by_title(page: Page, title: str) -> list:
    t = today_kst()
    frm = (t - timedelta(days=90)).strftime("%Y-%m-%d")
    to = (t + timedelta(days=90)).strftime("%Y-%m-%d")
    items, _ = fetch_all(page, list_query(frm=frm, to=to))
    found = []
    stack = list(items)
    while stack:
        it = stack.pop()
        if pick(it, "title") == title:
            found.append(it)
        stack.extend(children_of(it))
    return found


# ---------------------------------------------------------------- login

def wait_for_login(page: Page, timeout_s: int, creds: tuple[str, str] | None = None) -> dict | None:
    goto(page, "/my-task", settle_ms=500)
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
                d = payload(r)
                return d if isinstance(d, dict) else {"raw": d}
        page.wait_for_timeout(2000)  # vòng chờ người dùng, không phải chờ UI
    ss(page, "00_login_timeout")
    return None


# ---------------------------------------------------------------- cases (đọc)

def c01(page: Page, ctx: dict):
    tc = "1120-01"
    frm, to = ctx["week"]
    s = summary(page, frm, to)
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200 or not s:
        return record(tc, "담당 업무 조회", "BLOCKED", http=st, summary=s)
    types = Counter(str(pick(i, "taskType", default="?")) for i in items)
    collab = sum(v for k, v in types.items() if "COLLAB" in k.upper())
    mine = len(items) - collab
    ok = (len(items) == s.get("total")
          and mine == s.get("myTask") and collab == s.get("collabTask"))
    for typ, shot in (("MY_WORK", "C01_01_my_work"), ("COLLAB", "C01_02_collab")):
        goto(page, f"/my-task?type={typ}")
        ss(page, shot)
    record(tc, "담당 업무 조회 — số dòng theo taskType khớp thẻ tổng hợp",
           "PASS" if ok else "FAIL", rows=len(items), my=mine, collab=collab,
           summary={k: s.get(k) for k in ("total", "myTask", "collabTask")},
           taskTypes=dict(types))


def c03(page: Page, ctx: dict):
    tc = "1120-03"
    frm, to = ctx["week"]
    org = ctx["org_id"]
    both, st = fetch_all(page, list_query(frm=frm, to=to, statuses=["IN_PROGRESS"], extra=f"&orgId={org}"))
    no_org, _ = fetch_all(page, list_query(frm=frm, to=to, statuses=["IN_PROGRESS"]))
    no_status, _ = fetch_all(page, list_query(frm=frm, to=to, extra=f"&orgId={org}"))
    if st != 200:
        return record(tc, "복합 조회 조건", "BLOCKED", http=st)
    bad_status = [pick(i, "id") for i in both if pick(i, "status") != "IN_PROGRESS"]
    ok = not bad_status and len(no_org) >= len(both) and len(no_status) >= len(both)
    goto(page, "/my-task")
    ss(page, "C03_01_list")
    record(tc, "복합 조회 조건 — 상태+팀/부서+kỳ; bỏ từng điều kiện thì số dòng không giảm",
           "PASS" if ok else "FAIL", rows_all3=len(both), rows_no_org=len(no_org),
           rows_no_status=len(no_status), wrong_status_ids=bad_status, org_id=org,
           note="Màn hình không có bộ lọc 담당자 (X5) — dùng 팀/부서 thay")


def c04(page: Page, ctx: dict):
    tc = "1120-04"
    frm, to = ctx["week"]
    s = summary(page, frm, to)
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200 or "delayed" not in s:
        return record(tc, "하위 업무 지연 집계", "BLOCKED", http=st, summary_keys=list(s))
    if items and "delayed" not in items[0]:
        return record(tc, "하위 업무 지연 집계", "BLOCKED", reason="không thấy trường delayed",
                      keys=sorted(items[0].keys()))
    top_delayed = [pick(i, "id") for i in items if i.get("delayed")]
    via_child = [pick(i, "id") for i in items
                 if i.get("delayed") and not i.get("overdueDays")
                 and any(c.get("overdueDays") for c in children_of(i))]
    ok = len(top_delayed) == s["delayed"]
    record(tc, "하위 업무 지연 집계 — thẻ 지연 = số task cấp trên có delayed (đếm 1 lần)",
           "PASS" if ok else "FAIL", card_delayed=s["delayed"], top_level_delayed=len(top_delayed),
           delayed_only_via_children=via_child)


def _created(i: dict):
    return pick(i, "createdAt", "createdDate", "regDate", "createDate", "registeredAt")


def _due(i: dict):
    return pick(i, "dueDate", "endDate", "deadline")


def c06(page: Page, ctx: dict):
    tc = "1120-06"
    frm, to = ctx["week"]
    today = today_kst().strftime("%Y-%m-%d")
    res = {}
    for sort, shot in (("DEFAULT", None), ("DELAYED", "overdue"), ("DUE_DATE", "deadline")):
        items, st = fetch_all(page, list_query(frm=frm, to=to, sort=sort))
        if st != 200:
            return record(tc, "상위 업무 정렬", "BLOCKED", http=st, sort=sort)
        res[sort] = items
        goto(page, "/my-task" + (f"?sort={shot}" if shot else ""))
        ss(page, f"C06_{sort.lower()}")
    default = res["DEFAULT"]
    if default and not _created(default[0]):
        return record(tc, "상위 업무 정렬", "BLOCKED", reason="không thấy trường ngày tạo",
                      keys=sorted(default[0].keys()))
    created = [str(_created(i)) for i in default]
    inversions = sum(1 for a, b in zip(created, created[1:]) if a < b)
    ok_default = inversions == 0

    def first_group_ok(items, in_group, key):
        grp = [i for i in items if in_group(i)]
        head = items[: len(grp)]
        return head == grp and [key(i) for i in grp] == sorted(key(i) for i in grp)

    def open_(i):
        return pick(i, "status") not in DONE_STATUSES and _due(i)

    ok_overdue = first_group_ok(res["DELAYED"], lambda i: open_(i) and str(_due(i))[:10] < today,
                                lambda i: str(_due(i)))
    ok_deadline = first_group_ok(res["DUE_DATE"], lambda i: open_(i) and str(_due(i))[:10] >= today,
                                 lambda i: str(_due(i)))
    same_as_default = [pick(i, "id") for i in res["DELAYED"]] == [pick(i, "id") for i in default]
    record(tc, "기본 정렬 = ngày tạo giảm dần", "PASS" if ok_default else "FAIL",
           inversions=inversions, rows=len(default), first_ids=[pick(i, "id") for i in default[:5]])
    record(tc, "기한 경과 우선 = chưa xong & hạn<hôm nay (KST) lên đầu, hạn cũ nhất trước",
           "PASS" if ok_overdue and not same_as_default else "FAIL",
           identical_to_default=same_as_default)
    record(tc, "기한 임박순 = chưa xong & hạn≥hôm nay lên đầu, gần nhất trước",
           "PASS" if ok_deadline else "FAIL", today_kst=today,
           note="Tiêu chí: comment Jira 정세아 2026-10-27 (23.1–23.2)")


def c07(page: Page, ctx: dict):
    tc = "1120-07"
    frm, to = ctx["week"]
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200:
        return record(tc, "참여 부서 자동 산정", "BLOCKED", http=st)
    with_field = [i for i in items if "participantOrgNames" in i]
    if not with_field:
        return record(tc, "참여 부서 자동 산정", "BLOCKED", reason="không thấy participantOrgNames",
                      keys=sorted(items[0].keys()) if items else [])
    dup = [pick(i, "id") for i in with_field
           if len(i["participantOrgNames"] or []) != len(set(i["participantOrgNames"] or []))]
    record(tc, "참여 부서 — không trùng phòng ban (kiểm toàn danh sách, chỉ đọc)",
           "PASS" if not dup else "FAIL", checked=len(with_field), duplicated_ids=dup,
           note="Phần đổi/bỏ người phụ trách của ca này vẫn chạy tay")


# ---------------------------------------------------------------- cases (ghi, cần --allow-create)

def open_register_panel(page: Page):
    page.get_by_role("button", name=re.compile("업무 등록")).first.click()
    page.wait_for_timeout(1000)  # panel trượt vào có animation


def close_panel(page: Page):
    btn = page.get_by_role("button", name=re.compile("창 닫기|닫기"))
    if btn.count() == 0:
        btn = page.get_by_label(re.compile("창 닫기|닫기"))
    btn.first.click()


def title_input(page: Page):
    loc = page.get_by_placeholder(re.compile("제목"))
    if loc.count() == 0:
        loc = page.locator("[contenteditable='true'], textarea, input[type='text']")
    return loc.first


def c05_c13(page: Page, ctx: dict):
    """05: bản nháp chưa tiêu đề phải đóng được (giữ giá trị). 13: tạo đúng 1 task."""
    goto(page, "/my-task")
    try:
        open_register_panel(page)
    except Exception as e:
        record("1120-05", "제목 필수 입력", "BLOCKED", reason="không mở được 업무 등록", err=str(e)[:200])
        record("1120-13", "신규 작성 건 보존 및 중복 방지", "BLOCKED", reason="phụ thuộc 05")
        return
    ss(page, "C05_01_panel_empty")

    # Nhập 1 trường không phải tiêu đề: upload file test (lần chạy lại 19:20 cho thấy chỉ cần vậy
    # là bug xuất hiện; form trống hoàn toàn thì X đóng được).
    fpath = os.path.join(SSDIR, "qa-ai-1120-05.txt")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write("QA-AI HSERP-1120-05 test file\n")
    try:
        page.locator("input[type='file']").first.set_input_files(fpath)
        page.wait_for_timeout(3000)  # chờ upload S3 vài byte xong
    except Exception as e:
        record("1120-05", "제목 필수 입력", "BLOCKED", reason="không tìm thấy input file", err=str(e)[:200])
        return
    ss(page, "C05_02_file_no_title")

    try:
        close_panel(page)
    except Exception as e:
        record("1120-05", "제목 필수 입력", "BLOCKED", reason="không thấy nút 창 닫기", err=str(e)[:200])
        return
    blocked = toast_visible(page, "업무 제목을 입력해 주세요.")
    ss(page, "C05_03_after_close")
    record("1120-05", "제목 필수 입력 — bản nháp chưa có tiêu đề đóng được, không bị chặn",
           "FAIL" if blocked else "PASS",
           toast_title_required=blocked,
           note="Bug đã ghi 2026-11-26; PASS nghĩa là đã được sửa — vẫn cần kiểm tay phần 'vào lại giữ giá trị'")

    # 13: panel còn mở (nếu bug còn) -> nhập tiêu đề + Enter để tạo task
    title = f"{QA_PREFIX} 1120-auto {today_kst():%m%d-%H%M%S}"
    if not blocked:
        try:
            open_register_panel(page)
        except Exception:
            pass
    try:
        ti = title_input(page)
        ti.click()
        ti.fill(title) if ti.evaluate("e => e.tagName") in ("INPUT", "TEXTAREA") else page.keyboard.type(title)
        page.keyboard.press("Enter")
    except Exception as e:
        record("1120-13", "신규 작성 건 보존 및 중복 방지", "BLOCKED", reason="không nhập được tiêu đề",
               err=str(e)[:200])
        return
    created_toast = toast_visible(page, "업무가 등록되었습니다.", timeout=6000)
    ss(page, "C13_01_created")
    page.wait_for_timeout(1500)  # chờ server ghi trước khi đếm
    found = find_by_title(page, title)
    for it in found:
        _created_ids.append(pick(it, "id"))
    ctx["created_task"] = found[0] if found else None
    ctx["created_title"] = title
    record("1120-13", "không tạo trùng — đúng 1 task chính thức theo tiêu đề",
           "PASS" if len(found) == 1 else "FAIL", toast=created_toast, count=len(found),
           ids=[pick(i, "id") for i in found])
    record("1120-13", "giữ bản nháp khi đóng rồi vào lại",
           "FAIL" if blocked else "SKIP",
           note="bị chặn như 05" if blocked else "05 không còn chặn — kiểm tay bước vào lại")
    try:
        close_panel(page)
    except Exception:
        pass


def c10(page: Page, ctx: dict):
    tc = "1120-10"
    task = ctx.get("created_task")
    if not task:
        return record(tc, "제목 편집 완료 시 저장", "BLOCKED", reason="không có task từ ca 13")
    tid = pick(task, "id")
    new_title = ctx["created_title"] + " 제목 변경"
    goto(page, f"/my-task?task={tid}")
    try:
        page.get_by_text(ctx["created_title"], exact=True).last.click()
        page.keyboard.press("Control+A")
        page.keyboard.type(new_title)
        page.keyboard.press("Enter")
    except Exception as e:
        return record(tc, "제목 편집 완료 시 저장", "BLOCKED", reason="không sửa được tiêu đề",
                      err=str(e)[:200])
    page.wait_for_timeout(1500)  # chờ PATCH
    r = api(page, "GET", f"/api/tasks/{tid}", None)
    d = payload(r)
    got = pick(d, "title") if isinstance(d, dict) else None
    goto(page, f"/my-task?task={tid}")
    ss(page, "C10_01_after_reload")
    record(tc, "Enter lưu tiêu đề trên cùng ID", "PASS" if got == new_title else "FAIL",
           task_id=tid, api_title=got)


# ---------------------------------------------------------------- main

READ_CASES = {"01": c01, "03": c03, "04": c04, "06": c06, "07": c07}
WRITE_CASES = ["05", "13", "10"]


def main():
    global SSDIR
    ap = argparse.ArgumentParser(description="HSERP-1120 내 업무 — TMS QA tự động")
    ap.add_argument("--allow-create", action="store_true",
                    help="cho phép tạo 1 task [QA-AI] + upload 1 file test (ca 05, 13, 10)")
    ap.add_argument("--cases", default="", help="vd 01,03,06 (mặc định: tất cả)")
    ap.add_argument("--org-id", default="128", help="orgId 팀/부서 cho ca 03")
    ap.add_argument("--login-timeout", type=int, default=300)
    ap.add_argument("--manual-login", action="store_true", help="tự đăng nhập tay (mặc định: tự đăng nhập bằng .env)")
    ap.add_argument("--account", default="HIEN", help="tiền tố khoá trong .env: HIEN, TRANG, HOANGNHAT, PHONG, PHONG2, QATEST02 (mặc định HIEN)")
    ap.add_argument("--headless", action="store_true", help="không hiện cửa sổ trình duyệt (batch dùng chế độ này; vẫn tự đăng nhập bằng .env)")
    args = ap.parse_args()

    wanted = {c.strip().zfill(2) for c in args.cases.split(",") if c.strip()}
    want = (lambda c: not wanted or c in wanted)

    here = os.path.dirname(os.path.abspath(__file__))
    SSDIR = os.path.join(here, "evidence", f"auto_{today_kst():%Y%m%d_%H%M}")
    os.makedirs(SSDIR, exist_ok=True)
    print(f"HSERP-1120 — bằng chứng lưu ở {SSDIR}")

    ctx = _ctx
    ctx.update({"week": week_range(today_kst()), "org_id": args.org_id})
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                      timezone_id="Asia/Seoul")
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        try:
            me = wait_for_login(page, args.login_timeout, tms_auth.resolve_creds(args.manual_login, args.account))
            if me:
                print(f"Đăng nhập: userId={me.get('userId')} name={me.get('name')} role={me.get('role')}")
                ctx["me"] = {k: me.get(k) for k in ("userId", "name", "role")}
                print(f"Kỳ kiểm tra (tuần hiện tại, KST): {ctx['week'][0]} → {ctx['week'][1]}\n")
                run_cases(page, ctx, args, want)
            else:
                record("LOGIN", "đăng nhập", "BLOCKED", reason="hết thời gian chờ đăng nhập")
        finally:
            context.tracing.stop(path=os.path.join(SSDIR, "trace.zip"))
            browser.close()

    finish()


def run_cases(page: Page, ctx: dict, args, want):
            for code, fn in READ_CASES.items():
                if want(code):
                    try:
                        fn(page, ctx)
                    except Exception as e:
                        record(f"1120-{code}", "lỗi script", "BLOCKED", err=str(e)[:300])

            if any(want(c) for c in WRITE_CASES):
                if args.allow_create:
                    try:
                        c05_c13(page, ctx)
                        if want("10"):
                            c10(page, ctx)
                    except Exception as e:
                        record("1120-05/13/10", "lỗi script", "BLOCKED", err=str(e)[:300])
                else:
                    for c in WRITE_CASES:
                        if want(c):
                            record(f"1120-{c}", "cần tạo dữ liệu", "SKIP",
                                   note="chạy lại với --allow-create")

            for code, name in MANUAL_CASES.items():
                if want(code):
                    record(f"1120-{code}", name, "SKIP", note="chưa tự động hoá — chạy tay")


def finish():
    ctx = _ctx
    with open(os.path.join(SSDIR, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"ticket": "HSERP-1120", "run_at": today_kst().isoformat(), "ctx": {
            k: v for k, v in ctx.items() if k in ("week", "org_id", "me")},
            "created_task_ids": _created_ids, "results": _results}, f, ensure_ascii=False, indent=2)

    cnt = Counter(r["status"] for r in _results)
    print("\n================ TỔNG KẾT HSERP-1120 ================")
    for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
        print(f"  {st:8} {cnt.get(st, 0)}")
    if _created_ids:
        print(f"\n  Task {QA_PREFIX} đã tạo (chưa xoá): {_created_ids}")
        print("  File test đã upload lên S3 cũng chưa được dọn.")
    print(f"\n  Kết quả: {SSDIR}\\results.json")
    print(f"  Trace:   npx playwright show-trace \"{SSDIR}\\trace.zip\"")
    sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)


if __name__ == "__main__":
    main()
