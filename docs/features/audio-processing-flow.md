# Quy trình xử lý âm thanh

| Trạng thái | Partial / Prototype                                                            |
| ---------- | ------------------------------------------------------------------------------ |
| Dành cho   | Product, Frontend, Backend, AI/audio, Research                                 |
| Bằng chứng | Code frontend/API/worker và component tests; chưa có benchmark WER/DER/latency |

**Cách đọc:** [sơ đồ tổng thể](#1-sơ-đồ-quy-trình-tổng-thể) → [đường xử lý batch](#4-đường-offlinebatch-chi-tiết) → [kỹ thuật từng bước](#5-phân-tích-từng-kỹ-thuật) → [input/output](#6-inputoutput-và-nơi-lưu-dữ-liệu). Các mục đánh giá là kế hoạch đo, chưa phải kết quả benchmark.

## Tóm tắt cho người dùng

Hệ thống nhận audio từ microphone, system audio hoặc file video/audio. Khi API streaming khả dụng, browser gửi PCM liên tục theo frame 100 ms; API trả chữ tạm và chốt từng cụm ngay trong workspace. Khi dừng, file audio gốc được lưu và worker tái sử dụng transcript v2 đã hoàn chỉnh để làm hậu xử lý; phiên thiếu được phục hồi bằng xử lý file theo revision mới. Speaker diarization hiện vẫn chốt sau khi dừng. Mỗi artifact audio có player riêng trong bước tương ứng; phát một nguồn sẽ tự dừng các nguồn khác. Player audio gốc giữ vị trí ở cuối workspace khi chuyển tab. Sau khi transcript hoàn tất, nhánh tóm tắt/việc cần làm/quyết định và nhánh lập chỉ mục cho Hỏi đáp chạy độc lập.

## 1. Sơ đồ quy trình tổng thể

```text
Browser capture hoặc offline upload
                ↓
      Lưu `ORIGINAL_MEDIA` và phát lại ngay
                ↓
    Tuần tự: kiểm tra media → FFmpeg audio
  decode → echo/room reduction → noise reduction
                ↓
       Lưu từng audio artifact trung gian
                ↓
    chuẩn hóa mono 16 kHz PCM WAV cho ASR
                ↓
       ASR → diarization → transcript
                ↓
     ┌──────────────┴──────────────┐
     ↓                             ↓
 summary / action / decision       RAG index → Hỏi đáp
 (một nhánh extraction)            (nhánh độc lập)
```

Đối với upload/batch, ba bước đầu theo thứ tự: lưu bản ghi → xử lý audio → tạo transcript. Ghi âm API streaming tạo transcript ngay trong lúc thu theo đường riêng bên dưới. Hai nhánh sau transcript không phụ thuộc thứ tự của nhau; hệ thống chỉ đánh dấu meeting sẵn sàng khi cả hai nhánh hoàn tất.

## 2. Hai đường xử lý

| Đường xử lý   | Dùng khi nào                                      | Kết quả hiện tại                                                                                                                                                                                                               |
| ------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Ghi và lưu    | Người dùng đang thu âm                            | Browser giữ audio gốc và checkpoint IndexedDB; AudioWorklet gửi PCM 100 ms tới API streaming, UI nhận partial/final trực tiếp. Khi dừng, lưu `ORIGINAL_MEDIA` và chạy hậu xử lý; chỉ reuse transcript đã finalize, đủ coverage |
| Offline/batch | Sau khi file đã lưu hoặc video/audio được tải lên | FFmpeg artifacts, normalized WAV, peaks, ASR preview, filters, diarization và transcript chính thức                                                                                                                            |
| Hậu xử lý     | Sau transcript                                    | Extraction summary/action/decision song song với RAG indexing cho Hỏi đáp                                                                                                                                                      |

## 3. Ghi âm và lưu bản gốc

### Bước 1 — Lấy audio từ browser

Frontend dùng:

- `getUserMedia()` để lấy microphone;
- `getDisplayMedia()` để lấy system/tab audio khi người dùng chọn chế độ đầy đủ;
- browser flags `echoCancellation`, `noiseSuppression`, `autoGainControl` cho microphone;
- Web Audio API `MediaStreamAudioSourceNode` và `MediaStreamDestination` để trộn hai nguồn.

**Output:** một `MediaStream` được đưa vào `MediaRecorder`.

**Thực tế hiện tại:** browser trộn thành một track trước khi gửi. Đây chưa phải hai kênh độc lập để làm acoustic echo cancellation chính xác.

Khi API streaming khả dụng, nhánh AudioWorklet resample liên tục thành PCM16 mono 16 kHz và gửi frame 100 ms qua `/{meetingId}/recording/stream`. API giữ một phiên Gemini Live, trả giả thuyết partial để thay thế đoạn đang nói và lưu final trước khi phát event. UI nhận WebSocket trực tiếp; polling dùng cho snapshot/khôi phục. `MediaRecorder` giữ file gốc và checkpoint chunk vào IndexedDB. Người dùng có thể đổi tab mà phiên thu vẫn tiếp tục.

Khi dừng, worklet flush phần audio cuối; lưu/upload file gốc song song với ASR drain. Sau khi upload và drain kết thúc mới dispatch pipeline. Worker chỉ reuse checkpoint v2 có `isFinal=true`, `coverageComplete=true` và toàn bộ segment final. Diarization và summary/RAG hoàn thiện sau, không chặn hiện chữ. Phiên incomplete được dispatch sang revision phục hồi để xử lý lại file, bảo toàn checkpoint cũ. Nếu streaming API chưa khả dụng, đường preview WebM 8 giây vẫn là fallback và không có cùng độ trễ. Xem [báo cáo PCM streaming](../report/pcm-streaming-implementation-2026-10-30.md).

## 4. Đường offline/batch chi tiết

| Bước                       | Input                                | Kỹ thuật hiện tại                                                                                          | Output                                 | Trạng thái                                   |
| -------------------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------------------- | -------------------------------------- | -------------------------------------------- |
| 1. Media ingestion         | File upload và metadata              | filename/size/content type/magic bytes validation                                                          | asset gốc + media kind                 | Implemented locally                          |
| 2. Decode                  | Video hoặc audio không chuẩn         | FFmpeg decode, đưa về PCM mono khi cần                                                                     | `DECODED_AUDIO` nếu input là video     | Implemented locally                          |
| 3. Giảm âm phòng/vọng      | Audio hiện tại                       | high/low-pass và dynamics treatment qua FFmpeg                                                             | `ECHO_REDUCED_AUDIO`                   | Partial; chưa phải AEC acoustic chính xác    |
| 4. Khử nhiễu               | Audio đã giảm âm phòng               | bộ lọc phổ của FFmpeg                                                                                      | `NOISE_REDUCED_AUDIO`                  | Implemented locally                          |
| 5. Voice activity artifact | Audio đã khử nhiễu                   | giảm mức khoảng lặng, giữ timeline                                                                         | `VOICE_ACTIVITY_AUDIO`                 | Implemented locally                          |
| 6. Chuẩn hóa ASR           | Audio đã khử nhiễu                   | mono, 16-bit PCM WAV, 16 kHz                                                                               | `NORMALIZED_AUDIO`                     | Implemented locally                          |
| 7. Waveform                | normalized WAV                       | gom biên độ vào 2.048 bucket                                                                               | `PEAKS` JSON                           | Implemented locally; UI chưa dùng WaveSurfer |
| 8. ASR                     | normalized WAV                       | API trước trong `auto`; Faster-Whisper local khi fallback quota hoặc chọn `local`; transcript filters      | transcript segments                    | Implemented; chất lượng model chưa benchmark |
| 9. Voice spans             | normalized WAV                       | RMS energy VAD, frame 30 ms                                                                                | voice spans                            | Prototype                                    |
| 10. Speaker alignment      | normalized WAV + transcript segments | Gemini/Pyannote/Nemotron theo profile, hoặc energy một nhãn; căn chỉnh theo overlap/word timestamps khi có | speaker label trên utterance           | Implemented; chất lượng cần benchmark        |
| 11. Đối chiếu nhãn ngắn    | speaker turns + trích đoạn audio     | Nemotron độc lập trong `auto` với local fallback phù hợp; áp dụng chỉnh nhãn thủ công đã lưu               | nhãn đã đối chiếu, audit theo revision | Implemented; giữ nguyên khi thiếu bằng chứng |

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

**Code chính:** `services/worker/src/pipelines/media_ingestion/normalizer.py` và `services/worker/src/pipelines/runner.py`.

### 5.3 Energy VAD

**Mục đích:** tìm các khoảng có tiếng nói mà không cần model diarization nặng.

**Cách làm hiện tại:** đọc PCM 16-bit, chia frame 30 ms, tính RMS và coi frame là active khi RMS từ `0.015` trở lên; một span cần tối thiểu 180 ms tiếng nói và 350 ms im lặng để kết thúc.

**Giới hạn:** dễ bị ảnh hưởng bởi tiếng ồn, nhiều người nói chồng lấn và khác biệt âm lượng microphone.

**Code chính:** `services/worker/src/pipelines/audio_preprocessing/vad.py`.

### 5.4 Waveform peaks

**Mục đích:** tạo dữ liệu nhỏ để vẽ waveform mà không phải tải toàn bộ audio lên browser.

**Cách làm hiện tại:** normalized WAV được gom vào 2.048 bucket và lưu thành JSON `peaks` + `bucketCount`.

**Trạng thái:** peaks asset đã có; UI hiện vẫn dùng audio player/seek bars cơ bản, chưa nối WaveSurfer peaks và chưa có benchmark dưới 100 ms.

**Code chính:** `services/worker/src/pipelines/audio_preprocessing/waveform_renderer.py`.

### 5.5 ASR và transcript filters

**Mục đích:** chuyển audio thành các segment có source ID, thời gian, text và confidence.

**Provider hiện tại:** Faster-Whisper local mặc định; có thể chọn Groq/OpenAI-compatible hoặc sidecar qua cấu hình. Provider được tạo qua factory để có thể thay đổi mà không đổi domain contract.

**Batch filters hiện tại:** normalize khoảng trắng/thuật ngữ, loại câu lặp, loại tốc độ nói bất khả thi, loại một số hallucination signature và deduplicate segment trùng nhau.

**Giới hạn:** chưa có glossary versioning đầy đủ hoặc benchmark WER/technical-term recall. Streaming v2 giữ ngữ cảnh ASR trong mỗi phiên và chuyển phiên chủ động sau 8 phút; text đang nhận dạng có thể sửa. Model live hiện không trả word timestamp/diarization, nên khi thiếu offset provider, timestamp mức đoạn được đánh dấu `capture_approximate`. Đường preview WebM cũ vẫn nhận dạng theo đoạn độc lập.

### 5.5.1 ASR preview trong lúc xử lý

Worker phát bản text tích lũy theo revision vào `ASR_PREVIEW`; UI lấy preview định kỳ và thay bằng transcript chính thức khi pipeline hoàn tất. Faster-Whisper có thể cập nhật theo segment; provider API chỉ cập nhật khi trả kết quả từng phần. Nếu provider chỉ trả response cuối, preview xuất hiện sau response đó. Preview không chứa diarization cuối và không thay thế transcript batch.

Khi ghi âm qua protocol v2, API nhận PCM liên tục và phát `transcript.partial`/`transcript.segment.final`; final toàn phiên được đánh dấu bằng `session.finalized`. Partial không làm nguồn trích dẫn. File đầy đủ vẫn được dùng cho tiền xử lý và diarization sau dừng; nhánh ASR của worker bỏ qua nhận dạng lại chỉ khi checkpoint realtime hoàn chỉnh. Với diarization Gemini, provider vẫn phải xử lý toàn file để lấy nhãn người nói, nên vẫn có chi phí API ở bước này. Legacy `/stream` tiếp tục phục vụ client preview cũ khi chưa có checkpoint v2.

Mỗi artifact có player riêng trong thẻ bước xử lý; các player vẫn được mount khi ẩn tab để audio đang phát không bị ngắt khi đổi tab. Player audio gốc luôn nằm dưới nội dung workspace. Bắt đầu phát một nguồn sẽ tự dừng mọi nguồn khác. Nếu URL ký trước hết hạn, player tương ứng tự xin URL mới một lần rồi thử lại.

**Code chính:** `services/worker/src/pipelines/speech_to_text/` và `services/worker/src/providers/asr/`.

### 5.6 Diarization, căn chỉnh và sửa nhãn

**Mục đích:** gắn một speaker label tạm vào transcript segment.

**Cách làm hiện tại:** profile API/local/auto chọn provider diarization. Gemini trả transcript và speaker cùng request; local có Pyannote/Nemotron. Energy chỉ tạo `SPEAKER_00` cho các voice span. Alignment xét overlap và tách đoạn tại ranh giới speaker khi ASR có timestamp từng từ. Trong `auto` với Nemotron dự phòng, worker có thể trích audio đối chiếu nhãn ngắn rồi tự gộp; gộp tay đã lưu được ưu tiên.

**Giới hạn:** tự gộp hiện tập trung nhãn 0,5–3 giây có giọng tham chiếu đủ dài, không sửa mọi lỗi phân cụm. Chưa có đăng ký giọng/tên thật xuyên meeting hoặc DER benchmark. ASR preview cho upload hiển thị text tạm; speaker diarization chỉ hoàn tất trong batch. Xem [báo cáo 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md).

**Code chính:** `services/worker/src/providers/diarization/`, `services/worker/src/pipelines/speaker_diarization/alignment.py`, `services/worker/src/pipelines/speaker_diarization/auto_merge.py` và `services/worker/src/pipelines/runner.py`.

### 5.7 EchoGate và TranscriptEcho

**Mục đích:** giảm việc system audio dội lại vào microphone và tạo transcript trùng.

**Primitive hiện tại:**

- EchoGate tính Pearson correlation giữa RMS của microphone/system audio, ngưỡng mặc định `0.60`.
- TranscriptEcho so sánh text candidate với system text gần đây, ngưỡng mặc định `0.60`.

**Trạng thái:** có code/test primitive nhưng chưa được nối thành suppression runtime đầy đủ. Vì browser hiện gửi một mixed track, AEC acoustic chính xác không thể khôi phục hoàn toàn ở phía sau capture.

## 6. Input/output và nơi lưu dữ liệu

| Dữ liệu                | Nơi tạo                        | Ý nghĩa                                 |
| ---------------------- | ------------------------------ | --------------------------------------- |
| `ORIGINAL_MEDIA`       | API upload/recording           | bản gốc để đối chiếu                    |
| `DECODED_AUDIO`        | worker, chỉ khi input là video | audio tách từ video                     |
| `ECHO_REDUCED_AUDIO`   | worker FFmpeg                  | artifact giảm âm phòng/vọng             |
| `NOISE_REDUCED_AUDIO`  | worker FFmpeg                  | nguồn chính cho normalize/ASR           |
| `VOICE_ACTIVITY_AUDIO` | worker FFmpeg                  | artifact quan sát khoảng có tiếng nói   |
| `NORMALIZED_AUDIO`     | worker                         | mono 16 kHz PCM WAV cho ASR             |
| `PEAKS`                | worker waveform renderer       | dữ liệu nhẹ cho waveform                |
| transcript segments    | API/worker meeting store       | source ID, thời gian, text, speaker tạm |

Asset metadata được lưu qua object storage adapter; Compose dùng PostgreSQL + LocalStack S3, còn native `.env` của API mặc định có thể dùng memory.

## 7. Đánh giá và benchmark cần có

**Có cần benchmark cho báo cáo/bài báo? Có**, nếu muốn khẳng định bước khử nhiễu, giảm vọng hoặc VAD làm bản ghi tốt hơn. Việc pipeline chạy được chỉ chứng minh tính khả thi kỹ thuật. Một file nghe có vẻ sạch hơn chưa chứng minh rằng lời nói được giữ lại, ASR nghe đúng hơn hay hệ thống xử lý đủ nhanh. Benchmark cần trả lời ba câu hỏi: _người nghe hiểu hơn không, ASR chép đúng hơn không, và phải trả bao nhiêu thời gian/tài nguyên?_

### 7.1 Tập dữ liệu và nhãn đối chứng

Chuẩn bị hai tập bổ sung cho nhau:

| Tập                         | Cách tạo                                                                                                                                                                                                                                                | Dùng để đánh giá                                                                                                                                                                              |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Cuộc họp thật**           | Thu với sự đồng ý; có bản chép tay, mốc có lời, lượt người nói và ghi chú về thiết bị/phòng. Bao gồm mic gần/xa, quạt, gõ phím, tiếng vọng loa, một/nhiều người, chồng lời và tiếng Việt xen thuật ngữ IT.                                              | Kết quả sản phẩm trên điều kiện thật: WER/CER, lời bị bỏ, từ chuyên ngành, người nghe đánh giá và độ trễ. Thường không có tín hiệu giọng sạch để tính các chỉ số cần bản tham chiếu âm thanh. |
| **Audio có cặp sạch–nhiễu** | Ghi giọng sạch rồi trộn nhiễu/đáp ứng phòng có kiểm soát, hoặc dùng bộ dữ liệu công khai phù hợp giấy phép; giữ cả bản sạch và bản nhiễu theo cùng timeline. [DNS Challenge](https://github.com/microsoft/DNS-Challenge) cung cấp cách tạo cặp như vậy. | Đo độ méo/khả năng nghe hiểu so với bản sạch và kiểm tra riêng từng loại nhiễu. Đây là tập bổ trợ, không thay thế họp thật tiếng Việt.                                                        |

Tách **development** và **test** theo _cuộc họp/người nói_ để cùng một giọng hoặc cùng phòng không xuất hiện ở cả hai tập. Chốt quy tắc gán nhãn, chuẩn hóa văn bản tiếng Việt và loại trừ mẫu trước khi nhìn kết quả test. Ghi số cuộc họp, số người, tổng thời lượng và thời lượng từng nhóm điều kiện; không suy ra một cỡ mẫu cố định khi chưa có pilot. Audio, transcript và danh tính người tham gia cần chính sách đồng ý, ẩn danh và phạm vi chia sẻ phù hợp trước khi dùng trong công bố.

### 7.2 Thiết kế thí nghiệm đối chứng

Chạy **cùng các file** qua các cấu hình dưới đây. Đưa đầu ra của mỗi cấu hình về cùng sample rate/định dạng trước khi chạy cùng một model ASR, cùng tham số giải mã; như vậy chênh lệch phản ánh bước xử lý âm thanh thay vì do đổi model.

| Cấu hình                                 | Mục đích                                                                                                                       |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| **B0 — chỉ giải mã và chuẩn hóa**        | Baseline: audio gốc, không áp bộ lọc giảm vọng/khử nhiễu.                                                                      |
| **B1 — B0 + giảm âm phòng/vọng hiện có** | Xem bộ lọc này giúp hay làm méo lời nói. Bước hiện tại không phải acoustic echo cancellation (AEC) có tín hiệu loa tham chiếu. |
| **B2 — B0 + khử nhiễu hiện có**          | Tách riêng đóng góp của bộ lọc nhiễu; nhánh thí nghiệm này cần bỏ qua bước giảm âm phòng/vọng.                                 |
| **B3 — B0 + cả hai bước hiện có**        | Đo chất lượng chuỗi xử lý đang dùng; so với B0 và từng bước riêng.                                                             |

Tách thêm thử nghiệm cho VAD. `VOICE_ACTIVITY_AUDIO` hiện là artifact để quan sát; ASR dùng `NORMALIZED_AUDIO`, nên không được tuyên bố VAD đang cải thiện WER của pipeline hiện tại. Để nghiên cứu VAD, so energy VAD hiện có với một phương án như Silero VAD trên **cùng nhãn khoảng có lời**; báo lời bị bỏ và tiếng ồn bị nhận nhầm. Chỉ đo tác động VAD lên ASR sau khi có một cấu hình thực sự dùng VAD để chọn/cắt vùng nhận dạng, đồng thời bảo toàn mốc thời gian gốc.

Nếu sau này nghiên cứu AEC thật, cần ghi riêng tín hiệu microphone và tín hiệu phát từ loa (_far-end reference_); file đã trộn hai nguồn hiện tại không đủ để đánh giá AEC chuẩn. Thử cả lúc chỉ loa phát, chỉ người gần mic nói và hai bên nói đồng thời. Các chỉ số như ERLE chỉ phù hợp một phần tình huống; [AEC Challenge](https://arxiv.org/abs/2009.04972) nhấn mạnh cần thêm đánh giá nghe chủ quan trong điều kiện thật.

### 7.3 Chỉ số cần báo cáo

| Câu hỏi                           | Chỉ số chính                                                                                                                                               | Cách diễn giải                                                                                                                                                                         |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ASR có tốt hơn không?             | [WER/CER](https://github.com/jitsi/jiwer/blob/master/docs/usage.md), tỷ lệ đúng thuật ngữ/tên riêng, tỷ lệ câu bị nhân đôi hoặc bỏ sót.                    | So transcript với bản chép tay trên cùng file; chốt cách chuẩn hóa dấu câu, viết hoa và tách từ tiếng Việt trước khi tính. WER giảm là cải thiện, nhưng phải xem riêng nhóm audio khó. |
| Có làm mất lời nói không?         | Recall của vùng lời nói, thời lượng lời bị bỏ, false suppression và lỗi ranh giới bắt đầu/kết thúc.                                                        | So với nhãn mốc có lời; đặc biệt kiểm tra lời nói nhỏ, câu ngắn và lời chồng.                                                                                                          |
| Âm thanh có dễ nghe hơn không?    | Đánh giá nghe mù bởi người nghe; [DNSMOS](https://github.com/microsoft/DNS-Challenge/blob/master/DNSMOS/README.md) là chỉ số tham khảo không cần bản sạch. | Người nghe chấm độ rõ lời, mức nhiễu còn lại và độ méo giọng; không kết luận chỉ từ một điểm số tự động.                                                                               |
| Khi có bản giọng sạch tham chiếu? | [STOI](https://sps.ewi.tudelft.nl/pubs/Taal2010.pdf) cho khả năng hiểu lời và [SI-SDR](https://arxiv.org/abs/1811.02508) cho sai lệch tín hiệu.            | Chỉ tính trên cặp sạch–nhiễu đã căn chỉnh thời gian; không áp hai chỉ số này cho audio họp thật thiếu bản sạch.                                                                        |
| Chi phí xử lý?                    | Real-time factor = giây xử lý / giây audio; p50/p95 thời gian theo file và theo bước, CPU/RAM/VRAM đỉnh, kích thước artifact.                              | Báo cùng phần cứng, cùng số luồng và batch size; phân biệt tốc độ chạy lần đầu với lần model đã tải.                                                                                   |

Nếu thêm speaker diarization hoặc realtime vào bài báo, mở một thí nghiệm riêng: DER và độ phủ nhãn người nói cho diarization; capture-to-text latency, mất chunk và độ trễ p95 cho realtime. Không gộp các chỉ số đó vào kết luận riêng về khử nhiễu.

Với phép nghe mù, xáo trộn thứ tự bản gốc/bản xử lý, cân bằng âm lượng phát và dùng cùng hướng dẫn chấm cho mọi người nghe. Ghi số người chấm và độ phân tán điểm; tránh để người chấm biết cấu hình nào là đề xuất.

### 7.4 Cách chạy và trình bày kết quả

1. **Pilot:** gán nhãn một tập nhỏ đa dạng, chạy B0–B3 và nghe các lỗi điển hình để điều chỉnh thiết kế. Chốt giả thuyết, chỉ số chính và test split trước lần đánh giá cuối.
2. **Chạy đối chứng:** áp mọi cấu hình cho cùng file, giữ cố định ASR và phần cứng. Lưu bản audio từng bước, transcript thô, thời gian và tài nguyên. Không chỉ lưu điểm tổng hợp.
3. **Phân tích:** báo điểm B0–B3 và **chênh lệch so với B0** theo từng cuộc họp/điều kiện; dùng khoảng tin cậy 95% bằng bootstrap theo **cuộc họp** thay vì coi mọi câu trong cùng cuộc họp là mẫu độc lập (tham khảo [blockwise bootstrap cho ASR](https://arxiv.org/abs/1912.09508)). Báo cả trường hợp khử nhiễu giúp nghe rõ hơn nhưng WER tăng, hoặc WER giảm nhưng làm mất lời nói nhỏ.
4. **Tái lập:** mỗi run ghi phiên bản dataset và hash file, split, phiên bản FFmpeg/bộ lọc/tham số, model ASR và revision, chuẩn hóa text, phần cứng, seed, thời gian chạy, số file lỗi và lý do loại trừ. Lưu bảng kết quả theo từng file cùng cấu hình để người khác kiểm tra lại.

Một bảng trong báo cáo có thể có các cột `Cấu hình | Số cuộc họp | Giờ audio | WER ↓ | CER ↓ | Speech recall ↑ | Điểm nghe ↑ | RTF ↓ | ΔWER so với B0 (95% CI)`. Để trống giá trị cho đến khi chạy thật; **chưa có dataset họp kỹ thuật tiếng Việt hoặc kết quả benchmark trong repository**. Các ngưỡng WER/DER/latency ở tài liệu yêu cầu là mục tiêu, không phải kết quả đã đạt. Xem thêm [`../08-research/experiments.md`](../08-research/experiments.md).

## 8. Tài liệu và code liên quan

- Định hướng phát triển Audio → Text: [feature roadmap](audio-to-text-roadmap.md)
- Tổng quan runtime: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)
- Ranh giới stage: [`../02-architecture/pipeline-boundaries.md`](../02-architecture/pipeline-boundaries.md)
- Upload/lifecycle: [các tính năng chính — tải file](core-features.md#upload)
- Ghi âm và bản ghi: [các tính năng chính — ghi âm](core-features.md#ghi-am)
- WebSocket contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)
- UI audio artifact: [`../09-frontend/ui-design.md`](../09-frontend/ui-design.md)
