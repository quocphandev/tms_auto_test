"""Máy chủ web nhỏ để mở báo cáo từ link trong Slack (chỉ chạy trên máy này).

- Chỉ lắng nghe 127.0.0.1 (không ai ngoài máy này truy cập được), chỉ ĐỌC, chỉ phục vụ thư mục screens/ (ảnh, video, báo cáo).
  Không phục vụ .env hay bất cứ thư mục nào khác của dự án.
- Hỗ trợ tua video (Range).
- run_batch.py tự bật nó (nếu chưa chạy) trước khi gửi link. Chạy tay:  python batch/report_server.py  [--port 8765]
- Link có dạng  http://localhost:8765/HSERP-1128/evidence/runs/<lần chạy>/report/report.html
- Máy tắt / khởi động lại thì link tạm không mở được cho tới khi batch chạy lần sau (hoặc chạy lệnh trên).
"""
from __future__ import annotations

import http.server
import os
import re
import socket
import subprocess
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCREENS = os.path.join(ROOT, "screens")
DEFAULT_PORT = 8765
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
DETACHED = 0x00000008 if os.name == "nt" else 0


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=SCREENS, **k)

    def log_message(self, *a):  # im lặng
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng or "")
        if not (m and os.path.isfile(path)):
            return super().do_GET()
        size = os.path.getsize(path)
        a, b = m.groups()
        start = int(a) if a else max(0, size - int(b or 0))
        end = int(b) if (a and b) else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            self.send_error(416)
            return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionError):
                    break
                left -= len(chunk)


def is_up(port: int = DEFAULT_PORT) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def ensure_running(port: int = DEFAULT_PORT) -> bool:
    """Bật máy chủ (tách khỏi tiến trình hiện tại) nếu chưa chạy. Trả về True nếu đang chạy."""
    if is_up(port):
        return True
    try:
        subprocess.Popen([sys.executable, "-X", "utf8", os.path.abspath(__file__), "--port", str(port)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=(DETACHED | NO_WINDOW), close_fds=True)
    except OSError:
        return False
    import time
    for _ in range(20):
        if is_up(port):
            return True
        time.sleep(0.25)
    return False


def url_for(abs_path: str, port: int = DEFAULT_PORT) -> str:
    """Đường dẫn file trong screens/ -> link http. Trả về '' nếu file không nằm trong screens/."""
    rel = os.path.relpath(abs_path, SCREENS).replace("\\", "/")
    if rel.startswith(".."):
        return ""
    return f"http://localhost:{port}/" + "/".join(urllib.parse.quote(p) for p in rel.split("/"))


if __name__ == "__main__":
    port = DEFAULT_PORT
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.serve_forever()
