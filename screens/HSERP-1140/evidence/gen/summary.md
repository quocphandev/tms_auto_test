# HSERP-1140 (IWS-TMS-023) 설정 — tóm tắt sinh script / 스크립트 생성 요약

Tài khoản mặc định của script: `HOANGNHAT` (시스템관리자 = System Admin), vì màn 업무 기준 chỉ Admin/SysAdmin thấy. Chỉ đọc.

| Ca | Phân loại | Chạy thử | Ghi chú |
|---|---|---|---|
| 001 | làm tay | – | cần 3 vai trò; Admin có được xem không → 기준 확인 |
| 002 | tự động | PASS | nhãn 3 lựa chọn khác Sheet (전체/소속 조직/참여자만 vs Sheet) → 기준 확인 trong note |
| 003 | tự động | PASS | chỉ xác nhận trạng thái hiện tại (không chứng minh được "chưa từng lưu") |
| 004–007 | làm tay | – | ghi cài đặt chung / tạo task |
| 008 | tự động | PASS | khớp DOM + API `/api/admin/task-types`; chưa đối chiếu Figma |
| 009 | tự động | PASS | đọc thuộc tính `disabled`, không click |
| 010 | tự động | PASS | mở form 업무 등록 + dropdown, không lưu |
| 011 | làm tay | – | ghi cài đặt + tra log HSERP-1142 |

Chờ trả lời: không có. Kém chắc chắn nhất: 002 (map nhãn Sheet ↔ màn thật), 003 (trạng thái ban đầu), 010 (selector nút `업무 등록` đầu tiên + chip loại trong panel).
