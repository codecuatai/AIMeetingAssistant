# Ranh giới worker

Worker phụ trách các tác vụ chạy lâu và có thể retry: normalize bằng FFmpeg, tạo waveform peak, VAD, ASR, diarization, translation, extraction, verification và render export.

Code được tổ chức theo pipeline stage dưới `src/worker/pipelines/`. Mỗi stage cung cấp port/model nhỏ và sau này có thể trở thành worker deploy riêng mà không đổi API contract. Implementation AI nằm dưới `src/worker/agents/`; integration SDK nằm dưới `src/worker/providers/`.

Worker production phải idempotent. Mỗi task dự kiến nhận meeting ID cùng pipeline revision và lưu progress event trước khi publish completion. Retry phải tiếp tục từ durable stage cuối cùng thay vì tạo duplicate transcript row hoặc external side effect. Local task boundary hiện trả về execution plan; durable checkpoint và provider side effect vẫn đang chờ triển khai.

Queue boundary hiện tại:

- `media-processing`: FFmpeg, peak và audio normalization
- `speech-processing`: VAD, ASR và diarization
- `llm-extraction`: Extractor, Verifier và grounding deterministic
- `rag-indexing`: chunk transcript và embedding
- `exports`: tạo Markdown, JSON và PDF
