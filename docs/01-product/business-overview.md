# Tổng quan nghiệp vụ

## Sản phẩm này làm gì?

AI Meeting Assistant hỗ trợ nhóm kỹ thuật biến nội dung cuộc họp thành bản ghi, các điều đã thống nhất và danh sách việc cần làm. Người dùng có thể tải file ghi âm/video hoặc ghi âm trực tiếp, sau đó mở lại đúng đoạn âm thanh làm căn cứ cho từng nội dung quan trọng.

Sản phẩm là **MVP local đang phát triển**, chưa phải dịch vụ production hoàn chỉnh. Những gợi ý do AI tạo ra vẫn cần người phụ trách xem lại trước khi gửi cho nhóm hoặc dùng làm hồ sơ chính thức.

## Giá trị đối với doanh nghiệp

- Giảm thời gian nghe lại và viết biên bản sau cuộc họp.
- Giảm rủi ro biến một ý kiến đang thảo luận thành quyết định đã chốt.
- Làm rõ việc nào chưa có người phụ trách.
- Cho phép kiểm tra lại câu nói và thời điểm thay vì chỉ tin vào bản tóm tắt.
- Tạo nền tảng để đo chất lượng transcript, extraction và quy trình review.

## Luồng sử dụng

```text
Tạo cuộc họp
    ↓
Tải file hoặc ghi âm trực tiếp
    ↓
Chuyển giọng nói thành bản ghi
    ↓
Gợi ý người nói, tóm tắt, quyết định và việc cần làm
    ↓
Người phụ trách xem lại bằng chứng và xác nhận
    ↓
Hỏi đáp hoặc xuất biên bản
```

## Hiện đã dùng được

| Nhu cầu | Trạng thái thực tế |
| --- | --- |
| Tạo và theo dõi cuộc họp | Có trong local MVP và có test |
| Tải media và kiểm tra file | Có kiểm tra kích thước, loại file và magic bytes |
| Ghi âm trực tiếp | UI dùng MediaRecorder, phát lại file tại browser, rồi upload và chạy pipeline batch sau khi dừng; WebSocket transcription hiện chỉ có ở backend |
| Bản ghi tiếng Việt | Worker mặc định dùng Faster-Whisper local; cũng có adapter Groq/OpenAI-compatible hoặc sidecar. Chất lượng chưa được benchmark trên dữ liệu họp thật |
| Tóm tắt có trích dẫn | API vertical slice kiểm tra mọi source ID và quote; verifier của worker hiện chưa từ chối item có lẫn source hợp lệ và source không tồn tại |
| Cảnh báo việc chưa có người phụ trách | Có trong contract/domain rule |
| Người dùng xem lại và xác nhận | Có local review flow; authorization/audit production chưa hoàn chỉnh |
| Hỏi đáp sau cuộc họp | Có lexical retrieval và citation cơ bản |
| Xuất biên bản | API hiện có Markdown/JSON; worker có renderer PDF |

## Chưa nên hiểu là đã hoàn tất

- Tách nhiều người nói chính xác bằng Pyannote hoặc model diarization production.
- Dịch thuật realtime bằng Qwen hoặc provider tương đương.
- AudioWorklet PCM 16 kHz, Soniox streaming và echo suppression hai tầng hoàn chỉnh.
- Phân quyền người dùng theo meeting, asset, chat, WebSocket và export trong từng bản cài; schema organization hiện có vẫn cần được enforcement nếu sử dụng nhiều organization.
- Benchmark WER, DER, latency, hallucination, chi phí và usability trên dữ liệu họp thật.
- Retention, audit, secret management, monitoring và incident response ở mức production.

## Nguyên tắc sử dụng trong doanh nghiệp

1. Nội dung AI tạo ra là **đề xuất**, không tự động là biên bản chính thức.
2. Mọi quyết định hoặc việc cần làm nên có đoạn nói gốc để người phụ trách kiểm tra.
3. Không đưa dữ liệu họp nhạy cảm lên provider cloud nếu chưa có chính sách đồng ý và xử lý dữ liệu.
4. Mỗi doanh nghiệp dùng một bản cài và kho dữ liệu riêng; trước khi đưa dữ liệu thật vào, phải hoàn thiện kiểm tra quyền giữa người dùng/cuộc họp trong bản cài đó. Xem [điều kiện tự host](../07-operations/self-hosted-deployment.md).

## Đọc tiếp

- Phân tích kỹ thuật theo tính năng: [`../features/`](../features/)
- Phạm vi và mục tiêu sản phẩm: [`master-prd.md`](master-prd.md)
- Trạng thái code và test: [`../07-operations/quality-and-release.md`](../07-operations/quality-and-release.md)
- Hướng dẫn chạy local: [`../00-getting-started.md`](../00-getting-started.md)
