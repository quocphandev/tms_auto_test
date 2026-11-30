"""Đăng nhập Google MỘT lần cho batch (OAuth bằng tài khoản của chính bạn) và kiểm tra quyền đọc.

  python batch/google_login.py            mở trình duyệt để đăng nhập + đồng ý, lưu token ngoài OneDrive
  python batch/google_login.py --check    chỉ ĐỌC: thử mở Sheet (QA_SHEET_URL) và thư mục Drive (QA_DRIVE_FOLDER_URL)

Không in token hay nội dung file client. Token mặc định: %USERPROFILE%/.tms_qa/google-token.json (xem batch/google_auth.py).
Thu hồi quyền bất cứ lúc nào: https://myaccount.google.com/permissions -> "TMS QA Batch" -> Xóa quyền truy cập, rồi xoá file token.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import google_auth  # noqa: E402
import publish_evidence as pub  # noqa: E402


def login(client_file: str, token_file: str) -> int:
    if not os.path.isfile(client_file):
        print("Chưa có file OAuth client:", client_file)
        print("Tải ở Google Cloud -> Google Auth Platform -> Clients -> Download JSON, rồi đặt vào đường dẫn trên.")
        return 1
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(client_file, google_auth.SCOPES)
    print("Đang mở trình duyệt để đăng nhập Google. Chọn đúng tài khoản công ty và bấm Cho phép (Allow).")
    creds = flow.run_local_server(port=0, open_browser=True, prompt="consent",
                                  authorization_prompt_message="Nếu trình duyệt không tự mở, mở link này: {url}",
                                  success_message="Đăng nhập xong. Có thể đóng tab này và quay lại cửa sổ lệnh.")
    if not creds.refresh_token:
        print("Không nhận được refresh token, batch sẽ không tự làm mới được. Thử lại (Google chỉ cấp khi có màn đồng ý).")
        return 1
    google_auth.save(creds, token_file)
    print("Đã lưu token tại:", token_file)
    print("Kiểm tra tiếp:  python batch/google_login.py --check")
    return 0


def check(cfg: dict) -> int:
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    try:
        cred = google_auth.load_credentials(*cfg["oauth"])
    except RuntimeError as e:
        print("Lỗi:", e)
        return 1
    bad = 0
    if cfg.get("sheet"):
        try:
            sh = build("sheets", "v4", credentials=cred, cache_discovery=False)
            meta = sh.spreadsheets().get(spreadsheetId=cfg["sheet"], fields="properties.title,sheets.properties.title").execute()
            tabs = [t["properties"]["title"] for t in meta.get("sheets", [])]
            print(f"Sheet OK: {meta['properties']['title']} · {len(tabs)} tab")
            print("  " + " | ".join(tabs))
        except HttpError as e:
            bad += 1
            print(f"Sheet LỖI {e.resp.status}: {getattr(e, 'reason', '') or 'không đọc được'}")
    else:
        print("Bỏ qua Sheet: chưa điền QA_SHEET_URL trong .env")
    if cfg.get("folder"):
        try:
            dr = build("drive", "v3", credentials=cred, cache_discovery=False)
            f = dr.files().get(fileId=cfg["folder"], fields="name,driveId,capabilities(canAddChildren)", supportsAllDrives=True).execute()
            where = "Shared Drive" if f.get("driveId") else "My Drive"
            can = f.get("capabilities", {}).get("canAddChildren")
            print(f"Drive OK: thư mục '{f['name']}' ({where}) · được thêm file: {'có' if can else 'KHÔNG'}")
            bad += not can
        except HttpError as e:
            bad += 1
            print(f"Drive LỖI {e.resp.status}: {getattr(e, 'reason', '') or 'không mở được thư mục'}")
    else:
        print("Bỏ qua Drive: chưa điền QA_DRIVE_FOLDER_URL trong .env")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="chỉ đọc: thử mở Sheet và thư mục Drive")
    a = ap.parse_args()
    cfg = pub.load_cfg()
    return check(cfg) if a.check else login(*cfg["oauth"])


if __name__ == "__main__":
    sys.exit(main())
