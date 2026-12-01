"""HSERP-1120 — 내 업무 메뉴 화면 / Màn 'Việc của tôi' (TMS/IWS, IWS-TMS-003) — script test tự động.

Dựng lại từ báo cáo QA ngày 2026-11-26 (`evidence/report.html`, chạy tay trên Browser pane) và quy trình
`.claude/commands/tms-qa-test.md`. Khung chung (đăng nhập + đăng nhập lại, record, ảnh, video, results.json,
progress.json, --list-cases, --evidence…) ở common/tms_runner.py; file này chỉ có phần riêng của màn.

MÃ CA: `1120-NN` (2 chữ số). Chưa có nguồn đáng tin ánh xạ sang `Test case ID` của tab Sheet `HSERP- 1120 (003)`
(repo không có testcases.json cho màn này) nên giữ mã cũ — batch/publish chưa ghép được với Sheet cho tới khi có ánh xạ.

PHẠM VI (đọc trước khi tin kết quả)
- Tự động, chỉ đọc (luôn chạy): 01, 03, 04, 06, 07 — kiểm bằng API của chính trang
  (`/api/tasks/my`, `/api/tasks/my/summary`) và chụp ảnh UI theo URL.
- Tự động, CÓ ghi dữ liệu (chỉ khi truyền --allow-create): 05, 13, 10 — 05 upload 1 file test vài byte vào form
  đăng ký (không lưu task); 13 tạo đúng 1 task tiền tố `[QA-AI]`; 10 đổi tiêu đề task `[QA-AI]` (task của 13 trong
  cùng lượt, không có thì task `[QA-AI] 1120-auto…` có sẵn). Id task đã tạo ghi ở `created_task_ids` trong results.json.
- Chưa tự động (in SKIP, vẫn phải chạy tay): 02, 08, 09, 11, 12, 14, 15, 16 — cần thao tác date picker / dropdown /
  editor mà selector chưa được dò trên DOM thật.
- Selector UI (nút 업무 등록, ô tiêu đề, nút 창 닫기) dựa trên nhãn tiếng Hàn trong báo cáo, CHƯA đối chiếu DOM thật.
  Lỗi selector => BLOCKED, không phải FAIL. Ô tiêu đề chỉ nhận placeholder/textbox có chữ '제목'; không thấy => BLOCKED
  (không gõ bừa vào ô text khác).
- Tên trường API (dueDate, taskType, createdAt...) đoán theo báo cáo; không thấy trường => BLOCKED kèm danh sách key.
- CHỐNG PASS GIẢ: tuần hiện tại không có task / nhóm sắp xếp rỗng / không có task trễ hạn => BLOCKED, không PASS.

CÁCH CHẠY (từ thư mục gốc dự án; tự đăng nhập bằng .env, mặc định tài khoản hien)
    python -X utf8 screens/HSERP-1120/test_hserp1120.py                   # chỉ các ca đọc
    python -X utf8 screens/HSERP-1120/test_hserp1120.py --allow-create    # thêm 05, 13, 10 (tạo task [QA-AI])
    python -X utf8 screens/HSERP-1120/test_hserp1120.py --cases 01,06     # chọn ca
    python -X utf8 screens/HSERP-1120/test_hserp1120.py --org-id 128      # 팀/부서 cho ca 03 (128 = 한성ERP프로젝트)
    (thêm: --account TRANG · --headless · --evidence per-case · --manual-login · --list-cases)
KẾT QUẢ: screens/HSERP-1120/evidence/runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "common"))
from tms_runner import QA_PREFIX, Runner, api, now_kst, open_route  # noqa: E402

START = "/my-task"
ALL_STATUSES = ["TODO", "IN_PROGRESS", "ON_HOLD", "REJECTED", "COMPLETED", "EXCLUDED"]
DONE_STATUSES = {"COMPLETED", "EXCLUDED"}
AUTO_TITLE = f"{QA_PREFIX} 1120-auto"
_MANUAL_WHY = "chưa tự động hoá — chạy tay"
MANUAL_CASES = {
    "02": ("업무 등록·수정 — đổi tiêu đề + hạn rồi đóng không lưu nội dung", _MANUAL_WHY),
    "08": ("담당자 지정·교체·해제 즉시 저장", _MANUAL_WHY),
    "09": ("날짜·상태·공개 범위·빈도·유형 즉시 저장", _MANUAL_WHY),
    "11": ("미저장 본문과 다른 필드 저장 분리", _MANUAL_WHY),
    "12": ("본문 전용 저장", _MANUAL_WHY),
    "14": ("저장 실패·재시도와 연속 변경 (chặn PATCH /tasks/{id}/status)", _MANUAL_WHY),
    "15": ("첨부 추가·삭제 즉시 반영", _MANUAL_WHY),
    "16": ("첨부 업로드 중 닫기와 실패 복구", _MANUAL_WHY),
}

R = Runner("HSERP-1120", prefix="1120-", file=__file__, title="내 업무", manual=MANUAL_CASES, code_width=2)
record, ss = R.record, R.ss


# ---------------------------------------------------------------- phần riêng của màn

def extra_args(ap) -> None:
    ap.add_argument("--org-id", default="128", help="orgId 팀/부서 cho ca 03 (128 = 한성ERP프로젝트)")


def api_week() -> tuple[str, str]:
    """(Thứ Hai, Chủ Nhật) tuần hiện tại theo KST, dạng 'YYYY-MM-DD' như tham số from/to của /api/tasks/my."""
    today = now_kst().date()
    mon = today - timedelta(days=today.weekday())
    return f"{mon:%Y-%m-%d}", f"{mon + timedelta(days=6):%Y-%m-%d}"


def open_screen(page, args) -> bool:
    """Mỗi ca bắt đầu từ màn 내 업무 sạch."""
    R.meta.setdefault("week", list(api_week()))
    R.meta.setdefault("org_id", args.org_id)
    R.meta.setdefault("created_task_ids", [])
    return open_route(page, args.path or START)


def goto(page, path: str) -> None:
    if not open_route(page, path):
        raise RuntimeError(f"không mở được {path}")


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


def fetch_all(page, query: str, size: int = 100, max_pages: int = 30) -> tuple[list, int]:
    """Lấy hết các trang của /api/tasks/my. Trả (items, http_status)."""
    out, status = [], 0
    for p in range(max_pages):
        r = api(page, "GET", f"/api/tasks/my?{query}&page={p}&size={size}")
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


def summary(page, frm: str, to: str, scope="ALL") -> dict:
    r = api(page, "GET", f"/api/tasks/my/summary?scope={scope}&from={frm}&to={to}")
    d = payload(r)
    return d if r["status"] == 200 and isinstance(d, dict) else {}


def toast_visible(page, text: str, timeout: int = 4000) -> bool:
    try:
        page.get_by_text(text).first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001
        return False


def find_tasks(page, match) -> list:
    """Task (kể cả task con) trong ±90 ngày có tiêu đề thoả `match(title)`."""
    t = now_kst()
    frm = (t - timedelta(days=90)).strftime("%Y-%m-%d")
    to = (t + timedelta(days=90)).strftime("%Y-%m-%d")
    items, _ = fetch_all(page, list_query(frm=frm, to=to))
    found, stack = [], list(items)
    while stack:
        it = stack.pop()
        if match(str(pick(it, "title", default=""))):
            found.append(it)
        stack.extend(children_of(it))
    return found


def _created(i: dict):
    return pick(i, "createdAt", "createdDate", "regDate", "createDate", "registeredAt")


def _due(i: dict):
    return pick(i, "dueDate", "endDate", "deadline")


def open_register_panel(page) -> None:
    page.get_by_role("button", name=re.compile("업무 등록")).first.click()
    page.wait_for_timeout(1000)  # panel trượt vào có animation


def close_panel(page) -> None:
    btn = page.get_by_role("button", name=re.compile("창 닫기|닫기"))
    if btn.count() == 0:
        btn = page.get_by_label(re.compile("창 닫기|닫기"))
    btn.first.click()


def title_input(page):
    """Ô tiêu đề của form 업무 등록: chỉ nhận ô có placeholder / tên '제목'. Không thấy -> None (ca BLOCKED),
    KHÔNG lấy ô text bất kỳ (bản cũ fallback sang input[type=text] đầu tiên nên có thể gõ nhầm ô)."""
    for loc in (page.get_by_placeholder(re.compile("제목")), page.get_by_role("textbox", name=re.compile("제목"))):
        if loc.count():
            return loc.first
    return None


def type_title(page, ti, title: str) -> None:
    ti.click()
    if ti.evaluate("e => e.tagName") in ("INPUT", "TEXTAREA"):
        ti.fill(title)
    else:
        page.keyboard.type(title)


# ---------------------------------------------------------------- ca chỉ đọc

def c01(page, ctx):
    frm, to = api_week()
    s = summary(page, frm, to)
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200 or not s:
        return record("01", "담당 업무 조회", "BLOCKED", http=st, summary=s)
    if not items:  # 0 dòng == thẻ 0 là PASS giả
        return record("01", "담당 업무 조회", "BLOCKED", reason=f"tuần {frm}~{to} không có task — thiếu dữ liệu",
                      summary={k: s.get(k) for k in ("total", "myTask", "collabTask")})
    types = Counter(str(pick(i, "taskType", default="?")) for i in items)
    collab = sum(v for k, v in types.items() if "COLLAB" in k.upper())
    mine = len(items) - collab
    ok = len(items) == s.get("total") and mine == s.get("myTask") and collab == s.get("collabTask")
    for typ, shot in (("MY_WORK", "C01_01_my_work"), ("COLLAB", "C01_02_collab")):
        goto(page, f"{START}?type={typ}")
        ss(page, shot)
    record("01", "담당 업무 조회 — số dòng theo taskType khớp thẻ tổng hợp",
           "PASS" if ok else "FAIL", rows=len(items), my=mine, collab=collab,
           summary={k: s.get(k) for k in ("total", "myTask", "collabTask")}, taskTypes=dict(types))


def c03(page, ctx):
    frm, to = api_week()
    org = ctx["args"].org_id
    both, st = fetch_all(page, list_query(frm=frm, to=to, statuses=["IN_PROGRESS"], extra=f"&orgId={org}"))
    no_org, _ = fetch_all(page, list_query(frm=frm, to=to, statuses=["IN_PROGRESS"]))
    no_status, _ = fetch_all(page, list_query(frm=frm, to=to, extra=f"&orgId={org}"))
    if st != 200:
        return record("03", "복합 조회 조건", "BLOCKED", http=st)
    if not both:  # không có dòng nào thì 'đúng trạng thái' và 'không giảm' đều đúng vô điều kiện
        return record("03", "복합 조회 조건", "BLOCKED",
                      reason=f"không có task IN_PROGRESS của org {org} trong tuần {frm}~{to} — thiếu dữ liệu",
                      rows_no_org=len(no_org), rows_no_status=len(no_status), org_id=org)
    bad_status = [pick(i, "id") for i in both if pick(i, "status") != "IN_PROGRESS"]
    ok = not bad_status and len(no_org) >= len(both) and len(no_status) >= len(both)
    goto(page, START)
    ss(page, "C03_01_list")
    record("03", "복합 조회 조건 — 상태+팀/부서+kỳ; bỏ từng điều kiện thì số dòng không giảm",
           "PASS" if ok else "FAIL", rows_all3=len(both), rows_no_org=len(no_org),
           rows_no_status=len(no_status), wrong_status_ids=bad_status, org_id=org,
           note="Màn hình không có bộ lọc 담당자 (X5) — dùng 팀/부서 thay")


def c04(page, ctx):
    frm, to = api_week()
    s = summary(page, frm, to)
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200 or "delayed" not in s:
        return record("04", "하위 업무 지연 집계", "BLOCKED", http=st, summary_keys=list(s))
    if not items:
        return record("04", "하위 업무 지연 집계", "BLOCKED", reason=f"tuần {frm}~{to} không có task — thiếu dữ liệu",
                      card_delayed=s["delayed"])
    if "delayed" not in items[0]:
        return record("04", "하위 업무 지연 집계", "BLOCKED", reason="không thấy trường delayed",
                      keys=sorted(items[0].keys()))
    top_delayed = [pick(i, "id") for i in items if i.get("delayed")]
    if not top_delayed and not s["delayed"]:  # 0 == 0 không chứng minh cách đếm
        return record("04", "하위 업무 지연 집계", "BLOCKED",
                      reason="tuần hiện tại không có task trễ hạn (thẻ 지연 = 0) — thiếu dữ liệu để kiểm cách đếm",
                      rows=len(items))
    via_child = [pick(i, "id") for i in items
                 if i.get("delayed") and not i.get("overdueDays")
                 and any(c.get("overdueDays") for c in children_of(i))]
    ok = len(top_delayed) == s["delayed"]
    record("04", "하위 업무 지연 집계 — thẻ 지연 = số task cấp trên có delayed (đếm 1 lần)",
           "PASS" if ok else "FAIL", card_delayed=s["delayed"], top_level_delayed=len(top_delayed),
           delayed_only_via_children=via_child,
           note="Trường hợp 'chỉ trễ qua task con' chỉ được kiểm khi delayed_only_via_children khác rỗng")


def c06(page, ctx):
    frm, to = api_week()
    today = now_kst().strftime("%Y-%m-%d")
    res = {}
    for sort, shot in (("DEFAULT", None), ("DELAYED", "overdue"), ("DUE_DATE", "deadline")):
        items, st = fetch_all(page, list_query(frm=frm, to=to, sort=sort))
        if st != 200:
            return record("06", "상위 업무 정렬", "BLOCKED", http=st, sort=sort)
        res[sort] = items
        goto(page, START + (f"?sort={shot}" if shot else ""))
        ss(page, f"C06_{sort.lower()}")
    default = res["DEFAULT"]
    if len(default) < 2:
        return record("06", "상위 업무 정렬", "BLOCKED", reason=f"tuần {frm}~{to} có <2 task — không có gì để so thứ tự",
                      rows=len(default))
    if not _created(default[0]):
        return record("06", "상위 업무 정렬", "BLOCKED", reason="không thấy trường ngày tạo", keys=sorted(default[0].keys()))
    created = [str(_created(i)) for i in default]
    inversions = sum(1 for a, b in zip(created, created[1:]) if a < b)
    record("06", "기본 정렬 = ngày tạo giảm dần", "PASS" if inversions == 0 else "FAIL",
           inversions=inversions, rows=len(default), first_ids=[pick(i, "id") for i in default[:5]])

    def open_(i):
        return pick(i, "status") not in DONE_STATUSES and _due(i)

    def check_group(label, items, in_group, extra_ok=True, **details):
        grp = [i for i in items if in_group(i)]
        if not grp:  # nhóm rỗng: [] == [] là PASS giả
            return record("06", label, "BLOCKED", reason="không có task nào thuộc nhóm ưu tiên — thiếu dữ liệu",
                          today_kst=today, **details)
        head = items[: len(grp)]
        dues = [str(_due(i)) for i in grp]
        ok = head == grp and dues == sorted(dues) and extra_ok
        record("06", label, "PASS" if ok else "FAIL", group_size=len(grp), group_on_top=head == grp,
               group_sorted=dues == sorted(dues), today_kst=today, **details)

    same_as_default = [pick(i, "id") for i in res["DELAYED"]] == [pick(i, "id") for i in default]
    check_group("기한 경과 우선 = chưa xong & hạn<hôm nay (KST) lên đầu, hạn cũ nhất trước", res["DELAYED"],
                lambda i: open_(i) and str(_due(i))[:10] < today, extra_ok=not same_as_default,
                identical_to_default=same_as_default)
    check_group("기한 임박순 = chưa xong & hạn≥hôm nay lên đầu, gần nhất trước", res["DUE_DATE"],
                lambda i: open_(i) and str(_due(i))[:10] >= today,
                note="Tiêu chí: comment Jira 정세아 2026-10-27 (23.1–23.2)")


def c07(page, ctx):
    frm, to = api_week()
    items, st = fetch_all(page, list_query(frm=frm, to=to))
    if st != 200:
        return record("07", "참여 부서 자동 산정", "BLOCKED", http=st)
    with_field = [i for i in items if "participantOrgNames" in i]
    if not with_field:
        return record("07", "참여 부서 자동 산정", "BLOCKED", reason="không thấy participantOrgNames",
                      keys=sorted(items[0].keys()) if items else [])
    multi = [i for i in with_field if len(i["participantOrgNames"] or []) >= 2]
    if not multi:  # trùng chỉ có thể xảy ra khi có ≥2 phòng ban
        return record("07", "참여 부서 자동 산정", "BLOCKED",
                      reason="không task nào có ≥2 참여 부서 — thiếu dữ liệu để kiểm trùng", checked=len(with_field))
    dup = [pick(i, "id") for i in multi if len(i["participantOrgNames"]) != len(set(i["participantOrgNames"]))]
    record("07", "참여 부서 — không trùng phòng ban (kiểm toàn danh sách, chỉ đọc)",
           "PASS" if not dup else "FAIL", checked=len(with_field), multi_org=len(multi), duplicated_ids=dup,
           note="Phần đổi/bỏ người phụ trách của ca này vẫn chạy tay")


# ---------------------------------------------------------------- ca ghi dữ liệu (cần --allow-create)

def c05(page, ctx):
    """제목 필수 입력 — bản nháp chưa tiêu đề phải đóng được"""
    try:
        open_register_panel(page)
    except Exception as e:  # noqa: BLE001
        return record("05", "제목 필수 입력", "BLOCKED", reason="không mở được 업무 등록", err=str(e)[:200])
    ss(page, "C05_01_panel_empty")
    # Nhập 1 trường không phải tiêu đề: upload file test (lần chạy lại 19:20 ngày 26/11 cho thấy chỉ cần vậy
    # là bug xuất hiện; form trống hoàn toàn thì X đóng được).
    fpath = os.path.join(R.run_dir, "data", "qa-ai-1120-05.txt")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write("QA-AI HSERP-1120-05 test file\n")
    try:
        page.locator("input[type='file']").first.set_input_files(fpath)
        page.wait_for_timeout(3000)  # chờ upload S3 vài byte xong
    except Exception as e:  # noqa: BLE001
        return record("05", "제목 필수 입력", "BLOCKED", reason="không tìm thấy input file", err=str(e)[:200])
    ss(page, "C05_02_file_no_title")
    try:
        close_panel(page)
    except Exception as e:  # noqa: BLE001
        return record("05", "제목 필수 입력", "BLOCKED", reason="không thấy nút 창 닫기", err=str(e)[:200])
    blocked = toast_visible(page, "업무 제목을 입력해 주세요.")
    ctx["c05_title_blocked"] = blocked
    ss(page, "C05_03_after_close")
    record("05", "제목 필수 입력 — bản nháp chưa có tiêu đề đóng được, không bị chặn",
           "FAIL" if blocked else "PASS", toast_title_required=blocked,
           note="Bug đã ghi 2026-11-26; PASS nghĩa là đã được sửa — vẫn cần kiểm tay phần 'vào lại giữ giá trị'. "
                "File test đã upload lên S3 chưa được dọn")


def c13(page, ctx):
    """신규 작성 건 보존 및 중복 방지 — tạo đúng 1 task [QA-AI]"""
    try:
        open_register_panel(page)
    except Exception as e:  # noqa: BLE001
        return record("13", "신규 작성 건 보존 및 중복 방지", "BLOCKED", reason="không mở được 업무 등록", err=str(e)[:200])
    ti = title_input(page)
    if ti is None:
        ss(page, "C13_00_no_title_input")
        return record("13", "신규 작성 건 보존 및 중복 방지", "BLOCKED",
                      reason="không thấy ô tiêu đề (placeholder/textbox '제목') — selector cần dò DOM")
    title = f"{AUTO_TITLE} {now_kst():%m%d-%H%M%S}"
    try:
        type_title(page, ti, title)
        page.keyboard.press("Enter")
    except Exception as e:  # noqa: BLE001
        return record("13", "신규 작성 건 보존 및 중복 방지", "BLOCKED", reason="không nhập được tiêu đề", err=str(e)[:200])
    created_toast = toast_visible(page, "업무가 등록되었습니다.", timeout=6000)
    ss(page, "C13_01_created")
    page.wait_for_timeout(1500)  # chờ server ghi trước khi đếm
    found = find_tasks(page, lambda t: t == title)
    R.meta.setdefault("created_task_ids", []).extend(pick(it, "id") for it in found)
    ctx["created_task"] = found[0] if found else None
    ctx["created_title"] = title
    record("13", "không tạo trùng — đúng 1 task chính thức theo tiêu đề",
           "PASS" if len(found) == 1 else "FAIL", toast=created_toast, count=len(found),
           ids=[pick(i, "id") for i in found])
    if ctx.get("c05_title_blocked"):  # ca 05 cùng lượt: đóng bản nháp bị chặn -> không giữ được bản nháp
        record("13", "giữ bản nháp khi đóng rồi vào lại", "FAIL", note="bị chặn như ca 05 (toast '업무 제목을 입력해 주세요.')")
    else:
        record("13", "giữ bản nháp khi đóng rồi vào lại", "SKIP",
               note="chưa tự động — kiểm tay bước đóng rồi vào lại" + ("" if "c05_title_blocked" in ctx
                                                                       else " (ca 05 không chạy cùng lượt)"))
    try:
        close_panel(page)
    except Exception:  # noqa: BLE001
        pass


def c10(page, ctx):
    """제목 편집 완료 시 저장 — sửa tiêu đề task [QA-AI]"""
    task, title = ctx.get("created_task"), ctx.get("created_title")
    if not task:  # chạy riêng: dùng task [QA-AI] 1120-auto có sẵn (do lượt trước tạo)
        found = find_tasks(page, lambda t: t.startswith(AUTO_TITLE))
        if found:
            task, title = found[0], pick(found[0], "title")
    if not task or not title:
        return record("10", "제목 편집 완료 시 저장", "BLOCKED",
                      reason=f"không có task '{AUTO_TITLE}…' — chạy cùng ca 13 (--cases 13,10 --allow-create)")
    tid = pick(task, "id")
    new_title = f"{AUTO_TITLE} {now_kst():%m%d-%H%M%S} 제목 변경"
    goto(page, f"{START}?task={tid}")
    try:
        page.get_by_text(title, exact=True).last.click()
        page.keyboard.press("Control+A")
        page.keyboard.type(new_title)
        page.keyboard.press("Enter")
    except Exception as e:  # noqa: BLE001
        return record("10", "제목 편집 완료 시 저장", "BLOCKED", reason="không sửa được tiêu đề", err=str(e)[:200])
    page.wait_for_timeout(1500)  # chờ PATCH
    d = payload(api(page, "GET", f"/api/tasks/{tid}"))
    got = pick(d, "title") if isinstance(d, dict) else None
    if got is None:
        return record("10", "제목 편집 완료 시 저장", "BLOCKED", reason="GET /api/tasks/{id} không trả tiêu đề", task_id=tid)
    ctx["created_title"] = got
    goto(page, f"{START}?task={tid}")
    ss(page, "C10_01_after_reload")
    record("10", "Enter lưu tiêu đề trên cùng ID", "PASS" if got == new_title else "FAIL",
           task_id=tid, expected_title=new_title, api_title=got)


CASES = [("01", c01), ("03", c03), ("04", c04), ("06", c06), ("07", c07),
         ("05", c05, {"write": True}), ("13", c13, {"write": True}), ("10", c10, {"write": True})]

if __name__ == "__main__":
    R.main(CASES, open_screen, extra_args=extra_args)
