# Thu âm cuộc họp và xử lý transcript theo pipeline

| Trạng thái | Implemented locally / Batch after recording |
| --- | --- |
| Dành cho | Product, Frontend, Backend, AI/audio |
| Bằng chứng | Code realtime + test liên quan; chưa có latency/quality benchmark |

## Tóm tắt cho người dùng

Người dùng mở tab **Ghi âm**, chọn nguồn âm thanh và bấm một nút để bắt đầu. Sau khi dừng, file ghi âm được upload và đi qua pipeline media, ASR, diarization, extraction và verification. Transcript chỉ hiển thị sau khi pipeline tạo bản ghi đầy đủ.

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
3. Khi dừng, client ghép chunk thành file WebM và upload lên API.
4. API dispatch pipeline media → ASR → diarization → extraction → verification.
5. Tab `Bản ghi` hiển thị transcript đầy đủ sau khi worker hoàn tất.

## 4. Trạng thái

**Implemented locally:** capture, upload và batch pipeline đã được nối. Realtime transcript/WebSocket transcription được giữ ở backend contract nhưng không còn được gọi từ UI để tránh tạo hai luồng xử lý cạnh tranh.

## 5. Liên kết implementation

- Frontend: `apps/web/src/components/workspace/live-recording-panel.tsx`
- API realtime: `services/api/src/modules/realtime/`
- Worker ASR: `services/worker/src/pipelines/speech_to_text/`
- Audio filters: `services/worker/src/pipelines/audio_preprocessing/`
- Kiến trúc: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)

## 6. Target chưa hoàn thiện

AudioWorklet PCM 16 kHz, Soniox streaming, AEC runtime và benchmark chất lượng/latency vẫn là target/planned.
