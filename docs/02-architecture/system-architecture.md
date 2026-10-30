# Kiến trúc hệ thống

Tài liệu này mô tả runtime, pipeline, provider port và cách xử lý lỗi. Đọc [sơ đồ runtime](#2-các-lớp-runtime) trước, sau đó đến [pipeline](#3-pipeline-năm-giai-đoạn), [event](#6-mô-hình-event) và [retry](#7-chiến-lược-lỗi-và-retry). Trạng thái tính năng thực tế được cập nhật ở [hướng dẫn bắt đầu](../00-getting-started.md#2-trạng-thái-hiện-tại).

## 1. Vị trí kiến trúc

Baseline là modular monolith cho API kết hợp asynchronous worker pool. Đây là hình dạng kiến trúc dự kiến cho bản triển khai đầu tiên: sản phẩm có team nhỏ, nhiều invariant cross-domain và hai profile latency khác nhau. Mỗi doanh nghiệp sẽ có một stack và dữ liệu riêng theo [mô hình tự host](../07-operations/self-hosted-deployment.md); Compose trong repo hiện chỉ dành cho phát triển. Chúng ta giữ boundary chặt trong code và deployment, nhưng tránh distributed transaction giữa các microservice bị tách quá sớm.

![Kiến trúc Runtime tổng thể: Modular Monolith và Async Worker Pool](../asset/system-architecture-overview.png)

```text
Browser
  ├─ HTTPS REST       ───────────────┐
  ├─ Upload WebM sau khi dừng ───────┤
  ├─ WebSocket transcription (API) ─┤
  └─ SSE NoteChat ───────────────────┤
                                      ▼
                               FastAPI API
                         auth · meetings · review
                                      │
                         Redis queue + in-process events
                                      │
                                      ▼
                    Celery workers / provider adapters
          media → speech → diarization → extraction → verification
                    │                         │
                    ▼                         ▼
             LocalStack S3 / S3      PostgreSQL 16 + pgvector
```

Repository hiện triển khai mô hình này dưới dạng modular monolith/API kết hợp worker boundary. Local API vertical slice cố ý synchronous và deterministic: nhận utterance đã normalize cùng kết quả extraction candidate, chạy evidence verification và trả về summary contract có version. Folder worker và provider port là các seam để thay input này bằng job media/ASR/diarization/LLM/RAG.

## 2. Các lớp runtime

### Tầng hiển thị web

`apps/web` phụ trách browser permission, MediaRecorder capture, transport client, workspace nhiều tab, human review và evidence navigation. UI hiện giữ WebM chunk trong browser, ghép thành file rồi upload khi dừng; nó không gửi chunk tới WebSocket transcription của API. Browser trộn Mic/System Audio bằng Web Audio API. Waveform hiện là UI seek có các thanh minh họa; peaks asset đã được worker tạo nhưng chưa được nối vào WaveSurfer. Frontend không được chứa quyết định domain như item có phải FINAL hay có thể suy ra assignee hay không.

### API và orchestration

`services/api` phụ trách JWT identity endpoints, request validation, meeting lifecycle, upload session, WebSocket/SSE session, state transition, domain rule, evidence validation và persistence adapter. JWT chưa được áp dụng đầy đủ cho meeting resource/tenant authorization. API không chạy inference nặng GPU trong request handler.

### Worker và AI provider

`services/worker` phụ trách công việc có thể retry: FFmpeg, peak, VAD, ASR, diarization, translation, extraction, verification và render export. Provider implementation là adapter phía sau interface để cùng một pipeline có thể chọn cloud, local GPU hoặc stub trong test.

### Orchestration contract cho recording batch

Sau khi browser upload thành công `ORIGINAL_MEDIA`, worker giữ thứ tự bắt buộc:

```text
process_media → process_speech → transcript ready
```

`process_media` lưu từng audio artifact sau mỗi bước FFmpeg; API có thể trả asset đã tạo trong khi pipeline tiếp tục chạy. UI hiện poll trạng thái meeting nhưng chỉ tải lại transcript và asset đầy đủ khi pipeline kết thúc hoặc người dùng kích hoạt tải lại. `process_speech` chỉ bắt đầu sau khi audio normalization hoàn tất và tạo transcript/speaker alignment.

Khi transcript đã có, worker tạo một Celery chord gồm hai nhánh độc lập:

```text
extract_meeting (summary + action items + decisions)
index_rag       (Hỏi đáp)
              \        /
               finalize_pipeline
```

Meeting chỉ chuyển sang `VERIFIED_READY` sau khi cả hai nhánh hoàn tất. API lưu summary ngay khi nhánh extraction xong, dù RAG vẫn đang chạy; UI hiện chưa tự tải lại summary ở thời điểm đó vì chỉ poll trạng thái meeting trong lúc xử lý.

### Lưu trữ bền vững

- PostgreSQL: tenant, meeting, utterance, speaker, decision, action item, evidence, audit event và pipeline state.
- pgvector: transcript chunk và về sau là cross-meeting retrieval. Query vector hiện lọc theo `meeting_id`; organization/actor authorization chưa được enforcement trên retrieval path.
- S3-compatible storage: media gốc, WAV đã normalize, peak và export. Local dùng LocalStack hoặc memory backend; production có thể dùng MinIO/S3. Voice-sample lifecycle chưa hoàn chỉnh. Không lưu binary lớn trong PostgreSQL.
- Redis: queue tạm thời, progress fan-out, idempotency lock và realtime buffer giới hạn. Redis không phải source of truth.

### Ma trận ownership công nghệ

| Lớp | Công nghệ trong repository | Trách nhiệm production | Trạng thái hiện tại |
| --- | --- | --- | --- |
| Web | Next.js 15, React 19, TypeScript | capture, workspace, evidence seek, review UI | workspace, API client, fixture fallback và realtime recording đã có |
| API | FastAPI, Pydantic v2, Uvicorn | HTTP contract, lifecycle, identity, evidence validation | route và local vertical slice đã có; tenant guard còn thiếu |
| Worker | Celery, Redis broker boundary, Python 3.12 | pipeline media và AI có thể retry | pipeline local, checkpoint và provider adapters đã có |
| Audio/media | FFmpeg, MediaRecorder, waveform/EchoGate primitives | normalize, inspect, tạo peak, xử lý echo | FFmpeg/peaks đã có; echo runtime và AudioWorklet chưa có |
| Speech | Faster-Whisper local mặc định, Groq/OpenAI-compatible batch ASR, sidecar và transcript filters | transcript tiếng Việt/code-switched | adapter/filter đã có; Soniox chưa có |
| Speaker | energy diarization và overlap alignment | speaker turn, label và HITL sample | energy fallback/alignment đã có; voice-sample HITL chưa có |
| Intelligence/RAG | heuristic/Gemini-compatible extraction, grounding, chunking, hashing embeddings | summary có grounding và cited NoteChat | local path đã có; multi-agent/quality evaluation còn partial |
| Persistence | PostgreSQL 16 + pgvector, LocalStack S3-compatible, memory adapters | record, vector, media và export bền vững | Compose path đã có; native mặc định dùng memory |

## 3. Pipeline năm giai đoạn

![Pipeline xử lý AI và âm thanh 5 giai đoạn](../asset/five-stage-ai-pipeline.png)

### Stage 1 — ingestion và echo shield

UI ghi âm kết hợp `getUserMedia()` và `getDisplayMedia()` khi browser cung cấp system audio, sau đó trộn vào `MediaRecorder` WebM. Client tạo các chunk khoảng 1.5 giây trong bộ nhớ browser, ghép thành file và upload sau khi dừng. API có WebSocket transcription riêng: nếu client gọi route này, API tích lũy buffer WebM và gọi OpenAI-compatible/Groq transcription. File upload đi qua kiểm tra Magic Bytes, FFmpeg normalization và tạo `peaks.json`.

EchoGate và TranscriptEcho hiện là deterministic primitives có threshold mặc định 0.60 và được test độc lập. Chúng chưa được nối thành bước suppression runtime đầy đủ trong `PipelineRunner`; vì vậy không được mô tả là đã loại bỏ echo trong production.

### Stage 2 — ASR hai đường

- WebSocket backend hiện tại: route nhận buffer WebM, API gọi Groq/OpenAI-compatible `/audio/transcriptions` và phát partial/final event; UI ghi âm hiện không sử dụng route này.
- Batch path được UI sử dụng: Faster-Whisper local mặc định, hoặc sidecar/Groq/OpenAI-compatible ASR sau normalization; worker có năm text filters và hiện truyền glossary rỗng từ `PipelineRunner`.

Batch output đi qua năm deterministic filter: normalize thuật ngữ, phát hiện lặp, loại speech-rate không hợp lý, loại hallucination signature đã biết và deduplicate boundary. Filter phát reason code để researcher đo được shield nào đóng góp vào chất lượng.

### Stage 3 — diarization, alignment và HITL

Provider diarization hiện tại là energy-based fallback tạo `SPEAKER_00` cho mỗi voice span; majority-overlap alignment đã có. Pyannote, sequential VRAM management, voice sample 3–5 giây và thao tác đổi tên speaker chưa được nối vào runtime/UI.

### Stage 4 — extraction và verification deterministic

Alias `s1..sN` là cục bộ theo meeting; API vertical slice nhận alias trong request, còn worker lấy alias từ ASR segment và lưu utterance. Extractor nhận transcript đã normalize và tạo candidate. API `validate_summary_with()` từ chối source ID không tồn tại, kiểm tra quote và hydrate timestamp từ utterance trong request. Worker `GroundingVerifier` cũng kiểm tra quote và hydrate timestamp từ segment đã align, nhưng hiện chỉ yêu cầu ít nhất một source ID tồn tại: item có thêm source ID không tồn tại vẫn có thể được chấp nhận. Hai đường validation cần được đồng bộ trước khi khẳng định mọi source trong output đều hợp lệ.

### Stage 5 — output tương tác

Output đã verify cung cấp dữ liệu cho transcript, decision, action item, late-joiner text và NoteChat citation. LiveAssistant, voice-sample HITL và speaker rename chưa hoàn chỉnh. Seek hiện dùng source ID để lấy timestamp từ transcript đã tải; UI có audio player và click-to-seek cơ bản.

## 4. Hành vi ghi âm và upload file

| Phạm vi | Ghi âm trong browser | Upload file có sẵn |
| --- | --- | --- |
| Transport hiện dùng trong UI | MediaRecorder → upload file sau khi dừng → poll trạng thái | Multipart upload → poll trạng thái |
| Mục tiêu PRD chưa đo | Transcript < 1.5 s và translation < 2.5 s thuộc đường live streaming tương lai, chưa áp dụng cho UI batch hiện tại | Meeting 60 phút, mục tiêu xử lý trong 6–8 phút |
| ASR | Worker batch sau upload; WebSocket buffer transcription có ở API nhưng UI không gọi | Faster-Whisper local mặc định hoặc provider adapter |
| Recovery | UI giữ file trong browser tới khi upload; chưa có cơ chế queue/reconnect cho live ASR | checkpoint stage và Celery retry |
| Output | bản ghi được xử lý sau khi dừng và upload | summary sau pipeline; API có thể lưu summary trước khi RAG hoàn tất |

WebSocket backend có thể phát `transcript.partial` và `transcript.finalized` trong event envelope nếu có client gửi chunk. UI hiện không hiển thị transcript provisional trong lúc ghi âm; `transcript_retract` chưa được nối vào runtime.

## 5. Provider port

Các interface sau được quy hoạch dưới `services/worker` hoặc một Python package dùng chung:

```text
AudioNormalizer.normalize(asset) -> NormalizedAudio
WaveformBuilder.build(audio) -> PeaksAsset
StreamingAsr.transcribe(stream, glossary) -> AsyncIterator[TranscriptEvent]
BatchAsr.transcribe(audio, glossary) -> list[TranscriptSegment]
Diarizer.assign_speakers(audio) -> list[SpeakerTurn]
Translator.translate(segment, source_language, target_language) -> Translation
SummaryExtractor.extract(transcript, schema_version) -> UnverifiedSummary
SummaryVerifier.verify(summary, transcript) -> VerificationReport
Exporter.render(document, format) -> ExportAsset
```

Adapter được chọn bằng configuration. Checkpoint và output stage hiện được lưu qua `PipelineStateStore`; metadata model/provider version, prompt revision, glossary revision và hardware profile vẫn cần persist đầy đủ để tái lập kết quả production.

## 6. Mô hình event

API phát event qua `MeetingEventHub` trong process; worker ghi pipeline event vào state store và phát progress Redis riêng. Các tên event đang được code sử dụng gồm:

```text
meeting.created
meeting.recording.started
meeting.upload.received
meeting.upload.completed
pipeline.queued
pipeline.stage.started
pipeline.stage.completed
pipeline.failed
transcript.partial
transcript.finalized
summary.verified
review.action.confirmed
export.completed
realtime.error
```

Envelope của API event hub dùng `eventId`, `eventType`, `occurredAt`, `meetingId`, `pipelineRevision`, `traceId` và `payload`; `organization_id` chưa được đưa vào mọi event runtime. `transcript_retract` và `speaker.renamed` vẫn là event thuộc target model, chưa có producer. Worker phát progress qua Redis best-effort, nhưng API event hub chưa subscribe Redis để fan-out cross-process; durable outbox và consumer idempotency theo `eventId` cũng cần hoàn thiện.

## 7. Chiến lược lỗi và retry

- Celery task hiện cấu hình `autoretry_for = (Exception,)`, backoff và tối đa hai lần retry; chưa phân biệt lỗi tạm thời với lỗi không nên retry. Phân loại lỗi media/model/policy là việc cần hoàn thiện.
- Mỗi stage ghi checkpoint trước khi phát completion.
- Retry dùng idempotency key `(meeting_id, pipeline_revision, stage)`.
- Provider được chọn theo cấu hình; chưa có cơ chế tự động fallback theo privacy policy khi cloud provider lỗi.
- Worker hiện ghi `FAILED` khi stage lỗi; chính sách xử lý OOM bằng model profile khác và load tuần tự chưa được nối vào runtime.
- API có endpoint replay tối đa 100 event trong bộ nhớ theo `after_event_id`. WebSocket client có reconnect và queue message nhưng chưa tự gọi endpoint replay; event hub chưa phải durable state.

## 8. Ngân sách latency

| Luồng | Ngân sách | Điểm đo |
| --- | --- | --- |
| Từ WebM chunk tới transcript provisional | < 1.5 s | browser send → transcript event |
| Translation segment đã hoàn tất | < 2.5 s | final segment → translation event |
| Render peak | < 100 ms | JSON loaded → waveform painted |
| Seek evidence | < 50 ms | click → player seek + row focus |
| Token đầu tiên của NoteChat | mục tiêu product < 2 s | request accepted → first SSE data |

## 9. Khả năng quan sát

**Target vận hành:** structured JSON log, OpenTelemetry trace và metric với `organization_id` được bỏ qua hoặc hash trong metric label. Metric tối thiểu gồm stage duration, queue age, provider latency, retry count, duplicate suppression count, hallucination rejection count, unassigned-task count, WebSocket reconnect, SSE disconnect, GPU memory high-water mark và export failure. Hiện observability wiring đầy đủ chưa hoàn thiện; pipeline state/event có nhưng chưa phải bộ monitoring production.
