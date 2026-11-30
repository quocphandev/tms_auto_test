# Hướng dẫn sử dụng cho người mới — TMS/IWS QA tự động

Dành cho người **chưa từng dùng** bộ công cụ này. Đọc từ trên xuống, làm theo từng bước là chạy được.
Cập nhật: 2026-11-29, khớp với source hiện tại. Bản tổng hợp kỹ thuật chi tiết hơn: `docs/README.md`. Quy tắc bắt buộc: `CLAUDE.md`.

---

## 0. Công cụ này làm gì?

Kiểm thử web **TMS/IWS** (môi trường Test: `https://d36zje9iki0bfb.cloudfront.net`) tự động:

1. Đọc **test case** từ Google Sheet (mỗi ticket Jira = 1 tab).
2. Chạy **script Playwright** (một trình duyệt tự bấm theo từng test case), chụp ảnh làm bằng chứng.
3. Ra kết quả từng ca: `PASS` · `FAIL` · `BLOCKED` · `SKIP`.
4. **Batch** chạy tự động mỗi ngày (18:00 và 04:00), báo cho bạn qua **Slack**, viết **báo cáo HTML** (Claude chạy ngầm viết).
5. Khi bạn đồng ý (trả lời `y` trên Slack), đưa **ảnh/video** lên **Google Drive** và ghi kết quả vào **Google Sheet**.

**Mặc định công cụ chỉ ĐỌC trên web test** — không tạo, sửa, xóa dữ liệu. Không tự đăng gì lên Jira. Không tự nhắn ai ngoài DM cho chính bạn.

### Ý nghĩa 4 kết quả

| Kết quả | Nghĩa | Bạn làm gì |
|---|---|---|
| `PASS` | Đạt | Không cần |
| `FAIL` | Màn hình khác mong đợi | **Chạy lại đúng ca đó bằng tay trước khi kết luận là lỗi** |
| `BLOCKED` (차단, bị chặn) | Không kết luận được: lỗi selector hoặc thiếu dữ liệu | Không phải lỗi sản phẩm; sửa script hoặc chuẩn bị dữ liệu |
| `SKIP` | Ca chưa tự động hóa (cần ghi dữ liệu, nhiều tài khoản, xem bằng mắt…) | Làm tay |

Ghi chú tiếng Hàn: 통과 (đạt) · 실패 (lỗi) · 차단 (bị chặn) · 기준 확인 (cần xác nhận tiêu chí với PM).

---

## 1. Cài đặt (làm một lần)

> Các bước này chưa được thử lại trên một máy hoàn toàn mới; nếu vướng, xem mục 9.

### 1.1 Yêu cầu
- Windows, Python 3 (chỉ đã chạy thử trên Python 3.14; chưa kiểm tra phiên bản tối thiểu), kết nối mạng mở được web TMS.
- Cài thư viện (chưa có file `requirements.txt`, nên cài tay):
  ```powershell
  pip install playwright google-api-python-client google-auth-oauthlib openpyxl pytest
  python -m playwright install chromium
  ```
- Claude Code (lệnh `claude`) đã đăng nhập: batch dùng nó để viết báo cáo và sinh script. Kiểm tra: `claude --version`.
- Slack App của nhóm (tùy chọn nhưng nên có): xem `docs/Slack_App_Setup.md`.

### 1.2 Tạo file `.env` ở thư mục gốc dự án
Chép từ `.env.example` rồi điền. **Khóa thật mà code đọc** (lưu ý: `.env.example` còn ghi cũ rằng không cần mật khẩu, thực tế script tự đăng nhập nên cần cả `_TEST_PW`):

| Khóa | Ý nghĩa |
|---|---|
| `HIEN_TEST_ID`, `HIEN_TEST_PW` | Tài khoản test mặc định. Tương tự cho `TRANG`, `HOANGNHAT`, `PHONG`, `PHONG2`, `QATEST02` |
| `SLACK_BOT_TOKEN`, `SLACK_USER_ID` | Để batch nhắn DM cho bạn. Thiếu thì batch vẫn chạy, chỉ không nhắn |
| `QA_SHEET_URL` | Link Google Sheet chứa test case (và là nơi ghi kết quả) |
| `QA_DRIVE_FOLDER_URL` | Link thư mục Drive nhận ảnh/video |
| `GOOGLE_OAUTH_CLIENT_FILE`, `GOOGLE_TOKEN_FILE` | Tùy chọn; mặc định `%USERPROFILE%\.tms_qa\` |

Quy tắc an toàn: **không bao giờ** in, dán, gửi mật khẩu hay token vào chat, log, báo cáo, Jira, Slack. Chỉ dùng các tài khoản test có trong `.env`. Thư mục này nằm trong OneDrive (đồng bộ lên cloud), nên nên chuyển `.env` ra ngoài khi có thể.

### 1.3 Đăng nhập Google một lần (để đọc Sheet và upload Drive)
1. Đặt file OAuth client (loại *Desktop app*) vào `%USERPROFILE%\.tms_qa\oauth-client.json` (ngoài OneDrive).
2. Chạy:
   ```powershell
   python batch/google_login.py          # đăng nhập, mở trình duyệt
   python batch/google_login.py --check  # kiểm tra chỉ đọc: mở được Sheet và thư mục Drive chưa
   ```
   Kết quả đúng sẽ ghi `Sheet OK: … · N tab` và `Drive OK: thư mục '…' · được thêm file: có`.

### 1.4 Cài lịch chạy tự động (nếu muốn batch chạy hằng ngày)
```powershell
powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1
```
Tạo 2 tác vụ trong Task Scheduler: `TMS_QA_Batch_Evening` (18:00, khung 18:00–22:00) và `TMS_QA_Batch_Morning` (04:00, khung 04:00–06:00). Cần **máy bật và Windows đang đăng nhập** (khóa màn hình vẫn được). Gỡ lịch: `batch\uninstall_tasks.ps1`.

---

## 2. Bản đồ thư mục

```
CLAUDE.md                 quy tắc bắt buộc của dự án
.env                      tài khoản + token (KHÔNG chia sẻ)
common/tms_auth.py        đăng nhập tự động bằng .env
screens/HSERP-NNNN/       mỗi màn một thư mục
   test_hserpNNNN.py      script test của màn đó
   evidence/              bằng chứng và kết quả (xem mục 5)
batch/                    batch tự động
   KE_HOACH_CHAY.txt      ★ file kế hoạch: bạn chỉ cần sửa file này
   config.json            cấu hình batch (ít khi sửa)
   run_batch.py           chương trình chính của batch
   monitor_server.py      web theo dõi batch
   runs/LATEST.md         tóm tắt lượt chạy gần nhất
tests/                    test tự động của batch (python -m pytest tests -q)
docs/                     tài liệu (file này, README.md, QUY_TRINH_BATCH.md…)
.claude/commands/         các lệnh /tms-… trong Claude Code
```

Bảng mã màn ↔ ticket có trong `README.md` ở thư mục gốc. Tên tab trong Sheet có dạng `HSERP- 1133 (016)` (số ticket và mã IWS).

---

## 3. Chạy thử nhanh (10 phút, không cần batch)

Chạy **một màn** bằng tay để làm quen:

```powershell
cd <thư mục dự án>
python -X utf8 screens/HSERP-1133/test_hserp1133.py --headless
```

- `-X utf8` giúp in tiếng Hàn/Việt không lỗi. Luôn dùng.
- Bỏ `--headless` nếu muốn **xem trình duyệt chạy**.
- Script tự đăng nhập bằng tài khoản `HIEN` trong `.env`.
- Chạy xong in bảng tổng kết `PASS / FAIL / BLOCKED / SKIP`; mã thoát là `1` nếu có FAIL hoặc BLOCKED.

Các tham số thường dùng:

| Cờ | Ý nghĩa |
|---|---|
| `--cases 013,014` | chỉ chạy các ca này |
| `--account TRANG` | dùng tài khoản khác trong `.env` |
| `--manual-login` | tự đăng nhập tay (khi không dùng `.env`) |
| `--headless` | không hiện cửa sổ trình duyệt |
| `--allow-create` | cho phép **tạo dữ liệu thật** (tiền tố `[QA-AI]`). **Đừng dùng khi chưa được phép**, và đừng dùng ở lần chạy đầu |

Xem kết quả ở `screens/HSERP-1133/evidence/` (mục 5).

---

## 4. Chạy batch

### 4.1 Khai báo màn nào cần chạy: file `batch/KE_HOACH_CHAY.txt`

Mỗi dòng là **tên tab đúng như trong Google Sheet**; thứ tự dòng là thứ tự chạy.

```
HSERP- 1133 (016)
HSERP- 1132 (015)
# HSERP- 1137 (020)                      ← dấu # ở đầu = tắt màn này
! HSERP- 1128 (011)                      ← dấu ! = chạy lại từ đầu một lần
HSERP- 1137 (020) | ca=001,006           ← chỉ chạy vài ca
HSERP- 1137 (020) | lặp                  ← xong vẫn chạy lại mỗi khung giờ
HSERP- 1140 (023) | acc=HOANGNHAT      ← chạy màn này bằng tài khoản khác trong .env (vd màn cài đặt cần 시스템관리자)
```

Cuối dòng, batch tự ghi trạng thái (đừng sửa phần `# [batch] …`). Các trạng thái:

| Trạng thái | Nghĩa |
|---|---|
| `CHƯA CHẠY` | sẽ chạy ở lượt tới |
| `ĐANG CHẠY` | đang chạy |
| `CHẠY DỞ` | chạy chưa hết; lượt sau chạy tiếp ca còn thiếu |
| `XONG` | đã xong, lượt sau bỏ qua |
| `LỖI` | lỗi (thường đăng nhập), sẽ thử lại |
| `THIẾU SCRIPT` | chưa có script cho tab này |
| `ĐANG SINH SCRIPT` / `CHỜ DUYỆT SCRIPT` / `CHỜ SINH SCRIPT` | Claude đang sinh script / chờ bạn duyệt / chờ lượt sau (mỗi lượt chỉ sinh 1 màn mới) |

**Tài khoản theo màn (`acc=`):** mặc định batch chạy mọi màn bằng `account` trong `config.json` (hiện `HIEN`, vai trò 사용자 là người dùng thường). Màn cần quyền cao hơn (vd 설정 > 업무 기준 chỉ Admin/System Admin thấy) thì thêm `| acc=<TÊN>` vào dòng của tab, nếu không các ca sẽ `BLOCKED` vì "không vào được màn". Vai trò đã dò (2026-11-29): `hien`/`phong`/`qatest02` = 사용자 · `trang` = 관리자 (Admin) · `hoangnhat` = 시스템관리자 (System Admin).

Lưu ý khi đặt tên tab:
- Mã ticket suy ra từ số trong tên tab. **Hai tab cùng số ticket** (ví dụ `1137 (020)` và `1137 (022)`) sẽ bị lẫn tiến độ.
- Tab không có số ticket (`GNB`, `SNB`, `Common`) không xử lý được.
- Tab gộp (`HSERP-1121 ~ 1124`) được coi là ticket đầu (1121).

### 4.2 Các lệnh batch

```powershell
python -X utf8 batch/run_batch.py --plan-status                       # xem tình trạng từng màn (an toàn, chỉ đọc)
python -X utf8 batch/run_batch.py --slot manual --force               # chạy NGAY theo kế hoạch (không chờ 18:00/04:00)
python -X utf8 batch/run_batch.py --slot manual --force --only "HSERP- 1133 (016)"   # chỉ một màn
python -X utf8 batch/run_batch.py --reset "HSERP- 1133 (016)"         # xóa tiến độ màn này (chạy lại từ đầu ở lượt sau)
python -X utf8 batch/run_batch.py --prune-only --dry-run              # xem sẽ dọn video/trace nào (chưa xóa)
```

Lưu ý: `--force` bỏ qua giới hạn khung giờ. Lệnh chạy batch **gọi Claude** (viết báo cáo, có thể sinh script) nên **tốn token**, và **nhắn Slack** cho bạn. Khoảng 0,3 USD token mỗi màn viết báo cáo.

### 4.3 Batch tự chạy theo lịch
Chỉ cần máy bật. Mỗi lượt: chạy các màn trong kế hoạch → báo Slack → viết báo cáo → hỏi bạn `y`/`n` về upload. Hết khung giờ mà chưa xong thì dừng, lượt sau chạy tiếp. Kiểm tra lịch:
```powershell
Get-ScheduledTask -TaskName "TMS_QA_Batch_*" | Get-ScheduledTaskInfo
```
`LastTaskResult` bằng `0` là thành công.

---

## 5. Đọc kết quả

### 5.1 Ở đâu
`screens/<ticket>/evidence/`. Có hai kiểu thư mục tùy script:

| Kiểu | Đường dẫn | Dùng cho |
|---|---|---|
| Mới | `evidence/runs/<ngày_giờ>_auto/{screenshots,video,data,trace,report}/` | HSERP-1128 |
| Cũ | `evidence/auto_<ngày>_<giờ>/` (ảnh và `results.json` nằm ngay trong đó) | 1120, 1132, 1133, 1137 |

Giờ trong tên thư mục kiểu cũ là giờ Hàn Quốc, không phải giờ máy bạn.

| File | Nội dung |
|---|---|
| `results.json` (hoặc `data/results.json`) | kết quả từng ca: mã, tên, trạng thái, ghi chú |
| `*.png` | ảnh từng bước |
| `video/full_run.webm` | video cả lượt (kiểu mới) |
| `trace.zip` | xem lại thao tác: `python -m playwright show-trace trace.zip` |
| `report/report.html` | báo cáo (mở trong trình duyệt) |

### 5.2 Báo cáo
Batch viết báo cáo HTML sau mỗi màn xong. Mở bằng link `http://localhost:8765/<ticket>/evidence/<lần chạy>/report/report.html` (Slack gửi sẵn link này) hoặc mở trực tiếp file `report.html`. Link cần máy chủ báo cáo đang chạy: `python batch/report_server.py` (batch tự bật khi gửi link).

Trong báo cáo, mỗi ca được xếp loại: `pass` · `part` (kiểm được một phần) · `diff` (khác Sheet, cần người viết đặc tả xác nhận) · `sus` (nghi lỗi) · `fail` (chắc chắn lỗi) · `man` (làm tay). Phần "Điểm cần xử lý" liệt kê các ca đáng chú ý.

### 5.3 Tóm tắt lượt batch
- `batch/runs/LATEST.md`: bảng kết quả lượt gần nhất, có so với lượt trước (ca mới xấu đi / tốt lên).
- `batch/runs/<lượt>/job_<ticket>.log`: log chi tiết từng màn.
- Slack DM.

---

## 6. Web theo dõi batch

```powershell
python batch/monitor_server.py --open       # mở http://localhost:8766
```

Trang tự làm mới mỗi 3 giây, chỉ đọc, chỉ xem được trên máy này. Hiện:
- **Batch** đang chạy hay không (và PID, số phút).
- **Lịch** Task Scheduler (lần chạy tiếp theo).
- **Bảng các màn** trong kế hoạch: trạng thái, số ca xong, thanh PASS/FAIL/BLOCKED/SKIP, danh sách từng ca, link báo cáo.
- **Upload Drive / ghi Sheet:** đề nghị đang chờ `y`/`n`, và tiến độ file khi đang upload.
- **Log** mới nhất.

Cửa sổ chạy `monitor_server.py` phải mở thì trang mới hoạt động.

---

## 7. Trả lời trên Slack

Batch nhắn DM cho bạn. **Trả lời trong thread (trả lời ngay dưới tin của bot)**, gõ **cả tin**, chỉ đúng từ khóa. Tin có thêm chữ khác không được tính là lệnh.

| Tin của bot | Bạn gõ | Kết quả |
|---|---|---|
| `❓ [C-021] HSERP-1140 · TC_WST_002 — ca bị chặn (BLOCKED), cần bạn quyết định` | `t` · thông tin cần bổ sung · `b` · `d` | `t`: **test tay**, batch không chạy lại ca này (tin ghi sẵn lệnh `/tms-qa-test …` để bạn làm tay) · thông tin: ca chạy lại ở lượt sau · `b`: bỏ qua ca · `d`: dừng cả ticket |
| `❓ Script đã sinh xong, dùng không?` (màn chưa có script) | `y` · `n` · góp ý | `y`: dùng script, chạy chính thức từ lượt sau · `n`: không dùng, làm tay · góp ý: Claude sửa rồi hỏi lại |
| `📤 <ticket> xong — đưa bằng chứng lên Drive và cập nhật Sheet?` | `y` · `n` | `y`: upload và ghi Sheet · `n` hoặc không trả lời: **không làm gì** |

Tin hỏi cho ca BLOCKED nêu rõ: **ca nào** (mã, tên, nội dung kiểm tra) · **vì sao bị chặn** (ghi chú của script, loại nguyên nhân, gợi ý) · **chạy bằng tài khoản nào** · **lệnh test tay** gợi ý.

Chỉ tin trả lời của đúng `SLACK_USER_ID` được nhận; gõ cả tin, đúng các từ khóa `y`/`n`/`b`/`d`/`t`. Không có Slack thì duyệt script bằng lệnh `python batch/run_batch.py --approve-gen HSERP-1119`.

---

## 8. Upload lên Drive và ghi Google Sheet (chỉ sau khi bạn trả lời `y`)

**Lên Drive:** chỉ **ảnh và video** (`.png .jpg .jpeg .gif .webp .bmp .webm .mp4 .mov .mkv`). Không đưa `results.json`, trace, báo cáo, log lên. Cấu trúc: `<thư mục Drive>/<ticket>/<lần chạy>/…`.

**Vào Google Sheet** (đúng dòng có `Test case ID` khớp, trong tab của ticket):

| Cột | Ghi gì |
|---|---|
| `Round 3` (đổi ở `config.json` → `publish.round_column`) | `PASS` hoặc `FAIL`. **Bỏ qua nếu tab chưa có cột này**: bạn tự thêm cột `Round 3` vào tab trước |
| `Actual Result` | `[QA-AI <ngày>] <trạng thái> — <ghi chú>`, chỉ ca FAIL/BLOCKED |
| `Evidence` | link thư mục lượt chạy trên Drive (ca PASS/FAIL/BLOCKED) |
| `Executed date` | ngày `YYYY.MM.DD` (ca PASS/FAIL/BLOCKED) |

Cam kết an toàn: **không ghi đè ô đã có chữ**; không đụng `Round 1`, `Round 2`, `Note`, `TYPE` hay cột khác; ca `SKIP` không được ghi. Tab phải có đủ các cột `Test case ID`, `Actual Result`, `Evidence`, `Executed date`, nếu thiếu batch báo lỗi và không ghi gì.

Nếu ghi Sheet **không cập nhật được ca nào**, batch báo lỗi trên Slack (không còn báo "xong" giả).

---

## 9. Làm tay với Claude Code: các lệnh `/tms-…`

Mở Claude Code trong thư mục dự án, gõ:

| Lệnh | Làm gì |
|---|---|
| `/tms-qa-test HSERP-1128` | Chạy test một ticket: đọc Sheet + Jira (cả comment PM) + Figma, chạy script nếu có, thao tác UI phần còn lại, soạn **báo cáo nháp** và dừng chờ bạn duyệt. Dùng cho ticket mới hoặc ca khó |
| `/tms-new-ticket` | Dựng khung cho ticket mới (script, thư mục bằng chứng, dòng kế hoạch) |
| `/tms-triage` | Điều tra một ca FAIL/BLOCKED (chạy lại, so với lượt trước) và soạn **nháp** comment/bug Jira |
| `/tms-batch-status` | Xem nhanh tình trạng batch (lượt gần nhất, kế hoạch, câu hỏi Slack đang chờ, lịch) |
| `/tms-cleanup` | Liệt kê dữ liệu `[QA-AI]` đã tạo trên web test và, sau khi bạn đồng ý, dọn đúng các mục đó |

Mọi lệnh ghi lên Jira đều **chỉ soạn nháp**, chờ bạn xác nhận; không tự đổi trạng thái Jira.

---

## 10. Màn nào chưa có script thì sao?

Thêm tên tab vào `KE_HOACH_CHAY.txt`. Khi batch chạy:
1. Đọc Sheet → `screens/<ticket>/evidence/testcases.json`.
2. Claude chạy ngầm **sinh script**, làm từng ca (viết → chạy thử → ghi kết quả). Ca cần hỏi sẽ gửi câu hỏi Slack (`b`/`d`/thông tin).
3. Xong lượt, Slack hỏi "Dùng script?": trả lời `y` thì lượt sau chạy chính thức.

Giới hạn: mỗi lượt chỉ sinh **1** màn mới. Claude chỉ ghi trong `screens/<ticket>/`, không đụng Jira, Slack, `.env`.
Tình trạng hiện tại: 1128 là script ổn định nhất; 1120, 1132, 1133, 1137 là **bản nháp** (nhiều `BLOCKED`/`SKIP`, selector chưa kiểm chứng kỹ); 1119 do Claude sinh và đã duyệt.

---

## 11. Công việc hằng ngày

1. **Sáng/tối (khoảng 15 phút sau 18:00 và 04:00):** xem Slack DM và `batch/runs/LATEST.md`.
2. Có ca **mới xấu đi** (PASS → FAIL/BLOCKED): xem ảnh trong thư mục lượt chạy, **chạy lại đúng ca** bằng `python -X utf8 screens/HSERP-NNNN/test_hserpNNNN.py --cases <mã>`.
3. Phân loại: lỗi sản phẩm → `FAIL`, soạn nháp bug Jira (`/tms-triage`); lỗi script → `BLOCKED`, sửa script; chưa rõ tiêu chí → hỏi PM (`기준 확인`).
4. Trả lời các câu hỏi `❓` và lời đề nghị `📤` trên Slack nếu có.
5. Thỉnh thoảng: dọn dữ liệu `[QA-AI]` bằng `/tms-cleanup`, kiểm tra dung lượng `screens/` (batch tự xóa video/trace cũ hơn 14 ngày).

**Thứ tự nguồn tiêu chí PASS/FAIL:** comment Jira đã chốt của PM → cột `판정 근거`/`Expected Result` trong Sheet → mô tả Jira → Figma. Một kiểm tra **fail 3 lần liên tiếp thì dừng và hỏi**, đừng cố cho qua.

---

## 12. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Đến giờ mà không có lượt chạy | Máy tắt, hoặc Windows đã đăng xuất | Bật máy và đăng nhập; xem `Get-ScheduledTaskInfo` |
| `LOGIN_FAILED` / `LỖI` | `.env` sai hoặc thiếu `<TÊN>_TEST_ID/PW`; form đăng nhập đổi | Kiểm tra `.env`; xem `batch/runs/<lượt>/job_<ticket>.log` |
| Nhiều ca `BLOCKED` cùng lúc | Giao diện đổi, selector không còn đúng | Xem ảnh; sửa selector |
| Lỗi in tiếng Hàn/Việt lúc chạy lệnh | Mã hóa cửa sổ lệnh Windows | Dùng `python -X utf8 …` |
| `Đang có lượt batch khác chạy -> bỏ qua` | File khóa `batch/.lock` còn (quá 3 giờ batch coi là cũ) | Chắc chắn không còn tiến trình `run_batch`, rồi xóa `batch/.lock` |
| Không nhận DM Slack | Token hoặc quyền sai | `python batch/slack_notify.py --test`; xem `docs/Slack_App_Setup.md` |
| Google lỗi / hết hạn | Token Google hết hạn | `python batch/google_login.py`, kiểm tra bằng `--check` |
| Báo cáo không có phân tích AI | Claude lỗi hoặc hết lượt (`max_turns: 15`) | Báo cáo cơ bản (không AI) vẫn được dựng; xem ghi chú trong Slack |
| Công cụ đọc file báo "không tồn tại" dù file có | OneDrive có **2 thư mục "Tài liệu"** (lỗi mã hóa ký tự NFC/NFD) | Dùng thư mục có `CLAUDE.md`; chạy lệnh trong shell thay vì công cụ đọc file. Tốt nhất chuyển dự án ra đường dẫn không dấu |
| Link báo cáo trên Slack không mở | `report_server.py` chưa chạy, hoặc không dùng máy này | `python batch/report_server.py` |
| Hết dung lượng đĩa | Video và trace nhiều | `python -X utf8 batch/run_batch.py --prune-only`; giảm `retention.keep_days` trong `config.json` |

Chạy bộ test của batch để chắc code không hỏng sau khi sửa: `python -m pytest tests -q` (33 test, dưới 1 giây).

---

## 13. Những điều **không** được làm

- Không in/ghi mật khẩu, token ra màn hình, log, báo cáo, Jira, Slack.
- Không dùng tài khoản ngoài các tài khoản test trong `.env`.
- Không thêm `--allow-create` vào `args` của batch; không tạo dữ liệu khi chưa được cho phép. Dữ liệu tạo ra phải có tiền tố `[QA-AI]` và tránh gán người khác làm phụ trách (gây thông báo).
- Không đăng lên Jira hoặc nhắn người khác khi chưa soạn nháp và được xác nhận.
- Không tự đổi trạng thái Jira.
- Không kết luận `FAIL` là lỗi sản phẩm khi chưa chạy lại và xem ảnh.

---

## 14. Thuật ngữ

| Từ | Nghĩa |
|---|---|
| Ticket | Mã Jira dạng `HSERP-1133` |
| Tab | Một trang tính trong Google Sheet, chứa test case của một ticket |
| Test case (ca) | Một kiểm tra, có mã `TC_<viết tắt>_<số>` |
| Batch | Chương trình chạy nhiều màn liên tiếp theo kế hoạch |
| Lượt chạy | Một lần chạy một màn, sinh một thư mục bằng chứng |
| Selector | Cách script tìm một nút/ô trên trang; sai selector → `BLOCKED` |
| `[QA-AI]` | Tiền tố bắt buộc của mọi dữ liệu do công cụ này tạo |
| 회의록 관리 | Quản lý biên bản họp (HSERP-1133) |
| 임원회의 보고 | Báo cáo họp ban lãnh đạo (HSERP-1132) |
| 주요 일정 | Lịch chính (HSERP-1137) |
| 회의 후속 조치 | Việc sau cuộc họp (HSERP-1128) |
| 내 업무 | Công việc của tôi (HSERP-1120) |

---

## 15. Đọc thêm

- `docs/README.md` — tổng hợp kỹ thuật: cấu hình, lỗi đã sửa, ví dụ kết quả.
- `docs/QUY_TRINH_BATCH.md` — quy trình batch đầy đủ.
- `docs/HUONG_DAN_TMS.md` — hướng dẫn test chi tiết từng bước.
- `docs/Slack_App_Setup.md` — tạo Slack App.
- `docs/CAU_TRUC_THU_MUC.md` — sơ đồ thư mục.
- `CLAUDE.md` — quy tắc bắt buộc.
