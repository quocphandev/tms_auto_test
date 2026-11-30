"""Đăng nhập Google cho batch bằng OAuth — dùng CHÍNH tài khoản Google của người dùng (không dùng service account).

Vì sao: tổ chức chặn tạo key service account (iam.disableServiceAccountKeyCreation), nên batch dùng OAuth client loại
"Desktop app" (project Google Cloud `tms-qa-batch`, Audience = Internal). Người dùng đăng nhập + đồng ý MỘT lần bằng
`python batch/google_login.py`; token làm mới được lưu ngoài OneDrive và batch tự làm mới khi hết hạn.

Hai file (đều ĐẶT NGOÀI OneDrive, KHÔNG in, KHÔNG ghi log, KHÔNG đưa vào báo cáo/Slack/Jira):
  GOOGLE_OAUTH_CLIENT_FILE  file client tải từ Google Auth Platform → Clients   (mặc định %USERPROFILE%\\.tms_qa\\oauth-client.json)
  GOOGLE_TOKEN_FILE         token do google_login.py tạo ra                      (mặc định %USERPROFILE%\\.tms_qa\\google-token.json)
Mọi thay đổi trên Sheet/Drive sẽ hiện là do người dùng đó thực hiện.
"""
from __future__ import annotations

import os

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",  # đọc testcase + ghi Round/Actual Result/Evidence/Executed date
    "https://www.googleapis.com/auth/drive",         # tạo thư mục + tải bằng chứng vào thư mục QA_DRIVE_FOLDER_URL
]
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), ".tms_qa")
DEFAULT_CLIENT = os.path.join(DEFAULT_DIR, "oauth-client.json")
DEFAULT_TOKEN = os.path.join(DEFAULT_DIR, "google-token.json")
LOGIN_HINT = "chạy `python batch/google_login.py` để đăng nhập Google một lần"


def paths(get) -> tuple[str, str]:
    """get: hàm đọc khoá cấu hình (env/.env). Trả về (file client, file token)."""
    return (get("GOOGLE_OAUTH_CLIENT_FILE") or DEFAULT_CLIENT, get("GOOGLE_TOKEN_FILE") or DEFAULT_TOKEN)


def problem(client_file: str, token_file: str) -> str:
    """'' nếu đủ để gọi Google; ngược lại nói thiếu gì (không lộ nội dung file)."""
    if not os.path.isfile(client_file):
        return "chưa có file OAuth client (GOOGLE_OAUTH_CLIENT_FILE)"
    if not os.path.isfile(token_file):
        return "chưa đăng nhập Google: " + LOGIN_HINT
    return ""


def save(creds, token_file: str) -> None:
    os.makedirs(os.path.dirname(token_file) or ".", exist_ok=True)
    tmp = token_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, token_file)


def load_credentials(client_file: str, token_file: str):
    """Đọc token, tự làm mới nếu hết hạn và lưu lại. Lỗi → RuntimeError với lý do ngắn (không chứa token)."""
    why = problem(client_file, token_file)
    if why:
        raise RuntimeError(why)
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    if creds.valid:
        return creds
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            raise RuntimeError("token Google bị thu hồi hoặc hết hạn: " + LOGIN_HINT) from None
        save(creds, token_file)
        return creds
    raise RuntimeError("token Google không dùng được: " + LOGIN_HINT)
