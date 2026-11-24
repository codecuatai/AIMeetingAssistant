# Kế hoạch triển khai tác vụ xử lý âm thanh

| Thuộc tính | Nội dung |
| --- | --- |
| Trạng thái | Kế hoạch triển khai; các mục trong backlog chưa được coi là đã hoàn thành |
| Phạm vi | Từ thu nhận/upload media đến `NORMALIZED_AUDIO`, `PEAKS` và đầu vào ổn định cho ASR |
| Người dùng kết quả | Người ghi âm, người xem lại audio, pipeline ASR và nhóm đánh giá chất lượng |
| Tài liệu liên quan | [Luồng xử lý hiện tại](../features/audio-processing-flow.md), [ranh giới pipeline](pipeline-boundaries.md), [release gates](../07-operations/quality-and-release.md) |

## 1. Mục tiêu và kết quả cần bàn giao

Tác vụ này phải nhận một bản ghi âm hoặc video hợp lệ, giữ nguyên bản gốc, tạo các bản audio có thể nghe và kiểm chứng sau từng bước, rồi giao một WAV mono 16 kHz PCM 16-bit cùng mốc thời gian gốc cho ASR. Việc làm sạch âm thanh chỉ được coi là cải thiện khi đo trên dữ liệu đại diện và không làm mất lời nói quan trọng.

Kết quả bàn giao gồm:

1. Luồng upload/ghi âm → xử lý → phát lại ổn định với input hợp lệ và báo lỗi rõ với input không hợp lệ.
2. Bộ artifact có nguồn gốc, revision, thông số xử lý, checksum và chính sách lưu/xóa rõ ràng; retry không tạo bản ghi trùng.
3. Bộ kiểm thử tích hợp có audio thật cho định dạng, thời lượng, timeline, lỗi FFmpeg, retry và quyền truy cập asset.
4. Báo cáo benchmark so sánh bản gốc và từng cấu hình lọc; có số liệu theo file, điều kiện thu, thời gian và tài nguyên.
5. Quyết định có bằng chứng cho từng bộ lọc: giữ mặc định, điều chỉnh, chỉ cung cấp để nghe thử, hoặc bỏ khỏi đường ASR.

Đây là kế hoạch cho **audio batch** đang dùng trong sản phẩm. ASR, diarization, tóm tắt và RAG là downstream; tài liệu này chỉ chốt đầu vào, timestamp và kiểm tra tích hợp với chúng. Streaming ASR, dịch thời gian thực, voice sample và AEC hai nguồn nằm ở nhánh mở rộng sau khi nền tảng batch được đo và ổn định.

## 2. Baseline được xác nhận từ code

| Thành phần | Hiện trạng | Giới hạn cần xử lý |
| --- | --- | --- |
| Thu âm trình duyệt | `getUserMedia` và `getDisplayMedia` được trộn bằng Web Audio rồi ghi một track `MediaRecorder`; phát Blob ngay, upload rồi dispatch pipeline | Sau khi trộn không còn micro và tín hiệu loa tham chiếu riêng để làm acoustic echo cancellation đúng nghĩa |
| Upload | API kiểm filename, giới hạn 200 MiB và magic bytes; lưu `ORIGINAL_MEDIA` | Route upload trực tiếp đọc toàn bộ request body vào bộ nhớ; cần đo và giới hạn tài nguyên khi nhiều file lớn cùng lúc |
| Tiền xử lý | Worker dùng FFmpeg tạo `DECODED_AUDIO` cho video, `ECHO_REDUCED_AUDIO`, `NOISE_REDUCED_AUDIO`, `VOICE_ACTIVITY_AUDIO`, rồi `NORMALIZED_AUDIO` | Bước “giảm vọng” hiện là high/low-pass + compressor; `VOICE_ACTIVITY_AUDIO` là audio gate để nghe, không phải đầu vào ASR |
| VAD/peaks | Energy VAD tính voice spans trên normalized WAV; peaks JSON mặc định 2.048 bucket | Chưa có đánh giá speech recall hoặc độ trễ giao diện trên dữ liệu đại diện |
| ASR handoff | ASR đọc `NORMALIZED_AUDIO` được tạo từ `NOISE_REDUCED_AUDIO`, không đọc audio đã gate | Chất lượng bộ lọc và WER chưa được benchmark; phải giữ timeline không bị nén/cắt |
| Checkpoint/asset | Checkpoint theo `(meeting_id, revision, stage)`; các asset WAV có ID/key ổn định theo revision | Bảng asset chưa có cột revision; API/UI chọn asset theo `kind`, nên cần xác định rõ asset của run đang hiển thị khi xử lý lại |
| Echo suppression | Có primitive `EchoGate` và `TranscriptEcho` cùng test đơn vị | Chưa nối vào runtime với hai nguồn tín hiệu và chưa có phép đo false suppression |

Đường code chính: `apps/web/src/components/workspace/live-recording-panel.tsx`, `services/api/src/api/routes/meetings.py`, `services/api/src/modules/media/policy.py`, `services/worker/src/pipelines/runner.py`, `services/worker/src/pipelines/media_ingestion/`, `services/worker/src/pipelines/audio_preprocessing/` và `apps/web/src/components/workspace/audio-processing-panel.tsx`.

## 3. Luồng đích và hợp đồng dữ liệu

```text
Browser upload/record
  → ORIGINAL_MEDIA bất biến + kiểm tra định dạng/size/quyền truy cập
  → media-processing: probe → decode (nếu video) → lọc theo cấu hình đã chốt
  → NORMALIZED_AUDIO 16 kHz mono PCM16 + PEAKS + metadata/revision
  → speech-processing: ASR → diarization → transcript với timestamp theo audio gốc
```

### Invariant bắt buộc

- `ORIGINAL_MEDIA` không bị ghi đè bởi filter hoặc retry. Chỉ nhận asset đã upload hoàn tất và qua kiểm tra trước khi dispatch.
- Mỗi output gắn với `meeting_id`, `pipeline_revision`, `source_asset_id`, `kind`, `object_key`, `sha256`, `byte_size`, `content_type`, `duration_seconds`, sample rate/channel, phiên bản cấu hình FFmpeg và thời điểm tạo. Những trường chưa tồn tại là thay đổi schema/API cần triển khai, không phải hợp đồng hiện đã có.
- Audio cấp cho ASR phải là mono, 16 kHz, PCM 16-bit. Sai định dạng, audio không có stream, audio quá dài hoặc decode lỗi phải tạo lỗi có mã rõ; không đưa file rỗng sang ASR.
- Không cắt hoặc nén timeline trước ASR. Nếu một phương án tương lai cắt vùng im lặng, nó phải lưu mapping từ thời gian ASR về thời gian media gốc và có test khôi phục mốc.
- Stage hoàn tất chỉ khi object đã ghi và kiểm tra được, metadata đã commit, checksum khớp và checkpoint thành công. Retry cùng revision phải trả lại cùng kết quả hoặc ghi đè có kiểm soát, không nhân đôi asset/transcript.
- UI chỉ phát asset thuộc revision người dùng đang xem; asset đang tạo, lỗi hoặc hết hạn signed URL phải hiện trạng thái tương ứng. Không suy luận stage thành công chỉ từ việc tìm thấy một asset cùng `kind` của revision cũ.
- URL tải asset và route thao tác phải kiểm quyền theo meeting; raw media và audio trung gian tuân theo retention policy và không xuất hiện trong log nội dung.

### Thứ tự xử lý dự kiến

1. API xác nhận upload, lưu metadata gốc và phát sự kiện nhận file.
2. Worker probe container/stream và kiểm điều kiện tài nguyên trước FFmpeg.
3. Decode video nếu cần; chạy từng filter trên phiên bản audio liền trước. Ghi artifact, metadata và trạng thái cho từng bước.
4. Chọn tín hiệu đầu vào ASR theo quyết định benchmark, normalize rồi tạo peaks/VAD diagnostics. Hiện baseline dùng audio sau khử nhiễu.
5. Kiểm duration và timeline; chỉ sau đó mở khóa `speech-processing`.

## 4. Backlog triển khai theo thứ tự phụ thuộc

Mỗi mã dưới đây có thể thành một ticket riêng. `P0` là điều kiện của luồng batch đáng tin cậy; `P1` là cải thiện chất lượng/khả năng quan sát sau khi có baseline đo được; `P2` là mở rộng cần thiết kế capture khác.

### M0 — Chốt dữ liệu mẫu và baseline đo được (P0)

| Mã | Việc làm | Đầu ra/tiêu chí hoàn thành |
| --- | --- | --- |
| AUD-01 | Lập bộ fixture ngắn không nhạy cảm gồm WAV, MP3, WebM/Ogg, M4A, MP4; mono/stereo, lời nhỏ, im lặng, nhiễu, file hỏng và video không có audio. Ghi license, hash, thời lượng, sample rate và expected result. | Manifest fixture được version hóa; file có dữ liệu thật nhạy cảm ở kho riêng có quyền truy cập, không commit vào Git. |
| AUD-02 | Tạo lệnh benchmark baseline chạy cùng input qua pipeline hiện tại, ghi duration, wall time, peak RAM/disk, output size, FFmpeg version và lỗi theo file. | Có một report tái lập được cho B0 (decode + normalize) và pipeline hiện hành; chưa dùng kết quả làm tuyên bố chất lượng. |
| AUD-03 | Khóa cách chuẩn hóa transcript và nhãn vùng có lời cho tập đánh giá. Tách development/test theo cuộc họp và người nói. | Quy tắc gán nhãn, split và script tính WER/CER, term recall, speech recall được review trước khi tuning filter. |

### M1 — Cứng hóa ingestion và xử lý file (P0; sau AUD-01)

| Mã | Việc làm | Đầu ra/tiêu chí hoàn thành |
| --- | --- | --- |
| AUD-04 | Thay đường upload trực tiếp đọc toàn bộ body bằng luồng có giới hạn thực thi; xác minh size/hash sau upload, kể cả upload qua signed URL. Chặn dispatch khi object còn thiếu hoặc sai checksum. | File vượt 200 MiB bị từ chối trước khi ghi hoàn tất; nhiều upload đồng thời không làm bộ nhớ API tăng theo tổng dung lượng file. |
| AUD-05 | Probe media bằng FFmpeg/ffprobe trước xử lý, giới hạn thời lượng, số stream, tốc độ giải mã và dung lượng file tạm/output theo cấu hình. Lỗi container lạ, không có audio, timeout, disk full được phân loại. | Test tích hợp trên file hợp lệ, hỏng, “video không audio”, timeout; worker dọn thư mục tạm sau mọi nhánh. Giới hạn cụ thể được chốt từ AUD-02. |
| AUD-06 | Tách hợp đồng của bước decode, filter, normalize, peaks và VAD; mỗi bước ghi manifest cấu hình và checksum. Chọn rõ audio đầu vào ASR theo revision. | Có API nội bộ/typed model cho artifact; test chứng minh mono 16 kHz PCM16, duration/timestamp không đổi quá dung sai được chốt từ fixture. |

### M2 — Revision, retry và giao diện theo dõi (P0; sau AUD-06)

| Mã | Việc làm | Đầu ra/tiêu chí hoàn thành |
| --- | --- | --- |
| AUD-07 | Bổ sung quan hệ source/revision cho asset ở DB, worker store, API response và frontend model. Định nghĩa migration cho asset cũ và cách chọn revision mặc định. | API trả đúng artifact của run được chọn; xử lý lại cùng meeting không làm UI trộn file cũ và mới. |
| AUD-08 | Làm rõ transaction giữa object storage, asset metadata và checkpoint; bổ sung đối soát object thiếu, retry và cleanup object mồ côi. | Fault injection sau mỗi bước ghi chứng minh retry idempotent, không tạo duplicate asset hoặc đánh dấu `COMPLETED` khi thiếu object. |
| AUD-09 | Hiển thị trạng thái từng bước, lỗi có thể xử lý, revision, nhãn “giảm âm phòng” chính xác; thêm phát A/B bản gốc và bản xử lý với cùng mốc seek. Dùng `PEAKS` thật nếu tích hợp waveform. | Người dùng nghe được đúng file của bước đã hoàn tất, refresh signed URL khi hết hạn; UI không gọi filter hiện tại là AEC thật. |

### M3 — Đánh giá và quyết định filter (P1; sau M0–M2)

| Mã | Việc làm | Đầu ra/tiêu chí hoàn thành |
| --- | --- | --- |
| AUD-10 | Chạy ablation B0 chỉ decode/normalize, B1 thêm giảm âm phòng hiện có, B2 thêm khử nhiễu, B3 cả hai; giữ cùng ASR/model/hardware. | Bảng theo file và điều kiện thu: WER/CER, term recall, duplicate/missing utterance, speech recall, RTF, RAM/disk, đánh giá nghe mù; báo chênh lệch và khoảng tin cậy theo cuộc họp. |
| AUD-11 | Đánh giá energy VAD trên nhãn vùng có lời; so sánh cấu hình chỉ dùng để phân tích với cấu hình thực sự chọn vùng ASR trong nhánh thí nghiệm riêng. | Báo false positive/false negative và lời nhỏ bị mất; không khẳng định VAD cải thiện ASR khi runtime vẫn đọc audio không gate. |
| AUD-12 | Chốt default filter dựa trên AUD-10/11, version hóa thông số và rollback switch. | Có quyết định viết rõ từng filter và threshold; test hồi quy trên các case mà bản xử lý từng làm WER tăng hoặc mất lời. |

### M4 — Echo hai nguồn và realtime (P2; sau baseline batch)

| Mã | Việc làm | Đầu ra/tiêu chí hoàn thành |
| --- | --- | --- |
| AUD-13 | Thiết kế capture micro và far-end reference riêng, đồng bộ clock/sample count, chính sách đồng ý/lưu trữ và fallback khi browser không cấp system audio. | Prototype chứng minh hai track giữ được timestamp và quyền truy cập; mixed recording cũ vẫn đọc được. |
| AUD-14 | Nối EchoGate/TranscriptEcho theo hợp đồng event có khả năng retract; thử double-talk, tiếng loa đơn lẻ và người gần mic nói nhỏ. | Đo duplicate rate, speech recall, false suppression và latency so với bản không suppression; không bật mặc định nếu mất lời vượt ngưỡng đã chốt. |
| AUD-15 | Nếu chọn acoustic AEC thật, thêm adapter có far-end reference và benchmark riêng, thay vì gọi filter high/low-pass hiện tại là AEC. | Kết quả được đánh giá trên dữ liệu hai nguồn và listening test; bật bằng cấu hình có rollback. |

## 5. Ma trận kiểm thử và nghiệm thu

| Lớp kiểm tra | Kịch bản bắt buộc | Bằng chứng cần lưu |
| --- | --- | --- |
| Unit | Magic bytes/đuôi file, WAV header, chọn nguồn ASR, tính duration/peaks, lỗi thiếu stream, mapping timestamp | Test deterministic chạy trong CI |
| Integration | Upload → S3 → worker → asset API → phát lại; WAV/MP3/WebM/Ogg/M4A/MP4; file hỏng, quá size, im lặng, video không audio | Test ID, fixture hash, checkpoint và asset manifest |
| Retry/failure | FFmpeg timeout, worker chết sau khi ghi object, DB lỗi, signed URL hết hạn, chạy lại revision mới | Trạng thái cuối, số asset, orphan cleanup, log lỗi không chứa nội dung audio |
| Security | Người không thuộc meeting không tải được bản gốc hoặc artifact; object tạm và bản hết hạn được xóa theo policy | Test cross-user/cross-tenant và nhật ký cleanup |
| Quality | B0–B3 và VAD trên test split cố định; nhóm tiếng nhỏ, nhiễu, vọng, chồng lời, code-switching | Raw results, summary, điều kiện chạy, CI theo cuộc họp |
| UX | Bản gốc phát ngay sau ghi; bước chưa xong/failed hiển thị đúng; seek A/B không lệch; không trộn revision | Kịch bản manual hoặc browser test có ảnh/video và kết quả |

**Điều kiện đóng P0:** AUD-01 đến AUD-09 có test/bằng chứng tương ứng; tất cả định dạng công bố trong upload policy đi được từ API đến `NORMALIZED_AUDIO`; ASR nhận đúng file và mốc thời gian; lỗi không để meeting ở trạng thái thành công giả; retry và revision không trộn asset. Không dùng mục tiêu WER/latency từ PRD như kết quả đã đạt.

**Điều kiện bật thay đổi filter mặc định:** AUD-10 đến AUD-12 có báo cáo trên test split cố định, không giảm speech recall ở các case quan trọng theo ngưỡng được nhóm chốt trước khi xem test, và có cách quay về cấu hình trước. Nếu các bộ lọc không giúp ASR, ưu tiên giữ bản lọc làm artifact tùy chọn để nghe thay vì ép vào nguồn ASR.

## 6. Thứ tự thực hiện và phụ thuộc

```text
M0: AUD-01 → AUD-02 → AUD-03
        ↓
M1: AUD-04 → AUD-05 → AUD-06
        ↓
M2: AUD-07 → AUD-08 → AUD-09
        ↓
M3: AUD-10 → AUD-11 → AUD-12
        ↓
M4: AUD-13 → AUD-14 → AUD-15
```

Thứ tự ưu tiên khi nguồn lực giới hạn: **đo baseline và bảo vệ file đầu vào → correctness/retry/revision → chất lượng filter → hai nguồn/realtime**. Mỗi milestone có thể giao khi tiêu chí của nó đạt, không chờ toàn bộ M4. Không cam kết thời lượng hoặc nhân sự trước khi có kết quả AUD-02 và năng lực máy chạy model.

## 7. Quyết định cần chốt trong quá trình làm

| Quyết định | Người/phần việc chịu trách nhiệm đề xuất | Căn cứ để chốt |
| --- | --- | --- |
| Giới hạn thời lượng/audio stream/output và timeout theo định dạng | Backend + worker, AUD-02/05 | Profile tài nguyên trên file lớn và khả năng vận hành của môi trường triển khai |
| Cấu hình filter mặc định cho ASR | Audio/ASR, AUD-10/12 | WER/CER, speech recall, nghe mù và độ trễ trên test split |
| Cách lưu revision và migration asset cũ | Backend + frontend, AUD-07 | API contract, tính tương thích dữ liệu hiện có và hành vi UI khi rerun |
| Retention bản gốc/trung gian và audit log | Product + vận hành/bảo mật, AUD-08 | Mục đích đối chiếu, dữ liệu nhạy cảm, chi phí lưu trữ và yêu cầu triển khai |
| Có thu riêng micro/system audio hay không | Product + frontend + audio, AUD-13 | Giá trị AEC so với quyền truy cập browser, sự đồng ý của người tham gia và benchmark |

Nếu chưa có quyết định cho một mục, triển khai sau mục đó giữ cấu hình hiện tại và không gắn nhãn “đã cải thiện” cho chất lượng âm thanh.
