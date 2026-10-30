# Báo cáo Daily Scrum — 24/10/2026

**Cập nhật ngày 29/10/2026:** đã triển khai ba chế độ API/local/auto, tự chuyển local khi API hết quota và đối chiếu tự động để gộp nhãn giọng ngắn trong cùng bản ghi. Xem [báo cáo triển khai và kiểm thử mới](ai-auto-and-speaker-corrections-2026-10-29.md). Nội dung bên dưới giữ nguyên vấn đề tại buổi Scrum 24/10; nhận diện tên thật xuyên cuộc họp và benchmark WER/DER vẫn chưa hoàn thành.

## Vấn đề 1: Chưa có dữ liệu offline cho cuộc họp Daily Scrum

**Mô tả:** Hiện chưa có dữ liệu offline để sử dụng hoặc tham khảo trong cuộc họp Daily Scrum, chỉ có dữ liệu từ cuộc họp online vì vậy rất khó đánh giá chính xác được chất lượng xử lý âm thanh.



## Vấn đề 2: Chuyển từ mô hình dùng qua API sang mô hình chạy local

**Mô tả:** Cần chuyển các mô hình hiện đang sử dụng thông qua API sang các mô hình được triển khai và chạy local vì đảm bảo tính bảo mật các cuộc họp nội bộ của doanh nghiệp cần được đảm bảo bảo mật dữ liệu vì vậy suwr dụng các model local sẽ an toàn hơn, tính năng realtime cuộc hội thoại trở thành tính năng phát triển sau.

**Hướng xử lý đề xuất:** Khảo sát các mô hình local phù hợp, thử nghiệm với tác vụ hiện tại và lập kế hoạch chuyển đổi.


## Vấn đề 3: Đánh giá chất lượng các mô hình ASR và diarization

**Mô tả:** Cần đánh giá chất lượng của ba mô hình ASR và mô hình diarization đang được xem xét/sử dụng show các model đã sử dụng trong dự án, ưu nhược điểm, ... để có thể so sánh và lựa chọn mô hình phù hợp cho dự án.



## Vấn đề 4: Nhận diện người nói (speaker-identification)

**Mô tả:** Cần xây dựng hoặc hoàn thiện tính năng nhận diện ai là người đang nói trong phần `speaker-identification` thuộc thư mục `feature`.

**Ảnh hưởng:** Nếu chưa xác định được người nói, nội dung cuộc họp có thể chưa được gắn chính xác với từng thành viên.

**Hướng xử lý đề xuất:** Kiểm tra phần `speaker-identification` trong thư mục `feature`, xác định đầu vào và cách đối chiếu người nói, sau đó thử nghiệm độ chính xác trên dữ liệu cuộc họp.
