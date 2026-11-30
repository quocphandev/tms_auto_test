"""Cấu hình dự án đọc từ .env (chỉ URL/ID/tên, KHÔNG mật khẩu/token).

Thứ tự ưu tiên: biến môi trường > .env ở thư mục gốc dự án > mặc định (giá trị cũ trong CLAUDE.md),
nên thiếu khoá trong .env thì vẫn chạy như trước.

Khoá trong .env (xem .env.example):
  TMS_BASE_URL  JIRA_SITE  JIRA_PROJECT  FIGMA_FILE_KEY  FIGMA_URL
  QA_SHEET_URL  QA_DRIVE_FOLDER_URL  QA_DATA_PREFIX  QA_DEFAULT_ACCOUNT  QA_TESTER

Dùng:  from tms_config import load;  cfg = load();  cfg["base_url"]
In thử (không in bí mật):  python common/tms_config.py
"""
from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")

DEFAULTS = {
    "TMS_BASE_URL": "https://d36zje9iki0bfb.cloudfront.net",
    "JIRA_SITE": "specom-inc-vn.atlassian.net",
    "JIRA_PROJECT": "HSERP",
    "FIGMA_FILE_KEY": "Nfd643D1fYFrzFAVy9uU6t",
    "FIGMA_URL": "",
    "QA_SHEET_URL": "18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc",
    "QA_DRIVE_FOLDER_URL": "",
    "QA_DATA_PREFIX": "[QA-AI]",
    "QA_DEFAULT_ACCOUNT": "HIEN",
    "QA_TESTER": "Hoàng Hiền (hien)",
}


def read_env(path: str = ENV_PATH) -> dict:
    d: dict = {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return d


def parse_id(value: str, kind: str) -> str:
    """Link hoặc ID -> ID. kind: sheet | folder."""
    v = (value or "").strip()
    pat = r"/spreadsheets/d/([\w-]+)" if kind == "sheet" else r"/folders/([\w-]+)"
    m = re.search(pat, v)
    if m:
        return m.group(1)
    if re.fullmatch(r"[\w-]{20,}", v):
        return v
    m = re.search(r"[?&]id=([\w-]+)", v)
    return m.group(1) if m else ""


def load(env_path: str = ENV_PATH) -> dict:
    e = read_env(env_path)

    def g(k: str) -> str:
        return (os.environ.get(k) or e.get(k) or DEFAULTS.get(k, "")).strip()

    jira_site = g("JIRA_SITE").replace("https://", "").rstrip("/")
    return {
        "base_url": g("TMS_BASE_URL").rstrip("/"),
        "jira_site": jira_site,
        "jira_project": g("JIRA_PROJECT"),
        "jira_browse": f"https://{jira_site}/browse/",
        "figma_file_key": g("FIGMA_FILE_KEY"),
        "figma_url": g("FIGMA_URL"),
        "sheet_id": parse_id(g("QA_SHEET_URL"), "sheet"),
        "drive_folder_id": parse_id(g("QA_DRIVE_FOLDER_URL"), "folder"),
        "data_prefix": g("QA_DATA_PREFIX"),
        "default_account": g("QA_DEFAULT_ACCOUNT").upper(),
        "tester": g("QA_TESTER"),
    }


def ticket_url(ticket: str, cfg: dict | None = None) -> str:
    c = cfg or load()
    return c["jira_browse"] + ticket


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    c = load()
    for k, v in c.items():
        print(f"{k:16} {v if v else '(chưa cấu hình)'}")
