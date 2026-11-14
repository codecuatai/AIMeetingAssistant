# Triển khai ghi âm PCM/API streaming

Ngày: 30/10/2026. Luồng mới đã triển khai, build và chạy trên Compose local. Đây là kết quả pilot, chưa phải chứng nhận mọi từ đều xuất hiện trong 1 giây trên mọi mạng.

## Hành vi hiện tại

- Micro/tab audio được giữ ở nhánh MediaRecorder để nghe lại; nhánh AudioWorklet resample có trạng thái sang PCM16 mono 16 kHz, gửi frame 100 ms.
- API duy trì phiên Gemini Live Transcription. Giả thuyết partial cập nhật trực tiếp trong danh sách Bản ghi và phần phụ đề ở tab Ghi âm; final thay đúng đoạn đó, không nhân đôi câu.
- Chữ không phải đợi polling 1 giây hoặc đợi xác định người nói. Phần đang nói có thể được sửa lại trước khi chốt. Source ID `s1`, `s2`, ... được cấp từ đầu.
- UI tự cuộn khi đang xem cuối danh sách, giữ vị trí khi người dùng đọc lại. Đổi tab vẫn tiếp tục capture. Snapshot polling cũ không được ghi đè chữ mới từ WebSocket.
- Final được checkpoint vào PostgreSQL trước khi phát event. Cursor và revision guard ngăn snapshot cũ/legacy ghi đè snapshot v2. Partial checkpoint định kỳ, không ghi DB theo từng từ.
- Socket mất ngắn có thể nối lại vào cùng provider; gửi lại frame chưa nhận theo watermark, chống trùng sequence. Client giữ tối đa khoảng 5 giây audio chưa ack; provider được giữ tối đa 10 giây sau disconnect.
- Mở provider thay thế trước, drain phiên cũ ở ranh giới chuyển rồi tiếp tục gửi frame đang chờ. Mặc định chuyển sau 480 giây, đồng thời xử lý GoAway. Timeline sample và source ID không reset.
- Khi dừng, upload file gốc song song với drain; chỉ dispatch sau khi cả hai kết thúc. Không biến partial thành final khi timeout. Worker chỉ reuse stream v2 đã finalize/đủ coverage/toàn bộ segment final.
- Phiên incomplete được xử lý file ở revision phục hồi, giữ checkpoint cũ. Ghi âm có checkpoint IndexedDB; sau refresh người dùng có thể lưu/xử lý phần audio đã checkpoint. Heartbeat hạn chế khôi phục nhầm khi phiên khác còn thu.
- Model/provider streaming được ghi riêng trong metadata ASR; cấu hình batch vẫn quyết định diarization và các bước hậu xử lý.

## Bằng chứng đo được

Nguồn thử: đoạn tiếng Việt 20 giây lấy từ case họp số 11 trong dữ liệu local, khoảng 90–110 giây. Trình duyệt Chrome headless nhận Web Audio phát theo thời gian thật với mốc bắt đầu xác định; AudioWorklet, WebSocket, PostgreSQL và Gemini Live đều chạy thật. Đây là input audio mô phỏng trong browser, không phải đo một buổi họp microphone trực tiếp ngoài thực địa.

| Lượt thử                | Kết quả | Chữ đầu từ lúc audio bắt đầu   | Partial updates | Final segments | Ghi chú                                                 |
| ----------------------- | ------- | ------------------------------ | --------------- | -------------- | ------------------------------------------------------- |
| Ban đầu                 | Passed  | ~1,01 giây đến sự kiện partial | 34              | 2              | Chữ có trong DOM trước stop                             |
| Nối lại browser socket  | Passed  | ~1,09 giây đến sự kiện partial | 35              | 2              | Nối lại cùng session, không trùng source ID             |
| Chuyển provider sớm     | Passed  | ~1,09 giây đến sự kiện partial | 33              | 3              | Tạm đặt chu kỳ 8 giây, chuyển hai lần trong lượt thử    |
| Bản build cuối          | Passed  | **0,817 giây đến DOM**         | 37              | 1              | Event đầu ở 0,813 giây; event → DOM P95 ~5,9 ms         |
| Refresh/khôi phục audio | Passed  | Không dùng làm phép đo latency | —               | —              | Khôi phục 72.644 byte; PyAV giải mã được 4,5 giây audio |

Các lượt ghi liên tục đều chốt `coverageComplete=true` và lưu asset `ORIGINAL_MEDIA`. E2E đã kiểm tra chữ xuất hiện cả trong caption và tab transcript khi vẫn đang ghi, không có lỗi JavaScript. Số lượng final khác nhau giữa các lượt là phân đoạn của model, không phải số người nói.

Số liệu đã loại nội dung transcript/audio nằm trong [metrics JSON](pcm-streaming-metrics-2026-10-30.json). Bằng chứng chi tiết local nằm ở `artifacts/e2e/pcm-streaming-2026-10-30/`, được ignore khỏi Git vì chứa đoạn audio và transcript.

### Độ trễ từng từ: chỉ là chẩn đoán

Đã đối chiếu text hiển thị với timestamp do Faster-Whisper local tạo trên cùng WAV. Trong lượt build cuối, 53/56 token tham chiếu khớp (94,6%): độ trễ hiển thị đầu tiên trung vị khoảng **672 ms**, P95 khoảng **1.308 ms**. Cách đo giữ Unicode tiếng Việt và bỏ dấu câu; các token không khớp được báo trong coverage.

Đây là đối chiếu với model, chịu sai số timestamp và việc căn chỉnh các từ lặp, không phải ground truth do người gán nhãn. Không dùng kết quả này để tuyên bố đạt P95 ≤ 1.000 ms. Cần tập họp đa dạng và nhãn thời gian/chất lượng thủ công để nghiệm thu SLA và CER/WER.

## Kiểm thử và tích hợp

- 72 API tests passed, gồm protocol, partial/final, reconnect, duplicate frame, gap, owner fencing, stale revision/cursor, timeout không promote partial và recovery revision.
- 80 worker tests passed, gồm reuse chỉ với checkpoint hợp lệ, không bỏ ASR khi thiếu coverage, và cập nhật speaker giữ nguyên text/source ID.
- 6 kiểm tra JavaScript offline passed: reducer, stale polling, final stability, resample 44,1/48 kHz đúng số sample, anti-alias, flush tail, reconnect, giới hạn buffer và phục hồi khi mất phản hồi final.
- Test một giờ **mô phỏng** gửi 36.000 frame (57.600.000 sample), 60 final segments, 7 lần chuyển provider và subscriber không đọc: queue không vượt 128 event, không mất frame/source ID. Đây không thay thế soak test thực tế một giờ.
- Kiểm tra adapter PostgreSQL → worker → API bằng checkpoint đã capture: transcript public giữ nguyên source ID/text, không gọi batch ASR. Đây là kiểm tra seeded checkpoint trên database thật, không phải chạy lại toàn pipeline trả phí.
- `ruff check services/api/src services/worker/src`, TypeScript typecheck, web lint và Docker production build API/web/worker đều passed. Stack local được tạo lại với cấu hình rotation mặc định 480 giây.

Các E2E browser chặn dispatch Celery để tách phép đo streaming khỏi chi phí batch/LLM. Phép kiểm tra worker riêng và unit tests xác nhận nhánh hậu xử lý; không coi lượt browser này là bằng chứng đã tạo biên bản/tóm tắt thật qua API.

### Chạy lại

Từ root repository, dùng WAV tiếng Việt ít nhất 20 giây và cài Playwright ngoài repo hoặc cung cấp `NODE_PATH` như script E2E hiện có:

```powershell
node --test scripts/test_recording_stream.cjs
.\.venv\Scripts\python.exe -m pytest services/api/tests -q
.\.venv\Scripts\python.exe -m pytest services/worker/tests -q
pnpm typecheck
pnpm lint:web
node scripts/e2e_pcm_streaming.cjs path/to/spoken-20s.wav
node scripts/verify_streaming_worker.cjs path/to/finalized-run-results.json
```

Chạy API và worker pytest bằng hai tiến trình riêng do hai service dùng package root cùng tên `infrastructure`. E2E tạo rồi xóa meeting riêng. Script worker mặc định dùng Compose worker index 2; đổi `E2E_WORKER_INDEX` nếu deployment khác. Biến `E2E_RECONNECT=1` thử nối lại; `E2E_RECOVER=1` thử refresh. Thử rotation bằng cấu hình ngắn có kiểm soát, sau đó trả về 480 giây; không để chu kỳ test 8 giây trong cấu hình sử dụng hằng ngày.

## Giới hạn còn lại

- Provider live hiện không hỗ trợ word timestamp hoặc diarization. Đã thử cấu hình word timestamp và API từ chối. Khi không có offset provider, UI dùng timestamp mức đoạn có đánh dấu `capture_approximate`; chưa có gán tên người nói trực tiếp.
- Phân người nói và summary/RAG vẫn chạy sau dừng. Diarization Gemini hiện xử lý toàn file để lấy speaker turns, nên vẫn có chi phí API cho bước này dù nhánh ASR worker reuse text.
- Lượt lấy tham chiếu từ API batch gặp quota (`ApiQuotaError`); dùng model local chỉ để chẩn đoán thời gian. Chưa nghiệm thu CER/WER với cùng API batch và chưa xác nhận hóa đơn/chi phí mỗi giờ trên tài khoản thực.
- Owner/provider state hiện thuộc một API process. PostgreSQL lưu snapshot/final; API restart hoặc ngắt vượt buffer chuyển sang khôi phục từ file. Multi-API replicas cần session routing/shared ownership riêng.
- IndexedDB chỉ cứu phần audio đã checkpoint. Reload không tiếp tục microphone cũ; ví dụ thử có 4,5 giây audio được phục hồi từ lượt đã chạy hơn 5,5 giây. Không cam kết cứu phần chưa lưu hoặc dữ liệu bị xóa khỏi browser.
- Chưa chạy soak thực tế một giờ, chưa benchmark nhiều cuộc họp/giọng/noise/network/concurrency. Feature flag cho phép tắt realtime và tiếp tục đường ghi/file khi cần.

## Tài liệu kỹ thuật

- [Kế hoạch và tiêu chí nghiệm thu](../features/live-recording-streaming-plan.md).
- [Protocol v2](../04-api/api-contract.md#9-ghi-âm-pcm-streaming-v2), [cấu hình](../07-operations/environment-reference.md#api-asr-streaming-cho-ghi-âm-trực-tiếp), [luồng audio](../features/audio-processing-flow.md).
- [Google Live Transcription](https://ai.google.dev/gemini-api/docs/live-api/live-transcribe) và [giới hạn model Transcribe](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-transcribe): tham chiếu protocol và giới hạn 10 phút của model live; không suy khả năng diarization/timestamp của API file sang API live.
