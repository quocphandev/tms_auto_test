# Batch TMS QA — 2026-11-29 12:30 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1140 | Có | CHỜ DUYỆT SCRIPT |  | 0 ca tự động (chạy thử PASS 0 · FAIL 0 · BLOCKED 0), 6 ca làm tay, 5 ca chờ trả lời |
| HSERP-1142 | Có | CHỜ SINH SCRIPT |  | đã đủ 1 màn sinh script trong lượt này — lượt sau làm |

## Token AI theo màn


Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
