# TMS/IWS QA — Playwright

QA tự động cho web TMS/IWS (HSEP, môi trường Test). Quy tắc bắt buộc: `CLAUDE.md`. Hướng dẫn đầy đủ: `docs/HUONG_DAN_TMS.md`.

## Mã màn ↔ tên màn

| Ticket | Mã IWS | Màn | Thư mục |
|---|---|---|---|
| HSERP-1120 | IWS-TMS-003 | 내 업무 (Công việc của tôi) | `screens/HSERP-1120/` |
| HSERP-1128 | IWS-TMS-011 | 회의 후속 조치 (Việc sau cuộc họp) | `screens/HSERP-1128/` |
| HSERP-1132 | IWS-TMS-015 | 임원회의 보고 (Báo cáo họp ban lãnh đạo) | `screens/HSERP-1132/` |
| HSERP-1133 | IWS-TMS-016 | 회의록 관리 (Quản lý biên bản họp) | `screens/HSERP-1133/` |
| HSERP-1137 | IWS-TMS-020 | 주요 일정 (Lịch chính) | `screens/HSERP-1137/` |

## Cách chạy

```
cd screens/HSERP-1128
python test_hserp1128.py [--cases 004,007] [--account TRANG] [--manual-login] [--headless] [--allow-create]
```

Batch (theo lịch 18:00 / 04:00, hoặc chạy tay từ thư mục gốc):
`python batch/run_batch.py --slot manual --force [--only HSERP-1128]`

## Tài liệu

- `docs/HUONG_DAN_TMS.md` — hướng dẫn đầy đủ
- `docs/CAU_TRUC_THU_MUC.md` — sơ đồ thư mục, quy ước lưu bằng chứng
- `docs/QUY_TRINH_BATCH.md` — quy trình batch
- `docs/HUONG_DAN_CONG_CU_MOI.md` — lệnh slash, agent, hỏi-đáp Slack, đưa lên Drive/Sheet (cách dùng + giải thích file)
- `batch/README.md` — chi tiết batch và Slack
- `docs/requirements/` — yêu cầu nghiệp vụ
