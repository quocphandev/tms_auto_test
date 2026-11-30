---
description: TMS QA — liệt kê dữ liệu [QA-AI] đã tạo trên web test (kể cả task lặp sinh tự động) và, sau khi người dùng đồng ý, dọn đúng các mục đó
argument-hint: [HSERP-xxxx] [tài khoản]
---

# TMS Cleanup

Dọn dữ liệu test do QA tạo. Chỉ động vào mục có tiền tố **`[QA-AI]`**; không sửa/xóa dữ liệu của người khác. Quy tắc chung: `CLAUDE.md`. Không đọc/in `.env`.
**Hỏi trước khi xóa.** Không xóa hàng loạt chỉ vì tiền tố khớp: phải liệt kê, được duyệt rồi mới xóa.

## Các bước

1. **Tìm những gì đã tạo:**
   - Trong bằng chứng: tìm `[QA-AI]`, các ID đã tạo trong `screens/*/evidence/**/data/*.json`, ghi chú trong báo cáo, và log các lần chạy có `--allow-create` (1120, 1132, 1133 hỗ trợ).
   - Trên web test: đăng nhập tài khoản đã dùng (mặc định `hien`, đổi bằng đối số) và liệt kê mục có tiền tố `[QA-AI]` qua API/UI của màn (vd `/api/tasks/my` cho 내 업무, màn 회의록 cho biên bản). **Chỉ đọc ở bước này.**
2. **Tính cả mục phát sinh gián tiếp:** task lặp sinh tự động (tần suất `매일` / `반복`), bản ghi thừa (vd ca bấm Lưu với tên trống của 1133 có thể để lại bản ghi), mục đã chuyển trạng thái.
3. **Trình bày bảng:** ID · tên · màn · người phụ trách (cảnh báo nếu gán người khác vì xóa/sửa có thể gây thông báo) · ngày tạo · nguồn (ca/lần chạy nào). Mục **không** có tiền tố `[QA-AI]` hoặc không chắc là do QA tạo thì ghi riêng "không đụng tới".
4. **Hỏi người dùng** mục nào xóa. Chưa trả lời thì dừng ở đây.
5. **Xóa đúng các mục được duyệt**, từng mục một (hoặc từng nhóm nhỏ), **xác minh bằng API** sau mỗi lần xóa (không chỉ tin màn hình). Một thao tác fail 3 lần liên tiếp thì dừng và hỏi. Nhớ đặt lại tần suất `매일` về `한 번` cho task lặp nếu cần giữ lại để xóa.
6. **Báo cáo:** đã xóa N mục (liệt kê ID), còn lại M mục (vì sao), việc cần người dùng làm tay. Ghi vào `report/` của lần chạy liên quan nếu người dùng muốn lưu.

## Lưu ý

- Batch chạy chỉ đọc nên thường không tạo dữ liệu; lệnh này chủ yếu dùng sau khi chạy tay có `--allow-create` hoặc `/tms-qa-test` có tạo dữ liệu.
- Song ngữ: tiếng Hàn trước, giải nghĩa tiếng Việt trong ngoặc ở lần dùng đầu.
