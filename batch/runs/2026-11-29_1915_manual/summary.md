# Batch TMS QA — 2026-11-29 19:15 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1132 | DONE | 3 | 1 | 4 | 53 | 1.3 | `screens\HSERP-1132\evidence\auto_20261129_2115` |
| HSERP-1133 | DONE | 7 | 1 | 4 | 31 | 1.5 | `screens\HSERP-1133\evidence\auto_20261129_2118` |

## HSERP-1132
- Ca FAIL: 007
- Ca BLOCKED: 003, 006, 011, 052
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1132.log`

## HSERP-1133
- Ca FAIL: 019
- Ca BLOCKED: 002, 003, 013, 018
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1133.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1140 | Có | XONG | 5/5 | đã xong — bỏ qua |
| HSERP-1132 | Có | XONG | 61/? |  |
| HSERP-1133 | Có | XONG | 43/? |  |

## Token AI theo màn

- HSERP-1132: 89K
- HSERP-1133: 60K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
