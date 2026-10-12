# Quy trình xử lý âm thanh

| Trạng thái | Partial / Prototype |
| --- | --- |
| Dành cho | Product, Frontend, Backend, AI/audio, Research |
| Bằng chứng | Code frontend/API/worker và component tests; chưa có benchmark WER/DER/latency |

## Tóm tắt cho người dùng

Hệ thống nhận audio từ microphone, system audio hoặc file video/audio. Audio được kiểm tra, chuẩn hóa, chuyển thành bản ghi, gán nhãn người nói tạm thời rồi đưa vào bước tạo summary và việc cần làm. Bản realtime chỉ là kết quả tạm; kết quả đầy đủ được tạo lại từ file recording sau khi người dùng dừng ghi.

## 1. Sơ đồ quy trình tổng thể

```text
Realtime browser capture hoặc offline upload
                ↓
        Kiểm tra media và lưu asset gốc
                ↓
       FFmpeg audio preprocessing
  decode → echo/room reduction → noise reduction
                ↓
        voice activity artifact + peaks
                ↓
    chuẩn hóa mono 16 kHz PCM WAV cho ASR
                ↓
       ASR → transcript segments
                ↓
  normalize/filter/deduplicate transcript (batch)
                ↓
 energy voice spans → overlap alignment → speaker label
                ↓
 evidence validation → summary / action / RAG / export
```

Audio processing kết thúc về mặt kỹ thuật khi đã có transcript và speaker alignment. Summary, RAG và export là các bước xử lý nội dung sau đó.

## 2. Hai đường xử lý

| Đường xử lý | Dùng khi nào | Kết quả hiện tại |
| --- | --- | --- |
| Realtime | Người dùng đang họp và muốn thấy bản ghi theo từng đoạn | WebM chunk qua WebSocket, API gọi Groq/OpenAI-compatible transcription, phát partial/final event |
| Offline/batch | Người dùng tải file hoặc dừng recording | FFmpeg artifacts, normalized WAV, peaks, ASR, filters, diarization và pipeline summary |

## 3. Đường realtime chi tiết

### Bước 1 — Lấy audio từ browser

Frontend dùng:

- `getUserMedia()` để lấy microphone;
- `getDisplayMedia()` để lấy system/tab audio khi người dùng chọn chế độ đầy đủ;
- browser flags `echoCancellation`, `noiseSuppression`, `autoGainControl` cho microphone;
- Web Audio API `MediaStreamAudioSourceNode` và `MediaStreamDestination` để trộn hai nguồn.

**Output:** một `MediaStream` được đưa vào `MediaRecorder`.

**Thực tế hiện tại:** browser trộn thành một track trước khi gửi. Đây chưa phải hai kênh độc lập để làm acoustic echo cancellation chính xác.

### Bước 2 — Chia chunk và gửi WebSocket

`MediaRecorder.start(1500)` tạo các chunk WebM ngắn. Client gửi hai message cho mỗi chunk:

1. JSON metadata gồm `type`, `sequence`, `durationSeconds`;
2. binary payload có MIME type `audio/webm`.

**Output:** WebSocket server nhận được metadata và binary audio theo thứ tự gửi.

### Bước 3 — Transcribe buffer tạm thời

API tích lũy các WebM buffer ngắn và gọi endpoint multipart `/audio/transcriptions` của Groq/OpenAI-compatible provider. Kết quả được phát ra dưới dạng:

- `transcript.partial`: kết quả tạm;
- `transcript.finalized`: kết quả khi chunk/stream được coi là hoàn tất;
- `realtime.error`: lỗi provider hoặc credential.

Realtime ASR hiện gán nhãn tạm `SPEAKER_01`; nhãn này không phải kết quả diarization.

### Bước 4 — Kết thúc recording

Khi người dùng dừng ghi:

1. Client gửi `stream.stop`.
2. Các chunk được ghép thành một file WebM.
3. File đầy đủ được upload như `ORIGINAL_MEDIA`.
4. Client dispatch pipeline batch.
5. Batch pipeline tạo transcript/summary đầy đủ hơn từ audio đã lưu.

### Giới hạn realtime hiện tại

- Chưa dùng AudioWorklet PCM 16 kHz/16-bit mono.
- Chưa dùng Soniox streaming WebSocket.
- Chưa nối đầy đủ EchoGate/TranscriptEcho vào realtime runtime.
- Realtime chưa chạy đầy đủ batch text filter chain.
- Chưa có sequence reconciliation và authenticated WebSocket production.

## 4. Đường offline/batch chi tiết

| Bước | Input | Kỹ thuật hiện tại | Output | Trạng thái |
| --- | --- | --- | --- | --- |
| 1. Media ingestion | File upload và metadata | filename/size/content type/magic bytes validation | asset gốc + media kind | Implemented locally |
| 2. Decode | Video hoặc audio không chuẩn | FFmpeg decode, đưa về PCM mono khi cần | `DECODED_AUDIO` nếu input là video | Implemented locally |
| 3. Giảm âm phòng/vọng | Audio hiện tại | high/low-pass và dynamics treatment qua FFmpeg | `ECHO_REDUCED_AUDIO` | Partial; chưa phải AEC acoustic chính xác |
| 4. Khử nhiễu | Audio đã giảm âm phòng | bộ lọc phổ của FFmpeg | `NOISE_REDUCED_AUDIO` | Implemented locally |
| 5. Voice activity artifact | Audio đã khử nhiễu | giảm mức khoảng lặng, giữ timeline | `VOICE_ACTIVITY_AUDIO` | Implemented locally |
| 6. Chuẩn hóa ASR | Audio đã khử nhiễu | mono, 16-bit PCM WAV, 16 kHz | `NORMALIZED_AUDIO` | Implemented locally |
| 7. Waveform | normalized WAV | gom biên độ vào 2.048 bucket | `PEAKS` JSON | Implemented locally; UI chưa dùng WaveSurfer |
| 8. ASR | normalized WAV | provider adapter + transcript filters | transcript segments | Partial; provider/model quality chưa benchmark |
| 9. Voice spans | normalized WAV | RMS energy VAD, frame 30 ms | voice spans | Prototype |
| 10. Speaker alignment | voice spans + transcript segments | majority-overlap alignment | speaker label trên utterance | Prototype / Partial |

### Lưu ý về audio đưa vào ASR

Pipeline tạo `VOICE_ACTIVITY_AUDIO` để kiểm tra và hiển thị artifact, nhưng ASR hiện dùng bản normalized từ `NOISE_REDUCED_AUDIO`. VAD không cắt bỏ timeline trước khi transcribe để tránh làm mất các âm tiết nhỏ hoặc làm sai timestamp.

## 5. Phân tích từng kỹ thuật

### 5.1 MediaRecorder và Web Audio mixing

**Mục đích:** thu microphone và system audio bằng API có sẵn trong browser.

**Đang dùng:** `MediaRecorder`, `getUserMedia`, `getDisplayMedia`, Web Audio API.

**Trade-off:** triển khai nhanh và phù hợp MVP, nhưng WebM chunk không phải PCM frame ổn định; việc trộn hai nguồn làm mất far-end reference riêng cần cho AEC chính xác.

**Code chính:** `apps/web/src/components/workspace/live-recording-panel.tsx`.

### 5.2 FFmpeg preprocessing

**Mục đích:** đưa nhiều loại file về audio có thể xử lý nhất quán và lưu artifact có thể nghe lại.

**Các stage:** decode video, echo/room reduction, noise reduction, voice gating và normalize.

**Đặc điểm:** mỗi stage lưu object riêng cùng `assetId`, `objectKey`, content type, byte size và SHA-256. Người dùng có thể phân biệt audio gốc với audio đã xử lý.

**Code chính:** `services/worker/src/worker/pipelines/media_ingestion/normalizer.py` và `services/worker/src/worker/pipelines/runner.py`.

### 5.3 Energy VAD

**Mục đích:** tìm các khoảng có tiếng nói mà không cần model diarization nặng.

**Cách làm hiện tại:** đọc PCM 16-bit, chia frame 30 ms, tính RMS và coi frame là active khi RMS từ `0.015` trở lên; một span cần tối thiểu 180 ms tiếng nói và 350 ms im lặng để kết thúc.

**Giới hạn:** dễ bị ảnh hưởng bởi tiếng ồn, nhiều người nói chồng lấn và khác biệt âm lượng microphone.

**Code chính:** `services/worker/src/worker/pipelines/audio_preprocessing/vad.py`.

### 5.4 Waveform peaks

**Mục đích:** tạo dữ liệu nhỏ để vẽ waveform mà không phải tải toàn bộ audio lên browser.

**Cách làm hiện tại:** normalized WAV được gom vào 2.048 bucket và lưu thành JSON `peaks` + `bucketCount`.

**Trạng thái:** peaks asset đã có; UI hiện vẫn dùng audio player/seek bars cơ bản, chưa nối WaveSurfer peaks và chưa có benchmark dưới 100 ms.

**Code chính:** `services/worker/src/worker/pipelines/audio_preprocessing/waveform_renderer.py`.

### 5.5 ASR và transcript filters

**Mục đích:** chuyển audio thành các segment có source ID, thời gian, text và confidence.

**Provider hiện tại:** Groq/OpenAI-compatible hoặc sidecar tùy cấu hình. Provider được tạo qua factory để có thể thay đổi mà không đổi domain contract.

**Batch filters hiện tại:** normalize khoảng trắng/thuật ngữ, loại câu lặp, loại tốc độ nói bất khả thi, loại một số hallucination signature và deduplicate segment trùng nhau.

**Giới hạn:** chưa có glossary versioning đầy đủ, chưa benchmark WER/technical-term recall và realtime chưa chạy toàn bộ filter chain.

**Code chính:** `services/worker/src/worker/pipelines/speech_to_text/` và `services/worker/src/worker/providers/asr/`.

### 5.6 Energy diarization và majority-overlap alignment

**Mục đích:** gắn một speaker label tạm vào transcript segment.

**Cách làm hiện tại:** energy provider tạo một turn `SPEAKER_00` cho mỗi voice span; alignment chọn speaker turn có thời gian giao nhau lớn nhất với transcript segment.

**Giới hạn:** provider hiện tại chưa phân biệt nhiều người nói thật sự. Pyannote/server diarization, voice sample và speaker rename là target.

**Code chính:** `services/worker/src/worker/providers/diarization/energy.py` và `services/worker/src/worker/pipelines/speaker_diarization/alignment.py`.

### 5.7 EchoGate và TranscriptEcho

**Mục đích:** giảm việc system audio dội lại vào microphone và tạo transcript trùng.

**Primitive hiện tại:**

- EchoGate tính Pearson correlation giữa RMS của microphone/system audio, ngưỡng mặc định `0.60`.
- TranscriptEcho so sánh text candidate với system text gần đây, ngưỡng mặc định `0.60`.

**Trạng thái:** có code/test primitive nhưng chưa được nối thành suppression runtime đầy đủ. Vì browser hiện gửi một mixed track, AEC acoustic chính xác không thể khôi phục hoàn toàn ở phía sau capture.

## 6. Input/output và nơi lưu dữ liệu

| Dữ liệu | Nơi tạo | Ý nghĩa |
| --- | --- | --- |
| `ORIGINAL_MEDIA` | API upload/recording | bản gốc để đối chiếu |
| `DECODED_AUDIO` | worker, chỉ khi input là video | audio tách từ video |
| `ECHO_REDUCED_AUDIO` | worker FFmpeg | artifact giảm âm phòng/vọng |
| `NOISE_REDUCED_AUDIO` | worker FFmpeg | nguồn chính cho normalize/ASR |
| `VOICE_ACTIVITY_AUDIO` | worker FFmpeg | artifact quan sát khoảng có tiếng nói |
| `NORMALIZED_AUDIO` | worker | mono 16 kHz PCM WAV cho ASR |
| `PEAKS` | worker waveform renderer | dữ liệu nhẹ cho waveform |
| transcript segments | API/worker meeting store | source ID, thời gian, text, speaker tạm |

Asset metadata được lưu qua object storage adapter; Compose dùng PostgreSQL + LocalStack S3, còn native `.env` của API mặc định có thể dùng memory.

## 7. Đánh giá và benchmark cần có

| Nhóm | Chỉ số |
| --- | --- |
| Audio quality | SNR/duplicate rate, speech retention, false suppression |
| ASR | WER, technical term recall, segment boundary error |
| Diarization | DER, speaker assignment coverage, overlap handling |
| Realtime | capture-to-event latency, reconnect loss, queue delay |
| Waveform | peaks generation time, paint time, seek latency |
| Resource | CPU/RAM, provider latency, storage size, retry count |

Chưa có dataset họp kỹ thuật tiếng Việt và run record đủ để đánh dấu các target WER/DER/latency là đạt. Xem thêm [`../08-research/experiments.md`](../08-research/experiments.md).

## 8. Tài liệu và code liên quan

- Tổng quan runtime: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)
- Ranh giới stage: [`../02-architecture/pipeline-boundaries.md`](../02-architecture/pipeline-boundaries.md)
- Upload/lifecycle: [`meeting-lifecycle-and-upload.md`](meeting-lifecycle-and-upload.md)
- Realtime transcript: [`realtime-audio-and-transcription.md`](realtime-audio-and-transcription.md)
- WebSocket contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)
- UI audio artifact: [`../09-frontend/ui-design.md`](../09-frontend/ui-design.md)
