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

`apps/web` phụ trách browser permission, MediaRecorder capture, transport client, workspace nhiều tab, human review và evidence navigation. UI giữ WebM chunk trong browser, ghép thành file rồi upload khi dừng. Khi capability realtime khả dụng, AudioWorklet đồng thời gửi PCM qua WebSocket v2 để hiện chữ trong lúc ghi; nếu không, UI dùng WebM preview theo đoạn qua WebSocket legacy. Browser trộn Mic/System Audio bằng Web Audio API. Waveform hiện là UI seek có các thanh minh họa; peaks asset đã được worker tạo nhưng chưa được nối vào WaveSurfer. Frontend không được chứa quyết định domain như item có phải FINAL hay có thể suy ra assignee hay không.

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

| Lớp              | Công nghệ trong repository                                                                                    | Trách nhiệm production                                  | Trạng thái hiện tại                                                 |
| ---------------- | ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- | ------------------------------------------------------------------- |
| Web              | Next.js 15, React 19, TypeScript                                                                              | capture, workspace, evidence seek, review UI            | workspace, API client, fixture fallback và realtime recording đã có |
| API              | FastAPI, Pydantic v2, Uvicorn                                                                                 | HTTP contract, lifecycle, identity, evidence validation | route và local vertical slice đã có; tenant guard còn thiếu         |
| Worker           | Celery, Redis broker boundary, Python 3.12                                                                    | pipeline media và AI có thể retry                       | pipeline local, checkpoint và provider adapters đã có               |
| Audio/media      | FFmpeg, MediaRecorder, AudioWorklet PCM, waveform/EchoGate primitives                                         | normalize, inspect, tạo peak, xử lý echo                | FFmpeg/peaks/AudioWorklet đã có; echo suppression runtime chưa có   |
| Speech           | Gemini Live PCM v2, Gemini batch, Faster-Whisper local, Groq/OpenAI-compatible, sidecar và transcript filters | transcript tiếng Việt/code-switched                     | adapter/filter và streaming v2 đã có; Soniox chưa có                |
| Speaker          | energy, Pyannote, Nemotron và overlap alignment                                                               | speaker turn, label và HITL sample                      | provider/alignment đã có; voice-sample HITL chưa có                 |
| Intelligence/RAG | heuristic/Gemini-compatible extraction, grounding, chunking, hashing embeddings                               | summary có grounding và cited NoteChat                  | local path đã có; multi-agent/quality evaluation còn partial        |
| Persistence      | PostgreSQL 16 + pgvector, LocalStack S3-compatible, memory adapters                                           | record, vector, media và export bền vững                | Compose path đã có; native mặc định dùng memory                     |

## 3. Pipeline năm giai đoạn

![Pipeline xử lý AI và âm thanh 5 giai đoạn](../asset/five-stage-ai-pipeline.png)

### Stage 1 — ingestion và echo shield

UI ghi âm kết hợp `getUserMedia()` và `getDisplayMedia()` khi browser cung cấp system audio, sau đó trộn vào `MediaRecorder` WebM. Client tạo các chunk khoảng 1,5 giây trong bộ nhớ browser, ghép thành file và upload sau khi dừng. Khi Gemini Live khả dụng, AudioWorklet gửi PCM16 mono 16 kHz theo frame 100 ms qua `/recording/stream`; đường dự phòng gửi cửa sổ WebM khoảng 8 giây qua `/stream`. File upload đi qua kiểm tra Magic Bytes, FFmpeg normalization và tạo `peaks.json`.

EchoGate và TranscriptEcho hiện là deterministic primitives có threshold mặc định 0.60 và được test độc lập. Chúng chưa được nối thành bước suppression runtime đầy đủ trong `PipelineRunner`; vì vậy không được mô tả là đã loại bỏ echo trong production.

### Stage 2 — ASR trực tiếp và ASR file

- PCM streaming v2: API giữ phiên Gemini Live, phát partial/final và lưu checkpoint. UI dùng đường này khi `realtime.available=true`; speaker vẫn được xác định sau khi dừng.
- WebM preview legacy: UI dùng khi streaming không khả dụng. API nhận cửa sổ WebM độc lập và nhận dạng từng đoạn; preview này không đủ điều kiện để worker bỏ ASR batch.
- ASR file: sau normalization, worker dùng provider theo `AI_MODE`. Worker chỉ tái sử dụng checkpoint v2 đã finalize, đủ coverage và toàn bộ segment final; trường hợp khác nhận dạng lại từ file. Batch có năm text filters và hiện truyền glossary rỗng từ `PipelineRunner`.

Batch output đi qua năm deterministic filter: normalize thuật ngữ, phát hiện lặp, loại speech-rate không hợp lý, loại hallucination signature đã biết và deduplicate boundary. Filter phát reason code để researcher đo được shield nào đóng góp vào chất lượng.

### Stage 3 — diarization, alignment và HITL

Provider diarization chọn theo `AI_MODE`: Gemini API hoặc energy/Pyannote/Nemotron local; energy chỉ tạo một nhãn giọng. Majority-overlap alignment, retry và gộp nhãn thủ công đã có. Sequential VRAM management, voice sample 3–5 giây và thao tác đổi tên speaker thật chưa được nối đầy đủ vào runtime/UI.

### Stage 4 — extraction và verification deterministic

Alias `s1..sN` là cục bộ theo meeting; API vertical slice nhận alias trong request, còn worker lấy alias từ ASR segment và lưu utterance. Extractor nhận transcript đã normalize và tạo candidate. API `validate_summary_with()` từ chối source ID không tồn tại, kiểm tra quote và hydrate timestamp từ utterance trong request. Worker `GroundingVerifier` cũng kiểm tra quote và hydrate timestamp từ segment đã align, nhưng hiện chỉ yêu cầu ít nhất một source ID tồn tại: item có thêm source ID không tồn tại vẫn có thể được chấp nhận. Hai đường validation cần được đồng bộ trước khi khẳng định mọi source trong output đều hợp lệ.

### Stage 5 — output tương tác

Output đã verify cung cấp dữ liệu cho transcript, decision, action item, late-joiner text và NoteChat citation. LiveAssistant, voice-sample HITL và speaker rename chưa hoàn chỉnh. Seek hiện dùng source ID để lấy timestamp từ transcript đã tải; UI có audio player và click-to-seek cơ bản.

## 4. Hành vi ghi âm và upload file

| Phạm vi                      | Ghi âm trong browser                                                                                                         | Upload file có sẵn                                                  |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Transport hiện dùng trong UI | MediaRecorder giữ file gốc; AudioWorklet → PCM WebSocket v2 khi khả dụng, hoặc WebM preview legacy; upload file sau khi dừng | Multipart upload → poll trạng thái                                  |
| Mục tiêu PRD chưa nghiệm thu | Transcript < 1,5 s đã có pilot ngắn; translation < 2,5 s chưa đo                                                             | Meeting 60 phút, mục tiêu xử lý trong 6–8 phút chưa đo              |
| ASR                          | Gemini Live khi khả dụng; worker dùng lại checkpoint v2 hoàn chỉnh hoặc nhận dạng file bằng provider theo `AI_MODE`          | Worker nhận dạng file bằng provider theo `AI_MODE`                  |
| Recovery                     | IndexedDB lưu các chunk đã checkpoint; v2 reconnect/replay frame chưa ack trong giới hạn, phiên incomplete xử lý lại từ file | checkpoint stage và Celery retry                                    |
| Output                       | chữ tạm/chốt hiện khi ghi; speaker, summary và RAG hoàn thiện sau khi dừng                                                   | summary sau pipeline; API có thể lưu summary trước khi RAG hoàn tất |

UI hiển thị `transcript.partial` và `transcript.segment.final` của v2 trong lúc ghi âm. Source ID được giữ khi worker gắn nhãn speaker. Nếu provider live lỗi, UI giữ bản thu để xử lý sau khi dừng; phiên live không tự chuyển sang provider local. `transcript_retract` chưa được nối vào runtime. Xem [báo cáo pilot](../report/pcm-streaming-implementation-2026-10-30.md) và [protocol v2](../04-api/api-contract.md#9-ghi-âm-pcm-streaming-v2).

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
- `AI_MODE=auto` chuyển từng bước batch sang local khi API trả lỗi quota 429/402; lỗi cloud khác không kích hoạt fallback. Gemini Live v2 chưa chuyển phiên đang ghi sang local khi lỗi; bản thu gốc được xử lý sau khi dừng.
- Worker hiện ghi `FAILED` khi stage lỗi; chính sách xử lý OOM bằng model profile khác và load tuần tự chưa được nối vào runtime.
- API có endpoint replay tối đa 100 event trong bộ nhớ theo `after_event_id`. WebSocket client có reconnect và queue message nhưng chưa tự gọi endpoint replay; event hub chưa phải durable state.

## 8. Ngân sách latency

| Luồng                                     | Ngân sách                                      | Điểm đo                                                         |
| ----------------------------------------- | ---------------------------------------------- | --------------------------------------------------------------- |
| Từ PCM capture tới transcript provisional | < 1,5 s (target, chưa nghiệm thu đa điều kiện) | browser capture → event/DOM; pilot ngắn đã đo trong báo cáo PCM |
| Translation segment đã hoàn tất           | < 2.5 s                                        | final segment → translation event                               |
| Render peak                               | < 100 ms                                       | JSON loaded → waveform painted                                  |
| Seek evidence                             | < 50 ms                                        | click → player seek + row focus                                 |
| Token đầu tiên của NoteChat               | mục tiêu product < 2 s                         | request accepted → first SSE data                               |

## 9. Khả năng quan sát

**Target vận hành:** structured JSON log, OpenTelemetry trace và metric với `organization_id` được bỏ qua hoặc hash trong metric label. Metric tối thiểu gồm stage duration, queue age, provider latency, retry count, duplicate suppression count, hallucination rejection count, unassigned-task count, WebSocket reconnect, SSE disconnect, GPU memory high-water mark và export failure. Hiện observability wiring đầy đủ chưa hoàn thiện; pipeline state/event có nhưng chưa phải bộ monitoring production.
