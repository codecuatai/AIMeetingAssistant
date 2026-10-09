# Ranh giới worker

Worker phụ trách các tác vụ chạy lâu và có thể retry: normalize bằng FFmpeg, tạo waveform peak, VAD, ASR, diarization, translation, extraction, verification và render export.

Code được tổ chức theo pipeline stage dưới `src/worker/pipelines/`. Mỗi stage cung cấp port/model nhỏ và sau này có thể trở thành worker deploy riêng mà không đổi API contract. Implementation AI nằm dưới `src/worker/agents/`; integration SDK nằm dưới `src/worker/providers/`.

Worker production phải idempotent. Mỗi task nhận meeting ID cùng pipeline revision và lưu progress event trước khi publish completion. Retry tiếp tục từ durable stage cuối cùng thay vì tạo duplicate transcript row hoặc external side effect. PostgreSQL lưu checkpoint/event; Redis chỉ phát progress notification best-effort.

Queue boundary hiện tại:

- `media-processing`: FFmpeg, peak và audio normalization
- `speech-processing`: VAD, ASR và diarization
- `llm-extraction`: Extractor, Verifier và grounding deterministic
- `rag-indexing`: chunk transcript và embedding
- `exports`: tạo Markdown, JSON và PDF

## Trạng thái implementation

Pipeline local đã chạy đủ theo thứ tự:

```text
media ingestion → FFmpeg normalize/peaks/VAD → Groq Whisper hoặc OpenAI-compatible ASR
→ energy diarization → grounded LLM extraction/verification
→ hashing embedding + pgvector RAG → Markdown/JSON/PDF export
```

Các task được dispatch qua `meeting-processing`, `media-processing`,
`speech-processing`, `llm-extraction`, `rag-indexing` và `exports`. API có thể
đưa một meeting vào chain bằng `POST /api/v1/meetings/{meetingId}/pipeline`.

`.env.example` đã cấu hình cloud mode: `ASR_PROVIDER=groq` với
`whisper-large-v3-turbo` và `LLM_PROVIDER=gemini`. Groq dùng endpoint
OpenAI-compatible và worker tự chia WAV lớn thành các phần nhỏ trước khi gửi.
Điền `GROQ_API_KEY` và `GEMINI_API_KEY` (hoặc giữ biến tương thích cũ
`ASR_API_KEY`/`LLM_API_KEY`) trước khi chạy pipeline thật. `DIARIZATION_PROVIDER=energy`
và `EMBEDDING_PROVIDER=hashing` là các bộ xử lý deterministic, không tải model AI
local; có thể thay bằng provider cloud riêng khi cần speaker diarization hoặc
semantic embeddings production.
