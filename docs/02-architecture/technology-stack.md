# Công nghệ sử dụng và ma trận triển khai

## 1. Tóm tắt quyết định

Dự án được cố ý xây dựng như một modular monolith với asynchronous worker boundary. Đây là điểm bắt đầu phổ biến trong doanh nghiệp cho sản phẩm có các domain dùng chung một meeting lifecycle và một evidence contract. Code có folder và port độc lập cho media, speech, speaker, intelligence, RAG và export, nhưng các folder này không tự động trở thành microservice có thể deploy riêng.

Quy tắc là: chỉ tách component thành service riêng khi scaling, runtime, security hoặc release lifecycle của nó khác biệt một cách đo được. Trước thời điểm đó, giữ boundary trong code và deploy nó như một phần của API hoặc worker process.

## 2. Lựa chọn công nghệ

| Phạm vi | Công nghệ chọn | Vì sao phù hợp | Trạng thái hiện tại |
| --- | --- | --- | --- |
| Frontend | Next.js 15, React 19, TypeScript | UI có type, browser media API, streaming client và delivery theo route | Implemented locally |
| API | FastAPI, Pydantic v2, Uvicorn | HTTP async, OpenAPI tự sinh, validation request/response chặt | Implemented locally |
| Domain | Python module + Pydantic model | giữ lifecycle/evidence invariant độc lập với transport và provider | Implemented locally |
| Async job | Celery + Redis | queue quen thuộc, có thể retry cho job media và AI | Partial; chain/task có, integration production chưa xác nhận |
| Relational data | PostgreSQL 16 + SQLAlchemy/asyncpg | meeting state, audit và review record có transaction | Partial; migration/Compose/repository có, native mặc định vẫn memory |
| Vector retrieval | pgvector | giữ retrieval theo meeting gần dữ liệu authorization relational ở giai đoạn scale đầu | Partial; hashing embedding và local indexing/retrieval có |
| Binary asset | LocalStack S3-compatible ở local, MinIO/S3 ở production | media và export lớn không được nằm trong PostgreSQL | Partial; Compose, memory/S3 adapter và signed URL có |
| Audio/media | FFmpeg, Web Audio API và MediaRecorder | normalize upload, trộn Mic/System Audio và tạo waveform peaks | Partial; browser dùng MediaRecorder WebM, chưa phải AudioWorklet PCM |
| ASR | Faster-Whisper local mặc định (`large-v3-turbo`, INT8), OpenAI-compatible/Groq hoặc sidecar; realtime dùng buffer transcription | cho phép đổi model/provider bằng cấu hình mà không đổi domain code | Local adapter đã có; chưa có Soniox WebSocket và benchmark chất lượng |
| Diarization | energy diarization + majority-overlap alignment | cô lập model output khỏi speaker/domain ID ổn định | Prototype / Partial; Pyannote/server model chưa có |
| Translation | identity translation provider | giữ pipeline chạy được khi chưa bật dịch thật | Prototype / Partial; Qwen hoặc live translation chưa có |
| LLM | heuristic offline hoặc OpenAI-compatible Gemini/LLM + grounding verifier | extraction theo schema và evidence validation | Partial; model pinning/evaluation chưa hoàn thiện |
| Observability | structured log, OpenTelemetry và metric port | cần để đo provider latency, retry và quality gate | Planned / incomplete; mới có event/progress wiring |

## 3. Ownership của folder

```text
services/worker/src/pipelines/media_ingestion/       kiểm tra upload và magic byte
services/worker/src/pipelines/audio_preprocessing/   echo, transcript echo, waveform port
services/worker/src/pipelines/speech_to_text/        ASR model, filter và port
services/worker/src/pipelines/speaker_diarization/  turn và overlap alignment
services/worker/src/pipelines/intelligence/          source alias và extraction port
services/worker/src/pipelines/rag/indexing/          chunking và embedding port
services/worker/src/pipelines/rag/retrieval/        retrieval model và port theo phạm vi
services/worker/src/pipelines/exports/                export renderer port
services/worker/src/agents/                          vai trò extractor, verifier, late-joiner
services/worker/src/providers/                        adapter SDK/provider bên ngoài
services/api/src/modules/                                bounded context hướng HTTP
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
- worker module boundaries, FFmpeg media stages, waveform peaks, VAD, ASR filters, energy diarization, hashing embeddings, RAG indexing và export renderer;
- Groq/OpenAI-compatible ASR adapter, sidecar ASR, heuristic LLM và Gemini/OpenAI-compatible LLM adapter;
- JWT register/login/me, in-memory identity repository và PostgreSQL identity/meeting repository;
- frontend contract types, API client and reconnecting realtime client;
- Python tests, frontend typecheck/lint/build, live E2E smoke và compose configuration checks.

### Partial / prototype cần hoàn thiện

- actor/organization context trên toàn bộ meeting route và WebSocket;
- transaction/outbox/audit wiring đầy đủ cho mọi mutation;
- tách kênh Mic/System Audio để acoustic echo cancellation thật; hiện browser trộn thành một MediaRecorder stream;
- nối EchoGate/TranscriptEcho vào pipeline runtime; hiện primitive chủ yếu được kiểm tra độc lập;
- streaming ASR thật, Pyannote/server diarization, translation thật và model embedding production;
- voice-sample HITL, đổi tên speaker và LiveAssistant hoàn chỉnh;
- benchmark quality, observability wiring, rate limit và production retention job.

### Planned / target theo PRD v3

- Soniox streaming ASR, Pyannote production và Qwen translation;
- AudioWorklet PCM 16 kHz, WaveSurfer sử dụng peaks asset;
- cross-meeting retrieval, external ticket integration và multi-instance event fan-out;
- quality target WER/DER/F1/hallucination/latency chỉ được đánh dấu đạt sau khi có dataset và run record.

## 5. Lộ trình scale

Phase 1 chạy API, worker và infrastructure dependency trong một repository với một contract có version. Phase 2 scale độc lập Celery queue theo workload (`media-processing`, `speech-processing`, `llm-extraction`, `rag-indexing`, `exports`). Phase 3 chỉ tách hotspot đã được chứng minh—thường là media/ASR GPU worker hoặc RAG retrieval—phía sau port và event contract hiện có. Lộ trình này giữ khả năng deploy mà không phải trả chi phí vận hành microservice trước khi thực sự cần.
