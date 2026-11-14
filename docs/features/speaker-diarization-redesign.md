# Thiết kế lại phân tách người nói

## Vấn đề quan sát được

- Gemini 3.5 Transcribe trả cả từ và nhãn người nói theo các khúc 120 giây. Tại 01:04 của bản ghi kiểm thử, phản hồi thô đã nhận ra một người nói khác (`spk:1`), nhưng nhãn này chỉ kéo dài 0,8 giây. Pipeline hạ nhãn ngắn xuống `SPEAKER_UNKNOWN` rồi làm mượt sang `SPEAKER_00` vì hai lượt hai bên đều là `00`.
- Ở các đoạn dài giữa và cuối cuộc họp, Gemini nhiều lần đổi nhãn cho cùng một giọng. Mẫu giọng WeSpeaker độc lập phân biệt được hai giọng rõ ràng và phát hiện các đoạn bị đảo nhãn.
- Sửa nhãn trong một cuộc họp được lưu theo revision của cuộc họp đó. Xóa cuộc họp xóa cả điều chỉnh; tải lại cùng tệp là một cuộc họp mới.

## Luồng mới

1. Chuẩn hóa âm thanh một lần; lưu WAV mono PCM16 và các mốc thời gian gốc.
2. Gemini ASR cung cấp chữ và mốc từng từ. Nhãn Gemini là đề xuất ban đầu, không phải bằng chứng duy nhất về danh tính giọng.
3. Căn từng từ với các lượt nói, giữ `SPEAKER_UNKNOWN` cho câu ngắn không chắc chắn. Chỉ làm mượt khoảng trống dưới 0,25 giây, không gán lại cả một câu ngắt lời.
4. Với cuộc họp có đúng hai giọng đã có đủ mẫu dài, lấy hai mẫu ít nhất 4 giây cho mỗi giọng. WeSpeaker tạo vector giọng độc lập. Chỉ dùng mẫu khi hai mẫu cùng giọng tương đồng và hai giọng khác biệt rõ.
5. Kiểm tra các lượt từ 3 giây trở lên. Với lượt dài từ 30 giây, kiểm tra ba cửa sổ. Chỉ đổi nhãn khi tất cả cửa sổ cùng nghiêng về giọng kia, độ tương đồng đạt ngưỡng và chênh lệch đủ lớn. Lưu bằng chứng `sourceId`, nhãn trước/sau và biên độ trong checkpoint.
6. Áp điều chỉnh người dùng sau cùng để chúng có ưu tiên cao hơn mô hình. Một câu quá ngắn vẫn có thể cần nghe và xác nhận bằng tay.

## Phạm vi và giới hạn

- Lớp WeSpeaker là kiểm tra bảo thủ cho **hai giọng đã thiết lập**, tránh tự suy ra nhãn trong cuộc họp nhiều người hoặc giọng tham chiếu không nhất quán. Nếu model không tải được, pipeline giữ nhãn chính và báo trạng thái `unavailable` trong audit.
- Không thể đảm bảo nhận diện đúng một câu 0,8 giây: thử trên bản ghi này cho thấy cả pyannote Community-1 lẫn WeSpeaker đều không đủ chứng cứ để đồng nhất nó với giọng xuất hiện về sau. Giao diện phải cho phép sửa riêng câu đó.
- Nhãn `SPEAKER_00`/`02` là mã nội bộ của từng cuộc họp. Khi xóa cuộc họp, không tự giữ mẫu giọng hay sửa nhãn ở kho chung để tôn trọng thao tác xóa dữ liệu.

## Kiểm chứng trước khi mở rộng

- Tập chuẩn gán tay cần có ít nhất câu 01:04, các đoạn đảo nhãn 04:48–12:00, đoạn 12:25–22:26 và những tiếng đáp ngắn cuối bài.
- Đo tỷ lệ gán đúng người nói theo thời gian và theo phát ngôn, số nhãn sai có độ tin cậy cao, thời gian chạy CPU và số lần model không tải được.
- Chỉ mở rộng lớp kiểm tra sang 3+ người sau khi có dữ liệu đánh giá. Không dùng ngữ nghĩa câu nói hoặc vị trí trước/sau làm bằng chứng duy nhất của giọng.
