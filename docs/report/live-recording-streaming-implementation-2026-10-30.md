# Báo cáo triển khai bản ghi trực tiếp và ASR preview

**Ngày:** 30/10/2026  
**Trạng thái:** Đã triển khai preview theo chunk và cập nhật UI spinner/ẩn preview; true streaming ASR và diarization trực tiếp còn thiếu  
**Kế hoạch:** [Ghi âm trực tiếp, ASR streaming và gắn nhãn người nói](../features/live-recording-streaming-plan.md)

## 1. Mục tiêu

Cho người dùng thấy bản nhận dạng trong lúc ghi âm thay vì đợi dừng ghi hoặc gọi nó là “Bản ghi tạm”. Giữ nguyên file audio gốc và pipeline batch sau ghi âm.

## 2. Đã thay đổi

- Browser gửi các container WebM độc lập khoảng **2,5 giây** qua WebSocket thay vì khoảng 10 giây. Recorder chính vẫn giữ file đầy đủ; upload và batch xử lý sau khi dừng không bị thay đổi.
- Trước ASR, browser vẫn áp dụng xử lý capture hiện có: echo cancellation, noise suppression và auto gain cho microphone, sau đó trộn với tab/system audio bằng Web Audio. Chuỗi FFmpeg batch không được chạy lại trên từng chunk.
- Tab Ghi âm không còn hiển thị khung văn bản nhận dạng tạm. Tab ASR chỉ hiển thị transcript chính thức đã nạp; preview chunk chưa có speaker được ẩn và thay bằng trạng thái đang nhận dạng.
- Trong lúc meeting ở trạng thái `RECORDING`, tab Audio báo xử lý capture trực tiếp. API lưu `processingStatus` của preview là `RUNNING` quanh mỗi lần gọi ASR; tab ASR và dòng ASR chỉ quay trong khoảng đó. Dòng diarization chỉ quay khi stage diarization thật sự `RUNNING`, không gắn nhãn speaker đoán.
- Khi mở tab khác trong lúc ghi, banner trạng thái có spinner và cho biết audio/ASR đang xử lý.
- API tích lũy preview text theo meeting revision, trả kèm segment có `sourceId` ổn định theo chunk, mốc thời gian đã cộng offset toàn cuộc họp và cờ `isFinal: false`.
- Preview gắn `SPEAKER_UNKNOWN` thay vì nhãn giả `SPEAKER_01` từ provider ASR. Pipeline batch hiện hữu tiếp tục tạo transcript chính thức và diarization sau khi file được lưu.
- Cập nhật tài liệu feature/API, E2E selector và kiểm thử API cho segment nhiều chunk, mốc thời gian tuyệt đối, nhãn chưa xác định và cô lập revision.

## 3. Luồng hiện tại sau thay đổi

```text
Microphone/tab audio
   → MediaRecorder chính giữ audio gốc
   → recorder preview tạo WebM 2,5 giây
   → WebSocket → ASR xử lý từng container hoàn chỉnh
   → API cộng offset và lưu preview segment
   → preview được lưu nội bộ, UI không render nội dung chưa có speaker xác nhận
   → dừng ghi → upload audio gốc → pipeline batch ASR + diarization
```

Đây là **near-real-time theo chunk**, chưa phải PCM frame liên tục gửi vào một phiên model streaming. Thời gian chờ thực tế gồm tối đa khoảng 2,5 giây thu chunk, thời gian xử lý của provider và nhịp cập nhật UI; chưa đo latency P50/P95 nên chưa thể xác nhận mục tiêu 1,5 giây.

## 4. Kết quả kiểm tra

- API: `python -m pytest services/api/tests -q` — toàn bộ API tests qua. Cần thêm `PYTHONPATH=packages/ai-runtime/src;services/api/src` để import workspace runtime.
- Web TypeScript: `pnpm --filter @ai-meeting/web typecheck` — qua (chạy lại sau khi Next build sinh `.next/types`; lượt chạy đồng thời với build bị race và được bỏ).
- Web ESLint: `pnpm --filter @ai-meeting/web lint` — qua.
- Production build: `pnpm --filter @ai-meeting/web build` — qua.
- Playwright E2E: chưa chạy trong lượt này; script hiện cần API/web/worker Compose đang chạy, audio fixture và thực thi ASR thật. Các screenshot/report E2E đã có sẵn trong working tree được giữ nguyên.

## 5. Giới hạn và bước tiếp theo

1. Provider hiện tại của API nhận file/segment hoàn chỉnh; do đó chunk ngắn hơn giảm thời gian chờ nhưng chưa tạo ASR token streaming liên tục. Để đạt latency nhỏ hơn và ngữ cảnh câu tốt hơn, cần chọn provider/model streaming thật và bổ sung adapter phiên giữ trạng thái.
2. Diarization streaming chưa được triển khai. Preview giữ `SPEAKER_UNKNOWN` để không gán sai. Speaker labels đáng tin cậy chỉ xuất hiện sau pipeline batch. Để gắn nhãn từng người ngay trong lúc ghi, cần provider diarization streaming và logic ổn định speaker ID qua các chunk.
3. Transcript batch có thể khác preview vì batch dùng audio đầy đủ, filter và diarization. UI hiện thay preview bằng transcript chính thức theo luồng hiện có; chưa có revision diff để báo từng câu bị sửa.
4. Chưa benchmark WER/CER, DER, overlap, chi phí, tài nguyên hoặc latency trên tập họp đã gán nhãn.

5. UI hiện đang ẩn preview text để không trình bày một bản nháp thiếu speaker như transcript cuối. Do backend chưa phát utterance final kèm speaker trong phiên, tab ASR sẽ chỉ có trạng thái “Đang chờ câu nói được chốt” cho tới khi pipeline batch có transcript. Điều này loại bỏ hiển thị “Bản ghi tạm”, nhưng chưa đạt trải nghiệm transcript final realtime mà kế hoạch đặt ra.

6. Spinner Audio trong lúc ghi biểu thị xử lý capture phía trình duyệt (mix, echo cancellation, noise suppression, auto gain). Các artifact FFmpeg theo từng bước chỉ sinh sau khi file gốc được lưu; UI nêu rõ khác biệt này để không tạo ấn tượng các file trung gian đã có.

7. Ảnh giao diện gửi sau đó vẫn còn chữ “Bản ghi tạm” vì `localhost:3000` đang chạy image Docker web cũ, tạo trước khi sửa UI. Đã build và recreate riêng service `web`; `/` trả HTTP 200 và bundle mới không còn chuỗi “Bản ghi tạm”. Không restart service `api` để tránh cắt phiên ghi âm đang mở. Tab trình duyệt đã nạp bundle cũ cần được tải lại sau khi dừng phiên hiện tại.

Kết quả này hoàn tất phần gửi chunk ngắn, sửa mốc thời gian, ẩn preview transcript chưa xác nhận và đồng bộ trạng thái xử lý trên UI. Chưa hoàn tất mục tiêu của plan về model-level ASR streaming và nhận diện người nói live; cần hoàn thành các giai đoạn lựa chọn provider, diarization streaming, lưu utterance final thay vì batch overwrite và benchmark trước khi gọi tính năng là transcript streaming hoàn chỉnh.
