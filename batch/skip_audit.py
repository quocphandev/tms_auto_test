"""Kiểm kê SKIP/BLOCKED của mọi màn (chỉ đọc) — cho biết ca còn bị bỏ vì lý do gì để biết chỗ nào còn cải thiện được.

Chạy từ thư mục gốc:  python -X utf8 batch/skip_audit.py [--ticket HSERP-1132] [--root screens] [--json]
Với mỗi màn lấy lượt chạy mới nhất (screens/<ticket>/evidence/**/results.json), nhóm lý do theo mã chuẩn
(common/tms_runner.py → REASON_CODES). Lý do ghi tự do (script cũ) được đoán bằng từ khoá; không đoán được -> UNCLASSIFIED.
Nhóm "gỡ được" (không phải SPEC_PENDING) là việc cần làm tiếp: dựng dữ liệu, đổi tài khoản, dò selector, bật --allow-create.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import sys

CODES = ("SPEC_PENDING", "NEED_WRITE_FLAG", "NEED_DATA_FAILED", "NEED_ACCOUNT", "SELECTOR_UNKNOWN", "FEATURE_MISSING")
# Từ khoá cho lý do tự do của script cũ. Thứ tự quan trọng: spec chưa chốt xét trước.
HEUR = [
    ("SPEC_PENDING", r"pending|chờ pm|chưa chốt|chưa rõ|mâu thuẫn|chưa thấy trên figma|chưa vẽ|figma chưa|confirm|기준 확인|spec"),
    ("NEED_WRITE_FLAG", r"allow-create|ca ghi dữ liệu"),
    ("NEED_ACCOUNT", r"tài khoản|vai trò|\bquyền\b|참조자|đăng nhập"),
    ("NEED_DATA_FAILED", r"dữ liệu|báo cáo|không có dòng|không có ngày|phụ thuộc|cần .*(đã|có sẵn)"),
    ("SELECTOR_UNKNOWN", r"selector|chạy tay|chưa dò|org-chart|date picker|kéo-thả|đối chiếu"),
]


def classify(text: str) -> str:
    t = (text or "").strip()
    m = re.match(r"([A-Z_]{6,}):", t)
    if m and m.group(1) in CODES:
        return m.group(1)
    low = t.lower()
    for code, rx in HEUR:
        if re.search(rx, low):
            return code
    return "UNCLASSIFIED"


def latest_results(root: str, ticket: str) -> str:
    """Ưu tiên report/merged_results.json mới nhất (gộp mọi lượt chạy lại/điều tra của màn); không có thì results.json mới nhất."""
    base = os.path.join(root, ticket, "evidence")
    merged = [c for c in glob.glob(os.path.join(base, "runs", "*", "report", "merged_results.json"))]
    if merged:
        return max(merged, key=os.path.getmtime)
    cands = glob.glob(os.path.join(base, "**", "results.json"), recursive=True)
    cands = [c for c in cands if "_superseded" not in c.replace("\\", "/")]
    return max(cands, key=os.path.getmtime) if cands else ""


def audit(root: str = "screens", only: str = "") -> dict:
    out = {}
    for d in sorted(glob.glob(os.path.join(root, "HSERP-*"))):
        tk = os.path.basename(d)
        if only and tk != only:
            continue
        p = latest_results(root, tk)
        if not p:
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        rs = data.get("results") if isinstance(data, dict) else data
        rs = list(rs.values()) if isinstance(rs, dict) else (rs or [])
        stat = collections.Counter(r.get("status") for r in rs if isinstance(r, dict))
        why: dict = collections.defaultdict(list)
        for r in rs:
            if isinstance(r, dict) and r.get("status") in ("SKIP", "BLOCKED"):
                txt = " ".join(str(r.get(k) or "") for k in ("note", "reason", "err"))
                why[classify(txt)].append(r.get("tc") or r.get("name") or "?")
        out[tk] = {"file": p.replace("\\", "/"), "status": dict(stat), "reasons": {k: v for k, v in why.items()}}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default="screens")
    ap.add_argument("--ticket", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fail-on-fixable", action="store_true", help="thoát mã 1 nếu còn ca SKIP/BLOCKED không phải SPEC_PENDING (dùng làm cổng kiểm)")
    a = ap.parse_args()
    res = audit(a.root, a.ticket)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if not res:
        print(f"Không thấy results.json nào trong {a.root}/HSERP-*/evidence (nhánh này có thể chưa có screens/; thử --root trên nhánh main).")
        return 0
    fixable_all = 0
    for tk, v in res.items():
        total = sum(v["status"].values())
        print(f"\n{tk}: {v['status']} / {total} ca  ({v['file']})")
        fixable = 0
        for code, tcs in sorted(v["reasons"].items(), key=lambda kv: -len(kv[1])):
            tag = "giữ (chờ spec)" if code == "SPEC_PENDING" else ("nên là FAIL, không skip" if code == "FEATURE_MISSING" else ("chưa phân loại được" if code == "UNCLASSIFIED" else "GỠ ĐƯỢC"))
            if code not in ("SPEC_PENDING", "UNCLASSIFIED", "FEATURE_MISSING"):
                fixable += len(tcs)
            print(f"  {code:17} {len(tcs):3}  [{tag}]  {', '.join(str(x).replace('TC_', '') for x in tcs[:8])}{' …' if len(tcs) > 8 else ''}")
        print(f"  → còn {fixable} ca SKIP/BLOCKED có thể gỡ")
        fixable_all += fixable
    return 1 if (a.fail_on_fixable and fixable_all) else 0


if __name__ == "__main__":
    sys.exit(main())
