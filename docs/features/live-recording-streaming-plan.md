# Kế hoạch ghi âm trực tiếp, ASR streaming và gắn nhãn người nói

| Trạng thái | UI đang thu/đang xử lý và ẩn transcript preview đã triển khai; ASR streaming thật và live diarization còn planned |
| --- | --- |
| Dành cho | Product, Frontend, Backend, AI/audio, Research |
| Phạm vi | Ghi âm trực tiếp trong workspace; không thay thế luồng upload và xử lý batch |
| Tài liệu liên quan | [Quy trình xử lý âm thanh](audio-processing-flow.md), [lộ trình Audio → Text](audio-to-text-roadmap.md), [diarization](diarization.md), [API contract](../04-api/api-contract.md) |

## 1. Mục tiêu sản phẩm

Khi người dùng bấm **Bắt đầu ghi âm**, audio được xử lý và gửi liên tục. Trong lúc họp, hệ thống đưa từng câu đã ổn định thành một utterance final kèm nhãn **Người nói 1**, **Người nói 2**. Không hiển thị khung văn bản nháp có thể bị thay toàn bộ sau khi dừng. Độ trễ ngắn để ASR chốt câu và diarization chốt speaker là có chủ đích; realtime không có nghĩa là không có độ trễ.

Trong giao diện chỉ hiện các đoạn đã chốt, gắn nhãn speaker và timestamp. Khi đang thu mà chưa có câu final, hiện trạng thái **“Đang nghe/Đang nhận dạng”** cùng spinner; phần giả thuyết chưa ổn định được giữ nội bộ, không đưa vào transcript. Nếu không đủ bằng chứng để chốt speaker trong giới hạn chờ, lưu đoạn với **“Chưa rõ người nói”** thay vì đoán.

Giữ audio gốc để phát lại và đối chiếu, nhưng transcript do luồng realtime tạo ra là nguồn chính thức. Sau khi dừng, chỉ flush phần buffer cuối; không chạy batch rồi âm thầm thay transcript realtime. Luồng upload file có sẵn tiếp tục dùng pipeline batch.

## 2. Hiện trạng và khoảng cách tới mục tiêu

Trước thay đổi 30/10, browser vẫn thu file WebM đầy đủ và recorder phụ gửi đoạn khoảng 10 giây để tạo preview. Sau thay đổi đó, recorder phụ gửi chunk khoảng 2,5 giây và API lưu preview segment theo timestamp toàn cuộc họp. Khi dừng, client upload audio gốc, rồi worker vẫn chạy pipeline batch và có thể thay preview bằng transcript cùng speaker alignment cuối.

Vì vậy trải nghiệm hiện tại là **preview theo đoạn**, chưa phải ASR streaming trên audio liên tục. Các đoạn preview chưa nối ngữ cảnh tốt, chưa có diarization trực tiếp, và thời gian chờ có thể xấp xỉ độ dài đoạn cộng với thời gian nhận dạng. Luồng upload và batch đã có vẫn cần cho file ghi sẵn và làm phương án đối chiếu.

**Cập nhật triển khai 30/10/2026:** recorder phụ hiện gửi cửa sổ khoảng 8 giây để giữ ngữ cảnh cho ASR; API trả segment preview có mốc thời gian toàn cuộc họp và chặn các mẫu hallucination quảng bá video rõ ràng. UI không còn render preview text, hiển thị spinner cho tab Audio/ASR trong lúc ghi và chỉ hiện spinner ở từng stage đang chạy. Đây vẫn là ASR theo cửa sổ chunk, chưa phải streaming model. Speaker label realtime chưa có; transcript batch hiện còn được tạo sau khi dừng. Do đó chưa đạt yêu cầu transcript final có speaker ngay trong lúc ghi.

## 3. Luồng đích

```text
Microphone + tab/system audio
              ↓
Capture liên tục; giữ audio gốc để phát lại
              ↓
Xử lý streaming nhẹ: mix/cân mức, resample, VAD và xử lý nhiễu phù hợp
              ↓
WebSocket phiên ghi âm: audio frame có sequence và timestamp
              ↓
      ┌───────┴────────┐
      ↓                ↓
 ASR streaming    Diarization streaming
      └───────┬────────┘
              ↓ căn chỉnh kết quả theo timestamp
 Chỉ phát utterance final khi ASR và speaker attribution ổn định
              ↓ dừng ghi
 Flush phần cuối → đánh dấu transcript hoàn tất
              ↓
 Extraction summary/action/decision và RAG
```

ASR và diarization có thể chạy song song trên cùng audio frame; sau đó ghép kết quả theo thời gian. Nếu provider/model hiện có chỉ hỗ trợ xử lý file hoặc đoạn hoàn chỉnh, cần adapter/model streaming riêng cho đường ghi trực tiếp. Không giả định mọi bộ lọc FFmpeg hiện tại đều chạy được trên frame trực tiếp.

## 4. Nguyên tắc thiết kế

1. **Streaming end-to-end:** browser gửi frame nhỏ và liên tục; không gom nhiều giây thành file độc lập để gọi ASR. Kích thước frame và nhịp gửi phải được xác nhận theo provider/model được chọn.
2. **DSP tương thích streaming:** dùng xử lý có trạng thái và độ trễ thấp cho đường trực tiếp. Các bước cần toàn file, ví dụ một số filter FFmpeg hoặc phân tích lại toàn cục, chỉ dùng ở batch/final reconciliation.
3. **Giữ timeline gốc:** mỗi audio frame và transcript segment có sequence/timestamp; mất kết nối hoặc nhận kết quả trễ không được làm đảo thứ tự hay cộng dồn sai thời gian.
4. **Chỉ transcript final được hiển thị:** giả thuyết ASR chưa ổn định có thể tồn tại trong buffer nội bộ nhưng không được trình bày như nội dung transcript. Segment chỉ được phát và lưu chính thức sau khi đã qua điều kiện chốt ASR + speaker; một khi final thì không bị batch âm thầm ghi đè.
5. **Nhãn là speaker ID, không phải danh tính:** mặc định hiển thị “Người nói 1/2”. Chỉ hiện tên thật nếu người dùng xác nhận hoặc có participant track đáng tin cậy. Không nhận diện xuyên cuộc họp trong phạm vi này.
6. **Audio gốc vẫn được lưu:** streaming transcript không thay yêu cầu nghe lại audio. Việc giữ, xóa và thời hạn lưu tuân theo chính sách asset hiện hành.
7. **Không chặn phần sau:** khi transcript được chốt, extraction summary/action/decision và RAG tiếp tục chạy độc lập như hiện tại.

## 5. Độ trễ và chất lượng mục tiêu

Đây là mục tiêu nghiệm thu ban đầu, cần đo trên máy và provider thực tế trước khi cam kết sản phẩm:

| Chỉ số | Mục tiêu đề xuất | Ghi chú |
| --- | --- | --- |
| Utterance final đầu tiên | P95 ≤ 3 giây sau khi kết thúc một lượt/câu nói | Tính cả capture, mạng, ASR, diarization và bước chờ ngắn để chốt |
| Speaker label final | P95 ≤ 3 giây sau khi kết thúc lượt nói | Overlap/âm thanh không rõ có thể chốt thành “Chưa rõ người nói” |
| Chốt sau khi dừng | ≤ 3 giây cho phần audio cuối | Không chạy lại batch trên luồng ghi thành công; không mất buffer chưa flush |
| Tính đầy đủ | Không mất/nhân đôi segment trong reconnect và finalize | Đối chiếu sequence, timestamp và transcript cuối |

Các con số là mục tiêu nghiệm thu ban đầu, cần benchmark provider thật. Có thể hiển thị spinner khi chờ; không hạ tiêu chuẩn final để chạy theo số mili giây nếu phải đánh đổi bằng transcript hoặc speaker sai.

## 6. Kế hoạch theo giai đoạn

### Giai đoạn 0 — Chốt baseline và lựa chọn streaming

- Đo đường hiện tại: thời gian từ đầu audio chunk 2,5 giây đến preview; so sánh baseline chunk 10 giây, batch latency, chất lượng ASR và speaker alignment.
- Chọn một provider/model ASR có streaming thực sự và khả năng tiếng Việt phù hợp; xác minh partial/final semantics, giới hạn session, định dạng audio, reconnect, chi phí và quyền lưu dữ liệu.
- Thử diarization streaming (ví dụ NeMo Streaming Sortformer) trên audio họp của dự án; đo speaker confusion, overlap và độ trễ. Không suy ra chất lượng từ benchmark không cùng dữ liệu.
- Chọn rõ provider/model hỗ trợ ASR streaming và diarization streaming cùng dữ liệu tiếng Việt; nếu phải dùng hai model thì kiểm tra cách đồng bộ timestamp.
- Quyết định fallback khi stream lỗi: mặc định giữ audio gốc, báo lỗi rõ và chỉ chuyển sang xử lý batch như đường khôi phục; không trình bày bản batch thay ngầm một transcript đã chốt.

**Hoàn thành khi:** có baseline latency/quality, lựa chọn có lý do, ước lượng tài nguyên và quyết định fallback; provider chưa phù hợp thì chưa tuyên bố transcript final realtime.

### Giai đoạn 1 — Hợp đồng audio session và vận chuyển frame

- Mở rộng WebSocket ghi âm hiện tại thành session có trạng thái: connected, started, audio frame, stop/flush, finalized và error.
- Chuẩn hóa frame format, sample rate/channel, sequence, timestamp, session ID, giới hạn buffer, backpressure và hành vi reconnect.
- Tạo adapter từ browser capture sang định dạng provider cần. Ưu tiên PCM frame liên tục (AudioWorklet nếu browser hỗ trợ ổn định); giữ `MediaRecorder` để lưu file gốc.
- Duy trì tương thích client chunk cũ trong thời gian chuyển tiếp hoặc trả lỗi contract rõ ràng; không làm ảnh hưởng upload và route batch.

**Hoàn thành khi:** frame đến đúng thứ tự, reconnect không nhân đôi, stop flush hết buffer và file gốc vẫn upload/phát lại được.

### Giai đoạn 2 — ASR streaming và transcript trực tiếp

- Thêm streaming ASR adapter cạnh adapter batch hiện có; không đổi provider batch mặc định chỉ để đáp ứng realtime.
- Chuyển output provider thành event domain thống nhất gồm segment ID, text, start/end time, `speakerId`, trạng thái `final`, revision và sequence.
- Tích lũy các event vào transcript session; chống trùng lặp bằng sequence/segment identity và giữ nguyên timeline.
- Giữ partial trong bộ đệm server; UI chỉ nhận event `transcript.segment.final` sau khi ASR đã chốt câu. Lỗi provider có trạng thái phục hồi rõ ràng.

**Hoàn thành khi:** các utterance final xuất hiện tuần tự trong lúc họp, không lộ draft/partial, không mất hoặc nhân đôi chữ khi reconnect, và dừng ghi flush đúng câu cuối.

### Giai đoạn 3 — Diarization streaming và ghép nhãn

- Chạy diarization streaming trên cùng audio stream, độc lập với ASR; giữ state/cache speaker theo meeting session.
- Ghép speech activity/turn theo timestamp với ASR segment. Một câu qua ranh giới speaker có thể được tách khi word timestamp đủ tin cậy; nếu không thì gắn nhãn chưa rõ.
- Giữ nhãn Speaker 1, Speaker 2 ổn định theo lần xuất hiện đầu tiên trong session. Không gắn tên thật nếu người tham gia chưa xác nhận danh tính.
- Chỉ cho phép phát utterance final khi speaker turn đã đủ ổn định hoặc hết thời gian chờ tối đa; trường hợp mơ hồ chốt `SPEAKER_UNKNOWN`/“Chưa rõ người nói”.
- Xử lý overlap như trường hợp riêng. MVP có thể lưu nhãn chính và cờ overlap/uncertain; không tuyên bố chép chính xác hai luồng lời nói chồng nhau nếu model ASR không hỗ trợ.
- Không thêm voice enrollment hoặc gán tên tự động trong giai đoạn này.

**Hoàn thành khi:** speaker label final hiện cùng utterance trong lúc ghi, nhất quán qua nhiều frame; đoạn không chắc/overlap được đánh dấu rõ thay vì gán bừa.

### Giai đoạn 4 — UI và finalize cuộc họp

- Bỏ khung “Bản ghi tạm” và mọi lời nhắc rằng transcript sẽ bị thay sau xử lý. Tab ASR hiển thị trực tiếp utterance final và speaker label ngay khi được chốt.
- Hiển thị timestamp/seek tới audio gốc; giả thuyết chưa final không render thành transcript. Cho phép sửa text và speaker label sau đó theo chức năng review hiện có.
- Khi dừng: flush audio/session, chờ event cuối, đánh dấu transcript chính thức hoàn tất, rồi chạy extraction và indexing theo các nhánh hiện tại.
- Không chạy batch ASR/diarization để ghi đè transcript của phiên streaming thành công. Chỉ chạy fallback batch khi phiên stream lỗi hoặc theo thao tác reprocess riêng; nêu khác biệt và revision rõ ràng.

**Hoàn thành khi:** người dùng thấy các câu final có speaker trong tab ASR ngay khi chốt; sau khi dừng chỉ hoàn thiện buffer cuối; summary/RAG dùng chính transcript final đó.

### Giai đoạn 5 — Đánh giá, rollout và vận hành

- Đo latency P50/P95, WER/CER, DER, speaker confusion, tỷ lệ overlap, tỷ lệ sửa tay, tài nguyên và lỗi mất kết nối trên tập họp có đồng ý sử dụng.
- So sánh transcript final realtime với kết quả batch offline trên cùng audio để QA; batch không được ghi đè transcript hiển thị.
- Chạy thử theo feature flag hoặc môi trường nội bộ; theo dõi session lỗi, reconnect, buffer tăng, provider timeout và chi phí.
- Có fallback rõ: nếu streaming không khả dụng, tiếp tục lưu audio gốc và hiện trạng thái “sẽ xử lý sau khi dừng”; không làm mất cuộc họp.
- Chỉ bỏ đường chunk preview 2,5 giây sau khi provider streaming ổn định và có compatibility/rollback được kiểm chứng.

**Hoàn thành khi:** đạt ngưỡng latency/quality đã được nhóm chấp nhận, có quy trình fallback và rollback, các luồng upload/batch không bị suy giảm.

## 7. Hướng contract đề xuất (chưa phải API đã triển khai)

Tái sử dụng endpoint `/api/v1/meetings/{meetingId}/stream` nếu implementation phù hợp; xác nhận khả năng trước khi đổi contract. Hợp đồng logic tối thiểu cho nội dung final:

```text
Client → server: stream.start(sessionId, audioFormat, sourceInfo)
Client → server: audio.frame(sequence, timestamp, binaryFrame)
Server → client: transcript.segment.final(segmentId, revision, text, start, end, speakerId, confidence?)
Server → client: transcript.segment.uncertain(segmentId, reason)   # optional audit/status, not rendered as transcript text
Server → client: pipeline.stage.updated(stage, status, progress?)
Client → server: stream.stop(lastSequence)
Server → client: transcript.finalized(transcriptRevision, lastSequence)
Server → client: realtime.error(code, retryable)
```

Event hiện có `transcript.partial`, `transcript.finalized` và envelope event có thể là nền tảng tương thích. `transcript.partial` không được dùng để render nội dung mà người dùng hiểu là bản ghi chính thức. Event final mới, stage progress, field, semantics retraction, auth WebSocket, idempotency và replay cần được chốt cùng implementation; ví dụ trên không đồng nghĩa contract đã tồn tại.

Không cần migration cho speaker label cơ bản nếu utterance hiện tại đã lưu `speakerLabel`, start/end và source ID. Cần xem xét schema/version riêng nếu lưu nhiều speaker cùng lúc, confidence, overlap span, transcript segment revision hoặc lịch sử chỉnh sửa trực tiếp.

## 8. Phạm vi chưa bao gồm

- Gán tự động Speaker 1 thành tên thật hoặc nhận diện người xuyên các cuộc họp.
- Tách chính xác hai người nói chồng nhau nếu model ASR/diarization không cung cấp đầu ra phù hợp.
- Thay hoặc tối ưu toàn bộ chuỗi FFmpeg batch thành bộ DSP realtime.
- Xóa audio gốc, thay retention policy, hoặc thay cách upload file có sẵn.
- Thay pipeline batch cho file upload/video hoặc xóa cơ chế xử lý lại có chủ đích.

## 9. Rủi ro và quyết định cần xác nhận trước khi code

| Câu hỏi | Đề xuất cho MVP |
| --- | --- |
| Audio gốc có tiếp tục được lưu? | Có; cần nghe lại và xử lý lỗi. Bỏ khung transcript tạm riêng, không bỏ audio gốc. |
| Batch có chạy lại sau khi dừng không? | Không trong phiên stream thành công. Chỉ chạy khi stream lỗi hoặc người dùng yêu cầu reprocess; không âm thầm thay utterance final. |
| Speaker label có phải tên người thật? | Không; dùng Speaker 1/2 cho đến khi có xác nhận. |
| Chất lượng hay độ trễ ưu tiên? | Ưu tiên utterance final đúng; đặt mục tiêu ban đầu P95 ≤ 3 giây sau khi kết thúc lượt nói cho cả text và speaker. Chấp nhận “Chưa rõ người nói” khi thiếu bằng chứng, không hiện draft text. |
| Nguồn âm thanh nào? | Tiếp tục mic và tab/system audio; đo riêng mixed track. Nếu platform cung cấp participant tracks riêng, ưu tiên chúng nhưng không bắt buộc cho MVP. |

## 10. Điều kiện sẵn sàng bắt đầu triển khai

- Đã chọn và chạy thử provider/model ASR streaming với tiếng Việt, gồm semantics utterance final.
- Đã chứng minh diarization streaming và ổn định speaker ID trên dữ liệu họp đại diện; nếu chưa có thì không tuyên bố transcript final có speaker realtime.
- Đã chốt latency/quality tradeoff, chính sách không ghi đè transcript final và fallback khi stream lỗi.
- Đã thống nhất event/session contract, pipeline stage progress, final segment, reconnect và flush.
- Đã rà soát quyền riêng tư, lưu audio gốc, secret/provider configuration và phạm vi dùng audio benchmark.

## 11. Trạng thái xử lý và spinner tại từng bước

Mỗi bước cần có trạng thái domain rõ ràng; frontend không tự suy ra “đang chạy” chỉ từ việc meeting còn mở.

| Trạng thái | Biểu tượng | Ví dụ hiển thị |
| --- | --- | --- |
| `PENDING` | icon tĩnh / đồng hồ, không quay | Chờ xử lý |
| `RUNNING` | vòng tròn quay (`LoaderCircle`, `animate-spin`) | Đang xử lý âm thanh… |
| `COMPLETED` | dấu check tĩnh | Hoàn tất |
| `FAILED` | cảnh báo tĩnh + mô tả/lối thử lại | Xử lý thất bại · Thử lại |
| `SKIPPED` | icon tĩnh hoặc ẩn theo thiết kế | Đã bỏ qua |

Quy tắc trình bày:

- Trên từng tab/bước (Ghi âm, Xử lý âm thanh, ASR, AI tóm tắt, Việc cần làm, Quyết định, Hỏi đáp), vòng quay chỉ xuất hiện khi stage tương ứng thật sự `RUNNING`. `PENDING` không quay; completed/failed không animate. Bản triển khai UI hiện dùng trạng thái capture `RECORDING` cho tab Ghi âm/Audio, trạng thái `processingStatus` do API lưu quanh mỗi lần gọi preview ASR, và pipeline stage cho các bước hậu xử lý; đây là trạng thái vận hành hiện tại, chưa phải contract streaming end-to-end của mục tiêu.
- Trong tab **Xử lý âm thanh**, từng card/stage (decode, giảm vọng, khử nhiễu, normalize, peaks) lấy trạng thái từ pipeline events/API và có spinner riêng ở stage đang chạy. Không để toàn tab chỉ báo chờ nếu đã có stage đang xử lý.
- Tab ASR có các dòng riêng cho ASR và speaker attribution. Nếu chúng chạy song song, cả hai có thể quay đồng thời; transcript final chỉ xuất hiện sau khi ghép xong segment đó.
- Ghi âm trực tiếp có hai trạng thái độc lập: **thu âm** và **nhận dạng**. Đang thu không có nghĩa ASR đang xử lý. Hiện cả hai trạng thái đúng theo session/worker.
- API phát event `pipeline.stage.updated` khi chuyển trạng thái. Khởi tạo trang lấy snapshot hiện hành để spinner không phụ thuộc việc client có bắt event trước đó.
- Dùng một `role="status"`/`aria-live="polite"` cho thay đổi trạng thái có ý nghĩa; không announce từng token. Tôn trọng `prefers-reduced-motion` bằng cách dừng animation nhưng giữ nhãn chữ “Đang xử lý”.

**Điều kiện nghiệm thu:** kiểm tra được pending→running→completed và pending→running→failed ở từng tab; không có spinner mắc kẹt sau terminal state; state vẫn đúng khi refresh/chuyển tab.

## 12. Transcript final realtime có speaker: cách hoạt động

“Final realtime” ở đây nghĩa là mỗi utterance được commit sau một độ trễ ngắn và không bị bản batch thay thế sau khi dừng. Nó không có nghĩa chép chính xác ngay tại âm thanh đầu tiên. Giả thuyết ASR nội bộ có thể thay đổi; UI không đưa giả thuyết đó vào transcript. Chỉ segment đã chốt mới render.

```text
PCM frame + meeting timestamp
       ├── streaming audio preprocessing (AEC/denoise/VAD/resample)
       ├── streaming ASR → hypothesis → committed words/segment + watermark
       └── streaming diarization → speaker turns + stable-speaker watermark
                         ↓
     align word/segment timestamps with stable speaker turn
                         ↓
     commit transcript.segment.final(segment, speakerId)
                         ↓
     persist once → UI transcript → downstream summary/RAG
```

Commit rule cho từng segment:

1. ASR đã đánh dấu các từ thuộc segment là committed, không còn sửa partial.
2. Diarization đã chốt speaker turn phủ segment đó hoặc hết giới hạn chờ đã định. Nếu vẫn mơ hồ, commit `SPEAKER_UNKNOWN`/“Chưa rõ người nói”.
3. API ghi segment idempotently theo `(meetingId, sessionId, segmentId)`, timeline và speaker; phát event final sau khi persist thành công.
4. UI chỉ append segment final. Không dựng lại toàn bộ block text ở mỗi chunk và không thay đoạn final bằng kết quả batch.
5. Khi stop, client/server flush mọi frame; hai model trả end-of-stream; server finalizes segment còn lại rồi phát `transcript.finalized`. Tóm tắt và RAG bắt đầu trên đúng revision này.

ASR streaming và diarization streaming cần là model/provider có state qua frame. Gọi API nhận dạng trên từng file 2,5 giây không đủ để bảo đảm speaker ID nhất quán giữa các đoạn. Nếu chỉ có mixed track mic + system audio, diarization phải suy luận speaker từ giọng; nếu có participant track riêng, dùng channel identity sẽ ổn định hơn. Nhãn Speaker 1/2 là phân cụm giọng trong meeting, không tự suy ra tên người thật.

**Có làm được không?** Có. Đây là kiến trúc triển khai được, nhưng app hiện tại chưa hoàn tất: ASR vẫn nhận từng container, speaker diarization chạy batch sau khi dừng, và một số tab chưa có state spinner đủ chi tiết. Cần chọn/benchmark streaming provider/model trước khi đặt tên tính năng là transcript final realtime.

## 13. Kế hoạch triển khai chi tiết theo thứ tự phụ thuộc

### Bước A — Chuẩn hóa trạng thái từng stage (UI/API)

- Rà soát `pipelineStages` và event hub: xác định stage nào đang có trạng thái queued/running/completed/failed, chỗ nào chỉ có status meeting tổng.
- Bổ sung event trạng thái stage có `stage`, `status`, timestamp, optional progress/error; GET snapshot trả cùng state để refresh khôi phục được.
- Dùng component status chung để vẽ spinner/check/warning trên tab và trong từng audio processing card.
- Sửa status ghi âm thành hai indicator riêng: capture và live recognition; spinner ASR chỉ quay khi server báo ASR session đang hoạt động.
- Thêm trạng thái accessible/reduced-motion; kiểm tra screen reader không bị đọc lại toàn transcript mỗi lần đổi.

**Done:** mọi tab/card phản ánh đúng stage đang chạy, không cần đổi kiến trúc AI; test state transitions và refresh/resume.

### Bước B — Chốt provider/model và dữ liệu đánh giá

- Tạo bộ ghi âm có consent, nhãn transcript theo từ/câu, speaker turns, overlap, source type và thiết bị; tách train/dev/test theo meeting/người.
- Đánh giá ASR streaming tiếng Việt và diarization online trên đúng audio dự án. Ghi WER/CER, DER, speaker confusion, overlap, P50/P95 final latency, RTF và tài nguyên.
- Chọn provider đáp ứng cả streaming semantics, tiếng Việt, timestamp và retention; xác nhận chi phí, vùng xử lý, credential, quotas, giới hạn session.
- Không chọn provider chỉ vì có `partial=true`; cần phân biệt hypothesis với committed/final result.

**Done:** có kết quả benchmark, nhà cung cấp/model được chọn và fallback được phê duyệt kỹ thuật.

### Bước C — Capture và streaming audio-processing path

- Giữ `MediaRecorder`/asset audio gốc cho playback và fallback; thêm AudioWorklet/PCM path chỉ phục vụ inference.
- Chuẩn hóa sample rate/channel/PCM, timestamps, sequence; dùng streaming-compatible AEC/denoise/VAD. Không gọi FFmpeg batch cho mỗi frame.
- Nếu có thể, giữ mic và system/participant channels riêng cho echo handling và speaker attribution; nếu phải mix, ghi rõ quality limitation.
- Thêm bounded queue, backpressure, reconnect/resume cursor, stop flush và giới hạn session/buffer.

**Done:** stream được audio frame liên tục, không mất/nhân đôi frame, original audio phát lại được, processing latency được đo.

### Bước D — Streaming ASR final segments

- Xây adapter có session lifetime, start/frame/stop, cancel/reconnect và provider error mapping; credentials chỉ ở server.
- Tách `hypothesis` nội bộ khỏi `committed segment`; không gửi hypothesis vào transcript UI/store chính thức.
- Chuẩn hóa word timestamps, segment id, confidence nếu có và event final theo meeting/session revision.
- Test tiếng Việt nối từ qua frame boundary, dấu câu, người nói ngắt lời, im lặng, mất mạng, provider timeout và stop ngay giữa câu.

**Done:** utterance final được phát incremental, mốc thời gian ổn định; chưa có speaker cũng phải chờ bước E hoặc commit nhãn unknown.

### Bước E — Streaming diarization và đồng bộ finality

- Chạy online diarization stateful trên cùng stream; ổn định speaker IDs theo thứ tự xuất hiện đầu tiên.
- Duy trì speaker-turn watermark, align turn với ASR word timestamps và chỉ commit khi cả ASR lẫn diarization đều final.
- Timeout có giới hạn: nếu turn vẫn mơ hồ, commit unknown để không chặn cuộc họp vô hạn; hỗ trợ sửa label sau cuộc họp.
- Benchmark speaker confusion/overlap; không bật tên người thật nếu chưa có participant mapping hoặc xác nhận người dùng.

**Done:** các câu final hiển thị đúng speaker trên thử nghiệm đa người; không nhận nhầm speaker qua chunk boundaries; unknown xử lý an toàn.

### Bước F — Transcript store và downstream

- Ghi final segment một lần, idempotent; schema giữ `segmentId`, start/end, text, speaker ID, final status, session/revision.
- Thêm recovery/replay để reconnect lấy các event sau sequence đã nhận; chống duplicate khi event gửi lại.
- `transcript.finalized` là barrier; summary/action/decision và RAG chỉ dùng revision final.
- Tắt batch overwrite trên recording-stream path; upload-only path giữ batch như hiện tại. Fallback batch chỉ chạy sau stream failure hoặc thao tác reprocess rõ ràng.

**Done:** transcript final qua refresh/reconnect vẫn giống nhau; downstream citations trỏ đúng source/time; không mất sửa tay.

### Bước G — E2E rollout và nghiệm thu

- E2E: spinner từng stage, capture tiếp tục khi đổi tab, final text/speaker xuất hiện trước stop, stop flush, refresh/reconnect, fallback khi stream hỏng.
- Audio cases: một người, nhiều người, speaker change, overlap, mic xa/ồn, Việt xen Anh, hai kênh riêng và mixed track.
- Feature flag theo environment/nhóm; log latency, queue depth, reconnect, unknown-speaker rate và provider cost, không log raw audio/transcript nhạy cảm không cần thiết.
- Rollback chỉ tắt streaming session; original audio và batch upload vẫn hoạt động.

**Done:** đạt ngưỡng latency/quality đã thống nhất, không batch overwrite, spinner đúng và fallback đã được thử trước rollout rộng.
