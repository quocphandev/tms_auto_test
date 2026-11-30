"""Sinh báo cáo nháp HSERP-1128 từ kết quả chạy.

Cách chạy (từ thư mục screens/HSERP-1128/):  python make_report.py [thư_mục_auto] [thư_mục_roles]
Không truyền tham số = dùng lần chạy *_auto và *_roles MỚI NHẤT trong evidence/runs/.
Kết quả: <lần_chạy_auto>/report/report_draft.html. Nội dung từng ca (đoạn C = [...]) viết tay, cập nhật khi chạy lại.
"""
import html, io, json, os, sys
from urllib.parse import quote

EV_RUNS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", "runs")


def latest(kind):
    ds = sorted(d for d in os.listdir(EV_RUNS) if d.endswith("_" + kind))
    return os.path.join(EV_RUNS, ds[-1])


RUN = sys.argv[1] if len(sys.argv) > 1 else latest("auto")      # thư mục lần chạy *_auto
ROLES = sys.argv[2] if len(sys.argv) > 2 else latest("roles")   # thư mục lần chạy *_roles
OUT = os.path.join(RUN, "report", "report_draft.html")

res = {r["tc"]: r for r in json.load(io.open(os.path.join(RUN, "data", "results.json"), encoding="utf-8"))["results"]}
roles = {r["account"]: r for r in json.load(io.open(os.path.join(ROLES, "data", "roles.json"), encoding="utf-8"))["results"]}
has_video = os.path.exists(os.path.join(RUN, "video", "full_run.webm"))
ROLE_DIR = "../../" + os.path.basename(ROLES) + "/screenshots"

E = html.escape
OK, FAIL, CHK, BLK = "통과", "실패", "기준 확인", "차단"
VI = {OK: "đạt", FAIL: "lỗi", CHK: "cần xác nhận tiêu chí", BLK: "bị chặn"}
CLS = {OK: "ok", FAIL: "fail", CHK: "chk", BLK: "blk"}

# (id, tiêu đề KR, giải nghĩa VI, kết quả, thực tế, ghi chú/nguồn, ảnh, nguồn video(tc) )
C = [
 ("001", "화면 전체", "Tổng thể màn hình", CHK,
  "Đủ 5 thẻ (참여 회의 32 · 후속조치 업무 6 · 진행중 0 · 지연 0 · 완료 1), ô tìm tên, 3 dropdown (회의 유형 · 작성자 · 업무 상태), nút 조회/초기화, bảng 6 cột (회의명 · 회의일자 · 작성자 · 참석자 · 후속조치 업무 · 상태) và nhãn loại (회의/임원회의) dưới tên cuộc họp. \"총 32건\" nằm trong hàng tiêu đề của bảng.",
  "Sheet vòng 2 (27/11) ghi FAIL vì Figma đặt \"총 N건\" phía trên bảng. Node Figma được cấp (660:23369) là màn 팀 현황, không phải 회의 후속조치 nên chưa tự đối chiếu được — cần link đúng. Cách tính từng thẻ chưa có trong spec.",
  ["C001_01_overview.png"], "TC_FUP_001"),
 ("002", "후속조치 Child Row 펼치기/접기", "Mở rộng/thu gọn dòng con", OK,
  "Cuộc họp \"meeting minutes\" ghi 1건 → mở rộng ra đúng 1 dòng con (↳ MY TASK - MEETING MINUTES, trạng thái 해야 할 일).",
  "Chưa có task trễ hạn trong dữ liệu nên chưa kiểm định dạng YY.MM.DD(D+n).",
  ["C002_01_expanded.png"], "TC_FUP_002"),
 ("003", "회의 목록 정렬", "Sắp xếp danh sách cuộc họp", OK,
  "Ngày họp giảm dần, 0 cặp đảo thứ tự (27/11 → 26/11 → 25/11 → 24/11 → 23/11).",
  "Quy tắc 2 (giờ bắt đầu muộn lên trước) không kiểm được: form biên bản chỉ có ngày họp, không có giờ.",
  [], "TC_FUP_003"),
 ("004", "주차별 회의일자 조회", "Tra cứu theo tuần", OK,
  "Chọn 지난주 (11.16 ~ 11.22) → bấm 적용 → chỉ còn cuộc họp trong tuần đó; thẻ tóm tắt và 총 N건 cập nhật cùng lúc.",
  "Chỉ kiểm tuần 16–22/11. Cuộc họp ở ngày biên và tuần rỗng chưa kiểm lần này (Sheet vòng 2 đã kiểm: tuần 1/12 = 0).",
  ["C004_01_week_picker.png", "C004_02_week4.png"], "TC_FUP_004"),
 ("005", "회의명 검색", "Tìm theo tên cuộc họp", OK,
  "Từ khoá \"me\" → 2 cuộc họp, đều chứa \"me\" (không phân biệt hoa/thường); từ khoá lạ → trạng thái không có kết quả.",
  "", ["C005_01_keyword.png", "C005_02_no_match.png"], "TC_FUP_005"),
 ("006", "회의 유형 라벨 및 드롭다운", "Nhãn Loại và dropdown Loại cuộc họp", OK,
  "Dropdown có 전체 / 임원회의 / 회의. Lọc 회의 → 29 cuộc họp (chỉ biên bản); lọc 임원회의 → 3 cuộc họp (chỉ họp ban lãnh đạo).",
  "기준 확인 phụ: màn thật hiện 회의 / 임원회의, testcase ghi 일반 / 임원 (Sheet vòng 2 đã nêu, chờ PM chốt nhãn).",
  ["C006_01_type_dropdown.png", "C006_filter_회의.png", "C006_filter_임원회의.png"], "TC_FUP_006"),
 ("007", "작성자 드롭다운", "Dropdown Người soạn", OK,
  "Dropdown có ô \"이름 또는 조직 검색\"; chọn 석현(한성ERP프로젝트) → 조회 → còn 2 cuộc họp, đều do 석현 soạn.",
  "Tìm theo tên/tên team trong ô tìm chưa gõ thử lần này.",
  ["C007_01_writer_dropdown.png", "C007_02_filtered.png"], "TC_FUP_007"),
 ("008", "업무 상태 드롭다운", "Dropdown Trạng thái công việc", OK,
  "Đủ 7 giá trị: 전체 · 해야 할 일 · 진행중 · 완료 · 보류 · 반려 · 제외.",
  "Thứ tự 보류 đứng trước 반려 — Sheet vòng 1 ghi Figma là 반려 → 보류 (chưa tự đối chiếu được). Chưa kiểm \"lọc thì dòng con hiện tất cả hay chỉ task khớp\" (Sheet đang hỏi PM).",
  ["C008_01_status_dropdown.png"], "TC_FUP_008"),
 ("009", "복수 조건 및 초기화", "Nhiều điều kiện và Làm mới", OK,
  "Nhập tên không khớp → 초기화 → ô tìm được xoá, 총 32건 trở lại như ban đầu.",
  "Mới kiểm điều kiện tên họp; tổ hợp loại + người soạn + trạng thái chưa kiểm lần này.",
  ["C009_01_after_reset.png"], "TC_FUP_009"),
 ("010", "참석자 축약 표시", "Hiển thị cột Người tham dự", OK,
  "Các mẫu hiện có đúng định dạng: \"-\" · \"A\" · \"A, B\" · \"A, B 외 N명\".",
  "Chỉ kiểm mẫu chữ. Chưa có cuộc họp 8 người, chưa kiểm thứ tự đăng ký và quy tắc 1 dòng + \"…\".",
  [], "TC_FUP_010"),
 ("011", "참석자 전체 보기", "Xem toàn bộ người tham dự (popover)", FAIL,
  "Hover vào ô người tham dự của \"[hien] R1124 FUP C 참석3\" → popover tiêu đề \"참석자 (3)명\" (có ngoặc), danh sách Tên(Tổ chức).",
  "Kỳ vọng (Sheet): \"참석자 3명\". Lỗi còn từ vòng 2 (27/11), chưa được sửa. Thanh cuộn khi >5 người chưa kiểm (thiếu dữ liệu).",
  ["C011_01_popover.png"], "TC_FUP_011"),
 ("012", "작성자 10자 말줄임", "Cột Người soạn rút gọn 10 ký tự", OK,
  "Chuỗi dài bị cắt thành 10 ký tự + \"…\" (vd \"hien(한성ERP…\").",
  "Chưa có người soạn ≤10 ký tự để kiểm bước 1; tooltip khi hover chưa kiểm.",
  [], "TC_FUP_012"),
 ("013", "무한스크롤 20건 단위", "Cuộn vô hạn 20 cuộc họp mỗi lần", FAIL,
  "Cuộn vô hạn hoạt động nhưng mỗi lần tải 10 cuộc họp: 10 → 20 → 30 → 32 (đủ 총 32건). API: /api/meeting-follow-ups?...&page=0&size=10, rồi page=1,2,3 cùng size=10.",
  "Spec/Jira/testcase: lần đầu 20, cuộn thêm mỗi lần 20. Vòng 2 Sheet ghi \"최초 20건\" → có thể là thay đổi mới. Đề xuất báo dev. Chưa kiểm loading và giữ trạng thái mở rộng.",
  ["C013_01_scrolled.png"], "TC_FUP_013"),
 ("014", "회의 Parent Row 클릭", "Click dòng cuộc họp → chi tiết biên bản IWS", OK,
  "Click dòng cuộc họp → chuyển sang màn biên bản (회의록 관리); Back → quay về /follow-up.",
  "Quyền sửa biên bản ở IWS: Sheet vòng 2 ghi hien là 참조자 nhưng vẫn thấy màn \"회의록 수정\" → cần kiểm quyền (chưa kiểm lần này).",
  ["C014_01_after_click.png"], "TC_FUP_014"),
 ("015", "회의록 아이콘 클릭", "Icon biên bản → xem trước", OK,
  "Click icon 회의록 미리보기 → side modal hiện nội dung biên bản (회의명, 회의일시, 작성자, 참석자, 회의록 내용), URL không đổi.",
  "", ["C015_01_preview.png"], "TC_FUP_015"),
 ("016", "Child Row 클릭", "Click dòng việc sau họp → chi tiết công việc", OK,
  "Click dòng con \"MY TASK - MEETING MINUTES\" → mở panel 업무 상세 (URL /follow-up?task=2253), loại 내 업무.",
  "Chỉ kiểm 1 dòng con loại 내 업무. Dòng con 협업 업무, task con, quyền sửa/chỉ xem trong chi tiết chưa kiểm.",
  ["C016_01_task_detail.png"], "TC_FUP_016"),
 ("017", "후속조치 등록", "Đăng ký công việc sau họp", BLK,
  "Chưa chạy lần này: tạo task TMS thật, bạn chọn chế độ chỉ đọc.",
  "Sheet vòng 2 (27/11): PASS.", [], None),
 ("018", "후속조치 등록 취소", "Hủy đăng ký việc sau họp", BLK,
  "Chưa chạy lần này: phụ thuộc ca 017 (cần mở form đăng ký).",
  "Sheet vòng 1 (24/11): PASS.", [], None),
 ("019", "목록에서 업무 상태 변경", "Đổi trạng thái ngay trên danh sách", BLK,
  "Bước 2 (chỉ xem) quan sát khớp kỳ vọng: qatest02 (USER) có 6/8 dòng con chỉ hiện badge, 2/8 có dropdown. Bước 1 (đổi trạng thái thật) chưa chạy.",
  "Bước 1 ghi dữ liệu nên chờ bạn cho phép (tiền tố [QA-AI]). Sheet vòng 1: PASS.",
  [ROLE_DIR + "/roles_QATEST02.png"], None),
 ("020", "회의록 / 업무 조회 권한", "Quyền xem cuộc họp và việc sau họp", BLK,
  "Chưa chạy: cần dựng quyền (user A không có quyền xem biên bản X; xem được Y nhưng không xem được việc Z).",
  "Phải thiết lập quyền thủ công trên hệ thống. Câu hỏi PM: số \"N건\" của cuộc họp Y có tính Z không?", [], None),
 ("021", "역할별 조회 범위 (사용자)", "Phạm vi xem theo vai trò — user thường", CHK,
  "hien (USER): thấy 32 cuộc họp; trong 6 dòng con chỉ đổi được trạng thái ở 4 dòng (2 dòng chỉ badge).",
  "Dòng 3 trong testcase vẫn ghi \"???\" (chưa có kỳ vọng). Quyền comment / sửa nội dung / file chưa kiểm.",
  [ROLE_DIR + "/roles_HIEN.png"], None),
 ("022", "역할별 조회 범위 (관리자)", "Phạm vi xem theo vai trò — Admin", CHK,
  "trang (ADMIN, tên hiển thị 유진): thấy 1 cuộc họp, 0 việc sau họp.",
  "Phạm vi quản lý của Admin chờ trang Phân quyền (Q&A #29) → chưa kết luận.",
  [ROLE_DIR + "/roles_TRANG.png"], None),
 ("023", "역할별 조회 범위 (시스템관리자)", "Phạm vi xem theo vai trò — System Admin", OK,
  "hoangnhat (SYSTEM_ADMIN): thấy 39 cuộc họp (user thường 32); cả 10 dòng con đều có dropdown đổi trạng thái.",
  "Đạt ở mức quan sát hiển thị; chưa đối chiếu với tổng số thực trong CSDL và chưa thực sự đổi trạng thái việc của người khác.",
  [ROLE_DIR + "/roles_HOANGNHAT.png"], None),
 ("024", "직접 수정 / 삭제 미제공", "Không có chức năng sửa/xóa trực tiếp", OK,
  "Bước 1: màn không có nút sửa/xóa cuộc họp hay việc sau họp.",
  "Bước 2–3 (xóa task ở TMS, xóa biên bản ở IWS rồi tra cứu lại) ghi dữ liệu → chưa chạy. Sheet vòng 1 đã ghi: IWS không có chức năng xóa biên bản.",
  [], "TC_FUP_024"),
 ("025", "요약 카드 집계", "Số liệu thẻ tóm tắt", CHK,
  "참여 회의 32 = 총 32건. Thẻ 후속조치 업무 khớp số dòng con với hien (6 = 6) nhưng lệch với hoangnhat (thẻ 9, dòng con 10) và qatest02 (thẻ 7, dòng con 8).",
  "Có thể thẻ đếm theo task duy nhất còn bảng đếm theo dòng (task gắn 2 cuộc họp), hoặc là lỗi. Spec chưa định nghĩa cách tính → hỏi PM.",
  [], "TC_FUP_025"),
]

cnt = {k: sum(1 for c in C if c[3] == k) for k in (OK, FAIL, CHK, BLK)}


def img(p):
    p = p if p.startswith("../") else "../screenshots/" + p
    return quote(p, safe="/")


def video_block(tc):
    if not has_video or not tc or tc not in res:
        return ""
    r = res[tc]
    s, e = r["video_start_s"], r["video_end_s"]
    return (f'<p class="vid">▶ Video đoạn này: {s:.0f}s – {e:.0f}s '
            f'(file video/full_run.webm)</p>'
            f'<video controls preload="none" src="../video/full_run.webm#t={s:.1f},{e:.1f}"></video>')


rows = []
detail = []
for (cid, kr, vi, st, actual, note, imgs, vtc) in C:
    rows.append(f'<tr><td><a href="#c{cid}">TC_FUP_{cid}</a></td><td>{E(kr)}<br><span class="sub">{E(vi)}</span></td>'
                f'<td><span class="b {CLS[st]}">{st} ({VI[st]})</span></td><td>{E(note[:110] + ("…" if len(note) > 110 else ""))}</td></tr>')
    pics = "".join(f'<a href="{img(p)}" target="_blank"><img loading="lazy" src="{img(p)}" alt="{E(p)}"><span>{E(os.path.basename(p))}</span></a>' for p in imgs)
    raw = ""
    if vtc and vtc in res:
        r = {k: v for k, v in res[vtc].items() if k not in ("video_start_s", "video_end_s")}
        raw = f'<details><summary>Dữ liệu thô từ script</summary><pre>{E(json.dumps(r, ensure_ascii=False, indent=1))}</pre></details>'
    detail.append(f'''<section class="case" id="c{cid}">
<h3>TC_FUP_{cid} · {E(kr)} <span class="sub">({E(vi)})</span> <span class="b {CLS[st]}">{st} ({VI[st]})</span></h3>
<p><b>Thực tế:</b> {E(actual)}</p>
{f"<p><b>Ghi chú / nguồn:</b> {E(note)}</p>" if note else ""}
{f'<div class="shots">{pics}</div>' if pics else '<p class="sub">Không có ảnh riêng — số liệu đọc trực tiếp từ DOM/API của trang.</p>'}
{video_block(vtc)}
{raw}
</section>''')

extra = [
 ("Figma", "Node Figma được cấp (660:23369) là màn 팀 현황, không phải 회의 후속조치", "기준 확인", "Mọi điểm \"Figma\" trong báo cáo (vị trí 총 N건, thứ tự 보류/반려) lấy từ ghi chú Sheet, chưa tự đối chiếu. Cần link node đúng."),
 ("Nhãn loại", "Màn hiện 회의 / 임원회의, testcase ghi 일반 / 임원", "기준 확인", "Đã nêu ở Sheet vòng 2; chờ PM chốt nhãn."),
 ("Thẻ tóm tắt", "후속조치 업무 lệch số dòng con: hoangnhat 9 vs 10, qatest02 7 vs 8 (hien 6 = 6)", "기준 확인", "Chưa có định nghĩa cách đếm; có thể đếm task duy nhất hoặc là lỗi."),
 ("Page size", "API cuộn vô hạn dùng size=10, spec là 20", "실패", "Xem TC_FUP_013."),
 ("Tiêu đề popover", "\"참석자 (3)명\" thay vì \"참석자 3명\"", "실패", "Xem TC_FUP_011."),
 ("Dropdown trạng thái", "Thứ tự 보류 trước 반려", "기준 확인", "Sheet vòng 1: Figma là 반려 → 보류."),
]
extra_rows = "".join(f'<tr><td>{E(a)}</td><td>{E(b)}</td><td><span class="b {CLS[c]}">{c} ({VI[c]})</span></td><td>{E(d)}</td></tr>' for a, b, c, d in extra)

roles_rows = ""
for acc in ("HIEN", "QATEST02", "TRANG", "HOANGNHAT"):
    r = roles.get(acc, {})
    me = r.get("me") or {}
    roles_rows += (f'<tr><td>{acc.lower()}</td><td>{E(str(me.get("role", "?")))}</td><td>{r.get("total", "?")}</td>'
               f'<td>{r.get("cards", {}).get("후속조치 업무", "?")}</td><td>{r.get("children", "?")}</td>'
               f'<td>{r.get("children_with_status_dropdown", "?")}</td><td>{r.get("children_readonly_badge", "?")}</td></tr>')

doc = f'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HSERP-1128 Việc sau cuộc họp — Báo cáo QA (NHÁP)</title>
<style>
:root{{--bg:#fff;--fg:#1c2430;--mut:#5b6678;--line:#e3e7ee;--card:#f6f8fb;--ok:#0f7b3f;--okb:#e3f5ea;--fail:#b4231a;--failb:#fdeceb;--chk:#8a5a00;--chkb:#fff3d6;--blk:#4a5568;--blkb:#e9edf3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#12161c;--fg:#e8ecf2;--mut:#98a3b5;--line:#2a323d;--card:#1a2029;--ok:#5fd18b;--okb:#13301f;--fail:#ff8f86;--failb:#3a1a18;--chk:#f2c660;--chkb:#3a2d0c;--blk:#b4bfd0;--blkb:#252c37}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 system-ui,"Segoe UI","Malgun Gothic",sans-serif}}
main{{max-width:1040px;margin:0 auto;padding:24px 16px 64px}}
h1{{font-size:24px;margin:0 0 6px}}h2{{font-size:19px;margin:36px 0 12px;border-bottom:1px solid var(--line);padding-bottom:6px}}h3{{font-size:16px;margin:0 0 8px}}
.draft{{background:var(--chkb);color:var(--chk);border:1px solid var(--chk);border-radius:8px;padding:10px 14px;margin:12px 0}}
.sub{{color:var(--mut);font-weight:400;font-size:13px}}
.meta{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px;margin:14px 0}}.meta div{{background:var(--card);border-radius:8px;padding:8px 12px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}}.tile{{background:var(--card);border-radius:10px;padding:12px;text-align:center}}.tile b{{display:block;font-size:28px}}
.b{{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}}
.ok{{background:var(--okb);color:var(--ok)}}.fail{{background:var(--failb);color:var(--fail)}}.chk{{background:var(--chkb);color:var(--chk)}}.blk{{background:var(--blkb);color:var(--blk)}}
table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}}th{{color:var(--mut);font-weight:600}}
.tw{{overflow-x:auto}}
.case{{background:var(--card);border-radius:10px;padding:14px 16px;margin:14px 0}}
.shots{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;margin:10px 0}}.shots a{{display:block;color:var(--mut);font-size:12px;text-decoration:none}}.shots img{{width:100%;border:1px solid var(--line);border-radius:6px;display:block}}
video{{width:100%;max-width:720px;border-radius:8px;background:#000}}.vid{{margin:8px 0 4px;color:var(--mut);font-size:13px}}
pre{{overflow:auto;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:8px;font-size:12px}}a{{color:#2563c9}}
</style></head><body><main>
<h1>HSERP-1128 회의 후속 조치 (Việc sau cuộc họp) — Kết quả QA ngày 28/11/2026</h1>
<div class="draft"><b>BẢN NHÁP — chờ duyệt.</b> Chưa publish, chưa ghi vào Sheet hay Jira, chưa đổi trạng thái Jira. Sau khi duyệt mới publish bản có đầy đủ ảnh và video.</div>
<p>Phạm vi: web TMS/IWS môi trường Test, Round 3 (chạy lại toàn bộ 25 ca). 18 ca chạy tự động bằng Playwright, 4 ca quan sát theo vai trò, 3 ca chưa chạy (chờ cho phép ghi dữ liệu / dựng quyền). <b>Chỉ đọc — không tạo, sửa hay xóa dữ liệu nào.</b></p>
<div class="meta">
<div><b>Jira</b><br><a href="https://specom-inc-vn.atlassian.net/browse/HSERP-1128">HSERP-1128</a> · trạng thái CYCLE 1</div>
<div><b>Epic</b><br>HSERP-1117 TMS/IWS 개발</div>
<div><b>Testcase</b><br>Google Sheet, tab "HSERP- 1128 (011)" (25 ca)</div>
<div><b>Figma</b><br>file TMS-IWS — node 660:23369 là màn 팀 현황 (chưa đối chiếu được)</div>
<div><b>Tài khoản</b><br>hien (USER) — chính; trang (ADMIN), hoangnhat (SYSTEM_ADMIN), qatest02 (USER) — chỉ xem</div>
<div><b>Người test</b><br>Hoang Hien (히엔)</div>
</div>

<h2>Tổng quan</h2>
<div class="tiles">
<div class="tile"><b>25</b>ca</div>
<div class="tile"><b style="color:var(--ok)">{cnt[OK]}</b>통과 (đạt)</div>
<div class="tile"><b style="color:var(--fail)">{cnt[FAIL]}</b>실패 (lỗi)</div>
<div class="tile"><b style="color:var(--chk)">{cnt[CHK]}</b>기준 확인 (cần xác nhận tiêu chí)</div>
<div class="tile"><b style="color:var(--blk)">{cnt[BLK]}</b>차단 (bị chặn)</div>
</div>
<p class="sub">Lỗi thật cần báo dev: TC_FUP_011 (tiêu đề popover), TC_FUP_013 (page size 10 thay vì 20).</p>

<h2>Bảng tóm tắt</h2>
<div class="tw"><table><thead><tr><th>Ca</th><th>Nội dung</th><th>Kết quả</th><th>Ghi chú ngắn</th></tr></thead><tbody>
{"".join(rows)}
</tbody></table></div>

<h2>Chi tiết từng ca</h2>
{"".join(detail)}

<h2>Quan sát theo vai trò (cho ca 019 bước 2, 021, 022, 023)</h2>
<div class="tw"><table><thead><tr><th>Tài khoản</th><th>Vai trò</th><th>Cuộc họp</th><th>Thẻ 후속조치 업무</th><th>Dòng con</th><th>Có dropdown</th><th>Chỉ badge</th></tr></thead><tbody>{roles_rows}</tbody></table></div>
<p class="sub">Tuần 23–29/11/2026. Chỉ đọc, không bấm đổi trạng thái.</p>

<h2>Kiểm tra thêm</h2>
<div class="tw"><table><thead><tr><th>Mục</th><th>Nội dung</th><th>Kết quả</th><th>Chi tiết</th></tr></thead><tbody>{extra_rows}</tbody></table></div>

<h2>Dữ liệu &amp; bước tiếp</h2>
<ul>
<li><b>Dữ liệu đã tạo/sửa/xóa:</b> không có (chế độ chỉ đọc; không có task [QA-AI] nào được tạo).</li>
<li><b>Chờ PM:</b> nhãn loại cuộc họp (회의/임원회의 hay 일반/임원); cách tính thẻ 후속조치 업무; lọc theo trạng thái thì dòng con hiện tất cả hay chỉ task khớp; phạm vi Admin (Q&amp;A #29); số "N건" khi có việc không đủ quyền xem.</li>
<li><b>Cần bạn cung cấp:</b> link Figma đúng cho màn 회의 후속조치.</li>
<li><b>Cần bạn cho phép nếu muốn chạy tiếp:</b> ca 017, 018, 019 bước 1, 024 bước 2–3 (ghi dữ liệu, tiền tố [QA-AI]); ca 020 (dựng quyền).</li>
<li><b>Đề xuất báo dev:</b> TC_FUP_011, TC_FUP_013 (và TC_FUP_001 sau khi đối chiếu Figma đúng).</li>
<li><b>Chưa làm:</b> ghi kết quả vào Sheet, comment Jira, publish báo cáo — chờ bạn duyệt bản nháp.</li>
</ul>
</main></body></html>'''
io.open(OUT, "w", encoding="utf-8").write(doc)
print("written ok", cnt)
