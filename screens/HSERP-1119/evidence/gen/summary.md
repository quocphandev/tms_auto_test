# HSERP-1119 홈 / 통합 대시보드 (Trang chủ / Dashboard) — tóm tắt sinh script (2026-11-29)

Script: `screens/HSERP-1119/test_hserp1119.py` (chỉ đọc, bản nháp). Tài khoản dò: `hien` (role USER, 210 mục xử lý).

## Bảng ca (분류 / Phân loại)

| Nhóm | Ca |
|---|---|
| Tự động 자동 (12) | 001, 003, 004, 013, 014, 015, 016, 017, 018, 019, 020, 024 |
| Làm tay 수동 (14) | 002 (3 vai trò), 006, 010, 011, 012, 026, 027 (ghi dữ liệu), 007, 008, 009, 022, 023 (cần dữ liệu mẫu/đối chiếu màn khác), 021 (nhiều vai trò, chờ Q&A #29/#30), 025 (giả lập lỗi mạng/API) |
| Chờ trả lời 대기 (2) | 005 (tuần áp dụng cho khu vực nào — 기준 확인), 028 (tài khoản QA không có dữ liệu) |

## Kết quả chạy thử (시험 실행, từng ca)

- 통과 PASS (11): 001, 003, 004, 013, 014, 015, 016, 017, 018, 020, 024
- 차단 BLOCKED (1): 019 — `hien` không có lịch hôm nay (thiếu dữ liệu, không phải lỗi app)
- 실패 FAIL: 0

## Phần kém chắc chắn nhất (확실하지 않은 부분)

- Selector đã dò DOM thật cho danh sách (`section` có `h3` "내가 처리할 항목", dòng `a[class*="grid-cols-[112px"]`) và thẻ (`button[aria-pressed]`); khu vực team/tab loại chưa dò.
- 014: màn thật hiện `(D+n)` ở dòng task (vd `2026.10.19(D+41)`); Sheet hỏi PM còn áp dụng không → không kiểm, ghi 기준 확인.
- 018: click dòng task đổi URL thành `/dashboard?task=N` (vẫn route dashboard); cần người xem ảnh C018_01 để xác nhận là màn chi tiết đúng; ca báo cáo nộp/duyệt chưa kiểm.
- 004: chờ 61 giây để thấy "마지막 갱신" đổi phút; phần "giữ điều kiện" chỉ đo qua tổng kết quả.
- 015/016: chỉ kiểm theo dữ liệu hiện có của `hien` (trang 1 với 015).
- `evidence/gen/` và `_probe.py` (file dò DOM, có thể xoá) là file phụ; không dùng trong batch.
