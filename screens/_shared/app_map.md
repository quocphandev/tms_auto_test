# Bản đồ app TMS/IWS (kho tri thức dùng chung giữa các màn)

> Claude lúc sinh/sửa script ĐỌC file này trước khi dò, và CẬP NHẬT khi dò được điều mới (route, luồng nghiệp vụ, vai trò).
> Không ghi mật khẩu/token. Ghi ngày dò + màn dò ra để biết độ cũ.

## Menu / route (dò 2026-12-05, tài khoản hien)
| Nhóm | Menu | Route |
|---|---|---|
| — | 홈 / 통합 대시보드 | `/dashboard` (thẻ: 내 미완료 업무, 오늘 마감, **보고 처리** "제출·수정·검토할 보고 항목", **보고 제출 현황**) |
| 업무 관리 | 내 업무 | `/my-task` |
| 업무 관리 | 전사 업무 현황 | `/company-status` |
| 업무 관리 | 팀 현황 | `/team-status` |
| 보고 / 회의 | 임원회의 보고 | `/exec-report`, chi tiết `/exec-report/<id>` (HSERP-1132) |
| 보고 / 회의 | 회의록 관리 | `/meeting-notes`, `/meeting-notes/<id>`, `/meeting-notes/new` |
| 보고 / 회의 | 회의 후속조치 | `/follow-up` |
| 공통 | 주요 일정 | `/schedule` |
| 공통 | 설정 | `/settings`, `/settings/account` |

## Tài khoản test (.env) và vai trò (dò 2026-11-29)
hien, phong, qatest02 = 사용자 · trang = 관리자 · hoangnhat = 시스템관리자 · phong2 = đăng nhập không được lúc dò.

## Luồng nghiệp vụ đã biết
- **Báo cáo (보고서)**: popup "보고서 추가" của chi tiết họp ban lãnh đạo chỉ liệt kê báo cáo đã **최종 통과** (Thông qua cuối). Môi trường Test lúc dò (HSERP-1132) chưa có báo cáo nào -> popup báo `추가할 수 있는 보고서가 없습니다.`
  **Chưa biết** màn/luồng tạo-nộp-duyệt báo cáo nằm ở đâu (sidebar không có mục riêng; dashboard có thẻ "보고 처리"/"보고 제출 현황"). Việc cần làm: dò từ thẻ dashboard, tra Jira (Epic HSERP-1117) rồi viết builder vào `fixtures.py` và ghi lại tại đây.
- **Chi tiết họp ban lãnh đạo** (`/exec-report/<id>`): có `보고서 추가`, `액션 아이템 추가`, mỗi action có `수정`/`삭제`/`업무 생성`/`기존 업무 연결`, bình luận. KHÔNG thấy nút sửa thông tin cơ bản / đổi người tham dự / hủy liên kết nhiệm vụ / nút Làm mới ở bộ chọn tuần / sao chép từ họp trước / xóa ngày ở datepicker (-> các ca tương ứng của 1132 thuộc `FEATURE_MISSING` nếu spec nói có).

## Khung kỹ thuật
Bảng = `div` CSS grid; dropdown không có `role=option`; bộ chọn tuần có nút `적용`; token trong `sessionStorage` (`tmsiws.at`, ~30 phút).
