# Cài Nemotron 3 Diarization thay pyannote

Ngày thực hiện: 24/10/2026.

## Thay đổi

- Cài NeMo-Speech.cpp 0.2.0 bản CPU vào `%LOCALAPPDATA%\Programs\NeMoSpeech`.
- Tải `nvidia/Nemotron-3-Diarization` bản Q8 GGUF (107.012.128 byte), lưu bản dùng cho dự án tại `models/diarization/nemotron-3/Nemotron-3-Diarization.q8_0.gguf`. Các weight không được commit.
- Thêm provider `nemotron` cho worker. Worker gửi WAV mono 16 kHz đã chuẩn hóa tới API `/v1/audio/diarizations` của server local. Speaker ID 1-based từ Nemotron được đổi thành `SPEAKER_00`, `SPEAKER_01`… để hợp với giao diện.
- Đổi `.env` local sang `DIARIZATION_PROVIDER=nemotron`, đặt khóa API riêng và khởi động server trên cổng 8765. Whisper `large-v3-turbo` tiếp tục làm ASR; LLM vẫn tắt.
- Nút **Chạy lại** dùng checkpoint audio/ASR và tự ước lượng số người. Nemotron không nhận khoảng `minSpeakers`/`maxSpeakers`; các ô này được ẩn khi chọn Nemotron.

## Kiểm tra thực tế

| Mẫu từ video 11 | Thời gian chạy Nemotron trên CPU | Lượt nói | Nhãn speaker |
| --- | ---: | ---: | --- |
| 30 giây đầu | khoảng 8 giây | 1 | `SPEAKER_00` |
| 180 giây đầu | 73,8 giây | 17 | `SPEAKER_00`, `SPEAKER_01` |

Mẫu 180 giây chạy qua provider trong Docker worker, gọi server trên Windows qua `host.docker.internal`. API, web và worker đã build và chạy lại thành công. Kết quả này xác nhận luồng hoạt động và khả năng trả nhiều nhãn; chưa phải đánh giá độ đúng speaker trên toàn bộ 22 phút của video 11. Một số đoạn có tiếng chồng lấn; bước căn chỉnh với từ của Whisper vẫn có thể cho `SPEAKER_UNKNOWN` nếu không đủ độ tin cậy.

## Vận hành và giới hạn

Sau khi khởi động lại Windows, chạy `scripts/start-nemotron.ps1` trước khi xử lý cuộc họp. Máy thử nghiệm không có `nvidia-smi`, nên bản cài hiện tại dùng CPU. Model Nemotron 3 hỗ trợ tối đa 8 speaker theo [tài liệu NVIDIA](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/docs/asr/models.md); số người là ước lượng tự động, không ép khoảng như pyannote. Server local được bảo vệ bằng API key trong `.env` và Docker worker dùng cùng key. Việc đổi provider chỉ áp dụng cho lượt xử lý mới hoặc khi nhấn **Chạy lại**, không tự viết lại các transcript cũ.

Hướng dẫn cấu hình provider cho repository nằm ở [cấu hình `AI_MODE`](../07-operations/ai-mode-configuration.md) và [README worker](../../services/worker/README.md). API và cách cài runtime dựa trên [tài liệu server](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/docs/server.md), [API diarization](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/docs/api.md) và [hướng dẫn cài Windows](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/docs/install.md).
