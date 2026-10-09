# Kế hoạch chất lượng, vận hành và phát hành

## 1. Yêu cầu phi chức năng và mục tiêu SLO

| ID | Mục tiêu | Cách đo |
| --- | --- | --- |
| NFR-01 | streaming transcript < 1.5 s; translation < 2.5 s | client/server trace |
| NFR-02 | meeting offline 60 phút, mục tiêu xử lý trong 6–8 phút | pipeline wall time / media duration |
| NFR-03 | waveform < 100 ms; seek < 50 ms | browser performance mark |
| NFR-04 | mapping timestamp evidence đã lưu có lookup error 0 ms | source row equality test |
| NFR-05 | ổn định trên profile VRAM 4–6 GB | GPU stress test và OOM counter |
| NFR-06 | reconnect không làm hỏng UTF-8 hoặc tạo duplicate event | fault-injection integration test |
| NFR-07 | file validation, JWT và tùy chọn xử lý offline/local | security test suite |

Đây là các mục tiêu cần đo. Dashboard và benchmark report phải hiển thị p50/p95, dataset, model/provider, hardware và số lượng mẫu.

## 2. Chiến lược test

### Unit test

Domain invariant, năm ASR filter, phép tính EchoGate/TranscriptEcho, ISO deadline normalization, evidence validation, schema parsing và state transition.

### Integration test

FastAPI với PostgreSQL/Redis test container, object-store adapter, WebSocket reconnect, SSE UTF-8 framing, worker checkpoint/idempotency và signed URL authorization.

### Contract test

Kiểm tra Pydantic output và TypeScript type so với `packages/contracts/json/meeting-output.schema.json`. Test field không biết, version không hỗ trợ, assignee null và evidence không hợp lệ.

### Acceptance test

AT-01 đến AT-08 trong PRD là release test. Mỗi test tạo ra một artifact: transcript, output JSON, evidence audit, latency report hoặc screenshot/video khi phù hợp.

### Research test

WER, term recall, DER, duplicate utterance rate, Action Item precision/recall/F1, unassigned recall, final/unresolved precision, hallucination rate, timestamp error và SUS/time-to-minutes.

## 3. Ma trận rủi ro

| ID | Rủi ro | Giảm thiểu | Điều kiện kích hoạt |
| --- | --- | --- | --- |
| R-01 | GPU OOM | load Pyannote/Whisper tuần tự, profile int8, cloud fallback khi policy cho phép | memory high-water hoặc OOM |
| R-02 | gián đoạn mạng | browser buffer, đồng hồ sample-count, reconnect bằng cursor | packet bị mất hoặc socket đóng |
| R-03 | echo âm học | EchoGate + TranscriptEcho và duplicate metric | vượt duplicate-rate threshold |
| R-04 | LLM JSON lỗi/cắt ngắn | structured output, tối đa hai retry, không publish một phần | lỗi parse/validation |
| R-05 | lời nói chồng lấn | diarization nhận biết overlap và cờ review confidence thấp | segment DER/overlap |
| R-06 | nhầm speaker/assignee | speaker label HITL và không implicit assignment | suy luận owner chưa verify |

## 4. Release gate

![Lộ trình 5 cổng phát hành (Release Gates G0..G4), chiến lược Test và SLO](../asset/release-gates-and-slo.png)

### G0 — kiến trúc và dataset

Hoàn thành mapping Master PRD, schema, benchmark scenario và ground truth đã gán nhãn. Điều kiện kết thúc: Pydantic/TypeScript contract đồng nhất và review fixture hoàn tất.

### G1 — audio và ASR

Hoàn thành dual capture, FFmpeg/peak, EchoGate, TranscriptEcho, streaming và batch adapter. Điều kiện kết thúc: có AT-01/AT-02 và WER target report; không có OOM chưa giải thích.

### G2 — speaker và translation

Hoàn thành diarization, Majority-Overlap, voice sample 3–5 giây và translation. Điều kiện kết thúc: có DER report và test propagation khi đổi tên speaker.

### G3 — biên bản dựa trên evidence

Hoàn thành Extractor, Verifier, validator, ISO deadline và unassigned alert. Điều kiện kết thúc: mọi item được chấp nhận có evidence hợp lệ; AT-04/AT-06/AT-07 pass; F1 target đã đo.

### G4 — workspace và research acceptance

Hoàn thành dual-column workspace, Click-to-Seek, Late-Joiner, LiveAssistant, NoteChat SSE và export. Điều kiện kết thúc: AT-01..AT-08 pass, security checklist hoàn tất và research report có thể tái lập.

## 5. Môi trường deployment

| Môi trường | Mục đích | Provider policy |
| --- | --- | --- |
| local | vòng lặp developer và test deterministic | stub/local container |
| staging | integration và acceptance | chỉ dữ liệu synthetic hoặc đã có consent |
| research | benchmark và ablation có kiểm soát | model/data version được pin |
| production | meeting khách hàng | mặc định local-first, chỉ allowlist cloud provider |

## 6. Guardrail FinOps

PRD ước tính khoảng `$0.005–$0.012` mỗi giờ cho local-first và `$0.065–$0.115` mỗi giờ cho full cloud. Đây là ước tính lập kế hoạch, không phải hóa đơn. Ghi nhận provider usage, token count, số phút audio, GPU seconds và kích thước export cho từng meeting. Áp quota theo organization và cảnh báo trước khi cloud fallback.

## 7. Quy tắc incident và rollback

- Model/prompt revision lỗi được rollback bằng cách chọn provider configuration trước đó; document đã verify hoàn tất là immutable snapshot.
- Pipeline lỗi có thể retry từ checkpoint cuối.
- Privacy incident bị nghi ngờ sẽ vô hiệu hóa cloud provider của organization, revoke signed URL và giữ audit trail.
- Database migration rollback được test trên bản copy trước production; migration có tính phá hủy cần restore point.
