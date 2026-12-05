"""Khung chung cho mọi script màn hình TMS/IWS: tham số dòng lệnh, đăng nhập (và đăng nhập lại khi token hết hạn),
ghi kết quả, chụp ảnh, chờ API, dropdown, bằng chứng theo ca, results.json/progress.json.

Script màn hình chỉ còn: hằng số của màn, hàm mở màn, các hàm ca `cNNN(page, ctx)`, `CASES`, `MANUAL_CASES`.

    import os, sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "common"))
    from tms_runner import Runner, settle, api, ...

    R = Runner("HSERP-1128", prefix="TC_FUP_", file=__file__, title="회의 후속 조치", manual=MANUAL_CASES)
    record, ss = R.record, R.ss

    def open_screen(page, args) -> bool: ...          # vào màn; False -> ca BLOCKED
    def c001(page, ctx): ... record("001", "...", "PASS" if ok else "FAIL", ...)
    CASES = [("001", c001), ("039", c039, {"write": True})]   # write=True: chỉ chạy khi có --allow-create

    if __name__ == "__main__":
        R.main(CASES, open_screen)

QUY TẮC (xem thêm .claude/agents/tms-script-writer.md):
- Mỗi ca MỘT bản ghi: gọi record() lại cùng mã ca thì gộp, giữ trạng thái xấu nhất (FAIL > BLOCKED > PASS > SKIP).
- Chưa kiểm được thật (rỗng / None / không có dữ liệu phù hợp) -> BLOCKED, không PASS.
- Không in/ghi mật khẩu hay token. Trace chỉ bắt đầu SAU khi đăng nhập xong (form đăng nhập không lọt vào trace).

"Hợp đồng" với batch: --list-cases (JSON auto/manual/evidence), --cases, --headless, --account, --evidence per-case,
kết quả ở evidence/runs/<YYYY-MM-DD_HHMM>_auto/data/{results,progress}.json, exit 1 nếu có FAIL/BLOCKED.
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tms_auth import auto_login, resolve_creds  # noqa: E402
from evidence import PerCase, reset_ops  # noqa: E402

try:
    from tms_config import load as _load_cfg
    BASE = _load_cfg()["base_url"].rstrip("/")
except Exception:  # noqa: BLE001
    BASE = "https://d36zje9iki0bfb.cloudfront.net"

KST = timezone(timedelta(hours=9))
TOKEN_KEY = "tmsiws.at"
START_PATH = "/my-task"
QA_PREFIX = "[QA-AI]"
DATE_RE = re.compile(r"\d{4}\.\d{2}\.\d{2}")
SEVERITY = {"SKIP": 0, "PASS": 1, "BLOCKED": 2, "FAIL": 3}
MARK = {"PASS": "✓", "FAIL": "✗", "BLOCKED": "■", "SKIP": "·"}

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass


# ================================================================ tiện ích không cần trình duyệt

def now_kst() -> datetime:
    return datetime.now(KST)


def week_range(weeks_ago: int = 0) -> tuple[str, str]:
    """(Thứ Hai, Chủ Nhật) của tuần cách đây `weeks_ago` tuần theo KST, dạng 'YYYY.MM.DD' (so chuỗi được)."""
    today = now_kst().date()
    mon = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks_ago)
    return f"{mon:%Y.%m.%d}", f"{mon + timedelta(days=6):%Y.%m.%d}"


def last_line(cell: str) -> str:
    """Ô có avatar chữ cái đứng trước tên ('석\\n석현(한성ERP프로…') -> lấy dòng cuối là văn bản thật."""
    lines = [x.strip() for x in (cell or "").split("\n") if x.strip()]
    return lines[-1] if lines else ""


def strip_ellipsis(s: str) -> str:
    s = (s or "").strip()
    return s[:-3] if s.endswith("...") else s.rstrip("…")


def worst(*statuses: str) -> str:
    """Trạng thái xấu nhất trong các bước (FAIL > BLOCKED > PASS > SKIP)."""
    return max(statuses, key=lambda s: SEVERITY.get(s, 2)) if statuses else "BLOCKED"


# ================================================================ trình duyệt: API, chờ, đọc màn

def api(page, method: str, path: str, body=None) -> dict:
    """Gọi API của chính web bằng token trong sessionStorage của tab. Trả {status, data}. Không in token."""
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


def unwrap(data):
    """{"data": {...}} -> {...} (API của app hay bọc kết quả trong 'data')."""
    return data.get("data") if isinstance(data, dict) and "data" in data else data


_INFLIGHT: dict[int, dict] = {}


def track_api(page) -> None:
    """Đếm request fetch/xhr đang chờ của tab (bỏ qua EventSource như /notifications/stream luôn mở).
    settle() dùng số này thay cho 'networkidle' — networkidle không bao giờ yên vì luồng stream nên luôn chờ hết 15s."""
    if id(page) in _INFLIGHT:
        return
    st = {"n": 0}
    _INFLIGHT[id(page)] = st

    def _is_api(req) -> bool:
        try:
            return req.resource_type in ("fetch", "xhr") and "/stream" not in req.url
        except Exception:  # noqa: BLE001
            return False

    def _inc(req):
        if _is_api(req):
            st["n"] += 1

    def _dec(req):
        if _is_api(req):
            st["n"] = max(0, st["n"] - 1)

    page.on("request", _inc)
    page.on("requestfinished", _dec)
    page.on("requestfailed", _dec)
    page.on("close", lambda *_: _INFLIGHT.pop(id(page), None))


def settle(page, ms: int = 500, timeout_ms: int = 10000) -> None:
    """Chờ trang yên: DOM tải xong + không còn request API nào đang chờ trong ~300ms, rồi đợi thêm `ms` cho SPA vẽ."""
    try:
        page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    except Exception:  # noqa: BLE001
        pass
    st = _INFLIGHT.get(id(page))
    if st is None:  # tab chưa được theo dõi: chờ networkidle ngắn thay vì 15s
        try:
            page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:  # noqa: BLE001
            pass
    else:
        deadline, quiet = time.time() + timeout_ms / 1000, 0
        while time.time() < deadline and quiet < 3:
            quiet = quiet + 1 if st["n"] <= 0 else 0
            page.wait_for_timeout(100)
    if ms:
        page.wait_for_timeout(ms)


def wait_api(page, url_part: str, action, timeout_ms: int = 10000):
    """Làm `action()` rồi chờ đúng response có `url_part` trong URL. Trả response (hoặc None nếu không thấy)."""
    try:
        with page.expect_response(lambda r: url_part in r.url, timeout=timeout_ms) as info:
            action()
        return info.value
    except Exception:  # noqa: BLE001
        return None


def total_count(page):
    """Số trong '총 N건' (tổng N bản ghi); None nếu không thấy."""
    m = re.search(r"총\s*([\d,]+)\s*건", page.inner_text("body"))
    return int(m.group(1).replace(",", "")) if m else None


def card_values(page, labels) -> dict:
    """Đọc số trên các thẻ tóm tắt: nhãn rồi (cùng dòng hoặc dòng kế) là số. Thẻ không đọc được thì không có trong kết quả."""
    txt = page.inner_text("body")
    out = {}
    for c in labels:
        m = re.search(re.escape(c) + r"\s*[:：]?\s*(\d[\d,]*)", txt)
        if m:
            out[c] = int(m.group(1).replace(",", ""))
    return out


def mark_existing(page) -> None:
    """Đánh dấu mọi phần tử đang có; sau đó new_text() chỉ lấy phần MỚI hiện ra (popover / modal / trang mới)."""
    page.evaluate("() => document.querySelectorAll('body *').forEach(e => e.setAttribute('data-qa-pre', '1'))")


def new_text(page) -> str:
    return page.evaluate("""() => [...document.querySelectorAll('body *:not([data-qa-pre])')]
        .filter(e => e.children.length === 0).map(e => (e.innerText || '').trim()).filter(Boolean).join(' | ')""")


def open_dropdown_options(page, label: str) -> list[str]:
    """Mở dropdown có nút chứa `label` và trả danh sách lựa chọn. Dropdown của app KHÔNG dùng role=option (đã dò DOM
    2026-11-28): lựa chọn là <span>/<div> thường -> đánh dấu phần tử có sẵn, bấm nút, lấy phần tử lá MỚI hiện ra và
    gắn data-qa-opt=1 để pick_option() bấm lại được. Không mở được -> []."""
    try:
        page.evaluate("() => document.querySelectorAll('[data-qa-opt]').forEach(e => e.removeAttribute('data-qa-opt'))")
        mark_existing(page)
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
    except Exception:  # noqa: BLE001
        return []


def pick_option(page, text: str) -> None:
    """Bấm lựa chọn có đúng chữ `text` trong dropdown vừa mở bằng open_dropdown_options()."""
    page.locator('[data-qa-opt="1"]').filter(has_text=re.compile(rf"^\s*{re.escape(text)}\s*$")).first.click()


def open_menu(page, group: str, label: str, start_path: str = START_PATH) -> bool:
    """Vào màn bằng menu trái: mở nhóm `group` nếu mục `label` chưa hiện rồi bấm `label`."""
    try:
        page.goto(BASE + start_path, wait_until="domcontentloaded")
        settle(page, 300)
        leaf = page.get_by_text(label, exact=False).first
        if leaf.count() == 0 or not leaf.is_visible():
            grp = page.get_by_text(group).first
            if grp.count():
                grp.click()
                page.wait_for_timeout(400)
        page.get_by_text(label, exact=False).first.click()
        settle(page)
        return True
    except Exception:  # noqa: BLE001
        return False


def open_route(page, path: str, marker: str = "") -> bool:
    """Vào màn bằng đường dẫn trực tiếp (bền hơn bấm menu theo chữ). `marker` = chữ phải thấy để coi là đã vào màn."""
    try:
        page.goto(BASE + path, wait_until="domcontentloaded")
        settle(page)
        return page.get_by_text(marker).count() > 0 if marker else True
    except Exception:  # noqa: BLE001
        return False


# ================================================================ đăng nhập

def _me(page):
    try:
        if not page.evaluate(f"() => !!sessionStorage.getItem('{TOKEN_KEY}')"):
            return None
        r = api(page, "GET", "/api/auth/login")
    except Exception:  # noqa: BLE001
        return None
    if r.get("status") != 200:
        return None
    d = unwrap(r.get("data"))
    return d if isinstance(d, dict) else {"raw": d}


def wait_for_login(page, timeout_s: int, creds) -> tuple[dict | None, str]:
    """Đăng nhập trong tab `page`. Có creds (.env) -> tự điền và chờ tối đa 60s (sai mật khẩu thì báo sớm, không treo
    `timeout_s`); không có -> chờ người dùng đăng nhập tay tối đa `timeout_s`. Trả (thông tin người dùng | None, lý do lỗi)."""
    page.goto(BASE + START_PATH, wait_until="domcontentloaded")
    if creds:
        print("\n>>> Tự đăng nhập bằng tài khoản trong .env (không in mật khẩu).")
        if not auto_login(page, creds):
            return None, "không điền được form đăng nhập (form đổi?)"
        limit = min(timeout_s, 60)
    else:
        print(f"\n>>> Hãy ĐĂNG NHẬP trong cửa sổ trình duyệt (chờ tối đa {timeout_s}s). Đăng nhập xong script tự chạy tiếp.\n")
        limit = timeout_s
    deadline = time.time() + limit
    while time.time() < deadline:
        me = _me(page)
        if me:
            return me, ""
        page.wait_for_timeout(1000)
    if creds:
        return None, "tự đăng nhập không thành công trong 60s (sai mật khẩu trong .env hoặc web lỗi)"
    return None, "hết thời gian chờ đăng nhập tay"


# ================================================================ Runner

# Mã lý do chuẩn cho SKIP/BLOCKED (đặt đầu `note`/`reason`: "MÃ: giải thích") để batch/skip_audit.py thống kê được mọi màn.
#   SPEC_PENDING     spec/Figma/PM chưa chốt (chỉ nhóm này là SKIP chính đáng)
#   NEED_WRITE_FLAG  ca ghi dữ liệu nhưng chạy không có --allow-create
#   NEED_DATA_FAILED đã thử dựng dữ liệu tiền điều kiện (fixture) nhưng hỏng
#   NEED_ACCOUNT     cần tài khoản/vai trò mà không đăng nhập được
#   SELECTOR_UNKNOWN chưa dò được selector/DOM
#   FEATURE_MISSING  spec nói có chức năng, đã dò kỹ (menu/icon/hover/popup/route khác) mà web không có -> KHÔNG skip: ca ghi FAIL kèm note
#                    "chưa có trên web — cần PM xác nhận (기준 확인)" + ảnh nơi đã tìm (người dùng chốt 2026-12-05)
REASON_CODES = ("SPEC_PENDING", "NEED_WRITE_FLAG", "NEED_DATA_FAILED", "NEED_ACCOUNT", "SELECTOR_UNKNOWN", "FEATURE_MISSING")


class FixtureError(Exception):
    """Dựng dữ liệu tiền điều kiện (fixture) thất bại -> ca phụ thuộc ghi BLOCKED NEED_DATA_FAILED, không SKIP."""

class Runner:
    def __init__(self, ticket: str, prefix: str, file: str, title: str = "", manual: dict | None = None,
                 code_width: int = 3):
        self.ticket, self.prefix, self.title = ticket, prefix, title
        self.here = os.path.dirname(os.path.abspath(file))
        self.manual = manual or {}
        self.code_width = code_width
        self.results: list[dict] = []
        self.ctx: dict = {}          # dữ liệu dùng chung giữa các ca (ctx["args"], ctx["me"], ...)
        self.meta: dict = {}         # khoá thêm vào results.json (vd created_ids: mục [QA-AI] đã tạo)
        self.run_dir = ""
        self.args = None
        self.creds = None
        self.pc = None
        self.browser = None
        self._fixtures: dict = {}
        self._t0 = 0.0
        self._cur_start = 0.0

    # ---------------------------------------------------------------- dữ liệu tiền điều kiện + đổi tài khoản
    def fixture(self, name: str, builder, page):
        """Dựng dữ liệu tiền điều kiện MỘT lần mỗi lượt chạy rồi dùng lại cho mọi ca cần nó.
        builder(page, ctx) -> giá trị (id/tên mục [QA-AI]…). Chỉ chạy khi có --allow-create; hỏng thì nhớ lỗi (không dựng lại
        nhiều lần) và ném FixtureError -> ca gọi ghi BLOCKED NEED_DATA_FAILED. Mục tạo ra nhớ trong results.json -> created_fixtures
        (để /tms-cleanup dọn). Chỉ tạo mục có tiền tố QA_PREFIX, không gán người khác."""
        if name in self._fixtures:
            ok, val = self._fixtures[name]
            if ok:
                return val
            raise FixtureError(f"dựng '{name}' đã thất bại trước đó: {val}")
        if not (self.args and self.args.allow_create):
            raise FixtureError(f"dựng '{name}' cần --allow-create")
        try:
            val = builder(page, self.ctx)
        except Exception as e:  # noqa: BLE001
            self._fixtures[name] = (False, f"{type(e).__name__}: {str(e)[:200]}")
            raise FixtureError(f"dựng '{name}' lỗi: {self._fixtures[name][1]}") from e
        if val is None:
            self._fixtures[name] = (False, "builder trả None (không tạo được)")
            raise FixtureError(f"dựng '{name}': builder trả None")
        self._fixtures[name] = (True, val)
        self.meta.setdefault("created_fixtures", {})[name] = val if isinstance(val, (str, int, float, bool)) else str(val)[:200]
        return val

    def as_account(self, account: str):
        """Context manager: mở một trang MỚI (context riêng) đăng nhập bằng tài khoản `account` trong .env (hien/trang/hoangnhat/…),
        dùng cho ca cần vai trò/người dùng khác. Không đổi phiên chính. Dùng: `with R.as_account("TRANG") as p2: ...`.
        Không đăng nhập được -> ném FixtureError("NEED_ACCOUNT …") để ca ghi BLOCKED."""
        from contextlib import contextmanager

        @contextmanager
        def _cm():
            if self.browser is None:
                raise FixtureError("NEED_ACCOUNT: chưa có trình duyệt")
            creds = resolve_creds(False, account)
            if not creds:
                raise FixtureError(f"NEED_ACCOUNT: không có tài khoản '{account}' trong .env")
            ctx2 = self.browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", timezone_id="Asia/Seoul")
            try:
                pg = ctx2.new_page()
                pg.set_default_timeout(8000)
                track_api(pg)
                me, why = wait_for_login(pg, 60, creds)
                if not me:
                    raise FixtureError(f"NEED_ACCOUNT: đăng nhập '{account}' không được ({why})")
                yield pg
            finally:
                ctx2.close()
        return _cm()

    # ---------------------------------------------------------------- ghi kết quả
    def key(self, code: str) -> str:
        code = str(code)
        return code if code.startswith(self.prefix) or code == "LOGIN" else f"{self.prefix}{code}"

    def record(self, code: str, name: str, status: str, **details) -> None:
        """Ghi kết quả một ca (FAIL + mark=selector: khoanh đỏ chỗ lỗi). MỖI CA MỘT BẢN GHI: gọi lại cùng mã thì gộp vào bản cũ, trạng thái = cái xấu nhất,
        chi tiết các lần sau lưu trong `steps` (batch đọc theo mã ca nên không được để FAIL bị đè)."""
        if status not in SEVERITY:
            raise ValueError(f"trạng thái không hợp lệ: {status}")
        k = self.key(code)
        mark = details.pop("mark", None)   # selector/Locator chỗ lỗi: khoanh đỏ + nhãn rồi chụp (chỉ khi FAIL, chế độ per-case)
        if status == "FAIL" and self.pc is not None and self.pc.cs is not None:
            self.pc.cs.mark(mark, str(details.get("reason") or details.get("err") or name)[:60])
        print(f"  {MARK.get(status, '?')} {k} [{status}] {name}", details or "")
        prev = next((r for r in self.results if r["tc"] == k), None)
        end = round(time.time() - self._t0, 1) if self._t0 else 0.0
        if prev is None:
            self.results.append({"tc": k, "name": name, "status": status, **details,
                                 "video_start_s": self._cur_start, "video_end_s": end})
        else:
            prev.setdefault("steps", []).append({"name": name, "status": status, **details})
            prev["status"] = worst(prev["status"], status)
            prev["video_end_s"] = end
        self._dump_progress()

    def ss(self, page, name: str) -> None:
        """Chụp ảnh. --evidence per-case: vào screenshots/<TC>/; không thì screenshots/<name>.png."""
        if self.pc is not None and self.pc.shot(name):
            return
        try:
            page.screenshot(path=os.path.join(self.run_dir, "screenshots", f"{name}.png"), full_page=True)
            print(f"    [ss] {name}.png")
        except Exception as e:  # noqa: BLE001
            print(f"    [ss-err] {name}: {str(e)[:100]}")

    def _dump_progress(self) -> None:
        if not self.run_dir:
            return
        try:
            with open(os.path.join(self.run_dir, "data", "progress.json"), "w", encoding="utf-8") as f:
                json.dump({"updated": now_kst().isoformat(timespec="seconds"),
                           "results": [{"tc": r["tc"], "status": r["status"]} for r in self.results]}, f, ensure_ascii=False)
        except OSError:
            pass

    # ---------------------------------------------------------------- tham số
    def parse_args(self, argv=None, extra_args=None):
        ap = argparse.ArgumentParser(description=f"{self.ticket} {self.title} — TMS QA tự động")
        ap.add_argument("--cases", default="", help="vd 001,025 (mặc định: tất cả)")
        ap.add_argument("--path", default="", help="route trực tiếp tới màn (nếu script hỗ trợ)")
        ap.add_argument("--login-timeout", type=int, default=300, help="giây chờ đăng nhập tay")
        ap.add_argument("--list-cases", action="store_true", help="in danh sách ca (JSON) rồi thoát, không mở trình duyệt")
        ap.add_argument("--manual-login", action="store_true", help="tự đăng nhập tay (mặc định: tự đăng nhập bằng .env)")
        ap.add_argument("--account", default="HIEN", help="tiền tố khoá trong .env: HIEN, TRANG, HOANGNHAT, PHONG, PHONG2, QATEST02")
        ap.add_argument("--headless", action="store_true", help="không hiện cửa sổ trình duyệt (batch dùng)")
        ap.add_argument("--allow-create", action="store_true", help=f"cho phép ca GHI dữ liệu (chỉ mục {QA_PREFIX})")
        ap.add_argument("--evidence", choices=("full", "per-case"), default="full",
                        help="full = một video cả màn · per-case = mỗi ca một video + ảnh theo Test case ID")
        if extra_args:
            extra_args(ap)
        return ap.parse_args(argv)

    # ---------------------------------------------------------------- chạy
    def main(self, cases: list, open_screen=None, argv=None, extra_args=None) -> None:
        """cases: [(mã, hàm)] hoặc [(mã, hàm, {"write": True})]. open_screen(page, args) -> bool vào màn trước mỗi ca."""
        cases = [(c[0], c[1], c[2] if len(c) > 2 else {}) for c in cases]
        args = self.args = self.parse_args(argv, extra_args)
        if args.list_cases:
            print(json.dumps({"auto": [c for c, _, _ in cases], "manual": list(self.manual),
                              "evidence": ["full", "per-case"]}))
            return
        wanted = {c.strip().zfill(self.code_width) for c in args.cases.split(",") if c.strip()}
        want = lambda c: not wanted or c in wanted  # noqa: E731
        self.ctx["args"] = args

        runs = os.path.join(self.here, "evidence", "runs")
        stamp, n = f"{now_kst():%Y-%m-%d_%H%M}", 1
        self.run_dir = os.path.join(runs, f"{stamp}_auto")
        while os.path.exists(self.run_dir):  # hai lần chạy cùng phút không ghi đè nhau
            n += 1
            self.run_dir = os.path.join(runs, f"{stamp}_{n}_auto")
        for sub in ("screenshots", "video", "data", "trace", "report"):
            os.makedirs(os.path.join(self.run_dir, sub), exist_ok=True)
        print(f"{self.ticket} — bằng chứng lưu ở {self.run_dir}")
        self.pc = PerCase(args.evidence, self.results)
        self.creds = resolve_creds(args.manual_login, args.account)

        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = self.browser = pw.chromium.launch(headless=args.headless)
            context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR",
                                          timezone_id="Asia/Seoul", **self.pc.video_kwargs(self.run_dir))
            page = context.new_page()
            page.set_default_timeout(8000)  # không để 1 selector sai treo 30s/lần
            track_api(page)
            self._t0 = time.time()
            tracing = False
            try:
                if not self.creds and args.headless:  # headless không có ai đăng nhập tay: báo ngay, đừng chờ hết --login-timeout
                    me, why = None, "không có tài khoản trong .env cho --account này (chạy --headless không đăng nhập tay được)"
                else:
                    me, why = wait_for_login(page, args.login_timeout, self.creds)
                if not me:
                    self.record("LOGIN", "đăng nhập", "BLOCKED", reason=why)
                else:
                    # trace bắt đầu SAU đăng nhập: thao tác điền mật khẩu không được ghi vào trace.zip
                    context.tracing.start(screenshots=True, snapshots=True, sources=False)
                    tracing = True
                    self.ctx["me"] = {k: me.get(k) for k in ("userId", "name", "role")}
                    print(f"Đăng nhập: {self.ctx['me']}\n")
                    self.pc.setup(browser, self.run_dir, BASE, TOKEN_KEY, self.creds, page)
                    self._run_cases(page, cases, open_screen, want)
            finally:
                if tracing:
                    try:
                        context.tracing.stop(path=os.path.join(self.run_dir, "trace", "trace.zip"))
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    vid = page.video
                    page.close()
                    if not self.pc.enabled and vid:
                        vid.save_as(os.path.join(self.run_dir, "video", "full_run.webm"))
                except Exception as e:  # noqa: BLE001
                    print(f"    [video] không lưu được: {str(e)[:100]}")
                browser.close()
                shutil.rmtree(os.path.join(self.run_dir, "video", "_tmp"), ignore_errors=True)
        self.finish()

    def _ensure_session(self, page) -> bool:
        """Token ~30 phút: trước mỗi ca (chế độ full) kiểm /api/auth/login; hết hạn thì tự đăng nhập lại bằng .env."""
        if _me(page):
            return True
        if not self.creds:
            return False
        print("    [đăng nhập lại] token hết hạn — tự đăng nhập lại bằng .env")
        me, _ = wait_for_login(page, 60, self.creds)
        if me and self.pc is not None and self.pc.rec is not None:
            self.pc.rec.adopt_login(page)
        return bool(me)

    def _run_cases(self, page, cases, open_screen, want) -> None:
        for code, fn, opt in cases:
            if not want(code):
                continue
            if opt.get("write") and not self.args.allow_create:
                self.record(code, fn.__doc__.strip().splitlines()[0] if fn.__doc__ else "ca ghi dữ liệu", "SKIP",
                            note="NEED_WRITE_FLAG: ca ghi dữ liệu — chạy lại với --allow-create")
                continue
            self._cur_start = round(time.time() - self._t0, 1)
            tc = self.key(code)
            try:
                if not self.pc.enabled and not self._ensure_session(page):
                    self.record(code, "phiên đăng nhập", "BLOCKED", reason="token hết hạn và không đăng nhập lại được")
                    continue
                with self.pc.case(tc, page) as pg:
                    track_api(pg)
                    if open_screen is not None and not open_screen(pg, self.args):
                        self.record(code, "vào màn", "BLOCKED", reason="không vào được màn — kiểm tra menu/route (--path)")
                    else:
                        reset_ops()  # bấm menu vào màn không tính là thao tác của ca
                        fn(pg, self.ctx)
                if not any(r["tc"] == tc for r in self.results):
                    self.record(code, "ca không ghi kết quả", "BLOCKED", reason="hàm ca kết thúc mà không gọi record() — lỗi script")
            except FixtureError as e:
                why = str(e)
                self.record(code, "dữ liệu/tài khoản tiền điều kiện", "BLOCKED",
                            reason=why if why.startswith("NEED_") else f"NEED_DATA_FAILED: {why}")
            except Exception as e:  # noqa: BLE001
                self.record(code, "lỗi script", "BLOCKED", err=f"{type(e).__name__}: {str(e)[:280]}")
            self.pc.attach(tc, opt.get("evidence") or ("video" if opt.get("write") else "auto"))
        for code, (name, why) in self.manual.items():
            if want(code):
                self.record(code, name, "SKIP", note=why)

    def finish(self) -> None:
        with open(os.path.join(self.run_dir, "data", "results.json"), "w", encoding="utf-8") as f:
            json.dump({"ticket": self.ticket, "run_at": now_kst().isoformat(), "me": self.ctx.get("me"),
                       **self.meta, "results": self.results}, f, ensure_ascii=False, indent=2)
        cnt = Counter(r["status"] for r in self.results)
        print(f"\n================ TỔNG KẾT {self.ticket} ================")
        for st in ("PASS", "FAIL", "BLOCKED", "SKIP"):
            print(f"  {st:8} {cnt.get(st, 0)}")
        if self.meta:
            print(f"\n  Thông tin thêm: {json.dumps(self.meta, ensure_ascii=False)[:300]}")
        print(f"\n  Kết quả: {os.path.join(self.run_dir, 'data', 'results.json')}")
        sys.exit(1 if cnt.get("FAIL") or cnt.get("BLOCKED") else 0)
