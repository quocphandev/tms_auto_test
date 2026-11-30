"""Gửi tin / hỏi-đáp qua Slack cho batch TMS QA (chỉ dùng thư viện chuẩn, không cần cài thêm).

Cấu hình trong .env (thư mục gốc dự án) — KHÔNG in, KHÔNG ghi log, KHÔNG đưa vào báo cáo:
    SLACK_BOT_TOKEN=xoxb-...      Bot User OAuth Token của Slack App
    SLACK_USER_ID=U0123456789     Member ID của người nhận (Slack: Hồ sơ -> ⋯ -> Copy member ID)
Có thể ghi đè bằng biến môi trường cùng tên (dùng khi thử nghiệm).

Quyền (scopes) của Slack App: chat:write, im:write, im:history, reactions:read.
Bật thêm: App Home -> Messages Tab -> "Allow users to send Slash commands and messages from the messages tab".

Dùng thử:   python batch/slack_notify.py --test          gửi 1 tin thử vào DM
            python batch/slack_notify.py --ask-test      hỏi 1 câu, chờ bạn trả lời trong thread (2 phút)
"""

from __future__ import annotations

import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
API_BASE = os.environ.get("SLACK_API_BASE", "https://slack.com/api").rstrip("/")

# Cách trả lời được hiểu (so khớp sau khi bỏ dấu, chữ thường). Có thể trả lời trong thread hoặc bấm reaction.
WORDS = {
    "continue": {"tiep", "tiep tuc", "ok", "oke", "co", "yes", "y", "chay", "chay tiep", "dong y", "dc", "duoc"},
    "skip": {"bo qua", "skip", "qua", "bo"},
    "stop": {"dung", "stop", "huy", "khong", "ko", "no", "n", "thoi"},
    "retry": {"thu lai", "retry", "lai", "chay lai"},
}
REACTIONS = {
    "continue": {"white_check_mark", "+1", "thumbsup", "heavy_check_mark", "ok", "ok_hand"},
    "skip": {"fast_forward", "next_track_button", "arrow_right", "track_next"},
    "stop": {"octagonal_sign", "-1", "thumbsdown", "x", "no_entry", "stop_button"},
    "retry": {"repeat", "arrows_counterclockwise", "repeat_one", "leftwards_arrow_with_hook"},
}


def load_env(path: str = ENV_PATH) -> tuple[str, str] | None:
    """Trả về (token, user_id) hoặc None nếu thiếu."""
    d: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    token = os.environ.get("SLACK_BOT_TOKEN") or d.get("SLACK_BOT_TOKEN", "")
    user = os.environ.get("SLACK_USER_ID") or d.get("SLACK_USER_ID", "")
    return (token, user) if token and user else None


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() or c == " " else " " for c in t).split())


def parse_decision(text: str) -> str | None:
    """'tiếp' / 'bỏ qua' / 'dừng' / 'thử lại' (và đồng nghĩa) -> continue / skip / stop / retry; không hiểu -> None."""
    n = _norm(text)
    for decision, words in WORDS.items():
        if n in words:
            return decision
    for decision, words in WORDS.items():  # câu dài: tìm cụm từ ở đầu
        if any(n.startswith(w + " ") for w in words if len(w) > 2):
            return decision
    return None


class Slack:
    def __init__(self, token: str, user_id: str):
        self._token = token
        self.user_id = user_id
        self.channel: str | None = None
        self.last_error = ""  # mã lỗi Slack gần nhất (không chứa token)

    # ---- gọi API (không bao giờ ném lỗi ra ngoài; không bao giờ in token)
    def _call(self, method: str, params: dict | None = None, post: bool = True) -> dict:
        url = f"{API_BASE}/{method}"
        headers = {"Authorization": f"Bearer {self._token}"}
        data = None
        if post:
            headers["Content-Type"] = "application/json; charset=utf-8"
            data = json.dumps(params or {}).encode("utf-8")
        elif params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method="POST" if post else "GET")
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    time.sleep(min(int(e.headers.get("Retry-After", "3")), 30))
                    continue
                return {"ok": False, "error": f"http_{e.code}"}
            except (urllib.error.URLError, OSError, ValueError) as e:
                return {"ok": False, "error": f"net_{type(e).__name__}"}
        return {"ok": False, "error": "unknown"}

    def open_dm(self) -> str | None:
        if self.channel:
            return self.channel
        r = self._call("conversations.open", {"users": self.user_id})
        if r.get("ok"):
            self.channel = r["channel"]["id"]
        else:
            self.last_error = r.get("error", "unknown")
        return self.channel

    def post(self, text: str, thread_ts: str | None = None) -> str | None:
        ch = self.open_dm()
        if not ch:
            return None
        payload = {"channel": ch, "text": text, "mrkdwn": True, "unfurl_links": False}
        if thread_ts:
            payload["thread_ts"] = thread_ts
        r = self._call("chat.postMessage", payload)
        if not r.get("ok"):
            self.last_error = r.get("error", "unknown")
        return r.get("ts") if r.get("ok") else None

    def check_reply(self, ts: str) -> tuple[str | None, str]:
        """Xem người dùng đã trả lời / bấm reaction chưa. Trả về (quyết định hoặc None, ghi chú)."""
        ch = self.channel
        if not ch:
            return None, ""
        r = self._call("conversations.replies", {"channel": ch, "ts": ts, "limit": 50}, post=False)
        for m in (r.get("messages") or [])[1:]:
            if m.get("user") == self.user_id:
                d = parse_decision(m.get("text", ""))
                if d:
                    return d, m.get("text", "")[:80]
        rr = self._call("reactions.get", {"channel": ch, "timestamp": ts}, post=False)
        for rx in ((rr.get("message") or {}).get("reactions") or []):
            if self.user_id in (rx.get("users") or []):
                for d, names in REACTIONS.items():
                    if rx.get("name") in names:
                        return d, ":" + rx["name"] + ":"
        return None, ""

    def wait_decision(self, ts: str, until_ts: float, poll_s: float | None = None) -> str | None:
        """Chờ người dùng trả lời tới mốc `until_ts` (epoch). Hết hạn -> None."""
        poll = poll_s if poll_s is not None else float(os.environ.get("SLACK_POLL_S", "20"))
        while True:
            d, _ = self.check_reply(ts)
            if d:
                return d
            if time.time() >= until_ts:
                return None
            time.sleep(max(0.2, min(poll, until_ts - time.time())))


HINTS = {
    "invalid_auth": "SLACK_BOT_TOKEN sai hoặc đã bị thu hồi (phải bắt đầu bằng xoxb-). Sao chép lại ở OAuth & Permissions.",
    "token_revoked": "Token đã bị thu hồi. Cài lại app và lấy token mới.",
    "not_authed": "Không có token. Kiểm tra dòng SLACK_BOT_TOKEN trong .env.",
    "missing_scope": "App thiếu quyền. Thêm chat:write, im:write, im:history, reactions:read rồi Reinstall to Workspace.",
    "users_not_found": "SLACK_USER_ID sai (phải bắt đầu bằng U, lấy bằng Copy member ID).",
    "user_not_found": "SLACK_USER_ID sai (phải bắt đầu bằng U, lấy bằng Copy member ID).",
    "cannot_dm_bot": "SLACK_USER_ID đang là ID của một bot. Dùng member ID của CHÍNH BẠN.",
    "messages_tab_disabled": "Bật App Home -> Messages Tab và tick Allow users to send ... messages from the messages tab.",
    "app_not_installed": "Chưa cài app vào workspace. Chọn Install to Workspace.",
    "account_inactive": "Token thuộc tài khoản/app đã bị vô hiệu hoá.",
    "net_URLError": "Không kết nối được tới Slack (kiểm tra mạng/proxy).",
}


def _cli() -> int:
    creds = load_env()
    if not creds:
        print("Thiếu SLACK_BOT_TOKEN / SLACK_USER_ID trong .env (xem batch/README.md, mục Slack).")
        return 2
    s = Slack(*creds)
    if "--test" in sys.argv:
        ts = s.post("✅ Kết nối Slack cho batch TMS QA hoạt động. (tin thử)")
        if ts:
            print("Đã gửi tin thử. Mở Slack, mục Apps ở thanh bên trái để xem.")
            return 0
        print(f"Gửi thất bại. Mã lỗi Slack: {s.last_error or 'không rõ'}")
        print("Gợi ý:", HINTS.get(s.last_error, "xem https://api.slack.com/methods/chat.postMessage#errors"))
        return 1
    if "--ask-test" in sys.argv:
        ts = s.post("❓ Tin thử hỏi-đáp. Trả lời trong thread: `tiếp` / `bỏ qua` / `dừng` (hoặc bấm reaction ✅ / ⏭️ / 🛑). Chờ 2 phút.")
        if not ts:
            print(f"Gửi thất bại. Mã lỗi Slack: {s.last_error or 'không rõ'}")
            print("Gợi ý:", HINTS.get(s.last_error, "xem https://api.slack.com/methods/chat.postMessage#errors"))
            return 1
        d = s.wait_decision(ts, time.time() + 120, poll_s=5)
        print("Nhận được:", d if d else "không có trả lời trong 2 phút")
        return 0 if d else 1
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
