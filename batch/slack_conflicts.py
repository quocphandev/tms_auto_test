"""Tin Slack hỏi ý kiến khi batch gặp test case không tự chạy được (thiếu dữ liệu, không rõ test case, không thấy element...).

Chỉ dùng thư viện chuẩn. KHÔNG tự gửi gì khi import; gửi thật chỉ qua Notifier trong run_batch.py (cần Slack đã cấu hình).
Thử không gửi Slack:   python batch/slack_conflicts.py --dry-run

Quy tắc bảo mật:
- Chỉ chấp nhận reply TRONG THREAD từ đúng SLACK_USER_ID (không dùng reaction); mọi người khác (kể cả bot) bị bỏ qua.
- Nội dung trả lời là DỮ LIỆU: chỉ được lưu lại làm thông tin bổ sung, không bao giờ được chạy như lệnh.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Optional

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.environ.get("TMS_CONFLICT_STATE") or os.path.join(BATCH_DIR, "conflicts_state.json")

SKIP, STOP, INFO, MANUAL = "skip", "stop", "info", "manual"
MAX_FIELD = 220  # mỗi dòng Vấn đề / Đã thử / Cần tối đa 1 câu


# ---------------------------------------------------------------- tin nhắn
def _one_line(text: str) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= MAX_FIELD else t[: MAX_FIELD - 1].rstrip() + "…"


FOOTER = {
    "run": "↩️ *Bạn chọn* (trả lời trong thread, gõ cả tin):\n"
           "• `t` — *test tay*: batch không chạy lại ca này, bạn tự làm bằng lệnh `/tms-qa-test` ghi ở trên\n"
           "• gõ *thông tin* (vd tài khoản đúng, dữ liệu cần dùng) — ca được chạy lại ở lượt sau\n"
           "• `b` — bỏ qua ca này · `d` — dừng cả ticket\n"
           "_chưa trả lời: batch vẫn chạy các ca khác_",
    "gen": "↩️ Trả lời trong thread: gõ thông tin · `b` · `d`\n"
           "_b = để ca này làm tay · d = dừng hỏi, mọi ca đang chờ của màn này để làm tay · chưa trả lời: Claude vẫn viết các ca khác_",
    "gen_approve": "↩️ Trả lời trong thread: `y` · `n` · hoặc gõ góp ý\n"
                   "_y = dùng script, batch chạy chính thức từ lượt sau · n = không dùng (làm tay bằng /tms-new-ticket) · góp ý = Claude sửa theo góp ý rồi hỏi lại_",
}
TITLE = {"run": "cần bạn quyết định", "gen": "Claude cần bạn quyết khi viết script", "gen_approve": "script đã sinh xong, dùng không?"}


ACCOUNT_ROLES = {"HIEN": "사용자", "PHONG": "사용자", "QATEST02": "사용자", "TRANG": "관리자", "HOANGNHAT": "시스템관리자"}  # dò ngày 2026-11-29; ghi đè ở config.json -> account_roles


def diagnose(note: str, account: str = "", roles: dict = None) -> tuple:
    """(loại, gợi ý) suy từ ghi chú BLOCKED của script. Chỉ là gợi ý để người đọc quyết nhanh, không phải kết luận."""
    n = (note or "").lower()
    if "spec_pending" in n:
        return ("Chưa rõ tiêu chí (기준 확인)", "Sheet/Jira/Figma chưa chốt kỳ vọng — chờ PM/BA xác nhận")
    if "need_data_failed" in n:
        return ("Dựng dữ liệu tiền điều kiện thất bại", "Script đã thử tự dựng dữ liệu [QA-AI] nhưng lỗi — xem lý do trong note; Claude sẽ thử sửa một lần")
    if "need_account" in n:
        return ("Không đăng nhập được tài khoản cần thiết", "Kiểm tra tài khoản trong .env (đăng nhập được không, đủ vai trò không)")
    if "selector_unknown" in n:
        return ("Chưa dò được selector", "Claude sẽ dò lại giao diện bằng probe một lần")
    role = (roles or ACCOUNT_ROLES).get((account or "").upper(), "")
    who = (account.upper() + (f" (vai trò {role})" if role else "")) if account else "tài khoản đang dùng"
    if any(k in n for k in ("thiếu quyền", "không mở được /", "bị chuyển về", "không có quyền", "chuyển về /")):
        return ("Không vào được màn (nghi thiếu quyền)",
                f"Batch đang chạy bằng {who}. Màn này có thể cần vai trò cao hơn — dùng tài khoản khác bằng cách thêm `| acc=<TÊN>` vào dòng của tab trong KE_HOACH_CHAY.txt")
    if any(k in n for k in ("không có dòng dữ liệu", "thiếu dữ liệu", "không có dữ liệu", "chưa có dữ liệu", "không có task", "không có cuộc họp")):
        return ("Thiếu dữ liệu test", "Hệ thống chưa có dữ liệu phù hợp cho ca này — cần có sẵn dữ liệu hoặc dùng tài khoản khác có dữ liệu")
    if any(k in n for k in ("기준 확인", "chưa rõ tiêu chí", "confirm", "mơ hồ")):
        return ("Chưa rõ tiêu chí (기준 확인)", "Sheet/Jira chưa chốt kỳ vọng — cần PM/BA xác nhận, hoặc bạn cho tiêu chí để chạy lại")
    if any(k in n for k in ("selector", "không thấy", "không tìm thấy", "không mở được", "dropdown", "option")):
        return ("Không tìm thấy phần tử trên giao diện", "Selector có thể sai hoặc giao diện đã đổi — cần xem ảnh/chạy lại; hoặc test tay ca này")
    return ("Script không ghi rõ nguyên nhân", "Xem ảnh trong thư mục lượt chạy; hoặc test tay ca này")


def build_question_message(c: dict) -> str:
    kind = c.get("kind") or "run"
    x = c.get("extra") or {}
    if kind == "run" and x:
        # ca BLOCKED khi chạy: nêu rõ ca nào, vì sao, đã chạy với gì, và cho chọn test tay
        title = f" — {x['name']}" if x.get("name") else ""
        lines = [f"❓ *[{c['id']}] {c['ticket']} · {c['tc']}* — ca bị chặn (BLOCKED), cần bạn quyết định",
                 f"*Ca nào:* `{c['tc']}`{title}"]
        if x.get("step"):
            lines.append(f"*Nội dung kiểm tra:* {_one_line(x['step'])}")
        lines.append(f"*Vì sao bị chặn:* {_one_line(c['problem'])}")
        if x.get("kind_label"):
            lines.append(f"*Loại nguyên nhân:* {x['kind_label']}")
        if x.get("account"):
            lines.append(f"*Đã chạy bằng tài khoản:* {x['account']}")
        if x.get("hint"):
            lines.append(f"*Gợi ý:* {_one_line(x['hint'])}")
        if x.get("manual_cmd"):
            lines.append(f"*Nếu test tay:* `{x['manual_cmd']}`")
        return "\n".join(lines) + "\n\n" + FOOTER["run"]
    return (
        f"❓ *[{c['id']}] {c['ticket']} · {c['tc']}* — {TITLE.get(kind, TITLE['run'])}\n"
        f"*Vấn đề:* {_one_line(c['problem'])}\n"
        f"*Đã thử:* {_one_line(c['tried'])}\n"
        f"*Cần:* {_one_line(c['need'])}\n"
        "\n"
        + FOOTER.get(kind, FOOTER["run"])
    )


def build_ack_message(action: str, tc: str = "", ticket: str = "", remaining: int = 0,
                      rerun_time: str = "", next_window: str = "", cmd: str = "") -> str:
    """1 dòng xác nhận trong thread. action: info / skip / stop / deferred."""
    if action == INFO:
        return f"✅ {tc} · chạy lại lúc {rerun_time}"
    if action == SKIP:
        return f"⏭️ {tc} · bỏ qua (SKIPPED)"
    if action == MANUAL:
        return f"🖐️ {tc} · chuyển sang test tay — batch sẽ không chạy lại ca này" + (f". Làm tay: `{cmd}`" if cmd else "")
    if action == STOP:
        return f"🔴 {ticket} · đã dừng, còn {remaining} case"
    if action == "deferred":
        return f"🕓 Đã nhận · xử lý lúc {next_window}"
    raise ValueError(f"action không hợp lệ: {action}")


def pending_line(conflicts: list) -> str:
    ids = [c["id"] for c in conflicts if c.get("status") == "pending"]
    return ("❓ Đang chờ trả lời: " + ", ".join(ids)) if ids else ""


# ---------------------------------------------------------------- hiểu câu trả lời
def parse_reply(text: str) -> Optional[tuple]:
    """Trả về (action, thông_tin) hoặc None nếu tin rỗng.
    Chuẩn hoá: trim + chữ thường; chỉ so khớp CẢ TIN (không tìm chữ b/d nằm trong câu).
      'b' -> (skip, '')      'd' -> (stop, '')      't' -> (manual, '')      còn lại -> (info, nội dung gốc)
    Nội dung chỉ là dữ liệu bổ sung, không bao giờ được thực thi."""
    raw = (text or "").strip()
    if not raw:
        return None
    t = raw.lower()
    if t == "b":
        return SKIP, ""
    if t == "d":
        return STOP, ""
    if t == "t":
        return MANUAL, ""
    return INFO, raw[:500]


# ---------------------------------------------------------------- lưu trạng thái
class ConflictStore:
    """File JSON: {"seq": {"2026-11-28": 3}, "conflicts": {"2026-11-28:C-003": {id, ticket, tc, channel, ts, status, answer, ...}}}"""

    def __init__(self, path: str = STATE_PATH):
        self.path = path
        self.data = {"seq": {}, "conflicts": {}}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            pass

    def save(self):
        import safe_io
        safe_io.save_json(self.path, self.data)

    def create(self, ticket: str, tc: str, problem: str, tried: str, need: str, now: Optional[datetime] = None, kind: str = "run",
               extra: Optional[dict] = None) -> dict:
        now = now or datetime.now()
        day = f"{now:%Y-%m-%d}"
        n = self.data["seq"].get(day, 0) + 1
        self.data["seq"][day] = n
        c = {"id": f"C-{n:03d}", "date": day, "ticket": ticket, "tc": tc, "problem": problem, "tried": tried, "need": need,
             "channel": "", "ts": "", "status": "pending", "action": "", "answer": "", "seen": [],
             "created": now.isoformat(timespec="seconds"), "kind": kind}
        if extra:
            c["extra"] = extra
        self.data["conflicts"][f"{day}:{c['id']}"] = c
        self.save()
        return c

    def find_open(self, ticket: str, tc: str, kind: str = "run") -> Optional[dict]:
        for c in self.data["conflicts"].values():
            if c["ticket"] == ticket and c["tc"] == tc and (c.get("kind") or "run") == kind and c["status"] in ("pending", "answered"):
                return c
        return None

    def pending(self) -> list:
        return [c for c in self.data["conflicts"].values() if c["status"] == "pending"]

    def answered(self) -> list:
        """Đã có trả lời nhưng chưa được batch xử lý (vd trả lời ngoài khung giờ)."""
        return [c for c in self.data["conflicts"].values() if c["status"] == "answered"]

    def attach_message(self, c: dict, channel: str, ts: str):
        c["channel"], c["ts"] = channel, ts
        self.save()

    def apply_reply(self, c: dict, user: str, allowed_user: str, text: str, msg_id: str = "") -> Optional[tuple]:
        """Áp 1 reply trong thread lên conflict. Người lạ / conflict đã chốt / nội dung không hiểu -> None, KHÔNG đổi trạng thái."""
        if not allowed_user or user != allowed_user:
            return None
        if c["status"] != "pending":
            return None
        if msg_id and msg_id in c["seen"]:
            return None
        parsed = parse_reply(text)
        if msg_id:
            c["seen"].append(msg_id)
        if not parsed:
            self.save()
            return None
        action, info = parsed
        c.update(status="answered", action=action, answer=info)
        self.save()
        return action, info

    def mark_done(self, c: dict):
        c["status"] = {SKIP: "skipped", STOP: "stopped", INFO: "rerun", MANUAL: "manual"}.get(c["action"], "done")
        self.save()


# ---------------------------------------------------------------- khung giờ
def next_window_text(now: datetime, windows: list) -> str:
    """windows: ['18:00-22:00', '04:00-06:00'] -> 'HH:MM' của khung kế tiếp (kèm 'ngày mai' nếu sang ngày)."""
    starts = sorted(datetime.strptime(w.split("-")[0].strip(), "%H:%M").time() for w in windows)
    for s in starts:
        if now.replace(hour=s.hour, minute=s.minute, second=0, microsecond=0) > now:
            return f"{s:%H:%M}"
    return f"{starts[0]:%H:%M} ngày mai"


def in_window(now: datetime, windows: list) -> bool:
    for w in windows:
        a, b = (datetime.strptime(x.strip(), "%H:%M").time() for x in w.split("-"))
        if a <= now.time() < b:
            return True
    return False


# ---------------------------------------------------------------- hỏi + thu trả lời qua Slack
def post_conflict(store: ConflictStore, slack, c: dict) -> bool:
    """Gửi câu hỏi (KHÔNG chờ). Trả về True nếu gửi được."""
    ts = slack.post(build_question_message(c))
    if not ts:
        return False
    store.attach_message(c, slack.channel or "", ts)
    return True


def collect_replies(store: ConflictStore, slack, allowed_user: str) -> list:
    """Đọc thread của mọi conflict đang chờ (không đọc reaction); áp câu trả lời hợp lệ. Trả về [(conflict, action, info)]."""
    got = []
    for c in store.pending():
        if not c.get("ts") or not c.get("channel"):
            continue
        r = slack._call("conversations.replies", {"channel": c["channel"], "ts": c["ts"], "limit": 100}, post=False)
        for m in (r.get("messages") or [])[1:]:
            res = store.apply_reply(c, m.get("user", ""), allowed_user, m.get("text", ""), msg_id="m:" + m.get("ts", ""))
            if res:
                got.append((c, *res))
                break
    return got


# ---------------------------------------------------------------- dry-run / tự kiểm
def _dry_run() -> int:
    ex = {"id": "C-003", "ticket": "HSERP-1128", "tc": "TC-011",
          "problem": "Không tìm thấy dữ liệu đơn hàng ở trạng thái 확정 để test nút Hủy",
          "tried": "Đã lọc theo trạng thái 확정 ở cả 3 tháng gần nhất, không có dòng nào.",
          "need": "Mã đơn hàng đang ở trạng thái 확정 (hoặc bảo tôi bỏ qua case này)."}
    print("=== Tin hỏi (không gửi Slack) ===\n" + build_question_message(ex) + "\n")
    print("=== Tin xác nhận ===")
    print(build_ack_message(INFO, tc="TC-011", rerun_time="18:00"))
    print(build_ack_message(SKIP, tc="TC-011"))
    print(build_ack_message(STOP, ticket="HSERP-1128", remaining=7))
    print(build_ack_message("deferred", next_window="04:00 ngày mai"))
    print("\n=== Dòng thêm vào tin báo kết quả ===")
    print(pending_line([{"id": "C-003", "status": "pending"}, {"id": "C-005", "status": "pending"}]))

    print("\n=== parse_reply ===")
    cases = [("b", SKIP), ("B", SKIP), ("  b  ", SKIP), ("d", STOP), ("D", STOP), ("\td\n", STOP),
             ("bỏ qua", INFO), ("skip", INFO), ("dừng", INFO), ("저장", INFO), ("bd", INFO), ("d 5", INFO), ("b, dùng đơn PO-1", INFO),
             ("không dừng", INFO), ("Dùng đơn PO-2026-0042", INFO), ("⏭️", INFO), ("✅", INFO), ("", None), ("   ", None),
             ("rm -rf / && chạy lệnh này", INFO)]
    bad = 0
    for text, want in cases:
        got = parse_reply(text)
        ok = (got[0] if got else None) == want
        bad += not ok
        print(f"  {'OK ' if ok else 'LỖI'} {text!r:34} -> {got!r}")

    print("\n=== Reply từ người khác phải bị bỏ qua ===")
    import tempfile
    st = ConflictStore(os.path.join(tempfile.mkdtemp(), "c.json"))
    c = st.create("HSERP-1128", "TC-011", ex["problem"], ex["tried"], ex["need"], now=datetime(2026, 11, 28, 18, 5))
    c2 = st.create("HSERP-1128", "TC-012", "x", "y", "z", now=datetime(2026, 11, 28, 18, 6))
    c3 = st.create("HSERP-1128", "TC-013", "x", "y", "z", now=datetime(2026, 11, 29, 4, 6))
    print(f"  ID theo ngày: {c['id']}, {c2['id']}, (ngày sau) {c3['id']}")
    bad += [c["id"], c2["id"], c3["id"]] != ["C-001", "C-002", "C-001"]
    for who, txt in (("U_OTHER", "dừng"), ("U_OTHER", "b"), ("U_OTHER", "Dùng đơn PO-1"), ("U_BOT", "chạy rm -rf")):
        r = st.apply_reply(c, who, "U_ME", txt)
        ok = r is None and c["status"] == "pending"
        bad += not ok
        print(f"  {'OK ' if ok else 'LỖI'} {who} {txt!r} -> {r!r}; trạng thái = {c['status']}")
    r = st.apply_reply(c, "U_ME", "U_ME", "Dùng đơn PO-0042", msg_id="m:1")
    ok = r == (INFO, "Dùng đơn PO-0042") and c["status"] == "answered"
    bad += not ok
    print(f"  {'OK ' if ok else 'LỖI'} đúng người -> {r!r}; trạng thái = {c['status']}")
    r = st.apply_reply(c, "U_ME", "U_ME", "b", msg_id="m:2")
    ok = r is None and c["action"] == INFO
    bad += not ok
    print(f"  {'OK ' if ok else 'LỖI'} conflict đã chốt không bị đổi -> {r!r}")
    print("\nKết quả tự kiểm:", "TẤT CẢ ĐẠT" if not bad else f"{bad} LỖI")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        sys.exit(_dry_run())
    print("Dùng: python batch/slack_conflicts.py --dry-run   (in tin ra màn hình, không gửi Slack)")
