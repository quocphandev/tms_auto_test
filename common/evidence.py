"""Bằng chứng theo từng ca: mỗi ca một video + ảnh đặt tên theo Test case ID, có con trỏ chuột và khung đỏ quanh phần tử vừa thao tác.

Dùng trong script test (xem screens/_mau/test_mau_hserp1128.py làm mẫu):

    from evidence import Recorder, install_locator_patch
    rec = Recorder(browser, run_dir, base_url, token_key="tmsiws.at", creds=creds)
    rec.adopt_login(login_page)                      # lấy token từ tab đã đăng nhập
    with rec.case("TC_FUP_001") as cs:               # cs.page = trang MỚI (context riêng, có quay video)
        ...                                          # thao tác bình thường; cs.shot("overview") chụp ảnh
    rec.last_files                                   # ["screenshots/TC_FUP_001/TC_FUP_001_01_overview.png", "video/TC_FUP_001.webm"]

Đầu ra trong thư mục lần chạy:  screenshots/<TC>/<TC>_NN_<nhãn>.png  ·  video/<TC>.webm
- Con trỏ: chấm đỏ bám theo chuột (mousemove); click/gõ/focus -> vòng đỏ quanh phần tử đích.
- install_locator_patch(): trước click/fill/hover/... chuột di chuyển MƯỢT tới giữa phần tử + khoanh đỏ ~0.4s rồi mới thao tác thật.
- Token (sessionStorage `tmsiws.at`) được nạp vào context mới; nếu vẫn bị đưa về form đăng nhập thì tự đăng nhập lại bằng .env.
Không in/ghi mật khẩu hay token.
"""
from __future__ import annotations

import os
import re
import shutil
import time
from contextlib import contextmanager

OVERLAY_JS = r"""
(() => {
  if (window.__qaOverlay) return; window.__qaOverlay = true;
  const css = document.createElement('style');
  css.textContent = `
    #__qa_cursor{position:fixed;z-index:2147483647;width:26px;height:26px;margin:-13px 0 0 -13px;border-radius:50%;
      background:rgba(255,230,0,.55);border:3px solid #e00;box-shadow:0 0 0 3px #fff,0 0 10px rgba(0,0,0,.6);pointer-events:none;left:-50px;top:-50px}
    #__qa_cursor.down{transform:scale(1.8);background:rgba(255,0,0,.85)}
    .__qa_box{position:fixed;z-index:2147483646;pointer-events:none;border:3px solid #ff1a1a;border-radius:4px;
      box-shadow:0 0 0 2px rgba(255,255,255,.8);transition:opacity .25s}`;
  const mount = () => {
    (document.head || document.documentElement).appendChild(css);
    const c = document.createElement('div'); c.id = '__qa_cursor'; document.documentElement.appendChild(c);
    window.__qaCursor = c;
  };
  if (document.documentElement) mount(); else document.addEventListener('DOMContentLoaded', mount);
  const place = (e) => { const c = window.__qaCursor; if (c) { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; } };
  window.__qaBox = (el, ms) => {
    try {
      if (!el || !el.getBoundingClientRect) return;
      const r = el.getBoundingClientRect(); if (r.width < 1 && r.height < 1) return;
      const b = document.createElement('div'); b.className = '__qa_box';
      b.style.left = (r.left - 3) + 'px'; b.style.top = (r.top - 3) + 'px';
      b.style.width = (r.width + 6) + 'px'; b.style.height = (r.height + 6) + 'px';
      document.documentElement.appendChild(b);
      setTimeout(() => { b.style.opacity = 0; setTimeout(() => b.remove(), 300); }, ms || 1300);
    } catch (e) {}
  };
  window.__qaMark = (el, label) => {
    try {
      if (!el || !el.getBoundingClientRect) return;
      el.scrollIntoView({block: 'center', inline: 'nearest'});
      const r = el.getBoundingClientRect();
      const b = document.createElement('div'); b.className = '__qa_err';
      b.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;border:4px solid #ff0000;border-radius:4px;'
        + 'box-shadow:0 0 0 3px #fff,0 0 14px 4px rgba(255,0,0,.7);left:' + (r.left - 4) + 'px;top:' + (r.top - 4) + 'px;width:'
        + (r.width + 8) + 'px;height:' + (r.height + 8) + 'px';
      document.documentElement.appendChild(b);
      if (label) {
        const t = document.createElement('div'); t.className = '__qa_err';
        t.textContent = '\u2717 ' + label;
        const below = r.top < 40;
        t.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;background:#e00;color:#fff;font:bold 13px/1.3 sans-serif;'
          + 'padding:3px 8px;border-radius:4px;max-width:520px;left:' + Math.max(4, r.left) + 'px;top:' + (below ? r.bottom + 8 : r.top - 30) + 'px';
        document.documentElement.appendChild(t);
      }
    } catch (e) {}
  };
  document.addEventListener('mousemove', place, true);
  document.addEventListener('mousedown', (e) => { place(e); window.__qaCursor && window.__qaCursor.classList.add('down'); window.__qaBox(e.target, 2000); }, true);
  document.addEventListener('mouseup', () => { window.__qaCursor && window.__qaCursor.classList.remove('down'); }, true);
  document.addEventListener('focusin', (e) => { if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) window.__qaBox(e.target, 1300); }, true);
  document.addEventListener('keydown', (e) => { if (/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) window.__qaBox(e.target, 900); }, true);
})();
"""

_PATCHED = False
_OPS = {"n": 0, "last": None}   # số thao tác thật trong ca hiện tại + locator thao tác gần nhất (vị trí lỗi mặc định)
def reset_ops() -> None:
    """Đếm lại từ 0: gọi sau khi đăng nhập/mở màn xong để thao tác chuẩn bị (bấm menu, điền form đăng nhập) không bị tính là thao tác của ca."""
    _OPS["n"], _OPS["last"] = 0, None


DYNAMIC_OPS = 3                 # >= ngần này thao tác (hoặc ca write) => ca ĐỘNG => bằng chứng là video; ít hơn => ảnh


def install_locator_patch(pause_ms: int = 350):
    """Bọc Locator.click/dblclick/hover/fill/type/press/select_option/check: di chuột mượt tới giữa phần tử + khoanh đỏ rồi mới thao tác.
    Lỗi trong phần trang trí bị nuốt (không làm hỏng ca); chỉ gọi 1 lần (idempotent)."""
    global _PATCHED
    if _PATCHED:
        return
    from playwright.sync_api import Locator

    def decorate(loc, pause):
        page = loc.page
        _OPS["n"] += 1
        _OPS["last"] = loc
        try:
            loc.scroll_into_view_if_needed(timeout=2000)
            box = loc.bounding_box(timeout=2000)
            if not box:
                return
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y, steps=18)
            loc.evaluate("(el) => window.__qaBox && window.__qaBox(el, 2000)")
            page.wait_for_timeout(pause)
        except Exception:  # noqa: BLE001
            pass

    for name in ("click", "dblclick", "hover", "fill", "type", "press", "select_option", "check", "uncheck"):
        orig = getattr(Locator, name)

        def make(orig=orig):
            def wrapper(self, *a, **kw):
                decorate(self, pause_ms)
                return orig(self, *a, **kw)
            wrapper.__name__ = orig.__name__
            return wrapper
        setattr(Locator, name, make())
    _PATCHED = True


def _safe(name: str) -> str:
    return re.sub(r"[^\w.\-]+", "_", name).strip("_")[:60] or "x"


class CaseCtx:
    """Một ca: context riêng + video. `page` dùng như page thường; `shot()` lưu ảnh theo ca."""

    def __init__(self, rec: "Recorder", tc: str, context, page):
        self.rec, self.tc, self.context, self.page = rec, tc, context, page
        self.n = 0
        self.files: list = []
        self.marked: list = []   # ảnh đã khoanh đỏ chỗ lỗi
        self.ops = 0

    def shot(self, label: str = "", full_page: bool = True) -> str:
        self.n += 1
        d = os.path.join(self.rec.run_dir, "screenshots", self.tc)
        os.makedirs(d, exist_ok=True)
        fn = f"{self.tc}_{self.n:02d}" + (f"_{_safe(label)}" if label else "") + ".png"
        try:
            self.page.screenshot(path=os.path.join(d, fn), full_page=full_page)
            rel = f"screenshots/{self.tc}/{fn}"
            self.files.append(rel)
            print(f"    [ss] {rel}")
            return rel
        except Exception as e:  # noqa: BLE001
            print(f"    [ss-err] {fn}: {str(e)[:100]}")
            return ""

    def mark(self, target=None, label: str = "") -> str:
        """Khoanh đỏ GIỮ NGUYÊN + nhãn '✗ <label>' quanh chỗ lỗi rồi chụp ảnh (khung vẫn còn trên màn nên video cũng thấy).
        target: Locator | selector (str) | None (= phần tử thao tác gần nhất). Không khoanh được thì vẫn chụp ảnh."""
        try:
            loc = self.page.locator(target).first if isinstance(target, str) else (target or _OPS["last"])
            if loc is not None:
                loc.evaluate("(el, t) => window.__qaMark && window.__qaMark(el, t)", (label or "LỖI")[:80], timeout=2500)
                self.page.wait_for_timeout(1200)  # đủ lâu để video thấy khung
        except Exception as e:  # noqa: BLE001
            print(f"    [mark] không khoanh được: {str(e)[:80]}")
        rel = self.shot("LOI_" + (label or "auto"), full_page=False)
        if rel:
            self.marked.append(rel)
        return rel


class Recorder:
    def __init__(self, browser, run_dir: str, base_url: str, token_key: str = "tmsiws.at", creds=None,
                 viewport=None, locale: str = "ko-KR", timezone_id: str = "Asia/Seoul", start_path: str = "/my-task"):
        self.browser, self.run_dir, self.base = browser, run_dir, base_url.rstrip("/")
        self.token_key, self.creds = token_key, creds
        self.viewport = viewport or {"width": 1280, "height": 800}
        self.locale, self.tz, self.start_path = locale, timezone_id, start_path
        self.token = ""
        self.last_files: list = []
        self.status_of = None   # callable(tc) -> trạng thái ca (PerCase gắn vào) để tự khoanh lỗi khi FAIL
        self.last_ops = 0
        self.last_marked: list = []
        for sub in ("screenshots", "video", "data", "trace", "report"):
            os.makedirs(os.path.join(run_dir, sub), exist_ok=True)
        for d in os.listdir(os.path.join(run_dir, "video")):
            if d.startswith("_tmp_"):
                shutil.rmtree(os.path.join(run_dir, "video", d), ignore_errors=True)
        install_locator_patch()

    def adopt_login(self, page) -> bool:
        """Đọc token từ tab đã đăng nhập (giữ trong bộ nhớ, không ghi ra file)."""
        try:
            self.token = page.evaluate(f"() => sessionStorage.getItem('{self.token_key}') || ''") or ""
        except Exception:  # noqa: BLE001
            self.token = ""
        return bool(self.token)

    def _ensure_logged_in(self, page):
        """Vào trang đầu; nếu hiện form đăng nhập thì tự đăng nhập bằng .env và cập nhật token."""
        page.goto(self.base + self.start_path, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:  # noqa: BLE001
            pass
        try:
            pw = page.locator("input[type=password]").first
            pw.wait_for(state="visible", timeout=6000)
        except Exception:  # noqa: BLE001
            return  # không thấy form = đã vào trong
        if not self.creds:
            print("    [cảnh báo] token hết hạn và không có tài khoản trong .env (--manual-login?) -> các ca sau sẽ BLOCKED")
            return
        from tms_auth import auto_login
        auto_login(page, self.creds)
        for _ in range(30):
            if self.adopt_login(page):
                break
            page.wait_for_timeout(500)
        page.wait_for_timeout(800)

    @contextmanager
    def case(self, tc: str):
        tmp = os.path.join(self.run_dir, "video", "_tmp_" + _safe(tc))
        _OPS["n"], _OPS["last"] = 0, None
        self.last_marked = []
        self.last_files = []  # không để dính danh sách của ca trước nếu ca này hỏng sớm
        ctx = self.browser.new_context(viewport=self.viewport, locale=self.locale, timezone_id=self.tz,
                                       record_video_dir=tmp, record_video_size=self.viewport)
        ctx.add_init_script(OVERLAY_JS)
        if self.token:
            tok = self.token.replace("\\", "\\\\").replace("'", "\\'")
            org = self.base.replace("\\", "\\\\").replace("'", "\\'")
            ctx.add_init_script(f"try{{ if(location.origin==='{org}' && !sessionStorage.getItem('{self.token_key}')) sessionStorage.setItem('{self.token_key}','{tok}'); }}catch(e){{}}")
        page = ctx.new_page()
        page.set_default_timeout(8000)
        cs = CaseCtx(self, tc, ctx, page)
        try:
            try:
                self._ensure_logged_in(page)
            except Exception as e:  # noqa: BLE001  (goto lỗi/timeout: để ca tự báo BLOCKED, không làm chết cả lần chạy)
                print(f"    [cảnh báo] {tc}: không vào được trang đầu ({str(e)[:100]})")
            reset_ops()
            try:  # trace bắt đầu SAU khi (tự) đăng nhập lại: mật khẩu điền vào form không lọt vào trace
                ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
            except Exception:  # noqa: BLE001
                pass
            yield cs
        finally:
            vid = ""
            try:  # còn trang sống: FAIL mà script chưa khoanh -> tự khoanh; chưa có ảnh nào (vd BLOCKED) -> chụp trạng thái
                st = self.status_of(tc) if self.status_of else ""
                if st == "FAIL" and not cs.marked:
                    cs.mark(None, "lỗi")
                elif not cs.files:
                    cs.shot("trang_thai", full_page=False)
            except Exception:  # noqa: BLE001
                pass
            cs.ops = _OPS["n"]
            self.last_ops, self.last_marked = cs.ops, list(cs.marked)
            try:
                ctx.tracing.stop(path=os.path.join(self.run_dir, "trace", f"{_safe(tc)}.zip"))
            except Exception:  # noqa: BLE001
                pass
            try:
                v = page.video
                page.close()
                dst = os.path.join(self.run_dir, "video", f"{_safe(tc)}.webm")
                v.save_as(dst)
                vid = f"video/{_safe(tc)}.webm"
            except Exception as e:  # noqa: BLE001
                print(f"    [video] không lưu được {tc}: {str(e)[:100]}")
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass
            shutil.rmtree(tmp, ignore_errors=True)
            self.last_files = cs.files + ([vid] if vid else [])


class PerCase:
    """Lớp mỏng để NỐI bằng chứng theo ca vào một script test chỉ bằng vài dòng (mẫu: screens/_mau/test_mau_hserp1128.py).

        _pc = PerCase(args.evidence, _results)                              # args.evidence: "full" (mặc định) | "per-case"
        context = browser.new_context(..., **_pc.video_kwargs(SSDIR))       # per-case: không quay video cả màn
        _pc.setup(browser, SSDIR, BASE, TOKEN_KEY, creds, page)             # sau khi đăng nhập xong
        def ss(page, name): if _pc.shot(name): return ...                    # ảnh vào screenshots/<TC>/
        try:
            with _pc.case(tc, page) as pg:                                   # per-case: pg = trang mới (context riêng, có video); full: pg = page
                fn(pg, _ctx)
        except Exception as e: record(...)
        _pc.attach(tc)                                                       # gắn "evidence": [ảnh, video] vào kết quả của ca
        # cuối script: if not _pc.enabled: lưu video full_run.webm như cũ
    """

    def __init__(self, mode: str, results: list, viewport: dict | None = None):
        self.enabled = (mode == "per-case")
        self.results = results
        self.viewport = viewport or {"width": 1280, "height": 800}
        self.rec = None
        self.cs = None

    def video_kwargs(self, run_dir: str) -> dict:
        if self.enabled:
            return {}
        return {"record_video_dir": os.path.join(run_dir, "video", "_tmp"), "record_video_size": self.viewport}

    def setup(self, browser, run_dir: str, base: str, token_key: str, creds, login_page) -> None:
        if self.enabled:
            self.rec = Recorder(browser, run_dir, base, token_key, creds, viewport=self.viewport)
            self.rec.status_of = self._status
            self.rec.adopt_login(login_page)

    @contextmanager
    def case(self, tc: str, main_page):
        if self.rec is None:
            yield main_page
            return
        with self.rec.case(tc) as cs:
            self.cs = cs
            try:
                yield cs.page
            finally:
                self.cs = None

    def shot(self, name: str) -> bool:
        """True nếu đã chụp vào thư mục theo ca (khi đó script không chụp kiểu cũ nữa)."""
        if self.cs is None:
            return False
        self.cs.shot(re.sub(r"^C?\d{3}_(\d+_)?", "", name))
        return True

    def _status(self, tc: str) -> str:
        return next((r.get("status", "") for r in self.results if r.get("tc") == tc), "")

    def attach(self, tc: str, mode: str = "auto") -> None:
        """Gắn bằng chứng của ca: MỘT loại duy nhất (ảnh HOẶC video), xoá loại còn lại khỏi đĩa."""
        if self.rec is None:
            return
        for r in self.results:
            if r.get("tc") == tc:
                r["evidence"] = finalize_files(self.rec.run_dir, self.rec.last_files, self.rec.last_marked,
                                               r.get("status", ""), mode, self.rec.last_ops)
                r["evidence_kind"] = "video" if any(f.endswith(".webm") for f in r["evidence"]) else ("shot" if r["evidence"] else "")


def choose_kind(status: str, mode: str, ops: int) -> str:
    """'shot' | 'video' | '' — mỗi ca đúng MỘT loại. BLOCKED/SKIP: ảnh/không có; còn lại theo mode (shot|video) hoặc auto (đủ thao tác => video)."""
    if status == "SKIP":
        return ""
    if status == "BLOCKED":
        return "shot"
    if mode in ("shot", "video"):
        return mode
    return "video" if ops >= DYNAMIC_OPS else "shot"


def finalize_files(run_dir: str, files: list, marked: list, status: str, mode: str, ops: int) -> list:
    """Lọc danh sách file của ca theo choose_kind và xoá file loại bị bỏ. Ảnh: ưu tiên ảnh khoanh đỏ (nếu có), không thì 2 ảnh cuối."""
    kind = choose_kind(status, mode, ops)
    imgs = [f for f in files if f.endswith(".png")]
    vids = [f for f in files if f.endswith(".webm")]
    if kind == "video" and vids:
        keep, drop = vids, imgs
    else:
        kind = "shot"
        keep = [f for f in imgs if f in marked] or imgs[-2:]
        drop = vids + [f for f in imgs if f not in keep]
        if status == "SKIP":
            keep, drop = [], vids + imgs
    for f in drop:
        try:
            os.remove(os.path.join(run_dir, *f.split("/")))
        except OSError:
            pass
    return keep
