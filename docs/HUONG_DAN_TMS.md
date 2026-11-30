# Hướng dẫn test TMS/IWS — từ tạo test case đến ra kết quả

> Phạm vi: **phía TMS/IWS** (web `https://d36zje9iki0bfb.cloudfront.net`), không phải ERP Hansung (`erpt.hsep.com`).
> Nguồn: `.claude/commands/tms-qa-test.md`, docstring của `screens/HSERP-*/test_hserp*.py`, `CLAUDE.md`.
> Cập nhật 2026-11-28 theo cấu trúc thư mục mới (xem `docs/CAU_TRUC_THU_MUC.md`). Không ghi mật khẩu/token vào file này.

---

## 0. Tổng quan một dòng

```
Ticket Jira ─► đọc Jira + Figma + test case (Google Sheet)
            ─► tạo / rà test case
            ─► chọn cách chạy:  (A) tay + AI trong Browser pane  /tms-qa-test
                                (B) script Playwright  screens/HSERP-NNNN/test_hserpNNNN.py
            ─► bằng chứng (ảnh, results.json, trace)
            ─► báo cáo HTML (Artifact) ─► (hỏi trước) ghi lại Sheet ─► (nháp) Jira
            ─► dọn dữ liệu [QA-AI]
```

**Khác với phía Hansung:** không có `auth_state.json` dùng lại được. Token nằm trong `sessionStorage` (`tmsiws.at`, ~30 phút, chỉ sống trong đúng tab), nên **mỗi lần chạy đăng nhập lại**. Script **tự đăng nhập bằng tài khoản test trong `.env`** (người dùng đã cho phép ngày 2026-11-28; mặc định `hien`, đổi bằng `--account`, tự đăng nhập tay bằng `--manual-login`).

### Hằng số

| Mục | Giá trị |
|---|---|
| Web TMS (Test) | `https://d36zje9iki0bfb.cloudfront.net` (tab "HSEP TMS IWS (Test)") |
| Jira | `https://specom-inc-vn.atlassian.net/browse/HSERP-{số}`; Epic **HSERP-1117** "TMS/IWS 개발" |
| Figma | file `Nfd643D1fYFrzFAVy9uU6t` (TMS-IWS) — `https://www.figma.com/design/Nfd643D1fYFrzFAVy9uU6t/TMS-IWS` |
| Google Sheet test case (mặc định của `/tms-qa-test` và batch) | ID `18nQRCi0QJ5lbn4iOPlX7VbYUbhkdWKI_64dWTpxqjLc` (file `TMS_TESTCASE_HOANG HIEN`) |
| Sheet dùng trong script 1137 | `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1137 (020)` |
| Tiền tố dữ liệu test | `[QA-AI]` — mọi dữ liệu tạo ra phải có tiền tố này |
| Bằng chứng | `screens/HSERP-{n}/evidence/` (1128: `evidence/runs/<ngày_giờ>_<loại>/`) |

Các script hiện có:

| Script | Ticket | Màn hình | Ghi dữ liệu? |
|---|---|---|---|
| `test_hserp1120.py` | HSERP-1120 | IWS-TMS-003, 내 업무 | chỉ với `--allow-create` |
| `test_hserp1128.py` | HSERP-1128 | IWS-TMS-011, 회의 후속 조치 | không |
| `test_hserp1132.py` | HSERP-1132 | IWS-TMS-015, 임원회의 보고 | chỉ với `--allow-create` |
| `test_hserp1133.py` | HSERP-1133 | IWS-TMS-016, 회의록 관리 | chỉ với `--allow-create` |
| `test_hserp1137.py` | HSERP-1137 | IWS-TMS-020, 주요 일정 | không |

---

## 1. Chuẩn bị (một lần)

1. **Công cụ:** Python + `playwright` + Chromium. Kiểm tra: `python -c "import playwright; print('ok')"`.
2. **Tài khoản test trong `.env`** (tạo từ `.env.example`; khoá `<TÊN>_TEST_ID` / `<TÊN>_TEST_PW`: hien, trang, hoangnhat, phong, phong2, qatest02). Script đọc `.env` lúc chạy và điền form đăng nhập (`common/tms_auth.py`). Vai trò từng tài khoản: bảng "Tài khoản test" trong `.claude/commands/tms-qa-test.md`. Chỉ dùng tài khoản có trong `.env`; **không in/ghi mật khẩu** ra màn hình, log, báo cáo, Jira/Slack.
3. **Mạng:** mở được `https://d36zje9iki0bfb.cloudfront.net` trên trình duyệt thường.
4. **Connector (nếu dùng `/tms-qa-test`):** Jira (Atlassian), Google Sheets, Figma trong Claude Code đã được đăng nhập.

---

## 2. Thu thập nguồn cho một ticket mới

Thứ tự ưu tiên khi quyết định PASS/FAIL (theo `/tms-qa-test`):
**comment Jira đã chốt của PM > cột `판정 근거` trong Sheet > mô tả Jira > Figma.** Luôn ghi rõ nguồn khi kết luận.

| Cần lấy | Ở đâu | Lưu ý |
|---|---|---|
| Mô tả + **toàn bộ comment** | Jira ticket | Comment là nơi PM chốt quy tắc; đừng chỉ đọc mô tả |
| Màn hình thiết kế | Figma, URL dạng `?node-id=106-4705` → `106:4705` | Dùng làm đối chiếu, không phải nguồn chốt |
| Test case sẵn có | Google Sheet, tab theo ticket | Header là dòng chứa `Test case ID` (tab 1128: dòng 7; tab 1137: dòng 6); dò theo chữ, đừng cố định số dòng |

Cột của Sheet test case:
`No · Category · Test case ID · Test Scenario · Step · Expected Result · Role · Round 1 · Round 2 · Actual Result · Evidence · Note · Executed date · TYPE`

Chỉ chạy các dòng có `Test case ID` thuộc ticket đang test (vd `TC_FUP_…` cho 1128, `TC_SCH_…` cho 1137). `Round N` ghi PASS/FAIL của từng lượt; `Evidence` là link file Drive; `Executed date` dạng `2026.11.27`.

> Ví dụ: tab `HSERP- 1137 (020)` là màn **주요 일정**; tab `HSERP- 1137 (022)` là màn **알림 설정**, **không** thuộc script 1137.

---

## 3. Tạo / rà test case

Có hai trường hợp:

**3a. Sheet đã có test case cho ticket** (trường hợp thường gặp ở TMS) → bạn chỉ **rà lại**:
- Mỗi dòng có đủ: điều kiện, bước, kết quả mong đợi, vai trò/tài khoản cần.
- Đối chiếu với comment Jira mới nhất (quy tắc có thể đã đổi sau khi viết).
- Đánh dấu ca nào **không tự động được** (cần dữ liệu đặc biệt, nhiều tài khoản, xem bằng mắt như màu/tooltip, đổi giờ máy…). Ví dụ script 1137 liệt kê rõ danh sách này trong `MANUAL_CASES`.

**3b. Chưa có test case** → soạn bổ sung vào Sheet theo đúng các cột trên.
- Repo **chưa có lệnh riêng** để sinh test case TMS từ Jira/Figma (lệnh `/hserp-testcase-writer` là cho ERP Hansung, dựa trên TD, không phải cho TMS). Đây là phần bạn soạn, có thể nhờ Claude soạn nháp từ mô tả + comment Jira + ảnh Figma rồi **bạn duyệt**.
- Mỗi ca ghi nguồn tiêu chí vào cột `판정 근거`; chỗ không chắc ghi `기준 확인` (cần xác nhận) thay vì tự đoán.
- Hỏi PM những chỗ mơ hồ trước khi chốt (nháp câu hỏi, không tự đăng).

**Cổng chất lượng:** test case sai thì kết quả sai theo. Đừng sang bước 4 khi còn ca mơ hồ chưa gắn nhãn.

---

## 4. Chọn cách chạy

| | (A) `/tms-qa-test` — làm tay + AI | (B) Script `screens/HSERP-NNNN/test_hserpNNNN.py` |
|---|---|---|
| Chạy ở đâu | Browser pane của IDE | Chromium do Playwright mở |
| Đăng nhập | Tự động bằng `.env` (hoặc đăng nhập tay) | Tự động bằng `.env` (`--manual-login` để đăng nhập tay) |
| Điểm mạnh | Làm được ca cần thao tác khó (date picker, editor), có báo cáo HTML | Lặp lại được, chọn ca bằng `--cases`, có trace |
| Điểm yếu | Mỗi lần chạy lại từ đầu | Selector mới chỉ dựa nhãn tiếng Hàn, chưa đối chiếu DOM thật → ban đầu nhiều `BLOCKED` |
| Phù hợp | Ticket mới, ca phức tạp | Ca đã ổn định, chạy lại nhiều lần |

Cách làm thực tế: **ticket mới → (A) trước**; ca nào lặp đi lặp lại thì chuyển thành script (B).

---

## 5A. Chạy bằng `/tms-qa-test`

Cú pháp:
```
/tms-qa-test <HSERP-xxxx> [sheet_url] [tab] [figma_url] [account]
```
- `HSERP-xxxx` bắt buộc. `sheet_url`, `tab`, `figma_url` bỏ trống thì lệnh tự tìm theo ticket/Jira.
- `account` mặc định là tài khoản 시스템관리자; đổi nếu ca cần vai trò khác.

Các bước lệnh sẽ làm (bạn theo dõi và duyệt):
1. Đọc test case từ Sheet (lọc theo ticket) → đọc Jira (kể cả comment) → đọc Figma → đọc mẫu báo cáo.
2. Mở `/my-task` trong Browser pane, đăng nhập bằng tài khoản trong `.env` (hoặc chờ bạn đăng nhập tay); xác nhận bằng `GET /api/auth/login`.
3. **Hỏi bạn một lần** có được tạo dữ liệu không. Nếu được: chỉ tạo task tiền tố `[QA-AI]`, chỉ sửa/xóa đúng những task đó, tránh gán người khác làm phụ trách (gây thông báo).
4. Chạy từng ca, chụp ảnh từng bước, **xác minh bằng API** sau mỗi thay đổi (không chỉ tin màn hình).
5. Xuất báo cáo HTML (Artifact).

---

## 5B. Chạy bằng script

### 5B.1 Chạy script có sẵn

```powershell
cd screens\HSERP-1137
python test_hserp1137.py --cases 001      # lần đầu: chỉ 1 ca để dò selector
```
1. Chromium mở, vào `/my-task`.
2. Script **tự đăng nhập bằng `.env`** (`--account TRANG` để đổi). Nếu thiếu khoá trong `.env` hoặc điền form lỗi, nó chờ bạn đăng nhập tay (tối đa 300 giây; đổi bằng `--login-timeout 600`).
3. Script tự đi tới màn cần test, chạy ca, chụp ảnh.

Tham số chung của họ TMS:

| Cờ | Ý nghĩa |
|---|---|
| `--cases 001,006` | chỉ chạy các ca này (mặc định: tất cả ca tự động) |
| `--path /<route>` | vào thẳng route của màn nếu biết |
| `--login-timeout N` | số giây chờ bạn đăng nhập (mặc định 300) |
| `--account NAME` | tài khoản trong `.env` (mặc định HIEN) |
| `--manual-login` | tự đăng nhập tay thay vì dùng `.env` |
| `--headless` | không hiện cửa sổ trình duyệt (batch dùng chế độ này) |
| `--allow-create` | (1120, 1132, 1133) cho phép **tạo dữ liệu thật** tiền tố `[QA-AI]` |
| `--org-id N` | (1120, 1132) chọn nhóm/phòng ban |

> ⚠ **Đừng thêm `--allow-create` ở lần chạy đầu.** Chỉ dùng khi đã biết ca nào ghi dữ liệu và đã được đồng ý. Script 1133 còn có một ca (TC 016) bấm Lưu với tên trống để kiểm tra bị chặn, có thể để lại bản ghi thừa.

### 5B.2 Viết script mới cho ticket chưa có

Khung chuẩn là `test_hserp1128.py` / `test_hserp1137.py` (các script 1128, 1132, 1133, 1137 đều sao chép khung từ `test_hserp1120.py` — có chủ ý, ghi trong docstring):

1. Sao chép khung → `screens/HSERP-{số}/test_hserp{số}.py`.
2. Sửa docstring: ticket, màn hình, nguồn Sheet/tab/Figma, **PHẠM VI** (ca tự động chỉ đọc / có ghi / không tự động + lý do).
3. Đổi `MENU_GROUP`, `MENU_LABEL` và danh sách ca; ca không tự động đưa vào `MANUAL_CASES` kèm lý do (in ra `SKIP`).
4. Mỗi ca gọi `record(tc, tên, "PASS|FAIL|BLOCKED|SKIP", ...)`.
5. **Quy ước ba trạng thái:** lỗi selector hoặc thiếu dữ liệu → `BLOCKED` (không phải `FAIL`); chỉ `FAIL` khi màn hình thực sự khác mong đợi.
6. Ưu tiên kiểm bằng API của chính trang (như `/api/tasks/my`) song song với ảnh UI.
7. Mặc định **chỉ đọc**; ghi dữ liệu chỉ sau cờ `--allow-create`.
8. Chạy `--cases 001` để dò selector → sửa → chạy rộng dần.

> Điểm cần lưu ý: scripts 1128 và 1137 hiện là **bản nháp đầu**, selector mới chỉ dựa nhãn tiếng Hàn trong test case/Figma, chưa đối chiếu DOM thật (1128 tự động 13/25 ca, 1137 tự động 15/35 ca, đều chỉ đọc).

---

## 6. Đọc kết quả

Kết quả script nằm ở `screens/HSERP-NNNN/evidence/` — 1128: `runs/YYYY-MM-DD_HHMM_auto/{screenshots,video,data,trace,report}/`; 1120, 1132, 1133, 1137: `auto_YYYYMMDD_HHMM/` (cấu trúc cũ). Các file chính:

| File | Nội dung |
|---|---|
| `*.png` | ảnh từng bước |
| `results.json` | danh sách ca + trạng thái + chi tiết |
| `trace.zip` | xem lại thao tác: `python -m playwright show-trace trace.zip` |

| Trạng thái | Nghĩa | Việc cần làm |
|---|---|---|
| `PASS` | đạt | ghi bằng chứng |
| `FAIL` | màn hình khác mong đợi | xem ảnh/trace, xác minh lại bằng tay trước khi coi là lỗi thật |
| `BLOCKED` | không kết luận được (selector, thiếu dữ liệu) | sửa selector / chuẩn bị dữ liệu rồi chạy lại; **không** tính là lỗi |
| `SKIP` | chưa tự động (có lý do) | chạy tay bằng (A) hoặc kiểm bằng mắt |

Exit code của script TMS: **`1` nếu có `FAIL` hoặc `BLOCKED`**, ngược lại `0`.

**Trước khi báo FAIL:** kiểm tra lại bằng tay một lần (và bằng API nếu được). Một kết luận FAIL sai là một "false QA verdict" và có tiền lệ bị thu hồi trong repo này. Phân biệt **Bug** (sai so với đặc tả đã chốt) với **cải tiến** (thích hợp hơn nhưng chưa được chốt).

---

## 7. Báo cáo

Dạng báo cáo của `/tms-qa-test` (batch cũng tự viết báo cáo HTML trên máy cho từng màn, xem `docs/QUY_TRINH_BATCH.md`) (theo mẫu HSERP-1118): HTML song ngữ Hàn–Việt, đăng bằng Artifact, ảnh của lần chạy nằm trong `screens/HSERP-{n}/evidence/` (1128: `runs/<lần chạy>/screenshots/`).

Cấu trúc:
1. **Tiêu đề**: `HSERP-xxxx {màn hình} — Kết quả QA ngày DD/MM/YYYY` + phạm vi (môi trường, tài khoản, có/không tạo dữ liệu).
2. **Meta**: link Jira + trạng thái, Epic, link Figma, tài khoản + vai trò, người test.
3. **Tổng quan**: ca đã chạy · 통과 (đạt) · 실패 (lỗi) · 차단 (bị chặn) / 기준 확인 (cần xác nhận tiêu chí).
4. **Bảng tóm tắt**: Ca | Ưu tiên | Nội dung | Kết quả | Ghi chú.
5. **Chi tiết từng ca**: Bước làm · Kỳ vọng · Thực tế (số liệu, route, giá trị API) · Ghi chú (nguồn tiêu chí) · ảnh.
6. **Kiểm tra thêm**: lệch Figma, hành vi chưa rõ → `기준 확인`.
7. **Dữ liệu & bước tiếp**: ID dữ liệu đã tạo/sửa, việc chờ PM, câu hỏi cho PM.

Nhãn kết quả cố định: `통과 (đạt)`, `실패 (lỗi)`, `차단 (bị chặn)`, `기준 확인 (cần xác nhận tiêu chí)`.
Gợi ý: nêu một câu về **phần kém chắc chắn nhất** của báo cáo để người duyệt biết chỗ cần hỏi lại.

---

## 8. Sau khi có kết quả

| Việc | Cách làm | Ai duyệt |
|---|---|---|
| Ghi lại Sheet (`Round N`, `Actual Result`, `Evidence`, `Executed date`) | **Hỏi bạn trước**, rồi mới ghi. Với batch: sau mỗi màn bot hỏi `y`/`n` trong Slack; `y` thì tự đưa bằng chứng lên Drive và ghi các cột này (Round 3, không ghi đè ô đã có chữ) (xem `docs/QUY_TRINH_BATCH.md` mục 8.3) | Bạn |
| Comment/Bug Jira | **Soạn nháp** trong chat (định dạng có Environment, Severity, bước tái hiện, mong đợi/thực tế, bằng chứng), chờ bạn duyệt rồi mới đăng | Bạn |
| Chuyển trạng thái Jira | Không tự đổi; chỉ đề xuất | Bạn quyết định |
| Dọn dữ liệu | Liệt kê **tất cả** mục `[QA-AI]` đã tạo (kể cả task lặp sinh tự động) và hỏi có xóa không | Bạn |

---

## 9. Ví dụ đầy đủ: ticket mới — HSERP-1137 (주요 일정)

> Màn: 공통 > 주요 일정 (Lịch quan trọng), IWS-TMS-020. Chỉ đọc, không có chức năng thêm/sửa/xóa lịch.

1. **Nguồn:** Jira HSERP-1137 (mô tả trống nên đặc tả lấy từ test case + ghi chú Figma node `301:336`); Sheet `Copy of TMS_TESTCASE_HOANG HIEN`, tab `HSERP- 1137 (020)` (TC_SCH_001…035).
2. **Rà test case:** chia ra
   - Tự động, chỉ đọc (15 ca): 001, 004, 005, 006, 010, 012, 013, 014, 015, 016, 017, 025, 027, 029.
   - Không tự động (in `SKIP` + lý do): 002, 003, 007, 008, 009, 011, 018–024, 026, 028, 030–035 (cần dữ liệu, nhiều tài khoản, xem bằng mắt như màu/tooltip, hoặc đổi giờ máy).
   - Ca phụ thuộc dữ liệu sẵn có trong tháng hiện tại (010, 015, 017, 029): thiếu dữ liệu → `BLOCKED` kèm lý do.
3. **Chạy thử:**
   ```powershell
   cd screens\HSERP-1137
   python test_hserp1137.py --cases 001
   ```
   Đăng nhập tay khi cửa sổ hiện ra. Dự kiến lần đầu có `BLOCKED` do selector → gửi dòng lỗi để sửa selector theo DOM thật.
4. **Chạy rộng dần:** `--cases 001,006,012` → rồi chạy toàn bộ (`python test_hserp1137.py`).
5. **Kết quả:** `screens/HSERP-1137/evidence/auto_YYYYMMDD_HHMM/` (ảnh, `results.json`, `trace.zip`); đọc dòng tổng `PASS/FAIL/BLOCKED/SKIP`.
6. **Các ca `SKIP`:** chạy tay bằng `/tms-qa-test HSERP-1137` (cần tài khoản phù hợp, và hỏi trước khi tạo dữ liệu).
7. **Báo cáo:** HTML theo mẫu mục 7.
8. **Kết thúc:** nháp comment Jira, hỏi trước khi ghi Sheet, liệt kê/dọn dữ liệu `[QA-AI]`.

Lưu ý: ví dụ này theo cấu trúc bằng chứng cũ của 1137; bằng chứng mới nên theo `runs/` như 1128.

Lưu ý riêng của 1137: "hôm nay" được tính theo giờ Hàn Quốc (KST) ngay trong script, không theo múi giờ máy; ca 028 (hôm nay theo KST) phải đặt giờ máy VN 22:30–23:59, nên chạy tay.

---

## 10. Gặp lỗi thì làm gì

| Triệu chứng | Cách xử lý |
|---|---|
| Hết thời gian chờ đăng nhập, ra `00_login_timeout` | Chạy lại và đăng nhập nhanh hơn, hoặc `--login-timeout 600` |
| Nhiều ca `BLOCKED` vì selector | Bình thường ở lần đầu; gửi dòng lỗi để đối chiếu DOM thật và sửa |
| `BLOCKED` vì thiếu dữ liệu | Không phải lỗi; chuẩn bị dữ liệu rồi chạy lại |
| Tab/trình duyệt mới bị đăng xuất | Token chỉ sống trong đúng tab; chạy trong cùng cửa sổ đã đăng nhập |
| `window.*` tự định nghĩa mất | Mất sau mỗi `navigate`; định nghĩa lại hoặc gọi `fetch` trực tiếp |
| Ảnh chụp trễ một thao tác (Browser pane) | Chụp hai lần trước khi kết luận |
| Date picker không mở | Có thể cần bấm hai lần |
| Panel 업무 등록 không có nút lưu | Task được tạo khi nhấn Enter ở ô tiêu đề; trường khác lưu ngay khi chọn; **빈도** chỉ lưu khi bấm ra ngoài vùng cài đặt |
| Đặt tần suất `매일` sinh thêm task | Ghi vào danh sách dọn dẹp và đặt lại `한 번` sau khi test |

Các quy tắc đã chốt của màn 내 업무 (comment Jira 2026-10-27), hữu ích khi kiểm sắp xếp: mặc định = ngày đăng ký giảm dần; "기한 경과 우선" = chưa xong và quá hạn trước (quá hạn lâu nhất trước); "기한 임박순" = chưa xong và còn hạn trước (gần nhất trước); ngày tính theo giờ Hàn Quốc.

---

## 11. Quy tắc bắt buộc (tóm tắt)

- **Không tự nhập mật khẩu** thay bạn; không đọc/in mật khẩu từ file `env`.
- **Hỏi trước khi tạo dữ liệu**; chỉ tạo/sửa/xóa mục tiền tố `[QA-AI]`; tránh gán người khác (gây thông báo).
- **Ghi Jira/Slack luôn soạn nháp** và chờ bạn duyệt; không tự đổi trạng thái Jira.
- **Xác minh bằng API** sau mỗi thay đổi, đừng chỉ tin màn hình.
- Ca không chắc thì gắn `기준 확인` / `BLOCKED` thay vì đoán PASS/FAIL.
- Cùng một kiểm tra **fail 3 lần liên tiếp thì dừng** và hỏi thay vì cố làm cho qua.
- Dữ liệu có thông tin thật của người dùng/khách (ảnh, log, báo cáo) cần xem lại trước khi chia sẻ ra ngoài.

---

## 12. Chưa làm / chưa xác nhận

- Đã chạy thử sau khi tách thư mục (2026-11-28): 1128 chạy được (headless, tự đăng nhập). 1120, 1132, 1133, 1137 chưa chạy lại sau khi di chuyển; 1137 vẫn là bản nháp, selector chưa đối chiếu DOM thật.
- Repo chưa có lệnh sinh test case TMS tự động từ Jira/Figma (mục 3b là quy trình đề xuất, không phải công cụ có sẵn).
- Chạy hàng loạt/ban đêm **đã có**: `batch/` (Task Scheduler 18:00 và 04:00, tự đăng nhập bằng `.env`, chỉ đọc, Slack DM). Xem `docs/QUY_TRINH_BATCH.md`. Lịch phải cài lại sau khi di chuyển thư mục (`batch\install_tasks.ps1`).
- Lệnh `/tms-qa-test` ghi "người dùng hiện tại" là Hoang Hien; nếu người dùng khác dùng, cần đổi tài khoản/tên người test.
