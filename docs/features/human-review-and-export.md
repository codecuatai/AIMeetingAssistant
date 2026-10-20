# Human review và export

| Trạng thái | Partial |
| --- | --- |
| Dành cho | Host, Reviewer, Product, Backend |
| Bằng chứng | Review policy, frontend workspace và worker renderer tests |

## Tóm tắt cho người dùng

Đây là bước người phụ trách kiểm tra nội dung AI đề xuất, sửa hoặc xác nhận trước khi chia sẻ cho nhóm. API local hiện cho export khi có summary, kể cả khi chưa human confirm, và chưa kiểm tra quyền actor/organization. Cần hoàn thiện review gate và access policy trước khi dùng bản xuất làm hồ sơ chính thức.

## 1. Mục tiêu

Cho phép người dùng kiểm tra candidate, xác nhận/chỉnh sửa action item hoặc decision, sau đó xuất kết quả theo định dạng sử dụng được.

## 2. Kỹ thuật và công nghệ hiện tại

- Frontend workspace hiển thị summary, transcript, task và evidence navigation.
- API route cho sửa status/assignee, thêm action thủ công, confirm/reject summary; chưa cho sửa decision qua route public.
- API export hỗ trợ Markdown/JSON. Worker có renderer Markdown/JSON/PDF nhưng PDF chưa được public API route hỗ trợ.
- JSON output giữ source ID, quote và timestamp cho claim do AI tạo để reviewer kiểm tra lại audio/transcript; table `evidence_links` hiện chưa được ghi.

## 3. Trạng thái

**Partial:** review route, evidence navigation cơ bản và worker export đã có. Action thủ công hiện không có source ID; confirm route chỉ chặn `unassignedAlerts` và thiếu summary/trạng thái phù hợp. Quyền reviewer theo organization, evidence gate cho action thủ công, audit log đầy đủ, optimistic concurrency và PDF trong API public chưa hoàn thiện.

## 4. Liên kết implementation

- Frontend: `apps/web/src/features/review/`, `apps/web/src/components/workspace/`
- API review: `services/api/src/modules/review/`
- API route: `services/api/src/api/routes/meetings.py`
- Worker export: `services/worker/src/pipelines/exports/`
- Security: [`../06-security/security-privacy.md`](../06-security/security-privacy.md)

## 5. Acceptance cần theo dõi

Mục tiêu nghiệm thu: reviewer thấy source của từng claim do AI tạo, action thủ công có provenance rõ ràng, không thể xác nhận item thiếu evidence, thao tác lặp idempotent và export giữ nguyên source alias/timestamp. Đây chưa phải toàn bộ behavior đã được route hiện tại đảm bảo.
