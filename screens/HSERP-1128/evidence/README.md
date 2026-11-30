# HSERP-1128 회의 후속 조치 (Việc sau cuộc họp) — bằng chứng test

Mỗi lần chạy là 1 thư mục trong `runs/`, đặt tên `YYYY-MM-DD_HHMM_<loại>`; sắp theo tên là ra đúng thứ tự thời gian.

| Loại | Script | Làm gì |
|---|---|---|
| `auto` | `screens/HSERP-1128/test_hserp1128.py` (tự đăng nhập bằng `.env`) | Chạy các ca tự động trên UI (chỉ đọc), có quay video |
| `roles` | `screens/HSERP-1128/test_hserp1128_roles.py` | Quan sát phạm vi xem theo vai trò (hien/qatest02/trang/hoangnhat), chỉ đọc |

## Bên trong một lần chạy `auto`
| Thư mục | Nội dung |
|---|---|
| `screenshots/` | Ảnh từng bước, tên `C<số ca>_<bước>_<mô tả>.png` |
| `video/full_run.webm` | Video cả lượt chạy; mốc từng ca nằm trong `data/results.json` (`video_start_s`, `video_end_s`) |
| `data/results.json` | Kết quả từng ca (status, số liệu thô) |
| `trace/trace.zip` | Trace Playwright: `npx playwright show-trace trace/trace.zip` |
| `report/report_draft.html` | Báo cáo nháp, sinh bằng `python screens/HSERP-1128/make_report.py` |

`roles` chỉ có `screenshots/` và `data/roles.json`.

## Các lần chạy
| Lần chạy | Mục đích | Kết quả |
|---|---|---|
| `runs/2026-11-28_1818_auto` | Round 3 — lần chạy chính thức, có video | 16 PASS (script) · 2 FAIL (011, 013) · 7 SKIP |
| `runs/2026-11-28_1753_roles` | Quan sát theo vai trò cho ca 019/021/022/023 | xem `data/roles.json` |

`_superseded/` giữ 9 lần chạy hỏng hoặc thử nghiệm trong ngày 28/11 (sửa selector, chưa quay video). Chỉ để dò lại; có thể xoá khi không cần.

## Kết luận cuối của Round 3 (sau khi đọc ảnh/video và đối chiếu Sheet)
15 đạt · 2 lỗi (011, 013) · 4 cần xác nhận tiêu chí (001, 021, 022, 025) · 4 bị chặn (017, 018, 019 bước 1, 020). Chi tiết trong `report/report_draft.html`.
