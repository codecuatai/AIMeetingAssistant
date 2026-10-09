# Công nghệ sử dụng và ma trận triển khai

## 1. Tóm tắt quyết định

Dự án được cố ý xây dựng như một modular monolith với asynchronous worker boundary. Đây là điểm bắt đầu phổ biến trong doanh nghiệp cho sản phẩm có các domain dùng chung một meeting lifecycle và một evidence contract. Code có folder và port độc lập cho media, speech, speaker, intelligence, RAG và export, nhưng các folder này không tự động trở thành microservice có thể deploy riêng.

Quy tắc là: chỉ tách component thành service riêng khi scaling, runtime, security hoặc release lifecycle của nó khác biệt một cách đo được. Trước thời điểm đó, giữ boundary trong code và deploy nó như một phần của API hoặc worker process.

## 2. Lựa chọn công nghệ

| Phạm vi | Công nghệ chọn | Vì sao phù hợp | Trạng thái hiện tại |
| --- | --- | --- | --- |
| Frontend | Next.js 15, React 19, TypeScript | UI có type, browser media API, streaming client và delivery theo route | shell đã triển khai |
| API | FastAPI, Pydantic v2, Uvicorn | HTTP async, OpenAPI tự sinh, validation request/response chặt | đã triển khai |
| Domain | Python module + Pydantic model | giữ lifecycle/evidence invariant độc lập với transport và provider | đã triển khai |
| Async job | Celery + Redis | queue quen thuộc, có thể retry cho job media và AI | boundary đã có; chờ execution đầy đủ |
| Relational data | PostgreSQL 16 + SQLAlchemy/asyncpg | meeting state, audit và review record có transaction | migration/compose baseline; chờ repository adapter |
| Vector retrieval | pgvector | giữ retrieval theo meeting gần dữ liệu authorization relational ở giai đoạn scale đầu | mới có port |
| Binary asset | LocalStack S3-compatible ở local, MinIO/S3 ở production | media và export lớn không được nằm trong PostgreSQL | compose baseline; chờ signed access |
| Audio/media | FFmpeg, browser AudioWorklet, Web Audio API | normalize upload khác định dạng và capture PCM giới hạn trên browser | port/primitive; chờ FFmpeg execution |
| ASR | provider port cho ASR streaming và batch | cho phép local GPU hoặc cloud fallback mà không đổi domain code | chờ adapter |
| Diarization | provider port kết hợp majority-overlap alignment | cô lập model output khỏi speaker/domain ID ổn định | alignment đã có; chờ model adapter |
| LLM | Extractor/Verifier port | bắt buộc extraction theo schema và evidence validation | verifier boundary đã có; chờ provider |
| Observability | structured log, OpenTelemetry và metric port | cần để đo provider latency, retry và quality gate | đã ghi thiết kế; chờ wiring |

## 3. Ownership của folder

```text
services/worker/src/worker/pipelines/media_ingestion/       kiểm tra upload và magic byte
services/worker/src/worker/pipelines/audio_preprocessing/   echo, transcript echo, waveform port
services/worker/src/worker/pipelines/speech_to_text/        ASR model, filter và port
services/worker/src/worker/pipelines/speaker_diarization/  turn và overlap alignment
services/worker/src/worker/pipelines/intelligence/          source alias và extraction port
services/worker/src/worker/pipelines/rag/indexing/          chunking và embedding port
services/worker/src/worker/pipelines/rag/retrieval/        retrieval model và port theo phạm vi
services/worker/src/worker/pipelines/exports/                export renderer port
services/worker/src/worker/agents/                          vai trò extractor, verifier, late-joiner
services/worker/src/worker/providers/                        adapter SDK/provider bên ngoài
services/api/src/app/modules/                                bounded context hướng HTTP
apps/web/src/features/                                       UI model và state theo feature
packages/contracts/                                          schema và type cross-language
```

## 4. Trạng thái thực thi

![Ma trận trạng thái công nghệ và lộ trình mở rộng 3 giai đoạn](../asset/technology-scaling-roadmap.png)

### Đã triển khai và test

- meeting creation and lifecycle transitions;
- normalized utterance input and meeting-local `sN` evidence IDs;
- exact-quote similarity verification;
- source timestamp hydration from transcript evidence;
- rejection of unknown/unsupported evidence;
- `UNASSIGNED_ALERT` policy for action items without an assignee;
- versioned camelCase output shape;
- worker module boundaries and deterministic media/transcript/RAG primitives;
- frontend contract types, API client and reconnecting realtime client;
- Python, TypeScript, lint, build and compose configuration checks.

### Dự kiến triển khai phía sau port

- authenticated organization/actor context;
- PostgreSQL repository and transaction/outbox implementation;
- signed upload sessions và LocalStack S3-compatible ở local; MinIO/S3 object lifecycle ở production;
- FFmpeg decode/normalization and real waveform generation;
- streaming/batch ASR, diarization, translation and embedding providers;
- LLM extraction and NoteChat RAG with citations;
- WebSocket/SSE server routes and durable event replay;
- human review persistence and export jobs.

## 5. Lộ trình scale

Phase 1 chạy API, worker và infrastructure dependency trong một repository với một contract có version. Phase 2 scale độc lập Celery queue theo workload (`media-processing`, `speech-processing`, `llm-extraction`, `rag-indexing`, `exports`). Phase 3 chỉ tách hotspot đã được chứng minh—thường là media/ASR GPU worker hoặc RAG retrieval—phía sau port và event contract hiện có. Lộ trình này giữ khả năng deploy mà không phải trả chi phí vận hành microservice trước khi thực sự cần.
