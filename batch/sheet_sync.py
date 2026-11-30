"""Bước ① của quy trình khép kín: đọc testcase của một tab Google Sheet -> screens/<ticket>/evidence/testcases.json.

Chỉ ĐỌC Sheet (OAuth, xem google_auth.py), không gọi AI, không tốn token. Sheet lấy từ QA_SHEET_URL trong .env.
File được ghi có cờ "synced_from_sheet": true. File testcases.json do người/`/tms-qa-test` viết tay (không có cờ đó) thì
KHÔNG bị ghi đè; bản đọc từ Sheet khi đó được lưu cạnh nó thành testcases.sheet.json để so.

  python batch/sheet_sync.py --tab "HSERP- 1140 (023)"            đọc 1 tab
  python batch/sheet_sync.py --plan                                đọc mọi tab đang bật trong KE_HOACH_CHAY.txt
  python batch/sheet_sync.py --tab "HSERP- 1140 (023)" --dry-run   chỉ in số ca, không ghi file
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import os
import sys
from datetime import datetime

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BATCH_DIR)
sys.path.insert(0, BATCH_DIR)
import plan as planmod  # noqa: E402
import publish_evidence as pub  # noqa: E402
import google_auth  # noqa: E402

# tên cột trong Sheet (so khớp không phân biệt hoa thường, bỏ khoảng trắng thừa)
COLS = {
    "id": ["test case id", "tc id"],
    "title": ["test scenario", "scenario", "test case name"],
    "precondition": ["pre-condition", "precondition", "pre condition"],
    "step": ["step", "test step", "steps"],
    "expected": ["expected result", "expected"],
    "role": ["role"],
    "note": ["note"],
    "type": ["type"],
}
TEXT_KEYS = ("step", "expected", "note")
NOTE_UNCLEAR_RE = re.compile(r"confirm|tbd|\?\?\?|확인\s*필요|미정|chưa rõ|cần xác nhận|cần confirm|chưa có (mô tả|spec|tiêu chí)", re.I)
TEXT_UNCLEAR_RE = re.compile(r"\?\?\?|tbd|미정", re.I)


def is_unclear(c: dict) -> bool:
    """Ca chưa rõ tiêu chí: Expected rỗng, hoặc Note có 'confirm/cần xác nhận/???', hoặc Step/Expected có '???'/TBD.
    Chỉ là cờ gợi ý để batch cho Claude tra Jira/Figma; không đổi chữ ký (signature) của testcase."""
    return (not str(c.get("expected") or "").strip()
            or bool(NOTE_UNCLEAR_RE.search(str(c.get("note") or "")))
            or bool(TEXT_UNCLEAR_RE.search(str(c.get("step") or "") + " " + str(c.get("expected") or ""))))


def _norm(v) -> str:
    return " ".join(str(v or "").split())


def parse_rows(rows: list) -> dict:
    """rows: ô của tab (list các dòng). Trả về {"cases": [...], "header_row": số dòng (1-based) hoặc 0, "missing": [cột thiếu]}.
    Ca trải nhiều dòng (ô Test case ID chỉ ghi ở dòng đầu) được gộp: Step/Expected/Note nối thêm dòng."""
    h = pub.find_header(rows)
    if h < 0:
        return {"cases": [], "header_row": 0, "missing": ["Test case ID"]}
    head = [_norm(c).lower() for c in rows[h]]
    idx: dict = {}
    for key, names in COLS.items():
        for i, c in enumerate(head):
            if c in names:
                idx[key] = i
                break
    missing = [k for k in ("title", "step", "expected") if k not in idx]

    def cell(r, k):
        return _norm(r[idx[k]]) if k in idx and idx[k] < len(r) else ""

    def raw(r, k):  # giữ xuống dòng của Step/Expected
        return str(r[idx[k]]).strip() if k in idx and idx[k] < len(r) else ""

    cases: list = []
    for n, r in enumerate(rows[h + 1:], start=h + 2):
        tid = cell(r, "id")
        if tid:
            cases.append({"id": tid, "title": cell(r, "title"), "precondition": raw(r, "precondition"), "step": raw(r, "step"),
                          "expected": raw(r, "expected"), "role": cell(r, "role"), "type": cell(r, "type"), "note": raw(r, "note"), "row": n})
        elif cases and any(cell(r, k) for k in TEXT_KEYS):
            c = cases[-1]
            for k in TEXT_KEYS:
                v = raw(r, k)
                if v:
                    c[k] = (c[k] + "\n" + v).strip()
    for c in cases:
        c["unclear"] = is_unclear(c)
    return {"cases": cases, "header_row": h + 1, "missing": missing}


def signature(cases: list) -> str:
    keep = [{k: c.get(k, "") for k in ("id", "title", "precondition", "step", "expected", "role", "note")} for c in cases]
    return hashlib.sha1(json.dumps(keep, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def service():
    """(dịch vụ Sheets, ID Sheet). Lỗi cấu hình -> RuntimeError với lý do ngắn."""
    cfg = pub.load_cfg()
    if not cfg.get("sheet"):
        raise RuntimeError("thiếu QA_SHEET_URL trong .env")
    from googleapiclient.discovery import build
    cred = google_auth.load_credentials(*cfg["oauth"])
    return build("sheets", "v4", credentials=cred, cache_discovery=False), cfg["sheet"]


def list_tabs(svc=None) -> list:
    """Tên mọi tab của Google Sheet (chỉ đọc, không tốn token)."""
    sh, sid = svc or service()
    meta = sh.spreadsheets().get(spreadsheetId=sid, fields="sheets.properties.title").execute()
    return [t["properties"]["title"] for t in meta.get("sheets", [])]


def read_tab(tab: str, svc=None) -> tuple:
    """(các dòng của tab, tên file Sheet)."""
    sh, sid = svc or service()
    meta = sh.spreadsheets().get(spreadsheetId=sid, fields="properties.title,sheets.properties.title").execute()
    tabs = [t["properties"]["title"] for t in meta.get("sheets", [])]
    if tab not in tabs:
        near = [t for t in tabs if planmod.ticket_of(t) == planmod.ticket_of(tab)]
        raise LookupError(f"không có tab \"{tab}\" trong Sheet" + (f" (có: {', '.join(near)})" if near else ""))
    res = sh.spreadsheets().values().get(spreadsheetId=sid, range=f"'{tab}'!A1:AD2000").execute()
    return res.get("values", []), meta["properties"]["title"]


def ev_dir(ticket: str) -> str:
    return os.path.join(ROOT, "screens", ticket, "evidence")


def sync(tab: str, dry: bool = False, svc=None) -> dict:
    """Trả về {ok, ticket, tab, path, n, changed, kept_manual, note}. Không ném lỗi: lỗi ghi vào note."""
    ticket = planmod.ticket_of(tab)
    out = {"ok": False, "ticket": ticket, "tab": tab, "path": "", "n": 0, "changed": False, "kept_manual": False, "note": "", "new": False}
    try:
        rows, book = read_tab(tab, svc)
    except (RuntimeError, LookupError) as e:
        out["note"] = str(e)[:200]
        return out
    except Exception as e:  # noqa: BLE001
        out["note"] = f"không đọc được Sheet ({type(e).__name__})"
        return out
    p = parse_rows(rows)
    out["n"] = len(p["cases"])
    if not p["cases"]:
        out["note"] = "tab không có dòng header 'Test case ID' hoặc không có ca nào"
        return out
    if p["missing"]:
        out["note"] = "thiếu cột: " + ", ".join(p["missing"])
    sig = signature(p["cases"])
    iws = planmod.iws_of(tab)
    doc = {"ticket": ticket, "tab": tab, "iws": f"IWS-TMS-{iws}" if iws else "", "title": "",
           "source": f"Google Sheet {book}, tab {tab}, đọc lúc {datetime.now():%Y-%m-%d %H:%M} bằng batch/sheet_sync.py. "
                     "Khi tiêu chí chưa rõ, ưu tiên: comment Jira đã chốt của PM > Sheet > mô tả Jira > Figma.",
           "synced_from_sheet": True, "synced_at": datetime.now().isoformat(timespec="seconds"), "signature": sig,
           "header_row": p["header_row"], "cases": p["cases"]}
    d = ev_dir(ticket)
    path = os.path.join(d, "testcases.json")
    old = None
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
    if old is not None and not old.get("synced_from_sheet"):
        out["kept_manual"] = True
        path = os.path.join(d, "testcases.sheet.json")  # không ghi đè file viết tay
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
    elif old is not None:
        doc["title"] = old.get("title", "")
    out["new"] = old is None
    out["changed"] = old is None or old.get("signature") != sig
    out["path"] = os.path.relpath(path, ROOT).replace("\\", "/")
    out["ok"] = True
    if not dry:
        os.makedirs(d, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tab", default="", help="tên tab đúng như trong Sheet")
    ap.add_argument("--plan", action="store_true", help="đọc mọi tab đang bật trong file kế hoạch")
    ap.add_argument("--dry-run", action="store_true", help="không ghi file")
    a = ap.parse_args()
    if a.plan:
        with open(os.path.join(BATCH_DIR, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        rows, err = planmod.read_plan_txt(os.path.join(ROOT, cfg.get("plan", {}).get("file", "batch/KE_HOACH_CHAY.txt")))
        if err:
            print("Lỗi kế hoạch:", err)
            return 1
        tabs = [r["tab"] for r in rows if r["enabled"]]
    elif a.tab:
        tabs = [a.tab]
    else:
        ap.print_help()
        return 1
    try:
        svc = service()
    except RuntimeError as e:
        print("Lỗi:", e)
        return 1
    bad = 0
    for t in tabs:
        r = sync(t, a.dry_run, svc)
        bad += not r["ok"]
        flag = "ĐỔI" if r["changed"] else "không đổi"
        extra = " · giữ file viết tay, bản Sheet lưu riêng" if r["kept_manual"] else ""
        print(f"{'OK ' if r['ok'] else 'LỖI'} {t:<22} {r['n']:>3} ca · {flag}{extra} · {r['path'] or '-'}" + (f" · {r['note']}" if r["note"] else ""))
    if a.dry_run:
        print("(dry-run: không ghi file)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
