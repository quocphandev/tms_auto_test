# Cài đặt kết nối: Slack App và Google (Drive/Sheet)

Gộp từ hai file cũ. Phần 1: Slack App cho batch (DM thông báo và hỏi-đáp). Phần 2: Google OAuth cho đọc/ghi Sheet và upload Drive. Không ghi token/mật khẩu vào file này.

---

# Phần 1 — Slack App

> Mục đích: nightly batch gửi báo cáo/conflict vào **DM của chính mình** trên Slack, và đọc câu trả lời (thread hoặc reaction) để chạy tiếp.
> Workspace: `specomINC_VN` · Ngày lập: 2026-11-28

---

### Tổng quan

| Thành phần | Giá trị / Ghi chú |
|---|---|
| Tên app | `HSERP Nightly Bot` |
| Cách gửi tin | Bot token (`chat:write`) gửi DM tới `SLACK_USER_ID` |
| Cách nhận trả lời | Đọc reply trong thread (`im:history`) hoặc reaction (`reactions:read`) |
| Webhook | Tùy chọn, chỉ dùng nếu muốn gửi vào một kênh cố định |
| Thông tin lưu ở | `.env` trong repo (đã gitignore) |

#### Quyền (scope) của bot

| Scope | Dùng để |
|---|---|
| `chat:write` | Gửi tin nhắn / trả lời trong thread |
| `im:history` | Đọc câu trả lời của bạn trong DM với bot |
| `reactions:read` | Đọc reaction ✅ ⏭️ 🔴 bạn bấm |
| `incoming-webhook` | (Tùy chọn) gửi qua webhook vào một kênh |

Nguyên tắc: chỉ cấp đúng quyền cần dùng. Bot **không** đọc kênh khác, **không** đọc DM của người khác.

---

### Bước 1 — Tạo app bằng manifest

1. Vào **https://api.slack.com/apps** → **Create New App**.
2. Chọn **Paste a manifest** (mục *From scratch*) → **Continue**.
   - Không chọn *AI agent* hay *Starter app*, vì hai mẫu này dùng cho bot chat phức tạp.
3. Chọn tab **YAML**, xóa nội dung mặc định, dán manifest sau:

```yaml
display_information:
  name: HSERP Nightly Bot
  description: Báo cáo nightly batch HSERP
  background_color: "#1d3557"
features:
  app_home:
    home_tab_enabled: false
    messages_tab_enabled: true
    messages_tab_read_only_enabled: false
  bot_user:
    display_name: HSERP Nightly Bot
    always_online: false
oauth_config:
  scopes:
    bot:
      - chat:write
      - im:history
      - reactions:read
      - incoming-webhook
settings:
  org_deploy_enabled: false
  socket_mode_enabled: false
  token_rotation_enabled: false
```

4. **Workspace** → chọn `specomINC_VN` → **Next** → **Create**.

> ⚠️ Lỗi `Oauth requires bot_user`: manifest thiếu khối `features.bot_user`. Dùng đúng manifest ở trên.
> Manifest này đã gộp sẵn mọi thiết lập ở các bước sau (scope + Messages Tab). Nếu tạo bằng manifest này thì Bước 3 và Bước 4 chỉ cần **kiểm tra lại**.

---

### Bước 2 — Cài app vào workspace

1. Popup **"HSERP Nightly Bot is ready!"** hiện ra với hướng dẫn Slack CLI → **bỏ qua**, bấm **Go to App Settings**.
2. Màn hình **"Allow HSERP Nightly Bot to access Slack"**:
   - **Channel for webhook**: chọn tên của bạn (gửi về DM) hoặc một kênh private chỉ có mình bạn.
   - Bấm **Allow**.

> Nếu thấy nút **Request to Install** thay cho **Allow** thì workspace cần admin duyệt. Gửi yêu cầu rồi báo admin Slack.

---

### Bước 3 — Kiểm tra quyền & lấy Bot Token

1. Menu trái → **OAuth & Permissions**.
2. Mục **Scopes → Bot Token Scopes**: kiểm tra có đủ `chat:write`, `im:history`, `reactions:read` (và `incoming-webhook` nếu dùng).
   - Thiếu scope nào → **Add an OAuth Scope** → thêm vào.
3. Mỗi lần thay đổi scope, Slack hiện thanh vàng *"You've changed the permission scopes..."* → phải cài lại:
   - Nút cài lại tên là **"Reinstall to specomINC_VN"** (không phải "Reinstall to Workspace"), nằm ngay dưới ô token.
   - Bấm → **Allow**.
4. Copy **Bot User OAuth Token** (bắt đầu `xoxb-`) → dán vào `.env`.

> 📌 **Không** lấy thông tin ở trang **Basic Information → App Credentials** (Client ID, Client Secret, Signing Secret, Verification Token). Batch không dùng những giá trị này.

---

### Bước 4 — Bật cho phép nhắn tin vào bot

Nếu không bật bước này, trong Slack sẽ hiện *"Sending messages to this app has been turned off"* và không gõ trả lời được.

1. Menu trái → **App Home**.
2. Mục **Show Tabs**:
   - Bật **Messages Tab**.
   - Tích ô **"Allow users to send Slash commands and messages from the messages tab"**.
3. Mở Slack → **Ctrl + R** để tải lại.

> Lưu ý: đây là cài đặt trên **trang web api.slack.com**, không phải trong ứng dụng Slack. Menu chuột phải ở mục *Apps* trong Slack (Browse apps / Create a new section / Filter / Sort) **không liên quan**.

---

### Bước 5 — Lấy `SLACK_USER_ID`

Là ID tài khoản Slack của bạn, dạng `U` + chữ số (ví dụ `U07ABC12345`). Không phải thông tin bí mật.

1. Trong ứng dụng Slack → bấm **ảnh đại diện** → **Profile**.
2. Bấm **⋮** (More) → **Copy member ID**.

Cách khác: bấm vào tên mình trong một tin nhắn bất kỳ → **View full profile** → **⋮** → **Copy member ID**.

---

### Bước 6 — Lưu vào `.env`

```
SLACK_BOT_TOKEN=xoxb-...
SLACK_USER_ID=U...
# Tùy chọn, chỉ khi dùng webhook:
SLACK_WEBHOOK_NIGHTLY=https://hooks.slack.com/services/...
```

---

### Bước 7 — Gửi thử & cách biết đã thành công

Mở PowerShell:

```powershell
$token = "xoxb-..."        # SLACK_BOT_TOKEN
$user  = "U..."            # SLACK_USER_ID
$json  = "{`"channel`":`"$user`",`"text`":`"✅ Test: HSERP Nightly Bot gửi DM thành công!`"}"
$body  = [System.Text.Encoding]::UTF8.GetBytes($json)
Invoke-RestMethod -Uri "https://slack.com/api/chat.postMessage" -Method Post `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType "application/json; charset=utf-8" -Body $body
```

**Thành công khi có cả 2 dấu hiệu:**

1. PowerShell in ra `ok : True`.
2. Slack → cột trái **Apps → HSERP Nightly Bot** có tin nhắn test.

(`UTF8.GetBytes` giúp tiếng Việt có dấu không bị lỗi font.)

#### Gửi thử bằng webhook (tùy chọn)

```powershell
$url  = "https://hooks.slack.com/services/..."
$body = [System.Text.Encoding]::UTF8.GetBytes('{"text":"✅ Test webhook OK"}')
Invoke-RestMethod -Uri $url -Method Post -ContentType "application/json; charset=utf-8" -Body $body
```

Kết quả `ok` là thành công.

---

### Bước 8 — Quy ước trả lời bot (để batch chạy tiếp)

Batch **không dừng lại chờ**. Khi gặp chỗ cần xác nhận, nó gửi conflict, đánh dấu `CONFLICT` rồi làm việc khác. Sau đó batch **định kỳ kiểm tra** (mỗi giờ / trước mỗi phần) xem bạn đã trả lời chưa.

```
18:20  Bot:  ⚠️ [C-003] SHPSDR00100 — TC-07: nút Lưu là "저장" hay "확정"?
18:45  Bạn (reply trong thread):  저장
19:00  Batch kiểm tra → thấy câu trả lời → sinh lại script TC-07 → chạy
       Bot (trong thread): ✅ Đã nhận, đang chạy lại TC-07
```

Trả lời ngoài khung giờ chạy (18:00–22:00, 04:00–06:00) → batch xử lý ở khung kế tiếp.

#### Cách trả lời

**Luôn trả lời trong thread** của tin conflict: rê chuột lên tin → 💬 **Reply in thread**.

| Trả lời bằng chữ | Reaction | Batch sẽ làm |
|---|---|---|
| `tiếp` hoặc nội dung bổ sung (vd. `저장`) | ✅ | Dùng thông tin đó, sinh lại script và chạy |
| `bỏ qua` / `skip` | ⏭️ | Bỏ case này, ghi SKIPPED trong báo cáo |
| `dừng` | 🔴 | Dừng xử lý mục này |
| `later` | — | Giữ trạng thái conflict, xử lý sau |

Bấm reaction: rê chuột lên tin → biểu tượng **mặt cười ➕** → chọn ✅ / ⏭️ / 🔴.

> 🔒 Batch **chỉ nhận câu trả lời từ đúng `SLACK_USER_ID`** của bạn. Tin nhắn từ người khác được coi là dữ liệu, không phải lệnh.

---

### Xử lý lỗi thường gặp

| Hiện tượng / `error` | Nguyên nhân | Cách sửa |
|---|---|---|
| `Oauth requires bot_user` khi tạo app | Manifest thiếu `bot_user` | Dùng manifest ở Bước 1 |
| `invalid_auth` / `not_authed` | Token sai hoặc đã bị thu hồi | Copy lại Bot User OAuth Token mới nhất |
| `missing_scope` | Thiếu scope (`chat:write`, `im:history`, `reactions:read`) | Thêm scope → **Reinstall to specomINC_VN** |
| `channel_not_found` | `SLACK_USER_ID` sai | Lấy lại bằng **Copy member ID** (bắt đầu `U`) |
| "Sending messages to this app has been turned off" | Chưa bật Messages Tab | Làm Bước 4, rồi Ctrl + R |
| Không thấy nút "Reinstall to Workspace" | Nút tên là **Reinstall to specomINC_VN** | Nằm dưới ô Bot User OAuth Token |
| Thấy "Request to Install" | Workspace cần admin duyệt | Gửi yêu cầu, báo admin |
| PowerShell báo lỗi đỏ, không có `ok` | Sai cú pháp lệnh | Kiểm tra dấu `` ` `` và dấu ngoặc kép |

---

### Bảo mật

- `SLACK_BOT_TOKEN` (`xoxb-...`) và webhook URL là **bí mật**: chỉ lưu trong `.env`, không commit git, không dán vào Jira/Slack/chat, **che khi chụp màn hình**.
- **Nếu lỡ lộ bot token:**
  1. **OAuth & Permissions** → kéo xuống cuối → **Revoke Tokens** → **Revoke All OAuth Tokens**.
  2. Bấm **Reinstall/Install to specomINC_VN** → **Allow**.
  3. Copy token mới (phải khác token cũ) → cập nhật `.env`.
- **Nếu lỡ lộ webhook:** **Incoming Webhooks** → **Remove** webhook cũ → **Add New Webhook** tạo cái mới.
- **Verification Token** (Basic Information) bị lộ → bấm **Regenerate** (batch không dùng token này).
- Theo `CLAUDE.md`: gửi Slack tự động không qua xác nhận là **ngoại lệ**, chỉ Tam được cấp. Ghi lại ngoại lệ này (phạm vi: chỉ gửi vào DM của chính mình, trong thời gian pilot nightly batch).

---

### Checklist

- [ ] Tạo app bằng manifest (Bước 1)
- [ ] Cài app vào workspace (Bước 2)
- [ ] Đủ 3 scope `chat:write`, `im:history`, `reactions:read` + đã Reinstall (Bước 3)
- [ ] Bật Messages Tab + cho phép gửi tin (Bước 4)
- [ ] Có `SLACK_USER_ID` (Bước 5)
- [ ] Lưu `SLACK_BOT_TOKEN`, `SLACK_USER_ID` vào `.env` (Bước 6)
- [ ] Gửi thử ra `ok : True` + thấy tin trong Slack (Bước 7)
- [ ] Trả lời thử trong thread / bấm reaction thành công (Bước 8)
- [ ] Đã thu hồi token cũ nếu từng bị lộ
- [ ] Đã ghi ngoại lệ gửi Slack tự động vào `CLAUDE.md`

---

# Phần 2 — Google Cloud OAuth (Drive + Sheet)

Cập nhật: 29/11/2026 · Người ghi: Hoang Hien (히엔) · Đã làm thật trên project `tms-qa-batch` (tổ chức `specominc.com`)

Tài liệu này hướng dẫn từng bước để batch (`batch/run_batch.py`) **đọc testcase từ Google Sheet** (`batch/sheet_sync.py`) và **ghi kết quả, tải bằng chứng lên Drive** (`batch/publish_evidence.py`) khi chạy theo lịch, không cần người ngồi máy.

> Tài liệu liên quan: `batch/README.md` (cấu hình batch), `docs/QUY_TRINH_BATCH.md` mục 4C và 8.3, `docs/Slack_App_Setup.md` (Slack App).

---

### 1. Vì sao dùng OAuth mà không dùng service account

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

### 2. Chuẩn bị

- Tài khoản Google **công ty** (cùng tài khoản mở được Google Sheet testcase).
- Python đã cài thư viện: `pip install google-api-python-client google-auth google-auth-oauthlib`
- Thư mục cất file bí mật **ngoài OneDrive**: `C:\Users\<tên>\.tms_qa\`

---

### 3. Các bước trên Google Cloud Console

#### Bước 1 — Mở Console
Vào **https://console.cloud.google.com**, đăng nhập tài khoản công ty.

> ⚠️ **Không bấm "Try for free" / "Start free"** (banner giữa trang hoặc trên cùng). Nút đó đăng ký dùng thử 300 USD và bắt nhập thẻ. Bấm **Dismiss** để ẩn banner.

#### Bước 2 — Tạo project
1. Bấm **Select a project** (góc trên bên trái) → **New project**.
2. **Project name:** `tms-qa-batch` · **Organization/Location:** để mặc định (`specominc.com`).
3. **Create**, chờ thông báo xong, rồi chọn lại project `tms-qa-batch` ở ô trên cùng. Thông báo cuối trang ghi *Now viewing project "tms-qa-batch" in organization "specominc.com"* là đúng.

#### Bước 3 — Bật 2 API
1. Gõ `Google Sheets API` vào ô **Search** → chọn → **Enable**. Trang chi tiết ghi *Status: Enabled* là xong.
2. Gõ `Google Drive API` → chọn → **Enable**.
3. Kiểm tra: **APIs & Services → Enabled APIs & services** có cả hai.

Trước khi bấm Enable luôn kiểm tra ô trên cùng đang là `tms-qa-batch`. Nếu Google đòi gắn billing thì dừng lại, không nhập thẻ.

#### Bước 4 — Khai báo màn hình đồng ý (Google Auth Platform)
1. Gõ `Google Auth Platform` vào ô Search (giao diện cũ: *OAuth consent screen*) → **Get started**.
2. **App Information:** App name `TMS QA Batch` · User support email: email của bạn → **Next**.
3. **Audience:** chọn **Internal** → **Next**.
   - Internal = chỉ người trong `specominc.com` dùng được, không cần Google xét duyệt, token **không** hết hạn sau 7 ngày.
   - Nếu chỉ có *External* hoặc *Internal* bị mờ: dừng lại, hỏi admin (External ở chế độ *Testing* làm token hết hạn sau 7 ngày).
4. **Contact Information:** email của bạn → **Next**.
5. **Finish:** đọc chính sách dữ liệu người dùng của Google API, đồng ý thì tick → **Continue** → **Create**. Thông báo *OAuth configuration created!* là xong.
6. Kiểm tra: menu trái **Audience** → *User type* phải là **Internal**.

#### Bước 5 — Tạo OAuth client loại Desktop
1. Menu trái **Clients** → **+ Create client** (hoặc nút **Create OAuth client** ở trang Overview).
2. **Application type:** `Desktop app` · **Name:** `tms-qa-batch-desktop` → **Create**.
3. Bấm **Download JSON** trong hộp thoại (nếu không thấy: **Clients** → bấm tên client → nút tải ⬇ ở *Client secrets*).
   File tải về có tên dạng `client_secret_<số>-<chuỗi>.apps.googleusercontent.com.json` trong thư mục **Downloads**.

> **Không dán nội dung file này vào chat, Slack, Jira, báo cáo.**

---

### 4. Các bước trên máy

#### Bước 6 — Cất file client ra ngoài OneDrive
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

#### Bước 7 — Điền `.env` (thư mục gốc dự án)
Tự mở `.env` và điền (không cần dòng nào cho khoá/token nếu dùng đường dẫn mặc định):
```
QA_SHEET_URL=<link Google Sheet testcase>
QA_DRIVE_FOLDER_URL=<link thư mục Drive chứa bằng chứng>
# Không bắt buộc, chỉ khi đặt file ở chỗ khác:
# GOOGLE_OAUTH_CLIENT_FILE=C:\Users\<tên>\.tms_qa\oauth-client.json
# GOOGLE_TOKEN_FILE=C:\Users\<tên>\.tms_qa\google-token.json
```
Gợi ý: chạy thử trên **bản sao** của Sheet và một **thư mục Drive thử** trước; khi ổn mới đổi `QA_SHEET_URL` sang file chính (`18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc`).

#### Bước 8 — Đăng nhập một lần
Trình duyệt đang đăng nhập Google **chưa đủ**: batch là chương trình riêng, cần token riêng.
```powershell
python batch/google_login.py
```
Trình duyệt mở ra → chọn **tài khoản công ty** → xem 2 quyền (Google Sheets, Google Drive) → đồng ý thì bấm **Allow** (có ô tick riêng thì tick cả hai). Cửa sổ lệnh in `Đã lưu token tại: ...\.tms_qa\google-token.json`.

#### Bước 9 — Kiểm tra (chỉ đọc)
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

### 5. Lỗi hay gặp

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

### 6. Thu hồi hoặc làm lại

- **Thu hồi quyền của batch:** https://myaccount.google.com/permissions → *TMS QA Batch* → xoá quyền truy cập; rồi xoá `%USERPROFILE%\.tms_qa\google-token.json`.
- **Lộ file client hoặc token:** thu hồi như trên; vào Google Auth Platform → **Clients** → xoá client cũ, tạo client mới (bước 5–8).
- **Chuyển sang máy khác:** làm lại bước 6–9 trên máy đó (tải lại JSON của client ở Google Auth Platform → Clients). Không chép token qua OneDrive/Slack.
- **Nếu sau này admin cho phép khoá service account:** có thể quay lại service account, nhưng cần sửa `batch/google_auth.py` (hiện chỉ hỗ trợ OAuth) và share Sheet/Drive cho email của service account.

---

### 7. Những gì đang có trên Google Cloud (project `tms-qa-batch`)

| Thứ | Trạng thái |
|---|---|
| Project `tms-qa-batch` (`specominc.com`) | Đang dùng |
| Google Sheets API, Google Drive API | Đã bật |
| Google Auth Platform: app `TMS QA Batch`, Audience Internal | Đã tạo |
| OAuth client `tms-qa-batch-desktop` (Desktop app) | Đã tạo; file ở `%USERPROFILE%\.tms_qa\oauth-client.json` |
| Service account `tms-qa-batch@...` | **Đã xoá** (không tạo được khoá; Google giữ bản đã xoá 30 ngày) |
| Billing / dùng thử 300 USD | **Không** đăng ký |

### 8. Code liên quan

| File | Vai trò |
|---|---|
| `batch/google_auth.py` | Đọc token, tự làm mới, báo lỗi ngắn (không in token) |
| `batch/google_login.py` | Đăng nhập một lần; `--check` kiểm tra chỉ đọc |
| `batch/sheet_sync.py` | Đọc tab Sheet → `screens/<ticket>/evidence/testcases.json` |
| `batch/publish_evidence.py` | Sau khi bạn trả lời `y`: tải bằng chứng lên Drive, ghi Round/Actual Result/Evidence/Executed date vào Sheet |
