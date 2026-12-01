"""HSERP-1128 — quan sát phạm vi xem theo vai trò (TC_FUP_019 bước 2, 020, 021, 022, 023). CHỈ ĐỌC.

Mỗi tài khoản đăng nhập trong 1 browser context riêng (sessionStorage tách biệt), tự điền form bằng
<PREFIX>_TEST_ID / <PREFIX>_TEST_PW trong .env (người dùng đã cho phép; KHÔNG in/ghi mật khẩu).
Với mỗi tài khoản ghi: vai trò thật từ /api/auth/login, thẻ tóm tắt, 총 N건, tên cuộc họp, số dòng con,
số dòng con có nút '상태 변경' (đổi được trạng thái) và số dòng chỉ có badge (read-only). KHÔNG bấm đổi gì.

Script này CHỈ THU THẬP SỐ LIỆU. Kết luận PASS/FAIL cho 020/022/023 phụ thuộc phạm vi quản lý của Admin (chờ
Q&A #29) và dữ liệu quyền riêng -> ghi `기준 확인`, không tự kết FAIL.

CÁCH CHẠY (từ thư mục screens/HSERP-1128/)
    python test_hserp1128_roles.py
    python test_hserp1128_roles.py --accounts HIEN,TRANG,HOANGNHAT,QATEST02
KẾT QUẢ: evidence/runs/YYYY-MM-DD_HHMM_roles/ -> screenshots/*.png, data/roles.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from playwright.sync_api import sync_playwright

import test_hserp1128 as t  # phần riêng của màn (table_data, meeting_rows, child_rows, CARDS, open_screen)
import tms_runner as k  # khung chung (đã có trong sys.path do test_hserp1128 thêm common/)
from tms_auth import load_env_creds  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

ACCOUNTS = "HIEN,TRANG,HOANGNHAT,QATEST02"


def load_all(page, total):
    """Cuộn khung <main> cho tới khi tải hết các trang của cuộn vô hạn."""
    last = -1
    for _ in range(12):
        page.evaluate("() => { const m = document.querySelector('main'); if (m) m.scrollTo(0, m.scrollHeight); }")
        page.wait_for_timeout(1200)
        n = len(t.meeting_rows(t.table_data(page)))
        if n == last or (total and n >= total):
            break
        last = n


def expand_all(page):
    page.evaluate("""() => {
        const btns = [...document.querySelectorAll('button[aria-label="후속조치 펼치기"]')];
        btns.forEach(b => b.click());
    }""")
    page.wait_for_timeout(1500)


def observe(page, prefix: str, outdir: str) -> dict:
    out = {"account": prefix}
    if not k.open_menu(page, t.MENU_GROUP, t.MENU_LABEL):
        out["error"] = "không mở được màn 회의 후속조치"
        return out
    k.settle(page, 1000)
    me = k.api(page, "GET", "/api/auth/login", None)
    d = me["data"]
    d = d.get("data") if isinstance(d, dict) and "data" in d else d
    out["me"] = {k: (d or {}).get(k) for k in ("userId", "name", "role")} if isinstance(d, dict) else None
    out["cards"] = k.card_values(page, t.CARDS)
    total = k.total_count(page)
    out["total"] = total
    load_all(page, total)
    td = t.table_data(page)
    meetings = t.meeting_rows(td)
    out["meetings_loaded"] = len(meetings)
    out["meeting_names"] = [m[1].split("\n")[0] for m in meetings] if meetings and len(meetings[0]) > 1 else []
    followup_sum = 0
    for m in meetings:
        try:
            followup_sum += int("".join(ch for ch in m[5] if ch.isdigit()) or 0)
        except (IndexError, ValueError):
            pass
    out["followup_sum_in_table"] = followup_sum
    expand_all(page)
    td2 = t.table_data(page)
    kids = t.child_rows(td2)
    out["children"] = len(kids)
    editable = page.locator('button[aria-label="상태 변경"]').count()
    out["children_with_status_dropdown"] = editable
    out["children_readonly_badge"] = max(0, len(kids) - editable)
    out["child_samples"] = [[c.strip() for c in k[1:2] + k[6:7]] for k in kids[:8]]
    try:
        page.screenshot(path=os.path.join(outdir, "screenshots", f"roles_{prefix}.png"), full_page=True)
    except Exception as e:  # noqa: BLE001
        print(f"    [ss-err] roles_{prefix}: {str(e)[:100]}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--accounts", default=ACCOUNTS, help="tiền tố khoá trong .env, ngăn cách bằng dấu phẩy")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    outdir = os.path.join(here, "evidence", "runs", f"{k.now_kst():%Y-%m-%d_%H%M}_roles")
    for sub in ("screenshots", "data"):
        os.makedirs(os.path.join(outdir, sub), exist_ok=True)
    print(f"HSERP-1128 roles — bằng chứng ở {outdir}")

    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=args.headless)
        for prefix in [a.strip().upper() for a in args.accounts.split(",") if a.strip()]:
            creds = load_env_creds(prefix)
            if not creds:
                print(f"  ■ {prefix}: thiếu {prefix}_TEST_ID/PW trong .env -> BLOCKED")
                results.append({"account": prefix, "error": "BLOCKED: thiếu thông tin trong .env"})
                continue
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", timezone_id="Asia/Seoul")
            page = ctx.new_page()
            page.set_default_timeout(8000)
            try:
                me, why = k.wait_for_login(page, 60, creds)
                if not me:
                    results.append({"account": prefix, "error": f"BLOCKED: {why}"})
                    print(f"  ■ {prefix}: đăng nhập không thành công")
                    continue
                r = observe(page, prefix, outdir)
            except Exception as e:  # noqa: BLE001
                r = {"account": prefix, "error": f"BLOCKED: {str(e)[:200]}"}
            finally:
                ctx.close()
            results.append(r)
            brief = {k: v for k, v in r.items() if k not in ("meeting_names", "child_samples")}
            print(f"  · {prefix}: {json.dumps(brief, ensure_ascii=False)}")
        browser.close()

    with open(os.path.join(outdir, "data", "roles.json"), "w", encoding="utf-8") as f:
        json.dump({"run_at": k.now_kst().isoformat(), "results": results}, f, ensure_ascii=False, indent=2)
    print(f"\nKết quả: {os.path.join(outdir, 'data', 'roles.json')}")


if __name__ == "__main__":
    main()
