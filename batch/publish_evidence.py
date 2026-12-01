"""Sau khi test xong một màn: (nếu bạn đồng ý qua Slack) đưa bằng chứng lên Google Drive và cập nhật link + trạng thái vào Google Sheet test case.

Luồng: batch gửi link báo cáo -> hỏi `y` / `n` trong thread -> `y` thì upload + ghi Sheet -> báo lại trong thread. Không trả lời / `n` thì KHÔNG làm gì.

Cấu hình trong .env (thư mục gốc dự án; KHÔNG in, KHÔNG ghi log, KHÔNG đưa vào báo cáo/Slack):
  QA_SHEET_URL          link Google Sheet test case (hoặc chỉ ID)
  QA_DRIVE_FOLDER_URL   link thư mục Drive đích (hoặc chỉ ID); bằng chứng nằm trong <thư mục>/<ticket>/<lần chạy>/
  Đăng nhập Google: OAuth bằng chính tài khoản người dùng (xem batch/google_auth.py; tổ chức chặn key service account).
  GOOGLE_OAUTH_CLIENT_FILE / GOOGLE_TOKEN_FILE  (không bắt buộc; mặc định %USERPROFILE%/.tms_qa/oauth-client.json và google-token.json)
  Đăng nhập một lần: python batch/google_login.py    ·  kiểm tra chỉ đọc: python batch/google_login.py --check
Ghi Sheet (file TMS_TESTCASE, mỗi ticket 1 tab; header là dòng chứa "Test case ID", thường dòng 6-7; dò tự động):
- Cột Round (mặc định "Round 3", đổi ở config.json -> publish.round_column): ghi PASS/FAIL. Cột chưa có trong tab (bạn chưa thêm) thì BỎ QUA Round.
- Actual Result: chỉ ghi cho ca FAIL/BLOCKED; Evidence = link thư mục lần chạy trên Drive; Executed date dạng YYYY.MM.DD.
- KHÔNG ghi đè ô đã có chữ; không đụng cột/dòng khác (kể cả Round 1/2, Note). Ghi bằng giá trị thô (RAW): không bao giờ thành công thức.

Thử không đụng Google:  python batch/publish_evidence.py --ticket HSERP-1128 --dry-run
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import google_auth  # noqa: E402  (OAuth bằng tài khoản người dùng)

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BATCH_DIR)
ENV_PATH = os.path.join(ROOT, ".env")
STATE_PATH = os.environ.get("TMS_PUBLISH_STATE") or os.path.join(BATCH_DIR, "publish_state.json")
HEADER_SEARCH_ROWS = 15  # dò dòng header trong 15 dòng đầu của tab
ID_COL, RESULT_COL, EVIDENCE_COL, DATE_COL = "Test case ID", "Actual Result", "Evidence", "Executed date"
DEFAULT_ROUND = "Round 3"
SKIP_NAMES = {".keep"}
# Chỉ upload ẢNH và VIDEO lên Drive (không đưa results.json, trace.zip, báo cáo HTML, log... lên)
MEDIA_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".webm", ".mp4", ".mov", ".mkv"}
# Giá trị ghi vào cột Round (chỉ PASS/FAIL; trạng thái khác để trống, xem build_updates). Chỉnh ở config.json -> publish.status_map.
DEFAULT_STATUS_MAP = {"PASS": "PASS", "FAIL": "FAIL"}
RUN_STATES = ("PASS", "FAIL", "BLOCKED")  # ca thực sự đã chạy: có Evidence + Executed date
NOTE_STATES = ("FAIL", "BLOCKED")  # ca có ghi Actual Result


# ---------------------------------------------------------------- cấu hình
def _read_env(path: str = ENV_PATH) -> dict:
    d: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return d


def load_cfg() -> dict:
    e = _read_env()
    g = lambda k: os.environ.get(k) or e.get(k, "")  # noqa: E731
    sheet = parse_id(g("QA_SHEET_URL"), "sheet")
    if not sheet:  # .env không có QA_SHEET_URL: dùng Sheet mặc định của common/tms_config.py (cùng nguồn với các skill chạy tay)
        try:
            sys.path.insert(0, os.path.join(ROOT, "common"))
            import tms_config
            sheet = tms_config.load()["sheet_id"]
        except Exception:  # noqa: BLE001
            pass
    return {"sheet": sheet, "folder": parse_id(g("QA_DRIVE_FOLDER_URL"), "folder"),
            "oauth": google_auth.paths(g)}


def parse_id(value: str, kind: str) -> str:
    """Link hoặc ID -> ID. kind: sheet | folder."""
    v = (value or "").strip()
    pat = r"/spreadsheets/d/([\w-]+)" if kind == "sheet" else r"/folders/([\w-]+)"
    m = re.search(pat, v)
    if m:
        return m.group(1)
    if re.fullmatch(r"[\w-]{20,}", v):
        return v
    m = re.search(r"[?&]id=([\w-]+)", v)
    return m.group(1) if m else ""


def config_problem(cfg: dict) -> str:
    """'' nếu đủ cấu hình; ngược lại nói thiếu gì (không lộ giá trị)."""
    miss = [n for n, k in (("QA_SHEET_URL", "sheet"), ("QA_DRIVE_FOLDER_URL", "folder")) if not cfg.get(k)]
    if miss:
        return "thiếu " + ", ".join(miss) + " trong .env"
    return google_auth.problem(*cfg["oauth"])


# ---------------------------------------------------------------- gom dữ liệu
def collect_files(run_dirs: list) -> list:
    """[(đường dẫn tuyệt đối, đường dẫn tương đối trong thư mục lần chạy, kích thước, tên lần chạy)]"""
    out = []
    for rd in run_dirs:
        for dp, _dn, fn in os.walk(rd):
            for n in sorted(fn):
                if n in SKIP_NAMES:
                    continue
                if os.path.splitext(n)[1].lower() not in MEDIA_EXT:
                    continue
                ap = os.path.join(dp, n)
                out.append((ap, os.path.relpath(ap, rd).replace("\\", "/"), os.path.getsize(ap), os.path.basename(rd)))
    return out


def case_rows(run_dirs: list) -> dict:
    """{mã ca đầy đủ: {"status", "name", "note"}} từ results.json của các lượt chạy (lượt sau ghi đè lượt trước)."""
    out: dict = {}
    for rd in run_dirs:
        for sub in ("data/results.json", "results.json"):
            p = os.path.join(rd, *sub.split("/"))
            if not os.path.isfile(p):
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            for r in (d.get("results") if isinstance(d, dict) else d) or []:
                if isinstance(r, dict) and r.get("tc") and r.get("status"):
                    out[str(r["tc"])] = {"status": str(r["status"]), "name": str(r.get("name") or ""), "note": str(r.get("note") or "")}
            break
    return out


def build_updates(cases: dict, link: str, status_map: Optional[dict] = None, when: Optional[datetime] = None) -> list:
    """Giá trị DỰ ĐỊNH ghi vào Sheet cho từng ca: [{tc, round, result, evidence, date}] (rỗng = không ghi)."""
    sm = {**DEFAULT_STATUS_MAP, **(status_map or {})}
    d = when or datetime.now()
    out = []
    for tc, c in sorted(cases.items()):
        st = c["status"]
        ran = st in RUN_STATES
        detail = " ".join((c.get("note") or c.get("name") or "").split())
        out.append({"tc": tc, "status": st,
                    "round": sm.get(st, "") if st in ("PASS", "FAIL") else "",
                    "result": (f"[QA-AI {d:%Y-%m-%d}] {st}" + (f" — {detail}" if detail else ""))[:300] if st in NOTE_STATES else "",
                    "evidence": link if ran else "",
                    "date": f"{d:%Y.%m.%d}" if ran else ""})
    return out


def col_letter(i: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _norm_cell(v) -> str:
    return " ".join(str(v).split()).lower()


def find_header(rows: list) -> int:
    """Chỉ số (0-based) của dòng chứa 'Test case ID'; -1 nếu không thấy."""
    for i, r in enumerate(rows[:HEADER_SEARCH_ROWS]):
        if any(_norm_cell(c) == ID_COL.lower() for c in r):
            return i
    return -1


def plan_sheet_writes(rows: list, updates: list, tab: str, round_col: str = DEFAULT_ROUND) -> dict:
    """rows: toàn bộ ô của tab. Trả về {"writes": [{range, values}], "cases": số ca có ghi, "kept": số ô đã có chữ nên giữ nguyên,
    "missing": [mã ca không có trong Sheet], "no_round": True nếu tab chưa có cột Round, "error": str}."""
    out = {"writes": [], "cases": 0, "kept": 0, "missing": [], "no_round": False, "error": ""}
    h = find_header(rows)
    if h < 0:
        out["error"] = f"tab '{tab}' không có dòng header chứa '{ID_COL}' (trong {HEADER_SEARCH_ROWS} dòng đầu)"
        return out
    head = [_norm_cell(c) for c in rows[h]]
    need = [ID_COL, RESULT_COL, EVIDENCE_COL, DATE_COL]
    miss = [n for n in need if n.lower() not in head]
    if miss:
        out["error"] = f"tab '{tab}' thiếu cột: {', '.join(miss)}"
        return out
    idx = {n: head.index(n.lower()) for n in need}
    ri = head.index(round_col.lower()) if round_col and round_col.lower() in head else -1
    out["no_round"] = ri < 0
    by_tc: dict = {}
    for n, r in enumerate(rows[h + 1:], start=h + 2):
        if len(r) > idx[ID_COL] and str(r[idx[ID_COL]]).strip():
            by_tc.setdefault(str(r[idx[ID_COL]]).strip(), (n, r))

    def cell(r, c):
        return str(r[c]).strip() if len(r) > c else ""

    for u in updates:
        hit = by_tc.get(u["tc"])
        if not hit:
            out["missing"].append(u["tc"])
            continue
        n, r = hit
        wrote = False
        for col, val in ((ri, u["round"]), (idx[RESULT_COL], u["result"]), (idx[EVIDENCE_COL], u["evidence"]), (idx[DATE_COL], u["date"])):
            if col < 0 or not val:
                continue
            if cell(r, col):
                out["kept"] += 1  # đã có chữ: KHÔNG ghi đè
                continue
            out["writes"].append({"range": f"'{tab}'!{col_letter(col)}{n}", "values": [[val]]})
            wrote = True
        out["cases"] += wrote
    return out


# ---------------------------------------------------------------- Google (chỉ gọi khi bạn đã đồng ý)
class Google:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        from googleapiclient.discovery import build
        cred = google_auth.load_credentials(*cfg["oauth"])
        self.drive = build("drive", "v3", credentials=cred, cache_discovery=False)
        self.sheets = build("sheets", "v4", credentials=cred, cache_discovery=False)

    def _folder(self, name: str, parent: str) -> str:
        safe = name.replace("\\", "\\\\").replace("'", "\\'")
        q = f"name='{safe}' and '{parent}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
        r = self.drive.files().list(q=q, fields="files(id)", supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        if r.get("files"):
            return r["files"][0]["id"]
        return self.drive.files().create(body={"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]},
                                         fields="id", supportsAllDrives=True).execute()["id"]

    def _has(self, name: str, parent: str) -> Optional[dict]:
        safe = name.replace("\\", "\\\\").replace("'", "\\'")
        q = f"name='{safe}' and '{parent}' in parents and trashed=false"
        r = self.drive.files().list(q=q, fields="files(id,webViewLink)", supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        return r["files"][0] if r.get("files") else None

    def upload(self, ticket: str, files: list, progress=None) -> dict:
        """Upload giữ nguyên cấu trúc thư mục: <thư mục đích>/<ticket>/<lần chạy>/<screenshots|video|data|trace|report>/... File đã có (cùng tên) thì bỏ qua."""
        from googleapiclient.http import MediaFileUpload
        tid = self._folder(ticket, self.cfg["folder"])
        cache: dict = {}
        sent = skipped = 0
        run_links: dict = {}
        report_link = ""
        for n_done, (ap, rel, _size, run) in enumerate(files):
            if progress:
                progress(n_done, len(files), sent, skipped, rel)
            if (run, "") not in cache:
                cache[(run, "")] = self._folder(run, tid)
                run_links[run] = self.drive.files().get(fileId=cache[(run, "")], fields="webViewLink", supportsAllDrives=True).execute()["webViewLink"]
            parent = cache[(run, "")]
            parts = rel.split("/")
            for i in range(len(parts) - 1):
                k = (run, "/".join(parts[: i + 1]))
                if k not in cache:
                    cache[k] = self._folder(parts[i], parent)
                parent = cache[k]
            found = self._has(parts[-1], parent)
            if found:
                skipped += 1
                link = found.get("webViewLink", "")
            else:
                media = MediaFileUpload(ap, resumable=True, chunksize=8 * 1024 * 1024)
                f = self.drive.files().create(body={"name": parts[-1], "parents": [parent]}, media_body=media,
                                              fields="id,webViewLink", supportsAllDrives=True).execute()
                sent += 1
                link = f.get("webViewLink", "")
            if rel == "report/report.html":
                report_link = link
        return {"sent": sent, "skipped": skipped, "run_links": run_links, "report_link": report_link}

    def write_sheet(self, tab: str, updates: list, round_col: str = DEFAULT_ROUND) -> dict:
        sid = self.cfg["sheet"]
        res = self.sheets.spreadsheets().values().get(spreadsheetId=sid, range=f"'{tab}'!A1:AD2000").execute()
        plan = plan_sheet_writes(res.get("values", []), updates, tab, round_col)
        if plan["error"]:
            return {**plan, "updated": 0}
        if plan["writes"]:
            self.sheets.spreadsheets().values().batchUpdate(
                spreadsheetId=sid, body={"valueInputOption": "RAW", "data": plan["writes"]}).execute()
        return {**plan, "updated": plan["cases"]}


# ---------------------------------------------------------------- tin Slack
def fmt_mb(n: int) -> str:
    return f"{n / 1048576:.0f} MB"


def build_offer_message(ticket: str, tab: str, n_files: int, size: int, n_cases: int, report_link: str = "") -> str:
    lines = [f"📤 *{ticket}* xong — đưa bằng chứng lên Drive và cập nhật Sheet?",
             f"• Bằng chứng: {n_files} file ảnh/video · {fmt_mb(size)} (chỉ ảnh và video; không đưa trace, báo cáo, dữ liệu lên)",
             f"• Sheet: tab \"{tab or '?'}\" · tối đa {n_cases} ca (Round · Actual Result · Evidence · Executed date; không ghi đè ô đã có chữ)",
             "• ⚠️ Ảnh/video có thể chứa dữ liệu thật; quyền xem theo thư mục Drive đích",
             "",
             "↩️ Trả lời trong thread: `y` · `n`",
             "_không trả lời: không làm gì_"]
    return "\n".join(lines)


def build_ack_message(kind: str, **kw) -> str:
    if kind == "yes_start":
        return "⏳ Đang upload và cập nhật Sheet…"
    if kind == "done":
        s = f"✅ {kw['ticket']} · Drive: <{kw['folder_link']}|Thư mục bằng chứng> ({kw['sent']} file mới, {kw['skipped']} đã có) · Sheet: ghi {kw['updated']} ca"
        if kw.get("kept"):
            s += f", giữ nguyên {kw['kept']} ô đã có chữ"
        if kw.get("no_round"):
            s += f"\nℹ️ Tab chưa có cột {kw.get('round_col') or DEFAULT_ROUND} nên chưa ghi PASS/FAIL (chỉ Evidence/Executed date/Actual Result)"
        if kw.get("report_link"):
            s += f" · <{kw['report_link']}|Báo cáo trên Drive>"
        if kw.get("missing"):
            s += f"\n⚠️ Không thấy trong Sheet: {', '.join(kw['missing'][:10])}" + (" …" if len(kw["missing"]) > 10 else "")
        return s
    if kind == "no":
        return f"⏭️ {kw['ticket']} · không đưa lên Drive"
    if kind == "error":
        return f"⚠️ {kw['ticket']} · chưa đưa lên được: {kw['why']}"
    raise ValueError(kind)


def parse_yes_no(text: str) -> Optional[str]:
    """Chỉ so khớp CẢ TIN sau khi trim + chữ thường: 'y' -> yes, 'n' -> no; còn lại -> None (bỏ qua, không phải lệnh)."""
    t = (text or "").strip().lower()
    return "yes" if t == "y" else "no" if t == "n" else None


# ---------------------------------------------------------------- trạng thái các lời đề nghị
class PublishStore:
    def __init__(self, path: str = STATE_PATH):
        self.path = path
        self.data = {"offers": {}}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            pass

    def save(self):
        import safe_io
        safe_io.save_json(self.path, self.data)

    @staticmethod
    def signature(ticket: str, cases: dict) -> str:
        return hashlib.sha1((ticket + json.dumps(cases, sort_keys=True)).encode("utf-8")).hexdigest()[:12]

    def find(self, sig: str) -> Optional[dict]:
        return self.data["offers"].get(sig)

    def create(self, sig: str, ticket: str, tab: str, run_dirs: list, channel: str = "", ts: str = "", status: str = "pending", **extra) -> dict:
        """Tạo + lưu MỘT lần với đủ channel/ts/status (tránh offer "mồ côi" thiếu ts nếu tiến trình sập giữa hai lần lưu)."""
        o = {"sig": sig, "ticket": ticket, "tab": tab, "run_dirs": run_dirs, "channel": channel, "ts": ts, "status": status,
             "seen": [], "created": datetime.now().isoformat(timespec="seconds")}
        o.update(extra)
        self.data["offers"][sig] = o
        self.save()
        return o

    def pending(self) -> list:
        return [o for o in self.data["offers"].values() if o["status"] == "pending"]

    def answered(self) -> list:
        return [o for o in self.data["offers"].values() if o["status"] in ("yes", "no")]

    def apply_reply(self, o: dict, user: str, allowed: str, text: str, msg_id: str = "") -> Optional[str]:
        """Chỉ nhận từ đúng người dùng, chỉ khi còn 'pending'. Người lạ / nội dung khác y|n -> None, không đổi gì."""
        if not allowed or user != allowed or o["status"] != "pending":
            return None
        if msg_id and msg_id in o["seen"]:
            return None
        if msg_id:
            o["seen"].append(msg_id)
        ans = parse_yes_no(text)
        if ans:
            o["status"] = ans
        self.save()
        return ans


def collect_answers(store: PublishStore, slack, allowed: str) -> list:
    got = []
    for o in store.pending():
        if not o.get("ts") or not o.get("channel"):
            continue
        r = slack._call("conversations.replies", {"channel": o["channel"], "ts": o["ts"], "limit": 100}, post=False)
        for m in (r.get("messages") or [])[1:]:
            a = store.apply_reply(o, m.get("user", ""), allowed, m.get("text", ""), msg_id="m:" + m.get("ts", ""))
            if a:
                got.append((o, a))
                break
    return got


# ---------------------------------------------------------------- dry-run
def _dry_run(ticket: str) -> int:
    runs_root = os.path.join(ROOT, "screens", ticket, "evidence", "runs")
    dirs = sorted(d for d in os.listdir(runs_root) if d.endswith("_auto")) if os.path.isdir(runs_root) else []
    if not dirs:
        print("Không có lần chạy *_auto nào của", ticket)
        return 1
    rd = os.path.join(runs_root, dirs[-1])
    files = collect_files([rd])
    cases = case_rows([rd])
    cfg = load_cfg()
    print(f"Cấu hình Google: {config_problem(cfg) or 'đủ'} (không gọi Google khi dry-run)")
    print(f"Lần chạy: {os.path.basename(rd)} · {len(files)} file · {fmt_mb(sum(f[2] for f in files))}")
    by: dict = {}
    for _ap, rel, size, _run in files:
        by[rel.split('/')[0]] = by.get(rel.split('/')[0], 0) + size
    print("  theo thư mục con:", ", ".join(f"{k} {fmt_mb(v)}" for k, v in sorted(by.items())))
    print("\n=== Tin đề nghị (không gửi) ===\n" + build_offer_message(ticket, "HSERP- 1128 (011)", len(files), sum(f[2] for f in files), len(cases)))
    ups = build_updates(cases, "https://drive.google.com/drive/folders/<ID-thư-mục-lần-chạy>")
    print(f"\n=== Sẽ ghi vào Sheet (giá trị dự định, {len(ups)} ca; ô đã có chữ sẽ được giữ nguyên) — 1 ca PASS và 1 ca FAIL ===")
    for u in [x for x in ups if x["status"] == "PASS"][:1] + [x for x in ups if x["status"] == "FAIL"][:1]:
        print(" ", json.dumps(u, ensure_ascii=False))
    print("\n=== Tin xác nhận ===")
    print(build_ack_message("done", ticket=ticket, folder_link="https://drive.google.com/…", sent=len(files), skipped=0, updated=len(ups), kept=3, report_link="https://drive.google.com/…"))
    print(build_ack_message("done", ticket=ticket, folder_link="https://drive.google.com/…", sent=1, skipped=0, updated=5, no_round=True, round_col=DEFAULT_ROUND, report_link=""))
    print(build_ack_message("no", ticket=ticket))
    print(build_ack_message("error", ticket=ticket, why="chưa đăng nhập Google (python batch/google_login.py)"))
    print("\n=== parse y/n ===")
    bad = 0
    for t, w in (("y", "yes"), ("Y", "yes"), (" n ", "no"), ("yes", None), ("ok", None), ("y, up đi", None), ("", None), ("không", None)):
        ok = parse_yes_no(t) == w
        bad += not ok
        print(f"  {'OK ' if ok else 'LỖI'} {t!r:12} -> {parse_yes_no(t)!r}")
    print("\n=== Ghi Sheet: dò header + không ghi đè (dữ liệu giả, giống cấu trúc Sheet 18nQRC…) ===")
    H = ["No", "Category", "Test case ID", "Test Scenario", "Step", "Expected Result", "Role", "Round 1", "Round 2", "Round 3", "Actual Result", "Evidence", "Note", "Executed date", "TYPE"]
    rows = [["Project Name", "x"], ["Jira Ticket", "HSERP- 1128 (011)"], [], [], [], [], H,
            ["1", "c", "TC_FUP_001", "", "", "", "FE", "FAIL", "FAIL", "", "đã có chữ Việt/Hàn", "https://old", "", "2026.11.27", "UI"],
            ["2", "c", "TC_FUP_002", "", "", "", "", "PASS", "", "", "", "", "", "", "UI"],
            ["3", "c", "TC_FUP_003", "", "", "", "", "", "", "", "", "", "", "", "UI"]]
    ups2 = [{"tc": "TC_FUP_001", "status": "FAIL", "round": "FAIL", "result": "r1", "evidence": "E", "date": "2026.11.28"},
            {"tc": "TC_FUP_002", "status": "PASS", "round": "PASS", "result": "", "evidence": "E", "date": "2026.11.28"},
            {"tc": "TC_FUP_003", "status": "BLOCKED", "round": "", "result": "r3", "evidence": "E", "date": "2026.11.28"},
            {"tc": "TC_FUP_999", "status": "PASS", "round": "PASS", "result": "", "evidence": "E", "date": "d"}]
    pl = plan_sheet_writes(rows, ups2, "T")
    got = sorted(w["range"].split("!")[1] for w in pl["writes"])
    want = sorted(["J8", "K8", "J9", "L9", "N9", "K10", "L10", "N10"][0:0] + ["J8", "J9", "L9", "N9", "K10", "L10", "N10"])
    print("  ô sẽ ghi:", got, "| giữ nguyên:", pl["kept"], "| không thấy:", pl["missing"], "| lỗi:", pl["error"] or "-")
    bad += got != want or pl["kept"] != 3 or pl["missing"] != ["TC_FUP_999"] or pl["no_round"]
    pl2 = plan_sheet_writes([r[:9] + r[10:] for r in rows], ups2[:2], "T")
    print("  tab chưa có Round 3 -> no_round =", pl2["no_round"], "| Round không bị ghi:", not any(w["range"].split("!")[1].startswith("J") for w in pl2["writes"]))
    bad += not pl2["no_round"]
    pl3 = plan_sheet_writes([["a"], ["b"]], ups2, "T")
    print("  tab không có header:", pl3["error"])
    bad += not pl3["error"]
    bad += col_letter(0) != "A" or col_letter(25) != "Z" or col_letter(26) != "AA"
    print("\nKết quả tự kiểm:", "TẤT CẢ ĐẠT" if not bad else f"{bad} LỖI")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        t = sys.argv[sys.argv.index("--ticket") + 1] if "--ticket" in sys.argv else "HSERP-1128"
        sys.exit(_dry_run(t))
    print("Dùng: python batch/publish_evidence.py --ticket HSERP-1128 --dry-run   (không gọi Google, không gửi Slack)")
