# API và realtime contract

Tài liệu này mô tả contract đang có trong repository, không mô tả toàn bộ target trong Master PRD. API được mount dưới `/api`; resource meeting và auth dùng prefix `/v1`.

## 1. Quy tắc chung

- Health: `/api/health/live` và `/api/health/ready`.
- Auth: `/api/v1/auth/...`.
- Meeting: `/api/v1/meetings/...`.
- JSON dùng `camelCase` qua Pydantic alias.
- Client hiện gửi `X-Contract-Version: 1.0.0` qua API client; server chưa có middleware bắt buộc version hoặc `requestId` chung.
- JWT đã có cho register/login/me. Meeting route hiện chưa bắt buộc JWT và chưa lọc theo `organization_id`; không coi đây là tenant-isolated production API.
- `Idempotency-Key`, optimistic concurrency và error envelope thống nhất là planned, chưa phải contract đã thực thi.

![Giao thức tương tác API: WebSocket Stream, REST Lifecycle và NoteChat SSE](../asset/api-realtime-and-sse-sequence.png)

## 2. Auth endpoints

| Method | Route                   | Mục đích                         | Trạng thái                            |
| ------ | ----------------------- | -------------------------------- | ------------------------------------- |
| POST   | `/api/v1/auth/register` | Tạo user/organization và trả JWT | Đã có, test bằng in-memory repository |
| POST   | `/api/v1/auth/login`    | Kiểm tra mật khẩu và trả JWT     | Đã có, test                           |
| GET    | `/api/v1/auth/me`       | Đọc user từ bearer token         | Đã có, yêu cầu JWT                    |

Token dùng HS256, issuer cấu hình qua `JWT_ISSUER`, secret qua `JWT_SECRET`, mặc định hết hạn sau 24 giờ. Đây là baseline local; cần secret manager, rotation, audience và authorization policy trước production.

## 3. Meeting endpoints hiện tại

| Method | Route                                                      | Mục đích                                             | State/ghi chú                                                                                                                                |
| ------ | ---------------------------------------------------------- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/api/v1/meetings`                                         | Tạo meeting                                          | `CREATED`                                                                                                                                    |
| GET    | `/api/v1/meetings`                                         | Liệt kê meeting                                      | native có thể dùng memory; chưa tenant-filter                                                                                                |
| GET    | `/api/v1/meetings/{meetingId}`                             | Đọc status và metadata                               | không có auth guard hiện tại                                                                                                                 |
| DELETE | `/api/v1/meetings/{meetingId}`                             | Xóa meeting và asset metadata/object                 | local MVP                                                                                                                                    |
| POST   | `/api/v1/meetings/{meetingId}/recording/start`             | Bắt đầu recording                                    | `RECORDING`                                                                                                                                  |
| POST   | `/api/v1/meetings/{meetingId}/recording/stop`              | Dừng và xử lý candidate input                        | gọi flow process                                                                                                                             |
| POST   | `/api/v1/meetings/{meetingId}/process`                     | Validate utterance/candidate output                  | `VERIFIED_READY` nếu hợp lệ                                                                                                                  |
| POST   | `/api/v1/meetings/{meetingId}/pipeline`                    | Gửi Celery task                                      | `202 QUEUED`, cần worker/Redis                                                                                                               |
| GET    | `/api/v1/meetings/{meetingId}/summary`                     | Đọc summary đã xử lý                                 | `409` nếu chưa có summary                                                                                                                    |
| GET    | `/api/v1/meetings/{meetingId}/transcript`                  | Đọc utterance                                        | source ID, timestamp, speaker, text                                                                                                          |
| POST   | `/api/v1/meetings/{meetingId}/diarization/retry`           | Chạy lại nhận diện người nói từ audio/checkpoint ASR | `minSpeakers`/`maxSpeakers` chỉ dùng khi capabilities hỗ trợ                                                                                 |
| POST   | `/api/v1/meetings/{meetingId}/speakers/merge`              | Gộp hai nhãn đã nghe xác nhận                        | giữ text/source ID/timestamp, lưu mapping theo revision                                                                                      |
| GET    | `/api/v1/meetings/{meetingId}/assets`                      | Liệt kê asset và signed URL                          | TTL cấu hình, mặc định 900 giây                                                                                                              |
| POST   | `/api/v1/meetings/{meetingId}/assets`                      | Upload trực tiếp                                     | kiểm tra filename, size, magic bytes                                                                                                         |
| POST   | `/api/v1/meetings/{meetingId}/upload-session`              | Tạo signed PUT URL                                   | tạo asset placeholder                                                                                                                        |
| POST   | `/api/v1/meetings/{meetingId}/upload-complete`             | Ghi SHA-256 sau upload                               | chưa tự dispatch pipeline                                                                                                                    |
| POST   | `/api/v1/meetings/{meetingId}/review`                      | `CONFIRM` hoặc `REJECT` summary                      | yêu cầu summary và trạng thái `VERIFIED_READY`/`EXPORTED`; không confirm khi còn unassigned alert; chưa kiểm tra actor hoặc contract version |
| POST   | `/api/v1/meetings/{meetingId}/confirm`                     | Alias của review confirm                             | local MVP                                                                                                                                    |
| PATCH  | `/api/v1/meetings/{meetingId}/actions/{taskId}`            | Sửa status/assignee                                  | có alias `action-items`                                                                                                                      |
| POST   | `/api/v1/meetings/{meetingId}/actions`                     | Tạo task thủ công                                    | có alias `action-items`; item hiện được lưu với `sourceIds: []`                                                                              |
| POST   | `/api/v1/meetings/{meetingId}/chat`                        | Trả lời citation-based                               | lexical ranking, không phải LLM RAG đầy đủ                                                                                                   |
| GET    | `/api/v1/meetings/{meetingId}/chat/stream`                 | SSE NoteChat                                         | phát `message.start`, `message.delta`, `citation`, `message.done`                                                                            |
| POST   | `/api/v1/meetings/{meetingId}/export`                      | Export `markdown` hoặc `json`                        | cũng chấp nhận alias `/exports`; chỉ yêu cầu summary tồn tại, chưa bắt human confirm/auth                                                    |
| GET    | `/api/v1/meetings/{meetingId}/exports/{exportId}`          | Đọc export asset/signed URL                          | local MVP                                                                                                                                    |
| GET    | `/api/v1/meetings/{meetingId}/exports/{exportId}/download` | Tải nội dung export                                  | chưa có auth guard                                                                                                                           |
| GET    | `/api/v1/meetings/{meetingId}/events`                      | Replay tối đa 100 event gần nhất                     | query `after_event_id`                                                                                                                       |

### Capabilities AI và tự động đối chiếu

`GET /api/v1/system/ai-capabilities` trả `aiMode` (`auto`, `api_key`, `local`) và `diarization` gồm `canRetry`, `supportsSpeakerBounds`. Trong `auto`, khả năng diarization là phần giao của API và local fallback. Trường `speakerAutoMerge` chỉ có trong `auto`, là `true` khi bật `SPEAKER_AUTO_MERGE` và local fallback diarization là Nemotron. UI xử lý trường thiếu như `false`.

```json
{
  "aiMode": "auto",
  "diarization": { "canRetry": true, "supportsSpeakerBounds": false },
  "speakerAutoMerge": true
}
```

Capabilities chỉ mô tả cấu hình, không xác nhận model đang khỏe hoặc một nhãn đã được gộp. Worker tự chạy đối chiếu khi đủ điều kiện; không cần request gộp tay. Audit `SPEAKER_AUTO_MERGE` nằm trong checkpoint, chưa có endpoint audit riêng. Không trả key/token/endpoint model trong capabilities.

### Contract gộp nhãn thủ công

Request `POST /api/v1/meetings/{meetingId}/speakers/merge`:

```json
{ "sourceSpeaker": "SPEAKER_01", "targetSpeaker": "SPEAKER_02" }
```

Response HTTP 200 gồm `meetingId`, `sourceSpeaker`, `targetSpeaker`, `updatedUtterances`. Chỉ cho phép khi meeting là `TRANSCRIPT_READY`, `VERIFIED_READY` hoặc `EXPORTED`; trạng thái đang thay đổi trả `409`. Hai nhãn phải khác nhau, đang có trong transcript và không là `SPEAKER_UNKNOWN`, nếu sai trả `422`; meeting không tồn tại trả `404`.

Mapping lưu tại stage `SPEAKER_CORRECTIONS` theo revision, áp dụng lại khi retry và ưu tiên hơn mapping tự động. Thao tác chỉ đổi nhãn, không tạo revision hoặc gọi model. Event `transcript.speakers.merged` có `sourceSpeaker`, `targetSpeaker`, `updatedUtterances`. Đây là gộp nhãn trong bản ghi, chưa phải API đổi tên thật/đăng ký giọng. [Báo cáo 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md) mô tả kiểm thử và giới hạn.

## 4. Local vertical slice

Luồng được test trực tiếp bằng `services/api/tests`:

```text
POST /api/v1/meetings
POST /api/v1/meetings/{meetingId}/process
GET  /api/v1/meetings/{meetingId}/summary
```

`process` nhận utterance đã normalize và decision/action candidate. `validate_summary_with()` kiểm tra mọi source ID, quote similarity và hydrate timestamp từ evidence trong request; candidate không hợp lệ được trả trong `rejectedItems`. Worker batch dùng `GroundingVerifier` riêng, hiện vẫn có thể chấp nhận item chứa cả source hợp lệ lẫn source không tồn tại. Đây là domain/evidence slice deterministic, không chứng minh model ASR/LLM production.

## 5. Output evidence

```json
{
  "sourceId": "s2",
  "startTime": 16.0,
  "endTime": 42.0,
  "speakerLabel": "Hải · Backend Dev",
  "text": "Hải nhận task refactor API refresh token..."
}
```

Meeting output dùng `packages/contracts/json/meeting-output.schema.json`. Decision/action item được hydrate `startTime`, `endTime`, `verificationScore` từ utterance có `sourceId`. LLM/provider không được xem timestamp là nguồn sự thật.

## 6. WebSocket recording contract hiện tại

Endpoint: `/api/v1/meetings/{meetingId}/stream`.

UI ghi âm chỉ dùng endpoint này làm đường dự phòng khi capability PCM streaming v2 không khả dụng. Mỗi đoạn preview được gửi dưới dạng metadata JSON, sau đó là binary WebM độc lập:

```json
{
  "type": "audio.segment",
  "sequence": 1,
  "offsetSeconds": 0,
  "durationSeconds": 2.5
}
```

Sau binary, server phản hồi `audio.ack` và lưu text preview theo revision. Client vẫn upload file ghi âm đầy đủ khi người dùng dừng; pipeline batch sẽ tạo transcript chính thức. Đường upload video/audio cũng ghi preview vào cùng resource, nhưng không dùng các chunk ghi âm này.

Client tích hợp cũ có thể tiếp tục gửi `audio.chunk`:

```json
{ "type": "audio.chunk", "sequence": 1, "durationSeconds": 3.0 }
```

```text
<binary audio/webm chunk>
```

Client kết thúc bằng:

```json
{ "type": "stream.stop" }
```

Server dùng event envelope:

```json
{
  "eventId": "...",
  "eventType": "transcript.partial",
  "occurredAt": "2026-10-12T...Z",
  "meetingId": "...",
  "payload": {
    "text": "Xin chào cuộc họp",
    "segments": [],
    "durationSeconds": 3.0,
    "isFinal": false
  }
}
```

Đọc preview bền qua REST:

```text
GET /api/v1/meetings/{meetingId}/transcript/preview
```

Response gồm `meetingId`, `revision`, `status`, `text`, `segments` (mốc thời gian tuyệt đối và speaker chưa xác định), `source` (`recording` hoặc batch), `isFinal` và `endSeconds`. `isFinal` biểu thị text đã chốt trong nguồn tương ứng; với PCM v2 còn phải kiểm tra `coverageComplete`. Resource này giữ bản ghi trực tiếp; transcript chính thức vẫn ở `GET /transcript`. API hiện có `connected`, `audio.ack`, `transcript.partial`, `transcript.finalized`, `realtime.error` và `transcript.preview` từ `MeetingEventHub`. Client legacy gửi container WebM độc lập khoảng 8 giây; client mới dùng PCM streaming v2 mô tả ở mục 9. Preview legacy chưa chứng minh đủ coverage để bỏ qua batch. `transcript_retract`, sequence reconciliation và authenticated WebSocket vẫn planned.

## 7. NoteChat SSE contract hiện tại

Request:

```text
GET /api/v1/meetings/{meetingId}/chat/stream?question=...&limit=6
```

Event thực tế:

```text
event: message.start
data: {"meetingId":"..."}

event: message.delta
data: {"text":"Dựa trên bản ghi ... "}

event: citation
data: {"sourceId":"s5","text":"...","startTime":79,"endTime":103}

event: message.done
data: {"done":true}
```

Implementation hiện xếp hạng lexical trên utterance và stream câu trả lời đã tạo từ citation. LLM RAG, citation validator riêng, UTF-8 decoder custom và auto-continue là phần mở rộng phía sau.

## 8. Error và concurrency

API hiện chủ yếu trả FastAPI `detail` dạng string/object, cùng các HTTP status `401`, `404`, `409`, `415`, `422`, `503`. Các mã error thống nhất như `FORBIDDEN_ORGANIZATION`, `EVIDENCE_INVALID`, `PROVIDER_UNAVAILABLE` và `PIPELINE_FAILED` là mục tiêu tài liệu, chưa phải envelope bắt buộc trên mọi route.

Idempotency key, optimistic concurrency, durable event replay qua PostgreSQL và cross-instance fan-out chưa được triển khai đầy đủ. Không được viết client production dựa trên các tính năng này trước khi có implementation và test contract.

## 9. Ghi âm PCM streaming v2

Đường mới dùng API ASR streaming thực sự, tách khỏi route preview WebM legacy:

```text
WS /api/v1/meetings/{meetingId}/recording/stream
GET /api/v1/system/ai-capabilities
```

Capability `realtime` có `available`, `protocolVersion: 2`, `supportsPartials` và `frameMs: 100`. Chỉ khởi tạo streaming khi capability khả dụng; không suy ra từ tên model batch.

Browser gửi handshake trước binary audio:

```json
{
  "type": "session.start",
  "protocolVersion": 2,
  "sessionId": "a-uuid-generated-for-this-recording",
  "revision": 1,
  "encoding": "pcm_s16le",
  "sampleRate": 16000,
  "channels": 1
}
```

API kiểm tra Origin, trạng thái `RECORDING`, revision và session owner; trả `session.ready` sau khi provider sẵn sàng. Payload ready là snapshot gồm session/revision/cursor, sequence cuối đã nhận, tổng sample, segments và trạng thái finalize. Snapshot cuối đã lưu trong DB trước khi phát sự kiện final. Credential chỉ ở server.

Mỗi binary frame chứa header 12 byte little-endian (`uint32 sequence`, `uint32 startSample`, `uint32 sampleCount`) rồi `sampleCount * 2` byte PCM16 mono. Client hiện gửi 1.600 sample/frame (100 ms); server chấp nhận 1–3.200 sample để flush frame ngắn cuối. Sequence bắt đầu từ 1; startSample bắt đầu từ 0. Frame mới phải nối liên tục, không bỏ silence khỏi timeline.

| Event                                | Ý nghĩa                                                                                               |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------- |
| `session.ready` / `session.snapshot` | Snapshot đầy đủ để khởi tạo hoặc bắt kịp một subscriber chậm.                                         |
| `audio.ack`                          | Sequence/sample count API đã gửi tới provider; không đồng nghĩa ASR đã final.                         |
| `transcript.partial`                 | Payload `segment`; upsert theo sourceId và segmentRevision, thay giả thuyết đang nói.                 |
| `transcript.segment.final`           | Text final đã lưu bền vững; cùng sourceId với partial, không append bản sao.                          |
| `session.rotated`                    | Đã drain provider cũ và chuyển sang provider mới; sample timeline không reset.                        |
| `session.finalized`                  | Payload snapshot có `isFinal` và `coverageComplete`; chỉ true nếu đã nhận đủ frame và chốt được tail. |
| `session.error` / `session.replaced` | Đã mất khả năng tiếp tục hoặc owner cũ bị thay; browser giữ bản thu để hoàn thiện sau dừng.           |

Event v2 có `eventType`, `sessionId`, `pipelineRevision`, `cursor` tăng dần và `payload`. Source ID dùng `s1`, `s2`, ... từ đầu để giữ ID khi worker gắn nhãn speaker. Nếu provider không trả offset, segment có `timestampSource: capture_approximate`; không coi đó là timestamp từng từ.

Stop control:

```json
{ "type": "session.stop", "lastSequence": 210, "lastSample": 336000 }
```

API so khớp sequence/sample, gửi EOS tới provider và chờ final có giới hạn. Không tự đổi partial thành final khi timeout. Client chỉ dispatch hậu xử lý sau khi audio gốc upload xong và stream đã đóng/drain hoặc trả trạng thái incomplete.

Reconnect dùng lại session ID và handshake; server trả watermark để client gửi lại các frame chưa nhận. Frame trùng không được nhận dạng hai lần. Provider được giữ trong grace period; socket cũ bị fence khi owner mới nối lại. Client giới hạn audio chưa ack khoảng 5 giây và chuyển sang lưu file khi vượt ngưỡng. Subscriber chậm nhận snapshot mới thay vì làm block audio sender. Checkpoint có guard revision/cursor để kết quả cũ hoặc preview legacy không ghi đè v2.

`GET /transcript/preview` vẫn là nguồn snapshot bền vững. V2 dùng `isFinal=true` cho text toàn phiên đã chốt, độc lập với việc diarization/summary đã hoàn tất. Worker chỉ reuse snapshot v2 đã finalize và đủ coverage; phiên incomplete tạo revision phục hồi, giữ checkpoint cũ và xử lý file. API restart không được giả định đã resume ngữ cảnh provider. Cross-process session fan-out và full event-log replay chưa nằm trong pilot một API process.
