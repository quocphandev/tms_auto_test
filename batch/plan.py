"""File kế hoạch chạy batch + trạng thái tiến độ.

HIỆN DÙNG: file TXT  batch/KE_HOACH_CHAY.txt  (xem khối "KẾ HOẠCH DẠNG TXT" ở cuối file này: read_plan_txt / write_back_txt).
Phần Excel bên dưới chỉ còn để tham khảo/di chuyển, batch không gọi nữa.

File Excel  batch/KE_HOACH_CHAY.xlsx  — BẠN điền các cột A–F; BATCH tự điền các cột G–K.
Tiến độ thật (nguồn đúng) lưu ở  batch/plan_state.json  vì file Excel có thể đang được bạn mở (Excel khóa file);
batch cố ghi lại vào Excel, không ghi được thì ghi ở lượt sau.

Cột:  A Bật (Có/Không) · B Ticket · C Tab Sheet · D Ca cần chạy (trống = tất cả) · E Ưu tiên (1 = trước)
      F Lặp lại (Không / Mỗi khung giờ) | G Trạng thái · H Ca đã xong · I Lần chạy cuối · J Kết quả · K Ghi chú batch
      L Ghi chú của bạn
Trạng thái: CHƯA CHẠY · ĐANG CHẠY · CHẠY DỞ · XONG · LỖI · THIẾU SCRIPT.
Muốn chạy lại một ticket đã XONG: đổi ô Trạng thái của dòng đó thành CHƯA CHẠY.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
PLAN_SHEET, GUIDE_SHEET, LOG_SHEET = "Kế hoạch", "Hướng dẫn", "Nhật ký"
STATE_PATH = os.environ.get("TMS_PLAN_STATE") or os.path.join(BATCH_DIR, "plan_state.json")  # biến môi trường chỉ dùng khi thử nghiệm
STATUSES = ["CHƯA CHẠY", "ĐANG CHẠY", "CHẠY DỞ", "XONG", "LỖI", "THIẾU SCRIPT"]
HEADERS = [("Bật", 7), ("Ticket", 14), ("Tab Sheet", 22), ("Ca cần chạy", 20), ("Ưu tiên", 9), ("Lặp lại", 17),
           ("Trạng thái", 15), ("Ca đã xong", 12), ("Lần chạy cuối", 18), ("Kết quả", 36), ("Ghi chú batch", 48), ("Ghi chú của bạn", 30), ("Token AI đã dùng", 16), ("Báo cáo", 46)]
IDX = {name: i + 1 for i, (name, _) in enumerate(HEADERS)}
LOG_HEADERS = ["Thời điểm", "Lượt", "Ticket", "Kết quả lượt", "Trạng thái sau lượt", "Token AI (lượt này)", "Token AI (tích lũy)", "Ghi chú"]

DEFAULT_ROWS = [
    # Bật, Ticket, Tab Sheet, Ca, Ưu tiên, Lặp lại, Ghi chú của bạn
    ("Có", "HSERP-1128", "HSERP- 1128 (011)", "", 1, "Mỗi khung giờ", "Script đã dò selector, chạy ổn. Chạy lại mỗi khung giờ để theo dõi hồi quy."),
    ("Không", "HSERP-1120", "HSERP- 1120 (003)", "", 2, "Không", "Script nháp, ca 01 đang báo FAIL chưa kiểm tra. Bật khi đã sửa."),
    ("Không", "HSERP-1132", "HSERP- 1132 (015)", "", 3, "Không", "Script nháp, chưa chạy thật."),
    ("Không", "HSERP-1133", "HSERP- 1133 (016)", "", 4, "Không", "Script nháp, chưa chạy thật."),
    ("Không", "HSERP-1137", "HSERP- 1137 (020)", "", 5, "Không", "Script nháp, selector chưa đối chiếu."),
]

GUIDE = [
    "HƯỚNG DẪN FILE KẾ HOẠCH CHẠY BATCH",
    "",
    "Đến giờ (18:00 và 04:00 mỗi ngày) batch tự mở file này, xem từng dòng và làm:",
    "  • Dòng CHƯA CHẠY  → chạy toàn bộ ca của ticket đó.",
    "  • Dòng CHẠY DỞ    → chạy tiếp, CHỈ các ca còn thiếu (ca đã xong không chạy lại).",
    "  • Dòng XONG       → bỏ qua.",
    "  • Dòng LỖI        → thử lại ở lượt sau (đã hỏi bạn qua Slack nếu không thể đi tiếp).",
    "Hết khung giờ mà chưa xong thì dừng, lượt sau chạy tiếp từ chỗ đang dở.",
    "",
    "BẠN ĐIỀN (cột A–F, tiêu đề màu xanh):",
    "  A Bật          : Có / Không. Không = batch bỏ qua dòng này.",
    "  B Ticket       : vd HSERP-1128 (hoặc chỉ gõ 1128). Phải có script tương ứng trong batch/config.json.",
    "  C Tab Sheet    : tên tab trong Google Sheet testcase, chỉ để bạn đối chiếu (batch không đọc cột này).",
    "  D Ca cần chạy  : để trống = tất cả ca tự động. Hoặc gõ vài ca, cách nhau dấu phẩy: 004,007,011",
    "  E Ưu tiên      : số nhỏ chạy trước (1 = đầu tiên).",
    "  F Lặp lại      : Không = chạy tới khi XONG rồi thôi. Mỗi khung giờ = XONG rồi vẫn tự chạy lại ở khung giờ kế tiếp (theo dõi hồi quy).",
    "",
    "BATCH TỰ ĐIỀN (cột G–K, tiêu đề màu xám) — đừng sửa tay, trừ khi muốn chạy lại:",
    "  G Trạng thái · H Ca đã xong · I Lần chạy cuối · J Kết quả · K Ghi chú batch",
    "",
    "CHẠY LẠI MỘT TICKET ĐÃ XONG: đổi ô Trạng thái (cột G) của dòng đó thành CHƯA CHẠY.",
    "THÊM TICKET MỚI: thêm 1 dòng; nếu chưa có script thì Trạng thái sẽ là THIẾU SCRIPT (xem docs/QUY_TRINH_BATCH.md mục 6).",
    "",
    "LƯU Ý:",
    "  • Batch chỉ ĐỌC dữ liệu trên hệ thống test, không tạo/sửa gì.",
    "  • Nếu bạn đang MỞ file này đúng lúc batch chạy, Excel khóa file nên batch chưa ghi lại được; tiến độ vẫn được lưu an toàn ở plan_state.json",
    "    và sẽ ghi lại vào file này ở lần sau. Nên đóng file khi không dùng.",
    "  • Sau khi chạy xong MỖI MÀN (ticket), batch gửi Slack kết quả màn đó kèm số token AI đã tiêu tốn để chạy màn đó (batch chạy Playwright nên hiện là 0).",
]


# ---------------------------------------------------------------- trạng thái (JSON)
def load_state(path: str = STATE_PATH) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict, path: str = STATE_PATH):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def new_state() -> dict:
    return {"status": "CHƯA CHẠY", "cases": {}, "runs": [], "last_run": "", "run_started": 0, "window": "", "written": "", "note": ""}


# ---------------------------------------------------------------- tạo file mẫu
def build_template(path: str, rows=None):
    rows = rows or DEFAULT_ROWS
    wb = Workbook()
    ws = wb.active
    ws.title = PLAN_SHEET
    blue, grey = PatternFill("solid", fgColor="1F4E79"), PatternFill("solid", fgColor="595959")
    for i, (name, width) in enumerate(HEADERS, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = blue if i <= 6 else grey
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "C2"
    for r, (on, ticket, tab, cases, prio, rep, note) in enumerate(rows, start=2):
        ws.cell(row=r, column=IDX["Bật"], value=on)
        ws.cell(row=r, column=IDX["Ticket"], value=ticket)
        ws.cell(row=r, column=IDX["Tab Sheet"], value=tab)
        ws.cell(row=r, column=IDX["Ca cần chạy"], value=cases or None)
        ws.cell(row=r, column=IDX["Ưu tiên"], value=prio)
        ws.cell(row=r, column=IDX["Lặp lại"], value=rep)
        ws.cell(row=r, column=IDX["Trạng thái"], value="CHƯA CHẠY")
        ws.cell(row=r, column=IDX["Ghi chú của bạn"], value=note)
    for r in range(2, 202):
        for col in (IDX["Ghi chú batch"], IDX["Ghi chú của bạn"], IDX["Kết quả"]):
            ws.cell(row=r, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    dv1 = DataValidation(type="list", formula1='"Có,Không"', allow_blank=True)
    dv2 = DataValidation(type="list", formula1='"Không,Mỗi khung giờ"', allow_blank=True)
    dv3 = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
    for dv, col in ((dv1, "A"), (dv2, "F"), (dv3, "G")):
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}200")
    for status, color in (("XONG", "C6EFCE"), ("CHẠY DỞ", "FFEB9C"), ("LỖI", "FFC7CE"), ("ĐANG CHẠY", "BDD7EE"), ("THIẾU SCRIPT", "E7E6E6")):
        ws.conditional_formatting.add("G2:G200", CellIsRule(operator="equal", formula=[f'"{status}"'], fill=PatternFill("solid", bgColor=color, fgColor=color)))
    g = wb.create_sheet(GUIDE_SHEET)
    g.column_dimensions["A"].width = 130
    for i, line in enumerate(GUIDE, start=1):
        c = g.cell(row=i, column=1, value=line)
        if i == 1:
            c.font = Font(bold=True, size=14)
    lg = wb.create_sheet(LOG_SHEET)
    for i, h in enumerate(LOG_HEADERS, start=1):
        c = lg.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = grey
        lg.column_dimensions[get_column_letter(i)].width = [19, 12, 14, 36, 18, 24, 14, 60][i - 1]
    lg.freeze_panes = "A2"
    _atomic_save(wb, path)


def _atomic_save(wb, path: str):
    fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=os.path.dirname(path))
    os.close(fd)
    try:
        wb.save(tmp)
        os.replace(tmp, path)  # file đang mở trong Excel -> PermissionError
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- đọc kế hoạch
def _ticket(v) -> str:
    s = str(v or "").strip()
    m = re.search(r"(\d{3,5})", s)
    return f"HSERP-{m.group(1)}" if m else s.upper().replace(" ", "")


def _cases(v) -> list:
    out = []
    for tok in re.split(r"[,;\s]+", str(v or "").strip()):
        tok = tok.strip()
        if tok:
            out.append(re.split(r"[_-]", tok)[-1] if re.search(r"[_-]", tok) and tok.upper().startswith(("TC", "HSERP")) else tok)
    return out


def read_plan(path: str):
    """Trả về (danh sách dòng, lỗi). Đọc qua bản sao tạm để chịu được lúc file đang mở trong Excel."""
    if not os.path.exists(path):
        return [], f"chưa có file kế hoạch: {path}"
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(suffix=".xlsx")
        os.close(fd)
        shutil.copyfile(path, tmp)
        wb = load_workbook(tmp, data_only=True)
        ws = wb[PLAN_SHEET] if PLAN_SHEET in wb.sheetnames else wb.active
        head = {str(c.value).strip(): c.column for c in ws[1] if c.value}
        if "Ticket" not in head:
            return [], "file kế hoạch thiếu cột 'Ticket' ở dòng 1"
        rows = []
        for r in range(2, ws.max_row + 1):
            def cell(name):
                return ws.cell(row=r, column=head[name]).value if name in head else None
            ticket = _ticket(cell("Ticket"))
            if not ticket:
                continue
            try:
                prio = int(cell("Ưu tiên"))
            except (TypeError, ValueError):
                prio = 999
            rows.append({"row": r, "enabled": str(cell("Bật") or "").strip().lower() in ("có", "co", "yes", "y", "x", "true", "1", "✓"),
                         "ticket": ticket, "tab": str(cell("Tab Sheet") or "").strip(), "cases": _cases(cell("Ca cần chạy")) or None,
                         "priority": prio, "repeat": "window" if "khung" in str(cell("Lặp lại") or "").lower() else "none",
                         "status_cell": str(cell("Trạng thái") or "").strip().upper()})
        return rows, None
    except Exception as e:  # noqa: BLE001
        return [], f"không đọc được file kế hoạch ({type(e).__name__}: {str(e)[:100]})"
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------- ghi lại vào Excel (cố gắng, không bắt buộc)
def write_back(path: str, updates: dict, log_rows: list | None = None) -> tuple[bool, str]:
    """updates: {số_dòng: {tên_cột: giá_trị}}. Trả về (ok, lý do nếu không ghi được)."""
    if not updates and not log_rows:
        return True, ""
    try:
        wb = load_workbook(path)
        ws = wb[PLAN_SHEET] if PLAN_SHEET in wb.sheetnames else wb.active
        for name in {n for cols in updates.values() for n in cols}:  # cột mới (vd Token AI) chưa có tiêu đề trong file cũ -> thêm
            if name in IDX and ws.cell(row=1, column=IDX[name]).value in (None, ""):
                hc = ws.cell(row=1, column=IDX[name], value=name)
                hc.font, hc.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="595959")
                hc.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                ws.column_dimensions[get_column_letter(IDX[name])].width = dict(HEADERS).get(name, 14)
        for row, cols in updates.items():
            for name, val in cols.items():
                if name in IDX:
                    ws.cell(row=row, column=IDX[name], value=val)
        if log_rows:
            lg = wb[LOG_SHEET] if LOG_SHEET in wb.sheetnames else wb.create_sheet(LOG_SHEET)
            lg.cell(row=1, column=6, value=LOG_HEADERS[5])
            lg.cell(row=1, column=7, value=LOG_HEADERS[6])
            for lr in log_rows:
                lg.append(lr)
        _atomic_save(wb, path)
        return True, ""
    except PermissionError:
        return False, "file đang được mở (Excel khóa) — sẽ ghi lại ở lần sau"
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {str(e)[:80]}"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ====================================================================================================
# KẾ HOẠCH DẠNG TXT (thay cho file Excel). File: batch/KE_HOACH_CHAY.txt
#   Mỗi dòng = tên tab Sheet, theo thứ tự chạy. Dòng bắt đầu bằng # là chú thích (tắt một màn = thêm # đầu dòng).
#   ! HSERP- 1128 (011)            -> chạy lại từ đầu MỘT lần (batch nhớ đã xử lý, không reset lặp lại)
#   HSERP- 1137 (020) | ca=001,006 | lặp   -> tùy chọn: chỉ vài ca; lặp lại mỗi khung giờ
#   Nhiều tab trên một dòng, cách nhau dấu phẩy, cũng được.
#   Batch ghi trạng thái ở cuối dòng:  # [batch] XONG 25/25 · ...   (phần khác bạn gõ được giữ nguyên)
# Trạng thái thật (nguồn đúng) vẫn lưu ở plan_state.json.
# ====================================================================================================
TXT_MARK = "# [batch]"
TAB_NUM_RE = re.compile(r"HSERP\s*-\s*(\d+)", re.I)
IWS_RE = re.compile(r"\((\d+)\)")

TXT_TEMPLATE = """# KẾ HOẠCH CHẠY BATCH — mỗi dòng là TÊN TAB trong Google Sheet testcase, theo thứ tự chạy.
# Dòng bắt đầu bằng # là chú thích. Muốn tắt một màn: thêm # vào đầu dòng.
# Batch tự làm: màn XONG -> bỏ qua · chưa chạy -> chạy · chạy dở -> chạy tiếp các ca còn thiếu.
# Muốn chạy lại một màn đã xong: gõ ! đầu dòng, vd  ! HSERP- 1128 (011)  (chạy lại một lần).
# Tùy chọn sau dấu |:   HSERP- 1137 (020) | ca=001,006 | lặp      (ca=chỉ vài ca; lặp=chạy lại mỗi khung giờ)
# Cuối mỗi dòng batch tự ghi trạng thái dạng  # [batch] XONG 25/25 · ...  (đừng sửa phần này).
# Cần có script screens/HSERP-NNNN/test_hserpNNNN.py cho màn đó, nếu chưa có sẽ báo THIẾU SCRIPT.

HSERP- 1128 (011)
# HSERP- 1120 (003)
# HSERP- 1132 (015)
# HSERP- 1133 (016)
# HSERP- 1137 (020)
"""


def ticket_of(tab: str) -> str:
    """'HSERP- 1128 (011)' -> 'HSERP-1128'; tab không có số ticket (GNB, SNB) -> chính tên tab."""
    m = TAB_NUM_RE.search(tab)
    return f"HSERP-{m.group(1)}" if m else tab.strip()


def iws_of(tab: str) -> str:
    m = IWS_RE.search(tab)
    return m.group(1) if m else ""


def _split_line(line: str):
    """Tách một dòng kế hoạch. Trả về None nếu là dòng trống/chú thích; ngược lại
    {"rerun", "tabs": [...], "opts": "<phần sau dấu |, giữ nguyên>", "comment": "<chú thích của người dùng, không gồm # [batch]>"}"""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    body, _, tail = s.partition("#")
    comment = ""
    if tail:
        tail = "#" + tail
        k = tail.find(TXT_MARK)
        comment = (tail[:k] if k >= 0 else tail).strip()
        if comment == "#":
            comment = ""
    body = body.strip()
    if not body:
        return None
    rerun = body.startswith("!")
    if rerun:
        body = body[1:].strip()
    main, _, opts = body.partition("|")
    tabs = [t.strip() for t in main.split(",") if t.strip()]
    if not tabs:
        return None
    return {"rerun": rerun, "tabs": tabs, "opts": opts.strip(), "comment": comment}


def _account(opts: str) -> str:
    """Tùy chọn `| acc=HOANGNHAT`: tài khoản (tiền tố khoá trong .env) dùng riêng cho màn này; rỗng = dùng `account` trong config.json."""
    for tok in [t.strip() for t in re.split(r"\|", opts) if t.strip()]:
        m = re.fullmatch(r"(?:acc|account|tk)\s*=\s*([A-Za-z0-9_]+)", tok, re.I)
        if m:
            return m.group(1).upper()
    return ""


def _regen(opts: str) -> bool:
    """Tùy chọn `| sinh lại`: cho Claude sinh lại/sửa script của màn này MỘT lần (áp quy tắc mới) dù đã có script."""
    return any(t.strip().lower() in ("sinh lại", "sinh lai", "regen") for t in re.split(r"\|", opts))


def _opts(opts: str) -> tuple:
    cases, repeat = None, "none"
    for tok in [t.strip() for t in re.split(r"\|", opts) if t.strip()]:
        low = tok.lower()
        if low.startswith("ca=") or low.startswith("ca ="):
            cases = _cases(tok.split("=", 1)[1]) or None
        elif low in ("lặp", "lap", "repeat", "lặp lại", "mỗi khung giờ"):
            repeat = "window"
    return cases, repeat


def read_plan_txt(path: str):
    """Trả về (danh sách dòng, lỗi) cùng dạng với read_plan: row, enabled, ticket, tab, cases, priority, repeat, status_cell + rerun, iws."""
    if not os.path.exists(path):
        return [], f"chưa có file kế hoạch: {path}"
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError as e:
        return [], f"không đọc được file kế hoạch ({type(e).__name__})"
    rows, seen = [], set()
    for n, line in enumerate(lines, start=1):
        sp = _split_line(line)
        if not sp:
            continue
        cases, repeat = _opts(sp["opts"])
        for tab in sp["tabs"]:
            if tab.lower() in seen:
                continue  # tab trùng: chỉ giữ lần đầu
            seen.add(tab.lower())
            k = len(rows) + 1
            rows.append({"row": k, "line": n, "enabled": True, "ticket": ticket_of(tab), "tab": tab, "iws": iws_of(tab),
                         "cases": cases, "priority": k, "repeat": repeat, "status_cell": "", "rerun": sp["rerun"],
                         "account": _account(sp["opts"]), "regen": _regen(sp["opts"])})
    return rows, None


def _fmt_line(rerun: bool, tab: str, opts: str, comment: str, ann: str) -> str:
    out = ("! " if rerun else "") + tab + (f" | {opts}" if opts else "")
    parts = [p for p in (comment, f"{TXT_MARK} {ann}" if ann else "") if p]
    return out + ("    " + "  ".join(parts) if parts else "")


def write_back_txt(path: str, annotations: dict) -> tuple:
    """annotations: {tên tab: chuỗi trạng thái}. ĐỌC LẠI file ngay trước khi ghi rồi chỉ vá phần '# [batch] …' của đúng các dòng có tab đó
    (mọi chỉnh sửa khác của người dùng giữa chừng được giữ nguyên). Dòng có nhiều tab được tách thành mỗi tab một dòng. Ghi nguyên tử."""
    if not annotations:
        return True, ""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        nl = "\r\n" if "\r\n" in text else "\n"
        out = []
        for line in text.split("\n" if nl == "\n" else "\r\n"):
            sp = _split_line(line)
            if not sp or not any(t in annotations for t in sp["tabs"]):
                # dòng không liên quan: nếu nó có # [batch] cũ của tab khác thì giữ nguyên
                out.append(line)
                continue
            for t in sp["tabs"]:
                if len(sp["tabs"]) == 1:
                    comment = sp["comment"]
                else:
                    comment = ""
                out.append(_fmt_line(sp["rerun"], t, sp["opts"], comment, annotations.get(t, "")))
        data = nl.join(out)
        if not data.endswith(nl) and text.endswith(("\n", "\r\n")):
            data += nl
        fd, tmp = tempfile.mkstemp(suffix=".txt", dir=os.path.dirname(path))
        os.close(fd)
        with open(tmp, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + data.encode("utf-8"))
        os.replace(tmp, path)
        return True, ""
    except PermissionError:
        return False, "file đang bị khóa — sẽ ghi lại ở lần sau"
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {str(e)[:80]}"


def norm_tab(t: str) -> str:
    return " ".join(str(t).lower().split())


_COMMENTED_TAB_RE = re.compile(r"^!?\s*(HSERP\s*-\s*\d+[^|]*?)\s*(?:\||$)", re.I)


def commented_tabs(path: str) -> set:
    """Tên tab (đã chuẩn hoá) trong các dòng ĐÃ TẮT bằng `#` (vd `# HSERP- 1120 (003)`, `#HSERP- 1133 (016)`): quét Sheet không được thêm lại những tab này.
    Chỉ nhận dòng chú thích BẮT ĐẦU bằng tên tab; câu hướng dẫn có nhắc tên tab ở giữa câu không tính."""
    out: set = set()
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        s = line.strip()
        if not s.startswith("#") or s.startswith(TXT_MARK):
            continue
        body = s.lstrip("#").strip()
        body = re.split(r"\s#", body, maxsplit=1)[0]
        m = _COMMENTED_TAB_RE.match(body)
        if m:
            out.add(norm_tab(m.group(1)))
    return out


def scan_new_tabs(all_tabs: list, plan_rows: list, commented: set, pattern: str = r"HSERP\s*-\s*\d+", exclude=(), max_new: int = 5) -> tuple:
    """Từ danh sách tab của Google Sheet tìm tab MỚI chưa có trong kế hoạch. Trả về (tab_mới_sẽ_thêm, tab_mới_chưa_thêm_vì_vượt_giới_hạn, tab_bỏ_qua_vì_trùng_số_ticket).
    - Chỉ xét tab khớp `pattern` (mặc định tên có `HSERP-<số>`; bỏ qua GNB, SNB, Common, 스토리 색인…).
    - Tab đã có trong kế hoạch (bật) hoặc đã bị tắt bằng `#` thì KHÔNG thêm.
    - Tab trùng số ticket với màn đã có trong kế hoạch (kể cả màn đã tắt) bị bỏ qua: tiến độ lưu theo số ticket nên hai tab cùng số sẽ lẫn nhau."""
    known_tabs = {norm_tab(r["tab"]) for r in plan_rows} | set(commented)
    known_tickets = {r["ticket"] for r in plan_rows} | {ticket_of(t) for t in commented}
    new, dup = [], []
    for tab in all_tabs:
        if not re.search(pattern, tab, re.I) or norm_tab(tab) in known_tabs:
            continue
        if any(e and e.lower() in tab.lower() for e in exclude):
            continue
        tk = ticket_of(tab)
        if tk in known_tickets:
            dup.append(tab)
            continue
        new.append(tab)
        known_tickets.add(tk)
    return new[:max_new], new[max_new:], dup


def append_tabs(path: str, tabs: list, stamp: str) -> tuple:
    """Thêm mỗi tab một dòng vào cuối file kế hoạch, kèm chú thích nguồn. Không sửa gì khác. Trả về (ok, lý do)."""
    if not tabs:
        return True, ""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        nl = "\r\n" if b"\r\n" in raw else "\n"
        add = ("" if (not raw or raw.endswith(b"\n")) else nl) + "".join(f"{t}    # [batch] MỚI từ Sheet {stamp}{nl}" for t in tabs)
        with open(path, "ab") as f:
            f.write(add.encode("utf-8"))
        return True, ""
    except OSError as e:
        return False, f"{type(e).__name__}"


def build_template_txt(path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(TXT_TEMPLATE)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    target = os.path.join(BATCH_DIR, "KE_HOACH_CHAY.xlsx")
    if "--init" in sys.argv and not os.path.exists(target):
        build_template(target)
        print("Đã tạo", target)
    rows, err = read_plan(target)
    print("lỗi:", err)
    for r in rows:
        print(r)
