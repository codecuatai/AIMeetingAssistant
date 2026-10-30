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
→ normalize audio sau khử nhiễu 16 kHz/peaks → Faster-Whisper local (mặc định `large-v3-turbo`, INT8)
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

Sau ASR và diarization, worker luôn chạy trích xuất LLM và lập chỉ mục hỏi đáp.
Tóm tắt, quyết định, việc cần làm và xuất biên bản luôn khả dụng; cờ cũ
`ENABLE_LLM_FEATURES` đã được bỏ. API hỏi đáp dùng cùng cấu hình LLM với worker.
Nếu cuộc họp cũ dừng ở `TRANSCRIPT_READY`, chọn **Tạo tóm tắt** trong tab
**AI tóm tắt** để tiếp tục từ các checkpoint đã lưu.

`.env.example` đã cấu hình local mode: `ASR_LOCAL_PROVIDER=faster_whisper` với model
`large-v3-turbo`, lượng tử hóa INT8 và thư mục weight `models/asr/`. Model được tải lười ở
lần chạy ASR đầu tiên. Để thử PhoWhisper-large cho tiếng Việt, đặt
`ASR_LOCAL_MODEL=kiendt/PhoWhisper-large-ct2`; đây là bản CTranslate2 của
`vinai/PhoWhisper-large`, tương thích Faster-Whisper. Mọi người chọn model bằng
`ASR_LOCAL_MODEL` trong `.env` cá nhân; `.env` không commit và weights không nằm trong Git.
Sau khi đổi model, tải weights đó trước hoặc để worker tải ở lần nhận dạng đầu, rồi
chạy `docker compose up -d --force-recreate api worker` để nhận cấu hình mới.
Muốn chuyển cả ASR, diarization và LLM sang Gemini API, đặt `AI_MODE=api_key`
và điền `GEMINI_API_KEYS` (các key phân cách bằng dấu phẩy) trong `.env` cá nhân.
`GEMINI_API_KEY` vẫn dùng được khi chỉ có một key. Gemini `gemini-3.5-transcribe`
trả transcript kèm speaker trong cùng yêu cầu; LLM dùng
`gemini-3.5-flash-lite`. Xem [hướng dẫn AI_MODE](../../docs/07-operations/ai-mode-configuration.md).
`DIARIZATION_LOCAL_PROVIDER=energy`
và `EMBEDDING_PROVIDER=hashing` là các bộ xử lý deterministic, không tải model AI
local; có thể thay bằng provider cloud riêng khi cần speaker diarization hoặc
semantic embeddings production.

Để dùng Nemotron 3 Diarization thay pyannote, cài NeMo-Speech.cpp trên Windows,
tải `nemotron-3-diarization`, đặt GGUF tại
`models/diarization/nemotron-3/Nemotron-3-Diarization.q8_0.gguf`, rồi đặt
`DIARIZATION_LOCAL_PROVIDER=nemotron`, `DIARIZATION_LOCAL_BASE_URL=http://host.docker.internal:8765`
và `DIARIZATION_LOCAL_API_KEY` trong `.env`. Chạy `scripts/start-nemotron.ps1` trước worker.
Model tự nhận diện số người nói; không hỗ trợ ép khoảng số người. Xem
[hướng dẫn đầy đủ](../../docs/07-operations/ai-mode-configuration.md).

Nếu chọn pyannote, chấp nhận điều kiện truy cập tại
[pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1),
tạo Hugging Face access token, rồi đặt trong `.env` cá nhân:

```dotenv
DIARIZATION_LOCAL_PROVIDER=pyannote
DIARIZATION_LOCAL_NUM_SPEAKERS=2
DIARIZATION_LOCAL_HF_TOKEN=your-personal-token
```

Để trống `DIARIZATION_LOCAL_NUM_SPEAKERS` nếu không biết trước số người. Model được tải
vào `models/diarization/` khi worker xử lý lần đầu. Chạy
`docker compose up -d --build --force-recreate worker` để worker nhận dependency
và cấu hình mới. Các meeting đã xử lý phải chạy lại ở revision mới để cập nhật
speaker labels. Nếu checkpoint không tải được, stage diarization báo lỗi rõ ràng;
không tự gán tất cả thành một speaker. Xem [báo cáo diarization](../../docs/report/diarization-implementation.md).
Worker image hiện cài PyTorch bản CPU để tránh tải các gói CUDA lớn; nếu muốn chạy
diarization trên GPU cần xây image với bộ PyTorch/CUDA tương thích riêng.

Environment native được tạo từ repository root bằng
`powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1`, sau đó kích hoạt
`.venv`. Model weight local được đặt dưới `models/asr/`; Ollama có thể được cấu hình
để lưu dưới `models/ollama/`. Docker Compose đã cài sẵn FFmpeg trong worker image;
chạy worker native cần cài FFmpeg riêng trên máy host.
