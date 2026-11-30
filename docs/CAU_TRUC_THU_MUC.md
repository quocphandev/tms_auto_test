# Cấu trúc thư mục dự án TMS/IWS QA

Cập nhật: 28/11/2026 · Người ghi: Hoang Hien (히엔) · Phạm vi: cách lưu bằng chứng test và cách tìm lại

> Quy trình vận hành batch (chạy, theo dõi, thêm ticket, xử lý sự cố): xem `docs/QUY_TRINH_BATCH.md`.

Tài liệu này ghi lại **file nào nằm ở đâu, tên đặt theo quy ước nào, chạy lệnh nào ra kết quả nào**, để người khác (hoặc chính mình sau vài tuần) dò lại được mà không phải đoán.

---

## 1. Sơ đồ tổng

```
TMS_QA_Playwright/
├─ README.md                    Cửa vào: bảng mã màn ↔ tên màn, cách chạy, link tài liệu
├─ CLAUDE.md                    Quy tắc cho Claude Code
├─ .env.example                 Mẫu tài khoản test (config chung)
├─ .env                         Tài khoản test thật (KHÔNG chia sẻ, KHÔNG đưa lên git)
├─ .gitignore
│
├─ common/                      Code dùng chung cho mọi màn
│  └─ tms_auth.py               Đăng nhập tự động bằng .env
│
├─ screens/                     Mỗi màn một thư mục: code + bằng chứng của màn đó
│  ├─ HSERP-1120/               내 업무 (Công việc của tôi)         test_hserp1120.py + evidence/
│  ├─ HSERP-1128/               회의 후속 조치 (Việc sau cuộc họp)  test_hserp1128.py, test_hserp1128_roles.py,
│  │                                                                make_report.py + evidence/ (cấu trúc mới, xem mục 2)
│  ├─ HSERP-1132/               임원회의 보고 (Báo cáo họp ban lãnh đạo)
│  ├─ HSERP-1133/               회의록 관리 (Quản lý biên bản họp)
│  └─ HSERP-1137/               주요 일정 (Lịch chính)
│
├─ batch/                       Mọi thứ của batch (xem batch/README.md)
│  ├─ run_batch.py, plan.py, tokens.py, slack_notify.py, report_gen.py, build_report.py
│  ├─ slack_conflicts.py        hỏi theo từng ca khi ca không tự chạy được (`b` / `d` / thông tin)
│  ├─ publish_evidence.py       hỏi `y`/`n` rồi đưa bằng chứng lên Drive + ghi Google Sheet
│  ├─ report_server.py          máy chủ nhỏ (127.0.0.1:8765) để link báo cáo trong Slack bấm được
│  ├─ plan_state.json, conflicts_state.json, publish_state.json   trạng thái (không đưa lên git)
│  ├─ report_prompt.md, config.json, KE_HOACH_CHAY.txt, slack_app_manifest.yml
│  ├─ install_tasks.ps1, uninstall_tasks.ps1
│  └─ runs/                     Tóm tắt từng lượt batch (LATEST.md = mới nhất)
│
├─ docs/                        Tài liệu
│  ├─ HUONG_DAN_TMS.md, CAU_TRUC_THU_MUC.md, QUY_TRINH_BATCH.md, HUONG_DAN_CONG_CU_MOI.md, Slack_App_Setup.md
│  └─ requirements/             Yêu cầu nghiệp vụ (vd HSERP-1685 autosave)
│
├─ _archive/                    Bản cũ của script (trước đây là e2e/_backup)
└─ .claude/                     Lệnh /tms-qa-test, /tms-batch-status, /tms-new-ticket, /tms-triage, /tms-cleanup; agent tms-script-writer; skill translate-kr-vi
```

---

## 2. Thư mục bằng chứng (`screens/<ticket>/evidence/`)

Cấu trúc `runs/` mới hiện áp dụng cho **HSERP-1128**; 1120 và 1137 còn giữ cấu trúc cũ `evidence/auto_YYYYMMDD_HHMM/` (đã chuyển vào `screens/HSERP-xxxx/evidence/`).

```
screens/HSERP-1128/evidence/
├─ README.md                           Mục lục: lần chạy nào, để làm gì, kết quả
├─ runs/
│  ├─ 2026-11-28_1818_auto/            Lần chạy chính thức (Round 3, có video)
│  │  ├─ screenshots/                  Ảnh từng bước
│  │  ├─ video/full_run.webm           Video cả lượt chạy
│  │  ├─ data/results.json             Kết quả từng ca + mốc thời gian trong video
│  │  ├─ trace/trace.zip               Trace Playwright
│  │  └─ report/report_draft.html      Báo cáo nháp
│  └─ 2026-11-28_1753_roles/           Quan sát theo vai trò
│     ├─ screenshots/
│     └─ data/roles.json
└─ _superseded/                        Lần chạy hỏng hoặc thử nghiệm (không xoá, chỉ để dò lại)
```

### 2.1 Quy ước đặt tên thư mục lần chạy

`YYYY-MM-DD_HHMM_<loại>` — giờ theo giờ Hàn Quốc (KST).

| Loại | Sinh ra bởi | Nội dung |
|---|---|---|
| `auto` | `test_hserp1128.py` | Chạy các ca tự động trên giao diện, chỉ đọc, có quay video |
| `roles` | `test_hserp1128_roles.py` | Đăng nhập lần lượt từng tài khoản, ghi số liệu theo vai trò, chỉ đọc |

Sắp xếp theo tên là ra đúng thứ tự thời gian.

### 2.2 Ý nghĩa từng thư mục con

| Thư mục / file | Nội dung | Ghi chú |
|---|---|---|
| `screenshots/` | Ảnh `.png`, tên `C<số ca>_<bước>_<mô tả>.png` | vd `C013_01_scrolled.png` là ca 013, bước 01 |
| `video/full_run.webm` | Video cả lượt chạy | Mốc từng ca: `video_start_s`, `video_end_s` trong `data/results.json` |
| `data/results.json` | Trạng thái và số liệu thô của từng ca | Nguồn dữ liệu để sinh báo cáo |
| `trace/trace.zip` | Trace Playwright | `npx playwright show-trace trace/trace.zip` |
| `report/report_draft.html` | Báo cáo nháp | Sinh bằng `screens/HSERP-1128/make_report.py` |
| `_superseded/` | Lần chạy hỏng, sửa selector, thử nghiệm | Có thể xoá khi không cần dò lại |

### 2.3 Nguyên tắc

1. Mỗi lần chạy là **một thư mục riêng**, không ghi đè lần chạy cũ.
2. Báo cáo nằm trong `report/` của **đúng lần chạy sinh ra nó**.
3. Lần chạy hỏng hoặc thử nghiệm chuyển vào `_superseded/`, **không xoá**.
4. `README.md` của ticket ghi rõ lần nào là chính thức.
5. Video, trace và `_superseded/` được bỏ qua trong `.gitignore` vì nặng; ảnh, dữ liệu và báo cáo vẫn theo dõi.

---

## 2A. Batch tự động theo khung giờ

Lịch: **18:00** (khung 18:00–22:00) và **04:00** (khung 04:00–06:00) hằng ngày, mỗi khung 1 lượt, chỉ đọc, giờ theo giờ máy.
Danh sách ticket nằm trong `batch/config.json` (bật/tắt bằng `enabled`). Kết quả: `batch/runs/<ngày_giờ>_<slot>/summary.md` và `LATEST.md`.
Cài/gỡ lịch, thêm ticket, dung lượng: xem `batch/README.md`.

**Slack:** batch nhắn DM cho bạn (bắt đầu, báo tiến độ mỗi 1 giờ, tổng kết, hỏi-đáp, hỏi theo từng ca, hỏi `y`/`n` để đưa bằng chứng lên Drive + cập nhật Sheet; xem `docs/QUY_TRINH_BATCH.md` mục 8). Cần `SLACK_BOT_TOKEN` và `SLACK_USER_ID` trong `.env`; hướng dẫn tạo Slack App trong `batch/README.md`. Chưa cấu hình thì batch vẫn chạy, chỉ không nhắn.

**Tự dọn:** cuối mỗi lượt batch xoá video/trace **cũ hơn 14 ngày** trong `screens/*/evidence/` (chỉ file trong thư mục `video`, `trace`, `_video`; không đụng ảnh, dữ liệu, báo cáo, log). Giữ lại một lượt chạy bằng cách tạo file rỗng `.keep` trong thư mục lượt đó (lượt `2026-11-28_1818_auto` đang có `.keep`). Đổi số ngày ở `retention.keep_days` trong `batch/config.json`.

## 3. Lệnh thường dùng (chạy từ `screens/HSERP-1128/`)

| Việc | Lệnh |
|---|---|
| Chạy ca tự động của HSERP-1128 | `python test_hserp1128.py` |
| Chạy một số ca | `python test_hserp1128.py --cases 004,007` |
| Đổi tài khoản | `python test_hserp1128.py --account TRANG` |
| Tự đăng nhập tay | `python test_hserp1128.py --manual-login` |
| Quan sát theo vai trò | `python test_hserp1128_roles.py` |
| Sinh báo cáo nháp (lần chạy mới nhất) | `python make_report.py` |
| Xem trace | `npx playwright show-trace evidence/runs/<lần_chạy>/trace/trace.zip` |

Ghi chú:
- **Mặc định tự đăng nhập** bằng `<TÊN>_TEST_ID` / `<TÊN>_TEST_PW` trong `.env` (mặc định `HIEN`; module `common/tms_auth.py`). Không in mật khẩu ra màn hình, log hay báo cáo. Thiếu khoá trong `.env` hoặc dùng `--manual-login` thì script chờ bạn tự đăng nhập.
- Mặc định **chỉ đọc**. Ghi dữ liệu chỉ khi có `--allow-create` (script nào hỗ trợ) và phải hỏi người dùng trước. Dữ liệu tạo ra luôn có tiền tố `[QA-AI]`.

---

## 4. Cách dò lại một kết quả

1. Mở `screens/<ticket>/evidence/README.md` để biết lần chạy chính thức.
2. Mở `report/report_draft.html` trong lần chạy đó để xem kết quả từng ca.
3. Muốn xem số liệu thô: `data/results.json`.
4. Muốn xem diễn biến thật: `video/full_run.webm`, nhảy tới giây ghi trong `video_start_s` của ca đó.
5. Muốn debug sâu: mở `trace/trace.zip` bằng lệnh `show-trace`.

---

## 5. Nhãn kết quả dùng trong báo cáo

| Nhãn | Nghĩa |
|---|---|
| 통과 (đạt) | Đúng kỳ vọng |
| 실패 (lỗi) | Sai kỳ vọng, là lỗi của sản phẩm |
| 기준 확인 (cần xác nhận tiêu chí) | Chưa rõ tiêu chí đúng, cần hỏi PM |
| 차단 (bị chặn) | Không chạy được: lỗi selector, thiếu dữ liệu, cần ghi dữ liệu hoặc dựng quyền chưa được phép |

Lỗi selector hoặc thiếu dữ liệu ghi là `차단`, **không** ghi là `실패`.

---

## 6. Thêm ticket mới theo cấu trúc này

1. Viết script `screens/HSERP-NNNN/test_hserpNNNN.py`, lưu kết quả vào `screens/HSERP-NNNN/evidence/runs/<ngày_giờ_loại>/{screenshots,video,data,trace,report}/`.
2. Tạo `screens/HSERP-NNNN/evidence/README.md` theo mẫu của HSERP-1128.
3. Lần chạy hỏng hoặc thử nghiệm chuyển vào `_superseded/`.

---

## 7. Việc còn lại

- Chuyển bằng chứng của 1120, 1132, 1133, 1137 từ `evidence/auto_YYYYMMDD_HHMM/` sang cấu trúc `evidence/runs/<ngày_giờ_loại>/{screenshots,video,data,trace,report}/` như 1128 (cần sửa script và `results_glob` trong `batch/config.json` cùng lúc).
- Cân nhắc chuyển `.env` ra ngoài thư mục OneDrive (hiện đang đồng bộ lên cloud).
