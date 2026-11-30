# Batch TMS QA — 2026-11-28 18:53 (manual)

Chỉ đọc, tài khoản test trong `.env`. Giờ theo giờ máy.

| Job | Kết quả | PASS | FAIL | BLOCKED | SKIP | Phút | Thư mục kết quả |
|---|---|---|---|---|---|---|---|
| HSERP-1128 | DONE | 16 | 2 | 0 | 7 | 14.5 | `evidence\HSERP-1128\runs\2026-11-28_2053_auto` |

## HSERP-1128
- Ca FAIL: 011, 013
- So với lượt trước: xấu đi không có; tốt lên không có
- Log chi tiết: `job_HSERP-1128.log`

## Kế hoạch chạy (file KE_HOACH_CHAY.xlsx)

| Ticket | Bật | Trạng thái | Ca đã xong | Ghi chú |
|---|---|---|---|---|
| HSERP-1128 | Có | XONG | 18/18 |  |
| HSERP-1120 | Không | CHƯA CHẠY |  | tắt (Bật = Không) |
| HSERP-1132 | Không | CHƯA CHẠY |  | tắt (Bật = Không) |
| HSERP-1133 | Không | CHƯA CHẠY |  | tắt (Bật = Không) |
| HSERP-1137 | Không | CHƯA CHẠY |  | tắt (Bật = Không) |

## Token

🔢 Token — batch này dùng AI: 0 (chạy Playwright, không gọi AI).
Claude Code (mọi dự án): hôm nay đã dùng 2,3M · tháng này 6,9M (đọc lại cache: 380,4M, không tính).
Còn lại: chưa tính được — máy không lưu hạn mức gói; đặt `tokens.monthly_budget` trong `batch/config.json` (hạn mức thật xem bằng `/usage` trong Claude Code).

## Dọn dẹp video/trace cũ
- Quy tắc: video/trace cũ hơn 14 ngày. Lượt này đã xoá 0 file, 0.0 MB.
- Được giữ nguyên (có .keep): evidence\HSERP-1128\runs\2026-11-28_1818_auto
