# Các tính năng chính

Tài liệu kỹ thuật cho sáu tính năng cốt lõi. Mỗi mục nêu trạng thái, luồng hiện tại, phần đã kiểm tra và giới hạn còn lại. Để hiểu sản phẩm bằng ngôn ngữ thông thường, đọc [trang giới thiệu](../README.md).

**Chọn tính năng:** [tạo cuộc họp và upload](#upload) · [ghi âm và transcript](#ghi-am) · [phân biệt người nói](#nguoi-noi) · [tóm tắt có bằng chứng](#bang-chung) · [hỏi đáp](#hoi-dap) · [xem lại và xuất biên bản](#xem-lai).

<a id="upload"></a>

## Meeting lifecycle và upload

| Trạng thái | Partial                                    |
| ---------- | ------------------------------------------ |
| Dành cho   | Product, Operations, Backend               |
| Bằng chứng | API/worker tests và Docker Compose adapter |

### Tóm tắt cho người dùng

Người dùng tạo một cuộc họp, tải file hoặc bắt đầu ghi âm. Hệ thống kiểm tra file, lưu lại và chuyển cho các bước xử lý tiếp theo. Nếu chạy native với cấu hình memory, dữ liệu chỉ phục vụ local/test; muốn có dữ liệu bền hơn cần chạy stack Compose.

### 1. Mục tiêu

Tạo meeting, tiếp nhận audio upload hoặc recording, kiểm tra asset, chạy pipeline và expose trạng thái cho workspace.

### 2. Kỹ thuật và công nghệ

- Frontend: Next.js/TypeScript với form tạo meeting và workspace.
- API: FastAPI, Pydantic schema, meeting lifecycle service và upload session.
- Storage: in-memory adapter cho local vertical slice; PostgreSQL và S3/LocalStack adapter trong Compose.
- Worker: validator/normalizer media, FFmpeg và pipeline task bất đồng bộ.
- Validation: kiểm tra content type, magic bytes, kích thước và metadata trước khi enqueue xử lý.

### 3. Luồng hiện tại

1. Client tạo meeting qua REST.
2. Luồng web hiện upload trực tiếp qua `POST /assets`; API cũng cung cấp `upload-session`/`upload-complete` cho signed upload nhưng form hiện tại chưa dùng nhánh đó.
3. API lưu asset metadata và kiểm tra lifecycle state.
4. Client gọi `POST /pipeline`; Celery worker normalize media, tạo waveform peaks và chạy các stage tiếp theo.
5. API/worker phát progress event và trả transcript, summary hoặc export asset.

### 4. Trạng thái

**Mức hiện tại: Partial.** Meeting lifecycle, upload validation, local vertical slice, PostgreSQL/S3 adapter và worker media pipeline đã có. Durable idempotency, outbox và tenant authorization trên mọi meeting route chưa hoàn thiện.

### 5. Liên kết implementation

- API: `services/api/src/modules/meetings/`, `services/api/src/api/routes/meetings.py`
- Media worker: `services/worker/src/pipelines/media_ingestion/`
- Audio preprocessing: `services/worker/src/pipelines/audio_preprocessing/`
- Hợp đồng API: [`../04-api/api-contract.md`](../04-api/api-contract.md)
- Data model: [`../05-data/data-model.md`](../05-data/data-model.md)

### 6. Giới hạn và hướng phát triển

Production cần hoàn thiện authorization theo organization/member, transaction boundary giữa asset và job, durable event/outbox, retry policy và acceptance test upload lớn.

<a id="ghi-am"></a>

## Thu âm cuộc họp và xử lý transcript theo pipeline

| Trạng thái | Implemented locally / PCM streaming v2 khi khả dụng; WebM preview dự phòng; diarization sau khi dừng                          |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Dành cho   | Product, Frontend, Backend, AI/audio                                                                                          |
| Bằng chứng | UI MediaRecorder/AudioWorklet, API Gemini Live, worker batch và pilot latency ngắn; chưa có benchmark chất lượng/soak thực tế |

### Tóm tắt cho người dùng

Người dùng mở tab **Ghi âm**, chọn nguồn âm thanh và bấm một nút để bắt đầu. Khi API streaming khả dụng, chữ tạm và chữ chốt xuất hiện từ PCM gửi liên tục; nếu không, UI dùng preview WebM theo đoạn. Sau khi dừng, file gốc được phát lại ngay từ browser và upload thành `ORIGINAL_MEDIA`. Worker chạy media/audio rồi dùng lại transcript v2 hoàn chỉnh hoặc nhận dạng lại từ file, gắn nhãn speaker cuối; sau đó extraction và RAG chạy song song.

### 1. Mục tiêu

Thu đồng thời microphone/system audio trong browser và lưu một file ghi âm hoàn chỉnh để xử lý theo từng stage.

### 2. Kỹ thuật và công nghệ hiện tại

- Browser: `MediaRecorder` tạo WebM chunk khoảng 1,5 giây để giữ bản thu; AudioWorklet resample thành PCM16 mono 16 kHz và gửi frame 100 ms khi streaming khả dụng. Web Audio API trộn các nguồn audio.
- Transport: WebSocket PCM v2 hoặc WebM preview theo đoạn khoảng 8 giây, cùng API recording lifecycle và upload file WebM sau khi dừng.
- API: nhận trạng thái ghi âm, lưu asset và dispatch pipeline.
- ASR: Gemini Live cho PCM v2 khi có cấu hình phù hợp; worker batch dùng provider theo `AI_MODE` (Gemini API, Faster-Whisper local hoặc adapter khác).
- Batch text processing: normalize/filter transcript trong worker trước khi đưa vào pipeline verified. Realtime route hiện chưa chạy đầy đủ filter chain này.

### 3. Luồng hiện tại

1. Tab `Ghi âm` xin quyền microphone và system/tab audio.
2. `MediaRecorder` chính lưu các chunk; khi capability realtime khả dụng, AudioWorklet gửi PCM 100 ms qua WebSocket v2. Nếu không, recorder phụ gửi các cửa sổ WebM khoảng 8 giây qua WebSocket legacy.
3. UI giữ component ghi âm chạy khi đổi tab; preview xem được trong tab ASR. Khi dừng, client ghép file WebM, phát bằng player audio gốc và upload lên API.
4. Sau khi upload file gốc và drain luồng ghi âm, API dispatch `process_media → process_speech`. Worker chỉ dùng lại transcript PCM v2 đã finalize, đủ coverage và toàn bộ segment final; các trường hợp khác chạy ASR batch từ file.
5. Khi transcript/speaker alignment xong, `extract_meeting` và `index_rag` chạy độc lập bằng Celery chord.
6. API lưu transcript chính thức sau `process_speech`, trước khi hai nhánh summary/RAG hoàn tất. Partial trong lúc ghi là giả thuyết có thể thay đổi; speaker được chốt sau khi dừng. Batch có thể thay thế preview legacy hoặc phiên v2 thiếu coverage. Player mỗi nguồn audio độc lập; phát một nguồn sẽ tự dừng nguồn đang phát khác. Player đang phát tiếp tục chạy khi chuyển tab.

### 4. Trạng thái

**Implemented locally:** capture, Gemini Live PCM v2, preview WebM dự phòng, preview ASR batch, upload và pipeline đã được nối. Pilot ngắn đã đo chữ đầu hiện trong DOM sau 0,817 giây ở một lượt thử; đây chưa phải nghiệm thu SLA trên nhiều cuộc họp/mạng. Xem [báo cáo PCM streaming](../report/pcm-streaming-implementation-2026-10-30.md).

### 5. Liên kết implementation

- Frontend: `apps/web/src/components/workspace/live-recording-panel.tsx`
- API realtime: `services/api/src/modules/realtime/`
- Worker ASR: `services/worker/src/pipelines/speech_to_text/`
- Audio filters: `services/worker/src/pipelines/audio_preprocessing/`
- Kiến trúc: [`../02-architecture/system-architecture.md`](../02-architecture/system-architecture.md)

### 6. Target chưa hoàn thiện

Soniox streaming, AEC runtime, nối ngữ cảnh giữa các đoạn WebM preview dự phòng, benchmark chất lượng/latency đa điều kiện và soak thực tế vẫn là target/planned.

<a id="nguoi-noi"></a>

## Speaker diarization

| Trạng thái | Partial / Prototype                                                               |
| ---------- | --------------------------------------------------------------------------------- |
| Dành cho   | Product, AI/audio, Backend                                                        |
| Bằng chứng | Provider/alignment tests và E2E gộp nhãn với Nemotron thật; chưa có DER benchmark |

### Tóm tắt cho người dùng

Tính năng chia các lượt nói thành nhãn giọng trong cùng cuộc họp. Đã có phân biệt nhiều giọng bằng Gemini/Pyannote/Nemotron, tự gộp nhãn ngắn trong điều kiện phù hợp và gộp tay khi cần. Nhãn không xác nhận tên thật hay danh tính qua nhiều cuộc họp.

### 1. Mục tiêu

Tách các voice span, gán speaker ổn định cho utterance và hỗ trợ con người đổi tên speaker khi có đủ bằng chứng.

### 2. Kỹ thuật và công nghệ hiện tại

- Provider theo profile API/local/auto; mặc định auto ưu tiên API, fallback local khi HTTP 429/402. Energy chỉ là provider một nhãn, không phân biệt nhiều giọng.
- Alignment ghép utterance với speaker turn theo overlap và tách tại ranh giới speaker khi có word timestamps.
- `SPEAKER_AUTO_MERGE` đối chiếu nhãn ngắn bằng Nemotron độc lập trong auto khi cấu hình local fallback phù hợp; mapping gộp tay theo revision ưu tiên hơn tự động. Realtime ASR dùng nhãn tạm, chưa tương đương diarization batch.
- Port provider được tách khỏi pipeline để có thể thay bằng model khác.

### 3. Trạng thái

**Partial:** đã có provider nhiều giọng, alignment, retry và chỉnh nhãn. Tự động gộp tập trung nhãn 0,5–3 giây với giọng tham chiếu đủ dài; chưa bảo đảm sửa mọi lỗi. Sequential VRAM management, voice enrollment/tên thật và benchmark DER còn thiếu. Xem [báo cáo 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md) cho điều kiện và bằng chứng E2E.

### 4. Liên kết implementation

- Provider: `services/worker/src/providers/diarization/`
- Pipeline/alignment: `services/worker/src/pipelines/speaker_diarization/`
- Domain speaker: `services/api/src/modules/speakers/`
- Domain model: [`../03-domain/domain-model.md`](../03-domain/domain-model.md)

### 5. Đánh giá cần bổ sung

Đo DER theo dataset có overlap, tỷ lệ utterance được gán speaker, độ ổn định ID sau khi merge turn và thời gian xử lý theo thời lượng audio. Không ghi các ngưỡng PRD như kết quả đạt được nếu chưa có benchmark.

<a id="bang-chung"></a>

## Evidence-grounded summary

| Trạng thái | Partial                                                       |
| ---------- | ------------------------------------------------------------- |
| Dành cho   | Product, Reviewer, Backend, AI                                |
| Bằng chứng | Evidence validation tests, contract schema và worker verifier |

### Tóm tắt cho người dùng

Đường API vertical slice kiểm tra nguồn và thời điểm cho decision/action candidate do extraction tạo. Đường worker có verifier riêng nhưng còn một lỗ hổng với item chứa lẫn source hợp lệ và source không tồn tại. Action do người dùng thêm thủ công hiện không bắt buộc có source. AI được xem là công cụ đề xuất, không phải người phê duyệt cuối cùng.

### 1. Mục tiêu

Sinh summary, decision và action item có thể truy ngược về utterance gốc; loại các claim thiếu source hoặc quote không đủ mạnh trước khi publish.

### 2. Kỹ thuật và công nghệ hiện tại

- Source alias cục bộ theo meeting: `s1`, `s2`, ...
- Pydantic schema kiểm tra hình dạng output.
- API `validate_summary_with()` kiểm tra mọi source ID, quote similarity và hydrate timestamp từ utterance trong request.
- Worker có `GroundingVerifier` cho pipeline processing.
- Extractor provider được đặt sau port; heuristic/Gemini-compatible path có thể chạy local, nhưng chưa có benchmark model production.

### 3. Luồng hiện tại

1. Transcript đã normalize được gán source alias.
2. Extractor tạo candidate summary/decision/action.
3. API validator từ chối mọi source ID không tồn tại và quote yếu. Worker verifier hiện từ chối item chỉ có source không tồn tại, nhưng vẫn chấp nhận item có cả source hợp lệ lẫn source không tồn tại nếu quote khớp source hợp lệ.
4. Timestamp được lấy lại từ utterance trong request API hoặc segment đã align trong worker, không tin timestamp do model tạo.
5. Candidate được verifier chấp nhận đi vào output; item bị từ chối nằm trong `rejectedItems`. Route tạo action thủ công đi ngoài luồng này và lưu `sourceIds: []`.

### 4. Trạng thái

**Mức hiện tại: Partial.** Evidence validation, timestamp hydration và contract schema đã có. Cần đồng bộ worker verifier với API validator và xác định contract evidence cho action thủ công. Audit durable, model pinning, quality dataset và benchmark hallucination/coverage vẫn cần hoàn thiện.

### 5. Liên kết implementation

- API validator: `services/api/src/modules/intelligence/evidence.py`
- API service: `services/api/src/services/evidence_validation.py`
- Worker intelligence: `services/worker/src/pipelines/intelligence/`
- Contract: `packages/contracts/json/meeting-output.schema.json`
- API contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)

### 6. Nguyên tắc đánh giá

Báo cáo riêng source coverage, invalid source rate, invalid quote rate và timestamp hydration error. Không gộp các chỉ số này thành một claim “không hallucination” nếu chưa có tập đánh giá độc lập.

<a id="hoi-dap"></a>

## NoteChat và RAG

| Trạng thái | Partial / Prototype                                                           |
| ---------- | ----------------------------------------------------------------------------- |
| Dành cho   | Product, Người dùng nghiệp vụ, Backend, AI                                    |
| Bằng chứng | RAG indexing/retrieval code và API citation path; chưa có retrieval benchmark |

### Tóm tắt cho người dùng

Người dùng có thể hỏi về một cuộc họp và nhận câu trả lời kèm đoạn ghi âm/bản ghi liên quan. Câu trả lời chỉ nên được dùng như trợ lý tra cứu; người dùng vẫn cần mở citation khi thông tin có ảnh hưởng đến quyết định.

### 1. Mục tiêu

Cho phép hỏi đáp sau cuộc họp trên transcript/index đã tạo, kèm citation có thể click-to-seek về source utterance.

### 2. Kỹ thuật và công nghệ hiện tại

- Chunk transcript theo source/time boundary.
- Indexing tách khỏi retrieval bằng provider ports.
- Retrieval hiện có lexical path và PostgreSQL adapter; embedding production chưa được xác nhận.
- API hỗ trợ chat response và SSE stream.
- Citation dùng source alias để liên kết tới transcript và timestamp đã hydrate.

### 3. Trạng thái

**Partial:** RAG indexing/retrieval, NoteChat API, SSE và citation path đã có. LiveAssistant trong lúc họp, semantic embedding quality, authenticated retrieval filter và citation benchmark chưa hoàn thiện.

### 4. Liên kết implementation

- Frontend: `apps/web/src/features/note-chat/`, `apps/web/src/components/workspace/chat-view.tsx`
- Worker RAG: `services/worker/src/pipelines/rag/`
- API assistant/chat: `services/api/src/modules/assistant/`
- Evidence rule: [tóm tắt có bằng chứng](#bang-chung)
- API contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)

### 5. Đánh giá cần bổ sung

Đo retrieval recall/precision theo source, citation coverage, answer rejection rate, first-token latency và hành vi khi query vượt phạm vi meeting hoặc cross-tenant.

<a id="xem-lai"></a>

## Human review và export

| Trạng thái | Partial                                                    |
| ---------- | ---------------------------------------------------------- |
| Dành cho   | Host, Reviewer, Product, Backend                           |
| Bằng chứng | Review policy, frontend workspace và worker renderer tests |

### Tóm tắt cho người dùng

Đây là bước người phụ trách kiểm tra nội dung AI đề xuất, sửa hoặc xác nhận trước khi chia sẻ cho nhóm. API local hiện cho export khi có summary, kể cả khi chưa human confirm, và chưa kiểm tra quyền actor/organization. Cần hoàn thiện review gate và access policy trước khi dùng bản xuất làm hồ sơ chính thức.

### 1. Mục tiêu

Cho phép người dùng kiểm tra candidate, xác nhận/chỉnh sửa action item hoặc decision, sau đó xuất kết quả theo định dạng sử dụng được.

### 2. Kỹ thuật và công nghệ hiện tại

- Frontend workspace hiển thị summary, transcript, task và evidence navigation.
- API route cho sửa status/assignee, thêm action thủ công, confirm/reject summary; chưa cho sửa decision qua route public.
- API export hỗ trợ Markdown/JSON. Worker có renderer Markdown/JSON/PDF nhưng PDF chưa được public API route hỗ trợ.
- JSON output giữ source ID, quote và timestamp cho claim do AI tạo để reviewer kiểm tra lại audio/transcript; table `evidence_links` hiện chưa được ghi.

### 3. Trạng thái

**Partial:** review route, evidence navigation cơ bản và worker export đã có. Action thủ công hiện không có source ID; confirm route chỉ chặn `unassignedAlerts` và thiếu summary/trạng thái phù hợp. Quyền reviewer theo organization, evidence gate cho action thủ công, audit log đầy đủ, optimistic concurrency và PDF trong API public chưa hoàn thiện.

### 4. Liên kết implementation

- Frontend: `apps/web/src/features/review/`, `apps/web/src/components/workspace/`
- API review: `services/api/src/modules/review/`
- API route: `services/api/src/api/routes/meetings.py`
- Worker export: `services/worker/src/pipelines/exports/`
- Security: [`../06-security/security-privacy.md`](../06-security/security-privacy.md)

### 5. Acceptance cần theo dõi

Mục tiêu nghiệm thu: reviewer thấy source của từng claim do AI tạo, action thủ công có provenance rõ ràng, không thể xác nhận item thiếu evidence, thao tác lặp idempotent và export giữ nguyên source alias/timestamp. Đây chưa phải toàn bộ behavior đã được route hiện tại đảm bảo.
