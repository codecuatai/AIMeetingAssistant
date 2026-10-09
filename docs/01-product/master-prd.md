# Baseline yêu cầu sản phẩm

## 1. Tóm tắt điều hành

AI Meeting Assistant là trợ lý họp chuyên cho nhóm gia công phần mềm và nghiên cứu NLP/Speech tại Việt Nam. Sản phẩm hợp nhất hai mode:

- `REALTIME_STREAMING`: thu Mic + System Audio từ trình duyệt, hiển thị transcript và dịch với độ trễ thấp.
- `HYBRID_AUDIT`: upload media tối đa 200 MB, xử lý hậu kỳ độ chính xác cao và tạo biên bản có thể kiểm toán.

Điểm khác biệt sản phẩm là evidence-first. Mọi quyết định, action item và câu trả lời NoteChat phải neo vào alias câu thoại `[s1..sN]`. Backend tra cứu lại quote và timestamp; mục không qua kiểm chứng bị loại khỏi output công khai.

![Tổng quan sản phẩm: Hai chế độ vận hành và lõi Evidence-First](../asset/product-dual-mode-overview.png)

## 2. Vấn đề và kết quả mong muốn

Năm vấn đề phải giải quyết:

1. Task không có người nhận bị thất lạc vì câu tiếng Việt tỉnh lược chủ ngữ.
2. ASR sai thuật ngữ IT trong tiếng Việt code-switching.
3. Thu đồng thời Micro và System Audio tạo echo, duplicate transcript và overlap.
4. LLM biến ý kiến đang tranh luận thành quyết định hoặc tự bịa timestamp.
5. Người vào trễ và PM phải nghe lại nhiều phút để khôi phục ngữ cảnh.

Mục tiêu sản phẩm: giảm ít nhất 70% thời gian tạo và rà soát biên bản, phát hiện 100% task vô chủ trong tập kiểm thử, dựng waveform 60 phút dưới 100 ms và giữ đường dẫn từ output về audio gốc.

Mục tiêu nghiên cứu: WER ≤ 12%, technical-term recall ≥ 92%, DER ≤ 15%, Action Item F1 ≥ 0.85, unassigned recall ≥ 90%, hallucination rate < 2% trên dataset đã gán nhãn. Các giá trị này chỉ được gọi là đạt sau khi có benchmark report reproducible.

## 3. Phạm vi

### Trong phạm vi

- Browser capture bằng `getUserMedia`, `getDisplayMedia`, `AudioWorklet` và PCM 16 kHz mono.
- Upload `.wav`, `.mp3`, `.mp4`, `.m4a` tối đa 200 MB, kiểm tra Magic Bytes và normalize bằng FFmpeg.
- EchoGate ở tầng tín hiệu, TranscriptEcho ở tầng văn bản, VAD, dual-path ASR, diarization và HITL speaker labeling.
- Biên bản 8 nhóm, decision classification, action items, unassigned alert, ISO-8601 deadlines, evidence validation.
- Dual-column workspace, waveform peaks, bidirectional Click-to-Seek, Late-Joiner Briefing, LiveAssistant và NoteChat.
- Markdown, JSON, PDF export sau khi human confirmation.

### Ngoài phạm vi của baseline

- Bot tự động tham gia Zoom, Meet, Teams.
- Kho sinh trắc học giọng nói dùng xuyên các phiên họp.
- Tự động tạo Jira/GitLab/Linear ticket trước khi con người xác nhận.
- Cross-meeting knowledge graph và LoRA fine-tuning; đây là P2.

## 4. Persona

| Persona | Công việc cần hoàn thành | Không được xảy ra |
| --- | --- | --- |
| PM / Tech Lead | Chốt quyết định, rà soát task, xuất biên bản | Bị gán nhầm task hoặc quyết định chưa chốt thành FINAL |
| Backend / Frontend / QA / DevOps | Xem context và nghe lại đúng evidence | Không biết vì sao task được tạo hoặc bị nhận nhầm |
| Late joiner | Nắm quyết định và task trong 30 giây | Làm gián đoạn cuộc họp để hỏi lại từ đầu |
| Hội đồng NCKH / auditor | Kiểm tra provenance, metric và ablation | Không tái lập được kết quả hoặc không truy ra nguồn |

## 5. Ưu tiên

### P0 — bắt buộc trong baseline

FR-01 đến FR-07, FR-09 đến FR-16, FR-20: audio ingestion, echo shield, ASR, filters, diarization, HITL, source alias, conservative summary, action items, unassigned alert, ISO date, deterministic validator, waveform, seeking, human review and export.

### P1 — tương tác nâng cao

FR-08, FR-17, FR-18, FR-19: bilingual translation, Late-Joiner Briefing, LiveAssistant and NoteChat SSE.

### P2 — lộ trình enterprise

Jira/GitLab/Linear two-way integration, cross-meeting RAG, internal ASR fine-tuning and organization-level governance.

## 6. Danh mục functional requirement

| ID | Yêu cầu | Ưu tiên | Kiểm tra |
| --- | --- | --- | --- |
| FR-01 | Ghi âm hai nguồn trên browser, PCM 16 kHz, backpressure ≤ 25 | P0 | AT-01, integration audio capture |
| FR-02 | Upload và normalize media ≤ 200 MB | P0 | test magic-byte và FFmpeg |
| FR-03 | EchoGate + TranscriptEcho | P0 | AT-01, benchmark duplicate rate |
| FR-04 | ASR streaming và batch | P0 | AT-02, provider contract test |
| FR-05 | Năm Whisper hallucination filter | P0 | AT-02, filter unit test |
| FR-06 | Diarization + Majority-Overlap Alignment | P0 | benchmark DER |
| FR-07 | Voice sample 3–5 giây và HITL rename | P0 | AT-03 |
| FR-08 | Translation EN/ZH → VI hai tầng | P1 | test latency và thuật ngữ |
| FR-09 | Alias `[s1..sN]` local theo meeting | P0 | test contract và provenance |
| FR-10 | Biên bản thận trọng gồm tám nhóm | P0 | AT-05, schema test |
| FR-11 | Extraction Agile action item | P0 | ground-truth F1 |
| FR-12 | Cảnh báo task chưa được giao | P0 | AT-04 |
| FR-13 | Relative deadline → ISO-8601 | P0 | AT-07 |
| FR-14 | `validate_summary_with()` | P0 | AT-06 và property test |
| FR-15 | Render waveform từ peak < 100 ms | P0 | performance test |
| FR-16 | Đồng bộ evidence → audio → transcript | P0 | AT-08 |
| FR-17 | Briefing late-joiner trong 30 giây | P1 | AT-08 |
| FR-18 | Context trượt 5 phút cho LiveAssistant | P1 | context isolation test |
| FR-19 | NoteChat SSE với citation `[[sN]]` | P1 | test UTF-8/reconnect/RAG |
| FR-20 | Human edit, confirm và export | P0 | test export và permission |

## 7. Kịch bản benchmark

Kịch bản chuẩn là `Sprint 14 Review & Auth Hotfix`, anchor `2026-10-06T14:00:00+07:00`, gồm:

- `s2/s3`: Hải owns refresh-token refactor and Rate Limiting, due `2026-10-08T17:00:00+07:00`.
- `s4/s5`: RabbitMQ → Kafka remains `UNRESOLVED` pending infrastructure benchmark.
- `s6`: PostgreSQL schema remains `FINAL` for Release v1.4.
- `s7`: k6 stress test for 5,000 CCU has `assignee = null` and `[⚠️ CHƯA GIAO]`.
- `s8`: Linh owns OAuth2 regression test.

Contract machine-readable nằm tại `packages/contracts/json/meeting-output.schema.json`. Kịch bản này nên trở thành fixture dưới `services/api/tests/fixtures/` khi persistence layer được triển khai.

## 8. Tóm tắt acceptance

AT-01 covers dual audio and echo removal. AT-02 covers Vietnamese IT code-switching and hallucination filters. AT-03 covers HITL speaker rename. AT-04 covers unassigned work. AT-05 covers FINAL versus UNRESOLVED. AT-06 covers invalid alias and fabricated quote rejection. AT-07 covers anchor-date normalization. AT-08 covers waveform, Click-to-Seek and NoteChat citations.

## 9. Guardrail sản phẩm

- AI creates proposals, not commitments.
- Hệ thống không bao giờ suy ra assignee từ speaker đã nhắc tới task.
- `FINAL` requires an explicit conclusion; disagreement or pending benchmark stays `UNRESOLVED`.
- Timestamps come from persisted utterance anchors, never from an LLM.
- Voice samples are session-scoped and deletable.
