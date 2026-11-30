# Batch TMS QA — 2026-11-29 12:05 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1133 | DONE | 7 | 1 | 4 | 31 | 1.6 | `screens\HSERP-1133\evidence\auto_20261129_1405` |

## HSERP-1133
- Ca FAIL: 019
- Ca BLOCKED: 002, 003, 013, 018
- So với lượt trước: xấu đi không có; tốt lên không có
- Log chi tiết: `job_HSERP-1133.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1133 | Có | XONG | 43/? |  |
| HSERP-1132 | Có | XONG | 61/? | không nằm trong --only |
| HSERP-1137 | Có | XONG | 35/? | không nằm trong --only |
| HSERP-1119 | Có | CHƯA CHẠY |  | không nằm trong --only |
| HSERP-1142 | Có | CHỜ SINH SCRIPT |  | không nằm trong --only |

## Token AI theo màn

- HSERP-1133: 74K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
