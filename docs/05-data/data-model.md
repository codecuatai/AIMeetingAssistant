# Mô hình dữ liệu và thiết kế storage

## 1. Trách nhiệm của từng storage

| Storage | Dữ liệu bền vững | Không phụ trách |
| --- | --- | --- |
| PostgreSQL 16 | dữ liệu domain relational, JSON output, audit, stage checkpoint | audio/video gốc |
| pgvector | transcript embedding theo phạm vi | transcript row chuẩn |
| LocalStack S3-compatible / MinIO/S3 | media, audio đã normalize, peak, voice sample, export | business state có thể query |
| Redis | queue, lock, progress fan-out, buffer giới hạn | source of truth hoặc audit |

Migration ban đầu là `infra/postgres/migrations/0001_initial.sql`. Deployment production phải dùng migration runner thay vì mount SQL vào database container.

Topology mục tiêu là [mỗi doanh nghiệp một bản cài và một kho dữ liệu riêng](../07-operations/self-hosted-deployment.md). Các bảng `Organization`/`Membership` là mô hình domain hiện có, không có nghĩa nhiều doanh nghiệp dùng chung PostgreSQL. Dù chỉ có một doanh nghiệp trong bản cài, API vẫn phải kiểm tra quyền của từng người dùng trên meeting và asset.

## 2. Quan hệ entity

![Sơ đồ quan hệ thực thể (ERD) và thiết kế lưu trữ đa tầng](../asset/data-model-erd.png)

```text
Organization ──< Membership >── User
     │
     └──< Meeting ──< Asset
             │
             ├──< Speaker ── voice sample Asset
             ├──< Utterance ── source_id sN
             ├── SummaryDocument
             ├──< Decision
             ├──< ActionItem
             ├──< EvidenceLink
             ├──< TranscriptChunk ── embedding
             └──< AuditEvent
```

## 3. Ghi chú thiết kế table

### `meetings`

Lưu tenant, anchor time, mode, lifecycle status và `pipeline_revision`. Cột revision và bảng `pipeline_stage_runs` hỗ trợ phân biệt lần chạy pipeline; route hiện chưa cung cấp luồng reprocess có chủ đích với model/configuration mới. `summary_documents` hiện có một row cho mỗi meeting và dùng upsert, nên output cũ có thể bị ghi đè; version history/audit output đầy đủ là mục tiêu chưa triển khai.

### `meeting_assets`

Chỉ lưu object metadata: object key, content type, size, SHA-256 và retention field. API upload trực tiếp hoặc signed PUT đều tạo metadata; signed URL được tạo khi đọc asset và không persist trong business table. Object key hiện partition theo meeting; organization partition cần được bổ sung khi bật tenant authorization đầy đủ.

### `utterances`

`source_id` là duy nhất trong mỗi meeting. `start_time_seconds` và `end_time_seconds` là giá trị decimal có độ chính xác mili-giây để giữ seek contract ổn định. Schema có cờ `is_retracted`, nhưng runtime hiện chưa có producer `transcript_retract` hoặc quy trình audit retraction đầy đủ.

### Checkpoint AI và sửa nhãn trong `pipeline_stage_runs`

Checkpoint được phân biệt bằng meeting, `pipeline_revision` và stage. Metadata `_ai` của các stage AI có thể ghi `mode=auto`, `executionMode=api_key|local` và provider/model đã chọn. Không lưu API key vào metadata này.

- `SPEAKER_AUTO_MERGE`: kết quả đối chiếu audio độc lập, gồm method, reference provider, trạng thái `applied|no_confident_match|unavailable`, `aliases` và evidence độ phủ theo thời gian. Không tạo stage này nếu bỏ qua bước đối chiếu vì không đủ điều kiện.
- `SPEAKER_CORRECTIONS`: mapping `aliases` người dùng đã gộp, phạm vi revision hiện tại; API cập nhật nhãn utterance và checkpoint diarization trong transaction. Retry cùng revision áp dụng lại mapping, ưu tiên hơn kết quả tự động.

Hai stage sử dụng JSON checkpoint hiện có, không thêm bảng enrollment/vector giọng hoặc danh tính xuyên meeting. Cache đối chiếu lưu ở object storage với key dựa trên normalized audio và SHA-256 audio trích đoạn, không phải hồ sơ giọng lâu dài. Xem [báo cáo cập nhật](../report/ai-auto-and-speaker-corrections-2026-10-29.md).

### `summary_documents`

Lưu contract version và JSON output hiện tại. API PostgreSQL repository lưu JSON cùng decision/action row đã normalize trong một transaction. Worker batch hiện upsert JSON summary nhưng chưa ghi decision/action row đã normalize. Việc giữ lịch sử document đã review qua nhiều lần chạy và đồng bộ mọi write path còn cần triển khai.

### `evidence_links`

Table đã có trong migration để lưu liên kết từ summary, decision, action hoặc chat message tới source alias, nhưng API/worker hiện chưa ghi row vào `evidence_links`. Source ID, quote, score và timestamp hiện được giữ trong JSON output. Publication gate thống nhất giữa API và worker vẫn cần hoàn thiện.

### `transcript_chunks`

Chunking hiện giới hạn theo meeting và worker có hashing embedding/pgvector path. Authorization filter theo organization cần được bổ sung ở repository trước khi mở cross-meeting retrieval. Dimension ban đầu là 1536; nếu chọn embedding model khác, tạo table mới hoặc column có version thay vì âm thầm trộn vector.

## 4. Kỳ vọng về index và query

- List meetings by `(organization_id, status, created_at DESC)`.
- Load a transcript by `(meeting_id, start_time_seconds)`.
- Resolve evidence by `(meeting_id, source_id)`.
- Query audit history by `(meeting_id, created_at DESC)`.
- Chỉ dùng HNSW cho embedding có model/dimension được ghi nhận.

## 5. Retention và xóa dữ liệu

Khuyến nghị mặc định (cần organization phê duyệt): media gốc 30 ngày, audio đã normalize 30 ngày, voice sample tới khi xóa meeting hoặc 7 ngày sau confirmation, peak và export 90 ngày, transcript và biên bản 1 năm. Legal hold được ưu tiên hơn expiry. Retention executor/deletion job chưa triển khai; luồng mục tiêu là xóa S3 object trước, sau đó xóa relational reference và phát deletion audit record không nhạy cảm.

## 6. Ranh giới transaction

- PostgreSQL repository ghi meeting/summary/decision/action trong transaction của repository; API in-memory path không có durability.
- Worker pipeline ghi checkpoint và pipeline event qua `PipelineStateStore` khi cấu hình PostgreSQL; Redis progress là best-effort.
- Object upload xảy ra trước metadata finalization; orphan cleanup job và retention executor vẫn là planned.
- Cross-resource mutation atomicity, outbox transaction và audit trail đầy đủ chưa được coi là hoàn tất.
