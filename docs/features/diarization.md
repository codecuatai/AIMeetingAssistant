# Báo cáo: phân biệt người nói trong cuộc họp (speaker diarization)

Phần gán tên thật và nhận diện cùng một người qua các cuộc họp được mô tả riêng trong [báo cáo tính năng nhận diện người nói](speaker-identification.md).

**Trạng thái 29/10/2026:** đã tích hợp provider Gemini, Pyannote và Nemotron để phân biệt nhiều giọng; `energy` chỉ là phương án một nhãn. Mặc định `AI_MODE=auto` ưu tiên API, hết quota mới chuyển sang local. Trong auto với Nemotron dự phòng, nhãn ngắn bị tách lẻ còn được đối chiếu audio độc lập để tự gộp khi đủ bằng chứng. Có gộp thủ công theo revision. Xem [báo cáo triển khai và E2E mới](../report/ai-auto-and-speaker-corrections-2026-10-29.md); các mục phương án/giai đoạn bên dưới là lộ trình, không phải mọi hạng mục đều còn chưa làm.

### Tự gộp nhãn trong cùng bản ghi

Không cần chọn nhãn hoặc bấm gộp khi `SPEAKER_AUTO_MERGE=true`, mode `auto`, local fallback là Nemotron và có nhãn ngắn 0,5–3 giây cùng giọng tham chiếu ít nhất 8 giây. Worker trích audio, gọi Nemotron độc lập và chỉ gộp khi một đích duy nhất có bằng chứng thời gian đủ rõ. Trường hợp mơ hồ, chồng tiếng hoặc model đối chiếu lỗi giữ nhãn gốc. Không đoán cùng giọng từ nội dung chữ hay số thứ tự nhãn.

Phần “Chỉnh nhãn thủ công khi cần” là dự phòng. Gộp tay lưu tại `SPEAKER_CORRECTIONS` trong cùng revision và ưu tiên hơn kết quả tự động. Số thứ tự nhãn có thể không liên tục sau lọc/gộp; việc này không tự chứng minh có người nói bị mất. [Hướng dẫn cấu hình](../07-operations/ai-mode-configuration.md#tự-động-đối-chiếu-người-nói) ghi các ngưỡng, cache và giới hạn cụ thể.

## 1. Mục tiêu

Gán từng đoạn lời nói vào một nhãn người nói nhất quán trong cùng một bản ghi, ví dụ `SPEAKER_00` và `SPEAKER_01`. Hệ thống cần phát hiện khoảng thời gian mỗi người nói, nhận ra khi đổi lượt, rồi gắn nhãn đó vào transcript do ASR tạo ra.

Nhãn speaker chỉ biểu thị danh tính giọng nói trong phạm vi bản ghi. Hệ thống không tự biết tên thật của người nói. Nếu cần nhận ra cùng một người qua nhiều cuộc họp, cần thêm bước đăng ký mẫu giọng (speaker enrollment) và so khớp giữa các bản ghi.

## 2. Phương án đề xuất

### 2.1. Baseline: model diarization có segmentation và speaker embedding

Đề xuất thử `pyannote.audio` làm provider diarization đầu tiên. Pipeline diarization của pyannote phát hiện lượt nói, trích xuất speaker embedding và gom các lượt có giọng tương tự thành speaker. Khi biết cuộc họp có đúng hai người, có thể truyền `num_speakers=2`; nếu chưa biết số người thì dùng giới hạn `min_speakers`/`max_speakers` hoặc để pipeline tự ước lượng.

Đây là lựa chọn baseline thay cho việc tự đặt một ngưỡng cosine ngay từ đầu. Tự xây embedding matcher vẫn là hướng phù hợp nếu sau này cần speaker enrollment hoặc giữ danh tính người nói xuyên nhiều bản ghi; ngưỡng so khớp phải được hiệu chỉnh trên audio thực tế của dự án.

Tham khảo: [pyannote.audio](https://github.com/pyannote/pyannote-audio) có các thành phần speech activity detection, speaker change detection, overlap detection và speaker embedding; [pipeline speaker diarization](https://github.com/pyannote/pyannote-audio/blob/main/src/pyannote/audio/pipelines/speaker_diarization.py) nhận cấu hình số speaker và trả về diarization theo thời gian cùng speaker embeddings.

### 2.2. Luồng xử lý đích

```text
audio cuộc họp
  → chuẩn hóa audio
  → ASR: transcript + mốc thời gian
  → diarization: các lượt nói [start, end, speaker]
       → phát hiện speech/turn boundary
       → lấy speaker embedding từ vùng thoại đủ dài
       → so sánh/gom embedding thành các speaker
  → căn chỉnh lượt nói với đoạn transcript
  → lưu utterance kèm speakerLabel
  → giao diện hiển thị các lượt của SPEAKER_00 / SPEAKER_01
```

Với hai người nói, cấu hình số người là 2 giúp giới hạn kết quả còn hai cụm khi audio có đủ bằng chứng. Nếu thực tế chỉ có một người nói, hoặc audio quá ngắn/nhiễu, ép đúng hai người có thể tạo ra nhãn sai; do đó cấu hình “biết trước có hai người” nên là tùy chọn theo cuộc họp, không nên mặc định cho mọi dữ liệu.

### 2.3. So khớp embedding

Mỗi vùng thoại đủ dài được chuyển thành một vector embedding đại diện cho đặc điểm giọng, không phải nội dung câu nói. Các embedding được so sánh (thường bằng cosine similarity hoặc cơ chế clustering của pipeline):

- Gần với cụm đã có: gán lại speaker tương ứng.
- Khác rõ với các cụm hiện có: mở cụm speaker mới, nếu còn trong giới hạn số người.
- Không đủ âm thanh hoặc độ tin cậy thấp: giữ nhãn chưa xác định để review, thay vì tự tin gán nhầm.

Không nên lấy từng câu ASR ngắn làm một mẫu giọng độc lập. Câu quá ngắn, tiếng cười, tiếng ồn hoặc đoạn nói chồng nhau làm embedding kém ổn định. Nên trích từ vùng thoại có đủ thời lượng, gom nhiều vùng của cùng cụm để làm centroid, và hiệu chỉnh ngưỡng trên dữ liệu họp tiếng Việt.

## 3. Căn chỉnh speaker với transcript

Diarization trả về các lượt nói theo thời gian; ASR trả về đoạn văn bản kèm timestamp từng từ khi provider hỗ trợ. Pipeline hiện căn chỉnh từng từ với lượt pyannote, tách đoạn ASR khi nhãn speaker đổi và giữ `SPEAKER_UNKNOWN` ở chỗ thiếu bằng chứng. Với provider không có timestamp từng từ, cả đoạn được xét theo thời gian chồng lấp.

API `POST /api/v1/meetings/{meetingId}/diarization/retry` chạy lại diarization trên audio chuẩn hóa và checkpoint ASR đã lưu, không gọi ASR lần nữa. Chỉ nhận `minSpeakers` và `maxSpeakers` (1–12, min không vượt max) khi provider hỗ trợ; UI đọc `GET /api/v1/system/ai-capabilities` để hiện đúng ô giới hạn. Ở `auto`, capabilities là khả năng chung của API và local fallback. Để trống `DIARIZATION_LOCAL_NUM_SPEAKERS`, `DIARIZATION_LOCAL_MIN_SPEAKERS`, `DIARIZATION_LOCAL_MAX_SPEAKERS` thì lượt xử lý ban đầu vẫn tự ước lượng. Chỉ chọn khoảng số người khi có căn cứ; ép khoảng có thể tách nhầm một giọng thành nhiều cụm.

Sau ASR và diarization, pipeline luôn chạy tạo biên bản bằng LLM và lập chỉ mục hỏi đáp. Các tab tóm tắt, việc cần làm, quyết định và hỏi đáp luôn khả dụng; cờ cũ `ENABLE_LLM_FEATURES` không còn được sử dụng. Với cuộc họp cũ ở trạng thái `TRANSCRIPT_READY`, mở tab **AI tóm tắt** và chọn **Tạo tóm tắt** để tiếp tục từ checkpoint đã lưu.

Lộ trình căn chỉnh:

1. Baseline: chọn speaker turn chồng lấp nhiều nhất; chỉ gán khi có chồng lấp đủ rõ, còn lại để speaker chưa xác định.
2. Nâng cấp: dùng timestamp ở mức từ nếu ASR/provider hỗ trợ để tách đoạn tại ranh giới đổi người.
3. Với tiếng nói chồng lấp: giữ thông tin overlap từ diarization hoặc đánh dấu cần review; không ép một speaker duy nhất nếu dữ liệu cho thấy hai người nói đồng thời.

Nhãn đầu ra phụ thuộc provider; một số adapter chuẩn hóa theo lần xuất hiện, nhưng lọc/gộp không đánh số lại để lấp khoảng trống. Các nhãn này không đảm bảo cùng một người sẽ luôn là `SPEAKER_00` ở một cuộc họp khác.

## 4. Kế hoạch triển khai chi tiết

Provider pyannote, cấu hình worker và phép gán nhãn speaker theo lượt nói đã được nối vào runtime. Các phần cần tiếp tục gồm đo chất lượng trên audio gán nhãn, lựa chọn số speaker theo từng meeting, xử lý đoạn ASR băng qua ranh giới đổi người và giao diện review. Xem [báo cáo triển khai](../report/diarization-implementation.md) để biết trạng thái từng phần.

### Giai đoạn 0 — Chốt phạm vi và điều kiện chạy

**Mục tiêu:** thống nhất bản đầu tiên phân biệt speaker trong phạm vi một cuộc họp, không cố nhận diện tên thật hoặc nối danh tính qua nhiều cuộc họp.

**Việc cần làm:**

1. Chọn checkpoint diarization pyannote cụ thể và kiểm tra license, điều kiện chấp thuận tải, token Hugging Face nếu cần, phiên bản thư viện tương thích và khả năng chạy offline sau khi cache.
2. Chốt yêu cầu số speaker theo từng lần chạy: biết trước 2 người thì truyền `num_speakers=2`; nếu không biết, để pipeline ước lượng hoặc giới hạn min/max.
3. Chọn các file họp đại diện từ `data/raw`: hội thoại hai người rõ tiếng, nhiều người, tiếng Việt có thuật ngữ tiếng Anh, có nhiễu và có nói chồng.
4. Ghi nhận phần cứng mục tiêu (CPU, RAM, GPU/VRAM) để chọn cấu hình thử. Không giả định mọi máy đồng nghiệp đều có GPU.

**Hoàn thành khi:** checkpoint có thể tải hợp lệ trong môi trường phát triển, phạm vi MVP và audio đánh giá đã được chốt, token/điều khoản truy cập được xử lý ngoài Git.

### Giai đoạn 1 — Thử model độc lập trên audio thật

**Mục tiêu:** xác nhận pyannote tạo được lượt nói có nhãn và timestamp phù hợp trước khi sửa pipeline sản phẩm.

**Việc cần làm:**

1. Tạo một lệnh thử nghiệm nhỏ chỉ nhận audio, tùy chọn số speaker và thiết bị; in hoặc lưu kết quả `start`, `end`, `speaker` để dễ nghe đối chiếu.
2. Chạy cùng một mẫu trên CPU; nếu có GPU tương thích thì đo thêm GPU. Ghi thời gian xử lý, RAM/VRAM, thời gian tải model và thời gian suy luận riêng.
3. Chạy cả cấu hình biết chính xác hai speaker và cấu hình tự ước lượng để đánh giá trường hợp thực tế.
4. Nghe các đoạn ranh giới và đoạn bị nhầm; ghi lại vấn đề như giọng ngắn, im lặng giữa câu, tiếng nền và overlap.

**Hoàn thành khi:** model chạy lặp lại được, đầu ra timestamp hợp lệ, mức tài nguyên trên máy mục tiêu chấp nhận được và có kết quả baseline để so với energy provider hiện tại.

### Giai đoạn 2 — Thêm provider và cấu hình runtime

**Mục tiêu:** cắm model sau abstraction hiện có để có thể đổi provider mà không thay domain pipeline.

**Việc cần làm:**

1. Tạo `services/worker/src/providers/diarization/pyannote.py`. Adapter nhận object key, đọc audio chuẩn hóa, gọi pipeline đã nạp/lưu cache và đổi kết quả thành `SpeakerTurn`.
2. Chuẩn hóa speaker labels theo thứ tự xuất hiện đầu tiên trong bản ghi để kết quả nhất quán trong cùng một run.
3. Cập nhật `services/worker/src/providers/diarization/factory.py` để đọc `settings.diarization_provider`; hỗ trợ `energy` và `pyannote`, đồng thời báo lỗi rõ nếu chọn provider không hợp lệ.
4. Mở rộng `WorkerSettings` trong `services/worker/src/core/config.py` cho số speaker (tùy chọn), min/max speakers, device, checkpoint và thư mục cache. Giá trị trống phải có nghĩa là tự ước lượng, không ép số lượng.
5. Thêm dependency tương thích trong `services/worker/pyproject.toml`; cập nhật `infra/docker/worker.Dockerfile` nếu cần thư viện hệ thống hoặc bước cài đặt riêng.
6. Cập nhật `.env.example` và `docker-compose.yml`. Thêm biến cấu hình vào worker, mount cache model nếu cần; đưa `DIARIZATION_LOCAL_HF_TOKEN` qua secret/environment cục bộ, không ghi giá trị thật vào repository.
7. Chỉ nạp model một lần theo vòng đời worker (lazy singleton), không khởi tạo lại model cho mỗi task.

**Hoàn thành khi:** cấu hình `energy` vẫn giữ hành vi hiện tại, chọn `pyannote` gọi đúng adapter, model không tải lại mỗi cuộc họp và log không tiết lộ token.

### Giai đoạn 3 — Căn chỉnh lượt speaker với ASR

**Mục tiêu:** gắn nhãn giọng nói vào đúng utterance mà không làm thay đổi nội dung ASR.

**Việc cần làm:**

1. Giữ luồng trong `services/worker/src/pipelines/runner.py`: chạy ASR, chạy diarization trên cùng audio đã chuẩn hóa, rồi căn chỉnh theo thời gian.
2. Cải thiện `services/worker/src/pipelines/speaker_diarization/alignment.py`: chọn lượt có overlap lớn nhất; nếu overlap không đủ rõ thì để speaker là `null` thay vì đoán.
3. Chuẩn hóa nhãn speaker theo lần xuất hiện đầu tiên, không dựa vào thứ tự cluster nội bộ của model.
4. Với đoạn ASR kéo qua ranh giới đổi speaker, bản đầu đánh dấu/giữ cách gán theo overlap lớn nhất và ghi nhận trường hợp đó. Giai đoạn nâng cấp mới tách utterance khi có word-level timestamps đủ tin cậy.
5. Giữ overlap hai người dưới dạng thông tin diarization nếu model phát hiện được; không giả định một utterance luôn chỉ có một speaker khi hai người nói đồng thời.
6. Tận dụng trường `speakerLabel` hiện có trong utterance để không thêm migration database cho MVP một nhãn trên mỗi utterance. Nếu cần lưu hai speaker đồng thời hoặc độ tin cậy, lập schema change riêng.

**Hoàn thành khi:** timestamp và text ASR không đổi do bước diarization; các utterance được gán theo overlap, nhãn không chắc chắn không bị ép thành một speaker sai và thứ tự nhãn ổn định theo bản ghi.

### Giai đoạn 4 — Cấu hình số người theo cuộc họp và hiển thị

**Mục tiêu:** cho phép chọn “biết trước có 2 speaker” mà không biến mọi cuộc họp thành hội thoại hai người.

**Việc cần làm:**

1. MVP có thể dùng cấu hình worker (`DIARIZATION_LOCAL_NUM_SPEAKERS=2`) cho bộ dữ liệu thử nghiệm có cùng giả định.
2. Trước khi dùng rộng, chuyển số speaker thành tùy chọn theo meeting/job, truyền từ API/task đến `diarize(...)`; bỏ qua tùy chọn thì model tự ước lượng.
3. Xác nhận API lưu và trả `speakerLabel`, giao diện nhóm/render lượt nói theo nhãn hiện có; chỉ sửa UI nếu response thực tế chưa hiển thị nhãn hoặc cần đánh dấu speaker chưa xác định.
4. Không dùng `SPEAKER_00` làm cùng một người giữa các meeting. Việc đặt tên thật hoặc speaker enrollment là tính năng riêng.

**Hoàn thành khi:** một meeting có thể chạy với 2 speaker, meeting khác có thể để tự ước lượng, và UI hiển thị các nhãn trả về mà không gán nhầm danh tính xuyên meeting.

### Giai đoạn 5 — Đánh giá, chọn cấu hình và bật dùng thử

**Mục tiêu:** quyết định có thể dùng model làm provider thử nghiệm hay chưa bằng dữ liệu gán nhãn tham chiếu.

**Việc cần làm:**

1. Lập tập tham chiếu thủ công gồm khoảng thời gian và speaker thật cho một mẫu nhỏ đại diện; tài liệu hóa quy tắc xử lý overlap và khoảng lặng.
2. Tính DER với cách tính collar/overlap được ghi rõ; xem riêng miss, false alarm và speaker confusion. Đánh giá thêm ranh giới đổi speaker và utterance bị gán sai.
3. So sánh energy với pyannote trên cùng file, cùng quy tắc và cùng phần cứng; không so số liệu từ các tập khác nhau.
4. Đo real-time factor (thời gian xử lý / thời lượng audio), RAM/VRAM và thời gian khởi động model trên cấu hình CPU mặc định và GPU nếu có.
5. Đặt ngưỡng nghiệm thu sau khi có baseline; nếu chất lượng không đạt, giữ provider `energy` làm lựa chọn fallback rõ ràng và chưa bật pyannote mặc định.
6. Khi chấp nhận, đặt `DIARIZATION_LOCAL_PROVIDER=pyannote` cho môi trường thử nghiệm, recreate worker, chạy lại một meeting mẫu và kiểm tra nhãn trong DB/API/UI.
7. Các meeting đã xử lý cần được chạy lại pipeline/revision mới để thay nhãn cũ; chỉ đổi env không tự cập nhật transcript đã lưu.

**Hoàn thành khi:** có báo cáo DER và tài nguyên, chọn được cấu hình mặc định có lý do, luồng chạy lại meeting hoạt động và cách quay về `energy` đã được ghi rõ.

### Giai đoạn 6 — Cải thiện sau MVP

Chỉ làm sau khi baseline đạt tiêu chí:

- Word-level alignment hoặc tách utterance tại ranh giới speaker.
- Hiển thị vùng overlap và cho người dùng sửa nhãn speaker.
- Lưu speaker enrollment/centroid để liên kết cùng người qua nhiều meeting, với quyền quản lý và xóa mẫu giọng.
- Hiệu chỉnh ngưỡng confidence/unknown bằng dữ liệu họp gán nhãn, không chọn ngưỡng tùy ý.

## 5. Tài nguyên và quyền truy cập

Pyannote chạy suy luận bằng PyTorch. Có thể thử CPU, nhưng processing sẽ chậm hơn; GPU tương thích giúp tăng tốc nhưng cần cài đúng runtime và đủ VRAM. Cần benchmark trên máy chạy dự án trước khi chọn cấu hình mặc định.

Một số checkpoint diarization trên Hugging Face yêu cầu chấp nhận điều khoản hoặc token để tải model. Cần kiểm tra điều kiện truy cập, license và khả năng tải/cache offline cho checkpoint được chọn. Không đưa token vào source code, `.env.example` hoặc commit.

## 6. Rủi ro và giới hạn

- Hai giọng gần nhau, micro xa, vọng âm, tiếng nền và giọng nhỏ có thể làm nhầm speaker.
- Nói chồng lên nhau cần overlap detection; gán một nhãn duy nhất sẽ làm mất thông tin.
- Khoảng lặng không luôn đồng nghĩa đổi người; một speaker có thể ngừng giữa câu rồi nói tiếp.
- Một đoạn rất ngắn thường không đủ thông tin để nhận diện speaker chắc chắn.
- `num_speakers=2` là thông tin ràng buộc số cụm, không phải đảm bảo mọi đoạn được gán đúng.
- Speaker label là mã định danh trong file, không xác minh danh tính ngoài đời.
- Model diarization và PhoWhisper/Faster-Whisper làm hai nhiệm vụ khác nhau; thay model ASR không tự thêm khả năng phân biệt người nói.

## 7. Kế hoạch đánh giá

Không nên đánh giá chỉ bằng cảm giác nghe một mẫu. Cần tạo tập tham chiếu thủ công gồm các lượt nói có `start`, `end`, `speaker`, bao gồm cuộc họp hai người, nhiều người, tiếng Việt có thuật ngữ tiếng Anh, âm thanh nhiễu và một số đoạn chồng tiếng.

Đánh giá tối thiểu:

- Speaker label có nhất quán giữa các lượt của cùng một người không.
- Tỷ lệ đổi speaker đúng tại ranh giới lượt nói.
- Số đoạn không gán được và số lần nhầm speaker.
- Diarization Error Rate (DER), báo riêng cách tính overlap/collar để so sánh công bằng.
- Thời gian xử lý và mức dùng RAM/VRAM trên máy mục tiêu.
- Chất lượng căn chỉnh khi một đoạn ASR đi qua ranh giới đổi speaker.

Trước tiên chạy thử trên một tập nhỏ từ `data/raw`, nghe kiểm tra kết quả và hiệu chỉnh cấu hình. Chỉ đặt ngưỡng nghiệm thu số sau khi có baseline và thống nhất cách gán nhãn tham chiếu.

## 8. Kết luận

Hiện dự án phân biệt nhiều speaker khi chọn Gemini, Pyannote hoặc Nemotron; riêng energy chỉ gán `SPEAKER_00`. Đã có căn chỉnh, chạy lại diarization, gộp thủ công và tự đối chiếu nhãn ngắn trong điều kiện nêu ở đầu trang. Cần tiếp tục đo DER và tỷ lệ gộp nhầm trên dữ liệu có nhãn đối chứng; chưa có nhận diện tên thật xuyên cuộc họp.
