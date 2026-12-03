"""Đưa bằng chứng THEO TỪNG CA lên Google Drive và cập nhật Google Sheet test case (skill /tms-publish; chạy tay, có xác nhận).

Khác `publish_evidence.py` (batch, theo lần chạy):
- Drive:  <QA_DRIVE_FOLDER_URL>/<Tên màn hình>/<Test case ID>/<ảnh|video>   (tên màn = `title` trong screens/<ticket>/evidence/testcases.json)
- Sheet:  Role · Round N (cột Round TRỐNG KẾ TIẾP) · Actual Result · Evidence (link từng ảnh/video) · Note · Executed date · TYPE
- Không ghi đè ô đã có chữ, TRỪ khi Round sau có kết quả KHÁC Round trước (khi đó ghi đè Actual Result/Evidence/Note/Executed date). Ghi RAW (không thành công thức).
- Executed date = ngày CHẠY (run_at trong results.json), không phải ngày bấm publish.
- Cột Role/Note/TYPE/Round chưa có trong tab thì bỏ qua cột đó (Actual Result · Evidence · Executed date là bắt buộc).

Ba chế độ (không bao giờ upload/ghi nếu thiếu --apply):
  python batch/publish_sheet.py --ticket HSERP-1128 --offline     không gọi Google: chỉ liệt kê file sẽ upload + giá trị dự định
  python batch/publish_sheet.py --ticket HSERP-1128               xem trước: ĐỌC Sheet (chỉ đọc) để biết Round nào, ô nào giữ nguyên
  python batch/publish_sheet.py --ticket HSERP-1128 --apply       upload Drive + ghi Sheet (chỉ chạy sau khi bạn đã xem bản xem trước và đồng ý)
Tuỳ chọn: --run <thư mục lần chạy>[,<...>]  (mặc định: lần chạy mới nhất có bằng chứng theo ca)  --cases 001,005  --round 2
Cần Google: python batch/google_login.py (một lần) và  pip install google-api-python-client google-auth-oauthlib
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_evidence as pub  # noqa: E402

ROOT = pub.ROOT
SCREENS = os.path.join(ROOT, "screens")
OPTIONAL = {"role": "Role", "note": "Note", "type": "TYPE"}
RUN_STATES = pub.RUN_STATES  # PASS/FAIL/BLOCKED: ca thật sự đã chạy
ROUND_RE = re.compile(r"^round\s*(\d+)$", re.I)


# ---------------------------------------------------------------- gom dữ liệu từ lần chạy
def safe_folder(name: str) -> str:
    s = re.sub(r"[\\/:*?\"<>|]+", " ", name or "").strip()
    return re.sub(r"\s+", " ", s)[:120] or "man-hinh"


def load_testcases(ticket: str) -> dict:
    p = os.path.join(SCREENS, ticket, "evidence", "testcases.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def list_runs(ticket: str) -> list:
    rr = os.path.join(SCREENS, ticket, "evidence", "runs")
    return sorted(os.path.join(rr, d) for d in os.listdir(rr)
                  if os.path.isdir(os.path.join(rr, d)) and os.path.isfile(os.path.join(rr, d, "data", "results.json"))) if os.path.isdir(rr) else []


def has_case_evidence(run_dir: str) -> bool:
    """Có bằng chứng theo ca: video/<TC>.webm (ca động) HOẶC ảnh screenshots/<TC>/*.png (ca tĩnh — nay không còn video)."""
    vd = os.path.join(run_dir, "video")
    if os.path.isdir(vd) and any(re.match(r"^[\w\-]+\.webm$", f) and f != "full_run.webm" for f in os.listdir(vd)):
        return True
    sd = os.path.join(run_dir, "screenshots")
    return os.path.isdir(sd) and any(os.path.isdir(os.path.join(sd, d)) and any(f.lower().endswith(".png") for f in os.listdir(os.path.join(sd, d)))
                                     for d in os.listdir(sd))


def pick_runs(ticket: str, spec: str = "") -> list:
    runs = list_runs(ticket)
    if spec:
        out = []
        for name in [s.strip() for s in spec.split(",") if s.strip()]:
            hit = [r for r in runs if os.path.basename(r) == name or os.path.basename(r).startswith(name)]
            if not hit:
                raise SystemExit(f"Không thấy lần chạy '{name}' của {ticket} (có: {', '.join(os.path.basename(r) for r in runs[-5:])})")
            out.append(hit[-1])
        return out
    good = [r for r in runs if has_case_evidence(r)]
    return good[-1:] if good else []


def case_files(run_dir: str, tc: str, listed: list, status: str = "") -> list:
    """Bằng chứng của ca — MỘT loại duy nhất (ảnh HOẶC video). Ưu tiên danh sách `evidence` trong results.json (đã lọc sẵn khi chạy per-case);
    thiếu thì quét screenshots/<TC>/ và video/<TC>.webm. Lượt cũ có cả hai: BLOCKED -> ảnh; còn lại -> ảnh khoanh đỏ (LOI_) nếu có,
    không thì video (ca nhiều thao tác) hoặc 2 ảnh cuối."""
    rels = [r for r in (listed or []) if os.path.isfile(os.path.join(run_dir, *r.split("/")))]
    if not rels:
        d = os.path.join(run_dir, "screenshots", tc)
        if os.path.isdir(d):
            rels += [f"screenshots/{tc}/{f}" for f in sorted(os.listdir(d))]
        if os.path.isfile(os.path.join(run_dir, "video", f"{tc}.webm")):
            rels.append(f"video/{tc}.webm")
    rels = [r for r in rels if os.path.splitext(r)[1].lower() in pub.MEDIA_EXT]
    vids = [r for r in rels if r.startswith("video/")]
    imgs = sorted(r for r in rels if not r.startswith("video/"))
    if vids and imgs:  # không bao giờ ghi cả hai
        red = [r for r in imgs if "_LOI_" in r]
        if status == "BLOCKED" or red:
            vids = []
            imgs = red or imgs[-1:]
        else:
            imgs = []
    elif imgs:
        red = [r for r in imgs if "_LOI_" in r]
        imgs = red or imgs[-2:]
    return vids or imgs


def run_date(rd: str, data: dict) -> datetime:
    """Ngày chạy thật: `run_at` trong results.json, không có thì tiền tố YYYY-MM-DD của tên thư mục lần chạy, không có nữa thì hôm nay."""
    for v, fmt in ((str(data.get("run_at") or "")[:10], "%Y-%m-%d"), (os.path.basename(rd)[:10], "%Y-%m-%d")):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            continue
    return datetime.now()


def collect_items(ticket: str, run_dirs: list, only: list | None = None, when: datetime | None = None, exclude: set | None = None) -> list:
    """[{tc, status, run, role, result, note, type, date, files:[rel], run_dir}] — lượt sau ghi đè lượt trước cho cùng ca."""
    tcs = {c["id"]: c for c in load_testcases(ticket).get("cases", []) if c.get("id")}
    out: dict = {}
    for rd in run_dirs:
        try:
            with open(os.path.join(rd, "data", "results.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        d = when or run_date(rd, data)  # Executed date / Note theo NGÀY CHẠY, không theo ngày bấm publish
        me = data.get("me") or {}
        role = (f"{me.get('name')} ({me.get('role')})" if me.get("name") and me.get("role") else (me.get("name") or ""))
        for r in data.get("results", []):
            tc, st = str(r.get("tc") or ""), str(r.get("status") or "")
            if not tc or st not in RUN_STATES:
                continue
            if only and tc.split("_")[-1] not in only and tc not in only:
                continue
            if exclude and (tc.split("_")[-1] in exclude or tc in exclude):  # ca batch đã xếp SKIP: không đưa lên Sheet dù lượt chạy đầu ghi BLOCKED
                out.pop(tc, None)
                continue
            detail = " ".join(str(r.get("reason") or r.get("err") or r.get("note") or r.get("name") or "").split())
            note = f"[QA-AI {d:%Y-%m-%d}] tự động, lượt {os.path.basename(rd)}" + (f", tài khoản {me.get('name')}" if me.get("name") else "")
            if "기준 확인" in str(r.get("note") or ""):
                note += " · 기준 확인 (chưa rõ tiêu chí, xem báo cáo)"
            out[tc] = {"tc": tc, "status": st, "role": role, "type": str((tcs.get(tc) or {}).get("type") or ""),
                       "result": (f"[QA-AI {d:%Y-%m-%d}] {st}" + (f" — {detail}" if detail else ""))[:300] if st in pub.NOTE_STATES else "",
                       "note": note[:250], "date": f"{d:%Y.%m.%d}", "files": case_files(rd, tc, r.get("evidence") or [], st), "run_dir": rd}
    return [out[k] for k in sorted(out)]


# ---------------------------------------------------------------- lập kế hoạch ghi Sheet
def drive_name(run_dir: str, rel: str) -> str:
    """Tên file trên Drive: <tên lần chạy>_<tên file>, để chạy lại cùng ca không bị nhầm với video/ảnh của lần trước."""
    return os.path.basename(os.path.normpath(run_dir)) + "_" + os.path.basename(rel)


def evidence_text(files: list, links: dict, run_dir: str = "", preview: bool = True) -> str:
    """Mỗi file một dòng: '<tên file trên Drive>: <link>'. links = {rel: url}.
    preview=True (xem trước): file chưa có link ghi '(sẽ có sau upload)'.
    preview=False (ghi thật): file KHÔNG có link bị bỏ, không bao giờ ghi placeholder vào Sheet."""
    out = []
    for r in files:
        link = links.get(r)
        if not link and not preview:
            continue
        nm = drive_name(run_dir, r) if run_dir else os.path.basename(r)
        out.append(nm + ": " + (link or "(sẽ có sau upload)"))
    return "\n".join(out)


def evidence_runs(files: list, links: dict, run_dir: str = "") -> list:
    """Đoạn link cho ô Evidence ghi thật: [(vị trí bắt đầu theo UTF-16, độ dài, url)] — mỗi dòng 'tên: url' là một link bấm được riêng.
    Phải khớp đúng văn bản evidence_text(preview=False) (cùng thứ tự, cùng file bị bỏ)."""
    runs, pos = [], 0
    for r in files:
        link = links.get(r)
        if not link:
            continue
        line = (drive_name(run_dir, r) if run_dir else os.path.basename(r)) + ": " + link
        n = len(line.encode("utf-16-le")) // 2
        runs.append((pos, n, link))
        pos += n + 1  # +1 cho ký tự xuống dòng
    return runs


def pick_round_col(head: list, row: list, force: int | None = None) -> tuple:
    """Chọn cột Round để ghi cho 1 dòng. Trả về (chỉ số cột | -1, ghi chú).
    Mặc định: cột Round TRỐNG ĐẦU TIÊN SAU cột Round có chữ cuối cùng (không lấp ô trống nằm trước Round đã có)."""
    rounds = sorted((int(m.group(1)), i) for i, h in enumerate(head) if (m := ROUND_RE.match(h)))
    if not rounds:
        return -1, "tab không có cột Round"

    def filled(i):
        return len(row) > i and str(row[i]).strip() != ""
    if force:
        hit = [i for n, i in rounds if n == force]
        if not hit:
            return -1, f"tab không có cột Round {force}"
        return (hit[0], "") if not filled(hit[0]) else (-1, f"Round {force} đã có chữ, giữ nguyên")
    last = max((k for k, (_n, i) in enumerate(rounds) if filled(i)), default=-1)
    for _n, i in rounds[last + 1:]:
        return i, ""
    return -1, "mọi cột Round đã có chữ (hoặc Round cuối đã dùng) — thêm cột Round mới trên Sheet"


def prev_round(head: list, row: list, before_col: int = 10 ** 6) -> tuple:
    """(số Round, giá trị) của cột Round có chữ, số lớn nhất, đứng TRƯỚC before_col; (0, '') nếu chưa có."""
    best = (0, "")
    for i, h in enumerate(head):
        m = ROUND_RE.match(h)
        if m and i < before_col and len(row) > i and str(row[i]).strip() and int(m.group(1)) > best[0]:
            best = (int(m.group(1)), str(row[i]).strip().upper())
    return best


def plan_case_writes(rows: list, items: list, tab: str, links: dict | None = None, force_round: int | None = None,
                     preview: bool = True) -> dict:
    """rows: ô của tab. Trả về {"writes", "preview", "kept", "overwritten", "missing", "error", "cases"}.
    Quy tắc:
    - Ô trống -> ghi. Ô có chữ -> giữ nguyên, TRỪ khi ca đã có Round trước VÀ kết quả mới KHÁC Round trước (PASS<->FAIL):
      khi đó Actual Result / Evidence / Note / Executed date được GHI ĐÈ bằng kết quả mới (người dùng chốt 2026-11-30).
      Kết quả giống Round trước -> không đụng các cột đó (chỉ ghi ô Round mới).
    - Chạy lại đúng lần vừa ghi (Executed date = hôm nay và Round gần nhất đã bằng kết quả này) -> bỏ qua cả dòng, không ghi Round thừa
      (muốn ép dùng --round).
    links: {rel: url}. preview=False (ghi thật): file không có link bị bỏ khỏi Evidence."""
    links = links or {}
    out: dict = {"writes": [], "preview": [], "kept": 0, "overwritten": 0, "missing": [], "error": "", "cases": 0, "skip_upload": []}
    h = pub.find_header(rows)
    if h < 0:
        out["error"] = f"tab '{tab}' không có dòng header chứa '{pub.ID_COL}' (trong {pub.HEADER_SEARCH_ROWS} dòng đầu)"
        return out
    head = [pub._norm_cell(c) for c in rows[h]]
    need = [pub.ID_COL, pub.RESULT_COL, pub.EVIDENCE_COL, pub.DATE_COL]
    miss = [n for n in need if n.lower() not in head]
    if miss:
        out["error"] = f"tab '{tab}' thiếu cột: {', '.join(miss)}"
        return out
    idx = {n: head.index(n.lower()) for n in need}
    opt = {k: head.index(v.lower()) for k, v in OPTIONAL.items() if v.lower() in head}
    by_tc: dict = {}
    for n, r in enumerate(rows[h + 1:], start=h + 2):
        if len(r) > idx[pub.ID_COL] and str(r[idx[pub.ID_COL]]).strip():
            by_tc.setdefault(str(r[idx[pub.ID_COL]]).strip(), (n, r))

    def cell(r, c):
        return str(r[c]).strip() if 0 <= c < len(r) else ""

    for it in items:
        hit = by_tc.get(it["tc"])
        if not hit:
            out["missing"].append(it["tc"])
            continue
        n, r = hit
        st = it["status"]
        ri, rwhy = pick_round_col(head, r, force_round)
        pn, pval = prev_round(head, r, ri if ri >= 0 else 10 ** 6)
        if not force_round and pn and st in ("PASS", "FAIL") and pval == st and cell(r, idx[pub.DATE_COL]) == it["date"]:
            out["preview"].append({"tc": it["tc"], "row": n, "cells": [
                {"col": "(cả dòng)", "value": "", "action": "bỏ qua", "why": f"đã ghi hôm nay ({it['date']}, Round {pn} = {pval}); dùng --round để ép"}]})
            continue
        changed = bool(pn) and st in ("PASS", "FAIL") and pval in ("PASS", "FAIL") and pval != st
        # kết quả GIỐNG Round trước (PASS→PASS, FAIL→FAIL) và Evidence đã có -> không upload lại, chỉ ghi ô Round mới
        if pn and st in ("PASS", "FAIL") and pval == st and cell(r, idx[pub.EVIDENCE_COL]):
            out["skip_upload"].append(it["tc"])
        result = it["result"]
        if changed and not result:  # PASS sau FAIL: Actual Result cũ không còn đúng
            result = f"[QA-AI {it['date']}] {st} (trước đó Round {pn} = {pval})"
        cells = []
        if st in ("PASS", "FAIL"):
            cells.append((head[ri].title() if ri >= 0 else "Round ?", ri, st, rwhy, False))
        cells += [("Role", opt.get("role", -1), it["role"], "" if "role" in opt else "tab không có cột Role", False),
                  ("Actual Result", idx[pub.RESULT_COL], result, "", changed),
                  ("Evidence", idx[pub.EVIDENCE_COL], evidence_text(it["files"], links, it["run_dir"], preview), "", changed),
                  ("Note", opt.get("note", -1), it["note"], "" if "note" in opt else "tab không có cột Note", changed),
                  ("Executed date", idx[pub.DATE_COL], it["date"], "", changed),
                  ("TYPE", opt.get("type", -1), it["type"], "" if "type" in opt else "tab không có cột TYPE", False)]
        row_prev, wrote = [], False
        for name, col, val, why, may_overwrite in cells:
            if not val:
                continue
            if col < 0:
                row_prev.append({"col": name, "value": val, "action": "bỏ qua", "why": why or "không có cột"})
                continue
            old = cell(r, col)
            if old and old == val:
                row_prev.append({"col": name, "value": val, "action": "giữ nguyên", "why": "giống giá trị đã có"})
                continue
            if old and not may_overwrite:
                out["kept"] += 1
                same = f"; kết quả giống Round {pn} ({pval}) nên không đổi" if pn and st == pval else ""
                row_prev.append({"col": name, "value": val, "action": "giữ nguyên", "why": "ô đã có chữ" + same})
                continue
            w = {"range": f"'{tab}'!{pub.col_letter(col)}{n}", "values": [[val]]}
            if name == "Evidence" and not preview:
                runs = evidence_runs(it["files"], links, it["run_dir"])
                if runs:
                    w.update(runs=runs, row=n - 1, col=col)  # ghi bằng updateCells để mỗi dòng là link thật
            out["writes"].append(w)
            wrote = True
            if old:
                out["overwritten"] += 1
                row_prev.append({"col": name, "value": val, "action": "GHI ĐÈ",
                                 "why": f"Round {pn} = {pval}, lần này {st}: kết quả khác (cũ: {old[:40].replace(chr(10), ' ')})"})
            else:
                row_prev.append({"col": name, "value": val, "action": "ghi", "why": ""})
        out["cases"] += wrote
        out["preview"].append({"tc": it["tc"], "row": n, "cells": row_prev})
    return out


# ---------------------------------------------------------------- Google
class CaseGoogle(pub.Google):
    def upload_cases(self, screen: str, items: list, progress=None) -> dict:
        """<thư mục đích>/<Tên màn>/<TC>/<file>. File đã có (cùng tên) thì không upload lại. Trả về {rel_của_lần_chạy: link} theo từng file."""
        from googleapiclient.http import MediaFileUpload
        sid = self._folder(safe_folder(screen), self.cfg["folder"])
        folder_link = self.drive.files().get(fileId=sid, fields="webViewLink", supportsAllDrives=True).execute().get("webViewLink", "")
        links: dict = {}
        sent = skipped = 0
        total = sum(len(i["files"]) for i in items)
        done = 0
        for it in items:
            cf = self._folder(it["tc"], sid)
            for rel in it["files"]:
                if progress:
                    progress(done, total, rel)
                done += 1
                name = drive_name(it["run_dir"], rel)
                found = self._has(name, cf)
                if found:
                    skipped += 1
                    links[rel] = found.get("webViewLink", "")
                    continue
                media = MediaFileUpload(os.path.join(it["run_dir"], *rel.split("/")), resumable=True, chunksize=8 * 1024 * 1024)
                f = self.drive.files().create(body={"name": name, "parents": [cf]}, media_body=media,
                                              fields="id,webViewLink", supportsAllDrives=True).execute()
                sent += 1
                links[rel] = f.get("webViewLink", "")
        return {"links": links, "sent": sent, "skipped": skipped, "folder_link": folder_link}


def write_cells(g, spreadsheet: str, tab: str, writes: list) -> None:
    """Ghi RAW các ô thường; ô Evidence có `runs` ghi bằng updateCells + textFormatRuns (mỗi dòng 'tên: url' là hyperlink thật)."""
    plain = [{"range": w["range"], "values": w["values"]} for w in writes if "runs" not in w]
    rich = [w for w in writes if "runs" in w]
    if plain:
        g.sheets.spreadsheets().values().batchUpdate(spreadsheetId=spreadsheet, body={"valueInputOption": "RAW", "data": plain}).execute()
    if not rich:
        return
    meta = g.sheets.spreadsheets().get(spreadsheetId=spreadsheet, fields="sheets.properties(sheetId,title)").execute()
    sheet_id = next(s["properties"]["sheetId"] for s in meta["sheets"] if s["properties"]["title"] == tab)
    reqs = []
    for w in rich:
        text = w["values"][0][0]
        fmt_runs, pos = [], 0
        for start, n, url in w["runs"]:
            if start > pos:
                fmt_runs.append({"startIndex": pos, "format": {}})
            fmt_runs.append({"startIndex": start, "format": {"link": {"uri": url}}})
            pos = start + n
        if fmt_runs and fmt_runs[0]["startIndex"] != 0:
            fmt_runs.insert(0, {"startIndex": 0, "format": {}})
        if pos < len(text.encode("utf-16-le")) // 2:
            fmt_runs.append({"startIndex": pos, "format": {}})
        reqs.append({"updateCells": {
            "rows": [{"values": [{"userEnteredValue": {"stringValue": text}, "textFormatRuns": fmt_runs}]}],
            "fields": "userEnteredValue,textFormatRuns",
            "start": {"sheetId": sheet_id, "rowIndex": w["row"], "columnIndex": w["col"]}}})
    g.sheets.spreadsheets().batchUpdate(spreadsheetId=spreadsheet, body={"requests": reqs}).execute()


def read_tab(g: "pub.Google", tab: str) -> list:
    res = g.sheets.spreadsheets().values().get(spreadsheetId=g.cfg["sheet"], range=f"'{tab}'!A1:AD2000").execute()
    return res.get("values", [])


# ---------------------------------------------------------------- in ra
def fmt(n: int) -> str:
    return pub.fmt_mb(n)


def print_plan(plan: dict, items: list, tab: str, screen: str, online: bool):
    total = sum(os.path.getsize(os.path.join(i["run_dir"], *r.split("/"))) for i in items for r in i["files"])
    print(f"Màn hình (thư mục Drive): {safe_folder(screen)} · tab Sheet: {tab} · {len(items)} ca · "
          f"{sum(len(i['files']) for i in items)} file · {fmt(total)}")
    if plan.get("error"):
        print("LỖI:", plan["error"])
    for p in plan.get("preview", []):
        print(f"\n[{p['tc']}] dòng {p['row']}")
        for c in p["cells"]:
            v = c["value"].replace("\n", " ⏎ ")
            print(f"   {c['action']:<10} {c['col']:<14} {v[:110]}" + (f"   ({c['why']})" if c["why"] else ""))
    if plan.get("missing"):
        print("\nKhông thấy trong Sheet:", ", ".join(plan["missing"]))
    if online:
        print(f"\nSẽ ghi {len(plan['writes'])} ô ({plan['cases']} ca) · giữ nguyên {plan['kept']} ô đã có chữ"
              + (f" · GHI ĐÈ {plan['overwritten']} ô (kết quả khác Round trước)" if plan.get("overwritten") else "") + ".")
    else:
        print("\n(chế độ --offline: chưa đọc Sheet nên chưa biết Round nào / ô nào đã có chữ)")


def files_size(items: list) -> int:
    return sum(os.path.getsize(os.path.join(i["run_dir"], *r.split("/"))) for i in items for r in i["files"]
               if os.path.isfile(os.path.join(i["run_dir"], *r.split("/"))))


def publish(ticket: str, tab: str, screen: str, run_dirs: list, apply: bool = False, round_force: int | None = None,
            only: list | None = None, g=None, progress=None, exclude: set | None = None) -> dict:
    """Dùng chung cho /tms-publish (chạy tay) và batch. apply=False: chỉ ĐỌC Sheet và tính kế hoạch (xem trước). apply=True: upload + ghi.
    Trả về {ok, error, items, plan, to_upload:[ca], skip_upload:[ca], files_n, files_bytes, folder_link, sent, skipped_files, written, overwritten, kept, missing, nothing}."""
    out: dict = {"ok": False, "error": "", "items": [], "plan": {}, "to_upload": [], "skip_upload": [], "files_n": 0, "files_bytes": 0,
                 "folder_link": "", "sent": 0, "skipped_files": 0, "written": 0, "overwritten": 0, "kept": 0, "missing": [], "nothing": False}
    items = collect_items(ticket, run_dirs, only, exclude=exclude)
    out["items"] = items
    if not items:
        out["error"] = "không có ca PASS/FAIL/BLOCKED nào để đưa lên"
        return out
    cfg = pub.load_cfg()
    why = pub.config_problem(cfg)
    if why:
        out["error"] = why
        return out
    if g is None:
        try:
            g = CaseGoogle(cfg)
        except ImportError:
            out["error"] = "thiếu thư viện Google (pip install google-api-python-client google-auth-oauthlib)"
            return out
    rows = read_tab(g, tab)
    plan = plan_case_writes(rows, items, tab, force_round=round_force)
    out["plan"] = plan
    out["missing"] = plan["missing"]
    if plan["error"]:
        out["error"] = plan["error"]
        return out
    done_all = {p["tc"] for p in plan["preview"] if p["cells"] and p["cells"][0]["col"] == "(cả dòng)"}  # đã ghi rồi
    todo = [i for i in items if i["tc"] not in plan["missing"] and i["tc"] not in done_all]
    out["skip_upload"] = [i["tc"] for i in todo if i["tc"] in plan["skip_upload"]]
    up_items = [i for i in todo if i["tc"] not in plan["skip_upload"]]
    out["to_upload"] = [i["tc"] for i in up_items]
    out["files_n"], out["files_bytes"] = sum(len(i["files"]) for i in up_items), files_size(up_items)
    out["written"], out["overwritten"], out["kept"] = len(plan["writes"]), plan["overwritten"], plan["kept"]
    out["nothing"] = not todo or not plan["writes"] and not up_items
    out["ok"] = True
    if not apply or out["nothing"]:
        return out
    up = g.upload_cases(screen, up_items, progress=progress) if up_items else {"links": {}, "sent": 0, "skipped": 0, "folder_link": ""}
    plan2 = plan_case_writes(rows, todo, tab, links=up["links"], force_round=round_force, preview=False)
    if plan2["writes"]:
        write_cells(g, cfg["sheet"], tab, plan2["writes"])
    out.update(sent=up["sent"], skipped_files=up["skipped"], folder_link=up.get("folder_link", ""), plan=plan2,
               written=len(plan2["writes"]), overwritten=plan2["overwritten"], kept=plan2["kept"])
    return out


def build_offer_text(tab: str, screen: str, r: dict) -> str:
    """Câu hỏi `y`/`n` đặt cuối tin "Màn hoàn thành" (r = kết quả publish(apply=False))."""
    lines = [f"📤 *Đưa bằng chứng lên Drive và cập nhật Sheet?*",
             f"• Drive: `{safe_folder(screen)}/<Test case ID>/` · {r['files_n']} file ảnh/video ({fmt(r['files_bytes'])}) của {len(r['to_upload'])} ca"]
    if r["skip_upload"]:
        lines.append(f"• Không upload lại ({len(r['skip_upload'])} ca): kết quả giống Round trước và Evidence đã có")
    lines.append(f"• Sheet: tab \"{tab}\" · ghi {r['written']} ô (Round trống kế tiếp · Role · Actual Result · Evidence · Note · Executed date · TYPE)"
                 + (f" · ⚠️ ghi đè {r['overwritten']} ô vì kết quả khác Round trước" if r["overwritten"] else "")
                 + (f" · giữ nguyên {r['kept']} ô đã có chữ" if r["kept"] else ""))
    if r["missing"]:
        lines.append(f"• Không thấy trong Sheet: {', '.join(r['missing'][:8])}")
    lines += ["• ⚠️ Ảnh/video có thể chứa dữ liệu thật; quyền xem theo thư mục Drive đích", "",
              "↩️ Trả lời trong thread này: `y` · `n`  _(không trả lời: không làm gì)_"]
    return "\n".join(lines)


def build_done_message(ticket: str, r: dict) -> str:
    s = f"✅ {ticket} · " + (f"Drive: <{r['folder_link']}|Thư mục bằng chứng> ({r['sent']} file mới, {r['skipped_files']} đã có)" if r.get("folder_link")
                             else "Drive: không có file mới")
    s += f" · Sheet: ghi {r['written']} ô, giữ nguyên {r['kept']} ô đã có chữ" + (f", ghi đè {r['overwritten']} ô" if r["overwritten"] else "")
    if r["skip_upload"]:
        s += f"\nℹ️ Không upload lại {len(r['skip_upload'])} ca (kết quả giống Round trước): {', '.join(r['skip_upload'][:8])}"
    if r["missing"]:
        s += f"\n⚠️ Không thấy trong Sheet: {', '.join(r['missing'][:10])}"
    return s


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Upload bằng chứng theo ca lên Drive + cập nhật Sheet (có xác nhận)")
    ap.add_argument("--ticket", required=True)
    ap.add_argument("--run", default="", help="tên thư mục lần chạy (nhiều lần: cách nhau dấu phẩy); mặc định lần mới nhất có bằng chứng theo ca")
    ap.add_argument("--cases", default="", help="chỉ các ca này, vd 001,005 hoặc TC_FUP_001")
    ap.add_argument("--round", type=int, default=0, help="ép ghi vào Round N (mặc định: Round trống kế tiếp)")
    ap.add_argument("--tab", default="", help="tên tab Sheet (mặc định: `tab` trong testcases.json)")
    ap.add_argument("--offline", action="store_true", help="không gọi Google")
    ap.add_argument("--apply", action="store_true", help="THỰC SỰ upload + ghi Sheet (chỉ sau khi đã xem bản xem trước)")
    a = ap.parse_args()

    meta = load_testcases(a.ticket)
    tab = a.tab or meta.get("tab") or ""
    screen = meta.get("title") or a.ticket
    if not tab:
        print("Thiếu tên tab Sheet: truyền --tab hoặc có `tab` trong screens/<ticket>/evidence/testcases.json")
        return 2
    runs = pick_runs(a.ticket, a.run)
    if not runs:
        print(f"Không có lần chạy nào của {a.ticket} có bằng chứng theo ca (video/<TC>.webm hoặc screenshots/<TC>/). Chạy trước với --evidence per-case.")
        return 1
    only = [c.strip() for c in a.cases.split(",") if c.strip()] or None
    items = collect_items(a.ticket, runs, only)
    if not items:
        print("Không có ca PASS/FAIL/BLOCKED nào để đưa lên (lọc --cases có thể sai).")
        return 1
    print("Lần chạy:", ", ".join(os.path.basename(r) for r in runs))
    others = [os.path.basename(r) for r in list_runs(a.ticket) if has_case_evidence(r) and r not in runs]
    if others and not a.run:
        print(f"(Còn {len(others)} lần chạy khác có bằng chứng theo ca: {', '.join(others[-4:])} — đưa cả nhiều lần: --run <lần1>,<lần2>)")
    if a.offline:
        head = [pub.ID_COL, pub.RESULT_COL, pub.EVIDENCE_COL, pub.DATE_COL, "Role", "Round 1", "Round 2", "Note", "TYPE"]
        plan = plan_case_writes([head] + [[i["tc"]] for i in items], items, tab)
        print_plan(plan, items, tab, screen, online=False)
        return 0
    r = publish(a.ticket, tab, screen, runs, apply=False, round_force=a.round or None, only=only)
    if r["error"]:
        print("Không thực hiện được:", r["error"])
        return 2
    print_plan(r["plan"], r["items"], tab, screen, online=True)
    if r["skip_upload"]:
        print(f"\nKhông upload lại (kết quả giống Round trước, Evidence đã có): {', '.join(r['skip_upload'])}")
    if r["nothing"]:
        print("\nKhông có ca nào cần upload/ghi (đã ghi rồi hoặc không có trong Sheet).")
        return 0
    print(f"\nSẽ upload {r['files_n']} file ({fmt(r['files_bytes'])}) của {len(r['to_upload'])} ca.")
    if not a.apply:
        print("\nĐây là bản XEM TRƯỚC — chưa upload, chưa ghi gì. Đồng ý thì chạy lại thêm --apply.")
        return 0
    r = publish(a.ticket, tab, screen, runs, apply=True, round_force=a.round or None, only=only,
                progress=lambda d, n, rel: print(f"  upload {d + 1}/{n}: {rel}"))
    if r["error"]:
        print("Lỗi:", r["error"])
        return 2
    print(f"\nXong. Drive: {r['sent']} file mới, {r['skipped_files']} đã có · Sheet: ghi {r['written']} ô, giữ nguyên {r['kept']} ô đã có chữ, ghi đè {r['overwritten']} ô"
          + (f" · không thấy trong Sheet: {', '.join(r['missing'])}" if r["missing"] else "") + (f"\nThư mục: {r['folder_link']}" if r["folder_link"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
