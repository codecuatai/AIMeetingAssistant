# Báo cáo E2E spinner khi ghi âm trực tiếp

**Ngày:** 30/10/2026  
**Trạng thái:** E2E focused realtime passed  
**Kịch bản:** [`scripts/e2e_live_transcript.cjs`](../../scripts/e2e_live_transcript.cjs) với `E2E_ONLY_REALTIME=1`  
**Kết quả JSON:** [`live-transcript-and-audio.json`](../../artifacts/e2e/realtime-spinner-2026-10-30/live-transcript-and-audio.json)

## Kết quả

- Tab **Ghi âm** hiện spinner khi cuộc họp ở trạng thái `RECORDING`.
- Tab **Xử lý âm thanh** hiện bước **Thu và tiền xử lý âm thanh trực tiếp** có spinner. E2E xác nhận CSS animation đang chạy (`animationName: spin`, `animationPlayState: running`).
- Tab **ASR / Bản ghi** hiện spinner trong lúc API gọi ASR; trạng thái `processingStatus=RUNNING` được đọc qua API và CSS animation được xác nhận đang chạy.
- Timeline Audio tự đổi theo trạng thái cuộc họp: trong lúc ghi chỉ hiện ba bước phù hợp (thu âm trực tiếp, tiền xử lý microphone và ASR theo đoạn); không hiện “Đã nhận tệp” hoặc các artifact FFmpeg đang chờ. Sau khi dừng, timeline batch với các bước artifact gốc mới xuất hiện.
- Giao diện không render khung transcript tạm ở tab Ghi âm hoặc ASR; ghi âm vẫn tiếp tục khi chuyển tab.
- Khi dừng, file `ORIGINAL_MEDIA` được upload thành công. E2E chặn dispatch pipeline hậu xử lý để tránh chạy job tóm tắt không liên quan trong bài test.

Ảnh E2E: [tab Xử lý âm thanh trong lúc ghi](../../artifacts/e2e/realtime-spinner-2026-10-30/audio-live-processing.png) · [tab ASR không có transcript tạm](../../artifacts/e2e/realtime-spinner-2026-10-30/recording-without-draft.png).

## Vì sao các bước âm thanh vẫn ghi “Chờ xử lý”

Các artifact riêng của FFmpeg như giảm vọng, khử nhiễu, VAD và normalize hiện chạy trong pipeline sau khi dừng ghi âm. Khi đang thu, trình duyệt capture/mix nguồn đã chọn, áp dụng xử lý microphone và gửi đoạn tới ASR. UI đổi sang timeline live phù hợp, bỏ “Đã nhận tệp” và không trộn các artifact batch đang chờ vào luồng realtime. Sau khi dừng, timeline batch trở lại để theo dõi từng artifact.

## Giới hạn

E2E này kiểm tra spinner, timeline đổi theo mode, ẩn preview trong UI, chuyển tab và upload file gốc; chưa chứng minh streaming ASR end-to-end hoặc diarization realtime. API hiện còn xử lý ASR theo container audio ngắn và lưu kết quả chunk nội bộ. Transcript final có speaker vẫn được pipeline batch chốt sau khi dừng. Chi tiết ở [báo cáo triển khai streaming](./live-recording-streaming-implementation-2026-10-30.md).
