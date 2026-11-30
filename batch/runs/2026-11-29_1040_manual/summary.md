# Batch TMS QA — 2026-11-29 10:40 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1133 | DONE | 7 | 1 | 4 | 31 | 1.6 | `screens\HSERP-1133\evidence` |
| HSERP-1132 | DONE | 3 | 1 | 4 | 53 | 1.2 | `screens\HSERP-1132\evidence` |
| HSERP-1137 | DONE | 13 | 0 | 1 | 21 | 12.3 | `screens\HSERP-1137\evidence` |

## HSERP-1133
- Ca FAIL: 019
- Ca BLOCKED: 002, 003, 013, 018
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1133.log`

## HSERP-1132
- Ca FAIL: 007
- Ca BLOCKED: 003, 006, 011, 052
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1132.log`

## HSERP-1137
- Ca BLOCKED: 014
- So với lượt trước: chưa có lượt trước để so.
- Log chi tiết: `job_HSERP-1137.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1133 | Có | XONG | 43/? |  |
| HSERP-1132 | Có | XONG | 61/? |  |
| HSERP-1137 | Có | XONG | 35/? |  |
| HSERP-1119 | Có | CHỜ DUYỆT SCRIPT |  | 12 ca tự động (chạy thử PASS 11 · FAIL 0 · BLOCKED 1), 14 ca làm tay, 2 ca chờ trả lời |
| HSERP-1142 | Có | CHỜ SINH SCRIPT |  | đã đủ 1 màn sinh script trong lượt này — lượt sau làm |

## Token AI theo màn

- HSERP-1133: 34K
- HSERP-1132: 57K
- HSERP-1137: 53K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
