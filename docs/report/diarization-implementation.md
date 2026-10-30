# Báo cáo triển khai phân biệt người nói trong transcript

**Phạm vi lịch sử:** phần dưới ghi nhận đợt tích hợp Pyannote ban đầu, gồm cấu hình và số test tại thời điểm đó. Hiện runtime có thêm Gemini/Nemotron, gộp nhãn thủ công và tự động đối chiếu nhãn ngắn. Xem [cập nhật 29/10/2026](ai-auto-and-speaker-corrections-2026-10-29.md) và [cấu hình hiện hành](../07-operations/ai-mode-configuration.md); không dùng tên biến cũ bên dưới để cấu hình runtime mới.

## Mục tiêu và phạm vi

Thêm khả năng gán `SPEAKER_00`, `SPEAKER_01`, ... cho từng lượt nói trong một bản ghi cuộc họp. Bản triển khai này dùng [pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) để tìm speaker turns, rồi căn chỉnh chúng với transcript ASR. Nhãn chỉ có nghĩa trong cùng một cuộc họp; chưa nhận diện tên thật hoặc liên kết một người qua nhiều cuộc họp.

## Công việc đã thực hiện

1. **Provider mới:** thêm `services/worker/src/providers/diarization/pyannote.py`. Provider lấy audio chuẩn hóa từ object storage, giải mã WAV PCM trong bộ nhớ và đưa waveform vào checkpoint pyannote, dùng `exclusive_speaker_diarization` để phù hợp đầu ra một speaker trên mỗi utterance, rồi đổi nhãn model thành `SPEAKER_00`, `SPEAKER_01` theo lần xuất hiện đầu tiên. Model được nạp một lần cho mỗi worker process và cache trong thư mục cấu hình.
2. **Chọn provider:** `factory.py` nay chọn `energy` hoặc `pyannote` theo `DIARIZATION_PROVIDER` và báo lỗi khi giá trị không hợp lệ. `energy` vẫn là mặc định để bản cài đặt cũ tiếp tục hoạt động.
3. **Cấu hình:** bổ sung model, device, số speaker tùy chọn, thư mục model và `HF_TOKEN` trong `WorkerSettings`, `.env.example` và `docker-compose.yml`. Worker mount `models/diarization/` để giữ weights qua lần restart. Dependency `pyannote.audio` được khai báo trong `services/worker/pyproject.toml`; Dockerfile cài PyTorch bản CPU để tránh kéo các thư viện CUDA dung lượng lớn cho máy không có GPU.
4. **Căn chỉnh:** cộng tổng thời gian chồng lấp theo từng speaker thay vì chỉ xét một turn. Đoạn ASR không đủ overlap hoặc có hai speaker gần ngang nhau được gán `SPEAKER_UNKNOWN`; nhãn này không tính vào `speakerCount`.
5. **Tài liệu:** bổ sung hướng dẫn kích hoạt trong `services/worker/README.md`, vị trí cache trong `models/README.md` và cập nhật trạng thái ở `docs/features/diarization.md`.
6. **Hiển thị lượt nói:** giao diện gom các đoạn ASR liên tiếp có cùng speaker và khoảng nghỉ không quá 3 giây thành một hàng. Mỗi đoạn chữ vẫn bấm để tua về timestamp gốc; nút Chép sao chép cả lượt nói. `SPEAKER_UNKNOWN` không bị gộp để tránh nối các giọng chưa xác định.

## Luồng dữ liệu sau thay đổi

```text
audio đã chuẩn hóa → ASR tạo transcript có timestamp
                   → pyannote tạo các speaker turns có timestamp
                   → căn chỉnh theo overlap
                   → lưu speakerLabel vào utterances
                   → API/UI hiển thị nhãn speaker
```

Giữ nguyên text và timestamp do ASR tạo ra. Bản đầu chưa tách một đoạn ASR thành hai đoạn nếu nó chứa lời của hai người; trường hợp gần ngang nhau được đánh dấu `SPEAKER_UNKNOWN` để tránh khẳng định sai.

## Cách kích hoạt trên máy phát triển

1. Truy cập [trang checkpoint Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1), chấp nhận điều kiện truy cập và tạo Hugging Face access token.
2. Thêm các dòng sau vào `.env` cá nhân, không commit token:

   ```dotenv
   DIARIZATION_PROVIDER=pyannote
   DIARIZATION_NUM_SPEAKERS=2
   DIARIZATION_DEVICE=auto
   HF_TOKEN=<token-cua-ban>
   ```

   Để trống `DIARIZATION_NUM_SPEAKERS` khi không biết chắc số người. Ép 2 speaker trên audio chỉ có một người sẽ tạo kết quả sai.
3. Chạy `docker compose up -d --build --force-recreate worker` tại root repository. Lần đầu worker xử lý meeting, model được tải vào `models/diarization/`.
4. Chạy pipeline trên meeting mới, hoặc tạo revision mới và chạy lại meeting cũ. Bản ghi đã xử lý không tự đổi nhãn khi chỉ sửa `.env`.

## Kiểm tra đã thực hiện

- `pytest services/worker/tests -q`: **26 bài qua**, gồm chọn provider, chuẩn hóa nhãn theo lần xuất hiện và xử lý đoạn ASR mơ hồ bằng fake pipeline. Các bài này không tải model thật.
- `ruff check` trên code worker thay đổi: **qua**.
- `docker compose config --quiet`: **qua**, Compose parse được biến mới.
- `docker compose build worker`: **qua** với pyannote.audio và PyTorch CPU.
- Kiểm tra trong worker image: import pyannote và chuyển WAV PCM 16 kHz thành waveform tensor **qua**. Pyannote phát cảnh báo `torchcodec` đối với đường dẫn file, nên provider đưa waveform trong bộ nhớ vào pipeline theo định dạng mà model hỗ trợ.
- `pnpm --filter @ai-meeting/web typecheck` và `pnpm --filter @ai-meeting/web lint`: **qua** sau khi thêm cách hiển thị theo lượt nói.
- `docker compose up -d --build --no-deps web`: **qua**; web container đã chạy và `http://localhost:3000` trả HTTP 200.

Ngày 23/10/2026, tài khoản đã được cấp quyền tải model, `.env` local đã có `HF_TOKEN` và worker đang chạy với `DIARIZATION_PROVIDER=pyannote`. Lượt thử riêng trên video 11 hoàn tất ASR và diarization, nhận hai nhãn speaker cùng một đoạn `SPEAKER_UNKNOWN`; xem [báo cáo đánh giá video 11](video-11-diarization-evaluation.md) để biết số liệu và giới hạn. Worker image dùng PyTorch CPU; `DIARIZATION_DEVICE=auto` chọn CPU trong image này.

Bản ghi cũ từng xử lý bằng `energy` vẫn giữ các nhãn `SPEAKER_00`; việc đổi cấu hình không tự sửa utterance đã lưu. Lượt thử pyannote được tạo thành meeting riêng để bảo toàn bản cũ cho việc so sánh.

## Phần việc tiếp theo

- Nghe kiểm tra ranh giới đổi người nói trên video 11, ghi nhãn tham chiếu để tính DER; đã đo thời gian CPU trong báo cáo video 11, còn GPU chưa đo.
- Bổ sung tùy chọn số speaker theo từng meeting thay vì cấu hình chung cho worker.
- Khi ASR có word-level timestamps phù hợp, tách đoạn transcript ở ranh giới đổi speaker. Đầu ra hiện tại giữ một nhãn trên mỗi utterance.
- Hiển thị và cho sửa nhãn khi nhiều người nói chồng lên nhau hoặc hệ thống trả `SPEAKER_UNKNOWN`.

## Giới hạn vận hành

Checkpoint Community-1 yêu cầu người dùng chấp nhận điều kiện trên Hugging Face trước khi tải. Không có token/quyền truy cập, stage diarization sẽ báo lỗi; nó không âm thầm chuyển về một nhãn speaker. CPU có thể suy luận nhưng tốc độ trên các cuộc họp dài chưa được đo ở máy này. Dù cấu hình biết trước 2 người, model vẫn có thể nhầm ở đoạn ngắn, nhiễu hoặc chồng tiếng.
