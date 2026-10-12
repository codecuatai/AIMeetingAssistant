# Human review và export

| Trạng thái | Partial |
| --- | --- |
| Dành cho | Host, Reviewer, Product, Backend |
| Bằng chứng | Review policy, frontend workspace và worker renderer tests |

## Tóm tắt cho người dùng

Đây là bước người phụ trách kiểm tra nội dung AI đề xuất, sửa hoặc xác nhận trước khi chia sẻ cho nhóm. Bản xuất ra chỉ có giá trị nghiệp vụ khi người có quyền đã review và chính sách truy cập dữ liệu đã được áp dụng.

## 1. Mục tiêu

Cho phép người dùng kiểm tra candidate, xác nhận/chỉnh sửa action item hoặc decision, sau đó xuất kết quả theo định dạng sử dụng được.

## 2. Kỹ thuật và công nghệ hiện tại

- Frontend workspace hiển thị summary, transcript, task và evidence navigation.
- API review policy xử lý action/confirmation state.
- Export renderer phía worker hỗ trợ Markdown, JSON và PDF path.
- Evidence link giữ source ID, quote và timestamp để reviewer kiểm tra lại audio/transcript.

## 3. Trạng thái

**Partial:** review domain policy, evidence navigation cơ bản và worker export đã có. Quyền reviewer theo organization, audit log đầy đủ, optimistic concurrency và toàn bộ export format trong API public chưa hoàn thiện.

## 4. Liên kết implementation

- Frontend: `apps/web/src/features/review/`, `apps/web/src/components/workspace/`
- API review: `services/api/src/app/modules/review/`
- API route: `services/api/src/app/api/routes/meetings.py`
- Worker export: `services/worker/src/worker/pipelines/exports/`
- Security: [`../06-security/security-privacy.md`](../06-security/security-privacy.md)

## 5. Acceptance cần theo dõi

Reviewer phải thấy source của từng claim, không thể xác nhận item thiếu evidence, thao tác lặp phải idempotent và export phải giữ nguyên source alias/timestamp sau khi render.
