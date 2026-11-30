# HSERP-1685 — Requirement mới (tổng hợp từ comment)

- **Ticket:** https://specom-inc-vn.atlassian.net/browse/HSERP-1685
- **Tiêu đề:** [TMS] 내 업무 메뉴 화면 IWS-TMS-003 : 본문 외 항목은 변경 즉시 저장, 본문은 저장 버튼으로 저장하도록 수정
- **Loại / Ưu tiên:** Bug / Highest
- **Trạng thái lúc tổng hợp:** CYCLE 1
- **Ngày tổng hợp:** 2026-11-26
- **Nguồn:** description + 19 comment (trả lời chốt của Seah ngày 18/11, 20/11, 23/11)
- **Liên quan:** HSERP-1773 (bỏ nút `닫기` / `저장` ở cuối panel)
- **Môi trường test:** https://d36zje9iki0bfb.cloudfront.net/my-task

> Các comment đã **ghi đè** một số điểm trong description gốc. Tài liệu này ghi lại kết luận cuối cùng.
>
> ⚠️ **Điểm kém chắc chắn nhất (Assumption):** ở §2, Seah ngày 23/11 nói thông báo `업무 제목을 입력해 주세요.` chỉ hiện khi "cố đăng ký mà chưa có tiêu đề". Nhưng panel không còn nút Đăng ký/Lưu, nên chưa rõ thao tác nào được tính là "cố đăng ký". Nên hỏi lại PM trước khi viết test case cho điểm này.

---

## 1. Cách lưu chung
- Mỗi trường được lưu ngay khi xác nhận giá trị. Áp dụng cho: người phụ trách, ngày bắt đầu, hạn chót, trạng thái, phạm vi công khai, tần suất, loại công việc, file đính kèm. Bỏ chọn hoặc xóa cũng được lưu ngay.
- Tiêu đề được lưu khi kết thúc chỉnh sửa (blur).
- **Bỏ nút `저장` (Lưu) và `닫기` (Đóng) ở cuối panel** (HSERP-1773).
- **Nội dung (본문) vẫn giữ nút Lưu riêng.** Nút này chỉ lưu nội dung, không lưu kèm các trường khác.
- Đóng panel bằng 3 cách: nút **X**, **click ra ngoài**, **Esc**.
- Khi đóng, các trường đã xác nhận vẫn còn. **Không có lựa chọn hủy toàn bộ thay đổi khi đóng.** Chỉ mất phần nội dung đang sửa mà chưa bấm Lưu, và file đang upload dở.
- Không thêm hộp thoại xác nhận bỏ thay đổi vào luồng đóng mặc định.

## 2. Tạo task mới
> Thay cho ý "giữ bản nháp" trong description gốc.

- **Task chính thức chỉ được tạo khi nhập tiêu đề rồi rời ô tiêu đề (blur).** Chỉ tạo 1 task. Tiêu đề rỗng hoặc chỉ có khoảng trắng thì không tạo.
- Sau khi task đã được tạo: ngày, người phụ trách, nội dung… đều tự lưu vào **chính task đó**. Mỗi lần đổi trường không được tạo task mới. Sửa task có sẵn cũng làm như vậy.
- **Không làm lưu nháp ở FE.**
- **Trước khi nhập tiêu đề:** vẫn đóng được bằng X, click ngoài hoặc Esc, và bỏ hết dữ liệu đã nhập lẫn file đính kèm.
  - Thông báo `업무 제목을 입력해 주세요.` ("Vui lòng nhập tiêu đề công việc") chỉ hiện khi người dùng **cố đăng ký** mà chưa có tiêu đề.
- **Sau khi tiêu đề đã tạo task:** muốn hủy thì người dùng phải tự xóa task đó.
- ⚠️ **Bug Seah báo ngày 23/11:** ô tiêu đề được focus sẵn nên click ra ngoài panel không đóng được. Tuan Dung đã nhận sửa.

## 3. File đính kèm
- Upload xong thì **lưu ngay**, gắn vào task. Không phụ thuộc vào nút Lưu nội dung.
- **Xóa file cũng lưu ngay.** Nếu xóa thất bại thì không được hiển thị là đã xóa.
  - Lỗi hiện tại (task ID 1705): xóa file, không bấm Lưu, tải lại trang thì file xuất hiện lại.
- **File đang upload dở khi đóng panel thì không được giữ lại**, người dùng phải đính kèm lại. Description gốc yêu cầu khôi phục tiến trình upload, yêu cầu này đã bị bỏ.
- Upload thất bại thì không hiển thị thành công, phải có trạng thái lỗi và cho thử lại.
- Đóng panel hoặc click ra ngoài **không** được coi là xóa file. Chỉ thao tác xóa rõ ràng mới gỡ file.

## 4. Tần suất lặp lại (빈도)
### 4.1 FE
- **Không thêm nút Áp dụng riêng.** Khi đang chỉnh thứ trong tuần, đơn vị, khoảng lặp, ngày bắt đầu/kết thúc thì chỉ cập nhật trên giao diện, chưa gọi API.
- **Chỉ lưu 1 lần khi rời vùng tần suất** (click ra ngoài hoặc Tab sang chỗ khác), và chỉ khi giá trị thật sự thay đổi. Validate trước khi lưu.
- Popup chọn ngày và dropdown đơn vị được tính là **bên trong** vùng tần suất. Đang thao tác ở đó thì không lưu.
- Đóng panel bằng click ngoài, X hoặc Esc thì phải **lưu xong rồi mới đóng**. Nếu validate hoặc lưu lỗi: giữ dữ liệu, **không đóng panel**, hiện thông báo lỗi.
- **Các trường bắt buộc:**
  - Ngày bắt đầu, ngày kết thúc, đơn vị, khoảng lặp.
  - Nếu đơn vị là tuần: chọn ít nhất 1 thứ.
  - Khoảng lặp là số nguyên ≥ 1.
  - Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.

### 4.2 BE
- Không tạo dồn task lặp mới sau mỗi request. **So sánh với quy tắc cũ và các task đã tạo, chỉ áp dụng phần thay đổi.**
- Lưu lại cùng một quy tắc hoặc gửi lại request thì **không được tạo trùng**.
  - Lỗi hiện tại: chọn hàng tuần, từ thứ 2 đến thứ 7, giai đoạn 26.11.16–26.11.29. Kỳ vọng 12 task, thực tế tạo 37 task (25 bị trùng).
- Không tự ý xóa task đã sửa, đang làm hoặc đã hoàn thành.

### 4.3 Khi đổi quy tắc lặp
| # | Câu hỏi | Quyết định |
|---|---|---|
| 1 | Task ở những ngày không còn thuộc quy tắc mới | **B — Giữ nguyên tất cả**, không xóa. Người dùng tự xóa lần nào không cần. |
| 2 | Phạm vi áp dụng | Quy tắc mới chỉ áp dụng cho **các lần chưa tạo, tính từ ngày của task đang sửa trở đi**. Các lần đã tạo, kể cả trước và tại ngày đó, đều giữ nguyên. Ví dụ: đổi ở lần 11/23 thì không động vào lần 11/16 và 11/23. |
| 3 | Nội dung của lần lặp trùng với quy tắc mới mà đã tồn tại | **A — Giữ nguyên** tiêu đề, mô tả, người phụ trách cũ. |

## 5. Phím Esc
Giữ hành vi hiện tại:
- Khi đang sửa nội dung hoặc comment, hoặc đang mở popup chọn người phụ trách, @mention, preview biên bản họp, overlay subtask: **Esc lần 1** chỉ đóng lớp đó, **Esc lần 2** mới đóng panel.
- Khi đang ở ô nhập thường (tiêu đề, ngày…): **Esc 1 lần** là đóng panel.

## 6. Vẫn giữ từ description gốc
- Hiển thị trạng thái **đang lưu / đã lưu / lỗi**.
- Khi lỗi: giữ dữ liệu và cho thử lại.
- Thay đổi liên tục thì **giá trị cuối cùng** phải được giữ.
- Lưu trường khác không được tự lưu hoặc xóa phần nội dung chưa lưu.

---

## 7. Checklist kiểm thử (gợi ý cho QA)
- [ ] Gán, đổi, bỏ người phụ trách, rồi đóng và mở lại: giá trị được giữ, không cần bấm Lưu.
- [ ] Đổi ngày, trạng thái, phạm vi công khai, loại công việc, rồi đóng hoặc F5: giá trị được giữ.
- [ ] Đang sửa nội dung mà đổi trường khác: trường đó lưu ngay, nội dung chưa lưu không bị lưu hoặc xóa theo.
- [ ] Bấm Lưu nội dung, rồi tải lại: nội dung được giữ.
- [ ] Không còn nút `저장` và `닫기` ở cuối panel.
- [ ] Tạo mới, chưa nhập tiêu đề, rồi đóng bằng X, click ngoài hoặc Esc: panel đóng, dữ liệu bị bỏ, không có task nào được tạo.
- [ ] Tạo mới, nhập tiêu đề rồi blur: tạo đúng 1 task. Sau đó đổi nhiều trường: không có task trùng.
- [ ] Tiêu đề chỉ có khoảng trắng: không tạo task.
- [ ] Ô tiêu đề đang được focus tự động: click ra ngoài vẫn đóng được panel (bug 23/11).
- [ ] Upload file xong rồi đóng, click ngoài hoặc mở lại: file vẫn còn.
- [ ] Đóng panel khi file đang upload: file đó không được lưu.
- [ ] Upload lỗi: hiện trạng thái lỗi và cho thử lại.
- [ ] Xóa file rồi F5, không bấm Lưu: file vẫn bị xóa.
- [ ] Tần suất: bấm chọn thứ, đổi đơn vị hoặc khoảng lặp: không gọi API, chỉ lưu 1 lần khi rời vùng.
- [ ] Tần suất: chọn hàng tuần từ thứ 2 đến thứ 7, 26.11.16–26.11.29: tạo đúng 12 task.
- [ ] Tần suất: lưu lại cùng quy tắc hoặc gửi lại request: không tạo trùng.
- [ ] Tần suất: thiếu trường bắt buộc, khoảng lặp < 1, hoặc ngày kết thúc trước ngày bắt đầu, rồi đóng panel: báo lỗi, panel không đóng, dữ liệu được giữ.
- [ ] Đổi quy tắc ở một lần lặp giữa chừng: các lần đã tạo giữ nguyên, chỉ các lần chưa tạo sau ngày đó theo quy tắc mới.
- [ ] Esc khi đang mở popup hoặc sửa nội dung: lần 1 đóng lớp, lần 2 đóng panel. Esc ở ô tiêu đề hoặc ngày: đóng panel ngay.
- [ ] Thay đổi liên tục thì giữ giá trị cuối. Hiển thị đúng trạng thái đang lưu, đã lưu, lỗi.
