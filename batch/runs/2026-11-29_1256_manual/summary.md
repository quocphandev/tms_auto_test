# Batch TMS QA — 2026-11-29 12:56 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1140 | DONE | 1 | 0 | 4 | 6 | 1.6 | `screens\HSERP-1140\evidence\runs\2026-11-29_1456_auto` |

## HSERP-1140
- Ca BLOCKED: 002, 003, 008, 009
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1140.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1140 | Có | XONG | 5/5 |  |

## Token AI theo màn

- HSERP-1140: 38K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
