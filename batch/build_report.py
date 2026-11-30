"""Dựng báo cáo HTML của một màn (ticket) theo khung báo cáo mẫu HSERP-1128 (claude.ai artifact 6G2s2E7P…). KHÔNG dùng AI.

Đầu vào (trong thư mục lần chạy <run>/):
    data/results.json hoặc report/merged_results.json   kết quả từng ca do script test sinh ra
    report/analysis.json                                phần phân tích do Claude viết (nếu không có -> bản cơ bản tự suy từ kết quả)
    screenshots/*.png, video/full_run.webm              bằng chứng (dùng đường dẫn tương đối, mở trực tiếp trên máy)
    ../../testcases.json (screens/<ticket>/evidence/)           kỳ vọng theo Sheet (nếu có)
Đầu ra: <run>/report/report.html

Chạy tay:  python batch/build_report.py <thư_mục_lần_chạy_auto>
"""

from __future__ import annotations

import glob
import html
import json
import os
import re
import sys
from urllib.parse import quote

TAGS = {
    "pass": ("ĐẠT", "Đạt"),
    "part": ("ĐẠT MỘT PHẦN", "Đạt một phần (thiếu dữ liệu hoặc điều kiện kiểm)"),
    "diff": ("KHÁC SHEET", "Khác sheet (cần BA xác nhận)"),
    "sus": ("NGHI LỖI", "Nghi lỗi"),
    "fail": ("KHÔNG ĐẠT", "Không đạt"),
    "man": ("LÀM TAY", "Làm tay"),
}
ORDER = ["pass", "part", "diff", "sus", "fail", "man"]
STATUS_TAG = {"PASS": "pass", "FAIL": "fail", "BLOCKED": "part", "SKIP": "man"}
E = html.escape

CSS = """
:root{
  --bg:#f7f6f4; --surface:#ffffff; --fg:#1d2330; --muted:#5d6678; --line:#e3e1dc; --red:#d11a2a;
  --pass:#1e7a46; --pass-bg:#e4f3ea; --part:#8a5a00; --part-bg:#fbf0d9; --diff:#2c5aa0; --diff-bg:#e3ecf8; --sus:#a8460e; --sus-bg:#fbe7da; --fail:#a3141b; --fail-bg:#fbe0e1; --man:#4b5563; --man-bg:#e8eaee;
  --font-body:"Inter","Segoe UI","Malgun Gothic",system-ui,sans-serif; --font-head:"Space Grotesk","Inter","Segoe UI",system-ui,sans-serif; --mono:ui-monospace,"Cascadia Mono",Consolas,monospace;
}
@media (prefers-color-scheme: dark){ :root:not([data-theme="light"]){
  --bg:#14171d; --surface:#1b1f27; --fg:#e8eaf0; --muted:#9aa3b5; --line:#2b313c; --red:#ff4d5a;
  --pass:#6fd69b; --pass-bg:#173a28; --part:#f0c46a; --part-bg:#3b2f12; --diff:#8db4f0; --diff-bg:#1b2d4a; --sus:#f3a074; --sus-bg:#40251a; --fail:#ff8d92; --fail-bg:#44181b; --man:#b6bdca; --man-bg:#2a2f39; color-scheme:dark } }
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--font-body);font-size:15px;line-height:1.65;padding:28px 16px 64px}
.wrap{max-width:980px;margin:0 auto;display:flex;flex-direction:column;gap:34px;min-width:0}
h1{font-family:var(--font-head);font-size:1.9rem;line-height:1.2;margin:0 0 8px;text-wrap:balance}
h2{font-family:var(--font-head);font-size:1.3rem;margin:0 0 6px;text-wrap:balance}
h3{margin:0;font-size:1rem;line-height:1.4}
h4{margin:0;font-size:.74rem;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
p{margin:0}
.sub{color:var(--muted);max-width:68ch}
.lead{color:var(--muted);max-width:68ch;margin-bottom:14px}
.meta{display:flex;flex-wrap:wrap;gap:6px 24px;margin-top:14px;color:var(--muted);font-size:.86rem}
.meta b{color:var(--fg);font-weight:600}
section{min-width:0}
.counts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.count{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:2px}
.count .n{font-family:var(--font-head);font-size:1.8rem;font-weight:700;line-height:1.1}
.count .l{font-size:.82rem;color:var(--muted)}
.count.pass .n{color:var(--pass)} .count.part .n{color:var(--part)} .count.diff .n{color:var(--diff)} .count.sus .n{color:var(--sus)} .count.fail .n{color:var(--fail)} .count.man .n{color:var(--man)}
.tag{display:inline-block;font-size:.72rem;font-weight:700;letter-spacing:.04em;padding:3px 9px;border-radius:999px;white-space:nowrap;flex:none}
.t-pass{background:var(--pass-bg);color:var(--pass)} .t-part{background:var(--part-bg);color:var(--part)} .t-diff{background:var(--diff-bg);color:var(--diff)} .t-sus{background:var(--sus-bg);color:var(--sus)} .t-fail{background:var(--fail-bg);color:var(--fail)} .t-man{background:var(--man-bg);color:var(--man)}
.finds,.cases{display:flex;flex-direction:column;gap:16px}
.find{background:var(--surface);border:1px solid var(--line);border-left:5px solid var(--red);border-radius:8px;padding:16px 18px;display:flex;flex-direction:column;gap:10px}
.find header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.find .exp{color:var(--muted)}
.find .exp b,.find .act b{color:var(--fg)}
.find ul{margin:6px 0 0;padding-left:1.2em;display:flex;flex-direction:column;gap:5px}
.seeimg{align-self:flex-start;font-size:.86rem;color:var(--diff);text-decoration:none;border-bottom:1px solid currentColor}
.case{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 18px 18px;display:flex;flex-direction:column;gap:14px;scroll-margin-top:16px}
.case header{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}
.case h3{flex:1 1 260px}
.cid{font-family:var(--mono);font-size:.78rem;color:var(--muted);background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:2px 7px;white-space:nowrap}
dl{margin:0;display:flex;flex-direction:column;gap:10px}
.row{display:grid;grid-template-columns:76px minmax(0,1fr);gap:4px 14px}
dt{font-size:.74rem;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding-top:3px}
dd{margin:0;min-width:0}
dd ul{margin:0;padding-left:1.15em;display:flex;flex-direction:column;gap:4px}
@media (max-width:560px){ .row{grid-template-columns:1fr} h1{font-size:1.55rem} }
.ev{border-top:1px dashed var(--line);padding-top:12px;display:flex;flex-direction:column;gap:12px;min-width:0}
.vids{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px}
figure{margin:0;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--bg)}
figcaption{padding:10px 14px 12px;font-size:.86rem;color:var(--muted);line-height:1.6}
.vid video{display:block;width:100%;height:auto;aspect-ratio:16/10;background:#000}
.thumbs{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,200px),1fr));gap:10px}
.th{display:flex;flex-direction:column;gap:6px;text-decoration:none;color:var(--muted);font-size:.8rem;line-height:1.45;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--bg);cursor:zoom-in}
.th img{display:block;width:100%;height:auto;aspect-ratio:16/10;object-fit:cover;object-position:top left}
.th span{padding:0 10px 10px}
.lb{position:fixed;inset:0;z-index:50;background:rgba(10,12,16,.88);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:20px;cursor:zoom-out}
.lb[hidden]{display:none}
.lb img{max-width:100%;max-height:82vh;border-radius:6px;background:#fff}
.lb p{color:#e8eaf0;font-size:.9rem;text-align:center;max-width:80ch}
.note{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 18px}
.note ul{margin:0;padding-left:1.15em;display:flex;flex-direction:column;gap:8px}
.mono,code{font-family:var(--mono);font-size:.85em}
.gloss{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:8px}
.g{display:flex;justify-content:space-between;gap:12px;background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:.88rem}
.g .ko{font-weight:600}
.g .vi{color:var(--muted);text-align:right}
"""

JS = """(function(){
  var lb=document.getElementById('lb'),im=lb.querySelector('img'),cp=lb.querySelector('p');
  function close(){lb.hidden=true;im.removeAttribute('src');}
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a.th');
    if(a){e.preventDefault();im.src=a.getAttribute('href');cp.textContent=a.getAttribute('data-cap')||'';lb.hidden=false;return;}
    if(!lb.hidden&&lb.contains(e.target))close();
  });
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!lb.hidden)close();});
})();"""


def key_of(tc) -> str:
    m = re.search(r"([0-9A-Za-z]+)$", str(tc))
    return m.group(1) if m else str(tc)


def _jload(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def fmt(n) -> str:
    n = float(n or 0)
    if n >= 1e6:
        return f"{n / 1e6:.1f}".replace(".", ",") + "M"
    if n >= 1e3:
        return f"{n / 1e3:.0f}K"
    return str(int(n))


def _rel(path: str, start: str) -> str:
    return quote(os.path.relpath(path, start).replace("\\", "/"), safe="/#=,.:_-")


def _bullets(v) -> list:
    if isinstance(v, str):
        return [v] if v.strip() else []
    return [str(x) for x in (v or []) if str(x).strip()]


def fallback_analysis(results: list, testcases: dict) -> dict:
    """Bản cơ bản (không AI): phân loại theo trạng thái script, 'Thực tế' lấy từ ghi chú/số liệu script."""
    cases = []
    for r in results:
        k = key_of(r["tc"])
        tc = testcases.get(k, {})
        det = [f"{kk}: {json.dumps(vv, ensure_ascii=False)[:160]}" for kk, vv in r.items()
               if kk not in ("tc", "name", "status", "video_start_s", "video_end_s", "run", "note") and vv not in (None, "", [], {})][:5]
        cases.append({"id": r["tc"], "title": tc.get("title") or r.get("name", ""), "tag": STATUS_TAG.get(r.get("status"), "part"),
                      "expected": tc.get("expected", ""), "actual": [f"Kết quả script: {r.get('status')}"] + det,
                      "note": r.get("note") or tc.get("note", "")})
    return {"intro": "Báo cáo cơ bản do chương trình tự dựng từ kết quả script (không có phần phân tích của Claude).",
            "findings": [], "cases": cases, "data_notes": [], "limits": [], "glossary": []}


def build(run_dir: str, tester: str = "Hoàng Hiền (hien)", usage: dict | None = None, ai: bool = False) -> str:
    run_dir = os.path.abspath(run_dir)
    rep = os.path.join(run_dir, "report")
    os.makedirs(rep, exist_ok=True)
    src = os.path.join(rep, "merged_results.json")
    if not os.path.exists(src):
        src = os.path.join(run_dir, "data", "results.json")
    data = _jload(src) or {"results": []}
    results = [r for r in data.get("results", []) if isinstance(r, dict) and r.get("tc")]
    ticket = data.get("ticket") or "?"
    ev_dir = os.path.dirname(os.path.dirname(run_dir))  # evidence/<ticket>
    tcs_doc = _jload(os.path.join(ev_dir, "testcases.json")) or {}
    testcases = {key_of(c["id"]): c for c in tcs_doc.get("cases", []) if isinstance(c, dict) and c.get("id")}
    an = _jload(os.path.join(rep, "analysis.json"))
    used_ai = bool(ai and isinstance(an, dict) and an.get("cases"))
    if not used_ai:
        an = fallback_analysis(results, testcases)
    by_res = {key_of(r["tc"]): r for r in results}
    sc = {s_: sum(1 for r in results if r.get("status") == s_) for s_ in ("PASS", "FAIL", "BLOCKED", "SKIP")}
    cases = {key_of(c.get("id", "")): c for c in an.get("cases", []) if isinstance(c, dict)}
    for k, r in by_res.items():  # ca có kết quả nhưng phân tích bỏ sót -> bổ sung bản cơ bản
        if k not in cases:
            cases[k] = fallback_analysis([r], testcases)["cases"][0]
    order = sorted(cases, key=lambda k: (not k.isdigit(), int(k) if k.isdigit() else 0, k))
    counts = {t: 0 for t in ORDER}
    for k in order:
        t = cases[k].get("tag", "part")
        cases[k]["tag"] = t if t in TAGS else "part"
        counts[cases[k]["tag"]] += 1

    title = an.get("title") or tcs_doc.get("title") or ""
    tab = tcs_doc.get("tab") or data.get("tab") or ""
    run_at = str(data.get("run_at", ""))[:10] or os.path.basename(run_dir)[:10]
    out = []
    w = out.append
    w('<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
    w(f"<title>Báo cáo {E(ticket)}</title><style>{CSS}</style></head><body><div class=\"wrap\">")
    iws = f" ({tcs_doc['iws']})" if tcs_doc.get("iws") else ""
    h1 = title if (ticket and ticket in title) else f"{ticket}{iws} · {title}"
    w(f"<header><h1>{E(h1)}</h1>")
    w(f"<p class=\"sub\">{E(an.get('intro', ''))}</p><div class=\"meta\"><span><b>Ngày chạy</b> {E(run_at)}</span>"
      f"<span><b>Người kiểm thử</b> {E(tester)}</span>" + (f"<span><b>Sheet</b> {E(tab)}</span>" if tab else "") + "<span><b>Môi trường</b> Test</span>")
    if usage and ai:
        w(f"<span><b>Token Claude viết báo cáo</b> {fmt(usage.get('in', 0) + usage.get('out', 0))} (vào {fmt(usage.get('in', 0))} · ra {fmt(usage.get('out', 0))})</span>")
    elif not used_ai:
        w("<span><b>Báo cáo</b> bản cơ bản, không AI</span>")
    w("</div></header>")

    w("<section><h2>Tóm tắt</h2>")
    cnt_line = f"Script báo {sc['PASS']} PASS · {sc['FAIL']} FAIL · {sc['BLOCKED']} BLOCKED · {sc['SKIP']} SKIP (tổng {len(results)} ca)."
    w(f"<p class=\"lead\">{E(cnt_line)}{' ' + E(an['summary_note']) if an.get('summary_note') else ''}</p>")
    w("<div class=\"counts\">" + "".join(f"<div class=\"count {t}\"><span class=\"n\">{counts[t]}</span><span class=\"l\">{E(TAGS[t][1])}</span></div>" for t in ORDER) + "</div>")
    w("<p class=\"lead\" style=\"margin-top:14px\">Cách xếp loại: <b>Đạt</b> khi mọi bước kiểm được đều đúng kỳ vọng. <b>Đạt một phần</b> khi phần kiểm được đúng nhưng "
      "dữ liệu hoặc điều kiện hiện có chưa đủ để kiểm hết. <b>Khác sheet</b> khi hệ thống chạy khác mô tả trong sheet, cần người viết đặc tả xác nhận. "
      "<b>Nghi lỗi</b> khi nghi là lỗi sản phẩm nhưng chưa chắc. <b>Không đạt</b> khi chắc chắn lỗi. <b>Làm tay</b> khi ca không chạy tự động. Bấm vào ảnh nhỏ để phóng to.</p></section>")

    finds = [f for f in an.get("findings", []) if isinstance(f, dict)]
    if finds:
        w("<section><h2>Điểm cần xử lý</h2><p class=\"lead\">Những chỗ hệ thống chạy khác kỳ vọng, xếp theo mức độ nghiêm trọng.</p><div class=\"finds\">")
        for f in finds:
            t = f.get("tag", "sus") if f.get("tag") in TAGS else "sus"
            cid = str(f.get("case", ""))
            w(f"<article class=\"find f-{t}\"><header><span class=\"tag t-{t}\">{E(TAGS[t][0])}</span><h3>{E(cid)} · {E(f.get('title', ''))}</h3></header>")
            if f.get("expected"):
                w(f"<p class=\"exp\"><b>Kỳ vọng.</b> {E(f['expected'])}</p>")
            acts = _bullets(f.get("actual"))
            if acts:
                w("<div class=\"act\"><b>Thực tế.</b><ul>" + "".join(f"<li>{E(a)}</li>" for a in acts) + "</ul></div>")
            w(f"<a class=\"seeimg\" href=\"#{E(cid)}\">Xem video và ảnh minh chứng</a></article>")
        w("</div></section>")

    w("<section><h2>Kết quả từng ca và bằng chứng</h2><p class=\"lead\">Mỗi ca gồm kỳ vọng theo sheet, điều thực tế quan sát được, ghi chú nếu có, và bằng chứng: video, ảnh từng bước.</p><div class=\"cases\">")
    for k in order:
        c = cases[k]
        r = by_res.get(k, {})
        cid = str(c.get("id") or r.get("tc") or k)
        t = c["tag"]
        w(f"<article class=\"case\" id=\"{E(cid)}\"><header><span class=\"cid\">{E(cid)}</span><h3>{E(c.get('title', ''))}</h3><span class=\"tag t-{t}\">{E(TAGS[t][0])}</span></header><dl>")
        exp = c.get("expected") or testcases.get(k, {}).get("expected", "")
        if exp:
            w(f"<div class=\"row\"><dt>Kỳ vọng</dt><dd>{E(exp)}</dd></div>")
        acts = _bullets(c.get("actual"))
        if acts:
            w("<div class=\"row\"><dt>Thực tế</dt><dd><ul>" + "".join(f"<li>{E(a)}</li>" for a in acts) + "</ul></dd></div>")
        if c.get("note"):
            w(f"<div class=\"row\"><dt>Ghi chú</dt><dd>{E(c['note'])}</dd></div>")
        w("</dl>")
        # bằng chứng: video (đoạn của ca) + ảnh
        if r.get("run"):  # ca này đến từ lần chạy khác (chạy dở rồi chạy tiếp): đường dẫn tính từ thư mục gốc dự án
            e2e_root = run_dir  # gốc dự án = thư mục chứa "screens" (đúng cho cả runs/<lượt> lẫn cấu trúc cũ auto_*)
            while os.path.basename(e2e_root).lower() != "screens" and os.path.dirname(e2e_root) != e2e_root:
                e2e_root = os.path.dirname(e2e_root)
            e2e_root = os.path.dirname(e2e_root)
            case_run = r["run"] if os.path.isabs(r["run"]) else os.path.join(e2e_root, r["run"])
        else:
            case_run = run_dir
        case_run = os.path.abspath(case_run)
        vfile = os.path.join(case_run, "video", "full_run.webm")
        thumbs = []
        # cấu trúc cũ (auto_*/): ảnh nằm ngay trong thư mục lượt chạy, không có thư mục con screenshots/
        sdir = os.path.join(case_run, "screenshots")
        if not os.path.isdir(sdir):
            sdir = case_run
        shots = c.get("screens") or []
        if not shots:
            shots = [{"file": os.path.basename(p), "caption": os.path.splitext(os.path.basename(p))[0].split("_", 2)[-1].replace("_", " ")}
                     for p in sorted(glob.glob(os.path.join(sdir, f"C{k}_*.png")))]
        for s_ in shots:
            fp = os.path.join(sdir, str(s_.get("file", "")))
            if os.path.exists(fp):
                thumbs.append((_rel(fp, rep), str(s_.get("caption") or s_.get("file"))))
        # bằng chứng THEO CA (--evidence per-case): results.json có "evidence": ["video/<TC>.webm", "screenshots/<TC>/...png"]
        own_vid = ""
        ev_list = [e for e in (r.get("evidence") or []) if isinstance(e, str) and os.path.exists(os.path.join(case_run, *e.split("/")))]
        if ev_list:
            thumbs = [(_rel(os.path.join(case_run, *e.split("/")), rep), os.path.splitext(os.path.basename(e))[0])
                      for e in ev_list if e.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))]
            own_vid = next((os.path.join(case_run, *e.split("/")) for e in ev_list if e.lower().endswith((".webm", ".mp4"))), "")
        has_vid = (os.path.exists(vfile) and r.get("video_end_s")) if not ev_list else bool(own_vid)
        if has_vid or thumbs:
            w("<div class=\"ev\"><h4>Bằng chứng</h4>")
            if ev_list and own_vid:
                w(f"<div class=\"vids\"><figure class=\"vid\"><video controls preload=\"metadata\" playsinline src=\"{_rel(own_vid, rep)}\"></video>"
                  f"<figcaption>Video riêng của ca này (<span class=\"mono\">{E(os.path.basename(own_vid))}</span>, có con trỏ chuột và khung đỏ)</figcaption></figure></div>")
            elif has_vid:
                w(f"<div class=\"vids\"><figure class=\"vid\"><video controls preload=\"metadata\" playsinline src=\"{_rel(vfile, rep)}#t={float(r.get('video_start_s', 0)):.1f},{float(r['video_end_s']):.1f}\"></video>"
                  f"<figcaption>Video ca này (đoạn {float(r.get('video_start_s', 0)):.0f}s – {float(r['video_end_s']):.0f}s của file <span class=\"mono\">full_run.webm</span>)</figcaption></figure></div>")
            if thumbs:
                w("<div class=\"thumbs\">" + "".join(f"<a class=\"th\" href=\"{u}\" data-cap=\"{E(cap)}\"><img alt=\"{E(cap)}\" loading=\"lazy\" src=\"{u}\"><span>{E(cap)}</span></a>" for u, cap in thumbs) + "</div>")
            w("</div>")
        else:
            w("<p class=\"sub\">Ca này chưa có ảnh hoặc video (chưa chạy tự động).</p>")
        w("</article>")
    w("</div></section>")

    for head, key in (("Dữ liệu test đã tạo trên môi trường Test", "data_notes"), ("Giới hạn của lần chạy này", "limits")):
        items = _bullets(an.get(key))
        if items:
            w(f"<section><h2>{E(head)}</h2><div class=\"note\"><ul>" + "".join(f"<li>{E(i)}</li>" for i in items) + "</ul></div></section>")
    gl = [g for g in an.get("glossary", []) if isinstance(g, dict) and g.get("ko")]
    if gl:
        w("<section><h2>Bảng thuật ngữ Hàn – Việt</h2><p class=\"lead\">Các từ tiếng Hàn xuất hiện trên giao diện và trong báo cáo, kèm nghĩa tiếng Việt.</p><div class=\"gloss\">"
          + "".join(f"<div class=\"g\"><span class=\"ko\">{E(g['ko'])}</span><span class=\"vi\">{E(g.get('vi', ''))}</span></div>" for g in gl) + "</div></section>")
    w(f"</div><div class=\"lb\" id=\"lb\" hidden><img alt=\"\"><p></p></div><script>{JS}</script></body></html>")
    path = os.path.join(rep, "report.html")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    return path


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(build(sys.argv[1], ai=os.path.exists(os.path.join(sys.argv[1], "report", "analysis.json"))))
