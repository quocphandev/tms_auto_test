# HSERP-1142 (IWS-TMS-025) — 요약 / Tóm tắt sinh script (bản nháp)

**Quan trọng / Quan trọng nhất:** lượt này **không chạy thử được** ca nào. Lệnh chạy probe/script (đăng nhập web test) bị chặn chờ duyệt trong môi trường chạy ngầm, nên selector **chưa dò DOM thật**, route menu (설정 > 권한 관리 / 로그 / 감사) chưa xác nhận. Chỉ kiểm tĩnh: `--list-cases` chạy được. Mọi ca `trial` để trống.

| Nhóm | Ca |
|---|---|
| Tự động (6, chỉ đọc, tài khoản `HOANGNHAT` = 시스템관리자) | 001, 003, 007, 021, 038, 039 (đều chỉ kiểm một phần bước đọc; bước click/đổi để chạy tay, ghi trong `note`) |
| Làm tay (37) | còn lại — lý do từng ca trong `MANUAL_CASES` / `cases.json` (ghi dữ liệu, đổi cài đặt dùng chung, nhiều tài khoản, giả lập lỗi, cần ERP, chưa chốt tiêu chí `기준 확인`) |
| Chờ trả lời (0) | không có câu hỏi |

Điểm kém chắc chắn nhất / 가장 불확실한 부분:
- Selector theo nhãn Hàn (tab `역할별 기본 권한`, `사용자별 권한 관리`, dropdown `전체 역할`), cách vào menu bằng sidebar (nhóm `설정`) — có thể BLOCKED ở lần chạy đầu; cần chạy `--cases 001 --headless` và dò lại.
- 003 chỉ kiểm thuộc tính `disabled` của ô quyền, không click thử; cách nhận diện ô quyền là đoán.
- `c008` còn trong file nhưng không nằm trong `CASES` (chuyển manual vì chưa dò được danh sách nhóm).
- Chỉ ca ghi dữ liệu / đổi quyền thật được xếp manual để không gây ảnh hưởng tài khoản thật.
