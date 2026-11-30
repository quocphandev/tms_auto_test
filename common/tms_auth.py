"""Đăng nhập tự động bằng tài khoản test trong .env (người dùng cho phép ngày 2026-11-28).

- Đọc <PREFIX>_TEST_ID / <PREFIX>_TEST_PW từ .env ở thư mục gốc dự án, LÚC CHẠY.
- KHÔNG in, ghi log, ghi file hay đưa mật khẩu vào báo cáo/Jira/Slack.
- Điền form ngay trong tab script mở (token chỉ sống trong đúng tab đó).
- Không có khoá trong .env hoặc điền form lỗi -> script quay về chờ người dùng đăng nhập tay.
"""

from __future__ import annotations

import os

from playwright.sync_api import Page

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def load_env_creds(prefix: str = "HIEN") -> tuple[str, str] | None:
    """Trả về (id, mật khẩu) của <PREFIX>_TEST_ID/PW, hoặc None nếu thiếu."""
    try:
        d: dict[str, str] = {}
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip().strip('"').strip("'")
        u, pw = d.get(f"{prefix.upper()}_TEST_ID", ""), d.get(f"{prefix.upper()}_TEST_PW", "")
        return (u, pw) if u and pw else None
    except OSError:
        return None


def auto_login(page: Page, creds: tuple[str, str]) -> bool:
    """Điền form đăng nhập (dò theo input[type=password]) rồi Enter."""
    try:
        pw = page.locator("input[type=password]").first
        pw.wait_for(state="visible", timeout=15000)
        user = page.locator("input:not([type=password]):not([type=hidden]):not([type=checkbox])").first
        user.fill(creds[0])
        pw.fill(creds[1])
        pw.press("Enter")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"    [auto-login] không điền được form: {str(e)[:120]}")
        return False


def resolve_creds(manual: bool, account: str) -> tuple[str, str] | None:
    """Quyết định dùng tài khoản nào; in thông báo (không in mật khẩu)."""
    if manual:
        print(">>> --manual-login: bạn tự đăng nhập trong cửa sổ trình duyệt.")
        return None
    creds = load_env_creds(account)
    if creds:
        print(f">>> Tự đăng nhập bằng tài khoản {account.upper()} trong .env (không in mật khẩu).")
    else:
        print(f">>> Không có {account.upper()}_TEST_ID/PW trong .env — chuyển sang đăng nhập tay.")
    return creds
