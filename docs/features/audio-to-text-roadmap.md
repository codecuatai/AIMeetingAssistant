# Feature: Audio → Text cho cuộc họp tiếng Việt

**Trạng thái:** đề xuất phát triển, chưa phải tính năng đã hoàn tất.

**Phạm vi ưu tiên:** audio/video đã tải lên hoặc bản ghi sau khi dừng ghi âm. Realtime là giai đoạn sau.

## 1. Mục tiêu của feature

Tạo bản ghi có nội dung đủ chính xác để tìm kiếm, nghe lại đúng đoạn, sửa lỗi và làm nguồn bằng chứng cho tóm tắt/việc cần làm/quyết định. Feature cần xử lý được tiếng Việt xen thuật ngữ IT, khoảng lặng, tiếng ồn và file họp dài. Người dùng phải phân biệt được văn bản do ASR tạo với văn bản đã được người sửa.

**Đầu ra mong muốn:** mỗi đoạn có `sourceId`, thời gian bắt đầu/kết thúc theo timeline audio gốc, văn bản, trạng thái cần kiểm tra, nhãn người nói nếu có và phiên bản bản ghi. Không diễn giải điểm `confidence` hiện tại thành xác suất đúng: adapter đang lấy `exp(avg_logprob)`, chỉ nên xem là tín hiệu để ưu tiên rà soát.

## 2. Điểm xuất phát trong code

| Đã có | Giới hạn hiện tại |
| --- | --- |
| Browser ghi âm/upload; FFmpeg tạo audio chuẩn hóa và giữ audio gốc. | Microphone và system audio được trộn thành một track, nên khó tách nguồn khi có tiếng vọng/chồng lời. |
| Worker dùng Faster-Whisper, mặc định từ cấu hình là `large-v3-turbo`, `int8`, `vi`; adapter có thể đổi provider. | Chưa có benchmark cố định cho audio họp tiếng Việt/thuật ngữ IT. |
| Faster-Whisper đang gọi `vad_filter=True`; pipeline cũng có energy VAD để tạo artifact. | Hai mục đích VAD chưa được đo riêng; filter hiện có thể bỏ hẳn đoạn bị coi là bất thường. |
| Segment có thời gian, text, `sourceId`; UI tìm, sao chép và seek tới audio. | Chưa có chỉnh sửa, phiên bản transcript, word timestamp hoặc cách hiển thị đoạn cần rà soát. |
| Stage `SPEECH_TO_TEXT` và `SPEAKER_DIARIZATION` có checkpoint. | Energy diarization hiện gắn `SPEAKER_00` cho các voice span, chưa phân biệt nhiều người nói. |
| API có đường realtime thử nghiệm. | UI đang xử lý sau khi upload; backend realtime nhận buffer WebM tích lũy và nhận dạng lại, chưa có giao thức partial/final bền vững. |

Code liên quan: `services/worker/src/providers/asr/`, `services/worker/src/pipelines/runner.py`, `services/worker/src/pipelines/speech_to_text/`, `services/api/src/api/routes/meetings.py`, `apps/web/src/components/workspace/transcript-view.tsx`.

## 3. Quyết định công nghệ

| Phần | Chọn cho giai đoạn gần | Lý do |
| --- | --- | --- |
| Thu và lưu audio | Giữ MediaRecorder/Web Audio API, `ORIGINAL_MEDIA` trong S3-compatible storage. | Tận dụng luồng upload đang chạy; luôn giữ bản gốc để đối chiếu. |
| Chuẩn hóa | FFmpeg trong worker, PCM mono 16 kHz cho ASR. | Đã có artifact và checkpoint; dễ so sánh audio gốc, khử nhiễu, chuẩn hóa. |
| ASR batch | Giữ [Faster-Whisper/CTranslate2](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md), đo `large-v3-turbo` với ít nhất một model nhỏ hơn trên cùng tập kiểm thử. | Đã tích hợp; chọn model bằng số đo chất lượng, tốc độ và bộ nhớ của dự án. |
| VAD | Dùng Silero VAD đã được Faster-Whisper tích hợp qua `vad_filter=True` cho thử nghiệm ASR; energy VAD hiện có dùng để quan sát artifact. | Tránh thêm một pipeline VAD mới trước khi đo phần audio bị bỏ sót. [Tham số VAD](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md#vad-filter) có thể tinh chỉnh. |
| Đánh giá | [JiWER](https://github.com/jitsi/jiwer/blob/master/docs/usage.md) cho WER/CER, script đánh giá riêng trong `scripts/`. | Có thể tái lập phép đo; không dùng cảm nhận vài file mẫu để chọn model. |
| Nhiều người nói | Giữ energy diarization làm fallback; thử [pyannote.audio](https://github.com/pyannote/pyannote-audio/blob/main/README.md) như adapter tuỳ chọn sau khi có nhãn speaker. | Cần đo DER và chi phí tài nguyên trước khi đưa vào đường mặc định; model Community-1 cần chấp nhận điều kiện và token để tải. |
| Điều phối/lưu trữ | Giữ Celery + Redis, PostgreSQL checkpoint và object storage; thêm transcript revision/provenance. | Chạy lại ASR an toàn, không làm mất bản ghi đã được người sửa. |

Không thêm LLM để “sửa” bản ghi ở giai đoạn đầu: một bản sửa không có đối chiếu audio có thể tạo nội dung không được nói. Glossary là gợi ý nhận dạng và chuẩn hóa có kiểm soát, không được tự thêm câu vào transcript.

## 4. Luồng xử lý đề xuất

```mermaid
flowchart TD
    A[Upload hoặc dừng ghi âm] --> B[Lưu ORIGINAL_MEDIA]
    B --> C[Kiểm tra định dạng, duration, kênh audio]
    C --> D[FFmpeg chuẩn hóa và lưu NORMALIZED_AUDIO]
    D --> E[VAD và đánh dấu khoảng có lời]
    E --> F[Faster-Whisper nhận dạng, timestamp]
    F --> G[Chuẩn hóa text, phát hiện đoạn bất thường]
    G --> H[Ghép timeline gốc và gắn speaker tạm]
    H --> I[Lưu transcript revision + model/config/audio provenance]
    I --> J[UI: nghe lại, tìm kiếm, rà soát, sửa]
    I --> K[Tóm tắt và RAG dùng đúng revision]
    J -->|người dùng sửa| L[Tạo revision mới]
    L --> K
```

**Ràng buộc quan trọng:** thời gian của segment luôn thuộc timeline `ORIGINAL_MEDIA`, kể cả khi VAD/chunking bỏ khoảng lặng. Nếu cắt audio thành chunk, lưu `chunkOffset` và cộng lại khi trả timestamp. Khi chạy lại ASR mà ranh giới đoạn thay đổi, tạo transcript revision mới; mọi citation của tóm tắt/RAG phải gắn revision cũ hoặc được tạo lại. Không âm thầm tái sử dụng `sourceId` cho một câu khác.

Với đoạn nghi vấn, giữ bản ASR thô và gắn `needsReview`/`reason` thay vì xóa ngay. Chỉ bỏ đoạn chắc chắn không có nội dung sau khi đánh giá tỷ lệ bỏ sót lời nói; có thể cho người dùng nghe lại đoạn bị đánh dấu.

## 5. Thứ tự triển khai

### Giai đoạn A — Baseline đo được

1. Lập tập audio có sự đồng ý sử dụng: họp tiếng Việt rõ tiếng, code-switching IT, mic xa, tiếng vọng, nhiều người, khoảng lặng và file dài. Tách tập phát triển với tập kiểm thử; lưu bản chép tay và mốc speaker khi có.
2. Ghim model revision, tham số ASR/VAD/filter, phiên bản audio đầu vào và phần cứng cho mỗi lần chạy. Lưu prediction thô cùng kết quả sau filter.
3. Đo WER, CER, tỷ lệ đúng thuật ngữ, tỷ lệ speech bị bỏ, sai số timestamp, thời gian xử lý trên mỗi phút audio và RAM/VRAM cao nhất. Báo kết quả theo từng nhóm audio, không chỉ trung bình chung.

**Hoàn thành khi:** một lệnh đánh giá cho ra cùng schema báo cáo và chạy lại được trên cùng dữ liệu; có baseline trước khi chỉnh model/filter.

### Giai đoạn B — ASR batch đáng tin cậy

1. Kiểm tra audio rỗng, không có lời, lỗi decode, file quá dài; trả trạng thái dễ hiểu và không đưa transcript rỗng vào bước tóm tắt như thể đã có nội dung.
2. Tách cấu hình ASR/VAD/filter khỏi code; ghi chúng vào metadata của lần chạy. Thử trên audio gốc chuẩn hóa và audio đã khử nhiễu vì khử nhiễu mạnh có thể làm mất phụ âm/từ kỹ thuật.
3. Xem lại `apply_filters`: thống kê đoạn bị loại; đưa đoạn nghi vấn vào hàng đợi rà soát. Thêm glossary theo cuộc họp hoặc tổ chức, có revision và kiểm tra thuật ngữ sau khi nhận dạng.
4. Nếu file dài cần chia chunk, xử lý overlap/dedup và offset timestamp; kiểm thử câu nằm ở ranh giới chunk. Thử `word_timestamps=True` khi UI thực sự cần highlight theo từ; [Faster-Whisper hỗ trợ word timestamp](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md#word-level-timestamps).

**Hoàn thành khi:** chạy lại cùng input/config cho cùng kết quả logic; không mất mốc thời gian, không nhân đôi câu ở ranh giới và có log lý do cho đoạn bị loại/đánh dấu.

### Giai đoạn C — Transcript có thể sửa và truy vết

1. Thêm `transcriptRevision`, `audioAssetId`, model/config/glossary revision; segment lưu `origin=ASR|HUMAN`, người và thời điểm sửa.
2. API nhận sửa text/speaker/timestamp với kiểm tra revision để tránh ghi đè thay đổi của người khác. UI cho nghe và sửa từng đoạn, đánh dấu đoạn chưa kiểm tra.
3. Khi ASR chạy lại hoặc người dùng sửa nội dung, đánh dấu summary/RAG cũ là stale; cho tạo lại theo revision mới. Citation luôn trỏ về đúng đoạn và revision đã dùng.

**Hoàn thành khi:** sửa một câu không mất audio gốc hoặc lịch sử; tóm tắt cũ không bị trình bày là còn khớp với bản ghi mới.

### Giai đoạn D — Nhiều người nói và realtime

Thử adapter diarization thật trên tập có nhãn speaker; đo DER và xử lý chồng lời trước khi thay fallback `SPEAKER_00`. Realtime chỉ triển khai sau khi batch ổn định: gửi chunk có sequence/time offset, tách `partial` và `final`, chống trùng khi reconnect, và đối chiếu bản realtime tạm với bản batch cuối. Không ghi partial vào transcript đã xác minh.

## 6. Thay đổi dự kiến theo module

| Module | Việc cần làm |
| --- | --- |
| `services/worker/src/providers/asr/faster_whisper.py` | Thêm metadata model/config, tuỳ chọn word timestamp, tín hiệu nghi vấn và thử nghiệm VAD/glossary. |
| `services/worker/src/pipelines/runner.py` | Tách raw ASR và filtered transcript, bảo toàn offset, checkpoint/retry theo revision. |
| `services/worker/src/pipelines/speech_to_text/filters/` | Chuyển từ xóa im lặng sang phân loại đoạn cần rà soát; đo false deletion. |
| `infra/postgres/migrations/` và `services/api/` | Lưu revision/provenance/corrections; API reprocess và chỉnh sửa có kiểm tra xung đột. |
| `apps/web/src/components/workspace/transcript-view.tsx` | Hiển thị trạng thái, nghe lại, sửa từng đoạn và báo summary đã cũ. |
| `scripts/` và `services/worker/tests/` | Harness WER/CER, fixture ranh giới chunk, audio rỗng/nhiễu, tính ổn định source ID. |

## 7. Quy tắc nghiệm thu feature

- Không mất bản audio gốc hoặc transcript do người sửa khi chạy lại ASR.
- Mỗi đoạn hiển thị phải seek được vào audio đúng vị trí; timestamp sau VAD/chunking nằm trên timeline gốc.
- Lỗi ASR, audio không có lời và thiếu model có thông báo riêng; retry không chạy lại toàn bộ media nếu checkpoint còn hợp lệ.
- Chất lượng được so với baseline trên cùng tập kiểm thử; báo WER/CER và thuật ngữ theo từng nhóm audio, cùng latency/tài nguyên. Chỉ chốt ngưỡng chất lượng sau khi có baseline thực tế.
- Bản tóm tắt và citation không được âm thầm dùng transcript revision cũ sau khi người dùng sửa hoặc ASR chạy lại.

**Bước triển khai đầu tiên nên làm:** Giai đoạn A và phần audio rỗng/lỗi của Giai đoạn B. Đây là dữ liệu cần có để chọn model và quyết định có nên thêm chunking, diarization hay realtime, thay vì thay nhiều công nghệ cùng lúc.
