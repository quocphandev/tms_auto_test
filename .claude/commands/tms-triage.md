---
description: TMS QA — điều tra một ca FAIL/BLOCKED (chạy lại, so với lượt trước, xác minh bằng API/DOM) và soạn NHÁP comment/bug Jira
argument-hint: <HSERP-xxxx> <TC_ID hoặc mã ngắn> [tài khoản]
---

# TMS Triage

Điều tra **một ca** vừa FAIL / BLOCKED / "mới xấu đi" (thường từ `batch/runs/LATEST.md` hoặc tin Slack) để kết luận: **lỗi sản phẩm**, **lỗi script/selector**, **thiếu dữ liệu**, hay **chưa rõ tiêu chí (`기준 확인`)**. Quy tắc chung: `CLAUDE.md`.
Chỉ đọc. Không dùng `--allow-create`. Không đọc/in `.env`. **Không đăng gì lên Jira/Slack/Sheet:** chỉ soạn nháp trong chat và chờ người dùng duyệt. Không đổi trạng thái Jira.

## Các bước

1. **Xác định ca.** `TC_FUP_011` hoặc mã ngắn `011`. Tìm trong `screens/<ticket>/evidence/runs/*_auto/data/results.json` (lượt mới nhất) và so với 1-2 lượt trước để biết: ca này **mới** xấu đi hay đã FAIL từ lâu, và ghi chú `note` của script.
2. **Đọc nguồn tiêu chí** theo thứ tự ưu tiên: comment Jira đã chốt của PM > cột `Expected Result` / `판정 근거` trong Sheet (`screens/<ticket>/evidence/testcases.json` hoặc đọc lại tab) > mô tả Jira > Figma. Ghi nguồn khi kết luận.
3. **Xem bằng chứng:** ảnh của ca (`screenshots/C<mã>_*.png`) ở lượt này và lượt trước (so sánh), video tại mốc `video_start_s` của ca trong `results.json` nếu cần.
4. **Chạy lại đúng ca** (chỉ đọc): `cd screens/<ticket> && python -X utf8 test_hserp<số>.py --cases <mã> [--account TRANG]`. Lần chạy thử chuyển vào `evidence/_superseded/` nếu không phải lần chính thức. Chạy lại tối đa **3 lần** liên tiếp cho cùng một kiểm tra; fail cả 3 thì dừng và hỏi.
5. **Xác minh độc lập:** kiểm bằng API/DOM của chính trang (vd `/api/...`), không chỉ tin ảnh. Cần vai trò khác thì dùng tài khoản khác trong `.env` (mẫu: `screens/HSERP-1128/test_hserp1128_roles.py` trên nhánh `main`).
6. **Phân loại kết luận:**
   - **Lỗi sản phẩm (`실패`)**: sai so với đặc tả đã chốt, tái hiện được.
   - **Lỗi script/selector (`차단`)**: màn đúng nhưng script không tìm thấy; đề xuất sửa selector, không báo là bug.
   - **Thiếu dữ liệu (`차단`)**: nêu cần dữ liệu gì để chạy.
   - **Chưa rõ tiêu chí (`기준 확인`)**: soạn câu hỏi cho PM, không tự kết luận.
   - **Cải tiến** (hợp lý hơn nhưng chưa được chốt) khác với **Bug**.
   Một kết luận FAIL sai là "false QA verdict": trước khi báo FAIL phải tái hiện bằng tay hoặc bằng API ít nhất một lần.
7. **Soạn NHÁP trong chat** (không đăng):
   - Nếu là bug: tiêu đề · Environment (web Test, tài khoản/vai trò, ngày giờ) · Severity đề xuất · bước tái hiện · mong đợi (kèm nguồn) · thực tế · bằng chứng (đường dẫn ảnh/video, mốc giây) · ghi chú không chắc chắn.
   - Nếu `기준 확인`: câu hỏi cho PM (ngắn, đã có bối cảnh).
   - Nếu lỗi script: mô tả sửa selector đề xuất (chưa sửa nếu người dùng chưa đồng ý).
8. **Dừng cho người dùng duyệt.** Chỉ sau khi duyệt mới đăng comment Jira. Cập nhật Sheet (nếu cần) cũng phải hỏi trước.

## Lưu ý

- Nếu ca BLOCKED có câu hỏi Slack đang chờ (`batch/conflicts_state.json`), nhắc người dùng trả lời `b` / `d` / thông tin thay vì chạy lại nhiều lần.
- Song ngữ: tiếng Hàn trước, giải nghĩa tiếng Việt trong ngoặc ở lần dùng đầu. Không ghi mật khẩu/token vào chat, file hay báo cáo.
