# Batch TMS QA tự động theo khung giờ

Chạy các script test **chỉ đọc** theo lịch, tự đăng nhập bằng `.env`, lưu kết quả đầy đủ (ảnh, video, trace) và bảng tóm tắt.

## Lịch

| Tác vụ (Task Scheduler) | Giờ bắt đầu | Khung cho phép | Nhãn |
|---|---|---|---|
| `TMS_QA_Batch_Evening` | 18:00 hằng ngày | 18:00–22:00 | `evening` |
| `TMS_QA_Batch_Morning` | 04:00 hằng ngày | 04:00–06:00 | `morning` |

Giờ theo **giờ của máy**. Mỗi khung chạy **1 lượt**. Script chỉ bắt đầu khi đang nằm trong khung; nếu máy bật muộn (vd 08:00) thì bỏ qua lượt 04:00 thay vì chạy lệch giờ. Job nào chưa kịp bắt đầu trước khi hết khung sẽ bị bỏ qua.

Điều kiện để chạy được:
- Máy bật (hoặc sleep, tác vụ có `WakeToRun` nên sẽ đánh thức máy) và **đang đăng nhập Windows** (màn hình khoá vẫn được; đã đăng xuất thì không).
- Có mạng, web TMS Test truy cập được.
- `.env` còn nguyên (tài khoản `HIEN` mặc định).

## Cài / gỡ lịch

```powershell
cd "<thư mục dự án>\batch"
powershell -ExecutionPolicy Bypass -File install_tasks.ps1     # cài (chạy lại = ghi đè)
powershell -ExecutionPolicy Bypass -File uninstall_tasks.ps1   # gỡ
Get-ScheduledTask -TaskName "TMS_QA_Batch_*" | Get-ScheduledTaskInfo    # xem lần chạy kế tiếp / kết quả lần trước
```

## Thêm / bớt ticket

Sửa `config.json`: mỗi job là một khối trong `jobs`; đổi `"enabled": true/false`. Thêm ticket mới = thêm một khối:

```json
{"name": "HSERP-1234", "script": "test_hserp1234.py", "args": [],
 "results_glob": "evidence/HSERP-1234/runs/*_auto/data/results.json", "enabled": true}
```

- `results_glob` trỏ tới `results.json` mà script sinh ra (đường dẫn tính từ thư mục gốc dự án).
- Không cần đưa `--allow-create` vào `args`: khi `create_data.enabled = true` trong `config.json` (người dùng cho phép 2026-12-01) batch tự truyền cờ này cho script hỗ trợ, nên ca ghi dữ liệu `[QA-AI]` chạy bình thường. `enabled=false` thì quay về chỉ đọc.
- Hiện chỉ **HSERP-1128** được bật. 1120, 1132, 1133, 1137 là bản nháp nên đang tắt.

## Kết quả

```
batch/runs/
├─ LATEST.md                         bản tóm tắt của lượt mới nhất
└─ 2026-11-28_1800_evening/
   ├─ summary.md                     bảng PASS/FAIL/BLOCKED/SKIP từng job + so với lượt trước
   ├─ summary.json
   └─ job_HSERP-1128.log             log đầy đủ của job
```

Ảnh, video, trace nằm ở thư mục evidence của chính ticket (vd `screens/HSERP-1128/evidence/runs/<ngày_giờ>_auto/`).
`summary.md` có dòng **"So với lượt trước"** cho biết ca nào mới lỗi hoặc đã được sửa.

Ý nghĩa trạng thái job: `DONE` chạy xong · `LOGIN_FAILED` không đăng nhập được · `TIMEOUT` quá thời gian (mặc định 60 phút) · `ERROR` script không sinh kết quả · `SKIPPED` hết khung giờ.

## Dung lượng

Mỗi lượt HSERP-1128 đầy đủ khoảng **160 MB** (video ~88 MB, trace ~75 MB). Hai lượt mỗi ngày ≈ **320 MB/ngày ≈ 10 GB/tháng**, và thư mục nằm trong OneDrive nên sẽ đồng bộ lên cloud. Script tự dọn video/trace cũ hơn 14 ngày (xem mục "Tự dọn" bên dưới), nên dung lượng ổn định ở mức khoảng 14 ngày × 320 MB ≈ 4,5 GB.

## Thông báo và hỏi-đáp qua Slack (tin nhắn riêng / DM)

Batch nhắn cho bạn trong **DM** của Slack App:

| Khi nào | Nội dung |
|---|---|
| Bắt đầu lượt batch | 1 tin "bắt đầu" |
| **Mỗi 1 giờ** nếu batch còn đang chạy | 1 tin tiến độ (job đang chạy, đã xong bao nhiêu job). Lượt ngắn dưới 1 giờ thì không có tin này |
| Xong lượt batch | 1 tin tổng kết: PASS/FAIL/BLOCKED/SKIP từng job, ca FAIL, ca **mới xấu đi** hoặc **đã tốt lên** so với lượt trước, dung lượng đã dọn |
| Cần bạn quyết định | 1 câu hỏi; bạn trả lời trong thread rồi batch chạy tiếp |

Tin nhắn chỉ có tên ticket, mã ca, số liệu và đường dẫn tương đối. **Không có** mật khẩu hay token.

### Hỏi gì, chờ bao lâu, hết hạn thì sao

| Tình huống | Hỏi | Nếu không ai trả lời |
|---|---|---|
| Job có `"confirm_before": true` hoặc có `--allow-create` (ghi dữ liệu) | Chạy không? | Chờ `ask_timeout_min` (30 phút) rồi **bỏ qua job đó**, chạy job kế tiếp |
| Job báo `TIMEOUT` hoặc `ERROR` | Thử lại / bỏ qua / dừng? | Chờ 30 phút rồi **bỏ qua**, chạy job kế tiếp |
| Job báo `LOGIN_FAILED` (không thể đi tiếp) | Thử lại / bỏ qua / dừng? | **Chờ đến hết khung giờ** (tối đa 2 giờ 50 phút, do tác vụ Windows giới hạn 3 giờ) rồi **dừng**, các job còn lại ghi `NOT_RUN` |

Cách trả lời (trong thread của câu hỏi, hoặc bấm reaction):

| Ý | Gõ | Reaction |
|---|---|---|
| Chạy tiếp | `tiếp`, `ok`, `có`, `chạy` | ✅ |
| Bỏ qua | `bỏ qua`, `skip` | ⏭️ |
| Dừng | `dừng`, `stop`, `không` | 🛑 |
| Thử lại | `thử lại`, `retry` | 🔁 |

Chưa cấu hình Slack thì batch **vẫn chạy bình thường**, chỉ không nhắn và không hỏi (job cần xác nhận sẽ bị bỏ qua).

### Cài Slack App (làm 1 lần)

1. Vào https://api.slack.com/apps → **Create New App** → *From scratch* (đặt tên vd `TMS QA Batch`, chọn workspace).
2. **OAuth & Permissions** → *Bot Token Scopes* → thêm: `chat:write`, `im:write`, `im:history`, `reactions:read`.
3. **App Home** → bật **Messages Tab** và tick *"Allow users to send Slash commands and messages from the messages tab"* (để bạn trả lời được trong DM).
4. **Install to Workspace** → sao chép **Bot User OAuth Token** (bắt đầu bằng `xoxb-`).
5. Trong Slack: ảnh đại diện của bạn → *Profile* → ⋯ → **Copy member ID** (bắt đầu bằng `U`).
6. Điền vào `.env` (không chia sẻ, không đưa lên git):
   ```
   SLACK_BOT_TOKEN=xoxb-...
   SLACK_USER_ID=U...
   ```
7. Thử:
   ```
   cd "<thư mục dự án>"
   python batch/slack_notify.py --test        # gửi 1 tin thử vào DM
   python batch/slack_notify.py --ask-test    # hỏi 1 câu, chờ bạn trả lời trong thread (2 phút)
   ```

Cấu hình trong `config.json`: `"slack": {"enabled": true, "heartbeat_min": 60, "ask_timeout_min": 30}`. Đặt `enabled` thành `false` để tắt hẳn Slack.

## File kế hoạch (TXT) và token

- **`KE_HOACH_CHAY.txt`**: mỗi dòng một **tên tab** (vd `HSERP- 1128 (011)`), theo thứ tự chạy. Đến giờ batch tự đọc, chạy màn chưa chạy, **chạy tiếp ca còn thiếu của màn chạy dở**, bỏ qua màn đã xong. `# …` = chú thích/tắt màn; `! tên tab` = chạy lại từ đầu một lần; `| ca=001,006` `| lặp` = tùy chọn. Batch ghi trạng thái cuối mỗi dòng (`# [batch] XONG 25/25 · …`). Hướng dẫn chi tiết: `docs/QUY_TRINH_BATCH.md` mục 4A.
- Tiến độ thật lưu ở `plan_state.json`; script được tìm theo quy ước `screens/HSERP-NNNN/test_hserpNNNN.py` (không cần khai báo trong `config.json`).
- `python batch/run_batch.py --plan-status` xem tình trạng; `--no-plan` chạy theo kiểu cũ (job bật trong `config.json`).
- **Token theo từng màn:** sau khi chạy xong mỗi màn (ticket), batch gửi ngay 1 tin riêng nêu kết quả màn đó và *số token AI đã tiêu tốn để chạy màn đó* (hiện luôn 0 vì batch chạy Playwright, không gọi AI; script có dùng AI thì báo `ai_tokens` trong `results.json`). Dòng tổng "hôm nay / tháng này" đã tắt (`slack.token_footer`). Xem token Claude Code đã dùng: `python batch/tokens.py`.

## Báo cáo sau mỗi màn (Claude viết)

Màn nào test xong, batch gọi `claude -p` để viết báo cáo theo khuôn mẫu (`build_report.py` dựng `report/report.html`) rồi gửi Slack: đường dẫn báo cáo + **token Claude đã dùng cho màn đó** (đo thật). Kết quả không đổi so với lần trước thì không viết lại. Cấu hình ở `config.json` → `report`. Chi tiết: `docs/QUY_TRINH_BATCH.md` mục 4B.

## Tự dọn video/trace cũ

Cuối mỗi lượt batch, script xoá **video và trace cũ hơn 14 ngày** (đổi số ngày ở `retention.keep_days` trong `config.json`; đặt `0` để tắt).

- Chỉ xoá file nằm trong thư mục tên `video`, `trace`, `_video` dưới `screens/*/evidence/`. **Không bao giờ** xoá ảnh, `results.json`, báo cáo, log.
- **Giữ lại một lượt chạy:** tạo file rỗng tên `.keep` trong thư mục lượt chạy đó (vd `evidence/HSERP-1128/runs/2026-11-28_1818_auto/.keep`).
- Kết quả dọn được ghi ở cuối `summary.md` của lượt batch.
- Dọn thử, chưa xoá: `python batch/run_batch.py --prune-only --dry-run`; dọn thật: `python batch/run_batch.py --prune-only`.
- Chỉ áp dụng cho `screens/*/evidence/` (cấu trúc mới). Bằng chứng cũ dạng `evidence/auto_*` (1120, 1132, 1133, 1137) chưa chuyển sang `runs/` nên chưa được dọn tự động.

## Chạy tay để thử

```powershell
cd <thư mục dự án>
python batch/run_batch.py --slot manual --force --only HSERP-1128
```


## Đưa bằng chứng lên Google Drive + cập nhật Google Sheet (hỏi y/n qua Slack)

Sau khi một màn xong và batch đã gửi link báo cáo, nó hỏi trong Slack: `y` / `n` (trả lời trong thread; chỉ so khớp cả tin; không trả lời = không làm gì).
`y` → upload toàn bộ bằng chứng của lần chạy (ảnh, video, trace, data, báo cáo) vào `<thư mục Drive đích>/<ticket>/<lần chạy>/`, rồi ghi vào tab của ticket (header là dòng chứa `Test case ID`, dò tự động), theo dòng có Test case ID khớp: cột `Round 3` (PASS/FAIL; chỉ khi bạn đã thêm cột; đổi ở `publish.round_column`), `Actual Result` (chỉ ca FAIL/BLOCKED), `Evidence` (link Drive), `Executed date`. **Không ghi đè ô đã có chữ**; không đụng Round 1/2, Note.

Cấu hình trong `.env` (KHÔNG chia sẻ):
```
QA_SHEET_URL=<link Google Sheet test case>
QA_DRIVE_FOLDER_URL=<link thư mục Drive đích>
# Đăng nhập Google = OAuth bằng tài khoản của bạn (tổ chức chặn key service account).
# Không bắt buộc; mặc định %USERPROFILE%\.tms_qa\oauth-client.json và google-token.json (ngoài OneDrive)
# GOOGLE_OAUTH_CLIENT_FILE=
# GOOGLE_TOKEN_FILE=
```
Batch đăng nhập Google bằng **OAuth với chính tài khoản của bạn** (project Google Cloud `tms-qa-batch`, OAuth client loại *Desktop app*, Audience *Internal*), vì tổ chức chặn tạo key service account. Đặt file client ở `%USERPROFILE%\.tms_qa\oauth-client.json` (ngoài OneDrive), đăng nhập **một lần**: `python batch/google_login.py`, rồi kiểm tra chỉ đọc: `python batch/google_login.py --check`. Không cần share Sheet/Drive cho ai; mọi thay đổi trên Sheet/Drive hiện là do bạn thực hiện. Thư mục Drive đích phải là thư mục bạn được thêm file. Thu hồi: myaccount.google.com/permissions → *TMS QA Batch*, rồi xoá file token. Hướng dẫn tạo từng bước trên Google Cloud: `docs/CAI_DAT_KET_NOI.md`. Thiếu cấu hình thì batch chỉ nhắn 1 tin báo rồi bỏ qua bước này.
Cột Round và ánh xạ trạng thái: `publish.round_column`, `publish.status_map` trong `config.json`.
Thử không gọi Google: `python batch/publish_evidence.py --ticket HSERP-1128 --dry-run`.

## Tab chưa có script: tự đọc Sheet và sinh script (29/11/2026)

`sheet_sync.py` (đọc tab Sheet → `screens/<ticket>/evidence/testcases.json`, chỉ đọc, OAuth) · `script_gen.py` + `gen_prompt.md` (Claude chạy ngầm sinh script theo mục "Chế độ batch" của `/tms-new-ticket`, câu hỏi từng ca gửi Slack ngay, không dừng cả màn, có câu trả lời thì chạy tiếp đúng phiên bằng `--resume`). Script chỉ chạy chính thức sau khi bạn trả lời `y` (hoặc `python batch/run_batch.py --approve-gen HSERP-NNNN`). Cấu hình: khối `gen` trong `config.json`. Chi tiết: `docs/QUY_TRINH_BATCH.md` mục 4C.
