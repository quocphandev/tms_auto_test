"""Builder dựng dữ liệu tiền điều kiện DÙNG CHUNG giữa các màn (dùng với `R.fixture(tên, builder, page)` của common/tms_runner.py).

Quy ước:
- Mỗi builder: `def build_xxx(page, ctx, R) -> giá trị (id/tên mục [QA-AI])`; trả None/ném lỗi nếu không dựng được (Runner sẽ ghi NEED_DATA_FAILED).
- CHỈ tạo mục có tiền tố `[QA-AI]`; không đổi cài đặt dùng chung; được dùng tài khoản test trong .env làm người duyệt/nhận qua `R.as_account("TRANG")`
  (người dùng cho phép 2026-12-05). Mục tạo ra Runner tự ghi `created_fixtures` để `/tms-cleanup` dọn.
- Dùng trong script màn:
      import os, sys
      sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_shared"))
      import fixtures as fx
      rid = R.fixture("final_report", lambda page, ctx: fx.build_final_approved_report(page, ctx, R), page)
- Dò được luồng mới -> thêm builder ở đây và ghi luồng vào `app_map.md`. Không ghi mật khẩu/token.
"""
from __future__ import annotations


def build_final_approved_report(page, ctx, R):
    """TODO (Claude điền khi dò được luồng): tạo báo cáo `[QA-AI]` -> nộp -> duyệt đến trạng thái 최종 통과 (dùng R.as_account cho người duyệt).
    Trả về tên/id báo cáo. Chưa dò được luồng -> ném RuntimeError để ca ghi NEED_DATA_FAILED (kèm lý do cụ thể)."""
    raise RuntimeError("chưa có builder: cần dò luồng tạo/nộp/duyệt báo cáo (xem screens/_shared/app_map.md)")
