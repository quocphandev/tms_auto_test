# Quy trình chạy batch TMS/IWS cho bộ testcase đầy đủ

Cập nhật: 28/11/2026 · Người ghi: Hoang Hien (히엔)
Tài liệu này ghi lại **toàn bộ quy trình**: từ file testcase trên Google Sheet, qua script test, batch tự chạy theo giờ, thông báo Slack, đến báo cáo và ghi lại kết quả. Đọc từ trên xuống là làm được; mục 12 là bảng lệnh nhanh.

Tài liệu liên quan: `docs/CAU_TRUC_THU_MUC.md` (sơ đồ thư mục), `batch/README.md` (chi tiết batch và Slack), `CLAUDE.md` (quy tắc bắt buộc).

## ⭐ Cập nhật 04/12/2026 — giảm SKIP/BLOCKED về 0 (ghi đè các mục cũ nếu mâu thuẫn)

- **Thang ưu tiên khi sinh script** (`tms-new-ticket.md` mục Chế độ batch): chỉ đọc → ghi `[QA-AI]` → dựng dữ liệu tiền điều kiện (`Runner.fixture`) → đổi tài khoản (`Runner.as_account`) → dò selector → mới `manual/skip`. Lý do skip mang mã chuẩn `SPEC_PENDING | NEED_DATA_FAILED | NEED_ACCOUNT | SELECTOR_UNKNOWN | NOT_GENERATED | NEED_WRITE_FLAG`. Kiểm kê: `python -X utf8 batch/skip_audit.py`.
- **Sinh script theo lô, không bỏ ca**: `gen.batch_cases` (20 ca/lô), `gen.max_rounds` (6 vòng/lượt), `gen.max_turns` + `gen.turns_per_case` (×4, trần `max_turns_cap`), `gen.timeout_min`=120. Sau mỗi vòng batch so `testcases.json` với `gen/cases.json` + `--list-cases`; ca chưa xử lý được gọi tiếp (cùng phiên Claude). Hết ngân sách mà còn thiếu → ca ghi `skip` mã `NOT_GENERATED` (hiện trong báo cáo/Slack, KHÔNG im lặng biến mất) và lượt sau sinh tiếp.
- **Sửa BLOCKED nhiều lần**: `repair.max_passes`=3, `repair.max_per_case`=3; đếm theo từng ca, lời nhắc kèm lý do lần trước ("thử cách khác"); lỗi y hệt sau khi sửa = không tiến triển → SKIP. Khi `create_data.enabled`, ca "Thiếu dữ liệu test" được sửa (dựng dữ liệu) thay vì SKIP thẳng.
- **`| sinh lại`** ở dòng kế hoạch: sinh lại/sửa script đã có một lần theo quy tắc mới.

## ⭐ Cập nhật 05/12/2026 — mọi ca đều phải được test, chỉ Q&A / thật sự bất khả mới SKIP

- **Điều tra trước khi skip** (`.claude/commands/tms-new-ticket.md`, `batch/gen_prompt.md`): đọc `screens/_shared/app_map.md` + `fixtures.py` → dò toàn app (sidebar, mọi route, thẻ dashboard, icon/popup) → tra Jira (comment, ticket cùng Epic, ticket upstream) → dựng dữ liệu nhiều bước bằng `R.fixture` + `R.as_account` (được dùng tài khoản test trong `.env` làm người duyệt/nhận). Skip (trừ `SPEC_PENDING`) phải có `investigation` ≥2 hướng.
- **`FEATURE_MISSING`**: spec có chức năng mà web không có (sau khi dò đủ) → ca viết `auto`, bước thiếu ghi **FAIL** kèm note "chưa có trên web — cần PM xác nhận (기준 확인)" + ảnh. Không skip.
- **Vòng điều tra sâu tự động** (`run_batch.remediate_skips`, cấu hình `batch/config.json → gen.skip_remediation`, mặc định 2 lượt/ca): sau lượt chạy, ca SKIP không phải `SPEC_PENDING` được Claude điều tra sâu, chuyển thành ca chạy được rồi batch chạy lại đúng các ca đó (chạy trước `repair_blocked`). Ca còn skip sau đủ vòng được liệt kê trong tin Slack.
- **Kho dùng chung `screens/_shared/`**: `app_map.md` (route, luồng nghiệp vụ, vai trò), `fixtures.py` (builder tái dùng). Claude lúc sinh script được ghi vào đây (và `screens/<ticket>/`).
- **Kiểm kê**: `python -X utf8 batch/skip_audit.py [--ticket HSERP-NNNN] [--fail-on-fixable]` nay đọc `report/merged_results.json` (gộp mọi lượt), có mã `FEATURE_MISSING`.

## ⭐ Cập nhật 30/11/2026 — batch tự quyết hơn, ít hỏi hơn (ghi đè các mục 4C, 8.1, 8.3 nếu mâu thuẫn)

**Chạy lại mỗi lượt (`config.json` → `plan.rerun_each_run`, bật mặc định):** mỗi lượt batch chạy lại **từ đầu tất cả màn đã `XONG`** ở lượt trước (màn `CHẠY DỞ` vì bị ngắt vẫn chạy tiếp các ca còn thiếu). Tắt (`false`) thì màn `XONG` được bỏ qua, chỉ chạy lại khi có `!` hoặc `| lặp`. Lưu ý Sheet: mỗi lượt chạy lại mà bạn trả lời `y` sẽ ghi thêm một cột Round (Round 1 → 2 → 3…) cho ca có kết quả giống lần trước (không upload lại), nên Round có thể hết cột; chỉ trả lời `y` khi thật sự muốn ghi.

**Tự quét Google Sheet (`config.json` → `scan`, bật mặc định):** đầu mỗi lượt batch đọc danh sách tab của Sheet (chỉ đọc). Tab có tên dạng `HSERP- <số> (<mã>)` mà **chưa có** trong `KE_HOACH_CHAY.txt` và **chưa bị tắt bằng `#`** sẽ được **tự thêm vào cuối file kế hoạch** (kèm chú thích `# [batch] MỚI từ Sheet <ngày>`) và chạy luôn trong lượt đó; tab chưa có script thì vào luồng sinh script bên dưới (mỗi lượt sinh tối đa `gen.max_screens_per_run` màn). Tối đa `scan.max_new_per_run` (5) tab mới mỗi lượt, phần còn lại để lượt sau. Tab không phải ticket (GNB, SNB, Common, 스토리 색인…) và tab trùng số ticket với màn đã có thì bỏ qua. **Muốn một màn không bao giờ chạy: thêm `#` đầu dòng (đừng xoá dòng).** Màn đã có script cũng được đọc lại Sheet mỗi lượt (`scan.sync_existing`, không tốn token); testcase đổi thì Slack báo, script không tự sửa. Xem thử không ghi: `python batch/run_batch.py --scan-tabs`. Lượt chạy có `--only` không tự thêm tab. Tắt cả hai: `scan.enabled=false` (chỉ chạy các dòng ghi tay).

Luồng cho mỗi màn trong `KE_HOACH_CHAY.txt`:

1. **Đọc Sheet** (`sheet_sync.py`, không tốn token) → `testcases.json`; ca nào Expected rỗng / Note có "confirm, cần xác nhận, ???" thì gắn cờ `unclear`.
2. **Claude chạy ngầm phân tích + sinh script** (chỉ khi màn chưa có script hoặc còn ca chưa rõ). Với ca `unclear`, Claude đọc **Jira (mô tả + toàn bộ comment) và Figma** qua MCP **chỉ-đọc** (`config.json` → `gen.mcp`), thứ tự tiêu chí PM > Sheet > Jira > Figma, ghi nguồn vào `gen/cases.json`. Không đủ thông tin → **SKIP kèm lý do**, **không hỏi Slack** (`gen.ask_questions=false`).
   - Cần đăng nhập connector **Atlassian** và **Figma** trên máy chạy batch (mở `claude`, gõ `/mcp`). Batch kiểm tra trước một lần/lượt (`claude mcp list`); chưa đăng nhập → 1 tin Slack cảnh báo và ca chưa rõ bị SKIP.
3. **Tự duyệt script** nếu có ca chạy thử ra PASS/FAIL thật (`gen.auto_approve=true`), chạy chính thức ngay; không có ca nào đạt → không dùng script (`LỖI SINH SCRIPT`).
4. **Chạy test** với `--evidence per-case` (script nào khai báo hỗ trợ trong `--list-cases`): mỗi ca một video `video/<TC>.webm` + ảnh `screenshots/<TC>/…`, có con trỏ chuột + khung đỏ.
5. **Ca BLOCKED** (không phải lỗi đăng nhập): Claude sửa **một lần** (`repair.max_passes`), chạy lại đúng các ca đó; còn BLOCKED → **SKIPPED + lý do**. Không hỏi Slack (`conflicts.ask_blocked=false`). Ca SKIP không ghi lên Sheet.
6. **Báo cáo** (Claude viết) → tin Slack **"Màn hoàn thành"**: kết quả, **ca bị bỏ qua + lý do**, token, link báo cáo và **câu hỏi upload `y`/`n` ngay trong tin đó** (trả lời trong thread của tin).
7. Trả lời `y` → `batch/publish_sheet.py` (dùng chung với `/tms-publish`): Drive `<Tên màn>/<Test case ID>/…`, Sheet ghi Role · **Round trống kế tiếp** · Actual Result · Evidence (link từng file) · Note · Executed date · TYPE. Không ghi đè ô có chữ, **trừ** khi kết quả khác Round trước (PASS↔FAIL) thì ghi đè Actual Result/Evidence/Note/Executed date. **Kết quả giống Round trước (PASS→PASS, FAIL→FAIL) và Evidence đã có → không upload lại**, chỉ ghi ô Round mới. Không có gì mới để làm → không hỏi.

Slack: tin bắt đầu (danh sách màn + chế độ) · mỗi 60 phút (đã chạy x/y màn, màn đang chạy + giai đoạn, các màn đã xong kèm token, vấn đề) · "Màn hoàn thành" · tổng kết (bảng từng màn + tổng token). Chỉ DM chính bạn, không gửi mật khẩu/token.

Cấu hình mới trong `batch/config.json`: `gen.ask_questions` · `gen.auto_approve` · `gen.mcp` (`enabled`, `allowed_tools`, `denied_tools`) · `repair.max_passes` · `conflicts.ask_blocked` (đã bỏ `publish.round_column`). Muốn hành vi cũ: `ask_questions=true`, `auto_approve=false`, `ask_blocked=true`, `repair.max_passes=0`.

Script mới phải hỗ trợ `--evidence per-case` bằng lớp `PerCase` trong `common/evidence.py` (mẫu: `screens/HSERP-1128/test_hserp1128.py`); đã áp dụng cho 1119, 1128, 1140, 1142.

---

## 1. Bức tranh tổng

```
Google Sheet (bộ testcase đầy đủ, mỗi ticket 1 tab)
        │  đọc bằng lệnh /tms-qa-test hoặc bằng tay
        ▼
Script test của từng ticket   screens/HSERP-NNNN/test_hserpNNNN.py   (Playwright, chỉ đọc, tự đăng nhập bằng .env)
        │  ghi ảnh, video, trace, results.json vào screens/<ticket>/evidence/runs/<lần chạy>/
        ▼
Batch  batch/run_batch.py  ◄── Windows Task Scheduler: 18:00 và 04:00 mỗi ngày
        │  chạy lần lượt các job bật trong config.json
        ├──► Slack DM: bắt đầu · báo tiến độ mỗi 1 giờ · tổng kết · hỏi-đáp
        ├──► batch/runs/LATEST.md  (tóm tắt mới nhất, có so với lượt trước)
        └──► tự dọn video/trace cũ hơn 14 ngày
        ▼
Người duyệt: xem tóm tắt → xác nhận lỗi → báo cáo HTML nháp → duyệt → trả lời `y` để đưa lên Drive + ghi Sheet / nháp comment Jira
```

Nguyên tắc xuyên suốt:
- **Mặc định chỉ đọc.** Không tạo, sửa, xóa dữ liệu trên hệ thống test. Ghi dữ liệu (tiền tố `[QA-AI]`) chỉ khi người dùng cho phép.
- **Ghi lên Jira, Sheet, Slack kênh chung: soạn nháp, chờ xác nhận.** Chỉ batch được nhắn DM cho chính người dùng. **Ngoại lệ:** batch chỉ đưa bằng chứng lên Drive và ghi vài cột (Round 3, Actual Result, Evidence, Executed date; không ghi đè ô đã có chữ) vào Sheet test case **sau khi bạn trả lời `y`** trong Slack (mục 8.3); không trả lời thì không làm gì.
- **Lỗi selector hoặc thiếu dữ liệu là `차단` (bị chặn), không phải `실패` (lỗi).**

---

## 2. Bộ testcase đầy đủ trên Google Sheet

| Mục | Giá trị |
|---|---|
| File chính | `TMS_TESTCASE_HOANG HIEN (히엔)` — ID `18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc` |
| Cách tổ chức | **Mỗi ticket 1 tab**, tên dạng `HSERP- <số ticket> (<mã IWS>)` |
| Dòng tiêu đề | Dòng chứa `Test case ID` (tab 1128 ở dòng 7); không cố định dòng |
| Cột chính | `Test case ID · Test Scenario · Step · Expected Result · Role · Round 1 · Round 2 · Actual Result · Evidence · Note · Executed date · TYPE` |
| Mã ca | `TC_<VIẾT TẮT>_<số>` (vd `TC_FUP_001` của ticket 1128) |
| Kết quả theo vòng | Cột `Round 1`, `Round 2`… (PASS / FAIL / PENDING) |

Các tab hiện có trong file:

| Tab | Ticket | Màn hình |
|---|---|---|
| `GNB`, `SNB` | — | Thanh điều hướng chung |
| `HSERP- 1119 (002)` | 1119 | |
| `HSERP- 1120 (003)` | 1120 | 내 업무 (Công việc của tôi) |
| `HSERP-1121 ~ 1125` | 1121–1125 | Nhóm 5 ticket chung 1 tab |
| `HSERP- 1126 (009)` | 1126 | |
| `HSERP- 1127 (010)` | 1127 | |
| `HSERP- 1128 (011)` | 1128 | 회의 후속 조치 (Việc sau cuộc họp) |
| `HSERP- 1129 (012)` | 1129 | |
| `HSERP- 1130 (013)` | 1130 | |
| `HSERP- 1131 (014)` | 1131 | |
| `HSERP- 1132 (015)` | 1132 | 임원회의 보고 (Báo cáo họp ban lãnh đạo) |
| `HSERP- 1133 (016)` | 1133 | 회의록 관리 (Quản lý biên bản họp) |
| `HSERP- 1137 (020)` | 1137 | 주요 일정 (Lịch chính) |
| `HSERP- 1138 (021)` | 1138 | |
| `HSERP- 1139 (022)` | 1139 | |
| `HSERP- 1140 (023)` | 1140 | |
| `HSERP- 1142 (025)` | 1142 | |

> Sheet mặc định trong `CLAUDE.md` và `/tms-qa-test` đã được đổi sang file này (`18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc`). File cũ `17ig9k…` có bộ cột khác (`실행 상태`, `판정 근거`…) và không dùng cho batch.

---

## 3. Hiện trạng tự động hóa (cái gì đã chạy được, cái gì chưa)

**Chỉ HSERP-1128 là sẵn sàng đưa vào batch.** Các script còn lại là bản nháp, selector chưa đối chiếu giao diện thật.

| Ticket | Script | Trạng thái | Trong batch |
|---|---|---|---|
| **1128** | `test_hserp1128.py` | Đã dò selector, chạy ổn, có quay video | **Bật** |
| 1128 (vai trò) | `test_hserp1128_roles.py` | Quan sát theo vai trò, chỉ đọc | Chưa đưa vào batch (chạy tay) |
| 1120 | `test_hserp1120.py` | Bản nháp, ca `01` đang báo FAIL chưa kiểm tra | Tắt |
| 1132 | `test_hserp1132.py` | Bản nháp, chưa chạy thật | Tắt |
| 1133 | `test_hserp1133.py` | Bản nháp, chưa chạy thật | Tắt |
| 1137 | `test_hserp1137.py` | Bản nháp, selector chưa đối chiếu | Tắt |
| 1119, 1121–1127, 1129–1131, 1138–1142 | **Chưa có script** | Cần viết (mục 6) | — |

**Phạm vi tự động của HSERP-1128 (25 ca):**

| Nhóm | Ca | Cách chạy |
|---|---|---|
| Tự động, chỉ đọc | 001–016, 024 (bước 1), 025 (18 ca) | `test_hserp1128.py` |
| Quan sát theo vai trò | 019 (bước 2), 021, 022, 023 | `test_hserp1128_roles.py` (chạy tay) |
| Chưa tự động | 017, 018, 019 (bước 1), 020, 024 (bước 2–3) | Cần ghi dữ liệu hoặc dựng quyền, làm tay khi được phép |

Điều này nghĩa là **"chạy batch cho cả file testcase" thực chất là chạy từng ticket đã có script**. Phần chưa có script phải viết thêm theo quy trình ở mục 6, mỗi ticket là một job trong batch.

---

## 4. Cách chạy

### 4.1 Chạy tay một ticket (để thử hoặc làm lại)

```powershell
cd "<thư mục dự án>"
python screens/HSERP-1128/test_hserp1128.py                       # tất cả ca tự động, tự đăng nhập bằng .env (tài khoản hien)
python screens/HSERP-1128/test_hserp1128.py --cases 004,007       # chỉ vài ca
python screens/HSERP-1128/test_hserp1128.py --account TRANG       # đổi tài khoản (HIEN, TRANG, HOANGNHAT, PHONG, PHONG2, QATEST02)
python screens/HSERP-1128/test_hserp1128.py --manual-login        # tự đăng nhập bằng tay (khi không dùng .env)
python screens/HSERP-1128/test_hserp1128.py --headless            # không hiện cửa sổ trình duyệt
```
Kết quả: `screens/HSERP-1128/evidence/runs/<ngày_giờ>_auto/` (ảnh, video, `data/results.json`, trace).

### 4.2 Chạy batch tay (thử đúng như lịch, không chờ giờ)

```powershell
cd "<thư mục dự án>"
python batch/run_batch.py --slot manual --force                    # chạy mọi job đang bật
python batch/run_batch.py --slot manual --force --only HSERP-1128  # chỉ 1 job
python batch/run_batch.py --prune-only --dry-run                   # xem sẽ dọn video/trace nào (chưa xóa)
```
Không có `--force` thì batch chỉ chạy khi giờ máy nằm trong khung 18:00–22:00 hoặc 04:00–06:00.

### 4.3 Chạy theo lịch (đã cài)

| Tác vụ Windows | Giờ chạy | Khung cho phép |
|---|---|---|
| `TMS_QA_Batch_Evening` | 18:00 hằng ngày | 18:00–22:00 |
| `TMS_QA_Batch_Morning` | 04:00 hằng ngày | 04:00–06:00 |

Điều kiện để chạy: **máy bật** (sleep thì tự đánh thức) và **Windows đang đăng nhập** (khóa màn hình vẫn được, đăng xuất thì không); có mạng; `.env` còn nguyên. Giờ theo giờ của máy.

Kiểm tra lịch:
```powershell
Get-ScheduledTask -TaskName "TMS_QA_Batch_*" | Get-ScheduledTaskInfo
```
Cột `LastTaskResult`: `0` là chạy thành công; `267011` nghĩa là chưa chạy lần nào.
Cài lại hoặc gỡ: `batch/install_tasks.ps1`, `batch/uninstall_tasks.ps1`.

### 4.4 Bật/tắt và thêm ticket vào batch

Sửa `batch/config.json`, mỗi ticket là một khối trong `jobs`:

```json
{"name": "HSERP-1234", "script": "test_hserp1234.py", "args": [],
 "results_glob": "evidence/HSERP-1234/runs/*_auto/data/results.json", "enabled": true}
```

| Khoá | Ý nghĩa |
|---|---|
| `enabled` | `true` bật, `false` tắt (không cần cài lại lịch) |
| `script` | Tên file script trong `screens/HSERP-NNNN/` |
| `args` | Tham số thêm cho script. **Không đưa `--allow-create`** nếu muốn batch chỉ đọc |
| `results_glob` | Đường dẫn tới `results.json` mà script sinh ra (tính từ thư mục gốc dự án) |
| `confirm_before` | `true` thì batch hỏi trên Slack trước khi chạy job này |

Các tham số chung: `account` (mặc định `HIEN`), `windows`, `job_timeout_min` (60 phút mỗi job), `slack` (`enabled`, `heartbeat_min`, `ask_timeout_min`), `retention.keep_days` (14).

**Trước khi bật một job mới, luôn thử một lần:**
```powershell
python batch/run_batch.py --slot manual --force --only HSERP-1234
```
Xem `batch/runs/LATEST.md` có kết quả hợp lý không (không toàn `BLOCKED`), rồi mới để `enabled: true`.

---

## 4A. File kế hoạch chạy (TXT): chỉ điền tên tab, batch tự lo phần còn lại

Bạn **điền tên các tab cần test vào file** `batch/KE_HOACH_CHAY.txt`, mỗi dòng một tab, theo thứ tự muốn chạy:

```
HSERP- 1140 (023)
HSERP- 1142 (025)
HSERP- 1128 (011)
```

Đến giờ (18:00, 04:00) batch đọc file, chạy lần lượt từng dòng và làm:

| Trạng thái màn | Batch làm gì |
|---|---|
| Chưa chạy | Chạy toàn bộ ca tự động của màn |
| `CHẠY DỞ` | **Chạy tiếp, chỉ các ca còn thiếu** (ca đã xong không chạy lại) |
| `XONG` | Bỏ qua |
| `LỖI` | Thử lại ở lượt sau (đã hỏi bạn qua Slack nếu không thể đi tiếp) |
| `THIẾU SCRIPT` | Chưa có script **và** không sinh được (tắt `gen.enabled`, hoặc đọc Sheet lỗi): bỏ qua màn này, nhắn Slack gợi ý `/tms-new-ticket`, **chạy tiếp các màn sau**. Bật `gen` thì batch tự đọc Sheet và nhờ Claude sinh script (mục 4C) |
| `ĐANG CHẠY` | Đang chạy. Nếu kẹt ở trạng thái này khi không có batch nào chạy thì lượt trước bị ngắt (máy tắt...); lượt sau tự lấy lại tiến độ |

Hết khung giờ mà chưa xong thì dừng, lượt sau chạy tiếp từ chỗ đang dở.

**Cú pháp**

| Viết | Nghĩa |
|---|---|
| `HSERP- 1128 (011)` | Một màn = **tên tab đúng như trong Google Sheet**. Thứ tự dòng = thứ tự chạy |
| `# …` (dòng bắt đầu bằng `#`) | Chú thích. Muốn **tắt** một màn: thêm `#` đầu dòng |
| `! HSERP- 1128 (011)` | **Chạy lại từ đầu một lần** (kể cả màn đã `XONG`). Batch nhớ đã xử lý nên dấu `!` còn đó cũng không reset lặp lại; muốn chạy lại nữa thì gỡ `!` rồi gõ lại |
| `HSERP- 1137 (020) \| ca=001,006` | Chỉ chạy vài ca |
| `HSERP- 1137 (020) \| lặp` | `XONG` rồi vẫn chạy lại ở khung giờ kế tiếp (theo dõi hồi quy) |
| `HSERP- 1140 (023), HSERP- 1142 (025)` | Nhiều tab trên một dòng, cách nhau dấu phẩy (khi batch ghi trạng thái sẽ tự tách mỗi tab một dòng) |

Mã ticket suy ra từ tên tab (`HSERP- 1128 (011)` → `HSERP-1128`); batch tự tìm script theo quy ước `screens/HSERP-1128/test_hserp1128.py`. Khối job trong `config.json` vẫn dùng được và ưu tiên hơn nếu bạn muốn đặt `args` riêng. Tab không có số ticket (`GNB`, `SNB`) hoặc chưa có script thì báo `THIẾU SCRIPT`.

**Trạng thái ghi cuối mỗi dòng** (do batch ghi; phần chữ bạn gõ khác được giữ nguyên):

```
HSERP- 1128 (011)    # [batch] XONG 25/25 · 2026-11-29 18:20 · PASS 15 FAIL 2 BLOCKED 1
```

**Việc thường làm**
- **Thêm màn:** thêm một dòng tên tab.
- **Chạy lại màn đã `XONG`:** gõ `! ` đầu dòng (hoặc `python batch/run_batch.py --reset "HSERP- 1128 (011)"`).
- **Chỉ chạy vài ca:** `| ca=011,013` sau tên tab.
- **Tạm dừng một màn:** thêm `#` đầu dòng.

**Lưu ý quan trọng**
- Tiến độ thật (nguồn đúng) lưu ở `batch/plan_state.json`; chú thích cuối dòng chỉ để bạn xem. Batch **đọc lại file ngay trước khi ghi** rồi chỉ vá phần `# [batch] …` của đúng dòng nên chỉnh sửa của bạn giữa lúc batch chạy không bị mất (dòng bạn xóa hoặc đổi tên tab thì ghi chú dòng đó bỏ qua).
- Không sửa tay phần `# [batch] …`.
- Muốn chạy theo kiểu cũ (các job bật trong `config.json`, bỏ qua file kế hoạch): thêm `--no-plan`, hoặc đặt `"plan": {"enabled": false}`.
- "Chạy tiếp từng ca" cần script hỗ trợ `--list-cases` và ghi `progress.json` (hiện có ở HSERP-1128). Script chưa hỗ trợ thì khi dở dang batch chạy lại cả màn.
- Nhật ký các lượt: `batch/runs/NHAT_KY.csv`. (File Excel cũ đã bỏ; xem lịch sử git nếu cần.)

Lệnh liên quan (từ thư mục gốc dự án):
```powershell
python batch/run_batch.py --plan-status      # xem tình trạng từng màn trong file kế hoạch
python batch/run_batch.py --plan-init        # tạo file kế hoạch mẫu nếu chưa có (không ghi đè)
python batch/run_batch.py --reset "HSERP- 1128 (011)"      # xóa tiến độ màn này (chạy lại từ đầu ở lượt sau)
python batch/run_batch.py --slot manual --force            # chạy theo kế hoạch ngay
python batch/run_batch.py --slot manual --force --only "HSERP- 1128 (011)"   # --only nhận tên tab hoặc mã HSERP-1128
```

---

## 4B. Báo cáo sau mỗi màn (do Claude viết) và token

Khi **một màn (ticket) test xong** (kế hoạch: trạng thái `XONG`), batch tự làm báo cáo theo khuôn mẫu HSERP-1128 (claude.ai/artifact `6G2s2E7P…`) rồi báo qua Slack:

1. Ghép kết quả các lượt chạy của màn (kể cả chạy dở rồi chạy tiếp) thành `report/merged_results.json`.
2. Gọi **Claude Code chạy ngầm** (`claude -p`) để đọc kết quả + ảnh + testcase và ghi `report/analysis.json` (phân loại từng ca, Kỳ vọng/Thực tế/Ghi chú, điểm cần xử lý, giới hạn, thuật ngữ Hàn–Việt). Claude chỉ có công cụ `Read, Glob, Grep, Write`, tối đa 15 lượt xử lý, tối đa 25 phút.
3. `batch/build_report.py` dựng `report/report.html` đúng khuôn mẫu (không dùng AI): tiêu đề, 6 ô tóm tắt (Đạt / Đạt một phần / Khác sheet / Nghi lỗi / Không đạt / Làm tay), **Điểm cần xử lý**, từng ca có video theo đoạn và ảnh phóng to được, giới hạn, bảng thuật ngữ.
4. Slack nhận 1 tin riêng cho màn đó: kết quả, **đường dẫn báo cáo** và **token Claude đã dùng để viết báo cáo màn đó**.

Báo cáo nằm ở `screens/<ticket>/evidence/runs/<lần chạy>/report/report.html` (mở trên máy này, dùng ảnh và video cùng thư mục). **Claude chạy ngầm không có công cụ Artifact nên không tự đăng lên claude.ai.** Muốn link Artifact: mở Claude Code và nhờ "publish báo cáo mới nhất".

**Token** là số **đo thật** từ chính lần gọi Claude (phần `usage` mà nó trả về), nên là token của riêng màn đó, không lẫn token của phiên Claude Code khác bạn đang dùng. Tin Slack ghi: tổng (vào + ra), vào, ra, đọc lại cache (rất lớn nhưng rẻ, không tính vào tổng), số lượt xử lý và chi phí quy đổi theo giá API. Mỗi lần gọi mất khoảng 27 nghìn token chỉ để khởi động; báo cáo đầy đủ thường vài trăm nghìn token. Ghi thêm vào cột `Token AI đã dùng`, cột `Báo cáo` trong file kế hoạch và sheet *Nhật ký*.

**Tiết kiệm token:** với ticket đặt `Lặp lại = Mỗi khung giờ`, nếu kết quả các ca **không đổi** so với báo cáo trước thì batch **không viết lại** (Slack ghi rõ "không viết báo cáo mới", token 0). Muốn luôn viết lại: `"report": {"when": "always"}` trong `batch/config.json`.

**Cần có** `screens/<ticket>/evidence/testcases.json` (kỳ vọng theo Sheet; Claude chạy ngầm không đọc được Google Sheet). Hiện có cho HSERP-1128. Ticket mới: lệnh `/tms-qa-test` lưu file này khi đọc Sheet. Thiếu file thì báo cáo vẫn viết nhưng không có Kỳ vọng.

**Khi Claude lỗi** (hết lượt, quá thời gian, không có lệnh `claude`, đăng nhập Claude hết hạn): batch vẫn dựng **báo cáo cơ bản không AI** từ kết quả script, Slack ghi rõ lý do và token đã tốn (nếu đo được). Tắt hẳn tính năng: `"report": {"enabled": false}`.

Cấu hình (`batch/config.json` → `report`): `enabled`, `when` (`on_change` | `always`), `max_turns` (15), `max_images` (6, số ảnh Claude được xem), `timeout_min` (25), `tester`, `claude_bin`, `model`.

Dựng lại báo cáo tay từ phân tích có sẵn: `python batch/build_report.py <thư_mục_lần_chạy_auto>`.

---

## 4C. Tab chưa có script: batch tự đọc Sheet và nhờ Claude sinh script (thêm 29/11/2026)

Khi một tab trong `KE_HOACH_CHAY.txt` **chưa có** `screens/HSERP-NNNN/test_hserpNNNN.py`, batch không bỏ qua nữa mà làm tiếp (bật/tắt ở `batch/config.json` → `gen.enabled`):

```
① Đọc Sheet (OAuth, không tốn token)   batch/sheet_sync.py → screens/<ticket>/evidence/testcases.json
② Claude chạy ngầm sinh script          batch/script_gen.py → claude -p (prompt batch/gen_prompt.md,
                                        quy tắc: .claude/commands/tms-new-ticket.md mục "Chế độ batch")
   làm TỪNG CA: viết → chạy thử riêng ca đó → ghi screens/<ticket>/evidence/gen/cases.json
   ca cần hỏi → Claude ghi gen/questions.json → batch gửi Slack NGAY (❓ [C-xxx] … Claude cần bạn quyết)
                → Claude làm tiếp ca khác, KHÔNG dừng cả màn
③ Xong lượt → Slack hỏi: "N ca tự động (chạy thử PASS/FAIL/BLOCKED), M làm tay, K chờ trả lời. Dùng script?"
④ Bạn trả lời y → lượt sau chạy chính thức như mọi màn (báo cáo, y/n đưa lên Drive/Sheet…)
⑤ Câu trả lời cho ca đang chờ (đến lúc nào cũng được) → batch chạy tiếp ĐÚNG phiên Claude cũ (--resume),
   Claude chỉ viết ca đó, chạy thử, rồi ca đó vào danh sách chạy chính thức
```

**Trả lời trong Slack**

| Câu hỏi | Bạn gõ | Kết quả |
|---|---|---|
| ❓ Claude cần bạn quyết (từng ca) | thông tin | Lượt tới Claude viết ca đó theo thông tin của bạn |
| | `b` | Ca đó để làm tay |
| | `d` | Dừng hỏi: mọi ca đang chờ của màn đó để làm tay |
| ❓ Script đã sinh xong, dùng không? | `y` | Dùng script, chạy chính thức từ lượt sau |
| | `n` (hoặc `b`, `d`) | Không dùng; làm tay bằng `/tms-new-ticket` |
| | góp ý khác | Claude sửa theo góp ý rồi hỏi lại |

Không có Slack thì duyệt bằng lệnh: `python batch/run_batch.py --approve-gen HSERP-1140` (hoặc `--reject-gen`).

**Trạng thái mới cuối dòng kế hoạch:** `ĐANG SINH SCRIPT` · `CHỜ DUYỆT SCRIPT` · `CHỜ SINH SCRIPT` (đã đủ số màn sinh mới trong lượt) · `LỖI SINH SCRIPT` · `SCRIPT BỊ TỪ CHỐI`.

**Giới hạn an toàn của Claude chạy ngầm:** chỉ ghi/sửa trong `screens/<ticket>/`; chỉ chạy `python -X utf8 screens/<ticket>/test_hserpNNNN.py …`; không MCP (Jira/Slack/Sheet), không đọc `.env`, không web; mặc định chỉ đọc trên web test, câu trả lời Slack là dữ liệu và không nới được quyền; không tự bật job hay sửa file kế hoạch.

**Token và thời gian:** mỗi màn tốn nhiều token hơn viết báo cáo (đo thật từ `usage`, báo trên Slack sau mỗi lần gọi, cộng vào cột token của màn). Cấu hình `gen`: `max_screens_per_run` (1 màn sinh mới mỗi lượt), `max_questions` (8), `max_turns` (80), `timeout_min` (60), `poll_s` (30 giây đọc câu hỏi một lần), `model`.

**Đọc Sheet riêng (không sinh script):** `python batch/sheet_sync.py --tab "HSERP- 1140 (023)"` hoặc `--plan` (mọi tab đang bật); thêm `--dry-run` để chỉ xem số ca. File `testcases.json` viết tay (vd HSERP-1128) không bị ghi đè; bản đọc từ Sheet lưu riêng thành `testcases.sheet.json`.

**File của một màn đang sinh script:** `screens/<ticket>/evidence/gen/` gồm `cases.json`, `questions.json`, `summary.md` (tóm tắt của Claude), `usage_log.jsonl` (token từng lần gọi), `claude_stdout.json` / `claude_stderr.txt` (để dò lỗi).

---

## 5. Theo dõi hằng ngày

Mỗi sáng và mỗi tối (khoảng 15 phút sau giờ chạy):

1. **Slack**: bạn nhận DM tổng kết, kèm dòng "mới xấu đi" hoặc "đã tốt lên" so với lượt trước.
2. **`batch/runs/LATEST.md`**: bảng PASS / FAIL / BLOCKED / SKIP từng job.
3. Có ca **mới xấu đi** (PASS chuyển FAIL hoặc BLOCKED): làm theo mục 7.
4. Trạng thái job `LOGIN_FAILED`, `TIMEOUT`, `ERROR`: xem mục 10.

Ý nghĩa trạng thái job: `DONE` chạy xong · `LOGIN_FAILED` không đăng nhập được · `TIMEOUT` quá 60 phút · `ERROR` script không sinh kết quả · `SKIPPED` bị bỏ qua · `NOT_RUN` batch đã dừng trước job này.

---

## 6. Thêm một ticket mới từ Sheet vào batch

Dùng khi ticket chưa có script (hoặc script nháp cần hoàn thiện). Mỗi ticket làm theo thứ tự:

1. **Đọc testcase.** Chạy `/tms-qa-test HSERP-xxxx` (có thể truyền kèm link Sheet, tên tab, link Figma). Lệnh đọc tab, đọc Jira (mô tả và toàn bộ comment của PM) và Figma.
2. **Phân loại từng ca**: tự động được (chỉ đọc) · cần ghi dữ liệu · cần nhiều tài khoản/quyền · thiếu dữ liệu. Chỉ nhóm đầu vào script batch.
3. **Viết script** `screens/HSERP-NNNN/test_hserpNNNN.py` theo mẫu `test_hserp1128.py`. Script phải đáp ứng "hợp đồng" với batch:

   | Yêu cầu | Lý do |
   |---|---|
   | Nhận `--headless`, `--account`, `--manual-login`, `--cases` | Batch gọi với `--headless --account <TÊN>` |
   | Đăng nhập qua `tms_auth` (`import tms_auth`) | Tự đăng nhập bằng `.env`, không in mật khẩu |
   | Ghi `data/results.json` có dạng `{"results": [{"tc": "...", "status": "PASS\|FAIL\|BLOCKED\|SKIP", ...}]}` | Batch đọc file này để tóm tắt và so sánh với lượt trước |
   | Lưu vào `screens/<ticket>/evidence/runs/<ngày_giờ>_auto/{screenshots,video,data,trace,report}/` | Đúng cấu trúc và để tự dọn video/trace |
   | Có `--list-cases` (in JSON `{"auto": [...], "manual": [...]}` rồi thoát, không mở trình duyệt) | Để batch biết script có những ca nào và chạy tiếp các ca còn thiếu |
   | Ghi `data/progress.json` (cùng dạng `results`) **sau mỗi ca** | Máy tắt hoặc quá giờ giữa chừng vẫn biết ca nào đã xong |
   | (Tùy chọn) ghi `"ai_tokens": {"in": N, "out": M}` trong `results.json` nếu script có dùng AI | Batch báo số token đã tiêu tốn cho màn đó trên Slack, Excel và nhật ký |
   | Mặc định **chỉ đọc**; ghi dữ liệu chỉ khi có `--allow-create` | An toàn khi chạy không người trông |
   | Lỗi selector/thiếu dữ liệu ghi `BLOCKED`, không ghi `FAIL` | Tránh báo lỗi giả |

4. **Chạy tay từng ca**, sửa selector tới khi ổn: `python screens/HSERP-NNNN/test_hserpNNNN.py --cases 001`. Mỗi lần chạy không ổn chuyển vào `_superseded/`.
5. **Dò kỹ ca FAIL**: xem ảnh và video để biết là lỗi thật hay lỗi script (kinh nghiệm ở 1128: bảng của app là `div` dạng grid chứ không phải `<table>`, dropdown không có `role=option`, bộ chọn tuần có nút `적용`).
6. **Thêm khối job vào `config.json`** với `enabled: false`, rồi thử `--only` như mục 4.4.
7. **Bật** (`enabled: true`) khi kết quả ổn định ít nhất vài lượt chạy tay.
8. **Cập nhật tài liệu**: tạo `screens/<ticket>/evidence/README.md` (theo mẫu của HSERP-1128), thêm dòng vào bảng mục 3, và `CLAUDE.md` nếu cần.

Gợi ý thứ tự làm: ticket có nhiều ca chỉ đọc (danh sách, lọc, hiển thị) làm trước; ticket nặng về ghi dữ liệu hoặc phân quyền làm sau và để ca thủ công.

---

## 7. Khi batch báo ca mới lỗi

1. Mở thư mục `screens/<ticket>/evidence/runs/<lần chạy mới nhất>/`.
2. Xem ảnh `screenshots/C<mã ca>_*.png` và, nếu cần, video `video/full_run.webm` (mốc từng ca nằm trong `data/results.json`: `video_start_s`, `video_end_s`).
3. **Xác nhận bằng chạy lại ca đó**: `python screens/HSERP-NNNN/test_hserpNNNN.py --cases <mã>`. Lỗi chỉ xảy ra một lần thì có thể do mạng hoặc dữ liệu thay đổi.
4. Phân loại:
   - **Lỗi sản phẩm** → `실패`. Soạn nháp comment Jira (kèm ảnh/video, bước tái hiện) và **chờ bạn duyệt** trước khi gửi.
   - **Lỗi script/selector** → `차단`, sửa script.
   - **Chưa rõ tiêu chí** → `기준 확인`, hỏi PM. Thứ tự nguồn tiêu chí: comment Jira đã chốt của PM, cột `판정 근거` / `Expected Result` trong Sheet, mô tả Jira, Figma.
5. Không tự đổi trạng thái Jira.

---

## 8. Slack: thông báo và hỏi-đáp

Batch nhắn **DM riêng cho bạn** qua Slack App (token trong `.env`).

| Khi nào | Nội dung |
|---|---|
| Bắt đầu | 1 tin |
| Mỗi 1 giờ nếu còn chạy | Tiến độ (lượt ngắn dưới 1 giờ thì không có) |
| Xong | Tổng kết từng job, ca FAIL, ca mới xấu đi / tốt lên, dung lượng dọn |
| Cần quyết định | 1 câu hỏi, bạn trả lời trong thread |

Cách trả lời: **trong thread của tin hỏi**, gõ `tiếp` · `bỏ qua` · `dừng` · `thử lại`, hoặc bấm reaction ✅ ⏭️ 🛑 🔁.

| Tình huống | Không ai trả lời thì |
|---|---|
| Job cần xác nhận (`confirm_before` hoặc `--allow-create`), job `TIMEOUT`/`ERROR` | Chờ 30 phút, **bỏ qua và chạy job kế** |
| Job `LOGIN_FAILED` (không thể đi tiếp) | **Chờ đến hết khung giờ** (tối đa 2 giờ 50 phút) rồi dừng; các job còn lại ghi `NOT_RUN` |

**Sau khi chạy xong MỖI MÀN (ticket), batch gửi ngay 1 tin riêng cho màn đó**: kết quả (PASS / FAIL / BLOCKED / SKIP, ca FAIL, ca mới xấu đi hoặc đã tốt lên) và dòng:

> 🔢 **Token AI đã tiêu tốn để chạy màn này: N** (vào … · ra …)

Màn chạy qua nhiều lượt (chạy dở rồi chạy tiếp) có thêm dòng token tích lũy. Tin tổng kết cuối lượt có "Token AI cả lượt". Số này cũng được ghi vào cột `Token AI đã dùng` trong file kế hoạch và sheet *Nhật ký*.

- Hiện batch chạy Playwright, **không gọi AI**, nên số này **luôn là 0**. Đó là số đo thật, không phải ước lượng. Số khác 0 chỉ xuất hiện khi một script có dùng AI và báo `"ai_tokens": {"in": N, "out": M}` trong `results.json`.
- Dòng tổng "Claude Code hôm nay / tháng này / còn lại" **đã tắt**. Bật lại bằng `"token_footer": true` trong `batch/config.json` → `slack`. Xem nhanh token Claude Code đã dùng: `python batch/tokens.py`. "Còn lại" chỉ tính được khi đặt `tokens.monthly_budget`, vì máy không lưu hạn mức gói Claude (xem hạn mức thật bằng `/usage` trong Claude Code).

**Câu hỏi gửi Slack** luôn nêu rõ: job/ticket nào, tab Sheet, lỗi gì, **tiến độ ticket (đã xong bao nhiêu ca, còn ca nào)**, vài dòng cuối của log, và thời gian chờ.

Thử kết nối bất cứ lúc nào:
```powershell
python batch/slack_notify.py --test        # gửi 1 tin thử
python batch/slack_notify.py --ask-test    # hỏi 1 câu, chờ bạn trả lời trong thread 2 phút
```
Không có token trong `.env` thì batch **vẫn chạy bình thường**, chỉ không nhắn (và job cần xác nhận bị bỏ qua).

---

### 8.1 Hỏi theo từng ca khi ca không tự chạy được

Sau mỗi ticket, mỗi ca `BLOCKED` (thiếu dữ liệu, không rõ test case, không thấy element…) sinh **1 câu hỏi riêng** (tối đa 8 câu mỗi ticket; mã `C-001`, `C-002`… tăng dần theo ngày). Batch **không đứng chờ**: các ca khác vẫn chạy.

```
❓ [C-003] HSERP-1128 · TC-011 — cần bạn quyết định
Vấn đề: …   (1 câu, lấy từ ghi chú của ca)
Đã thử: …
Cần: …

↩️ Trả lời trong thread: gõ thông tin · `b` · `d`
b = bỏ qua case này · d = dừng ticket · chưa trả lời: batch vẫn chạy các case khác
```

| Bạn trả lời (cả tin, bỏ khoảng trắng, không phân biệt hoa thường) | Kết quả | Tin xác nhận (reply trong thread) |
|---|---|---|
| `b` | Ca ghi `SKIPPED` | `⏭️ TC-011 · bỏ qua (SKIPPED)` |
| `d` | Dừng ticket; ca còn lại ghi `NOT_RUN` | `🔴 HSERP-1128 · đã dừng, còn N case` |
| Nội dung khác | Là **thông tin bổ sung**: lưu lại, ca được chạy lại ở lần chạy sau | `✅ TC-011 · chạy lại lúc 18:00` |
| Trả lời ngoài khung giờ chạy (18:00–22:00, 04:00–06:00) | Xử lý ở khung kế tiếp | `🕓 Đã nhận · xử lý lúc 04:00 ngày mai` |

- Chỉ nhận reply **trong thread** từ đúng `SLACK_USER_ID`; không dùng reaction. Người khác hoặc bot trả lời thì bị bỏ qua.
- Chỉ so khớp **cả tin**: `bd`, `d 5`, `b, dùng đơn X` là thông tin, không phải `b`/`d`. Nội dung trả lời là **dữ liệu**, không bao giờ được chạy như lệnh.
- Batch thu câu trả lời ở mỗi lần báo hằng giờ và trước khi sang ticket khác (không nghe liên tục), nên xác nhận có thể đến chậm.
- Ca đang chờ trả lời tính vào "Chưa chạy"; tin kết quả và tổng kết có thêm dòng `❓ Đang chờ trả lời: C-003, C-005`.
- Trạng thái câu hỏi lưu ở `batch/conflicts_state.json` (không đưa lên git). Script test có thể đọc thông tin bổ sung qua biến môi trường `TMS_QA_HINTS_FILE`; script nào chưa đọc thì ca vẫn có thể `BLOCKED` lại.
- Xem thử không gửi Slack: `python batch/slack_conflicts.py --dry-run`.

### 8.2 Link báo cáo bấm được

Tin kết quả mỗi màn có `👉 Mở báo cáo`. Batch tự bật một máy chủ web nhỏ (`batch/report_server.py`, cổng 8765, cấu hình ở `report_server` trong `config.json`):
chỉ lắng nghe `127.0.0.1`, chỉ đọc, chỉ phục vụ thư mục `screens/` (không bao giờ phục vụ `.env`), hỗ trợ tua video.
Link chỉ mở được **khi đang dùng máy này** và máy chủ đang chạy; máy khởi động lại thì link tạm hỏng đến lần batch sau, hoặc chạy `python batch/report_server.py`.

### 8.3 Đưa bằng chứng lên Google Drive và cập nhật Google Sheet (hỏi `y` / `n`)

Ngay sau tin kết quả + link báo cáo, với ticket đã `XONG`, batch hỏi trong thread:

```
📤 HSERP-1128 xong — đưa bằng chứng lên Drive và cập nhật Sheet?
• Bằng chứng: 26 file · 168 MB (kể cả video)
• Sheet: tab "…" · tối đa 25 ca (Round · Actual Result · Evidence · Executed date; không ghi đè ô đã có chữ)
• ⚠️ Ảnh/video có thể chứa dữ liệu thật; quyền xem theo thư mục Drive đích
↩️ Trả lời trong thread: `y` · `n`
không trả lời: không làm gì
```

| Bạn trả lời | Kết quả |
|---|---|
| `y` | Upload toàn bộ bằng chứng của các lần chạy (ảnh, video, trace, data, báo cáo) vào `<thư mục Drive đích>/<ticket>/<lần chạy>/` (giữ cấu trúc con; file đã có cùng tên thì bỏ qua), rồi **ghi Sheet** (xem dưới). Bot trả `✅ … Drive: <link> … Sheet: cập nhật N ca` |
| `n` | `⏭️ HSERP-1128 · không đưa lên Drive` |
| Không trả lời, hoặc nội dung khác `y`/`n` (`ok`, `yes`…), hoặc người khác trả lời | **Không làm gì** |

**Ghi Sheet** (file `TMS_TESTCASE_HOANG HIEN`; tab của ticket = cột `Tab Sheet` trong file kế hoạch; header là dòng chứa `Test case ID`, dò tự động, tab 1128 ở dòng 7, tab 1137 ở dòng 6), theo dòng có **Test case ID khớp**:
| Cột | Ghi gì | Khi nào |
|---|---|---|
| Cột Round (mặc định `Round 3`; đổi ở `publish.round_column` trong `config.json`) | `PASS` / `FAIL` (ánh xạ `publish.status_map`) | Chỉ khi tab **đã có** cột đó (bạn thêm cột Round 3 vào Sheet trước). Chưa có thì bỏ qua Round và tin xác nhận báo rõ |
| `Actual Result` | `[QA-AI <ngày>] <trạng thái> — <ghi chú ca>` (≤ 300 ký tự) | Chỉ ca `FAIL` / `BLOCKED` |
| `Evidence` | Link thư mục lần chạy trên Drive | Ca đã chạy (PASS/FAIL/BLOCKED) |
| `Executed date` | `YYYY.MM.DD` | Ca đã chạy |

**Không ghi đè ô đã có chữ** (số ô được giữ nguyên nằm trong tin xác nhận). Không đụng `Round 1`, `Round 2`, `Note` hay cột/dòng khác. Ca ngoài danh sách (`SKIP`, `NOT_RUN`) không được ghi. Mã ca không có trong Sheet được liệt kê trong tin xác nhận. Ghi bằng giá trị thô, không bao giờ thành công thức.

**Cấu hình** (trong `.env`; KHÔNG chia sẻ):
```
QA_SHEET_URL=<link Google Sheet test case>
QA_DRIVE_FOLDER_URL=<link thư mục Drive đích>
# Đăng nhập Google = OAuth bằng tài khoản của bạn (tổ chức chặn key service account).
# Không bắt buộc; mặc định %USERPROFILE%\.tms_qa\oauth-client.json và google-token.json (ngoài OneDrive)
# GOOGLE_OAUTH_CLIENT_FILE=
# GOOGLE_TOKEN_FILE=
```
Batch đăng nhập Google bằng **OAuth với chính tài khoản của bạn** (project Google Cloud `tms-qa-batch`, OAuth client loại *Desktop app*, Audience *Internal*), vì tổ chức chặn tạo key service account. Đặt file client ở `%USERPROFILE%\.tms_qa\oauth-client.json` (ngoài OneDrive), đăng nhập **một lần**: `python batch/google_login.py`, rồi kiểm tra chỉ đọc: `python batch/google_login.py --check`. Không cần share Sheet/Drive cho ai; mọi thay đổi trên Sheet/Drive hiện là do bạn thực hiện. Thư mục Drive đích phải là thư mục bạn được thêm file. Thu hồi: myaccount.google.com/permissions → *TMS QA Batch*, rồi xoá file token. Hướng dẫn tạo từng bước trên Google Cloud: `docs/CAI_DAT_KET_NOI.md`. Thiếu cấu hình thì batch chỉ nhắn 1 tin báo rồi bỏ qua bước này; lỗi khi upload/ghi chỉ báo tên lỗi hoặc lý do cấu hình (không đưa chi tiết có thể nhạy cảm).
Mỗi kết quả chỉ hỏi **một lần** (theo chữ ký kết quả); trạng thái lưu ở `batch/publish_state.json` (không đưa lên git). Việc upload chạy ở lần batch kế tiếp đọc được câu trả lời `y`.
Xem thử không gọi Google/Slack: `python batch/publish_evidence.py --ticket HSERP-1128 --dry-run`.

---

## 9. Bằng chứng, báo cáo và ghi lại kết quả

**Bằng chứng** nằm ở `screens/<ticket>/evidence/runs/<ngày_giờ>_<loại>/` (xem `docs/CAU_TRUC_THU_MUC.md`):
`screenshots/` ảnh · `video/full_run.webm` · `data/results.json` · `trace/trace.zip` · `report/` báo cáo.

**Tự dọn:** cuối mỗi lượt batch xóa video và trace **cũ hơn 14 ngày** (chỉ trong thư mục `video`, `trace`, `_video`; không đụng ảnh, dữ liệu, báo cáo, log). Giữ một lượt lại bằng cách tạo file rỗng `.keep` trong thư mục lượt đó. Hiện lượt `2026-11-28_1818_auto` đang có `.keep`.

**Báo cáo nháp** (hiện có công cụ cho HSERP-1128):
```powershell
python screens/HSERP-1128/make_report.py        # dùng lần chạy *_auto và *_roles mới nhất
```
Ra `…/<lần chạy>/report/report_draft.html`. Nội dung từng ca trong file công cụ được viết tay, cập nhật khi chạy lại.

**Sau khi duyệt báo cáo** mới được: publish (video lớn hơn 15 MB phải nén hoặc cắt theo ca), ghi cột `Round N` vào Sheet, soạn comment Jira. Mỗi việc đều qua nháp và chờ xác nhận.

**Đưa lên Drive + ghi Sheet** (`Round 3`, `Actual Result`, `Evidence`, `Executed date`) thì batch tự làm **sau khi bạn trả lời `y`** trong Slack: xem mục 8.3.

---

## 10. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Đến giờ mà không có lượt chạy | Máy tắt, hoặc Windows đã đăng xuất | Bật máy và đăng nhập Windows; xem `Get-ScheduledTaskInfo` |
| Có thư mục lượt chạy nhưng job `LOGIN_FAILED` | `.env` sai/thiếu, hoặc form đăng nhập đổi | Kiểm tra `HIEN_TEST_ID/PW` trong `.env`; xem `job_<tên>.log` |
| Job `ERROR` (không có `results.json`) | Script lỗi hoặc đường dẫn `results_glob` sai | Xem `job_<tên>.log`; chạy tay script đó |
| Job `TIMEOUT` | Trang chậm hoặc script kẹt | Chạy tay xem kẹt ở ca nào |
| Nhiều ca `BLOCKED` cùng lúc | Giao diện đổi, selector không còn đúng | Xem ảnh; sửa selector |
| Không nhận được DM Slack | Token hoặc quyền sai; hoặc chưa điền `.env` | `python batch/slack_notify.py --test` (in mã lỗi và gợi ý) |
| Slack lỗi `missing_scope` | Thiếu quyền `chat:write`, `im:write`, `im:history`, `reactions:read` | Thêm quyền ở Slack App rồi Reinstall to Workspace |
| Trả lời trong Slack mà batch không nhận | Trả lời ngoài thread, hoặc hết hạn chờ | Trả lời trong thread của tin hỏi; kiểm tra `ask_timeout_min` |
| "Đang có lượt batch khác chạy" | Có file khóa `batch/.lock` (quá 3 giờ thì batch coi là cũ và bỏ qua) | Xác nhận không còn tiến trình chạy rồi xóa `.lock` |
| Trạng thái `THIẾU SCRIPT` | Chưa có `screens/HSERP-NNNN/test_hserpNNNN.py` cho tab đó | Làm theo mục 6 (`/tms-new-ticket`), hoặc thêm `#` đầu dòng để tắt |
| Slack báo "không đọc được file kế hoạch" | File bị đổi tên hoặc xóa | Chạy `python batch/run_batch.py --plan-init` để tạo lại file mẫu (không ghi đè nếu còn) |
| Cuối dòng không có ghi chú trạng thái | File bị khóa bởi chương trình khác lúc ghi, hoặc bạn đổi tên tab trong lúc batch chạy | Lượt sau batch ghi lại; tiến độ thật xem bằng `--plan-status` |
| Ticket `XONG` nhưng muốn chạy lại | — | Gõ `! ` đầu dòng của tab đó, hoặc `--reset "<tab>"` |
| Ổ đĩa/OneDrive đầy | Video và trace nhiều | `python batch/run_batch.py --prune-only`; hạ `retention.keep_days` |
| In tiếng Hàn/Việt bị lỗi mã hóa | Cửa sổ lệnh Windows | Chạy `python -X utf8 ...` hoặc đặt `PYTHONIOENCODING=utf-8` |
| File tạo ra nằm sai thư mục | OneDrive có 2 thư mục `Tài liệu` (lỗi mã hóa ký tự) | Kiểm tra file nằm đúng trong thư mục có `CLAUDE.md` |

---

## 11. Bảo mật và những điều cần chốt

**Quy tắc đã áp dụng**
- Tự đăng nhập bằng `.env` được người dùng cho phép (28/11/2026), **chỉ với tài khoản test trong `.env`**. Mật khẩu không được in ra màn hình, log, kết quả, báo cáo hay gửi lên Jira/Slack.
- Slack: chỉ DM cho chính người dùng; chỉ gửi tên ticket, mã ca, số liệu, đường dẫn tương đối.
- Batch chỉ đọc. Dữ liệu tạo ra (nếu được phép) phải có tiền tố `[QA-AI]`.

**Cần chốt / việc còn lại**
1. **Chuyển `.env` ra ngoài OneDrive.** Hiện mật khẩu tài khoản test và token Slack đang đồng bộ lên cloud. Khi chuyển, sửa đường dẫn trong `common/tms_auth.py` và `batch/slack_notify.py`.
2. **Bot Slack hiện là `hserp_nightly_bot`** (app có sẵn của công ty, đã được thêm quyền). Xác nhận với team việc thêm 3 quyền mới là ổn, hoặc chuyển sang app riêng `TMS QA Batch` (file cấu hình `batch/slack_app_manifest.yml`).
3. ~~Sheet mặc định~~ **Đã chốt:** `18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc` (cập nhật trong `CLAUDE.md`, `/tms-qa-test`, `HUONG_DAN`).
4. **Figma**: node `660:23369` được cấp cho HSERP-1128 là màn 팀 현황, không phải 회의 후속조치. Cần link đúng để đối chiếu thiết kế.
5. **Đưa thêm ticket vào batch** theo mục 6 (chỉ 1128 đang bật).
6. **Chuyển bằng chứng cũ** của 1120, 1132, 1133, 1137 (`screens/HSERP-NNNN/evidence/auto_*`) sang cấu trúc `evidence/runs/` như 1128, rồi sửa `results_glob` trong `batch/config.json`.
6b. **Cài lại lịch Task Scheduler** sau khi di chuyển thư mục (lịch cũ trỏ vào `e2eatch
un_batch.py`): `powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1`.
7. **Token AI mỗi màn hiện luôn là 0** vì batch không gọi AI. Muốn con số có ý nghĩa cần thêm một bước dùng AI (vd Claude phân tích ca FAIL của từng màn qua API, cần API key); chưa làm, chờ bạn quyết định.
8. Dung lượng: khoảng 160 MB mỗi lượt (video và trace), 2 lượt mỗi ngày; sau khi tự dọn ổn định ở khoảng 4,5 GB.
9. **Google Drive/Sheet (mục 8.3):** cần OAuth client (`%USERPROFILE%\.tms_qa\oauth-client.json`), đăng nhập một lần bằng `python batch/google_login.py`, điền `QA_SHEET_URL` và `QA_DRIVE_FOLDER_URL` vào `.env`. Thêm cột `Round 3` vào tab của ticket trước khi cần ghi PASS/FAIL (chưa có thì batch chỉ ghi Evidence / Executed date / Actual Result). Mỗi lượt upload khoảng 170 MB (kèm video, trace) nên theo dõi dung lượng Drive.

---

## 12. Lệnh nhanh

Chạy từ thư mục gốc dự án (mở PowerShell: `cd "<thư mục dự án>"`).

| Việc | Lệnh |
|---|---|
| Chạy tay 1 ticket | `python screens/HSERP-1128/test_hserp1128.py` |
| Chạy vài ca | `python screens/HSERP-1128/test_hserp1128.py --cases 004,007` |
| Đổi tài khoản | `python screens/HSERP-1128/test_hserp1128.py --account TRANG` |
| Quan sát theo vai trò | `python screens/HSERP-1128/test_hserp1128_roles.py` |
| Chạy batch tay (mọi job bật) | `python batch/run_batch.py --slot manual --force` |
| Chạy batch tay 1 job | `python batch/run_batch.py --slot manual --force --only HSERP-1128` |
| Xem tóm tắt mới nhất | mở `batch/runs/LATEST.md` |
| Kế hoạch: sửa danh sách tab | mở `batch/KE_HOACH_CHAY.txt` bằng Notepad (mỗi dòng một tab) |
| Kế hoạch: xem tình trạng | `python batch/run_batch.py --plan-status` |
| Kế hoạch: chạy ngay | `python batch/run_batch.py --slot manual --force` |
| Xem token đã dùng | `python batch/tokens.py` |
| Sinh báo cáo nháp 1128 | `python screens/HSERP-1128/make_report.py` |
| Xem trace | `npx playwright show-trace evidence/<ticket>/runs/<lần chạy>/trace/trace.zip` |
| Dọn thử video/trace cũ | `python batch/run_batch.py --prune-only --dry-run` |
| Dọn thật | `python batch/run_batch.py --prune-only` |
| Thử Slack | `python batch/slack_notify.py --test` · `python batch/slack_notify.py --ask-test` |
| Xem thử tin hỏi theo ca (không gửi) | `python batch/slack_conflicts.py --dry-run` |
| Xem thử bước Drive + Sheet (không gọi Google) | `python batch/publish_evidence.py --ticket HSERP-1128 --dry-run` |
| Bật máy chủ link báo cáo | `python batch/report_server.py` |
| Xem lịch Windows | `Get-ScheduledTask -TaskName "TMS_QA_Batch_*" \| Get-ScheduledTaskInfo` |
| Cài lịch | `powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1` |
| Gỡ lịch | `powershell -ExecutionPolicy Bypass -File batch\uninstall_tasks.ps1` |
| Đọc testcase và làm báo cáo cho ticket mới | trong Claude Code: `/tms-qa-test HSERP-xxxx` |
