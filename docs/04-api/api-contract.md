# API và realtime contract

## 1. Quy tắc chung

- Base path của public resource: `/api/v1` cho public contract đầu tiên.
- Process probe: `/api/health/live` và `/api/health/ready`.
- Tên wire JSON dùng `camelCase`.
- Mọi response chứa `requestId`; request làm thay đổi dữ liệu nhận `Idempotency-Key`.
- Mọi client gửi `X-Contract-Version: 1.0.0` khi đọc meeting output.
- Authorization giới hạn theo organization. Server suy ra organization và actor từ token, không bao giờ chỉ dựa trên organization ID do client gửi.

![Giao thức tương tác API: WebSocket Stream, REST Lifecycle và NoteChat SSE](../asset/api-realtime-and-sse-sequence.png)

## 2. Resource endpoint

| Method | Route | Mục đích | Thay đổi state |
| --- | --- | --- | --- |
| GET | `/api/health/live` | kiểm tra process còn sống | không có |
| GET | `/api/health/ready` | kiểm tra dependency sẵn sàng | không có |
| POST | `/meetings` | tạo meeting và anchor | tạo `CREATED` |
| GET | `/meetings` | liệt kê meeting của organization | không có |
| GET | `/meetings/{meetingId}` | chi tiết và status meeting | không có |
| DELETE | `/meetings/{meetingId}` | xóa meeting, transcript, summary và asset objects | xóa state |
| POST | `/meetings/{meetingId}/upload-session` | nhận signed upload URL | tạo asset intent |
| POST | `/meetings/{meetingId}/upload-complete` | hoàn tất object và enqueue pipeline | `UPLOADING` |
| POST | `/meetings/{meetingId}/recording/start` | bắt đầu capture realtime | `RECORDING` |
| POST | `/meetings/{meetingId}/recording/stop` | flush capture và enqueue verification | `PROCESSING_SPEECH` |
| POST | `/meetings/{meetingId}/pipeline` | dispatch worker chain qua media, speech, LLM và RAG queues | tạo pipeline job |
| GET | `/meetings/{meetingId}/transcript` | utterance phân trang và source alias | không có |
| GET | `/meetings/{meetingId}/summary` | summary verified/proposed | không có |
| PATCH | `/meetings/{meetingId}/action-items/{actionId}` | human edit hoặc assign | review audit |
| POST | `/meetings/{meetingId}/confirm` | publish biên bản đã review | `CONFIRMED` |
| POST | `/meetings/{meetingId}/exports` | yêu cầu Markdown/JSON/PDF | tạo export job |
| GET | `/meetings/{meetingId}/exports/{exportId}` | trạng thái export/signed URL | không có |
| GET | `/meetings/{meetingId}/events` | replay progress/event | không có |
| GET | `/meetings/{meetingId}/chat/stream` | NoteChat SSE | assistant response tạm thời |

### 2.1 Local vertical slice đã triển khai

Subset sau có thể chạy hiện tại và được kiểm tra bởi `services/api/tests/test_meeting_api.py`:

| Method | Route | Hành vi hiện tại |
| --- | --- | --- |
| POST | `/api/v1/meetings` | Tạo meeting ở state `CREATED`. |
| GET | `/api/v1/meetings/{meetingId}` | Trả lifecycle status và pipeline revision. |
| DELETE | `/api/v1/meetings/{meetingId}` | Xóa meeting cùng dữ liệu cascade và object storage assets, trả `204`. |
| POST | `/api/v1/meetings/{meetingId}/process` | Kiểm tra utterance evidence và decision/action candidate được gửi lên, hydrate timestamp, từ chối item không hỗ trợ và trả `VERIFIED_READY`. |
| POST | `/api/v1/meetings/{meetingId}/pipeline` | Đưa meeting vào Celery worker chain; checkpoint được lưu trong PostgreSQL. |
| GET | `/api/v1/meetings/{meetingId}/summary` | Trả shape `meeting-output` 1.0.0 sau khi xử lý. |

API có memory adapter để test nhanh và PostgreSQL/LocalStack adapter cho Docker Compose. Heuristic provider bảo đảm local flow deterministic; worker cũng có OpenAI-compatible adapter khi cấu hình `LLM_PROVIDER=openai_compatible` và `LLM_API_KEY`.

## 3. Request tạo meeting

```json
{
  "title": "Sprint 14 Review & Auth Hotfix",
  "anchorDatetime": "2026-10-06T14:00:00+07:00",
  "timezone": "Asia/Ho_Chi_Minh",
  "operationalMode": "HYBRID_AUDIT"
}
```

Server validate datetime, tạo meeting và trả UUID ổn định. Anchor bất biến sau transcript segment đầu tiên, trừ khi privileged correction command ghi một audit event.

## 4. Response điều hướng evidence

```json
{
  "sourceId": "s2",
  "utteranceId": "018f0b8e-...",
  "startTime": 16.0,
  "endTime": 42.0,
  "speaker": { "id": "...", "label": "Hải · Backend Dev" },
  "text": "Hải nhận task refactor API refresh token...",
  "isRetracted": false
}
```

UI phải seek bằng `startTime` từ response này và highlight utterance ID. UI không bao giờ được parse timestamp từ quote hoặc suy ra timestamp từ model response.

## 5. WebSocket contract

Endpoint: `/api/v1/meetings/{meetingId}/stream`.

Message từ client:

```json
{ "type": "audio.chunk", "sequence": 42, "sampleCount": 320, "pcmBase64": "..." }
{ "type": "client.ack", "eventId": "..." }
{ "type": "stream.stop" }
```

Message từ server:

```json
{ "type": "transcript.partial", "eventId": "...", "sourceId": "s9", "text": "..." }
{ "type": "transcript.final", "eventId": "...", "sourceId": "s9", "startTime": 96.0, "endTime": 104.0, "text": "..." }
{ "type": "transcript_retract", "eventId": "...", "sourceId": "s8", "reason": "TRANSCRIPT_ECHO" }
{ "type": "pipeline.progress", "stage": "PROCESSING_SPEECH", "percent": 47 }
{ "type": "stream.error", "code": "PROVIDER_TIMEOUT", "retryable": true }
```

Client deduplicate theo `eventId`, sắp xếp final segment theo sequence/source ID và hỗ trợ replay sau reconnect thông qua event cursor.

## 6. NoteChat SSE contract

Request: `GET /api/v1/meetings/{meetingId}/chat/stream?question=...`.

Event:

```text
event: message.start
data: {"messageId":"..."}

event: message.delta
data: {"text":"Nhóm chưa chốt Kafka vì "}

event: citation
data: {"sourceIds":["s5"]}

event: message.done
data: {"verified":true}
```

Server chỉ emit `message.done` sau khi citation validation. Nếu provider stream làm hỏng UTF-8 hoặc bị cắt ở max token, server retry/continue trong budget giới hạn và emit failure tường minh nếu không thể hoàn tất.

## 7. Error envelope

```json
{
  "error": {
    "code": "EVIDENCE_INVALID",
    "message": "Item được tạo đã bị từ chối trước khi publish.",
    "details": { "itemId": "ACT-02", "reason": "unknown source ids: s999" },
    "requestId": "req_..."
  }
}
```

Code ổn định gồm `AUTH_REQUIRED`, `FORBIDDEN_ORGANIZATION`, `INVALID_MEDIA`, `MEETING_STATE_CONFLICT`, `EVIDENCE_INVALID`, `UNASSIGNED_REVIEW_REQUIRED`, `PROVIDER_UNAVAILABLE`, `PIPELINE_FAILED` và `EXPORT_NOT_READY`.

## 8. Idempotency và concurrency

Upload completion, recording stop, human confirmation và tạo export yêu cầu `Idempotency-Key`. Key được giới hạn theo actor và route. Meeting mutation dùng optimistic concurrency với `updatedAt` hoặc integer version. UI stale nhận `409 MEETING_STATE_CONFLICT` và reload document mới nhất.
