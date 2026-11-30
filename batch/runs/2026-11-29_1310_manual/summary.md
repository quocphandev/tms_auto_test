# Batch TMS QA — 2026-11-29 13:10 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1140 | DONE | 5 | 0 | 0 | 6 | 1.3 | `screens\HSERP-1140\evidence\runs\2026-11-29_1510_auto` |

## HSERP-1140
- So với lượt trước: xấu đi không có; tốt lên ['002', '003', '008', '009']
- Log chi tiết: `job_HSERP-1140.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1140 | Có | XONG | 5/5 |  |

## Token AI theo màn

- HSERP-1140: 41K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
