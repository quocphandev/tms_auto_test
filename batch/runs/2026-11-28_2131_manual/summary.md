# Batch TMS QA — 2026-11-28 21:31 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1128 | DONE | 15 | 2 | 1 | 7 | 14.2 | `screens\HSERP-1128\evidence\runs\2026-11-28_2331_auto` |

## HSERP-1128
- Ca FAIL: TC_FUP_011, TC_FUP_013
- Ca BLOCKED: TC_FUP_025
- So với lượt trước: xấu đi ['025']; tốt lên không có
- Log chi tiết: `job_HSERP-1128.log`

## Token AI theo màn

- HSERP-1128: 62K

Batch chạy Playwright, không gọi AI nên token AI là 0 (số đo từ kết quả của script, không phải ước lượng).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): screens\HSERP-1128\evidence\runs\2026-11-28_1818_auto
