# TMS/IWS QA — Tổng hợp quy trình, cách dùng, kết quả, cấu hình

Cập nhật: 2026-11-29 (sau lượt chạy thử 10:40, đợt sửa lỗi và lượt kiểm chứng 12:05 cùng ngày). Chi tiết gốc: `CLAUDE.md`, `docs/QUY_TRINH_BATCH.md`, `docs/HUONG_DAN_TMS.md`, `batch/README.md`.
Không có mật khẩu/token trong file này.

---

## 1. Quy trình tổng

```
Google Sheet testcase (mỗi ticket 1 tab; link trong QA_SHEET_URL)
   │ ① batch/sheet_sync.py đọc Sheet (OAuth, chỉ đọc, không tốn token) → screens/<ticket>/evidence/testcases.json
   ▼
Script Playwright   screens/HSERP-NNNN/test_hserpNNNN.py     (chưa có → ② Claude chạy ngầm sinh, bạn duyệt y/n)
   │ tự đăng nhập bằng .env, mặc định CHỈ ĐỌC, ghi results.json + ảnh (+ video, trace)
   ▼
batch/run_batch.py  (Task Scheduler 18:00 / 04:00, hoặc chạy tay)   ── đọc batch/KE_HOACH_CHAY.txt
   ├─► Slack DM: bắt đầu · mỗi giờ · từng màn · tổng kết · câu hỏi từng ca
   ├─► Báo cáo HTML: Claude chạy ngầm (claude -p) viết analysis.json → build_report.py dựng report.html
   ├─► Hỏi y/n trên Slack → (y) upload Drive + ghi Google Sheet
   └─► batch/runs/LATEST.md, NHAT_KY.csv; dọn video/trace > 14 ngày
Theo dõi: web http://localhost:8766 (batch/monitor_server.py)
```

Nguyên tắc bất biến: mặc định chỉ đọc (ghi dữ liệu web test chỉ với `--allow-create`, tiền tố `[QA-AI]`) · Slack chỉ DM cho chính bạn · ghi Jira/gửi người khác luôn soạn nháp chờ xác nhận · Drive/Sheet chỉ sau khi bạn trả lời `y` · lỗi selector/thiếu dữ liệu là `BLOCKED`, không phải `FAIL` · không in/ghi mật khẩu, token.

---

## 2. Input

| Input | Ở đâu | Ghi chú |
|---|---|---|
| Testcase | Google Sheet `QA_SHEET_URL` (file `Copy of TMS_TESTCASE_HOANG HIEN`), mỗi ticket 1 tab | Header là dòng chứa `Test case ID`, dò tự động |
| Kế hoạch chạy | `batch/KE_HOACH_CHAY.txt` | Mỗi dòng 1 tên tab; xem mục 4 |
| Tài khoản test | `.env`: `<TÊN>_TEST_ID/PW` (hien, trang, hoangnhat, phong, phong2, qatest02) | Mặc định `hien`; không in ra đâu cả |
| Đích upload | `.env`: `QA_DRIVE_FOLDER_URL` (thư mục Drive `TestUploadFile`) | Cần OAuth: `python batch/google_login.py` (một lần) |
| Slack | `.env`: token Slack App, `SLACK_USER_ID` | Thiếu thì batch vẫn chạy, chỉ không nhắn |
| Cấu hình batch | `batch/config.json` | Mục 5 |

---

## 3. Cách dùng

### 3.1 Chạy tay một màn (script)
```powershell
python -X utf8 screens/HSERP-1133/test_hserp1133.py --headless             # tất cả ca tự động
python -X utf8 screens/HSERP-1133/test_hserp1133.py --cases 013,014        # chỉ vài ca
python -X utf8 screens/HSERP-1133/test_hserp1133.py --account TRANG        # đổi tài khoản
python -X utf8 screens/HSERP-1133/test_hserp1133.py --manual-login         # đăng nhập tay
```
`--allow-create` chỉ dùng khi được phép ghi dữ liệu. Luôn dùng `python -X utf8` (tránh lỗi mã hóa tiếng Hàn/Việt).

### 3.2 Làm tay + AI: `/tms-qa-test HSERP-1128`
Đọc Sheet + Jira (kể cả comment PM) + Figma, chạy script nếu có (ca `SKIP` làm tiếp trên giao diện), xác minh bằng API, soạn báo cáo nháp rồi dừng chờ duyệt. Ticket mới nên dùng cách này trước; ca lặp nhiều chuyển thành script (`/tms-new-ticket`).

### 3.3 Chạy batch
```powershell
python -X utf8 batch/run_batch.py --plan-status                     # xem tình trạng từng màn trong kế hoạch
python -X utf8 batch/run_batch.py --slot manual --force             # chạy ngay theo kế hoạch (không chờ giờ)
python -X utf8 batch/run_batch.py --slot manual --force --only "HSERP- 1133 (016)"
python -X utf8 batch/run_batch.py --reset "HSERP- 1133 (016)"       # chạy lại màn từ đầu ở lượt sau
python -X utf8 batch/run_batch.py --prune-only --dry-run            # xem sẽ dọn video/trace nào
python -X utf8 batch/run_batch.py --approve-gen HSERP-1119          # duyệt script sinh tự động (thay cho trả lời y trên Slack)
```
Theo lịch: `TMS_QA_Batch_Evening` 18:00 (khung 18:00–22:00) và `TMS_QA_Batch_Morning` 04:00 (khung 04:00–06:00). Cần máy bật và Windows đang đăng nhập. Cài lại lịch: `powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1`.
Chỉ có hai tác vụ trên trong Task Scheduler (tác vụ thử 10:40 ngày 29/11 đã được xóa).

### 3.4 Web theo dõi batch
```powershell
python batch/monitor_server.py --open        # http://localhost:8766 (cổng khác: --port N)
```
Chỉ `127.0.0.1`, chỉ đọc, tự làm mới 3 giây. Hiện: batch có đang chạy (đọc `batch/.lock` + PID) · lịch Task Scheduler · từng màn trong kế hoạch (trạng thái, số ca, PASS/FAIL/BLOCKED/SKIP, link báo cáo) · **upload Drive / ghi Sheet** (các đề nghị y/n + thanh tiến độ file, đọc `batch/publish_progress.json`) · đuôi log mới nhất.
Link báo cáo cần `python batch/report_server.py` (cổng 8765; batch tự bật khi gửi link Slack).

### 3.5 Trả lời trên Slack (trong thread của tin hỏi)
| Tin | Bạn gõ | Kết quả |
|---|---|---|
| `❓ [C-021] … ca bị chặn (BLOCKED)` (nêu rõ ca nào, vì sao, tài khoản, lệnh test tay) | `t` / thông tin / `b` / `d` | `t` = test tay, không chạy lại ca · thông tin = ca chạy lại lượt sau · `b` = bỏ qua ca · `d` = dừng ticket |
| `❓ Script đã sinh xong, dùng không?` | `y` / `n` / góp ý | `y` = chạy chính thức từ lượt sau · `n` = làm tay · góp ý = Claude sửa rồi hỏi lại |
| `📤 đưa lên Drive và cập nhật Sheet?` | `y` / `n` | `y` = upload + ghi Sheet · không trả lời = không làm gì |

Chỉ nhận cả tin đúng `y`/`n`/`b`/`d` từ đúng `SLACK_USER_ID`.

---

## 4. File kế hoạch `batch/KE_HOACH_CHAY.txt`

Mỗi dòng một tên tab đúng như trong Sheet; thứ tự dòng = thứ tự chạy.

| Viết | Nghĩa |
|---|---|
| `HSERP- 1133 (016)` | chạy màn này |
| `# …` | chú thích / tắt màn |
| `! HSERP- 1128 (011)` | chạy lại từ đầu một lần |
| `HSERP- 1137 (020) \| ca=001,006` | chỉ vài ca |
| `HSERP- 1137 (020) \| lặp` | xong vẫn chạy lại mỗi khung giờ |
| `HSERP- 1140 (023) \| acc=HOANGNHAT` | chạy màn này bằng tài khoản khác trong `.env` (thắng `account` trong `config.json`) |

Trạng thái ghi cuối dòng: `XONG` (bỏ qua) · `CHẠY DỞ` (chạy tiếp ca còn thiếu) · `LỖI` (thử lại) · `THIẾU SCRIPT` · `ĐANG SINH SCRIPT` · `CHỜ DUYỆT SCRIPT` · `CHỜ SINH SCRIPT` (đã đủ số màn sinh trong lượt) · `LỖI SINH SCRIPT` · `SCRIPT BỊ TỪ CHỐI`. Tiến độ thật ở `batch/plan_state.json`.
Lưu ý: ticket suy ra từ số trong tên tab, nên hai tab cùng số ticket (vd `1137 (020)` và `1137 (022)`) bị lẫn tiến độ; tab không có số (GNB, SNB, Common) không xử lý được; tab gộp (`1121 ~ 1124`) coi như ticket đầu.

Hiện tại (29/11): bật `1133 (016)`, `1132 (015)`, `1137 (020)`, `1119 (002)`, `1142 (025)`; các tab khác đã bị `#` (bạn sửa tay).

---

## 5. Cấu hình (`batch/config.json` và `.env`)

| Khóa | Giá trị hiện tại | Ý nghĩa |
|---|---|---|
| `account` | `HIEN` | tài khoản test mặc định |
| `windows` | `18:00-22:00`, `04:00-06:00` | khung giờ cho phép (`--force` bỏ qua) |
| `job_timeout_min` | 60 | tối đa mỗi job |
| `slack` | enabled; heartbeat 60 phút; ask_timeout 30 phút | DM, báo tiến độ, chờ trả lời |
| `plan` | enabled, `batch/KE_HOACH_CHAY.txt` | chế độ kế hoạch |
| `retention` | 14 ngày; thư mục `video`, `trace`, `_video` | tự dọn (giữ lại bằng file `.keep`) |
| `publish.round_column` | `Round 3` | cột Round ghi PASS/FAIL (tab chưa có cột → bỏ qua Round) |
| `report` | enabled; `when: on_change`; **`max_turns: 15`** (giữ nguyên theo quyết định của bạn); `max_images: 6`; `timeout_min: 25` | báo cáo do Claude chạy ngầm viết |
| `gen` | enabled; `max_screens_per_run: 1`; `max_questions: 8`; `max_turns: 80`; `timeout_min: 60` | tự sinh script cho tab chưa có |
| `report_server` | enabled, cổng 8765 | máy chủ link báo cáo |
| `jobs[]` | khối riêng từng ticket (`script`, `args`, `results_glob`, `enabled`) | ưu tiên hơn suy luận từ kế hoạch; không đưa `--allow-create` vào `args` |

`.env` (không chia sẻ, nằm trong OneDrive — nên chuyển ra ngoài): tài khoản test, token Slack, `SLACK_USER_ID`, `QA_SHEET_URL`, `QA_DRIVE_FOLDER_URL`; tùy chọn `GOOGLE_OAUTH_CLIENT_FILE`, `GOOGLE_TOKEN_FILE` (mặc định `%USERPROFILE%\.tms_qa\`).

---

## 6. Output

Mỗi lần chạy, một thư mục lượt chạy:
- Cấu trúc mới: `screens/<ticket>/evidence/runs/<ngày_giờ>_auto/{screenshots,video,data,trace,report}/` (1128).
- Cấu trúc cũ: `screens/<ticket>/evidence/auto_<ngày>_<giờ>/` (1120, 1132, 1133, 1137): ảnh và `results.json` nằm ngay trong thư mục, không có video.

| File | Nội dung |
|---|---|
| `results.json` (hoặc `data/results.json`) | `{"results":[{"tc","name","status","note",...}]}` — PASS / FAIL / BLOCKED / SKIP |
| `progress.json` | tiến độ sau mỗi ca (chạy tiếp được nếu ngắt) |
| `*.png`, `video/full_run.webm`, `trace.zip` | bằng chứng |
| `report/merged_results.json`, `analysis.json`, `report.html`, `claude_usage.json` | báo cáo và token đo thật |

**Upload Drive chỉ gồm ẢNH và VIDEO** (`.png .jpg .jpeg .gif .webp .bmp .webm .mp4 .mov .mkv`; danh sách `MEDIA_EXT` trong `batch/publish_evidence.py`). `results.json`, trace, báo cáo HTML, log không được đưa lên Drive. Nếu một lượt chạy không có ảnh/video nào thì thư mục Drive của lượt đó không được tạo và link `Evidence` trên Sheet sẽ trống.

**Cột ghi lên Google Sheet** (chỉ khi bạn trả lời `y`; `publish_evidence.py`): `Round 3` (PASS/FAIL, bỏ qua nếu tab chưa có cột) · `Actual Result` (chỉ ca FAIL/BLOCKED) · `Evidence` (link thư mục Drive, ca PASS/FAIL/BLOCKED) · `Executed date` (YYYY.MM.DD, ca PASS/FAIL/BLOCKED). Không ghi đè ô đã có chữ; không đụng Round 1/2, Note, TYPE; ca SKIP không ghi.

Ngoài ra: `batch/runs/<lượt>/{summary.md,summary.json,job_<ticket>.log}`, `batch/runs/LATEST.md`, `NHAT_KY.csv`, `batch/plan_state.json`, `batch/publish_state.json`, `batch/publish_progress.json`.
Mã thoát của script: `1` nếu có FAIL hoặc BLOCKED, ngược lại `0`.

---

## 7. Ví dụ cụ thể: lượt chạy thử 10:40 ngày 29/11/2026

Lệnh (Task Scheduler): `run_batch.py --slot manual --force`, kế hoạch gồm 1133, 1132, 1137, 1119, 1142.

| Màn | PASS | FAIL | BLOCKED | SKIP | Thời gian | Ghi chú |
|---|---|---|---|---|---|---|
| HSERP-1133 (회의록 관리) | 7 | 1 | 4 | 31 | 1,6 phút | FAIL ca 019; BLOCKED 002, 003, 013, 018 |
| HSERP-1132 (임원회의 보고) | 3 | 1 | 4 | 53 | 1,2 phút | FAIL ca 007; BLOCKED 003, 006, 011, 052 |
| HSERP-1137 (주요 일정) | 13 | 0 | 1 | 21 | 12,3 phút | BLOCKED ca 014 |
| HSERP-1119 (002) | — | — | — | — | — | Claude sinh script: 12 ca tự động (chạy thử PASS 11, BLOCKED 1), 14 ca làm tay, 2 ca chờ trả lời → **CHỜ DUYỆT SCRIPT** |
| HSERP-1142 (025) | — | — | — | — | — | CHỜ SINH SCRIPT (lượt sau) |

Báo cáo phân tích (Claude): 1133: pass 4 · part 6 · diff 2 · man 31 (2 điểm cần xử lý) · 1132: pass 1 · part 6 · diff 1 · man 53 (1 điểm) · 1137: pass 5 · part 9 · man 21. Không có ca nào xếp `fail`/`sus`. Link: `http://localhost:8765/HSERP-1133/evidence/auto_20261129_1240/report/report.html` (tương tự 1132: `auto_20261129_1242`, 1137: `auto_20261129_1244`).
Nguyên tắc đọc: FAIL phải chạy lại đúng ca bằng tay trước khi coi là lỗi thật; BLOCKED là lỗi script/thiếu dữ liệu.

Kết quả ghi lên Google Sheet và Drive (sau khi bạn trả lời `y`, đã chạy lại đúng thư mục sau khi sửa lỗi):

| Màn | File lên Drive | Sheet: ca được cập nhật | Evidence | Executed date | Actual Result |
|---|---|---|---|---|---|
| 1133 | 8 | 12 | 12 | 12 | 6 |
| 1132 | 5 | 8 | 8 | 8 | 5 |
| 1137 | 15 | 14 | 14 | 14 | 1 |

Cột `Round 3` chưa có ở các tab này nên PASS/FAIL chưa được ghi (thêm cột `Round 3` rồi mới ghi được). Ô đã có chữ không bị ghi đè. Ví dụ ô ghi: `Actual Result = [QA-AI 2026-11-29] BLOCKED — Sắp xếp ngày họp mới nhất`, `Executed date = 2026.11.29`.
Drive nhận theo cấu trúc `<thư mục đích>/<ticket>/<lần chạy>/…`. Các thư mục sai cấp `<ticket>/evidence/` do lượt chạy cũ còn trên Drive, chưa xóa (bạn tự xóa nếu muốn).

---

## 8. Các lỗi đã sửa trong source (29/11/2026)

| # | Lỗi | Hậu quả | Sửa ở |
|---|---|---|---|
| 1 | Thư mục lượt chạy tính theo `runs/<lượt>/data/results.json` (lên 2 cấp); script cấu trúc cũ `auto_*/results.json` bị lấy nhầm cả thư mục `evidence` | Báo cáo rỗng; upload Drive sai cấp; **ghi Sheet 0 ca nhưng vẫn báo "xong"** | `batch/run_batch.py`: hàm mới `run_dir_from_file()`, `run_dir_of()` dùng lại hàm này; bảng tóm tắt lượt dùng hàm này |
| 2 | Ghi Sheet 0 ca vẫn đánh dấu `done` | Không phát hiện được | `run_batch.py` `process_publish()`: 0 ca cập nhật → báo lỗi rõ + Slack |
| 3 | Ghép kết quả không đọc `results.json` của cấu trúc cũ | `merged_results.json` rỗng → Claude nhận 0 ca | `batch/report_gen.py` `merge_runs()` |
| 4 | **Claude chạy ngầm không đọc/ghi được đường dẫn có chữ "Tài liệu"** (viết lại sang dạng Unicode NFC khác dạng NFD của thư mục thật; ghi `analysis.json` ra thư mục "Tài liệu" song sinh) | Báo cáo AI luôn thất bại ("Claude không ghi được file phân tích hợp lệ") | `report_gen.py` `generate()`: chạy Claude trong **thư mục tạm thuần ASCII**, chép đầu vào vào đó, rồi chép `analysis.json` về |
| 5 | `build_report.py` tìm ảnh trong `screenshots/` và tính gốc dự án theo độ sâu cấu trúc mới | Báo cáo không có ảnh với cấu trúc cũ | `batch/build_report.py`: fallback ảnh ngay trong thư mục lượt chạy; gốc dự án tìm theo tên thư mục `screens` |
| 6 | Thư mục `evidence` của ticket tính theo độ sâu | Không tìm thấy `testcases.json` | `report_gen.py`: tìm ancestor tên `evidence` |
| 7 | Prompt báo cáo không nói Claude không có Bash | Claude thử Bash, bị từ chối, mất lượt | `batch/report_prompt.md`: thêm dòng "chỉ có Read/Glob/Grep/Write" |
| 8 | Web theo dõi không biết tiến độ upload Drive/Sheet | — | `publish_evidence.py` `upload(..., progress=)`, `run_batch.py` ghi `batch/publish_progress.json`; `monitor_server.py` + `monitor_page.html` hiển thị |

Mới thêm: `batch/monitor_server.py`, `batch/monitor_page.html`; `testcases.json` đọc từ Sheet cho 1132/1133/1137 (`batch/sheet_sync.py`).

---

## 8b. Test tự động

```powershell
python -m pytest tests -q          # 33 test, chạy dưới 1 giây, không gọi mạng/Slack/Google/Claude
```
`tests/test_batch_core.py` kiểm tra: thư mục lượt chạy (cả cấu trúc mới `runs/<lượt>/data/` và cũ `auto_*/`), ghép kết quả báo cáo, dữ liệu ghi Sheet (`build_updates`, `plan_sheet_writes`: không ghi đè ô có chữ, thiếu cột Round, mã ca không có trong Sheet, thiếu header/cột), chỉ upload ảnh/video, parse `y`/`n` (chỉ khớp cả tin), cú pháp file kế hoạch, suy ra mã ticket từ tên tab (kèm giới hạn đã biết: hai tab cùng số ticket). Đã thử đột biến: đưa lại lỗi "luôn lên 2 cấp thư mục" thì `test_run_dir_legacy_structure` fail.

## 9. Chưa kiểm chứng / việc còn lại

- **Đã chạy lại chuỗi với mã đã sửa (29/11 12:05, HSERP-1133, `--only`):** chạy script → ghép đủ 43/43 ca → Claude viết phân tích (7 lượt, pass 5 · part 6 · diff 1 · man 31) → `report.html` có 10 ảnh. Chưa chạy lại toàn bộ kế hoạch; bước upload Drive/Sheet bằng mã mới (lọc chỉ ảnh/video) chưa chạy thật (đã kiểm bằng `collect_files`).
- `batch/script_gen.py`: kiểm tra thực tế — script/file sinh cho HSERP-1119 nằm đúng thư mục thật, không có file lạc ở thư mục "Tài liệu" song sinh (khác với báo cáo, gen chạy với `cwd` = thư mục gốc dự án và vẫn ghi đúng chỗ). Vẫn nên chuyển dự án ra đường dẫn ASCII để loại hẳn rủi ro.
- Báo cáo mới của 1132/1133/1137 **chưa upload Drive** (cần bạn đồng ý riêng); báo cáo không có video vì cấu trúc cũ không quay video.
- Thiếu cột `Round 3` trên các tab; thư mục Drive sai cấp từ lượt cũ chưa xóa.
- HSERP-1119: chờ bạn trả lời `y`/`n` trên Slack (và 2 câu hỏi ca); HSERP-1142: chờ lượt sau.
- Bốn script 1120/1132/1133/1137 là bản nháp (nhiều SKIP/BLOCKED); chưa chạy lại 1120.
- `.env` (mật khẩu test + token Slack) vẫn nằm trong OneDrive.
- OneDrive có 2 thư mục "Tài liệu" (NFC/NFD): công cụ Read có thể báo "không tồn tại" dù Bash đọc được; thư mục dự án thật là bản có `CLAUDE.md`.
- Token Claude cho báo cáo: lần chạy thành công khoảng 0,3 USD mỗi màn; hôm nay tổng khoảng 1,5 USD gồm các lần thử hỏng.
