# Local model storage

Thư mục này chỉ dành cho model chạy local, không commit file weight lớn lên Git.

- `asr/`: model nhận dạng giọng nói như `faster-whisper` hoặc Qwen ASR.
- `ollama/`: thư mục dữ liệu Ollama nếu đặt biến `OLLAMA_MODELS` trỏ vào đây.

Mặc định hiện tại là `faster-whisper` model `small`, được tải tự động vào cache
Hugging Face bên dưới `asr/` ở lần chạy ASR đầu tiên. Có thể đổi model mà không
đổi pipeline bằng các biến `ASR_PROVIDER`, `ASR_MODEL`, `ASR_MODEL_DIR`,
`ASR_DEVICE` và `ASR_COMPUTE_TYPE` trong `.env`. Model khác runtime (ví dụ Qwen
ASR) cần thêm adapter mới trong `services/worker/src/providers/asr/` nhưng vẫn
dùng cùng port `BatchAsrProvider`.

Virtual environment của Python nằm ở `.venv/`. Model weight được giữ tách khỏi
virtual environment để có thể xóa/tạo lại environment mà không phải tải lại model.
