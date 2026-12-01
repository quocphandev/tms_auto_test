# Hướng dẫn sử dụng TMS/IWS QA tự động (bản dễ hiểu)

Cập nhật: 01/12/2026. File này giải thích **bằng lời** bộ công cụ làm gì, nhận vào gì, trả ra gì, và chạy tay hay chạy batch như thế nào.
Muốn tra cứu nhanh bảng cấu hình/khoá `.env`: `docs/TONG_QUAN.md`. Quy tắc bắt buộc của dự án: `CLAUDE.md`.
File này không chứa mật khẩu hay token.

---

## 1. Bộ công cụ này làm gì?

Nó **tự mở web TMS/IWS (môi trường Test)**, đăng nhập, đi qua từng màn hình theo danh sách test case (ca kiểm thử) trong Google Sheet, rồi:

1. Ghi lại kết quả từng ca: đạt hay không.
2. Chụp ảnh và quay video làm bằng chứng cho từng ca.
3. Viết báo cáo HTML.
4. Khi anh đồng ý, đưa bằng chứng lên Google Drive và điền kết quả vào Google Sheet.

Bốn kết quả của một ca (giữ nguyên nhãn tiếng Anh/Hàn trong báo cáo):

| Kết quả | Nghĩa |
|---|---|
| **PASS** (통과, đạt) | Web đúng như mong đợi |
| **FAIL** (실패, lỗi) | Web sai so với mong đợi, tức là lỗi của sản phẩm |
| **BLOCKED** (차단, bị chặn) | Script không chạy được (sai selector, thiếu dữ liệu). **Không phải lỗi sản phẩm.** |
| **SKIP** (bỏ qua) | Không làm được tự động, có ghi lý do. Ca chưa rõ tiêu chí là `기준 확인` (cần PM xác nhận) |

Có hai cách dùng, cùng một bộ script và cùng cách ghi kết quả:

| | Chạy tay | Chạy batch |
|---|---|---|
| Hợp khi | Ticket mới, điều tra lỗi, cần bằng chứng đẹp (khoanh đỏ, con trỏ) | Chạy lại cả bộ test mỗi tối và mỗi sáng |
| Ai điều khiển | Anh, có Claude Code ngồi cạnh | Máy tự chạy, nhắn Slack cho anh |
| Upload Drive/Sheet | Anh xem bản xem trước rồi đồng ý | Anh trả lời `y` trong Slack |

**Về ghi dữ liệu:** script mặc định chỉ **đọc** trên web test; ghi dữ liệu cần cờ `--allow-create`.
- **Chạy tay:** tự thêm `--allow-create` khi cần chạy ca tạo/sửa/xoá.
- **Chạy batch:** đang **bật sẵn** (`batch/config.json` → `create_data.enabled = true`), batch tự truyền `--allow-create` nên ca tạo dữ liệu chạy bình thường, không hỏi từng lần. Tắt bằng `enabled = false`.
- Dù ở chế độ nào, chỉ tạo/sửa/xoá mục có tiền tố `[QA-AI]`, không gán người khác làm phụ trách, không đổi cài đặt dùng chung. Dọn bằng `/tms-cleanup`.

**Điều không bao giờ thay đổi:** Slack chỉ nhắn riêng (DM) cho anh. Không bao giờ in hay ghi mật khẩu/token.

---

## 2. Chuẩn bị một lần

1. **Cài thư viện:** `python -m pip install -r requirements.txt`, rồi `python -m playwright install chromium`.
2. **Cài Claude Code CLI** (`claude`). Batch dùng nó để sinh script, sửa ca bị chặn và viết báo cáo.
3. **Tạo file `.env`** ở thư mục gốc, copy từ `.env.example`. Tối thiểu cần `HIEN_TEST_ID` và `HIEN_TEST_PW` (tài khoản test). Muốn Slack thì thêm `SLACK_BOT_TOKEN` và `SLACK_USER_ID`. Muốn upload thì thêm `QA_DRIVE_FOLDER_URL`. Đừng commit file này.
4. **Đăng nhập Google một lần:** `python batch/google_login.py` (kiểm tra: `python batch/google_login.py --check`).
5. **Cho Claude chạy ngầm đọc được Jira và Figma:** mở `claude`, gõ `/mcp`, đăng nhập connector Atlassian và Figma. Kiểm tra bằng `claude mcp list`. Nếu chưa đăng nhập, batch vẫn chạy nhưng các ca chưa rõ tiêu chí sẽ bị SKIP.
6. **Cài lịch tự chạy** (chỉ cần nếu muốn batch chạy theo giờ): `powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1`. Việc này tạo ba tác vụ Windows:
   - `TMS_QA_Batch_Evening`, chạy lúc 18:00.
   - `TMS_QA_Batch_Morning`, chạy lúc 04:00.
   - `TMS_QA_PublishWatch`, quét câu trả lời `y`/`n` mỗi 5 phút (xem mục 6).

Mọi lệnh Python nên chạy bằng `python -X utf8 …` để không lỗi tiếng Hàn/Việt trên Windows.

---

## 3. Chạy tay

### 3.1 Cách nhanh nhất: chạy thẳng script của một màn

```powershell
cd screens/HSERP-1128
python -X utf8 test_hserp1128.py                              # mọi ca tự động, có hiện cửa sổ trình duyệt
python -X utf8 test_hserp1128.py --cases 001,006 --headless   # chỉ vài ca, chạy ẩn
python -X utf8 test_hserp1128.py --evidence per-case          # mỗi ca một video + ảnh có con trỏ và khung đỏ
python -X utf8 test_hserp1128.py --account TRANG              # dùng tài khoản khác (Admin)
python -X utf8 test_hserp1128.py --manual-login               # tự đăng nhập tay
python -X utf8 test_hserp1128.py --list-cases                 # chỉ liệt kê ca, không mở trình duyệt
```

**Script làm gì:** đọc tài khoản trong `.env`, tự đăng nhập, rồi chạy lần lượt từng ca. Mỗi ca nó thao tác trên web, kiểm tra kết quả, chụp ảnh. Cuối cùng ghi `results.json`.
**Input:** danh sách ca trong script, tài khoản trong `.env`.
**Output:** thư mục `screens/HSERP-1128/evidence/runs/<ngày_giờ>_auto/` (xem mục 5). Mã thoát là `1` nếu có FAIL hoặc BLOCKED.

Token đăng nhập chỉ sống khoảng 30 phút và chỉ trong đúng tab đó, nên mỗi lần chạy sẽ đăng nhập lại.

### 3.2 Quy trình đầy đủ với Claude Code (nên dùng cho ticket mới)

**Bước 1: chạy và phân tích.** Gõ `/tms-qa-run HSERP-1128` (thêm `ca=001,005` để chọn ca, hoặc tên tab, tài khoản).
Claude sẽ:
1. Đọc test case từ Google Sheet, lưu thành `testcases.json`.
2. Đọc Jira (mô tả và **toàn bộ comment**, vì quy tắc của PM thường nằm ở đó) và Figma.
3. Chạy script với `--evidence per-case`.
4. Tự xác minh bằng API/DOM, xem lại ảnh, dựng báo cáo `report/report.html`.
5. **Dừng lại cho anh duyệt.** Nó không tự upload.

Khi cần quyết định đạt hay không, thứ tự ưu tiên là: comment PM đã chốt, rồi cột `판정 근거` (căn cứ phán định) trong Sheet, rồi mô tả Jira, rồi Figma. Claude phải ghi rõ nguồn.

**Bước 2: đưa lên Drive và ghi Sheet.** Gõ `/tms-publish HSERP-1128`.
1. Claude chạy **xem trước**, chưa ghi gì: sẽ tạo thư mục Drive nào, bao nhiêu file, bao nhiêu MB, và bảng từng ô Sheet sẽ ghi hay giữ nguyên.
2. Anh đồng ý rõ ràng thì Claude chạy lại với `--apply` để upload và ghi thật.

### 3.3 Các lệnh `/tms-…` khác

| Lệnh | Làm gì |
|---|---|
| `/tms-new-ticket` | Dựng khung cho ticket mới (script, thư mục bằng chứng, dòng kế hoạch) |
| `/tms-triage HSERP-xxxx TC_xxx` | Điều tra ca FAIL/BLOCKED: chạy lại, so với lượt trước, rồi soạn **nháp** comment Jira (không tự gửi) |
| `/tms-batch-status` | Xem nhanh tình trạng batch, kế hoạch, lịch, câu hỏi đang chờ |
| `/tms-cleanup` | Liệt kê dữ liệu `[QA-AI]` đã tạo trên web test và, sau khi anh đồng ý, dọn đúng các mục đó |

---

## 4. Chạy batch

### 4.1 Hai cách khởi động

**Tự động theo lịch:** sau khi cài `install_tasks.ps1`, máy tự chạy lúc 18:00 (khung đến 22:00) và 04:00 (khung đến 06:00). Máy phải **bật và đã đăng nhập Windows**. Hết khung giờ thì dừng, lượt sau chạy tiếp ca dở.

**Chạy ngay bằng tay:**

```powershell
python -X utf8 batch/run_batch.py --slot manual --force                           # chạy theo kế hoạch
python -X utf8 batch/run_batch.py --slot manual --force --only HSERP-1128         # chỉ một màn
python -X utf8 batch/run_batch.py --plan-status                                   # xem tình trạng từng màn
python -X utf8 batch/run_batch.py --scan-tabs                                     # xem tab mới trong Sheet (không ghi)
python -X utf8 batch/run_batch.py --reset HSERP-1128                              # xoá tiến độ một màn để chạy lại từ đầu
python -X utf8 batch/run_batch.py --prune-only --dry-run                          # xem sẽ dọn video/trace cũ nào
python -X utf8 batch/run_batch.py --process-publish                               # xử lý `y`/`n` đang chờ, một lần rồi thoát
python -X utf8 batch/run_batch.py --watch                                         # như trên nhưng lặp mỗi 20 giây đến khi hết offer chờ
```

`--force` bỏ qua kiểm tra khung giờ. `--only` chấp nhận mã ticket hoặc tên tab.

### 4.2 File kế hoạch `batch/KE_HOACH_CHAY.txt`

Mỗi dòng là một **tên tab** đúng như trong Google Sheet (ví dụ `HSERP- 1128 (011)`). Thứ tự dòng là thứ tự chạy.

| Viết | Nghĩa |
|---|---|
| `HSERP- 1133 (016)` | Chạy màn này |
| `# HSERP- 1133 (016)` | **Tắt** màn này. Đừng xoá dòng, vì batch tự quét Sheet sẽ thêm lại |
| `! HSERP- 1128 (011)` | Chạy lại từ đầu một lần |
| `… \| ca=001,006` | Chỉ chạy vài ca |
| `… \| lặp` | Chạy lại mỗi khung giờ |
| `… \| acc=HOANGNHAT` | Dùng tài khoản khác cho màn này |

Batch tự ghi trạng thái ở cuối dòng, ví dụ `# [batch] XONG 25/25 · PASS 20 FAIL 1`.

### 4.3 Một lượt batch làm gì, từng bước

1. **Khoá và kiểm tra giờ.** Có khoá `batch/.lock` chống hai lượt chạy chồng nhau. Gửi Slack "bắt đầu".
2. **Quét Google Sheet.** Tab `HSERP-<số>` mới chưa có trong kế hoạch (và chưa bị tắt bằng `#`) sẽ được thêm vào cuối file kế hoạch, tối đa 5 tab mỗi lượt.
3. **Với từng màn, theo thứ tự dòng:**
   1. **Đọc Sheet** của tab đó, lưu `testcases.json`. Ca có Expected Result trống hoặc Note "cần xác nhận" được đánh dấu là chưa rõ.
   2. **Nếu màn chưa có script:** Claude chạy ngầm tra Jira và Figma (chỉ đọc) cho các ca chưa rõ, rồi **viết script** và chạy thử từng ca. Ca không giải quyết được thì **SKIP kèm lý do** (không hỏi anh từng ca). Nếu chạy thử ra PASS/FAIL thì script được dùng luôn.
   3. **Chạy script thật** (ẩn trình duyệt, mỗi ca một video và ảnh), ghi `results.json`.
   4. **Ca BLOCKED:** nếu do thiếu dữ liệu hoặc thiếu quyền thì SKIP luôn. Còn lại Claude **sửa một lần** rồi chạy lại đúng các ca đó. Vẫn lỗi thì SKIP kèm lý do.
   5. **Viết báo cáo HTML** (chỉ viết lại nếu kết quả khác báo cáo trước).
   6. **Gửi Slack "Màn hoàn thành":** kết quả, ca bị bỏ qua và lý do, số token, link báo cáo, và câu hỏi upload `y`/`n`.
4. **Cuối lượt:** dọn video/trace cũ hơn 14 ngày, ghi `batch/runs/<lượt>/summary.md`, cập nhật `LATEST.md`, gửi Slack tổng kết (kèm tổng token).

Mặc định mỗi lượt **chạy lại từ đầu** các màn đã xong (`plan.rerun_each_run = true`), để theo dõi hồi quy.

### 4.4 Các tin Slack anh sẽ nhận

| Tin | Khi nào | Anh cần làm |
|---|---|---|
| 🚀 Bắt đầu | Đầu lượt | Không |
| 🔎 Quét Google Sheet | Có tab mới | Muốn tắt màn nào thì thêm `#` đầu dòng |
| ⏳ Tiến độ | Mỗi 60 phút | Không |
| ✅ Màn hoàn thành | Mỗi màn xong | Trả lời `y` hoặc `n` **trong thread của tin này** |
| 🏁 Tổng kết | Cuối lượt | Không |

Batch chỉ nhận đúng `y` hoặc `n` từ đúng tài khoản Slack của anh. Nội dung khác bị coi là dữ liệu, không phải lệnh.

---

## 5. Input và output

### 5.1 Input

| Input | Nằm ở đâu | Dùng để |
|---|---|---|
| Test case | Google Sheet, mỗi ticket một tab (header là dòng chứa `Test case ID`) | Nguồn ca test và nơi ghi kết quả |
| Jira | `https://specom-inc-vn.atlassian.net/browse/HSERP-<số>` | Quy tắc PM trong comment |
| Figma | `FIGMA_URL` hoặc link trong Jira | Đối chiếu giao diện |
| Kế hoạch | `batch/KE_HOACH_CHAY.txt` | Màn nào chạy, thứ tự, tuỳ chọn |
| Tài khoản test | `.env` | Đăng nhập web TMS |

### 5.2 Output của mỗi lần chạy

Nằm trong `screens/<ticket>/evidence/runs/<YYYY-MM-DD_HHMM>_auto/`:

| Thư mục/file | Nội dung |
|---|---|
| `data/results.json` | Kết quả từng ca (`tc`, `name`, `status`, `note`, `evidence`) |
| `data/progress.json` | Tiến độ sau mỗi ca, để chạy dở vẫn lấy lại được |
| `screenshots/<TC>/…png` | Ảnh từng bước của ca (khung đỏ và con trỏ khi `--evidence per-case`) |
| `video/<TC>.webm` | Video riêng từng ca |
| `trace/<TC>.zip` | Trace Playwright, xem bằng `npx playwright show-trace <file>` |
| `report/report.html` | Báo cáo (kèm `analysis.json`, `claude_usage.json`) |

Lần chạy hỏng hoặc thử nghiệm thì chuyển vào `_superseded/`, không xoá.

### 5.3 Output của batch

- `batch/runs/<lượt>/summary.md`, `batch/runs/LATEST.md`, `batch/runs/NHAT_KY.csv`: tóm tắt các lượt.
- `batch/plan_state.json`: tiến độ từng màn.
- `batch/publish_state.json`: các lời đề nghị upload đang chờ `y`/`n`.
- `screens/<ticket>/evidence/gen/`: kết quả Claude sinh script (`cases.json`, `summary.md`).

Các file này nằm cục bộ, không đưa lên git.

### 5.4 Ghi lên Drive và Google Sheet

**Drive:** `<thư mục gốc>/<Tên màn>/<Test case ID>/<lần chạy>_<tên file>`. Chỉ có ảnh và video.

**Sheet**, ở dòng có `Test case ID` khớp:

| Cột | Giá trị ghi |
|---|---|
| `Round N` | `PASS` hoặc `FAIL`, vào cột Round **trống kế tiếp** (1, rồi 2, rồi 3…). Ca BLOCKED/SKIP không ghi Round |
| `Role` | Tài khoản/vai trò đã dùng, ví dụ `hien (USER)` |
| `Actual Result` | Chỉ ca FAIL/BLOCKED: lý do |
| `Evidence` | Mỗi ảnh/video một dòng `<tên file>: <link Drive>` |
| `Note` | Nguồn, lần chạy, `기준 확인` nếu có |
| `Executed date` | Ngày chạy, dạng `YYYY.MM.DD` |
| `TYPE` | Chỉ khi `testcases.json` có `type` |

**Quy tắc ghi:**
- Ô đã có chữ thì **giữ nguyên**.
- Ngoại lệ: ca đã có Round trước và kết quả mới **khác** Round trước (PASS↔FAIL) thì `Actual Result`, `Evidence`, `Note`, `Executed date` được ghi đè bằng kết quả mới.
- Kết quả giống Round trước và `Evidence` đã có thì **không upload lại**.
- Không đụng Round đã có, Category, Test Scenario, Step, Expected Result.

Vì mỗi lượt batch chạy lại cả màn, mỗi lần anh trả lời `y` sẽ thêm một cột Round. Chỉ trả lời `y` khi thật sự muốn ghi.

---

## 6. Gõ `y` trong Slack thì chuyện gì xảy ra?

Đây là luồng upload tự động.

1. Batch xong một màn, gửi tin "✅ Màn hoàn thành" và **lưu lời đề nghị** vào `publish_state.json` (đủ `channel` và `ts` của tin Slack).
2. Ngay sau đó batch bật một **tiến trình nền** `--watch`, ẩn cửa sổ, ưu tiên thấp. Cứ 20 giây nó đọc thread Slack một lần, nhưng chỉ khi còn lời đề nghị đang chờ.
3. Anh gõ `y` trong thread của tin đó. Khoảng 20–40 giây sau tiến trình nền thấy, nhắn "bắt đầu upload", rồi upload ảnh/video lên Drive, ghi Sheet, và nhắn kết quả.
4. Gõ `n` thì nó nhắn xác nhận rồi bỏ qua. Không trả lời thì không làm gì.
5. Hết lời đề nghị chờ thì `--watch` tự thoát sau khoảng 40 giây. Tác vụ `TMS_QA_PublishWatch` (mỗi 5 phút) là đường dự phòng nếu tiến trình nền bị tắt.

Các chốt an toàn:
- Khoá `batch/.publish.lock` đảm bảo không upload hai lần cùng lúc, kể cả khi batch và tiến trình nền cùng chạy.
- Khoá `batch/.watch.lock` đảm bảo chỉ có một tiến trình nền.
- Chỉ nhận `y`/`n` từ đúng người dùng. Mỗi lời đề nghị chỉ xử lý một lần.

Muốn xử lý ngay không chờ: `python -X utf8 batch/run_batch.py --process-publish`.

---

## 7. Theo dõi

- **Tình trạng nhanh:** `/tms-batch-status` hoặc `python -X utf8 batch/run_batch.py --plan-status`.
- **Web theo dõi:** `python batch/monitor_server.py --open`, mở `http://localhost:8766` (batch đang chạy không, từng màn, tiến độ upload, log).
- **Link báo cáo bấm được trong Slack:** `python batch/report_server.py` (cổng 8765, chỉ mở trên máy này; batch tự bật khi cần).
- **Token Claude đã dùng:** `python -X utf8 batch/tokens.py`.

---

## 8. Lỗi thường gặp

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| Không đăng nhập được web | Kiểm `<TÊN>_TEST_ID` và `<TÊN>_TEST_PW` trong `.env`, hoặc thử `--manual-login` |
| Nhiều ca `BLOCKED` ngay từ đầu | Token hết hạn hoặc giao diện đổi. Chạy lại, xem ảnh trong `screenshots/` |
| Ca chưa rõ bị SKIP hàng loạt, Slack báo "Jira/Figma (MCP) chưa đăng nhập" | Mở `claude`, gõ `/mcp` và đăng nhập Atlassian + Figma; kiểm bằng `claude mcp list`. Nếu đã đăng nhập mà vẫn báo, tin Slack sẽ kèm lý do kỹ thuật (xem `note`) |
| Gõ `y` mà không thấy upload | Kiểm `publish_state.json`: offer phải có `ts` và `status = pending`. Chạy `--process-publish` để xử lý ngay. Kiểm tác vụ `TMS_QA_PublishWatch` đã cài chưa |
| `PermissionError` khi ghi file `.json` trong `batch/` | OneDrive hoặc antivirus đang giữ file. Phần ghi trạng thái đã tự thử lại nhiều lần. Cách bền nhất là đưa dự án ra ngoài thư mục OneDrive |
| `Chưa đủ cấu hình Google` | Thiếu `QA_DRIVE_FOLDER_URL` hoặc chưa chạy `python batch/google_login.py` |
| Batch không chạy theo giờ | Máy tắt hoặc chưa đăng nhập Windows; kiểm Task Scheduler. Xoá `batch/.lock` nếu bị kẹt (quá 3 giờ tự bỏ) |
| Hết cột Round trên Sheet | Thêm cột `Round N` mới, hoặc tắt `plan.rerun_each_run` |
| Muốn chạy lại một màn từ đầu | Xoá script và thư mục `evidence/gen/` của màn đó (nếu muốn Claude sinh lại), rồi `python batch/run_batch.py --reset <ticket>` |

---

## 9. Lệnh thường dùng

```powershell
python common/tms_config.py                                          # xem cấu hình đang dùng
python batch/google_login.py --check                                 # kiểm tra đăng nhập Google
python -X utf8 screens/HSERP-1128/test_hserp1128.py --cases 001 --evidence per-case --headless
python -X utf8 batch/publish_sheet.py --ticket HSERP-1128 --offline  # xem trước việc upload, không gọi Google
python -X utf8 batch/run_batch.py --plan-status
python -X utf8 batch/run_batch.py --slot manual --force
python -X utf8 batch/run_batch.py --process-publish
python batch/monitor_server.py --open
python -m pytest tests -q
```
