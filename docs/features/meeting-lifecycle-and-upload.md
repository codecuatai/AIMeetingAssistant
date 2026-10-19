# Meeting lifecycle và upload

| Trạng thái | Partial |
| --- | --- |
| Dành cho | Product, Operations, Backend |
| Bằng chứng | API/worker tests và Docker Compose adapter |

## Tóm tắt cho người dùng

Người dùng tạo một cuộc họp, tải file hoặc bắt đầu ghi âm. Hệ thống kiểm tra file, lưu lại và chuyển cho các bước xử lý tiếp theo. Nếu chạy native với cấu hình memory, dữ liệu chỉ phục vụ local/test; muốn có dữ liệu bền hơn cần chạy stack Compose.

## 1. Mục tiêu

Tạo meeting, tiếp nhận audio upload hoặc recording, kiểm tra asset, chạy pipeline và expose trạng thái cho workspace.

## 2. Kỹ thuật và công nghệ

- Frontend: Next.js/TypeScript với form tạo meeting và workspace.
- API: FastAPI, Pydantic schema, meeting lifecycle service và upload session.
- Storage: in-memory adapter cho local vertical slice; PostgreSQL và S3/LocalStack adapter trong Compose.
- Worker: validator/normalizer media, FFmpeg và pipeline task bất đồng bộ.
- Validation: kiểm tra content type, magic bytes, kích thước và metadata trước khi enqueue xử lý.

## 3. Luồng hiện tại

1. Client tạo meeting qua REST.
2. Luồng web hiện upload trực tiếp qua `POST /assets`; API cũng cung cấp `upload-session`/`upload-complete` cho signed upload nhưng form hiện tại chưa dùng nhánh đó.
3. API lưu asset metadata và kiểm tra lifecycle state.
4. Client gọi `POST /pipeline`; Celery worker normalize media, tạo waveform peaks và chạy các stage tiếp theo.
5. API/worker phát progress event và trả transcript, summary hoặc export asset.

## 4. Trạng thái

**Mức hiện tại: Partial.** Meeting lifecycle, upload validation, local vertical slice, PostgreSQL/S3 adapter và worker media pipeline đã có. Durable idempotency, outbox và tenant authorization trên mọi meeting route chưa hoàn thiện.

## 5. Liên kết implementation

- API: `services/api/src/modules/meetings/`, `services/api/src/api/routes/meetings.py`
- Media worker: `services/worker/src/pipelines/media_ingestion/`
- Audio preprocessing: `services/worker/src/pipelines/audio_preprocessing/`
- Hợp đồng API: [`../04-api/api-contract.md`](../04-api/api-contract.md)
- Data model: [`../05-data/data-model.md`](../05-data/data-model.md)

## 6. Giới hạn và hướng phát triển

Production cần hoàn thiện authorization theo organization/member, transaction boundary giữa asset và job, durable event/outbox, retry policy và acceptance test upload lớn.
