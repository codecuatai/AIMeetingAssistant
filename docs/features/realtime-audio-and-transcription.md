# Thu âm cuộc họp và xử lý transcript theo pipeline

| Trạng thái | Implemented locally / Batch after recording |
| --- | --- |
| Dành cho | Product, Frontend, Backend, AI/audio |
| Bằng chứng | UI MediaRecorder/upload, worker batch và WebSocket backend; chưa có latency/quality benchmark |

## Tóm tắt cho người dùng

Người dùng mở tab **Ghi âm**, chọn nguồn âm thanh và bấm một nút để bắt đầu. Sau khi dừng, file ghi âm được phát lại ngay từ browser và được upload thành `ORIGINAL_MEDIA`. Worker chạy tuần tự media/audio → transcript; sau đó extraction và RAG chạy song song.

## 1. Mục tiêu

Thu đồng thời microphone/system audio trong browser và lưu một file ghi âm hoàn chỉnh để xử lý theo từng stage.

## 2. Kỹ thuật và công nghệ hiện tại

- Browser: `MediaRecorder` tạo WebM chunk khoảng 1.5 giây; Web Audio API trộn các nguồn audio.
- Transport: API recording lifecycle và upload file WebM sau khi dừng.
- API: nhận trạng thái ghi âm, lưu asset và dispatch pipeline.
- ASR: Faster-Whisper local mặc định hoặc Groq/OpenAI-compatible adapter trong worker batch.
- Batch text processing: normalize/filter transcript trong worker trước khi đưa vào pipeline verified. Realtime route hiện chưa chạy đầy đủ filter chain này.

## 3. Luồng hiện tại

1. Tab `Ghi âm` xin quyền microphone và system/tab audio.
2. `MediaRecorder` lưu các chunk vào bộ nhớ trình duyệt.
3. Khi dừng, client ghép chunk thành file WebM, tạo `Blob URL` để nghe ngay, rồi upload lên API.
4. API dispatch chuỗi bắt buộc `process_media → process_speech`.
5. Khi transcript/speaker alignment xong, `extract_meeting` và `index_rag` chạy độc lập bằng Celery chord.
6. API lưu transcript sau `process_speech`, trước khi hai nhánh summary/RAG hoàn tất. UI hiện chỉ poll trạng thái meeting trong lúc pipeline chạy và tải lại transcript, summary, asset khi meeting chuyển sang `VERIFIED_READY`, `EXPORTED` hoặc `FAILED`; vì vậy transcript mới chưa tự xuất hiện ở tab `Bản ghi` ngay sau `process_speech`.

## 4. Trạng thái

**Implemented locally:** capture, upload và batch pipeline đã được nối. WebSocket transcription có route/backend riêng nhưng UI ghi âm hiện không gọi route này.

## 5. Liên kết implementation

- Frontend: `apps/web/src/components/workspace/live-recording-panel.tsx`
- API realtime: `services/api/src/modules/realtime/`
- Worker ASR: `services/worker/src/pipelines/speech_to_text/`
- Audio filters: `services/worker/src/pipelines/audio_preprocessing/`
- Kiến trúc: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)

## 6. Target chưa hoàn thiện

AudioWorklet PCM 16 kHz, Soniox streaming, AEC runtime và benchmark chất lượng/latency vẫn là target/planned.
