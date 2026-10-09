# Kiến trúc hệ thống

## 1. Vị trí kiến trúc

Baseline là modular monolith cho API kết hợp asynchronous worker pool. Đây là hình dạng production đầu tiên phù hợp: sản phẩm có team nhỏ, nhiều invariant cross-domain và hai profile latency khác nhau. Chúng ta giữ boundary chặt trong code và deployment, nhưng tránh distributed transaction giữa các microservice bị tách quá sớm.

![Kiến trúc Runtime tổng thể: Modular Monolith và Async Worker Pool](../asset/system-architecture-overview.png)

```text
Browser
  ├─ HTTPS REST       ───────────────┐
  ├─ WebSocket PCM / events ────────┤
  └─ SSE NoteChat / progress ───────┤
                                      ▼
                               FastAPI API
                         auth · meetings · review
                                      │
                         Redis queue + outbox events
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

`apps/web` phụ trách browser permission, AudioWorklet capture, transport client tự reconnect, render waveform, transcript virtualization, dual-column workspace, human review và evidence navigation có accessibility. Frontend không được chứa quyết định domain như item có phải FINAL hay có thể suy ra assignee hay không.

### API và orchestration

`services/api` phụ trách authentication, authorization, request validation, meeting lifecycle, upload session, quản lý WebSocket/SSE session, state transition, domain rule, evidence validation và persistence transaction. API publish durable job và progress event; không chạy inference nặng GPU trong request handler.

### Worker và AI provider

`services/worker` phụ trách công việc có thể retry: FFmpeg, peak, VAD, ASR, diarization, translation, extraction, verification và render export. Provider implementation là adapter phía sau interface để cùng một pipeline có thể chọn cloud, local GPU hoặc stub trong test.

### Lưu trữ bền vững

- PostgreSQL: tenant, meeting, utterance, speaker, decision, action item, evidence, audit event và pipeline state.
- pgvector: transcript chunk và về sau là cross-meeting retrieval. Retrieval bị giới hạn theo organization và quyền meeting.
- S3-compatible storage: media gốc, WAV đã normalize, peak, voice sample và export. Local dùng LocalStack; production dùng MinIO/S3. Không lưu binary lớn trong PostgreSQL.
- Redis: queue tạm thời, progress fan-out, idempotency lock và realtime buffer giới hạn. Redis không phải source of truth.

### Ma trận ownership công nghệ

| --- | --- | --- | --- |
| Lớp | Công nghệ trong repository | Trách nhiệm production | Trạng thái hiện tại |
| Web | Next.js 15, React 19, TypeScript | capture, workspace, evidence seek, review UI | shell và transport client đã triển khai |
| API | FastAPI, Pydantic v2, Uvicorn | HTTP contract, lifecycle, policy, evidence validation | local meeting vertical slice đã triển khai |
| Worker | Celery, Redis broker boundary, Python 3.12 | pipeline media và AI có thể retry | task/pipeline boundary và primitive deterministic đã triển khai |
| Audio/media | FFmpeg port, primitive waveform/EchoGate | normalize, inspect, suppress echo, tạo peak | port và processor deterministic nhỏ; chờ FFmpeg adapter |
| Speech | ASR provider port và transcript filter | transcript tiếng Việt/code-switched streaming/batch | filter và port đã có; chờ provider thật |
| Speaker | diarization port và overlap alignment | speaker turn, label và HITL sample | alignment và contract đã có; chờ diarizer thật |
| Intelligence/RAG | extractor/verifier port, chunking/retrieval port | summary có grounding, NoteChat, cross-meeting retrieval | verifier evidence và boundary; chờ model/vector adapter |
| Persistence | PostgreSQL 16 + pgvector, LocalStack S3-compatible ở local, MinIO/S3 ở production | record, vector, media và export bền vững | local compose/migration; API slice dùng in-memory adapter |

## 3. Pipeline năm giai đoạn

![Pipeline xử lý AI và âm thanh 5 giai đoạn](../asset/five-stage-ai-pipeline.png)

### Stage 1 — ingestion và echo shield

Input realtime kết hợp `getUserMedia()` và `getDisplayMedia()` khi browser cung cấp system audio. `AudioWorklet` phát 16 kHz mono PCM. Client giữ tối đa 25 packet trong bounded queue và lưu bản ghi fallback local khi mạng gián đoạn. Input offline đi qua kiểm tra Magic Bytes, FFmpeg normalization và tạo `peaks.json`.

EchoGate tính correlation theo frame trên cửa sổ RMS 20 ms. TranscriptEcho so sánh text mới với lịch sử transcript của system audio trong 15 giây. Cả hai threshold là configuration, không phải hằng số ẩn, và mọi lần suppression đều phải quan sát được.

### Stage 2 — ASR hai đường

- Streaming path: Soniox adapter qua WebSocket, glossary context và cắt segment ở 25 từ hoặc 10 giây.
- Batch path: Faster-Whisper Large-v3-Turbo int8 hoặc cloud fallback sau VAD.

Batch output đi qua năm deterministic filter: normalize thuật ngữ, phát hiện lặp, loại speech-rate không hợp lý, loại hallucination signature đã biết và deduplicate boundary. Filter phát reason code để researcher đo được shield nào đóng góp vào chất lượng.

### Stage 3 — diarization, alignment và HITL

Pyannote chạy trước Faster-Whisper trên local GPU và giải phóng VRAM giữa các model. Majority-Overlap Alignment ánh xạ mỗi utterance tới speaker có temporal overlap lớn nhất. Mỗi speaker ẩn danh nhận sample tốt nhất dài 3–5 giây. Host có thể đổi tên speaker; thao tác này cập nhật reference bằng speaker ID ổn định, không viết lại transcript text.

### Stage 4 — extraction và verification deterministic

API gán alias compact local theo meeting `s1..sN` cho utterance đã persist. Extractor chỉ nhận transcript đã normalize và structured schema. Extractor phải trả source ID và exact quote, nhưng không được trả timestamp đáng tin cậy. Verifier phân loại output theo hướng thận trọng; `validate_summary_with()` kiểm tra alias và quote, sau đó hydrate timestamp từ PostgreSQL. Item không hợp lệ bị từ chối và lưu trong verification log nội bộ.

### Stage 5 — output tương tác

Output đã verify cung cấp dữ liệu cho transcript, decision, action kanban, Late-Joiner Briefing, LiveAssistant và NoteChat. UI chỉ lưu source alias khi liên kết tới evidence. Seek command resolve alias thành timestamp do server cung cấp và focus vào utterance tương ứng.

## 4. Hành vi realtime và offline

| Phạm vi | Realtime | Offline audit |
| --- | --- | --- |
| Transport | WebSocket PCM và event | Multipart upload + job polling/SSE |
| Mục tiêu latency | Transcript < 1.5 s, translation < 2.5 s | Meeting 60 phút, mục tiêu xử lý trong 6–8 phút |
| ASR | Streaming provider | Local batch hoặc cloud fallback |
| Recovery | browser queue giới hạn + reconnect exponential | durable job checkpoint và retry |
| Output | segment provisional, sau đó summary đã verify khi stop | summary đã verify sau khi pipeline hoàn tất |

Realtime transcript segment được xác định rõ là provisional. Segment có thể bị retract hoặc thay bằng final segment; client phải key row bằng utterance ID ổn định và xử lý `transcript_retract` thay vì append duplicate.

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

Adapter được chọn bằng configuration và ghi vào metadata object `pipeline_run`. Kết quả production không thể tái lập nếu không persist model/provider version, prompt revision, glossary revision và hardware profile.

## 6. Mô hình event

Phiên bản đầu có thể dùng Redis pub/sub cho UI update tạm thời và audit event dựa trên PostgreSQL cho fact bền vững. Tên event ổn định và có version:

```text
meeting.created
meeting.recording_started
meeting.upload_received
pipeline.stage_started
pipeline.progress_updated
transcript.segment_finalized
transcript_retract
speaker.renamed
summary.proposed
summary.verified
review.action_confirmed
export.completed
pipeline.failed
```

Mỗi event chứa `event_id`, `occurred_at`, `organization_id`, `meeting_id`, `pipeline_revision`, `trace_id` và typed payload. Consumer phải idempotent theo `event_id`.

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
| Từ PCM packet tới transcript provisional | < 1.5 s | browser send → transcript event |
| Translation segment đã hoàn tất | < 2.5 s | final segment → translation event |
| Render peak | < 100 ms | JSON loaded → waveform painted |
| Seek evidence | < 50 ms | click → player seek + row focus |
| Token đầu tiên của NoteChat | mục tiêu product < 2 s | request accepted → first SSE data |

## 9. Khả năng quan sát

Dùng structured JSON log, OpenTelemetry trace và metric với `organization_id` được bỏ qua hoặc hash trong metric label. Metric tối thiểu gồm stage duration, queue age, provider latency, retry count, duplicate suppression count, hallucination rejection count, unassigned-task count, WebSocket reconnect, SSE disconnect, GPU memory high-water mark và export failure.
