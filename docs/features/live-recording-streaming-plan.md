# Kế hoạch hoàn thiện ghi âm realtime: nói đến đâu, chữ hiện dần đến đó

| Thuộc tính          | Quyết định                                                                           |
| ------------------- | ------------------------------------------------------------------------------------ |
| Cập nhật            | 30/10/2026                                                                           |
| Trạng thái          | Đã triển khai PCM/API streaming v2 và thử nghiệm ngắn; xem báo cáo kết quả bên dưới  |
| Mục tiêu            | Hiện chữ tạm theo từ hoặc nhóm từ nhỏ với độ trễ khoảng 1 giây; chốt nội dung sau    |
| Phương án chính     | API ASR streaming; người dùng đã chọn ưu tiên tốc độ và chấp nhận chi phí dịch vụ    |
| Thay thế yêu cầu cũ | Cho phép hiển thị partial; không chờ ASR final và speaker cùng hoàn tất mới hiện chữ |

Báo cáo hiện trạng: [triển khai PCM streaming ngày 30/10/2026](../report/pcm-streaming-implementation-2026-10-30.md). Các ngưỡng nghiệm thu trong kế hoạch vẫn là mục tiêu, không đồng nghĩa đã đạt trên mọi mạng/phiên dài.

## 1. Trải nghiệm cần đạt

Người dùng nói liên tục và thấy nội dung xuất hiện trong chính danh sách Bản ghi:

```text
Hôm nay
Hôm nay chúng ta
Hôm nay chúng ta bàn về
Hôm nay chúng ta bàn về kế hoạch tuần tới.
```

- Hiện ngay kết quả tạm mà provider trả về. Có thể nhận một từ hoặc vài từ mỗi lần; không cam kết đúng một event cho mỗi từ.
- Phân biệt phần đang nhận dạng bằng kiểu chữ/trạng thái nhẹ. Cả giả thuyết của cụm đang nói có thể được sửa; không giới hạn cứng chỉ sửa ba từ cuối.
- Khi provider chốt cụm/câu, chuyển chính đoạn đó thành final, không append thêm một bản sao.
- Không thêm hiệu ứng gõ chữ giả để che việc đang đợi ASR.
- Speaker tạm là “Đang xác định người nói”. Nhãn người nói cập nhật riêng, không giữ chữ lại để chờ diarization.
- Dấu câu và viết hoa có thể hoàn thiện khi chốt. Không dùng LLM viết lại nội dung trong đường hiển thị nhanh.
- Đổi tab trong workspace vẫn tiếp tục thu. Khi lỗi streaming, tiếp tục giữ bản thu và báo rõ trạng thái.

## 2. Hiện trạng đã kiểm tra

| Vị trí                                                       | Hành vi hiện tại                                                                             | Việc cần thay                                                                  |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `apps/web/src/lib/recording-preview.ts`                      | Recorder phụ gom cửa sổ 8 giây; gửi từng file độc lập; chờ ASR ack trước đoạn tiếp theo      | Capture PCM liên tục, frame ngắn, nhận/gửi đồng thời                           |
| `apps/web/src/components/workspace/live-recording-panel.tsx` | Mix mic/tab; MediaRecorder giữ bản đầy đủ; khi dừng đợi preview drain rồi upload và dispatch | Giữ nhánh lưu audio; bổ sung handshake, stop barrier và timeout rõ             |
| `services/api/src/api/routes/meetings.py`                    | Route stream nhận WebM; vòng receive đợi transcribe; có cả nhánh buffer cũ                   | Tách session streaming v2 khỏi nhánh preview cũ; đọc/gửi/nhận độc lập          |
| `services/api/src/modules/realtime/asr.py`                   | Gọi ASR theo đoạn/file; Gemini qua Interactions và có polling kết quả                        | Adapter API streaming có trạng thái                                            |
| `apps/web/src/components/workspace/meeting-page-client.tsx`  | Poll trạng thái và transcript preview mỗi 1 giây                                             | Transcript nhận trực tiếp bằng WebSocket; polling là phục hồi                  |
| `apps/web/src/components/workspace/transcript-view.tsx`      | Đã có biểu diễn live/final và speaker chưa rõ                                                | Upsert partial/final theo ID; cập nhật phần đang nói                           |
| `services/api/src/infrastructure/events/hub.py`              | History trong RAM 100 event, revision đang cố định 1, queue subscriber giới hạn 100          | Revision thật, snapshot/cursor bền vững, không để client chậm chặn ASR         |
| `services/worker/src/pipelines/runner.py`                    | Có nhánh tái sử dụng ASR_PREVIEW cho REALTIME_STREAMING khi có text                          | Chỉ reuse khi stream đã finalize và xác minh đầy đủ; sửa phần thiếu khi có lỗi |

Cấu hình `.env` tại lúc khảo sát chọn API Gemini cho ASR. Đây là cấu hình file, chưa xác nhận cấu hình hiệu lực của container đang chạy. Không đưa API key vào tài liệu.

Báo cáo E2E cũ ghi thời gian xuất hiện kết quả đầu khoảng 11,86 giây từ lúc bắt đầu ghi, gồm khoảng 8 giây gom audio. Đây là số liệu lịch sử, không phải phép đo lại trong lần lập kế hoạch này. Xem [báo cáo hiển thị transcript](../report/realtime-transcript-display-2026-10-30.md).

## 3. Kiến trúc và lựa chọn API

```text
Micro + audio tab
        |
  AudioContext / mix
        |------------------> MediaRecorder --> lưu audio gốc / phát lại
        |
  AudioWorklet --> resample có trạng thái --> PCM mono 16 kHz
        |
  frame 100 ms + sequence + mốc sample
        |
  WebSocket browser <--> API session <--> API ASR streaming
                             |
                 partial / final / speaker update
                             |
                  UI cập nhật trực tiếp
                             |
             final store --> diarization --> summary / RAG
```

**Ưu tiên thử Gemini Live Transcription** để tận dụng hệ sinh thái đang dùng. Tài liệu chính thức hiện có model `gemini-3.5-transcribe-live`, tiếng Việt `vi-VN`, input PCM và hai loại kết quả interim/final. Phải thử quyền truy cập, quota, model ID thực tế và semantics trên tài khoản dự án; không suy ra model file `gemini-3.5-transcribe` có thể stream chỉ bằng đổi tham số. [Google: Live Transcription](https://ai.google.dev/gemini-api/docs/live-api/live-transcribe)

Nếu thử nghiệm không đạt, đánh giá Speechmatics Realtime trên cùng tập tiếng Việt và cùng cách đo. Speechmatics có kết quả partial/final và hỗ trợ tiếng Việt; số liệu độ trễ của nhà cung cấp chỉ là tham khảo. [Realtime quickstart](https://docs.speechmatics.com/speech-to-text/realtime/quickstart), [ngôn ngữ hỗ trợ](https://docs.speechmatics.com/speech-to-text/languages)

Đây là thứ tự thử nghiệm, chưa phải kết luận provider nào nhanh/chính xác hơn. Không tích hợp đồng thời hai provider hoàn chỉnh trước khi có kết quả thử phương án đầu.

### Nguyên tắc triển khai

- Server giữ credential và kết nối provider. Browser kết nối API của dự án.
- Thêm cấu hình realtime riêng: provider, model, language, frame duration, timeout, queue limit và feature flag. Tên biến cuối cùng phải theo quy ước của `packages/ai-runtime`.
- Vẫn tôn trọng `AI_MODE`: `api_key` dùng realtime API được cấu hình; `local` không được âm thầm gọi cloud; `auto` chỉ fallback theo khả năng được công bố. Fallback local hiện có không mặc nhiên đạt mục tiêu 1 giây.
- API công bố capability realtime để UI biết có streaming thực sự, có partial và có giới hạn nào; không quảng bá chunk preview là chế độ 1 giây.
- Dùng chung schema transcript, timeline, provider abstraction và các phép DSP tương thích streaming với luồng upload. Các filter cần toàn file không được nằm trên đường hiện chữ.
- Browser hiện đã có echo cancellation/noise suppression trên mic; không xếp thêm bộ lọc nặng nếu chưa đo chất lượng và độ trễ.
- Không dùng nhận dạng lại toàn bộ buffer đang lớn dần cho mỗi lần cập nhật.

## 4. Contract audio và transcript

### Session và audio

Protocol v2 có các thông điệp chính: `session.start`, `session.ready`, `audio.frame`, `audio.ack`, `session.resume`, `session.stop`, `session.finalized`, `session.error`. Có thể dùng route v2 riêng để client cũ không bị hiểu sai dữ liệu.

- `session.start`: meeting ID, session ID, pipeline revision, protocol version, encoding, sample rate, channels.
- API chỉ trả `session.ready` sau khi provider sẵn sàng. UI phân biệt “Đang kết nối” và “Đang ghi”; nếu cho thu trong lúc kết nối phải có buffer giới hạn và tính phần chờ đó vào số liệu cold start.
- `audio.frame`: sequence, `startSample`, `sampleCount`, payload PCM16 little-endian. Header và binary thuộc một frame có framing rõ ràng, không dùng một biến pending mơ hồ giữa nhiều session.
- Khởi điểm 100 ms/frame, tương ứng 1.600 sample và 3.200 byte PCM mono 16 kHz. Điều chỉnh sau phép đo.
- Timeline suy từ số sample sau resample; không suy từ thời điểm mạng nhận gói. Resample có state và anti-aliasing; xử lý đúng nguồn 44,1/48 kHz.
- Nhánh PCM và file gốc dùng chung mốc capture; đo và lưu offset để seek/diarization cuối không lệch.
- `audio.ack` xác nhận mức nhận/tiếp nhận frame theo contract, không có nghĩa text đã final. Có watermark riêng cho audio đã được ASR xử lý và phạm vi transcript đã chốt.
- Không đợi một đoạn được ASR chép xong mới gửi frame tiếp theo. Server có send/receive task riêng và một đường serialize ghi WebSocket.
- Không bỏ các đoạn im lặng làm mất timeline. Nếu dùng VAD để giảm tải phải giữ duration và prefix/hangover, đo lỗi mất âm đầu/cuối.

### Transcript events

| Event                        | Ý nghĩa                                                                           |
| ---------------------------- | --------------------------------------------------------------------------------- |
| `transcript.partial`         | Upsert giả thuyết của một đoạn đang nói; thay thế giả thuyết cũ của chính đoạn đó |
| `transcript.segment.final`   | Chốt text và lưu một lần; bỏ partial tương ứng                                    |
| `transcript.speaker.updated` | Đổi speaker attribution theo source ID; không thay text đã chốt                   |
| `transcript.finalized`       | Barrier toàn phiên: đã xử lý phần cuối và lưu các final cần thiết                 |

Envelope có `eventId`, cursor tăng dần, `meetingId`, `sessionId`, pipeline revision, `segmentId`, segment revision, loại event và payload. Dùng tên trường thống nhất với contracts hiện hành khi triển khai.

- Chuẩn hóa adapter rõ output provider là delta hay snapshot; không nối partial mù quáng.
- Server cấp segment ID ổn định khi provider thiếu ID. Final kế thừa ID của đoạn đang nói; tách/gộp cần mapping rõ, không match chỉ bằng text.
- Text final và speaker final là hai trạng thái riêng. Không dùng một `isFinal` cho cả hai.
- Timestamp của provider được map về timeline cuộc họp. Nếu chỉ có timestamp mức câu thì lưu đúng mức câu; không bịa word timestamp hoặc độ chính xác từng từ.
- Chỉ partial mới được cập nhật tự động. Chỉnh sửa text final về sau phải qua review/revision rõ ràng và bảo toàn ID, citations, sửa tay.
- Partial nằm trong bộ nhớ và snapshot định kỳ khoảng 1–2 giây khi cần; final lưu transaction/upsert idempotent. Không ghi lại toàn transcript vào DB cho từng từ.
- Final commit và cursor/event phục hồi phải nhất quán; nếu phát event thất bại thì snapshot/replay vẫn trả lại được final đã lưu.

## 5. UI, độ bền và kết thúc phiên

### Hiện chữ trực tiếp

- Dùng một bộ state theo session ở cấp workspace/page để chuyển tab không đóng capture hoặc subscription.
- Reducer áp dụng event theo segment ID + revision; bỏ event cũ, sai phiên hoặc sai pipeline revision. Polling snapshot không được ghi đè partial mới bằng dữ liệu cũ.
- Chỉ render lại đoạn thay đổi. Auto-scroll khi người dùng đang ở cuối; người dùng đọc lại thì không kéo họ xuống.
- Hiển thị partial tối đa theo nhịp render khoảng 50–100 ms, không trì hoãn để tạo hiệu ứng từng từ.
- Một WebSocket session có thể vừa gửi audio vừa nhận transcript; không mở thêm kết nối nhận trùng khiến event áp dụng hai lần.

### Mất mạng, tải chậm và khôi phục

- Bounded buffer ban đầu 5 giây cho audio chưa gửi; theo dõi `bufferedAmount`, tuổi frame và queue depth. Có thể gộp/bỏ partial lỗi thời trong hàng chờ, không bỏ final.
- Khi vượt ngưỡng, báo streaming gián đoạn và đánh dấu khoảng audio cần phục hồi; tiếp tục giữ file gốc. Không tích lũy hàng đợi vô hạn để rồi gọi đó là realtime.
- Browser reconnect gửi session ID, cursor và frame watermark. Server đối chiếu snapshot để biết frame nào cần gửi lại; frame được nhận nhưng chưa xử lý không được xem là đã chép xong.
- Provider resume chỉ dùng nếu thực sự hỗ trợ. Khi phải mở stream mới, replay ngữ cảnh ngắn và map offset; chống nhân đôi bằng phạm vi sample, session epoch và segment identity.
- Mỗi session có một owner và fencing token để socket cũ không tiếp tục commit sau reconnect. Khởi đầu một API worker cho pilot; trước rollout nhiều worker cần shared session routing/pubsub và transcript store bền vững.
- API restart phục hồi final từ DB, còn khoảng chưa xử lý cần replay hoặc batch repair. History RAM 100 event hiện tại không đủ làm nguồn phục hồi.
- Refresh trang không thể giữ nguyên microphone đang thu của trang cũ. UI phục hồi transcript đã lưu, báo đoạn bị gián đoạn và yêu cầu bắt đầu lượt thu mới trong cùng cuộc họp.
- Nhánh audio gốc hiện chỉ giữ trong RAM browser. Bổ sung checkpoint cục bộ/IndexedDB theo sequence; kiểm tra khả năng khôi phục container WebM thực tế. Không hứa cứu audio chưa checkpoint hoặc khi người dùng xóa dữ liệu trình duyệt; không nối file WebM độc lập bằng phép nối byte.

### Stop và downstream

1. Dừng lấy audio mới, flush frame cuối và ghi nhận `lastSequence`/`lastSample`.
2. Gửi `session.stop`; provider drain phần cuối trong timeout có giới hạn, khởi điểm 5 giây để đo.
3. Lưu final, watermark, trạng thái session và khoảng thiếu. Chỉ phát `transcript.finalized` sau durable commit; hết timeout thì trả trạng thái incomplete, không giả thành công.
4. File gốc có thể hoàn tất lưu/upload song song sau khi đóng capture; không cần chờ provider drain mới bắt đầu upload.
5. Worker chỉ tái sử dụng transcript khi session finalized đúng revision và không còn khoảng thiếu chưa xử lý. Có text preview không đủ chứng minh phiên hoàn chỉnh.
6. Nếu thiếu, ưu tiên ASR sửa khoảng lỗi với ngữ cảnh, loại trùng ở biên và ghi provenance. Nếu phải chạy lại cả file, tạo revision phục hồi rõ ràng, không âm thầm ghi đè final và sửa tay.
7. Diarization trên audio đầy đủ cập nhật speaker theo source ID. Summary/RAG chạy từ snapshot transcript đã chốt phù hợp với workflow hiện tại; partial không làm bằng chứng trích dẫn.

Dừng thu, chốt transcript, upload audio và hoàn tất summary là các mốc khác nhau. Không cam kết toàn bộ cuộc họp xử lý xong trong 1 giây.

## 6. Chỉ số nghiệm thu

Các ngưỡng dưới đây là mục tiêu đề xuất để kiểm thử, chưa phải số liệu ứng dụng đã đạt.

| Chỉ số                                                                        | Mục tiêu                                                                                                      |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Độ trễ chữ tạm từ cuối từ được nói đến lần đầu render đúng nội dung tương ứng | P50 ≤ 800 ms; P95 ≤ 1.000 ms trên điều kiện pilot được công bố                                                |
| Render sau khi browser nhận event                                             | P95 ≤ 100 ms                                                                                                  |
| Chốt text sau ranh giới kết thúc cụm được gán nhãn trong audio tham chiếu     | P95 ≤ 2 giây, không chờ speaker                                                                               |
| Chốt phiên sau stop, khi mạng/provider bình thường                            | P95 ≤ 3 giây cho transcript; timeout 5 giây chuyển incomplete                                                 |
| Chất lượng text final                                                         | CER không tăng quá 3 điểm phần trăm so với batch cùng audio; báo thêm WER với cùng quy tắc tách từ tiếng Việt |
| Tính đầy đủ                                                                   | Không thiếu/trùng do transport, replay hoặc stop trên các ca nghiệm thu; lỗi ASR được đo riêng                |
| Độ ổn định final                                                              | Không tự sửa text đã final bởi partial/reconnect/diarization                                                  |
| Phiên dài                                                                     | Pilot 60 phút không có queue, history hoặc memory tăng vô hạn; thử rotation khi chạm giới hạn provider        |

Ngân sách thiết kế cho 1 giây: gom frame 100 ms, DSP 50 ms, vận chuyển hai chiều 150 ms, ASR 550 ms, render 50 ms, dự phòng 100 ms. Đây là cách phân bổ mục tiêu, không phải cộng các percentile đã đo hay lời hứa về mạng ngoài kiểm soát.

### Cách đo để tránh số liệu gây hiểu nhầm

- Phát audio mẫu theo nhịp thời gian thực, có mốc từ/cụm tham chiếu và thời gian bắt đầu capture tương ứng; dùng clock monotonic phía browser cho mốc render.
- Đo text partial xuất hiện thật trong DOM; không đo từ lúc bấm nút tới event đầu tiên để thay cho độ trễ từng từ.
- Tách time-to-first-text, cold connection/model setup, partial latency trong phiên, final latency và stop latency.
- Tính cả trường hợp không có partial cho một từ; báo tỷ lệ coverage/failure để không làm đẹp P95 bằng cách bỏ từ bị mất. Báo thêm thời gian đến lần hiển thị đúng ổn định và tỷ lệ sửa partial.
- Ghi điều kiện mạng, vị trí server, browser, model, phiên bản adapter, thời lượng và số session đồng thời. Số liệu mock không chứng minh tốc độ provider thật.
- Trường hợp không đạt P95 1 giây: chỉ ra capture/mạng/provider/UI nào vượt ngân sách; thử điều chỉnh hoặc provider dự phòng trước khi công bố đã đạt.
- Đo chi phí/giờ audio thực tế gồm reconnect/replay và phục hồi; không suy chi phí realtime từ giá batch.

## 7. Thứ tự triển khai và điều kiện hoàn thành

| Bước                             | Nội dung                                                                                                                                                                     | Hoàn thành khi                                                                                         |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| P0 — Thử API và đo baseline      | Thử Gemini Live bằng audio Việt phát realtime; kiểm tra partial/final, quyền dùng, giới hạn phiên, timestamp, giá và quota; Speechmatics là ứng viên tiếp theo nếu không đạt | Có log mẫu, bảng latency/CER/chi phí, model và quyết định provider có căn cứ                           |
| P1 — Contract và session backend | Schema v2, cấu hình realtime, adapter streaming, state machine, task send/receive riêng, frame/segment watermark, DB snapshot và final idempotent                            | Test protocol xác nhận revision, thứ tự, partial replacement và stop barrier; chưa ảnh hưởng client cũ |
| P2 — Capture và UI đầu cuối      | AudioWorklet/resampler, frame 100 ms, WebSocket state, reducer partial/final, UI trực tiếp và checkpoint audio gốc                                                           | Nói thật thấy chữ trước stop; không đợi polling; mic/tab audio và chuyển tab đều hoạt động             |
| P3 — Hoàn thiện worker           | Reuse chỉ khi coverage/finality hợp lệ; repair thiếu; speaker update theo ID; summary/RAG dùng final                                                                         | Không gọi lại full ASR trên phiên thành công; đoạn lỗi được phát hiện và phục hồi; citation không lệch |
| P4 — Khôi phục và phiên dài      | Reconnect/rotation, duplicate owner, restart, bounded queues, cleanup, audio checkpoint và giới hạn đồng thời                                                                | Các thử nghiệm lỗi có trạng thái rõ, không nhân đôi/mất do hệ thống; 60 phút ổn định                   |
| P5 — Benchmark và rollout        | E2E provider thật, so sánh batch, feature flag, dashboard latency/cost, cấu hình rollback                                                                                    | Đạt ngưỡng trên bộ audio và điều kiện pilot; công bố giới hạn còn lại                                  |

Phụ thuộc: P0 → P1 → P2 → P3 → P4 → P5. Mỗi bước là một thay đổi có thể review; P0 quyết định provider trước khi đầu tư adapter hoàn chỉnh. Bản dùng thử thấy chữ sớm nằm ở P2; P3–P5 cần để gọi là hoàn thiện.

### Phạm vi file dự kiến

- Capture/transport: `apps/web/src/lib/recording-preview.ts`, `websocket-client.ts`, worklet mới trong `apps/web/public/`, `live-recording-panel.tsx`.
- State/UI: `meeting-page-client.tsx`, `meeting-workspace.tsx`, `transcript-view.tsx`, `apps/web/src/features/meetings/`, `apps/web/src/lib/api-client.ts`.
- Contracts/config: `packages/contracts/`, `packages/ai-runtime/`, `services/api/src/core/config.py`, `.env.example`; giữ giá trị cấu hình minh họa không chứa secret.
- Backend: `services/api/src/modules/realtime/`, route meetings, meeting service/ports, hai repository in-memory/Postgres, event hub và migration session/transcript mới.
- Worker: `services/worker/src/pipelines/runner.py`, store và pipeline tasks liên quan.
- Tài liệu: audio-processing-flow, API contract, environment reference, E2E/report mới. Cập nhật những mô tả cũ về ẩn partial và reuse preview.

## 8. Kiểm thử, rollout và phạm vi sau này

### Kiểm thử cần có

- Audio: mic đơn, mic + tab, nguồn 44,1/48 kHz, im lặng, câu ngắn, nói liên tục, tiếng Việt xen thuật ngữ Anh, đổi người nói, chồng lời và tiếng ồn.
- Protocol: frame trùng/mất/sai thứ tự, delta vs snapshot, stale revision, partial sau final, final lặp, reconnect trước/sau ack, stop khi còn frame, delete meeting khi đang stream.
- Độ bền: provider timeout/quota/ngắt session, buffer đầy, subscriber chậm, API restart, socket owner cũ, browser refresh và phục hồi audio đã checkpoint.
- UI E2E: chữ xuất hiện trong DOM trước stop, partial chuyển final không trùng, không bị polling ghi đè, đổi tab vẫn thu, không auto-scroll cưỡng bức, lỗi không làm mất final đã lưu.
- Worker: stream đầy đủ không gọi full ASR; stream thiếu không reuse mù; sửa speaker không đổi text/ID; summary chỉ dùng snapshot final.
- Regression: luồng upload vẫn hoạt động với cấu hình batch; local không gọi API do bật nhầm realtime; cả repository in-memory và Postgres áp dụng cùng semantics.
- Chạy typecheck/lint/contracts, focused API/worker tests và E2E hiện có phù hợp từng thay đổi. Chỉ benchmark API thật mới được dùng nghiệm thu độ trễ.

### Rollout

- Bật theo feature flag, trước tiên một session thật trên một API worker với môi trường mạng được ghi nhận; thử concurrency có giới hạn sau đó.
- Ghi metrics latency, frame age, coverage, reconnect, partial revisions, stop timeout, memory và chi phí. Không cần ghi raw audio/text vào log vận hành.
- Rollback về ghi âm và xử lý sau dừng hoặc đường chunk cũ với thông báo đúng khả năng; bảo toàn final, file gốc và revision đã lưu.
- Chỉ bỏ đường preview cũ sau khi protocol v2 qua nghiệm thu và có đường khôi phục đã thử.

### Chưa nằm trên đường bắt buộc đạt 1 giây

Diarization streaming, định danh người thật, transcription hoàn toàn local đạt cùng SLA và tóm tắt liên tục là các giai đoạn sau. Với bản đầu, người dùng thấy chữ ngay; phân người nói và biên bản hoàn thiện sau. Không đưa những bước này vào điều kiện phải đợi trước khi hiện chữ.

## 9. Nguồn và lưu ý kỹ thuật

- [Google Live Transcription](https://ai.google.dev/gemini-api/docs/live-api/live-transcribe): tham chiếu adapter API; xác minh lại SDK/model và giới hạn khi làm P0.
- [Speechmatics realtime](https://docs.speechmatics.com/speech-to-text/realtime/quickstart) và [languages](https://docs.speechmatics.com/speech-to-text/languages): ứng viên benchmark dự phòng.
- [MDN AudioWorklet](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet): xử lý audio trên luồng Web Audio riêng; yêu cầu secure context. Pilot dùng HTTPS hoặc localhost và kiểm tra browser mục tiêu.

Quyết định đã chốt: ưu tiên API, cho hiện partial và nhắm độ trễ khoảng 1 giây. Quyết định cần bằng chứng ở P0: model/provider thực tế, SLA đo được, giới hạn session/concurrency và ngân sách vận hành theo giờ audio. Không cần quyết định local/cloud thêm lần nữa để bắt đầu P0.
