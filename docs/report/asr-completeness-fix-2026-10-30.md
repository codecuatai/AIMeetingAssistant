# Sửa Video 11 dừng sớm và thiếu lời

Ngày: 30/10/2026. Báo cáo này ghi kết quả triển khai; [kế hoạch ban đầu](../features/asr-completeness-and-missing-speech-plan.md) giữ lại cả các bước đánh giá rộng hơn chưa thực hiện.

## Thay đổi

### Nhận dạng file dài và bảo toàn timeline

Gemini file ASR dùng các request unary với phần chính 120 giây, thêm 2 giây ngữ cảnh hai bên. Mỗi từ được đưa vào phần chính theo midpoint để không nối lặp toàn bộ overlap; từ trùng nội dung và chồng lấp mạnh ở ranh giới được loại trùng. Timestamp của chunk được chuyển về audio gốc đúng một lần.

Các đoạn giọng rõ từ kết quả trước được trích tối đa 4 giây làm acoustic reference ở đầu request tiếp theo. Nhãn speaker của provider được đối chiếu bằng phần reference, không mặc định nhãn số 0 của hai request là cùng người. Text của reference không xuất hiện trong transcript. Với file nhiều chunk, nhãn ngắn không có reference đáng tin được giữ là unknown thay vì tự công bố thêm một người. Đây không phải xác minh danh tính hay benchmark DER.

Mỗi response lưu model output text/annotations và usage; không lưu input URI, credential hoặc reasoning. Manifest ghi vùng audio, context, prefix reference, response key và lỗi. Cache theo nội dung cho phép tái dùng request đã xong qua revision mới. Cache file cũ trước bản sửa không được dùng lại. Policy validation được version riêng để tái kiểm tra mà không gửi lại toàn bộ audio.

### Không xóa lời do ngưỡng tốc độ

Ngưỡng tốc độ/lặp trở thành thông tin audit; không xóa cả câu chỉ vì vượt 6 đơn vị khoảng trắng/giây. Bộ lọc chỉ nhận diện chữ ký hallucination độc lập khi không có word evidence, không xóa cả lượt vì một cụm nằm bên trong. Timestamp invalid vẫn bị chặn trước khi hoàn tất stage.

Parser so sánh text đầy đủ với annotations, phục hồi text từ byte indices UTF-8 nếu annotation thiếu text, giữ từ không có nhãn speaker ở unknown. Metadata không hợp lệ hoặc timestamp quay lùi được ghi nhận; không bỏ từng từ âm thầm rồi công bố kết quả đầy đủ.

Chunk lỗi được chia đôi để nhận dạng lại tối đa một cấp. Nếu chưa sửa được, stage thất bại với khoảng thời gian cần kiểm tra, giữ các chunk đã hợp lệ và preview chưa final; downstream không chạy từ kết quả này. Không tự đoán offset hoặc dùng LLM viết bù lời.

### Kiểm tra phần đuôi và quota

Khi lời cuối cách hết file 5–15 giây và còn tín hiệu âm thanh, thực hiện thêm một request ngắn có ngữ cảnh để tìm lời đáp cuối. Bước này không yêu cầu nhạc nền phải tạo ra chữ. Không dùng năng lượng tín hiệu để kết luận độ chính xác từng từ.

Các worker chia sẻ limiter Redis theo model: mặc định 3 RPM, 10.000 input TPM ước lượng; dự trù 32 token/giây + 512/request. Bucket bảo thủ dùng chung các credential vì không xác định project từ key. Không có cơ chế nhân quota bằng key cùng project. Quota vẫn có thể trả lỗi; cache giữ các đoạn đã xong. Trong cùng provider, key vừa báo quota không được thử lại cho từng chunk tiếp theo.

Ba biến `GEMINI_ASR_CHUNK_SECONDS`, `GEMINI_ASR_RPM`, `GEMINI_ASR_TPM` đã được thêm vào `.env.example`, `.env` và Compose. Không đổi credential hoặc `AI_MODE=api_key`. Đã build và tạo lại cả ba worker.

Preview upload cập nhật sau mỗi chunk được kiểm tra. Microphone Live API tiếp tục dùng đường streaming riêng.

## Đối chiếu Video 11

Số liệu máy đọc: [JSON kết quả](asr-completeness-fix-2026-10-30.json). Bằng chứng trước sửa: [audit Video 11](video11-asr-gap-audit-2026-10-30.md).

| Chỉ số | Trước sửa | Sau sửa |
| --- | --- | --- |
| Thời lượng audio | 22:37,044 | 22:37,044 |
| Phần chính đã xử lý có checkpoint | Một request dài, không có manifest từng phần | 12 phần, bao phủ 1.357,0438125 giây |
| Timestamp lời cuối | 14:37,3 | 22:31,0 |
| Đoạn transcript | 34 | 54 |
| Ký tự, không tính dấu cách ghép giữa các đoạn | 10.828 | 20.976 |
| “Scrum Master” và “developer team” ở đầu | Thiếu trong cache | Có trong API và DOM |
| Câu 02:33–02:36 | Bị filter xóa | Giữ nguyên nội dung nhận dạng |
| Lời đáp cuối “Ok.” | Không có | 22:30,8–22:31,0 |
| Filter xóa đoạn trong bản chạy mới | — | 0; hai đoạn có tốc độ/lặp bất thường được giữ và audit |

Tất cả phần chính qua kiểm tra ngay, không cần chia nhỏ sửa timing trong lượt Video 11 này. Tail verification tìm thêm một từ. Bản kiểm định sau tái dùng raw cache để không trả phí nhận dạng lại các phần đã xong. Pipeline hoàn tất ASR, diarization, summary và RAG.

Đã xác minh các đoạn lỗi đã biết và toàn bộ input được gửi xử lý. Chưa có bản chép tay toàn file để tuyên bố WER/CER hoặc độ chính xác mọi từ. Video có outro ở phần cuối; timestamp lời cuối và thời lượng container là hai số khác nhau. Không gọi toàn bộ phần đuôi là im lặng.

## Kiểm thử

- 102 worker tests passed; Ruff passed.
- Regression: câu 20 âm tiết/3,31 giây; annotation thiếu metadata/text; byte index UTF-8; text/annotation mismatch; timestamp reset; voiced gap và đuôi im lặng; bounded repair; cache/resume; context boundary và nhãn reference; lời đáp cuối cạnh nhạc nền; preview không final khi lỗi.
- Redis thật: hai client dùng chung bucket, chặn lượt thứ tư trong cửa sổ RPM và chặn tổng token vượt TPM; key có expiry. Dữ liệu test được xóa sau kiểm tra.
- Playwright/Chrome trên meeting thật: đầu file có các thuật ngữ, câu 02:33 được giữ, lời “Ok.” và mốc 22:30 có trong DOM; không có page error.
- Đối chiếu `.env`/template theo tên biến, không in giá trị credential.

Audio, transcript đầy đủ, checkpoint, raw response chẩn đoán và ảnh UI nằm trong thư mục đã ignore `artifacts/e2e/pcm-streaming-2026-10-30/asr-gap-audit/`. Output cache trong object store là dữ liệu cuộc họp, cần cùng chính sách quyền truy cập/retention với audio.

## Phạm vi còn lại

Đây là bản sửa cho hai ca mất nội dung/timeline đã tái hiện, kèm phát hiện thất bại thay vì công bố thành công. Chưa triển khai toàn bộ trạng thái chất lượng UI mới hoặc trình sửa tay theo từng vùng trong kế hoạch. Năng lượng tín hiệu không phát hiện được mọi từ ngắn bị model bỏ; các thuật ngữ và nhãn speaker vẫn cần kiểm duyệt theo mục đích sử dụng.
