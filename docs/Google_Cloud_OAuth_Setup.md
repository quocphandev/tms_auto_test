# Thiết lập Google Cloud cho batch (OAuth đọc/ghi Google Sheet và Drive)

Cập nhật: 29/11/2026 · Người ghi: Hoang Hien (히엔) · Đã làm thật trên project `tms-qa-batch` (tổ chức `specominc.com`)

Tài liệu này hướng dẫn từng bước để batch (`batch/run_batch.py`) **đọc testcase từ Google Sheet** (`batch/sheet_sync.py`) và **ghi kết quả, tải bằng chứng lên Drive** (`batch/publish_evidence.py`) khi chạy theo lịch, không cần người ngồi máy.

> Tài liệu liên quan: `batch/README.md` (cấu hình batch), `docs/QUY_TRINH_BATCH.md` mục 4C và 8.3, `docs/Slack_App_Setup.md` (Slack App).

---

## 1. Vì sao dùng OAuth mà không dùng service account

| Cách | Kết quả |
|---|---|
| **Service account + file khoá JSON** (cách thường dùng cho máy chạy tự động) | **Không làm được.** Tổ chức bật chính sách `iam.disableServiceAccountKeyCreation` nên Google từ chối tạo khoá (hộp thoại "Service account key creation is disabled"). Muốn dùng phải nhờ admin có vai trò *Organization Policy Administrator* tạo ngoại lệ cho riêng project |
| **OAuth bằng tài khoản của chính người dùng** (cách đang dùng) | Không cần admin. Người dùng đăng nhập và bấm đồng ý **một lần**; máy lưu token làm mới, batch tự làm mới khi hết hạn |

Hệ quả của OAuth cần biết:
- Mọi thay đổi batch làm trên Sheet/Drive **hiện là do người dùng đó** (vd Hoang Hien) thực hiện.
- Batch có quyền như người dùng trên Sheets và Drive (phạm vi `spreadsheets` + `drive`). Token là bí mật, mức độ như mật khẩu.
- Không cần share Sheet/thư mục Drive cho ai; dùng thư mục My Drive bình thường được (không vướng lỗi "storage quota" của service account).

**Chi phí:** không tốn tiền. Tạo project, bật Sheets API/Drive API, tạo OAuth client đều miễn phí và **không cần gắn thẻ thanh toán**. Chỉ dung lượng Drive của file tải lên là tính vào Drive của người dùng.

---

## 2. Chuẩn bị

- Tài khoản Google **công ty** (cùng tài khoản mở được Google Sheet testcase).
- Python đã cài thư viện: `pip install google-api-python-client google-auth google-auth-oauthlib`
- Thư mục cất file bí mật **ngoài OneDrive**: `C:\Users\<tên>\.tms_qa\`

---

## 3. Các bước trên Google Cloud Console

### Bước 1 — Mở Console
Vào **https://console.cloud.google.com**, đăng nhập tài khoản công ty.

> ⚠️ **Không bấm "Try for free" / "Start free"** (banner giữa trang hoặc trên cùng). Nút đó đăng ký dùng thử 300 USD và bắt nhập thẻ. Bấm **Dismiss** để ẩn banner.

### Bước 2 — Tạo project
1. Bấm **Select a project** (góc trên bên trái) → **New project**.
2. **Project name:** `tms-qa-batch` · **Organization/Location:** để mặc định (`specominc.com`).
3. **Create**, chờ thông báo xong, rồi chọn lại project `tms-qa-batch` ở ô trên cùng. Thông báo cuối trang ghi *Now viewing project "tms-qa-batch" in organization "specominc.com"* là đúng.

### Bước 3 — Bật 2 API
1. Gõ `Google Sheets API` vào ô **Search** → chọn → **Enable**. Trang chi tiết ghi *Status: Enabled* là xong.
2. Gõ `Google Drive API` → chọn → **Enable**.
3. Kiểm tra: **APIs & Services → Enabled APIs & services** có cả hai.

Trước khi bấm Enable luôn kiểm tra ô trên cùng đang là `tms-qa-batch`. Nếu Google đòi gắn billing thì dừng lại, không nhập thẻ.

### Bước 4 — Khai báo màn hình đồng ý (Google Auth Platform)
1. Gõ `Google Auth Platform` vào ô Search (giao diện cũ: *OAuth consent screen*) → **Get started**.
2. **App Information:** App name `TMS QA Batch` · User support email: email của bạn → **Next**.
3. **Audience:** chọn **Internal** → **Next**.
   - Internal = chỉ người trong `specominc.com` dùng được, không cần Google xét duyệt, token **không** hết hạn sau 7 ngày.
   - Nếu chỉ có *External* hoặc *Internal* bị mờ: dừng lại, hỏi admin (External ở chế độ *Testing* làm token hết hạn sau 7 ngày).
4. **Contact Information:** email của bạn → **Next**.
5. **Finish:** đọc chính sách dữ liệu người dùng của Google API, đồng ý thì tick → **Continue** → **Create**. Thông báo *OAuth configuration created!* là xong.
6. Kiểm tra: menu trái **Audience** → *User type* phải là **Internal**.

### Bước 5 — Tạo OAuth client loại Desktop
1. Menu trái **Clients** → **+ Create client** (hoặc nút **Create OAuth client** ở trang Overview).
2. **Application type:** `Desktop app` · **Name:** `tms-qa-batch-desktop` → **Create**.
3. Bấm **Download JSON** trong hộp thoại (nếu không thấy: **Clients** → bấm tên client → nút tải ⬇ ở *Client secrets*).
   File tải về có tên dạng `client_secret_<số>-<chuỗi>.apps.googleusercontent.com.json` trong thư mục **Downloads**.

> **Không dán nội dung file này vào chat, Slack, Jira, báo cáo.**

---

## 4. Các bước trên máy

### Bước 6 — Cất file client ra ngoài OneDrive
```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.tms_qa"
```
```powershell
Move-Item "$env:USERPROFILE\Downloads\client_secret_*.json" "$env:USERPROFILE\.tms_qa\oauth-client.json"
```
```powershell
Test-Path "$env:USERPROFILE\.tms_qa\oauth-client.json"
```
Ra `True` là đúng. Kiểm tra trong Downloads không còn bản nào khác.

**Vì sao phải cất ở đây:**
- Code mặc định tìm đúng đường dẫn này (không cần khai trong `.env`).
- Thư mục dự án nằm trong **OneDrive** (đồng bộ lên cloud, giữ lịch sử phiên bản, dễ bị nén/gửi đi); `CLAUDE.md` cấm đặt thông tin đăng nhập trong đó.
- Token (bước 8) cũng được lưu cùng chỗ; thu hồi chỉ cần xoá thư mục.

### Bước 7 — Điền `.env` (thư mục gốc dự án)
Tự mở `.env` và điền (không cần dòng nào cho khoá/token nếu dùng đường dẫn mặc định):
```
QA_SHEET_URL=<link Google Sheet testcase>
QA_DRIVE_FOLDER_URL=<link thư mục Drive chứa bằng chứng>
# Không bắt buộc, chỉ khi đặt file ở chỗ khác:
# GOOGLE_OAUTH_CLIENT_FILE=C:\Users\<tên>\.tms_qa\oauth-client.json
# GOOGLE_TOKEN_FILE=C:\Users\<tên>\.tms_qa\google-token.json
```
Gợi ý: chạy thử trên **bản sao** của Sheet và một **thư mục Drive thử** trước; khi ổn mới đổi `QA_SHEET_URL` sang file chính (`18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc`).

### Bước 8 — Đăng nhập một lần
Trình duyệt đang đăng nhập Google **chưa đủ**: batch là chương trình riêng, cần token riêng.
```powershell
python batch/google_login.py
```
Trình duyệt mở ra → chọn **tài khoản công ty** → xem 2 quyền (Google Sheets, Google Drive) → đồng ý thì bấm **Allow** (có ô tick riêng thì tick cả hai). Cửa sổ lệnh in `Đã lưu token tại: ...\.tms_qa\google-token.json`.

### Bước 9 — Kiểm tra (chỉ đọc)
```powershell
python batch/google_login.py --check
```
Kết quả đạt:
```
Sheet OK: <tên file Sheet> · <số> tab
  <danh sách tab>
Drive OK: thư mục '<tên>' (My Drive) · được thêm file: có
```
Sau đó có thể thử đọc testcase một tab (không ghi file):
```powershell
python batch/sheet_sync.py --tab "HSERP- 1140 (023)" --dry-run
```

---

## 5. Lỗi hay gặp

| Thông báo | Nguyên nhân / cách xử lý |
|---|---|
| `Service account key creation is disabled` | Chính sách tổ chức chặn khoá service account → dùng OAuth (tài liệu này) |
| `chưa có file OAuth client` | Thiếu `%USERPROFILE%\.tms_qa\oauth-client.json` (bước 6) |
| `chưa đăng nhập Google` | Chưa chạy bước 8 (chưa có `google-token.json`) |
| `token Google bị thu hồi hoặc hết hạn` | Đã thu hồi quyền, đổi mật khẩu, hoặc công ty bắt đăng nhập lại → chạy lại bước 8 |
| `Access blocked` / `admin_policy_enforced` khi đăng nhập | Công ty chặn cả OAuth app nội bộ → hỏi admin |
| `Sheet LỖI 403 ... has not been used in project` | Chưa bật Sheets API/Drive API, hoặc bật nhầm project (bước 3) |
| `Sheet LỖI 403/404` | Tài khoản không mở được Sheet đó, hoặc sai link trong `QA_SHEET_URL` |
| `Drive ... được thêm file: KHÔNG` | Bạn chỉ có quyền xem thư mục đó → chọn thư mục bạn có quyền chỉnh sửa |
| `không có tab "..." trong Sheet (có: ...)` | Tên tab trong `KE_HOACH_CHAY.txt` khác tên trong Sheet (vd `HSERP- 1120 (003)` vs `HSERP- 1120`) → sửa file kế hoạch cho khớp |

---

## 6. Thu hồi hoặc làm lại

- **Thu hồi quyền của batch:** https://myaccount.google.com/permissions → *TMS QA Batch* → xoá quyền truy cập; rồi xoá `%USERPROFILE%\.tms_qa\google-token.json`.
- **Lộ file client hoặc token:** thu hồi như trên; vào Google Auth Platform → **Clients** → xoá client cũ, tạo client mới (bước 5–8).
- **Chuyển sang máy khác:** làm lại bước 6–9 trên máy đó (tải lại JSON của client ở Google Auth Platform → Clients). Không chép token qua OneDrive/Slack.
- **Nếu sau này admin cho phép khoá service account:** có thể quay lại service account, nhưng cần sửa `batch/google_auth.py` (hiện chỉ hỗ trợ OAuth) và share Sheet/Drive cho email của service account.

---

## 7. Những gì đang có trên Google Cloud (project `tms-qa-batch`)

| Thứ | Trạng thái |
|---|---|
| Project `tms-qa-batch` (`specominc.com`) | Đang dùng |
| Google Sheets API, Google Drive API | Đã bật |
| Google Auth Platform: app `TMS QA Batch`, Audience Internal | Đã tạo |
| OAuth client `tms-qa-batch-desktop` (Desktop app) | Đã tạo; file ở `%USERPROFILE%\.tms_qa\oauth-client.json` |
| Service account `tms-qa-batch@...` | **Đã xoá** (không tạo được khoá; Google giữ bản đã xoá 30 ngày) |
| Billing / dùng thử 300 USD | **Không** đăng ký |

## 8. Code liên quan

| File | Vai trò |
|---|---|
| `batch/google_auth.py` | Đọc token, tự làm mới, báo lỗi ngắn (không in token) |
| `batch/google_login.py` | Đăng nhập một lần; `--check` kiểm tra chỉ đọc |
| `batch/sheet_sync.py` | Đọc tab Sheet → `screens/<ticket>/evidence/testcases.json` |
| `batch/publish_evidence.py` | Sau khi bạn trả lời `y`: tải bằng chứng lên Drive, ghi Round/Actual Result/Evidence/Executed date vào Sheet |
