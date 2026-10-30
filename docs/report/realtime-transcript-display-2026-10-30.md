# Báo cáo hiển thị transcript trong lúc ghi âm

**Ngày:** 30/10/2026  
**Trạng thái:** Đã triển khai; E2E realtime passed  
**Bài E2E:** [`scripts/e2e_live_transcript.cjs`](../../scripts/e2e_live_transcript.cjs)  
**Kết quả:** [`live-transcript-and-audio.json`](../../artifacts/e2e/realtime-transcript-visible-2026-10-30/live-transcript-and-audio.json)

## Nguyên nhân

API đã nhận dạng audio thành từng đoạn và lưu `transcriptPreview`, nhưng tab **ASR / Bản ghi** chỉ render `fixture.transcript`—dữ liệu transcript chính được lưu sau pipeline. Vì vậy UI có spinner khi chunk đang chạy nhưng không dùng các đoạn preview đã nhận dạng để vẽ danh sách; nội dung chỉ xuất hiện sau khi dừng và pipeline lưu transcript.

## Thay đổi

- Khi cuộc họp đang `RECORDING`, ghép các segment trong `transcriptPreview` vào danh sách Bản ghi theo mốc thời gian. Mỗi đoạn xuất hiện ngay sau khi ASR xử lý xong, không cần chờ dừng ghi.
- Không tạo thêm khung “Bản ghi tạm”; các đoạn live xuất hiện ngay trong danh sách Bản ghi và mang nhãn **Realtime**.
- Speaker của các đoạn đang live hiển thị **Đang xác định người nói**. Luồng ASR theo chunk hiện chưa diarize; nhãn speaker sẽ được pipeline xác định sau khi dừng ghi. Các thao tác chạy lại/gộp speaker bị ẩn trong khi ghi.
- Banner cuộc họp nói rõ bản ghi cập nhật theo chunk và có liên kết tới tab Bản ghi.
- Khi cuộc họp không còn ở trạng thái ghi âm, các preview không được ghép vào danh sách; dữ liệu transcript chính tiếp tục được sử dụng.

## Kiểm tra

- Web typecheck và lint: passed.
- Docker web production build: passed; container web được recreate.
- Focused E2E: passed; xác nhận một câu từ preview xuất hiện trong `.transcript-list` trước khi dừng ghi, spinner ASR vẫn chạy, không tạo khung transcript tạm riêng và file gốc được upload sau khi dừng.
- E2E đo độ trễ realtime (3 lần chạy liên tiếp): cả 3 lần đều `passed`. Kết quả đầu tiên xuất hiện sau trung bình **11,86 giây** kể từ lúc bắt đầu ghi; mỗi lần đã bao phủ khoảng **8,00 giây audio** và còn khoảng **3,85 giây** cho ASR + API + cập nhật UI. Khoảng đo thực tế là **3,54–4,13 giây**.

Ảnh E2E: [Bản ghi đang cập nhật trong lúc ghi](../../artifacts/e2e/realtime-transcript-visible-2026-10-30/recording-without-draft.png).

Các báo cáo đo mới: [lần 1](../../artifacts/e2e/realtime-latency-2026-10-30/live-transcript-and-audio.json), [lần 2](../../artifacts/e2e/realtime-latency-2026-10-30-run2/live-transcript-and-audio.json), [lần 3](../../artifacts/e2e/realtime-latency-2026-10-30-run3/live-transcript-and-audio.json).

## Sửa lỗi hallucination realtime

Thử nghiệm A/B trên cùng audio cho thấy cửa sổ 2,5 giây khiến cả Faster-Whisper và Gemini có thể đoán ra câu quảng bá video không có trong audio. Realtime preview hiện dùng cửa sổ 8 giây để giữ ngữ cảnh, cập nhật theo từng cửa sổ; API cũng lọc các mẫu CTA video rõ ràng trước khi lưu preview. Đây là lớp bảo vệ cho preview, còn transcript cuối vẫn chạy pipeline đầy đủ với VAD và bộ lọc batch.

## Chốt sau khi dừng ghi

Trước đây nút Dừng ghi âm upload file rồi dispatch pipeline, khiến worker chạy ASR toàn bộ audio lần thứ hai và thay thế nội dung realtime. Luồng REALTIME_STREAMING hiện chờ cửa sổ cuối hoàn tất, sau đó worker tái sử dụng checkpoint `ASR_PREVIEW` làm đầu vào `SPEECH_TO_TEXT`. Vì vậy không còn nhận dạng lại toàn bộ audio; pipeline sau dừng chỉ tiếp tục tiền xử lý cần cho diarization và chốt nhãn người nói. Trong thời gian đó giao diện vẫn giữ các câu realtime, không quay về màn hình rỗng.

## Giới hạn

Độ trễ vẫn phụ thuộc thời gian thu chunk và provider ASR; với cửa sổ 8 giây hiện tại, người dùng sẽ thấy transcript trễ khoảng 8 giây thu audio + 3–4 giây xử lý trong cấu hình E2E này. Nếu provider chậm hoặc máy tải cao, độ trễ có thể tăng. Speaker diarization chưa chạy trực tiếp theo chunk, nên tên/nhãn speaker cuối cùng vẫn được chốt sau khi dừng ghi và chạy hậu xử lý trên audio đầy đủ.
