# Mô hình domain và business rule

Tài liệu này là domain target và contract baseline. Một số rule đã được kiểm tra trong API vertical slice; các rule liên quan actor authorization, voice sample, translation và relative-deadline parser chưa được xem là runtime-complete.

## 1. Bounded context

| Context | Phụ trách | Không phụ trách |
| --- | --- | --- |
| Identity và organization | user, membership, role, consent | nội dung transcript |
| Meeting | metadata meeting, anchor time, lifecycle, pipeline revision | model internals |
| Media | source asset, audio đã normalize, peak, retention | business summary |
| Transcript | utterance, source alias, translation, retraction | human confirmation |
| Speaker | label ẩn danh, voice sample, display name HITL | identity sinh trắc học toàn cục |
| Intelligence | decision, action item, summary, evidence validation | audio byte |
| Review và export | edit, confirmation gate, export, audit trail | raw provider call |
| Assistant | retrieval theo phạm vi, citation, SSE stream | câu trả lời không citation |

## 2. Quy tắc aggregate cốt lõi

![State Machine các Aggregate cốt lõi: Meeting, Action Item và Decision](../asset/domain-state-machines.png)

### Meeting aggregate

Meeting là process aggregate. Meeting phụ trách `anchor_datetime`, `operational_mode`, status hiện tại và `pipeline_revision`. API lifecycle có bảng chuyển trạng thái hợp lệ qua `transition()`; worker hiện cập nhật status trực tiếp và chưa ghi mọi state transition vào `audit_events`. Sơ đồ dưới đây là lifecycle mục tiêu, chưa phải một invariant được enforcement thống nhất ở mọi đường chạy.

```text
CREATED
  ├─ REALTIME → RECORDING → PROCESSING_SPEECH
  └─ UPLOAD   → UPLOADING → PROCESSING_SPEECH
PROCESSING_SPEECH → ALIGNING_SPEAKERS → EXTRACTING_LLM → VERIFIED_READY → EXPORTED
any active stage → FAILED → retry from checkpoint
```

### Action item aggregate

```text
PROPOSED_BY_AI → CONFIRMED_BY_HUMAN → IN_PROGRESS → DONE
       │                │
       ├→ UNASSIGNED_ALERT ─→ CONFIRMED_BY_HUMAN
       └→ REJECTED
```

Action item không có assignee tường minh không được gán cho speaker hiện tại. Item phải có `assignee = null`, `is_unassigned = true`, alert badge và state `UNASSIGNED_ALERT` cho tới khi host xác nhận assignee.

### Decision aggregate

Decision status là một classification, không phải workflow được tự động chuyển tiếp:

- `FINAL`: kết luận tường minh, đủ điều kiện để thực thi.
- `TENTATIVE`: hướng tạm thời với điều kiện xem xét lại đã biết.
- `UNRESOLVED`: bất đồng, câu hỏi mở hoặc benchmark đang chờ. UI phải hiển thị `No final decision`.

## 3. Mô hình evidence

![Mô hình bằng chứng và luồng kiểm chứng validate_summary_with()](../asset/evidence-verification-flow.png)

`source_id` là alias local theo meeting và dễ đọc (`s1`, `s2`, ...). Nó không phải database primary key. Mỗi source ánh xạ đúng tới một utterance đã persist, gồm speaker, start time, end time, raw text đã normalize, translation tùy chọn và retraction state.

Evidence link gồm:

```text
meeting_id
source_ids[]
exact_quote
verification_score
hydrated_start_time
hydrated_end_time
```

API chỉ nhận timestamp do model tạo như input không đáng tin cậy và ghi đè bằng dữ liệu từ source row. Alias bị thiếu, quote yếu hoặc source đã retract khiến item không đủ điều kiện vào verified output.

## 4. Business rule BR-01..BR-10

| ID | Quy tắc | Cách thực thi |
| --- | --- | --- |
| BR-01 | Candidate decision/action do extraction tạo cần source ID và exact quote; action do người dùng thêm thủ công hiện là ngoại lệ | API vertical slice kiểm tra toàn bộ source ID; worker verifier còn chấp nhận item có lẫn source hợp lệ và source không tồn tại. Route tạo action thủ công lưu `sourceIds: []` |
| BR-02 | LLM không được sở hữu timestamp | hydrate từ utterance repository |
| BR-03 | Thảo luận không phải decision | decision classifier + host review |
| BR-04 | Không đoán assignee | invariant `ActionItem` và review UI |
| BR-05 | Relative deadline dùng meeting anchor và timezone | Schema hỗ trợ datetime; parser tự động và audit reason còn planned |
| BR-06 | Mic/system echo được filter ở tầng signal và text | EchoGate/TranscriptEcho primitive đã có; runtime suppression chưa hoàn tất |
| BR-07 | Batch ASR đi qua năm filter | filter pipeline với reason code |
| BR-08 | Thuật ngữ kỹ thuật được giữ qua translation | identity translation hiện tại; glossary/translation thật còn planned |
| BR-09 | NoteChat chỉ trả lời trong phạm vi evidence | lexical citation path đã có; LiveAssistant và validator riêng còn planned |
| BR-10 | Chỉ con người được publish | review/confirm route đã có; actor authorization chưa đầy đủ |

## 5. Chính sách human review

API hiện cho sửa status/assignee của action item, thêm action thủ công và confirm/reject summary; route chưa kiểm tra role `HOST`. Human review persistence/audit đầy đủ, chỉnh text và chuyển decision classification là phần mở rộng. Route confirmation hiện bị chặn khi:

- còn `unassignedAlerts` trong summary;
- meeting chưa ở `VERIFIED_READY` hoặc `EXPORTED`, hoặc chưa có summary.

`ensure_confirmation_allowed()` có kiểm tra `VERIFIED_READY` và evidence failure nhưng route review hiện không gọi hàm này. Kiểm tra output contract version và chặn xác nhận item thiếu evidence là yêu cầu cần bổ sung, chưa phải behavior của route hiện tại.

Organization/actor check là security requirement nhưng chưa được gắn vào mọi route trong baseline hiện tại.

## 6. Ngữ nghĩa thời gian

Mọi instant trong PostgreSQL là UTC `TIMESTAMPTZ`; API nhận `anchorDatetime` có timezone. Việc chuyển đổi để hiển thị thuộc về client. Schema nhận `deadlineIso`, nhưng parser tự động cụm tương đối như “thứ Năm tuần này” và audit reason chưa hoàn thiện.

## 7. Ngữ nghĩa privacy

Schema có chỗ cho voice sample/speaker identity theo meeting, nhưng runtime voice-sample extraction, rename UI và deletion cascade chưa hoàn thiện. Khi triển khai, voice sample phải giới hạn theo meeting/session và không tạo reusable biometric identity toàn cục.
