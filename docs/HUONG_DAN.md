# Hướng dẫn TMS/IWS QA tự động

Một file hướng dẫn cho cả bộ công cụ (gộp từ ba file cũ: Người mới · Test tay một ticket · Công cụ mới). Quy tắc bắt buộc: `CLAUDE.md`. Quy trình batch chi tiết: `docs/QUY_TRINH_BATCH.md`. Sơ đồ thư mục: `docs/CAU_TRUC_THU_MUC.md`. Cài Slack/Google: `docs/CAI_DAT_KET_NOI.md`.

> **Cập nhật 30/11/2026:** có thêm hai lệnh chạy tay `/tms-qa-run` (chạy 1 ca/cả màn, mỗi ca một video + ảnh có con trỏ và khung đỏ) và `/tms-publish` (đưa lên Drive theo `<Tên màn>/<Test case ID>/` và ghi Sheet). Batch cũng đã đổi: không hỏi Slack từng ca (ca không giải quyết được thì SKIP), tự duyệt script khi chạy thử đạt, upload dùng cùng logic với `/tms-publish`. Nếu một đoạn dưới đây mâu thuẫn, ưu tiên mục "Cập nhật 30/11/2026" ở đầu `docs/QUY_TRINH_BATCH.md`.

**Mục lục:** Phần A — Dành cho người mới (cài đặt, chạy thử, batch, Slack, sự cố) · Phần B — Test tay một ticket (từ test case đến báo cáo) · Phần C — Tham chiếu công cụ (lệnh slash, agent, danh sách file).

---

# Phần A — Dành cho người mới

Dành cho người **chưa từng dùng** bộ công cụ này. Đọc từ trên xuống, làm theo từng bước là chạy được.
Cập nhật: 2026-11-29, khớp với source hiện tại. Bản tổng hợp kỹ thuật chi tiết hơn: `docs/README.md`. Quy tắc bắt buộc: `CLAUDE.md`.

---

### 0. Công cụ này làm gì?

Kiểm thử web **TMS/IWS** (môi trường Test: `https://d36zje9iki0bfb.cloudfront.net`) tự động:

1. Đọc **test case** từ Google Sheet (mỗi ticket Jira = 1 tab).
2. Chạy **script Playwright** (một trình duyệt tự bấm theo từng test case), chụp ảnh làm bằng chứng.
3. Ra kết quả từng ca: `PASS` · `FAIL` · `BLOCKED` · `SKIP`.
4. **Batch** chạy tự động mỗi ngày (18:00 và 04:00), báo cho bạn qua **Slack**, viết **báo cáo HTML** (Claude chạy ngầm viết).
5. Khi bạn đồng ý (trả lời `y` trên Slack), đưa **ảnh/video** lên **Google Drive** và ghi kết quả vào **Google Sheet**.

**Mặc định công cụ chỉ ĐỌC trên web test** — không tạo, sửa, xóa dữ liệu. Không tự đăng gì lên Jira. Không tự nhắn ai ngoài DM cho chính bạn.

#### Ý nghĩa 4 kết quả

| Kết quả | Nghĩa | Bạn làm gì |
|---|---|---|
| `PASS` | Đạt | Không cần |
| `FAIL` | Màn hình khác mong đợi | **Chạy lại đúng ca đó bằng tay trước khi kết luận là lỗi** |
| `BLOCKED` (차단, bị chặn) | Không kết luận được: lỗi selector hoặc thiếu dữ liệu | Không phải lỗi sản phẩm; sửa script hoặc chuẩn bị dữ liệu |
| `SKIP` | Ca chưa tự động hóa (cần ghi dữ liệu, nhiều tài khoản, xem bằng mắt…) | Làm tay |

Ghi chú tiếng Hàn: 통과 (đạt) · 실패 (lỗi) · 차단 (bị chặn) · 기준 확인 (cần xác nhận tiêu chí với PM).

---

### 1. Cài đặt (làm một lần)

> Các bước này chưa được thử lại trên một máy hoàn toàn mới; nếu vướng, xem mục 9.

#### 1.1 Yêu cầu
- Windows, Python 3 (chỉ đã chạy thử trên Python 3.14; chưa kiểm tra phiên bản tối thiểu), kết nối mạng mở được web TMS.
- Cài thư viện từ `requirements.txt` ở thư mục gốc:
  ```powershell
  python -m pip install -r requirements.txt
  python -m playwright install chromium
  ```
- Claude Code (lệnh `claude`) đã đăng nhập: batch dùng nó để viết báo cáo và sinh script. Kiểm tra: `claude --version`.
- Slack App của nhóm (tùy chọn nhưng nên có): xem `docs/Slack_App_Setup.md`.

#### 1.2 Tạo file `.env` ở thư mục gốc dự án
Chép từ `.env.example` rồi điền. **Khóa thật mà code đọc** (lưu ý: `.env.example` còn ghi cũ rằng không cần mật khẩu, thực tế script tự đăng nhập nên cần cả `_TEST_PW`):

| Khóa | Ý nghĩa |
|---|---|
| `HIEN_TEST_ID`, `HIEN_TEST_PW` | Tài khoản test mặc định. Tương tự cho `TRANG`, `HOANGNHAT`, `PHONG`, `PHONG2`, `QATEST02` |
| `SLACK_BOT_TOKEN`, `SLACK_USER_ID` | Để batch nhắn DM cho bạn. Thiếu thì batch vẫn chạy, chỉ không nhắn |
| `QA_SHEET_URL` | Link Google Sheet chứa test case (và là nơi ghi kết quả) |
| `QA_DRIVE_FOLDER_URL` | Link thư mục Drive nhận ảnh/video |
| `GOOGLE_OAUTH_CLIENT_FILE`, `GOOGLE_TOKEN_FILE` | Tùy chọn; mặc định `%USERPROFILE%\.tms_qa\` |

Quy tắc an toàn: **không bao giờ** in, dán, gửi mật khẩu hay token vào chat, log, báo cáo, Jira, Slack. Chỉ dùng các tài khoản test có trong `.env`. Thư mục này nằm trong OneDrive (đồng bộ lên cloud), nên nên chuyển `.env` ra ngoài khi có thể.

#### 1.3 Đăng nhập Google một lần (để đọc Sheet và upload Drive)
1. Đặt file OAuth client (loại *Desktop app*) vào `%USERPROFILE%\.tms_qa\oauth-client.json` (ngoài OneDrive).
2. Chạy:
   ```powershell
   python batch/google_login.py          # đăng nhập, mở trình duyệt
   python batch/google_login.py --check  # kiểm tra chỉ đọc: mở được Sheet và thư mục Drive chưa
   ```
   Kết quả đúng sẽ ghi `Sheet OK: … · N tab` và `Drive OK: thư mục '…' · được thêm file: có`.

#### 1.4 Cài lịch chạy tự động (nếu muốn batch chạy hằng ngày)
```powershell
powershell -ExecutionPolicy Bypass -File batch\install_tasks.ps1
```
Tạo 2 tác vụ trong Task Scheduler: `TMS_QA_Batch_Evening` (18:00, khung 18:00–22:00) và `TMS_QA_Batch_Morning` (04:00, khung 04:00–06:00). Cần **máy bật và Windows đang đăng nhập** (khóa màn hình vẫn được). Gỡ lịch: `batch\uninstall_tasks.ps1`.

---

### 2. Bản đồ thư mục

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

### 3. Chạy thử nhanh (10 phút, không cần batch)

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

### 4. Chạy batch

#### 4.1 Khai báo màn nào cần chạy: file `batch/KE_HOACH_CHAY.txt`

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

#### 4.2 Các lệnh batch

```powershell
python -X utf8 batch/run_batch.py --plan-status                       # xem tình trạng từng màn (an toàn, chỉ đọc)
python -X utf8 batch/run_batch.py --slot manual --force               # chạy NGAY theo kế hoạch (không chờ 18:00/04:00)
python -X utf8 batch/run_batch.py --slot manual --force --only "HSERP- 1133 (016)"   # chỉ một màn
python -X utf8 batch/run_batch.py --reset "HSERP- 1133 (016)"         # xóa tiến độ màn này (chạy lại từ đầu ở lượt sau)
python -X utf8 batch/run_batch.py --prune-only --dry-run              # xem sẽ dọn video/trace nào (chưa xóa)
```

Lưu ý: `--force` bỏ qua giới hạn khung giờ. Lệnh chạy batch **gọi Claude** (viết báo cáo, có thể sinh script) nên **tốn token**, và **nhắn Slack** cho bạn. Khoảng 0,3 USD token mỗi màn viết báo cáo.

#### 4.3 Batch tự chạy theo lịch
Chỉ cần máy bật. Mỗi lượt: chạy các màn trong kế hoạch → báo Slack → viết báo cáo → hỏi bạn `y`/`n` về upload. Hết khung giờ mà chưa xong thì dừng, lượt sau chạy tiếp. Kiểm tra lịch:
```powershell
Get-ScheduledTask -TaskName "TMS_QA_Batch_*" | Get-ScheduledTaskInfo
```
`LastTaskResult` bằng `0` là thành công.

---

### 5. Đọc kết quả

#### 5.1 Ở đâu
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

#### 5.2 Báo cáo
Batch viết báo cáo HTML sau mỗi màn xong. Mở bằng link `http://localhost:8765/<ticket>/evidence/<lần chạy>/report/report.html` (Slack gửi sẵn link này) hoặc mở trực tiếp file `report.html`. Link cần máy chủ báo cáo đang chạy: `python batch/report_server.py` (batch tự bật khi gửi link).

Trong báo cáo, mỗi ca được xếp loại: `pass` · `part` (kiểm được một phần) · `diff` (khác Sheet, cần người viết đặc tả xác nhận) · `sus` (nghi lỗi) · `fail` (chắc chắn lỗi) · `man` (làm tay). Phần "Điểm cần xử lý" liệt kê các ca đáng chú ý.

#### 5.3 Tóm tắt lượt batch
- `batch/runs/LATEST.md`: bảng kết quả lượt gần nhất, có so với lượt trước (ca mới xấu đi / tốt lên).
- `batch/runs/<lượt>/job_<ticket>.log`: log chi tiết từng màn.
- Slack DM.

---

### 6. Web theo dõi batch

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

### 7. Trả lời trên Slack

Batch nhắn DM cho bạn. **Trả lời trong thread (trả lời ngay dưới tin của bot)**, gõ **cả tin**, chỉ đúng từ khóa. Tin có thêm chữ khác không được tính là lệnh.

| Tin của bot | Bạn gõ | Kết quả |
|---|---|---|
| `❓ [C-021] HSERP-1140 · TC_WST_002 — ca bị chặn (BLOCKED), cần bạn quyết định` | `t` · thông tin cần bổ sung · `b` · `d` | `t`: **test tay**, batch không chạy lại ca này (tin ghi sẵn lệnh `/tms-qa-test …` để bạn làm tay) · thông tin: ca chạy lại ở lượt sau · `b`: bỏ qua ca · `d`: dừng cả ticket |
| `❓ Script đã sinh xong, dùng không?` (màn chưa có script) | `y` · `n` · góp ý | `y`: dùng script, chạy chính thức từ lượt sau · `n`: không dùng, làm tay · góp ý: Claude sửa rồi hỏi lại |
| `📤 <ticket> xong — đưa bằng chứng lên Drive và cập nhật Sheet?` | `y` · `n` | `y`: upload và ghi Sheet · `n` hoặc không trả lời: **không làm gì** |

Tin hỏi cho ca BLOCKED nêu rõ: **ca nào** (mã, tên, nội dung kiểm tra) · **vì sao bị chặn** (ghi chú của script, loại nguyên nhân, gợi ý) · **chạy bằng tài khoản nào** · **lệnh test tay** gợi ý.

Chỉ tin trả lời của đúng `SLACK_USER_ID` được nhận; gõ cả tin, đúng các từ khóa `y`/`n`/`b`/`d`/`t`. Không có Slack thì duyệt script bằng lệnh `python batch/run_batch.py --approve-gen HSERP-1119`.

---

### 8. Upload lên Drive và ghi Google Sheet (chỉ sau khi bạn trả lời `y`)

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

### 9. Làm tay với Claude Code: các lệnh `/tms-…`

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

### 10. Màn nào chưa có script thì sao?

Thêm tên tab vào `KE_HOACH_CHAY.txt`. Khi batch chạy:
1. Đọc Sheet → `screens/<ticket>/evidence/testcases.json`.
2. Claude chạy ngầm **sinh script**, làm từng ca (viết → chạy thử → ghi kết quả). Ca cần hỏi sẽ gửi câu hỏi Slack (`b`/`d`/thông tin).
3. Xong lượt, Slack hỏi "Dùng script?": trả lời `y` thì lượt sau chạy chính thức.

Giới hạn: mỗi lượt chỉ sinh **1** màn mới. Claude chỉ ghi trong `screens/<ticket>/`, không đụng Jira, Slack, `.env`.
Tình trạng hiện tại: 1128 là script ổn định nhất; 1120, 1132, 1133, 1137 là **bản nháp** (nhiều `BLOCKED`/`SKIP`, selector chưa kiểm chứng kỹ); 1119 do Claude sinh và đã duyệt.

---

### 11. Công việc hằng ngày

1. **Sáng/tối (khoảng 15 phút sau 18:00 và 04:00):** xem Slack DM và `batch/runs/LATEST.md`.
2. Có ca **mới xấu đi** (PASS → FAIL/BLOCKED): xem ảnh trong thư mục lượt chạy, **chạy lại đúng ca** bằng `python -X utf8 screens/HSERP-NNNN/test_hserpNNNN.py --cases <mã>`.
3. Phân loại: lỗi sản phẩm → `FAIL`, soạn nháp bug Jira (`/tms-triage`); lỗi script → `BLOCKED`, sửa script; chưa rõ tiêu chí → hỏi PM (`기준 확인`).
4. Trả lời các câu hỏi `❓` và lời đề nghị `📤` trên Slack nếu có.
5. Thỉnh thoảng: dọn dữ liệu `[QA-AI]` bằng `/tms-cleanup`, kiểm tra dung lượng `screens/` (batch tự xóa video/trace cũ hơn 14 ngày).

**Thứ tự nguồn tiêu chí PASS/FAIL:** comment Jira đã chốt của PM → cột `판정 근거`/`Expected Result` trong Sheet → mô tả Jira → Figma. Một kiểm tra **fail 3 lần liên tiếp thì dừng và hỏi**, đừng cố cho qua.

---

### 12. Xử lý sự cố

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

### 13. Những điều **không** được làm

- Không in/ghi mật khẩu, token ra màn hình, log, báo cáo, Jira, Slack.
- Không dùng tài khoản ngoài các tài khoản test trong `.env`.
- Không thêm `--allow-create` vào `args` của batch; không tạo dữ liệu khi chưa được cho phép. Dữ liệu tạo ra phải có tiền tố `[QA-AI]` và tránh gán người khác làm phụ trách (gây thông báo).
- Không đăng lên Jira hoặc nhắn người khác khi chưa soạn nháp và được xác nhận.
- Không tự đổi trạng thái Jira.
- Không kết luận `FAIL` là lỗi sản phẩm khi chưa chạy lại và xem ảnh.

---

### 14. Thuật ngữ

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

### 15. Đọc thêm

- `docs/README.md` — tổng hợp kỹ thuật: cấu hình, lỗi đã sửa, ví dụ kết quả.
- `docs/QUY_TRINH_BATCH.md` — quy trình batch đầy đủ.
- `docs/HUONG_DAN_TMS.md` — hướng dẫn test chi tiết từng bước.
- `docs/Slack_App_Setup.md` — tạo Slack App.
- `docs/CAU_TRUC_THU_MUC.md` — sơ đồ thư mục.
- `CLAUDE.md` — quy tắc bắt buộc.

---

# Phần B — Test tay một ticket (từ test case đến kết quả)

> Phạm vi: **phía TMS/IWS** (web `https://d36zje9iki0bfb.cloudfront.net`), không phải ERP Hansung (`erpt.hsep.com`).
> Nguồn: `.claude/commands/tms-qa-test.md`, docstring của `screens/HSERP-*/test_hserp*.py`, `CLAUDE.md`.
> Cập nhật 2026-11-28 theo cấu trúc thư mục mới (xem `docs/CAU_TRUC_THU_MUC.md`). Không ghi mật khẩu/token vào file này.

---

### 0. Tổng quan một dòng

```
Ticket Jira ─► đọc Jira + Figma + test case (Google Sheet)
            ─► tạo / rà test case
            ─► chọn cách chạy:  (A) tay + AI trong Browser pane  /tms-qa-test
                                (B) script Playwright  screens/HSERP-NNNN/test_hserpNNNN.py
            ─► bằng chứng (ảnh, results.json, trace)
            ─► báo cáo HTML (Artifact) ─► (hỏi trước) ghi lại Sheet ─► (nháp) Jira
            ─► dọn dữ liệu [QA-AI]
```

**Khác với phía Hansung:** không có `auth_state.json` dùng lại được. Token nằm trong `sessionStorage` (`tmsiws.at`, ~30 phút, chỉ sống trong đúng tab), nên **mỗi lần chạy đăng nhập lại**. Script **tự đăng nhập bằng tài khoản test trong `.env`** (người dùng đã cho phép ngày 2026-11-28; mặc định `hien`, đổi bằng `--account`, tự đăng nhập tay bằng `--manual-login`).

#### Hằng số

| Mục | Giá trị |
|---|---|
| Web TMS (Test) | `https://d36zje9iki0bfb.cloudfront.net` (tab "HSEP TMS IWS (Test)") |
| Jira | `https://specom-inc-vn.atlassian.net/browse/HSERP-{số}`; Epic **HSERP-1117** "TMS/IWS 개발" |
| Figma | file `Nfd643D1fYFrzFAVy9uU6t` (TMS-IWS) — `https://www.figma.com/design/Nfd643D1fYFrzFAVy9uU6t/TMS-IWS` |
| Google Sheet test case (mặc định của `/tms-qa-test` và batch) | ID `18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc` (file `TMS_TESTCASE_HOANG HIEN`) |
| Sheet dùng trong script 1137 | `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1137 (020)` |
| Tiền tố dữ liệu test | `[QA-AI]` — mọi dữ liệu tạo ra phải có tiền tố này |
| Bằng chứng | `screens/HSERP-{n}/evidence/` (1128: `evidence/runs/<ngày_giờ>_<loại>/`) |

Các script hiện có:

| Script | Ticket | Màn hình | Ghi dữ liệu? |
|---|---|---|---|
| `test_hserp1120.py` | HSERP-1120 | IWS-TMS-003, 내 업무 | chỉ với `--allow-create` |
| `test_hserp1128.py` | HSERP-1128 | IWS-TMS-011, 회의 후속 조치 | không |
| `test_hserp1132.py` | HSERP-1132 | IWS-TMS-015, 임원회의 보고 | chỉ với `--allow-create` |
| `test_hserp1133.py` | HSERP-1133 | IWS-TMS-016, 회의록 관리 | chỉ với `--allow-create` |
| `test_hserp1137.py` | HSERP-1137 | IWS-TMS-020, 주요 일정 | không |

---

### 1. Chuẩn bị (một lần)

1. **Công cụ:** Python + `playwright` + Chromium. Kiểm tra: `python -c "import playwright; print('ok')"`.
2. **Tài khoản test trong `.env`** (tạo từ `.env.example`; khoá `<TÊN>_TEST_ID` / `<TÊN>_TEST_PW`: hien, trang, hoangnhat, phong, phong2, qatest02). Script đọc `.env` lúc chạy và điền form đăng nhập (`common/tms_auth.py`). Vai trò từng tài khoản: bảng "Tài khoản test" trong `.claude/commands/tms-qa-test.md`. Chỉ dùng tài khoản có trong `.env`; **không in/ghi mật khẩu** ra màn hình, log, báo cáo, Jira/Slack.
3. **Mạng:** mở được `https://d36zje9iki0bfb.cloudfront.net` trên trình duyệt thường.
4. **Connector (nếu dùng `/tms-qa-test`):** Jira (Atlassian), Google Sheets, Figma trong Claude Code đã được đăng nhập.

---

### 2. Thu thập nguồn cho một ticket mới

Thứ tự ưu tiên khi quyết định PASS/FAIL (theo `/tms-qa-test`):
**comment Jira đã chốt của PM > cột `판정 근거` trong Sheet > mô tả Jira > Figma.** Luôn ghi rõ nguồn khi kết luận.

| Cần lấy | Ở đâu | Lưu ý |
|---|---|---|
| Mô tả + **toàn bộ comment** | Jira ticket | Comment là nơi PM chốt quy tắc; đừng chỉ đọc mô tả |
| Màn hình thiết kế | Figma, URL dạng `?node-id=106-4705` → `106:4705` | Dùng làm đối chiếu, không phải nguồn chốt |
| Test case sẵn có | Google Sheet, tab theo ticket | Header là dòng chứa `Test case ID` (tab 1128: dòng 7; tab 1137: dòng 6); dò theo chữ, đừng cố định số dòng |

Cột của Sheet test case:
`No · Category · Test case ID · Test Scenario · Step · Expected Result · Role · Round 1 · Round 2 · Actual Result · Evidence · Note · Executed date · TYPE`

Chỉ chạy các dòng có `Test case ID` thuộc ticket đang test (vd `TC_FUP_…` cho 1128, `TC_SCH_…` cho 1137). `Round N` ghi PASS/FAIL của từng lượt; `Evidence` là link file Drive; `Executed date` dạng `2026.11.27`.

> Ví dụ: tab `HSERP- 1137 (020)` là màn **주요 일정**; tab `HSERP- 1137 (022)` là màn **알림 설정**, **không** thuộc script 1137.

---

### 3. Tạo / rà test case

Có hai trường hợp:

**3a. Sheet đã có test case cho ticket** (trường hợp thường gặp ở TMS) → bạn chỉ **rà lại**:
- Mỗi dòng có đủ: điều kiện, bước, kết quả mong đợi, vai trò/tài khoản cần.
- Đối chiếu với comment Jira mới nhất (quy tắc có thể đã đổi sau khi viết).
- Đánh dấu ca nào **không tự động được** (cần dữ liệu đặc biệt, nhiều tài khoản, xem bằng mắt như màu/tooltip, đổi giờ máy…). Ví dụ script 1137 liệt kê rõ danh sách này trong `MANUAL_CASES`.

**3b. Chưa có test case** → soạn bổ sung vào Sheet theo đúng các cột trên.
- Repo **chưa có lệnh riêng** để sinh test case TMS từ Jira/Figma (lệnh `/hserp-testcase-writer` là cho ERP Hansung, dựa trên TD, không phải cho TMS). Đây là phần bạn soạn, có thể nhờ Claude soạn nháp từ mô tả + comment Jira + ảnh Figma rồi **bạn duyệt**.
- Mỗi ca ghi nguồn tiêu chí vào cột `판정 근거`; chỗ không chắc ghi `기준 확인` (cần xác nhận) thay vì tự đoán.
- Hỏi PM những chỗ mơ hồ trước khi chốt (nháp câu hỏi, không tự đăng).

**Cổng chất lượng:** test case sai thì kết quả sai theo. Đừng sang bước 4 khi còn ca mơ hồ chưa gắn nhãn.

---

### 4. Chọn cách chạy

| | (A) `/tms-qa-test` — làm tay + AI | (B) Script `screens/HSERP-NNNN/test_hserpNNNN.py` |
|---|---|---|
| Chạy ở đâu | Browser pane của IDE | Chromium do Playwright mở |
| Đăng nhập | Tự động bằng `.env` (hoặc đăng nhập tay) | Tự động bằng `.env` (`--manual-login` để đăng nhập tay) |
| Điểm mạnh | Làm được ca cần thao tác khó (date picker, editor), có báo cáo HTML | Lặp lại được, chọn ca bằng `--cases`, có trace |
| Điểm yếu | Mỗi lần chạy lại từ đầu | Selector mới chỉ dựa nhãn tiếng Hàn, chưa đối chiếu DOM thật → ban đầu nhiều `BLOCKED` |
| Phù hợp | Ticket mới, ca phức tạp | Ca đã ổn định, chạy lại nhiều lần |

Cách làm thực tế: **ticket mới → (A) trước**; ca nào lặp đi lặp lại thì chuyển thành script (B).

---

### 5A. Chạy bằng `/tms-qa-test`

Cú pháp:
```
/tms-qa-test <HSERP-xxxx> [sheet_url] [tab] [figma_url] [account]
```
- `HSERP-xxxx` bắt buộc. `sheet_url`, `tab`, `figma_url` bỏ trống thì lệnh tự tìm theo ticket/Jira.
- `account` mặc định là tài khoản 시스템관리자; đổi nếu ca cần vai trò khác.

Các bước lệnh sẽ làm (bạn theo dõi và duyệt):
1. Đọc test case từ Sheet (lọc theo ticket) → đọc Jira (kể cả comment) → đọc Figma → đọc mẫu báo cáo.
2. Mở `/my-task` trong Browser pane, đăng nhập bằng tài khoản trong `.env` (hoặc chờ bạn đăng nhập tay); xác nhận bằng `GET /api/auth/login`.
3. **Hỏi bạn một lần** có được tạo dữ liệu không. Nếu được: chỉ tạo task tiền tố `[QA-AI]`, chỉ sửa/xóa đúng những task đó, tránh gán người khác làm phụ trách (gây thông báo).
4. Chạy từng ca, chụp ảnh từng bước, **xác minh bằng API** sau mỗi thay đổi (không chỉ tin màn hình).
5. Xuất báo cáo HTML (Artifact).

---

### 5B. Chạy bằng script

#### 5B.1 Chạy script có sẵn

```powershell
cd screens\HSERP-1137
python test_hserp1137.py --cases 001      # lần đầu: chỉ 1 ca để dò selector
```
1. Chromium mở, vào `/my-task`.
2. Script **tự đăng nhập bằng `.env`** (`--account TRANG` để đổi). Nếu thiếu khoá trong `.env` hoặc điền form lỗi, nó chờ bạn đăng nhập tay (tối đa 300 giây; đổi bằng `--login-timeout 600`).
3. Script tự đi tới màn cần test, chạy ca, chụp ảnh.

Tham số chung của họ TMS:

| Cờ | Ý nghĩa |
|---|---|
| `--cases 001,006` | chỉ chạy các ca này (mặc định: tất cả ca tự động) |
| `--path /<route>` | vào thẳng route của màn nếu biết |
| `--login-timeout N` | số giây chờ bạn đăng nhập (mặc định 300) |
| `--account NAME` | tài khoản trong `.env` (mặc định HIEN) |
| `--manual-login` | tự đăng nhập tay thay vì dùng `.env` |
| `--headless` | không hiện cửa sổ trình duyệt (batch dùng chế độ này) |
| `--allow-create` | (1120, 1132, 1133) cho phép **tạo dữ liệu thật** tiền tố `[QA-AI]` |
| `--org-id N` | (1120, 1132) chọn nhóm/phòng ban |

> ⚠ **Đừng thêm `--allow-create` ở lần chạy đầu.** Chỉ dùng khi đã biết ca nào ghi dữ liệu và đã được đồng ý. Script 1133 còn có một ca (TC 016) bấm Lưu với tên trống để kiểm tra bị chặn, có thể để lại bản ghi thừa.

#### 5B.2 Viết script mới cho ticket chưa có

Khung chuẩn là `test_hserp1128.py` / `test_hserp1137.py` (các script 1128, 1132, 1133, 1137 đều sao chép khung từ `test_hserp1120.py` — có chủ ý, ghi trong docstring):

1. Sao chép khung → `screens/HSERP-{số}/test_hserp{số}.py`.
2. Sửa docstring: ticket, màn hình, nguồn Sheet/tab/Figma, **PHẠM VI** (ca tự động chỉ đọc / có ghi / không tự động + lý do).
3. Đổi `MENU_GROUP`, `MENU_LABEL` và danh sách ca; ca không tự động đưa vào `MANUAL_CASES` kèm lý do (in ra `SKIP`).
4. Mỗi ca gọi `record(tc, tên, "PASS|FAIL|BLOCKED|SKIP", ...)`.
5. **Quy ước ba trạng thái:** lỗi selector hoặc thiếu dữ liệu → `BLOCKED` (không phải `FAIL`); chỉ `FAIL` khi màn hình thực sự khác mong đợi.
6. Ưu tiên kiểm bằng API của chính trang (như `/api/tasks/my`) song song với ảnh UI.
7. Mặc định **chỉ đọc**; ghi dữ liệu chỉ sau cờ `--allow-create`.
8. Chạy `--cases 001` để dò selector → sửa → chạy rộng dần.

> Điểm cần lưu ý: scripts 1128 và 1137 hiện là **bản nháp đầu**, selector mới chỉ dựa nhãn tiếng Hàn trong test case/Figma, chưa đối chiếu DOM thật (1128 tự động 13/25 ca, 1137 tự động 15/35 ca, đều chỉ đọc).

---

### 6. Đọc kết quả

Kết quả script nằm ở `screens/HSERP-NNNN/evidence/` — 1128: `runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/`; 1120, 1132, 1133, 1137: `auto_YYYYMMDD_HHMM/` (cấu trúc cũ). Các file chính:

| File | Nội dung |
|---|---|
| `*.png` | ảnh từng bước |
| `results.json` | danh sách ca + trạng thái + chi tiết |
| `trace.zip` | xem lại thao tác: `python -m playwright show-trace trace.zip` |

| Trạng thái | Nghĩa | Việc cần làm |
|---|---|---|
| `PASS` | đạt | ghi bằng chứng |
| `FAIL` | màn hình khác mong đợi | xem ảnh/trace, xác minh lại bằng tay trước khi coi là lỗi thật |
| `BLOCKED` | không kết luận được (selector, thiếu dữ liệu) | sửa selector / chuẩn bị dữ liệu rồi chạy lại; **không** tính là lỗi |
| `SKIP` | chưa tự động (có lý do) | chạy tay bằng (A) hoặc kiểm bằng mắt |

Exit code của script TMS: **`1` nếu có `FAIL` hoặc `BLOCKED`**, ngược lại `0`.

**Trước khi báo FAIL:** kiểm tra lại bằng tay một lần (và bằng API nếu được). Một kết luận FAIL sai là một "false QA verdict" và có tiền lệ bị thu hồi trong repo này. Phân biệt **Bug** (sai so với đặc tả đã chốt) với **cải tiến** (thích hợp hơn nhưng chưa được chốt).

---

### 7. Báo cáo

Dạng báo cáo của `/tms-qa-test` (batch cũng tự viết báo cáo HTML trên máy cho từng màn, xem `docs/QUY_TRINH_BATCH.md`) (theo mẫu HSERP-1118): HTML song ngữ Hàn–Việt, đăng bằng Artifact, ảnh của lần chạy nằm trong `screens/HSERP-{n}/evidence/` (1128: `runs/<lần chạy>/screenshots/`).

Cấu trúc:
1. **Tiêu đề**: `HSERP-xxxx {màn hình} — Kết quả QA ngày DD/MM/YYYY` + phạm vi (môi trường, tài khoản, có/không tạo dữ liệu).
2. **Meta**: link Jira + trạng thái, Epic, link Figma, tài khoản + vai trò, người test.
3. **Tổng quan**: ca đã chạy · 통과 (đạt) · 실패 (lỗi) · 차단 (bị chặn) / 기준 확인 (cần xác nhận tiêu chí).
4. **Bảng tóm tắt**: Ca | Ưu tiên | Nội dung | Kết quả | Ghi chú.
5. **Chi tiết từng ca**: Bước làm · Kỳ vọng · Thực tế (số liệu, route, giá trị API) · Ghi chú (nguồn tiêu chí) · ảnh.
6. **Kiểm tra thêm**: lệch Figma, hành vi chưa rõ → `기준 확인`.
7. **Dữ liệu & bước tiếp**: ID dữ liệu đã tạo/sửa, việc chờ PM, câu hỏi cho PM.

Nhãn kết quả cố định: `통과 (đạt)`, `실패 (lỗi)`, `차단 (bị chặn)`, `기준 확인 (cần xác nhận tiêu chí)`.
Gợi ý: nêu một câu về **phần kém chắc chắn nhất** của báo cáo để người duyệt biết chỗ cần hỏi lại.

---

### 8. Sau khi có kết quả

| Việc | Cách làm | Ai duyệt |
|---|---|---|
| Ghi lại Sheet (`Round N`, `Actual Result`, `Evidence`, `Executed date`) | **Hỏi bạn trước**, rồi mới ghi. Với batch: sau mỗi màn bot hỏi `y`/`n` trong Slack; `y` thì tự đưa bằng chứng lên Drive và ghi các cột này (Round 3, không ghi đè ô đã có chữ) (xem `docs/QUY_TRINH_BATCH.md` mục 8.3) | Bạn |
| Comment/Bug Jira | **Soạn nháp** trong chat (định dạng có Environment, Severity, bước tái hiện, mong đợi/thực tế, bằng chứng), chờ bạn duyệt rồi mới đăng | Bạn |
| Chuyển trạng thái Jira | Không tự đổi; chỉ đề xuất | Bạn quyết định |
| Dọn dữ liệu | Liệt kê **tất cả** mục `[QA-AI]` đã tạo (kể cả task lặp sinh tự động) và hỏi có xóa không | Bạn |

---

### 9. Ví dụ đầy đủ: ticket mới — HSERP-1137 (주요 일정)

> Màn: 공통 > 주요 일정 (Lịch quan trọng), IWS-TMS-020. Chỉ đọc, không có chức năng thêm/sửa/xóa lịch.

1. **Nguồn:** Jira HSERP-1137 (mô tả trống nên đặc tả lấy từ test case + ghi chú Figma node `301:336`); Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1137 (020)` (TC_SCH_001…035).
2. **Rà test case:** chia ra
   - Tự động, chỉ đọc (15 ca): 001, 004, 005, 006, 010, 012, 013, 014, 015, 016, 017, 025, 027, 029.
   - Không tự động (in `SKIP` + lý do): 002, 003, 007, 008, 009, 011, 018–024, 026, 028, 030–035 (cần dữ liệu, nhiều tài khoản, xem bằng mắt như màu/tooltip, hoặc đổi giờ máy).
   - Ca phụ thuộc dữ liệu sẵn có trong tháng hiện tại (010, 015, 017, 029): thiếu dữ liệu → `BLOCKED` kèm lý do.
3. **Chạy thử:**
   ```powershell
   cd screens\HSERP-1137
   python test_hserp1137.py --cases 001
   ```
   Đăng nhập tay khi cửa sổ hiện ra. Dự kiến lần đầu có `BLOCKED` do selector → gửi dòng lỗi để sửa selector theo DOM thật.
4. **Chạy rộng dần:** `--cases 001,006,012` → rồi chạy toàn bộ (`python test_hserp1137.py`).
5. **Kết quả:** `screens/HSERP-1137/evidence/auto_YYYYMMDD_HHMM/` (ảnh, `results.json`, `trace.zip`); đọc dòng tổng `PASS/FAIL/BLOCKED/SKIP`.
6. **Các ca `SKIP`:** chạy tay bằng `/tms-qa-test HSERP-1137` (cần tài khoản phù hợp, và hỏi trước khi tạo dữ liệu).
7. **Báo cáo:** HTML theo mẫu mục 7.
8. **Kết thúc:** nháp comment Jira, hỏi trước khi ghi Sheet, liệt kê/dọn dữ liệu `[QA-AI]`.

Lưu ý: ví dụ này theo cấu trúc bằng chứng cũ của 1137; bằng chứng mới nên theo `runs/` như 1128.

Lưu ý riêng của 1137: "hôm nay" được tính theo giờ Hàn Quốc (KST) ngay trong script, không theo múi giờ máy; ca 028 (hôm nay theo KST) phải đặt giờ máy VN 22:30–23:59, nên chạy tay.

---

### 10. Gặp lỗi thì làm gì

| Triệu chứng | Cách xử lý |
|---|---|
| Hết thời gian chờ đăng nhập, ra `00_login_timeout` | Chạy lại và đăng nhập nhanh hơn, hoặc `--login-timeout 600` |
| Nhiều ca `BLOCKED` vì selector | Bình thường ở lần đầu; gửi dòng lỗi để đối chiếu DOM thật và sửa |
| `BLOCKED` vì thiếu dữ liệu | Không phải lỗi; chuẩn bị dữ liệu rồi chạy lại |
| Tab/trình duyệt mới bị đăng xuất | Token chỉ sống trong đúng tab; chạy trong cùng cửa sổ đã đăng nhập |
| `window.*` tự định nghĩa mất | Mất sau mỗi `navigate`; định nghĩa lại hoặc gọi `fetch` trực tiếp |
| Ảnh chụp trễ một thao tác (Browser pane) | Chụp hai lần trước khi kết luận |
| Date picker không mở | Có thể cần bấm hai lần |
| Panel 업무 등록 không có nút lưu | Task được tạo khi nhấn Enter ở ô tiêu đề; trường khác lưu ngay khi chọn; **빈도** chỉ lưu khi bấm ra ngoài vùng cài đặt |
| Đặt tần suất `매일` sinh thêm task | Ghi vào danh sách dọn dẹp và đặt lại `한 번` sau khi test |

Các quy tắc đã chốt của màn 내 업무 (comment Jira 2026-10-27), hữu ích khi kiểm sắp xếp: mặc định = ngày đăng ký giảm dần; "기한 경과 우선" = chưa xong và quá hạn trước (quá hạn lâu nhất trước); "기한 임박순" = chưa xong và còn hạn trước (gần nhất trước); ngày tính theo giờ Hàn Quốc.

---

### 11. Quy tắc bắt buộc (tóm tắt)

- **Không tự nhập mật khẩu** thay bạn; không đọc/in mật khẩu từ file `env`.
- **Hỏi trước khi tạo dữ liệu**; chỉ tạo/sửa/xóa mục tiền tố `[QA-AI]`; tránh gán người khác (gây thông báo).
- **Ghi Jira/Slack luôn soạn nháp** và chờ bạn duyệt; không tự đổi trạng thái Jira.
- **Xác minh bằng API** sau mỗi thay đổi, đừng chỉ tin màn hình.
- Ca không chắc thì gắn `기준 확인` / `BLOCKED` thay vì đoán PASS/FAIL.
- Cùng một kiểm tra **fail 3 lần liên tiếp thì dừng** và hỏi thay vì cố làm cho qua.
- Dữ liệu có thông tin thật của người dùng/khách (ảnh, log, báo cáo) cần xem lại trước khi chia sẻ ra ngoài.

---

### 12. Chưa làm / chưa xác nhận

- Đã chạy thử sau khi tách thư mục (2026-11-28): 1128 chạy được (headless, tự đăng nhập). 1120, 1132, 1133, 1137 chưa chạy lại sau khi di chuyển; 1137 vẫn là bản nháp, selector chưa đối chiếu DOM thật.
- Repo chưa có lệnh sinh test case TMS tự động từ Jira/Figma (mục 3b là quy trình đề xuất, không phải công cụ có sẵn).
- Chạy hàng loạt/ban đêm **đã có**: `batch/` (Task Scheduler 18:00 và 04:00, tự đăng nhập bằng `.env`, chỉ đọc, Slack DM). Xem `docs/QUY_TRINH_BATCH.md`. Lịch phải cài lại sau khi di chuyển thư mục (`batch\install_tasks.ps1`).
- Lệnh `/tms-qa-test` ghi "người dùng hiện tại" là Hoang Hien; nếu người dùng khác dùng, cần đổi tài khoản/tên người test.

---

# Phần C — Tham chiếu công cụ: lệnh slash, agent, file

Cập nhật: 28/11/2026 · Phạm vi: giải thích các file thêm vào ngày 28/11/2026 và cách dùng. Quy tắc bắt buộc vẫn ở `CLAUDE.md`; quy trình batch đầy đủ ở `docs/QUY_TRINH_BATCH.md`.

### 0. Việc cần làm hằng ngày với file kế hoạch

Mở `batch/KE_HOACH_CHAY.txt`, mỗi dòng một **tên tab** theo thứ tự muốn chạy (`# …` tắt, `! …` chạy lại một lần). Batch tự bỏ qua màn đã xong, chạy màn chưa chạy, chạy tiếp màn dở. Chi tiết: `docs/QUY_TRINH_BATCH.md` mục 4A.

### 1. Bức tranh nhanh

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

### 2. Lệnh slash (`.claude/commands/`)

Gõ `/tên-lệnh` trong Claude Code. Cả bốn lệnh đều: **không đọc/in `.env`**, mặc định **chỉ đọc**, ghi Jira/Slack/Sheet chỉ **soạn nháp** chờ bạn duyệt, một kiểm tra fail 3 lần liên tiếp thì dừng và hỏi.

| Lệnh | Dùng khi | Ví dụ |
|---|---|---|
| `/tms-qa-test` (có từ trước) | Chạy testcase của một ticket bằng tay + AI, làm báo cáo nháp | `/tms-qa-test HSERP-1128` |
| `/tms-batch-status` | Mỗi sáng/tối: xem batch chạy thế nào, có gì cần bạn làm | `/tms-batch-status` |
| `/tms-new-ticket` | Ticket mới chưa có script: dựng khung để chạy được trong batch | `/tms-new-ticket HSERP-1138 IWS-TMS-021` |
| `/tms-triage` | Một ca FAIL/BLOCKED: tìm xem lỗi thật hay lỗi script, soạn nháp bug | `/tms-triage HSERP-1128 TC_FUP_011` |
| `/tms-cleanup` | Sau khi chạy có tạo dữ liệu: liệt kê và dọn mục `[QA-AI]` | `/tms-cleanup HSERP-1120` |

#### `/tms-batch-status`
Đọc: `batch/runs/LATEST.md`, `--plan-status`, `batch/conflicts_state.json`, `batch/publish_state.json`, lịch Task Scheduler. Trả lời 3 câu: lượt gần nhất thế nào (ca mới xấu đi / tốt lên), có câu hỏi Slack hay lời đề nghị `y`/`n` nào đang chờ bạn, lịch có chạy đúng không (đường dẫn, `LastTaskResult`). Không chạy test, không gửi Slack.

#### `/tms-new-ticket`
Làm theo `QUY_TRINH_BATCH.md` mục 6: đọc testcase (Sheet, Jira kèm comment, Figma) → **lập bảng phân loại ca và chờ bạn xác nhận** → tạo `screens/HSERP-NNNN/test_hserpNNNN.py` từ khung 1128 → kiểm "hợp đồng" với batch (`--list-cases`, `results.json`...) → chạy thử từng ca → thêm 1 dòng **tên tab** vào `batch/KE_HOACH_CHAY.txt` ở dạng đã tắt (`# HSERP- 1138 (021)`; khối `config.json` chỉ cần khi muốn đặt `args` riêng). **Không tự bật**; bạn bỏ `#` khi muốn bật khi kết quả ổn vài lượt chạy tay.

#### `/tms-triage`
Với một ca: so với các lượt trước (mới xấu đi hay cũ), xem ảnh, chạy lại đúng ca (tối đa 3 lần), xác minh bằng API/DOM. Kết luận thành một trong: **lỗi sản phẩm** (`실패`, sai so với đặc tả đã chốt, tái hiện được) · **lỗi script** (`차단`) · **thiếu dữ liệu** (`차단`) · **chưa rõ tiêu chí** (`기준 확인`, soạn câu hỏi cho PM). Soạn **nháp** bug Jira (Environment, Severity, bước tái hiện, mong đợi/thực tế, bằng chứng); không đăng.

#### `/tms-cleanup`
Tìm mục `[QA-AI]` trong bằng chứng và trên web test (kể cả task lặp `매일` sinh tự động, bản ghi thừa), lập bảng, **hỏi bạn** xóa mục nào, xóa đúng các mục đó và xác minh bằng API. Chưa có script riêng nên lần đầu có thể phải dò theo từng màn.

### 3. Agent `tms-script-writer` (`.claude/agents/tms-script-writer.md`)

Agent chuyên viết/sửa script Playwright cho một ticket từ `screens/<ticket>/evidence/testcases.json`, đã nhớ sẵn quy ước để bạn không phải nhắc lại:
- **Ba trạng thái:** `PASS`; `FAIL` chỉ khi màn thực sự khác đặc tả đã chốt (có nguồn + bằng chứng); `BLOCKED` (`차단`) cho lỗi selector / thiếu dữ liệu, kèm 1 câu lý do trong `note` (câu này chính là dòng "Vấn đề" trong tin hỏi Slack); `기준 확인` khi chưa rõ tiêu chí.
- **Hợp đồng với batch:** `--headless`/`--account`/`--cases`/`--list-cases`, đăng nhập qua `common/tms_auth.py`, `data/results.json` (mã ca đầy đủ khớp `Test case ID` trong Sheet) + `data/progress.json` sau mỗi ca, lưu vào `evidence/runs/<ngày_giờ>_auto/`.
- **Giới hạn:** mặc định chỉ đọc; không bật job batch, không đăng Jira/Sheet/Slack, không đụng `.env`; fail 3 lần thì dừng và báo.

Cách gọi: nhờ Claude "dùng agent `tms-script-writer` viết script cho HSERP-xxxx" **sau khi** đã có `testcases.json` và bảng phân loại ca (`/tms-new-ticket` bước 3-4 làm sẵn việc này).

### 4. Hỏi theo từng ca khi ca không tự chạy được (`batch/slack_conflicts.py`)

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

### 5. Link báo cáo bấm được (`batch/report_server.py`)

Tin kết quả mỗi màn có `👉 Mở báo cáo`. Batch tự bật một máy chủ web nhỏ (cổng 8765):
- Chỉ lắng nghe `127.0.0.1`, chỉ đọc, chỉ phục vụ thư mục `screens/` (**không bao giờ** phục vụ `.env`), tua được video.
- Link chỉ mở được **khi đang dùng máy này** và máy chủ đang chạy. Máy khởi động lại thì link tạm hỏng đến lần batch sau; bật lại bằng `python batch/report_server.py`.
- Tắt hoặc đổi cổng: mục `report_server` trong `batch/config.json`.

### 6. Đưa bằng chứng lên Drive + cập nhật Sheet (`batch/publish_evidence.py`)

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

### 7. Danh sách file và vai trò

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
| `batch/run_batch.py` (đã sửa) | Nối các phần trên vào luồng batch (bản cũ xem lịch sử git) |
| `batch/config.json` (đã sửa) | Thêm `report_server`, `publish` (`round_column`, `status_map`) |
| `batch/conflicts_state.json` | Trạng thái các câu hỏi theo ca (tự sinh, không đưa lên git) |
| `batch/publish_state.json` | Trạng thái các lời đề nghị Drive/Sheet (tự sinh, không đưa lên git) |
| `.env.example` (đã sửa) | Thêm 3 khoá Google |

### 8. Lỗi thường gặp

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

### 9. Chưa kiểm chứng (cần biết)

- Luồng Drive/Sheet mới chạy thử với **Google giả**, chưa với Google thật (cần đăng nhập OAuth, xem mục cấu hình).
- Đường hỏi-đáp theo ca đã thử trên Slack thật với `b`; `d`, thông tin bổ sung và tin `🕓` mới thử với Slack giả.
- 4 lệnh slash và agent chưa được chạy thử trên một ticket thật.
- `/tms-cleanup` chưa có script riêng nên lần đầu có thể phải dò theo từng màn.

## Bằng chứng theo ca: chỉ MỘT loại (ảnh HOẶC video)

Chạy `--evidence per-case`: mỗi ca chỉ giữ và đăng đúng một loại lên Drive/Sheet.

| Ca | Loại giữ lại |
|---|---|
| Tĩnh (ít hơn 3 thao tác: xem hiển thị, nhãn, cột…) | ảnh (FAIL: ảnh khoanh đỏ chỗ lỗi + nhãn) |
| Động (≥ 3 thao tác, hoặc ca `write`) | video (FAIL: khung đỏ + nhãn `✗ lỗi` giữ trên màn) |
| BLOCKED | 1 ảnh trạng thái |

- Ép loại theo ca: `CASES = [("010", c010, {"evidence": "shot"}), ("039", c039, {"write": True})]` (`"shot"` | `"video"`; `write` mặc định là video).
- Chỉ rõ chỗ lỗi: `record("010", "...", "FAIL", reason="...", mark="css-selector-hoặc-Locator")`. Không truyền `mark` thì tự khoanh phần tử thao tác cuối.
- Ngưỡng "động": `DYNAMIC_OPS` trong `common/evidence.py`. Loại bị bỏ bị xoá khỏi thư mục lần chạy (trace vẫn còn).
