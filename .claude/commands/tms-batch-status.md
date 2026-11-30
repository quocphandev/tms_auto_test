---
description: TMS QA — xem nhanh tình trạng batch (lượt gần nhất, kế hoạch, câu hỏi Slack đang chờ, lời đề nghị Drive, lịch)
argument-hint: (không cần tham số)
allowed-tools: Read, Glob, Grep, Bash(python -X utf8 batch/run_batch.py --plan-status), Bash(python -X utf8 batch/tokens.py), Bash(powershell -NoProfile -Command Get-ScheduledTask*)
---

# TMS Batch Status

Tóm tắt tình trạng batch cho người dùng, **chỉ đọc**. Không chạy test, không gửi Slack, không sửa file kế hoạch.
Không đọc `.env` (có token/mật khẩu). Quy tắc chung: xem `CLAUDE.md`.

## Các bước

1. **Lượt batch gần nhất:** đọc `batch/runs/LATEST.md`. Nêu giờ chạy, job nào, PASS / FAIL / BLOCKED / SKIP, ca **mới xấu đi** và ca **đã tốt lên** so với lượt trước.
2. **Kế hoạch:** chạy `python -X utf8 batch/run_batch.py --plan-status` (đọc `batch/KE_HOACH_CHAY.txt`, mỗi dòng một tên tab; dòng `#` là đã tắt). Nêu màn nào theo thứ tự nào, trạng thái (`CHƯA CHẠY` / `ĐANG CHẠY` / `CHẠY DỞ` / `XONG` / `LỖI` / `THIẾU SCRIPT`), số ca đã xong, màn nào có `!` (sẽ chạy lại). Trạng thái lấy từ `batch/plan_state.json`; chú thích `# [batch] …` cuối mỗi dòng của file kế hoạch cho cùng thông tin.
3. **Câu hỏi theo từng ca đang chờ trả lời:** đọc `batch/conflicts_state.json` (nếu có), liệt kê các mục `status = "pending"`: mã `C-xxx`, ticket, ca, vấn đề. Mục `status = "answered"` là đã có trả lời, chờ batch áp ở lần chạy sau.
4. **Lời đề nghị đưa lên Drive/Sheet đang chờ `y`/`n`:** đọc `batch/publish_state.json` (nếu có), liệt kê mục `pending` (ticket, tab) và mục `yes` chưa xử lý.
5. **Lịch Task Scheduler:** `Get-ScheduledTask -TaskName 'TMS_QA_Batch_*'` + `Get-ScheduledTaskInfo` (LastRunTime, LastTaskResult, NextRunTime). Cảnh báo nếu đường dẫn trong tác vụ không trỏ tới `batch\run_batch.py` hiện tại, hoặc `LastTaskResult` khác 0.
6. **Token Claude đã dùng** (tùy chọn, nếu người dùng hỏi): `python -X utf8 batch/tokens.py`.
7. **Kết luận 3-5 dòng:** việc cần người dùng làm ngay (trả lời câu hỏi nào, `y`/`n` cho màn nào, ca FAIL mới cần xem), việc bình thường, và gợi ý lệnh tiếp theo (`/tms-triage HSERP-xxxx TC_xxx` cho ca FAIL mới).

## Lưu ý

- Số liệu lấy từ file, ghi rõ giờ của file để người dùng biết độ cũ.
- Thiếu file nào thì nói "chưa có" thay vì đoán.
- Song ngữ: tiếng Hàn trước, giải nghĩa tiếng Việt trong ngoặc ở lần dùng đầu (nhãn `통과` / `실패` / `차단` / `기준 확인`).
