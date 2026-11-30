# Hướng dẫn tạo và cài đặt Slack App — HSERP Nightly Bot

> Mục đích: nightly batch gửi báo cáo/conflict vào **DM của chính mình** trên Slack, và đọc câu trả lời (thread hoặc reaction) để chạy tiếp.
> Workspace: `specomINC_VN` · Ngày lập: 2026-11-28

---

## Tổng quan

| Thành phần | Giá trị / Ghi chú |
|---|---|
| Tên app | `HSERP Nightly Bot` |
| Cách gửi tin | Bot token (`chat:write`) gửi DM tới `SLACK_USER_ID` |
| Cách nhận trả lời | Đọc reply trong thread (`im:history`) hoặc reaction (`reactions:read`) |
| Webhook | Tùy chọn, chỉ dùng nếu muốn gửi vào một kênh cố định |
| Thông tin lưu ở | `.env` trong repo (đã gitignore) |

### Quyền (scope) của bot

| Scope | Dùng để |
|---|---|
| `chat:write` | Gửi tin nhắn / trả lời trong thread |
| `im:history` | Đọc câu trả lời của bạn trong DM với bot |
| `reactions:read` | Đọc reaction ✅ ⏭️ 🔴 bạn bấm |
| `incoming-webhook` | (Tùy chọn) gửi qua webhook vào một kênh |

Nguyên tắc: chỉ cấp đúng quyền cần dùng. Bot **không** đọc kênh khác, **không** đọc DM của người khác.

---

## Bước 1 — Tạo app bằng manifest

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

## Bước 2 — Cài app vào workspace

1. Popup **"HSERP Nightly Bot is ready!"** hiện ra với hướng dẫn Slack CLI → **bỏ qua**, bấm **Go to App Settings**.
2. Màn hình **"Allow HSERP Nightly Bot to access Slack"**:
   - **Channel for webhook**: chọn tên của bạn (gửi về DM) hoặc một kênh private chỉ có mình bạn.
   - Bấm **Allow**.

> Nếu thấy nút **Request to Install** thay cho **Allow** thì workspace cần admin duyệt. Gửi yêu cầu rồi báo admin Slack.

---

## Bước 3 — Kiểm tra quyền & lấy Bot Token

1. Menu trái → **OAuth & Permissions**.
2. Mục **Scopes → Bot Token Scopes**: kiểm tra có đủ `chat:write`, `im:history`, `reactions:read` (và `incoming-webhook` nếu dùng).
   - Thiếu scope nào → **Add an OAuth Scope** → thêm vào.
3. Mỗi lần thay đổi scope, Slack hiện thanh vàng *"You've changed the permission scopes..."* → phải cài lại:
   - Nút cài lại tên là **"Reinstall to specomINC_VN"** (không phải "Reinstall to Workspace"), nằm ngay dưới ô token.
   - Bấm → **Allow**.
4. Copy **Bot User OAuth Token** (bắt đầu `xoxb-`) → dán vào `.env`.

> 📌 **Không** lấy thông tin ở trang **Basic Information → App Credentials** (Client ID, Client Secret, Signing Secret, Verification Token). Batch không dùng những giá trị này.

---

## Bước 4 — Bật cho phép nhắn tin vào bot

Nếu không bật bước này, trong Slack sẽ hiện *"Sending messages to this app has been turned off"* và không gõ trả lời được.

1. Menu trái → **App Home**.
2. Mục **Show Tabs**:
   - Bật **Messages Tab**.
   - Tích ô **"Allow users to send Slash commands and messages from the messages tab"**.
3. Mở Slack → **Ctrl + R** để tải lại.

> Lưu ý: đây là cài đặt trên **trang web api.slack.com**, không phải trong ứng dụng Slack. Menu chuột phải ở mục *Apps* trong Slack (Browse apps / Create a new section / Filter / Sort) **không liên quan**.

---

## Bước 5 — Lấy `SLACK_USER_ID`

Là ID tài khoản Slack của bạn, dạng `U` + chữ số (ví dụ `U07ABC12345`). Không phải thông tin bí mật.

1. Trong ứng dụng Slack → bấm **ảnh đại diện** → **Profile**.
2. Bấm **⋮** (More) → **Copy member ID**.

Cách khác: bấm vào tên mình trong một tin nhắn bất kỳ → **View full profile** → **⋮** → **Copy member ID**.

---

## Bước 6 — Lưu vào `.env`

```
SLACK_BOT_TOKEN=xoxb-...
SLACK_USER_ID=U...
# Tùy chọn, chỉ khi dùng webhook:
SLACK_WEBHOOK_NIGHTLY=https://hooks.slack.com/services/...
```

---

## Bước 7 — Gửi thử & cách biết đã thành công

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

### Gửi thử bằng webhook (tùy chọn)

```powershell
$url  = "https://hooks.slack.com/services/..."
$body = [System.Text.Encoding]::UTF8.GetBytes('{"text":"✅ Test webhook OK"}')
Invoke-RestMethod -Uri $url -Method Post -ContentType "application/json; charset=utf-8" -Body $body
```

Kết quả `ok` là thành công.

---

## Bước 8 — Quy ước trả lời bot (để batch chạy tiếp)

Batch **không dừng lại chờ**. Khi gặp chỗ cần xác nhận, nó gửi conflict, đánh dấu `CONFLICT` rồi làm việc khác. Sau đó batch **định kỳ kiểm tra** (mỗi giờ / trước mỗi phần) xem bạn đã trả lời chưa.

```
18:20  Bot:  ⚠️ [C-003] SHPSDR00100 — TC-07: nút Lưu là "저장" hay "확정"?
18:45  Bạn (reply trong thread):  저장
19:00  Batch kiểm tra → thấy câu trả lời → sinh lại script TC-07 → chạy
       Bot (trong thread): ✅ Đã nhận, đang chạy lại TC-07
```

Trả lời ngoài khung giờ chạy (18:00–22:00, 04:00–06:00) → batch xử lý ở khung kế tiếp.

### Cách trả lời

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

## Xử lý lỗi thường gặp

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

## Bảo mật

- `SLACK_BOT_TOKEN` (`xoxb-...`) và webhook URL là **bí mật**: chỉ lưu trong `.env`, không commit git, không dán vào Jira/Slack/chat, **che khi chụp màn hình**.
- **Nếu lỡ lộ bot token:**
  1. **OAuth & Permissions** → kéo xuống cuối → **Revoke Tokens** → **Revoke All OAuth Tokens**.
  2. Bấm **Reinstall/Install to specomINC_VN** → **Allow**.
  3. Copy token mới (phải khác token cũ) → cập nhật `.env`.
- **Nếu lỡ lộ webhook:** **Incoming Webhooks** → **Remove** webhook cũ → **Add New Webhook** tạo cái mới.
- **Verification Token** (Basic Information) bị lộ → bấm **Regenerate** (batch không dùng token này).
- Theo `CLAUDE.md`: gửi Slack tự động không qua xác nhận là **ngoại lệ**, chỉ Tam được cấp. Ghi lại ngoại lệ này (phạm vi: chỉ gửi vào DM của chính mình, trong thời gian pilot nightly batch).

---

## Checklist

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
