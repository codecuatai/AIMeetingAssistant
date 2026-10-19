# Local model storage

Thư mục này chỉ dành cho model chạy local, không commit file weight lớn lên Git.

- `asr/`: model nhận dạng giọng nói như `faster-whisper` hoặc Qwen ASR.
- `ollama/`: thư mục dữ liệu Ollama nếu đặt biến `OLLAMA_MODELS` trỏ vào đây.

Virtual environment của Python nằm ở `.venv/`. Model weight được giữ tách khỏi
virtual environment để có thể xóa/tạo lại environment mà không phải tải lại model.
