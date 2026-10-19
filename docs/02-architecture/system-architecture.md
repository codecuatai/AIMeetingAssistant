# Kiến trúc hệ thống

## 1. Vị trí kiến trúc

Baseline là modular monolith cho API kết hợp asynchronous worker pool. Đây là hình dạng production đầu tiên phù hợp: sản phẩm có team nhỏ, nhiều invariant cross-domain và hai profile latency khác nhau. Chúng ta giữ boundary chặt trong code và deployment, nhưng tránh distributed transaction giữa các microservice bị tách quá sớm.

![Kiến trúc Runtime tổng thể: Modular Monolith và Async Worker Pool](../asset/system-architecture-overview.png)

```text
Browser
  ├─ HTTPS REST       ───────────────┐
  ├─ WebSocket WebM chunks / events ┤
  └─ SSE NoteChat / progress ───────┤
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

`apps/web` phụ trách browser permission, MediaRecorder capture, transport client, workspace nhiều tab, human review và evidence navigation. Realtime hiện gửi buffer WebM ngắn qua WebSocket; browser trộn Mic/System Audio bằng Web Audio API. Waveform hiện là UI seek có các thanh minh họa; peaks asset đã được worker tạo nhưng chưa được nối vào WaveSurfer. Frontend không được chứa quyết định domain như item có phải FINAL hay có thể suy ra assignee hay không.

### API và orchestration

`services/api` phụ trách JWT identity endpoints, request validation, meeting lifecycle, upload session, WebSocket/SSE session, state transition, domain rule, evidence validation và persistence adapter. JWT chưa được áp dụng đầy đủ cho meeting resource/tenant authorization. API không chạy inference nặng GPU trong request handler.

### Worker và AI provider

`services/worker` phụ trách công việc có thể retry: FFmpeg, peak, VAD, ASR, diarization, translation, extraction, verification và render export. Provider implementation là adapter phía sau interface để cùng một pipeline có thể chọn cloud, local GPU hoặc stub trong test.

### Orchestration contract cho recording batch

Sau khi browser upload thành công `ORIGINAL_MEDIA`, worker giữ thứ tự bắt buộc:

```text
process_media → process_speech → transcript ready
```

`process_media` lưu từng audio artifact sau mỗi bước FFmpeg; vì vậy giao diện có thể phát bản gốc hoặc artifact gần nhất trong khi bước tiếp theo đang chạy. `process_speech` chỉ bắt đầu sau khi audio normalization hoàn tất và tạo transcript/speaker alignment.

Khi transcript đã có, worker tạo một Celery chord gồm hai nhánh độc lập:

```text
extract_meeting (summary + action items + decisions)
index_rag       (Hỏi đáp)
              \        /
               finalize_pipeline
```

Meeting chỉ chuyển sang `VERIFIED_READY` sau khi cả hai nhánh hoàn tất. Như vậy thời gian chờ RAG không chặn việc hiển thị summary đã được lưu, và trạng thái từng tab không bị đánh đồng với trạng thái lưu audio.

### Lưu trữ bền vững

- PostgreSQL: tenant, meeting, utterance, speaker, decision, action item, evidence, audit event và pipeline state.
- pgvector: transcript chunk và về sau là cross-meeting retrieval. Retrieval bị giới hạn theo organization và quyền meeting.
- S3-compatible storage: media gốc, WAV đã normalize, peak và export. Local dùng LocalStack hoặc memory backend; production có thể dùng MinIO/S3. Voice-sample lifecycle chưa hoàn chỉnh. Không lưu binary lớn trong PostgreSQL.
- Redis: queue tạm thời, progress fan-out, idempotency lock và realtime buffer giới hạn. Redis không phải source of truth.

### Ma trận ownership công nghệ

| --- | --- | --- | --- |
| Lớp | Công nghệ trong repository | Trách nhiệm production | Trạng thái hiện tại |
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

Input realtime kết hợp `getUserMedia()` và `getDisplayMedia()` khi browser cung cấp system audio, sau đó trộn vào `MediaRecorder` WebM. Client gửi các chunk khoảng 1.5 giây cùng metadata duration; API tạm thời tích lũy buffer và gọi OpenAI-compatible/Groq transcription. Input offline đi qua kiểm tra Magic Bytes, FFmpeg normalization và tạo `peaks.json`.

EchoGate và TranscriptEcho hiện là deterministic primitives có threshold mặc định 0.60 và được test độc lập. Chúng chưa được nối thành bước suppression runtime đầy đủ trong `PipelineRunner`; vì vậy không được mô tả là đã loại bỏ echo trong production.

### Stage 2 — ASR hai đường

- Realtime path hiện tại: WebSocket nhận buffer WebM, API gọi Groq/OpenAI-compatible `/audio/transcriptions` và phát partial/final event.
- Batch path hiện tại: sidecar ASR hoặc Groq/OpenAI-compatible ASR sau normalization; worker có năm text filters nhưng hiện truyền glossary rỗng nếu không có caller cung cấp glossary.

Batch output đi qua năm deterministic filter: normalize thuật ngữ, phát hiện lặp, loại speech-rate không hợp lý, loại hallucination signature đã biết và deduplicate boundary. Filter phát reason code để researcher đo được shield nào đóng góp vào chất lượng.

### Stage 3 — diarization, alignment và HITL

Provider diarization hiện tại là energy-based fallback tạo `SPEAKER_00` cho mỗi voice span; majority-overlap alignment đã có. Pyannote, sequential VRAM management, voice sample 3–5 giây và thao tác đổi tên speaker chưa được nối vào runtime/UI.

### Stage 4 — extraction và verification deterministic

API gán alias compact local theo meeting `s1..sN` cho utterance đã persist. Extractor chỉ nhận transcript đã normalize và structured schema. Extractor phải trả source ID và exact quote, nhưng không được trả timestamp đáng tin cậy. Verifier phân loại output theo hướng thận trọng; `validate_summary_with()` kiểm tra alias và quote, sau đó hydrate timestamp từ PostgreSQL. Item không hợp lệ bị từ chối và lưu trong verification log nội bộ.

### Stage 5 — output tương tác

Output đã verify cung cấp dữ liệu cho transcript, decision, action item, late-joiner text và NoteChat citation. LiveAssistant, voice-sample HITL và speaker rename chưa hoàn chỉnh. Seek hiện dùng source ID để lấy timestamp từ transcript đã tải; UI có audio player và click-to-seek cơ bản.

## 4. Hành vi realtime và offline

| Phạm vi | Realtime | Offline audit |
| --- | --- | --- |
| Transport | WebSocket JSON metadata + binary WebM và event | Multipart upload + job polling/SSE |
| Mục tiêu latency | Transcript < 1.5 s, translation < 2.5 s | Meeting 60 phút, mục tiêu xử lý trong 6–8 phút |
| ASR | Streaming provider | Local batch hoặc cloud fallback |
| Recovery | browser queue giới hạn + reconnect exponential | durable job checkpoint và retry |
| Output | segment provisional, sau đó summary đã verify khi stop | summary đã verify sau khi pipeline hoàn tất |

Realtime transcript segment được xác định rõ là provisional. Implementation hiện phát `transcript.partial` và `transcript.finalized` trong event envelope; cơ chế `transcript_retract` chưa được nối vào runtime.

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

Runtime hiện tại phát event qua `MeetingEventHub` trong process và WebSocket/SSE adapter. Các event đang được code sử dụng là:

```text
meeting.created
meeting.recording.started
meeting.upload.received
meeting.upload.completed
pipeline.stage_started
pipeline.stage_completed
transcript.partial
transcript.finalized
summary.verified
review.action.confirmed
export.completed
realtime.error
```

Envelope thực tế dùng `eventId`, `eventType`, `occurredAt`, `meetingId`, `pipelineRevision`, `traceId` và `payload`; `organization_id` chưa được đưa vào mọi event runtime. `transcript_retract` và `speaker.renamed` vẫn là event tương thích thuộc target model, chưa có producer trong baseline hiện tại. Redis pub/sub, durable outbox và consumer idempotency theo `eventId` là phần hardening cần hoàn thiện.

## 7. Chiến lược lỗi và retry

- Chỉ retry job khi gặp lỗi tạm thời. Media không hợp lệ, model output không hợp lệ và policy denial là lỗi kết thúc với error code dễ hiểu.
- Mỗi stage ghi checkpoint trước khi phát completion.
- Retry dùng idempotency key `(meeting_id, pipeline_revision, stage)`.
- Cloud provider failure chỉ được fallback về local hoặc provider khác đã cấu hình khi privacy policy cho phép.
- OOM kích hoạt việc load model tuần tự và profile ít memory hơn; không được âm thầm bỏ meeting.
- Client reconnect replay progress từ event cursor cuối; server không dựa vào WebSocket đang mở như durable state.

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
