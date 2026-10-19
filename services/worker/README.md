# Ranh giới worker

Worker phụ trách các tác vụ chạy lâu và có thể retry: normalize bằng FFmpeg, tạo waveform peak, VAD, ASR, diarization, translation, extraction, verification và render export.

Code được tổ chức theo pipeline stage dưới `src/pipelines/`. Mỗi stage cung cấp port/model nhỏ và sau này có thể trở thành worker deploy riêng mà không đổi API contract. Implementation AI nằm dưới `src/agents/`; integration SDK nằm dưới `src/providers/`.

Worker production phải idempotent. Mỗi task nhận meeting ID cùng pipeline revision và lưu progress event trước khi publish completion. Retry tiếp tục từ durable stage cuối cùng thay vì tạo duplicate transcript row hoặc external side effect. PostgreSQL lưu checkpoint/event; Redis chỉ phát progress notification best-effort.

Queue boundary hiện tại:

- `media-processing`: FFmpeg, peak và audio normalization
- `speech-processing`: VAD, ASR và diarization
- `llm-extraction`: Extractor, Verifier và grounding deterministic
- `rag-indexing`: chunk transcript và embedding
- `exports`: tạo Markdown, JSON và PDF

## Trạng thái implementation

Pipeline local hiện đã chạy được theo thứ tự dưới đây trên fixture/test path và
provider được cấu hình. Điều này xác nhận component flow, chưa chứng minh chất lượng
ASR/LLM trên dataset nghiên cứu hoặc độ ổn định production:

```text
media ingestion → decode PCM → giảm vọng/âm phòng → khử nhiễu → voice gate/VAD (phân tích)
→ normalize audio sau khử nhiễu 16 kHz/peaks → Faster-Whisper local (mặc định `small`, INT8)
→ energy diarization → grounded LLM extraction/verification
→ hashing embedding + pgvector RAG → Markdown/JSON/PDF export
```

Mỗi bước audio đều được lưu thành một asset WAV riêng trong object storage:
`DECODED_AUDIO`, `ECHO_REDUCED_AUDIO`, `NOISE_REDUCED_AUDIO`,
`VOICE_ACTIVITY_AUDIO` và `NORMALIZED_AUDIO`. API tự cấp signed URL cho các
asset này để giao diện phát và so sánh từng bước. Bước giảm vọng hiện là xử lý
best-effort trên một track đã trộn; acoustic echo cancellation chính xác cần
giữ microphone và far-end reference thành hai kênh riêng ngay lúc ghi âm. Với ghi âm
trực tiếp, trình duyệt cũng bật echo cancellation, noise suppression và automatic
gain control trước khi trộn tín hiệu. Artifact VAD vẫn được lưu để nghe và phân tích,
nhưng ASR dùng audio sau khử nhiễu để tránh làm mất tiếng nói nhỏ.

Các task được dispatch qua `meeting-processing`, `media-processing`,
`speech-processing`, `llm-extraction`, `rag-indexing` và `exports`. API có thể
đưa một meeting vào chain bằng `POST /api/v1/meetings/{meetingId}/pipeline`.

`.env.example` đã cấu hình local mode: `ASR_PROVIDER=faster_whisper` với model
`small`, lượng tử hóa INT8 và thư mục weight `models/asr/`. Model được tải lười ở
lần chạy ASR đầu tiên. Để đổi model, chỉ cần đổi `ASR_MODEL` (ví dụ
`medium`, `large-v3-turbo` hoặc đường dẫn model CTranslate2) và giữ nguyên pipeline.
Nếu cần dùng cloud, đặt `ASR_PROVIDER=groq`, `ASR_MODEL=whisper-large-v3-turbo` và
điền `GROQ_API_KEY`. `GEMINI_API_KEY` vẫn cần cho LLM khi dùng Gemini.
`DIARIZATION_PROVIDER=energy`
và `EMBEDDING_PROVIDER=hashing` là các bộ xử lý deterministic, không tải model AI
local; có thể thay bằng provider cloud riêng khi cần speaker diarization hoặc
semantic embeddings production.

Environment native được tạo từ repository root bằng
`powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1`, sau đó kích hoạt
`.venv`. Model weight local được đặt dưới `models/asr/`; Ollama có thể được cấu hình
để lưu dưới `models/ollama/`. Docker Compose đã cài sẵn FFmpeg trong worker image;
chạy worker native cần cài FFmpeg riêng trên máy host.
