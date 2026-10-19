# Mô hình dữ liệu và thiết kế storage

## 1. Trách nhiệm của từng storage

| Storage | Dữ liệu bền vững | Không phụ trách |
| --- | --- | --- |
| PostgreSQL 16 | dữ liệu domain relational, JSON output, audit, stage checkpoint | audio/video gốc |
| pgvector | transcript embedding theo phạm vi | transcript row chuẩn |
| LocalStack S3-compatible / MinIO/S3 | media, audio đã normalize, peak, voice sample, export | business state có thể query |
| Redis | queue, lock, progress fan-out, buffer giới hạn | source of truth hoặc audit |

Migration ban đầu là `infra/postgres/migrations/0001_initial.sql`. Deployment production phải dùng migration runner thay vì mount SQL vào database container.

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

Lưu tenant, anchor time, mode, lifecycle status và `pipeline_revision`. Revision tăng khi pipeline được chạy lại có chủ đích với model hoặc configuration mới. Output cũ vẫn audit được thay vì bị ghi đè âm thầm.

### `meeting_assets`

Chỉ lưu object metadata: object key, content type, size, SHA-256 và retention field. API upload trực tiếp hoặc signed PUT đều tạo metadata; signed URL được tạo khi đọc asset và không persist trong business table. Object key hiện partition theo meeting; organization partition cần được bổ sung khi bật tenant authorization đầy đủ.

### `utterances`

`source_id` là duy nhất trong mỗi meeting. `start_time_seconds` và `end_time_seconds` là giá trị decimal có độ chính xác mili-giây để giữ seek contract ổn định. Retraction đánh dấu row thay vì xóa để audit trail giải thích được vì sao realtime segment biến mất.

### `summary_documents`

Lưu contract version và JSON output đầy đủ để giữ nguyên document chính xác mà con người đã review. Decision/action row đã normalize hỗ trợ filter và kanban query. JSON và row đã normalize được ghi trong một transaction sau verification.

### `evidence_links`

Cung cấp liên kết many-to-one tường minh từ summary, decision, action hoặc chat message tới source alias. Không bao giờ tin source link chỉ vì nó tồn tại; verifier lưu score và publication gate yêu cầu source utterance vẫn hợp lệ.

### `transcript_chunks`

Chunking hiện giới hạn theo meeting và worker có hashing embedding/pgvector path. Authorization filter theo organization cần được bổ sung ở repository trước khi mở cross-meeting retrieval. Dimension ban đầu là 1536; nếu chọn embedding model khác, tạo table mới hoặc column có version thay vì âm thầm trộn vector.

## 4. Kỳ vọng về index và query

- List meetings by `(organization_id, status, created_at DESC)`.
- Load a transcript by `(meeting_id, start_time_seconds)`.
- Resolve evidence by `(meeting_id, source_id)`.
- Query audit history by `(meeting_id, created_at DESC)`.
- Chỉ dùng HNSW cho embedding có model/dimension được ghi nhận.

## 5. Retention và xóa dữ liệu

Khuyến nghị mặc định (cần organization phê duyệt): media gốc 30 ngày, audio đã normalize 30 ngày, voice sample tới khi xóa meeting hoặc 7 ngày sau confirmation, peak và export 90 ngày, transcript và biên bản 1 năm. Legal hold được ưu tiên hơn expiry. Deletion job xóa S3 object trước, sau đó xóa relational reference và phát deletion audit record không nhạy cảm.

## 6. Ranh giới transaction

- PostgreSQL repository ghi meeting/summary/decision/action trong transaction của repository; API in-memory path không có durability.
- Worker pipeline ghi checkpoint và pipeline event qua `PipelineStateStore` khi cấu hình PostgreSQL; Redis progress là best-effort.
- Object upload xảy ra trước metadata finalization; orphan cleanup job và retention executor vẫn là planned.
- Cross-resource mutation atomicity, outbox transaction và audit trail đầy đủ chưa được coi là hoàn tất.
