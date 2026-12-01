"""Ghi JSON an toàn trên thư mục OneDrive: os.replace hay bị PermissionError khi OneDrive/antivirus đang giữ file."""
import json
import os
import time


def replace_retry(tmp: str, path: str, tries: int = 8) -> None:
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.25 * (i + 1))
    # vẫn bị khoá: ghi thẳng đè nội dung (không nguyên tử nhưng không làm batch sập)
    with open(tmp, encoding="utf-8") as f:
        data = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)
    try:
        os.remove(tmp)
    except OSError:
        pass


def save_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    replace_retry(tmp, path)
