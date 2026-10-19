# Thu âm realtime và transcript

| Trạng thái | Partial / Prototype |
| --- | --- |
| Dành cho | Product, Frontend, Backend, AI/audio |
| Bằng chứng | Code realtime + test liên quan; chưa có latency/quality benchmark |

## Tóm tắt cho người dùng

Khi đang họp, người dùng có thể bật ghi âm và xem bản ghi xuất hiện theo từng đoạn. Bản ghi trực tiếp là bản tạm để theo dõi; sau khi dừng họp, pipeline offline mới tạo kết quả đầy đủ hơn.

## 1. Mục tiêu

Thu đồng thời microphone/system audio trong browser, gửi dữ liệu theo chunk và hiển thị transcript provisional/final.

## 2. Kỹ thuật và công nghệ hiện tại

- Browser: `MediaRecorder` tạo WebM chunk khoảng 1.5 giây; Web Audio API trộn các nguồn audio.
- Transport: WebSocket gửi metadata JSON và binary WebM.
- API: realtime session, event envelope và buffer transcription.
- ASR: Faster-Whisper local mặc định hoặc Groq/OpenAI-compatible adapter; realtime hiện không phải Soniox WebSocket.
- Batch text processing: normalize/filter transcript trong worker trước khi đưa vào pipeline verified. Realtime route hiện chưa chạy đầy đủ filter chain này.

## 3. Luồng hiện tại

1. `live-recording-panel.tsx` xin quyền và tạo MediaRecorder.
2. Client gửi chunk audio qua WebSocket.
3. API buffer/chuyển chunk tới ASR adapter.
4. Runtime phát `transcript.partial` hoặc `transcript.finalized`.
5. UI cập nhật transcript và audio player.

## 4. Trạng thái

**Partial:** capture, WebSocket, ASR adapter, transcript event và batch text filters đã có. EchoGate, duplicate suppression, realtime text filters và transcript retract chưa được nối đầy đủ vào realtime runtime.

## 5. Liên kết implementation

- Frontend: `apps/web/src/components/workspace/live-recording-panel.tsx`
- API realtime: `services/api/src/modules/realtime/`
- Worker ASR: `services/worker/src/pipelines/speech_to_text/`
- Audio filters: `services/worker/src/pipelines/audio_preprocessing/`
- Kiến trúc: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)

## 6. Target chưa hoàn thiện

AudioWorklet PCM 16 kHz, Soniox streaming, backpressure/sample clock, AEC runtime, reconnect reconciliation và benchmark latency < 1.5 giây vẫn là target/planned.
