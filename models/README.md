# Local model storage

Thư mục này chỉ dành cho model chạy local, không commit file weight lớn lên Git.

- `asr/`: model nhận dạng giọng nói như `faster-whisper` hoặc Qwen ASR.
- `diarization/`: checkpoint pyannote để phân biệt người nói khi bật provider tương ứng.
- `ollama/`: thư mục dữ liệu Ollama nếu đặt biến `OLLAMA_MODELS` trỏ vào đây.

Ollama là chương trình riêng trên máy host, không được cài hoặc khởi động bởi
`docker-compose.yml`. Với `AI_MODE=local` và `LLM_LOCAL_PROVIDER=ollama`, sau khi clone
cần cài Ollama và chạy `ollama pull qwen3:4b-instruct` (hoặc model đã chọn) trên
**mỗi máy**. Cờ cũ `ENABLE_LLM_FEATURES` không còn được dùng: pipeline luôn chạy bước
trích xuất LLM và hỏi đáp. Việc tạo `models/ollama/` không tải model; nếu không đặt
`OLLAMA_MODELS`, Ollama dùng kho mặc định ngoài repo.
Xem [hướng dẫn chạy toàn bộ dự án](../docs/00-getting-started.md) để cấu hình
container worker gọi Ollama qua `host.docker.internal`.

Mặc định hiện tại là `faster-whisper` model `large-v3-turbo`, được tải tự động vào cache
Hugging Face bên dưới `asr/` ở lần chạy ASR đầu tiên. Có thể đổi model mà không
đổi pipeline bằng các biến `ASR_LOCAL_PROVIDER`, `ASR_LOCAL_MODEL`, `ASR_LOCAL_MODEL_DIR`,
`ASR_LOCAL_DEVICE` và `ASR_LOCAL_COMPUTE_TYPE` trong `.env`. Model khác runtime (ví dụ Qwen
ASR) cần thêm adapter mới trong `services/worker/src/providers/asr/` nhưng vẫn
dùng cùng port `BatchAsrProvider`.

Ba lựa chọn ASR đã được thử/cached trên máy phát triển; đồng nghiệp clone Git cần tải lại model mình chọn:

| Model | Dòng cấu hình `ASR_LOCAL_MODEL` |
| --- | --- |
| Faster-Whisper small | `ASR_LOCAL_MODEL=small` |
| Whisper large-v3-turbo | `ASR_LOCAL_MODEL=large-v3-turbo` |
| PhoWhisper-large bản CTranslate2 | `ASR_LOCAL_MODEL=kiendt/PhoWhisper-large-ct2` |

Chỉ cần chọn một model. Cache nằm dưới `models/asr/` và có tên thư mục dạng `models--...`. `kiendt/PhoWhisper-large-ct2` là bản chuyển đổi để dùng với Faster-Whisper từ model PhoWhisper-large gốc, không dùng trực tiếp tên `vinai/PhoWhisper-large` trong cấu hình này. Xem [hướng dẫn chạy hệ thống](../docs/00-getting-started.md#4-chạy-toàn-bộ-dự-án-với-asr-và-llm-local) để chọn model và xử lý cuộc họp đầu tiên.

Virtual environment của Python nằm ở `.venv/`. Model weight được giữ tách khỏi
virtual environment để có thể xóa/tạo lại environment mà không phải tải lại model.
