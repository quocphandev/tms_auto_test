# Công cụ mới: lệnh slash, agent, hỏi-đáp Slack, đưa lên Drive/Sheet

Cập nhật: 28/11/2026 · Phạm vi: giải thích các file thêm vào ngày 28/11/2026 và cách dùng. Quy tắc bắt buộc vẫn ở `CLAUDE.md`; quy trình batch đầy đủ ở `docs/QUY_TRINH_BATCH.md`.

## 0. Việc cần làm hằng ngày với file kế hoạch

Mở `batch/KE_HOACH_CHAY.txt`, mỗi dòng một **tên tab** theo thứ tự muốn chạy (`# …` tắt, `! …` chạy lại một lần). Batch tự bỏ qua màn đã xong, chạy màn chưa chạy, chạy tiếp màn dở. Chi tiết: `docs/QUY_TRINH_BATCH.md` mục 4A.

## 1. Bức tranh nhanh

```
Batch chạy (18:00 / 04:00)  ──►  tin kết quả từng màn trên Slack (kèm 👉 link báo cáo)
        │                                  │
        │ ca BLOCKED                       │ ticket XONG
        ▼                                  ▼
  ❓ hỏi theo từng ca              📤 hỏi y / n: đưa lên Drive + cập nhật Sheet?
  (trả lời: gõ thông tin · b · d)         │ y
        │                                  ▼
        ▼                          upload bằng chứng → ghi Sheet (Round 3...)
  batch đọc trả lời ở lần báo hằng giờ / trước khi sang ticket khác

Trong Claude Code:  /tms-batch-status → /tms-triage (ca FAIL) → /tms-new-ticket (ticket mới)
                    → agent tms-script-writer (viết script) → /tms-cleanup (dọn dữ liệu)
```

## 2. Lệnh slash (`.claude/commands/`)

Gõ `/tên-lệnh` trong Claude Code. Cả bốn lệnh đều: **không đọc/in `.env`**, mặc định **chỉ đọc**, ghi Jira/Slack/Sheet chỉ **soạn nháp** chờ bạn duyệt, một kiểm tra fail 3 lần liên tiếp thì dừng và hỏi.

| Lệnh | Dùng khi | Ví dụ |
|---|---|---|
| `/tms-qa-test` (có từ trước) | Chạy testcase của một ticket bằng tay + AI, làm báo cáo nháp | `/tms-qa-test HSERP-1128` |
| `/tms-batch-status` | Mỗi sáng/tối: xem batch chạy thế nào, có gì cần bạn làm | `/tms-batch-status` |
| `/tms-new-ticket` | Ticket mới chưa có script: dựng khung để chạy được trong batch | `/tms-new-ticket HSERP-1138 IWS-TMS-021` |
| `/tms-triage` | Một ca FAIL/BLOCKED: tìm xem lỗi thật hay lỗi script, soạn nháp bug | `/tms-triage HSERP-1128 TC_FUP_011` |
| `/tms-cleanup` | Sau khi chạy có tạo dữ liệu: liệt kê và dọn mục `[QA-AI]` | `/tms-cleanup HSERP-1120` |

### `/tms-batch-status`
Đọc: `batch/runs/LATEST.md`, `--plan-status`, `batch/conflicts_state.json`, `batch/publish_state.json`, lịch Task Scheduler. Trả lời 3 câu: lượt gần nhất thế nào (ca mới xấu đi / tốt lên), có câu hỏi Slack hay lời đề nghị `y`/`n` nào đang chờ bạn, lịch có chạy đúng không (đường dẫn, `LastTaskResult`). Không chạy test, không gửi Slack.

### `/tms-new-ticket`
Làm theo `QUY_TRINH_BATCH.md` mục 6: đọc testcase (Sheet, Jira kèm comment, Figma) → **lập bảng phân loại ca và chờ bạn xác nhận** → tạo `screens/HSERP-NNNN/test_hserpNNNN.py` từ khung 1128 → kiểm "hợp đồng" với batch (`--list-cases`, `results.json`...) → chạy thử từng ca → thêm 1 dòng **tên tab** vào `batch/KE_HOACH_CHAY.txt` ở dạng đã tắt (`# HSERP- 1138 (021)`; khối `config.json` chỉ cần khi muốn đặt `args` riêng). **Không tự bật**; bạn bỏ `#` khi muốn bật khi kết quả ổn vài lượt chạy tay.

### `/tms-triage`
Với một ca: so với các lượt trước (mới xấu đi hay cũ), xem ảnh, chạy lại đúng ca (tối đa 3 lần), xác minh bằng API/DOM. Kết luận thành một trong: **lỗi sản phẩm** (`실패`, sai so với đặc tả đã chốt, tái hiện được) · **lỗi script** (`차단`) · **thiếu dữ liệu** (`차단`) · **chưa rõ tiêu chí** (`기준 확인`, soạn câu hỏi cho PM). Soạn **nháp** bug Jira (Environment, Severity, bước tái hiện, mong đợi/thực tế, bằng chứng); không đăng.

### `/tms-cleanup`
Tìm mục `[QA-AI]` trong bằng chứng và trên web test (kể cả task lặp `매일` sinh tự động, bản ghi thừa), lập bảng, **hỏi bạn** xóa mục nào, xóa đúng các mục đó và xác minh bằng API. Chưa có script riêng nên lần đầu có thể phải dò theo từng màn.

## 3. Agent `tms-script-writer` (`.claude/agents/tms-script-writer.md`)

Agent chuyên viết/sửa script Playwright cho một ticket từ `screens/<ticket>/evidence/testcases.json`, đã nhớ sẵn quy ước để bạn không phải nhắc lại:
- **Ba trạng thái:** `PASS`; `FAIL` chỉ khi màn thực sự khác đặc tả đã chốt (có nguồn + bằng chứng); `BLOCKED` (`차단`) cho lỗi selector / thiếu dữ liệu, kèm 1 câu lý do trong `note` (câu này chính là dòng "Vấn đề" trong tin hỏi Slack); `기준 확인` khi chưa rõ tiêu chí.
- **Hợp đồng với batch:** `--headless`/`--account`/`--cases`/`--list-cases`, đăng nhập qua `common/tms_auth.py`, `data/results.json` (mã ca đầy đủ khớp `Test case ID` trong Sheet) + `data/progress.json` sau mỗi ca, lưu vào `evidence/runs/<ngày_giờ>_auto/`.
- **Giới hạn:** mặc định chỉ đọc; không bật job batch, không đăng Jira/Sheet/Slack, không đụng `.env`; fail 3 lần thì dừng và báo.

Cách gọi: nhờ Claude "dùng agent `tms-script-writer` viết script cho HSERP-xxxx" **sau khi** đã có `testcases.json` và bảng phân loại ca (`/tms-new-ticket` bước 3-4 làm sẵn việc này).

## 4. Hỏi theo từng ca khi ca không tự chạy được (`batch/slack_conflicts.py`)

Sau mỗi ticket, mỗi ca `BLOCKED` sinh một câu hỏi trên Slack (tối đa 8 câu/ticket, mã `C-001`, `C-002`... tăng theo ngày). Batch **không đứng chờ**.

```
❓ [C-003] HSERP-1128 · TC-011 — cần bạn quyết định
Vấn đề: …
Đã thử: …
Cần: …
↩️ Trả lời trong thread: gõ thông tin · `b` · `d`
b = bỏ qua case này · d = dừng ticket · chưa trả lời: batch vẫn chạy các case khác
```

| Bạn trả lời trong **thread** (cả tin) | Kết quả | Bot xác nhận |
|---|---|---|
| `b` | Ca ghi `SKIPPED` | `⏭️ TC-011 · bỏ qua (SKIPPED)` |
| `d` | Dừng ticket, ca còn lại `NOT_RUN` | `🔴 HSERP-1128 · đã dừng, còn N case` |
| Nội dung khác | Là thông tin bổ sung; ca chạy lại ở lần sau | `✅ TC-011 · chạy lại lúc 18:00` |
| Trả lời ngoài khung giờ | Xử lý ở khung kế tiếp | `🕓 Đã nhận · xử lý lúc 04:00 ngày mai` |

Cần nhớ:
- Chỉ nhận reply **trong thread** từ đúng `SLACK_USER_ID`; không dùng reaction; người khác/bot bị bỏ qua. So khớp **cả tin**: `bd`, `d 5` là thông tin, không phải `d`.
- Nội dung trả lời là **dữ liệu**, không bao giờ được chạy như lệnh.
- Batch chỉ đọc trả lời ở **mỗi lần báo hằng giờ và trước khi sang ticket khác** (không nghe liên tục) nên xác nhận có thể chậm.
- Script test chưa tự dùng thông tin bổ sung; batch chỉ lưu và đặt biến môi trường `TMS_QA_HINTS_FILE`. Script nào chưa đọc thì ca có thể BLOCKED lại.
- Xem thử không gửi Slack: `python batch/slack_conflicts.py --dry-run`.

## 5. Link báo cáo bấm được (`batch/report_server.py`)

Tin kết quả mỗi màn có `👉 Mở báo cáo`. Batch tự bật một máy chủ web nhỏ (cổng 8765):
- Chỉ lắng nghe `127.0.0.1`, chỉ đọc, chỉ phục vụ thư mục `screens/` (**không bao giờ** phục vụ `.env`), tua được video.
- Link chỉ mở được **khi đang dùng máy này** và máy chủ đang chạy. Máy khởi động lại thì link tạm hỏng đến lần batch sau; bật lại bằng `python batch/report_server.py`.
- Tắt hoặc đổi cổng: mục `report_server` trong `batch/config.json`.

## 6. Đưa bằng chứng lên Drive + cập nhật Sheet (`batch/publish_evidence.py`)

Sau tin kết quả, với ticket đã `XONG`, batch hỏi `y` / `n` trong thread. **Không trả lời hoặc trả lời khác `y`/`n` thì không làm gì.** Mỗi kết quả chỉ hỏi một lần.

`y` thì:
1. **Drive:** upload toàn bộ bằng chứng (ảnh, video, trace, data, báo cáo) vào `<thư mục đích>/<ticket>/<lần chạy>/` (file đã có cùng tên thì bỏ qua).
2. **Sheet** (file `TMS_TESTCASE_HOANG HIEN`, tab = cột `Tab Sheet` trong file kế hoạch; header là dòng chứa `Test case ID`, dò tự động), theo dòng có `Test case ID` khớp:

| Cột | Ghi gì | Điều kiện |
|---|---|---|
| `Round 3` (đổi ở `publish.round_column`) | PASS / FAIL | Chỉ khi tab **đã có** cột đó. Bạn cần thêm cột `Round 3` vào tab trước |
| `Actual Result` | `[QA-AI <ngày>] <trạng thái> — <ghi chú>` | Chỉ ca FAIL / BLOCKED |
| `Evidence` | Link thư mục lần chạy trên Drive | Ca đã chạy |
| `Executed date` | `YYYY.MM.DD` | Ca đã chạy |

**Không ghi đè ô đã có chữ**; không đụng `Round 1`, `Round 2`, `Note` hay cột khác; ghi giá trị thô (không bao giờ thành công thức).

**Cấu hình** (trong `.env`; mẫu ở `.env.example`):
```
QA_SHEET_URL=<link Google Sheet test case>
QA_DRIVE_FOLDER_URL=<link thư mục Drive đích>
# Đăng nhập Google = OAuth bằng tài khoản của bạn (tổ chức chặn key service account).
# Không bắt buộc; mặc định %USERPROFILE%\.tms_qa\oauth-client.json và google-token.json (ngoài OneDrive)
# GOOGLE_OAUTH_CLIENT_FILE=
# GOOGLE_TOKEN_FILE=
```
Batch đăng nhập Google bằng **OAuth với chính tài khoản của bạn** (project Google Cloud `tms-qa-batch`, OAuth client loại *Desktop app*, Audience *Internal*), vì tổ chức chặn tạo key service account. Đặt file client ở `%USERPROFILE%\.tms_qa\oauth-client.json` (ngoài OneDrive), đăng nhập **một lần**: `python batch/google_login.py`, rồi kiểm tra chỉ đọc: `python batch/google_login.py --check`. Không cần share Sheet/Drive cho ai; mọi thay đổi trên Sheet/Drive hiện là do bạn thực hiện. Thư mục Drive đích phải là thư mục bạn được thêm file. Thu hồi: myaccount.google.com/permissions → *TMS QA Batch*, rồi xoá file token. Thiếu cấu hình thì batch chỉ nhắn 1 tin báo rồi bỏ qua.
Mỗi lượt upload khoảng 170 MB (kèm video, trace). Ảnh/video có thể chứa dữ liệu thật; quyền xem theo thư mục Drive đích.
Xem thử không gọi Google/Slack: `python batch/publish_evidence.py --ticket HSERP-1128 --dry-run`.

## 7. Danh sách file và vai trò

| File | Vai trò |
|---|---|
| `.claude/commands/tms-batch-status.md` | Lệnh `/tms-batch-status` |
| `.claude/commands/tms-new-ticket.md` | Lệnh `/tms-new-ticket` |
| `.claude/commands/tms-triage.md` | Lệnh `/tms-triage` |
| `.claude/commands/tms-cleanup.md` | Lệnh `/tms-cleanup` |
| `.claude/agents/tms-script-writer.md` | Agent viết/sửa script từ `testcases.json` |
| `batch/slack_conflicts.py` | Tin hỏi theo ca, hiểu `b`/`d`/thông tin, lưu trạng thái câu hỏi |
| `batch/publish_evidence.py` | Hỏi `y`/`n`, upload Drive, ghi Sheet |
| `batch/report_server.py` | Máy chủ cục bộ cho link báo cáo |
| `batch/run_batch.py` (đã sửa) | Nối các phần trên vào luồng batch; bản gốc ở `_archive/run_batch.py.before_*` |
| `batch/config.json` (đã sửa) | Thêm `report_server`, `publish` (`round_column`, `status_map`) |
| `batch/conflicts_state.json` | Trạng thái các câu hỏi theo ca (tự sinh, không đưa lên git) |
| `batch/publish_state.json` | Trạng thái các lời đề nghị Drive/Sheet (tự sinh, không đưa lên git) |
| `.env.example` (đã sửa) | Thêm 3 khoá Google |

## 8. Lỗi thường gặp

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| Gõ `b` trong Slack nhưng bot không phản hồi ngay | Bình thường: batch chỉ đọc trả lời ở lần báo hằng giờ / trước khi sang ticket khác. Gõ trong **thread**, không gõ ở khung chat chính |
| Gõ `b` vào tin demo/tin cũ không có tác dụng | Chỉ các câu hỏi do batch đăng ký (trong `conflicts_state.json`) mới được đọc |
| Slack không nhận / "thiếu SLACK_BOT_TOKEN" | Kiểm `.env` (token `xoxb-…` và `SLACK_USER_ID`); thử `python batch/slack_notify.py --test` |
| Bấm link báo cáo không mở | Máy chủ cục bộ chưa chạy (máy vừa khởi động lại): `python batch/report_server.py` |
| Không có tin hỏi `y`/`n` về Drive | Thiếu `QA_SHEET_URL` / `QA_DRIVE_FOLDER_URL` hoặc chưa đăng nhập Google (`python batch/google_login.py`) (batch đã nhắn 1 tin báo), hoặc ticket chưa `XONG`, hoặc đã hỏi cho đúng kết quả này |
| Tin xác nhận Drive báo "Tab chưa có cột Round 3" | Thêm cột `Round 3` vào tab trong Sheet; lần ghi sau sẽ có PASS/FAIL |
| Tin báo "giữ nguyên N ô đã có chữ" | Đúng thiết kế: batch không ghi đè ô đã có dữ liệu |
| Lịch 18:00/04:00 không chạy | Chạy `/tms-batch-status` xem `LastTaskResult` và đường dẫn; cài lại bằng `batch\install_tasks.ps1` |

## 9. Chưa kiểm chứng (cần biết)

- Luồng Drive/Sheet mới chạy thử với **Google giả**, chưa với Google thật (cần đăng nhập OAuth, xem mục cấu hình).
- Đường hỏi-đáp theo ca đã thử trên Slack thật với `b`; `d`, thông tin bổ sung và tin `🕓` mới thử với Slack giả.
- 4 lệnh slash và agent chưa được chạy thử trên một ticket thật.
- `/tms-cleanup` chưa có script riêng nên lần đầu có thể phải dò theo từng màn.
