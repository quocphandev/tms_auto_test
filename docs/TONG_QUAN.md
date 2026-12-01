# TMS/IWS QA tự động — Tổng quan: chạy tay, chạy batch, cấu hình, luồng và input/output

Cập nhật: 30/11/2026. Đây là file **đọc đầu tiên**. Chi tiết từng phần: `docs/HUONG_DAN.md` (từng bước cho người mới), `docs/QUY_TRINH_BATCH.md` (batch), `docs/CAU_TRUC_THU_MUC.md` (thư mục), `docs/CAI_DAT_KET_NOI.md` (Slack, Google). Quy tắc bắt buộc: `CLAUDE.md`. Không có mật khẩu/token trong file này.

---

## 1. Bức tranh tổng

Bộ công cụ test **web TMS/IWS** (môi trường Test, `https://d36zje9iki0bfb.cloudfront.net`) bằng Playwright (Python). Có hai cách dùng, cùng một bộ script và cùng một cách ghi kết quả:

| | **Chạy tay** (bạn ngồi cạnh, có Claude Code) | **Chạy batch** (tự động theo lịch hoặc chạy ngay) |
|---|---|---|
| Dùng khi | Ticket mới, điều tra lỗi, test từng ca, cần bằng chứng đẹp (khoanh đỏ, con trỏ) | Chạy lại cả bộ test mỗi tối/sáng, theo dõi hồi quy |
| Lệnh | `/tms-qa-run`, `/tms-publish` (và script trực tiếp) | `python batch/run_batch.py` hoặc Task Scheduler |
| Ai quyết | Bạn duyệt trước khi upload/ghi Sheet | Batch tự quyết, hỏi bạn `y`/`n` qua Slack trước khi upload |
| Ca không giải quyết được | Bạn hỏi/làm tay | **SKIP kèm lý do** (không hỏi) |

Nguyên tắc bất biến: mặc định **chỉ đọc** trên web test (ghi dữ liệu chỉ với `--allow-create`, chỉ mục có tiền tố `[QA-AI]`) · Slack chỉ DM cho chính bạn · ghi Jira/Slack kênh luôn soạn nháp chờ xác nhận · Drive/Sheet chỉ sau khi bạn đồng ý · lỗi selector/thiếu dữ liệu là `BLOCKED` (không phải `FAIL`), chỗ chưa rõ tiêu chí là `기준 확인` · không in/ghi mật khẩu, token.

### Sơ đồ luồng

```
 INPUT                         XỬ LÝ                                        OUTPUT
 ─────                         ─────                                        ──────
 Google Sheet testcase   ──►  ① đọc tab  ──► screens/<ticket>/evidence/testcases.json
 (mỗi ticket 1 tab)            │  ca chưa rõ? ──► ② Claude tra Jira + Figma (MCP chỉ-đọc) hoặc SKIP
 Jira (mô tả + comment PM)     │
 Figma                         ▼
 KE_HOACH_CHAY.txt  ──────►  ③ script Playwright screens/<ticket>/test_hserpNNNN.py
 (batch) / lệnh (tay)           (chưa có? Claude sinh; tự đăng nhập bằng .env; chạy từng ca)
                                │
                                ▼
                             ④ kết quả từng ca: PASS · FAIL · BLOCKED · SKIP
                                │  BLOCKED → Claude sửa 1 lần → còn lỗi → SKIP
                                ▼
                             ⑤ báo cáo HTML (report.html) ───► screens/<ticket>/evidence/runs/<lượt>/…
                             ⑥ Slack DM (batch) / bạn xem báo cáo (tay)
                                │  bạn trả lời `y` / xác nhận
                                ▼
                             ⑦ upload ảnh/video lên Drive  ──►  Drive: <Tên màn>/<Test case ID>/…
                                ghi kết quả vào Sheet       ──►  Sheet: Role · Round N · Actual Result · Evidence · Note · Executed date · TYPE
```

---

## 2. Cấu hình bắt buộc

### 2.1 Cài đặt một lần
1. Python 3.11+ và: `python -m pip install -r requirements.txt` rồi `python -m playwright install chromium`.
2. Claude Code CLI (`claude`) — batch dùng để viết báo cáo, sinh script, sửa ca BLOCKED.
3. Chạy mọi lệnh Python bằng `python -X utf8 …` (tránh lỗi mã hoá tiếng Hàn/Việt trên Windows).

### 2.2 File `.env` ở thư mục gốc dự án (copy từ `.env.example`, **không commit**)

| Khoá | Bắt buộc? | Ý nghĩa |
|---|---|---|
| `HIEN_TEST_ID`, `HIEN_TEST_PW` | **Có** (tài khoản mặc định) | Tài khoản test. Có thêm `TRANG`, `HOANGNHAT`, `PHONG`, `PHONG2`, `QATEST02` (cùng dạng `<TÊN>_TEST_ID/PW`). Vai trò: hien/phong/qatest02 = 사용자 (user), trang = 관리자 (Admin), hoangnhat = 시스템관리자 (System Admin) |
| `QA_SHEET_URL` | Có (đọc testcase, ghi kết quả) | Link Google Sheet testcase (có mặc định sẵn trong `common/tms_config.py`) |
| `QA_DRIVE_FOLDER_URL` | Chỉ khi upload | Thư mục Drive đích |
| `SLACK_BOT_TOKEN`, `SLACK_USER_ID` | Chỉ khi muốn Slack | Thiếu thì batch vẫn chạy, chỉ không nhắn |
| `TMS_BASE_URL`, `JIRA_SITE`, `JIRA_PROJECT`, `FIGMA_FILE_KEY`, `FIGMA_URL`, `QA_DATA_PREFIX`, `QA_DEFAULT_ACCOUNT`, `QA_TESTER` | Không (có mặc định) | Thông số dự án; `FIGMA_URL` bỏ trống thì Claude tự lấy link Figma từ Jira |
| `GOOGLE_OAUTH_CLIENT_FILE`, `GOOGLE_TOKEN_FILE` | Không | Mặc định `%USERPROFILE%\.tms_qa\oauth-client.json` và `google-token.json` (ngoài OneDrive/ngoài git) |

Xem thử cấu hình đang dùng: `python common/tms_config.py`.

### 2.3 Đăng nhập các dịch vụ (một lần)
- **Google (Sheet + Drive):** đặt file OAuth client vào `%USERPROFILE%\.tms_qa\`, rồi `python batch/google_login.py` (kiểm tra chỉ đọc: `python batch/google_login.py --check`). Cách tạo client: `docs/CAI_DAT_KET_NOI.md`.
- **Slack:** tạo Slack App (quyền `chat:write`, `im:write`, `im:history`), điền token vào `.env` (`docs/CAI_DAT_KET_NOI.md`).
- **Jira + Figma cho Claude ngầm (khuyến nghị):** mở `claude` trên máy chạy batch, gõ `/mcp`, đăng nhập connector **Atlassian** và **Figma**. Chưa đăng nhập thì batch vẫn chạy nhưng ca chưa rõ tiêu chí bị **SKIP**, và Slack cảnh báo một lần. Kiểm tra: `claude mcp list`.

### 2.4 `batch/config.json` — các khoá quan trọng

| Khoá | Mặc định | Ý nghĩa |
|---|---|---|
| `account` | `HIEN` | Tài khoản test mặc định của batch (đổi từng màn bằng `\| acc=TÊN` trong file kế hoạch) |
| `windows` | `18:00-22:00`, `04:00-06:00` | Khung giờ cho phép chạy (`--force` bỏ qua) |
| `job_timeout_min` | 60 | Tối đa mỗi script |
| `plan.rerun_each_run` | `true` | Mỗi lượt chạy lại **từ đầu** mọi màn đã `XONG` |
| `scan.enabled` / `max_new_per_run` / `sync_existing` | `true` / 5 / `true` | Tự quét tab mới của Sheet; đọc lại Sheet cho màn đã có script |
| `gen.enabled` / `auto_approve` / `ask_questions` | `true` / `true` / `false` | Claude sinh script cho màn chưa có; tự dùng nếu chạy thử đạt; không hỏi từng ca |
| `gen.mcp.enabled` | `true` | Cho Claude ngầm đọc Jira/Figma (chỉ tool đọc) |
| `repair.max_passes` | 1 | Số lượt Claude sửa ca BLOCKED trước khi SKIP |
| `conflicts.ask_blocked` | `false` | `true` = hỏi từng ca BLOCKED qua Slack như bản cũ |
| `report.enabled` / `when` | `true` / `on_change` | Claude viết báo cáo sau mỗi màn (chỉ viết lại nếu kết quả đổi) |
| `slack.heartbeat_min` | 60 | Chu kỳ tin báo tiến độ |
| `retention.keep_days` | 14 | Tự xoá video/trace cũ (giữ lại bằng file `.keep` trong thư mục lượt chạy) |

### 2.5 File kế hoạch `batch/KE_HOACH_CHAY.txt`
Mỗi dòng một **tên tab** đúng như trong Sheet (vd `HSERP- 1128 (011)`); thứ tự dòng = thứ tự chạy.

| Viết | Nghĩa |
|---|---|
| `HSERP- 1133 (016)` | Chạy màn này |
| `# HSERP- 1133 (016)` | **Tắt** màn (đừng xoá dòng — batch tự quét Sheet sẽ thêm lại) |
| `! HSERP- 1128 (011)` | Chạy lại từ đầu một lần |
| `… \| ca=001,006` | Chỉ vài ca |
| `… \| lặp` | Chạy lại mỗi khung giờ |
| `… \| acc=HOANGNHAT` | Dùng tài khoản khác cho màn này |

Batch ghi trạng thái cuối dòng: `# [batch] XONG 25/25 · … · PASS 20 FAIL 1 BLOCKED 0`. Tiến độ thật ở `batch/plan_state.json` (cục bộ, không commit).

---

## 3. Chạy tay (đầy đủ)

### 3.1 Chạy script trực tiếp (nhanh nhất)
```powershell
cd screens/HSERP-1128
python -X utf8 test_hserp1128.py                              # tất cả ca tự động, có cửa sổ trình duyệt
python -X utf8 test_hserp1128.py --cases 001,006 --headless   # vài ca, không hiện cửa sổ
python -X utf8 test_hserp1128.py --evidence per-case          # mỗi ca một video + ảnh, có con trỏ và khung đỏ
python -X utf8 test_hserp1128.py --account TRANG              # đổi tài khoản
python -X utf8 test_hserp1128.py --manual-login               # tự đăng nhập tay
python -X utf8 test_hserp1128.py --list-cases                 # in danh sách ca (JSON), không mở trình duyệt
```
Tự đăng nhập bằng `.env`. Chỉ đọc; `--allow-create` chỉ khi được phép ghi dữ liệu `[QA-AI]`. Mã thoát `1` nếu có FAIL/BLOCKED. `--evidence per-case` hiện có ở HSERP-1119, 1128, 1140, 1142.

### 3.2 Quy trình đầy đủ với Claude Code (khuyến nghị cho ticket mới)

**Bước 1 — Chạy và phân tích: `/tms-qa-run <HSERP-xxxx> [ca=001,005 | all] [tên tab] [tài khoản]`**
1. Claude đọc test case từ Sheet → lưu `testcases.json`; đọc Jira (mô tả + **toàn bộ comment**, quy tắc PM thường nằm ở đó); đọc Figma (kiểm đúng node của màn).
2. Chạy script với `--evidence per-case`. Mỗi ca ra: `video/<TC>.webm`, `screenshots/<TC>/<TC>_NN_<nhãn>.png`, `trace/<TC>.zip`.
3. Claude xác minh bằng API/DOM, mở xem ảnh kiểm tra khung đỏ/con trỏ, dựng báo cáo `report/report.html` (link ảnh/video từng ca).
4. **Dừng lại cho bạn duyệt.** Thứ tự tiêu chí PASS/FAIL: comment PM đã chốt > Expected Result trong Sheet > mô tả Jira > Figma.

**Bước 2 — Upload và ghi Sheet: `/tms-publish <HSERP-xxxx> [run=<lần chạy>] [ca=001,005] [round=N]`**
1. Claude chạy **xem trước** (đọc Sheet, chưa ghi gì): thư mục Drive sẽ tạo, số file/dung lượng, bảng từng ô `ghi / GHI ĐÈ / giữ nguyên / bỏ qua`.
2. Bạn đồng ý rõ ràng → chạy lại với `--apply`: upload (`<Tên màn>/<Test case ID>/<lần chạy>_<tên file>`), ghi Sheet.
3. Lệnh gốc: `python batch/publish_sheet.py --ticket HSERP-1128 [--run …] [--cases …] [--round N] [--offline] [--apply]`.

### 3.3 Các lệnh `/tms-…` khác
| Lệnh | Việc |
|---|---|
| `/tms-qa-test` | Bản gốc của `/tms-qa-run` (một video cả màn, không khoanh đỏ) |
| `/tms-new-ticket` | Dựng khung ticket mới (script, thư mục bằng chứng, dòng kế hoạch) |
| `/tms-triage` | Điều tra ca FAIL/BLOCKED (chạy lại, so lượt trước, xác minh), soạn **nháp** Jira |
| `/tms-batch-status` | Xem nhanh tình trạng batch, lịch, câu hỏi Slack đang chờ |
| `/tms-cleanup` | Liệt kê và (sau khi bạn đồng ý) dọn dữ liệu `[QA-AI]` trên web test |

---

## 4. Chạy batch

### 4.1 Tự động (theo lịch)
- Cài lịch: `powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1` → hai tác vụ Windows: `TMS_QA_Batch_Evening` (18:00, khung 18:00–22:00) và `TMS_QA_Batch_Morning` (04:00, khung 04:00–06:00). Gỡ: `batch\uninstall_tasks.ps1`.
- Máy phải **bật và đã đăng nhập Windows**. Hết khung giờ thì dừng, lượt sau chạy tiếp ca dở. Có khoá `batch/.lock` chống chạy chồng.

### 4.2 Thủ công (chạy ngay, không chờ giờ)
```powershell
python -X utf8 batch/run_batch.py --slot manual --force                          # chạy theo kế hoạch
python -X utf8 batch/run_batch.py --slot manual --force --only "HSERP- 1133 (016)"  # chỉ một màn (không tự thêm tab)
python -X utf8 batch/run_batch.py --plan-status                                  # tình trạng từng màn
python -X utf8 batch/run_batch.py --scan-tabs                                    # xem tab mới trong Sheet (không ghi)
python -X utf8 batch/run_batch.py --reset "HSERP- 1133 (016)"                    # xoá tiến độ một màn
python -X utf8 batch/run_batch.py --prune-only --dry-run                         # xem sẽ dọn video/trace nào
python -X utf8 batch/run_batch.py --approve-gen HSERP-1119                       # chỉ khi gen.auto_approve=false
```

### 4.3 Các bước một lượt batch
1. **Khoá + khung giờ** → gửi Slack "bắt đầu" (danh sách màn, chế độ).
2. **Quét Sheet:** tab `HSERP-<số>` mới chưa có trong kế hoạch và chưa bị tắt `#` → tự thêm vào cuối `KE_HOACH_CHAY.txt` (tối đa 5/lượt; bỏ qua tab trùng số ticket). Slack báo tab đã thêm.
3. **Với từng màn** (theo thứ tự dòng):
   - Màn `XONG` ở lượt trước → **đặt lại, chạy từ đầu** (`plan.rerun_each_run`); `CHẠY DỞ` → chạy tiếp ca thiếu.
   - **Đọc Sheet** tab đó → `testcases.json`; ca Expected rỗng/Note "cần xác nhận" gắn cờ `unclear`. Màn đã có script: testcase đổi → Slack báo (script không tự sửa).
   - **Chưa có script:** Claude ngầm phân tích ca `unclear` (Jira + comment + Figma, link Figma tự lấy từ Jira nếu `.env` không có) rồi sinh script, chạy thử từng ca. Không giải quyết được → ca **SKIP + lý do**. Có ca chạy thử ra PASS/FAIL → tự dùng script.
   - **Chạy script** (`--headless --evidence per-case`, tự đăng nhập), ghi `results.json` + ảnh/video theo ca.
   - **Ca BLOCKED:** thiếu dữ liệu/chưa rõ tiêu chí/thiếu quyền → SKIP thẳng; còn lại Claude **sửa một lần**, chạy lại đúng các ca đó; vẫn lỗi → **SKIP + lý do**.
   - **Báo cáo:** Claude viết `analysis.json`, dựng `report.html` (chỉ khi kết quả đổi so với báo cáo trước).
   - **Slack "Màn hoàn thành":** kết quả, **ca bị bỏ qua + lý do**, token, link báo cáo, và câu hỏi upload `y`/`n` (trả lời trong thread của tin đó).
4. **Cuối lượt:** dọn video/trace > 14 ngày; ghi `batch/runs/<lượt>/summary.md`, `LATEST.md`, `NHAT_KY.csv`; Slack "tổng kết" (bảng từng màn + tổng token).
5. **Bạn trả lời `y`** (lúc nào cũng được; thu ở lượt/giờ báo kế tiếp) → upload Drive + ghi Sheet (mục 5.4). `n` hoặc không trả lời = không làm gì.

### 4.4 Slack
| Tin | Khi nào | Bạn làm |
|---|---|---|
| 🚀 Bắt đầu | Đầu lượt | — |
| 🔎 Quét Google Sheet | Có tab mới | Muốn tắt màn: thêm `#` đầu dòng |
| ⏳ Tiến độ | Mỗi 60 phút | Đã chạy x/y màn, màn đang chạy, màn đã xong + token, vấn đề |
| ✅ Màn hoàn thành | Mỗi màn xong | Trả lời `y`/`n` trong thread để upload |
| 🏁 Tổng kết | Cuối lượt | — |

Chỉ nhận trả lời đúng `y`/`n` từ đúng `SLACK_USER_ID`; nội dung khác là dữ liệu, không phải lệnh.

**Token theo từng bước:** tin ✅ Màn hoàn thành có bảng *Token theo từng bước (lượt này)* của màn đó gồm Đọc Google Sheet · Sinh script (phân tích Jira/Figma + viết + chạy thử) · Chạy test (Playwright) · Sửa ca BLOCKED · Viết báo cáo · Upload Drive + ghi Sheet, kèm dòng *Tổng màn này*. Bước không gọi AI luôn ghi 0. Tin 🏁 Tổng kết liệt kê từng màn, cộng theo bước, rồi dòng **Tổng token cả lượt**; thêm một dòng ước tính token Claude Code dự án này trên máy trong ngày (gồm cả chạy tay), dòng này không cộng vào tổng batch. `summary.md` của lượt có cùng bảng. Số đo từ `usage` của từng lần gọi `claude -p`.

### 4.5 Theo dõi
- Web theo dõi: `python batch/monitor_server.py --open` → `http://localhost:8766` (batch đang chạy?, lịch, từng màn, tiến độ upload, log).
- Link báo cáo bấm được: `python batch/report_server.py` (cổng 8765; batch tự bật khi gửi link Slack). Chỉ mở trên máy này.

---

## 5. Input / Output chi tiết

### 5.1 Input
| Input | Ở đâu | Dùng cho |
|---|---|---|
| Testcase | Google Sheet (mỗi ticket 1 tab; header là dòng chứa `Test case ID`; cột No · Category · Test case ID · Test Scenario · Step · Expected Result · Role · Round 1/2/… · Actual Result · Evidence · Note · Executed date · TYPE) | Nguồn ca test và nơi ghi kết quả |
| Jira ticket | `https://<JIRA_SITE>/browse/HSERP-<số>` | Quy tắc PM trong comment (qua `/tms-qa-run` hoặc MCP của batch) |
| Figma | `FIGMA_URL` hoặc link trong Jira | Đối chiếu giao diện |
| Kế hoạch | `batch/KE_HOACH_CHAY.txt` | Màn nào chạy, thứ tự, tuỳ chọn |
| Tài khoản test | `.env` | Đăng nhập web TMS |

### 5.2 Output theo từng lần chạy
`screens/<ticket>/evidence/runs/<YYYY-MM-DD_HHMM>_auto/`
| Thư mục/file | Nội dung |
|---|---|
| `data/results.json` | `{"ticket","run_at","me":{userId,name,role},"results":[{"tc","name","status","note","evidence":[…]}]}` — status: `PASS` · `FAIL` · `BLOCKED` · `SKIP` |
| `data/progress.json` | Tiến độ sau mỗi ca (chạy dở vẫn lấy lại được) |
| `screenshots/<TC>/<TC>_NN_<nhãn>.png` | Ảnh từng bước của ca (khung đỏ + con trỏ khi `--evidence per-case`) |
| `video/<TC>.webm` | Video riêng từng ca (chế độ `full`: một file `full_run.webm`) |
| `trace/<TC>.zip` | Trace Playwright: `npx playwright show-trace <file>` |
| `report/report.html` (+ `analysis.json`, `merged_results.json`, `claude_usage.json`) | Báo cáo, phân tích của Claude, token đã dùng |

Trạng thái ca: **PASS** đạt · **FAIL** lỗi sản phẩm · **BLOCKED** không chạy được (selector/thiếu dữ liệu) · **SKIP** bỏ qua (cần làm tay/ghi dữ liệu, hoặc batch không giải quyết được — kèm lý do) · `기준 확인` = chưa rõ tiêu chí, cần PM.

### 5.3 Output của batch
`batch/runs/<lượt>/{summary.md,summary.json,job_<ticket>.log}` · `batch/runs/LATEST.md` · `batch/runs/NHAT_KY.csv` · `batch/plan_state.json` (tiến độ) · `batch/publish_state.json` (các lời đề nghị upload) · `screens/<ticket>/evidence/gen/` (kết quả Claude sinh script: `cases.json`, `summary.md`). Các file này **không** đưa lên git.

### 5.4 Ghi lên Drive và Sheet
- **Drive:** `<QA_DRIVE_FOLDER_URL>/<Tên màn>/<Test case ID>/<lần chạy>_<tên file>` — chỉ ảnh và video.
- **Sheet** (theo dòng có `Test case ID` khớp):
  | Cột | Giá trị |
  |---|---|
  | `Round N` | `PASS`/`FAIL` vào cột Round **trống kế tiếp** (Round 1 → 2 → 3…); ca BLOCKED/SKIP không ghi Round |
  | `Role` | Tài khoản/vai trò đã dùng, vd `hien (USER)` |
  | `Actual Result` | Chỉ ca FAIL/BLOCKED: lý do |
  | `Evidence` | Mỗi ảnh/video một dòng `<tên file>: <link Drive>` |
  | `Note` | Nguồn/lần chạy, `기준 확인` nếu có |
  | `Executed date` | Ngày **chạy** (`YYYY.MM.DD`) |
  | `TYPE` | Chỉ khi `testcases.json` có `type` |
- **Quy tắc ghi:** ô đã có chữ **giữ nguyên**, trừ khi ca đã có Round trước và kết quả mới **khác** Round trước (PASS↔FAIL) → ghi đè Actual Result/Evidence/Note/Executed date. Kết quả **giống** Round trước (PASS→PASS, FAIL→FAIL) và Evidence đã có → **không upload lại**, chỉ ghi ô Round mới. Publish lại đúng lần vừa ghi → bỏ qua, không ghi Round thừa. Ca SKIP không ghi. Giá trị ghi dạng thô (RAW), không thành công thức.
- ⚠️ Vì batch chạy lại mọi màn mỗi lượt (`rerun_each_run`), mỗi lần trả lời `y` sẽ thêm một cột Round; chỉ trả lời `y` khi thật sự muốn ghi.

---

## 6. Lỗi thường gặp
| Hiện tượng | Cách xử lý |
|---|---|
| Không đăng nhập được | Kiểm `<TÊN>_TEST_ID/PW` trong `.env`; thử `--manual-login` |
| Nhiều ca `BLOCKED` ngay từ đầu | Token hết hạn (~30 phút) hoặc đổi giao diện; chạy lại, xem ảnh trong `screenshots/` |
| Ca chưa rõ bị SKIP hàng loạt | Jira/Figma chưa đăng nhập cho Claude ngầm: `/mcp` trên máy batch; kiểm `claude mcp list` |
| `Chưa đủ cấu hình Google` | Thiếu `QA_DRIVE_FOLDER_URL` hoặc chưa `python batch/google_login.py` |
| Batch không chạy theo giờ | Máy tắt/chưa đăng nhập Windows; kiểm Task Scheduler; xoá `batch/.lock` nếu bị kẹt (> 3 giờ tự bỏ) |
| Round hết cột trên Sheet | Thêm cột `Round N` mới; hoặc tắt `plan.rerun_each_run` |
| Máy khác pull về chạy toàn bộ từ đầu | Bình thường: `plan_state.json` chỉ nằm cục bộ |
| Test pytest lỗi | `python -m pytest tests -q` (hiện 106 test, không gọi mạng/Slack/Google/Claude) |

## 7. Lệnh nhanh
```powershell
python common/tms_config.py                                         # xem cấu hình
python batch/google_login.py --check                                # kiểm tra Google
python -X utf8 screens/HSERP-1128/test_hserp1128.py --cases 001 --evidence per-case --headless
python -X utf8 batch/publish_sheet.py --ticket HSERP-1128 --offline # xem trước việc upload (không gọi Google)
python -X utf8 batch/run_batch.py --plan-status
python -X utf8 batch/run_batch.py --slot manual --force
python batch/monitor_server.py --open
python -m pytest tests -q
```
