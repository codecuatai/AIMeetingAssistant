# Mô hình domain và business rule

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

Meeting là process aggregate. Meeting phụ trách `anchor_datetime`, `operational_mode`, status hiện tại và `pipeline_revision`. Một state transition chỉ được chấp nhận từ state trước đó hợp lệ và được ghi vào `audit_events`.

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
| BR-01 | Mọi decision/action item cần source ID và exact quote | Pydantic input + deterministic validator |
| BR-02 | LLM không được sở hữu timestamp | hydrate từ utterance repository |
| BR-03 | Thảo luận không phải decision | decision classifier + host review |
| BR-04 | Không đoán assignee | invariant `ActionItem` và review UI |
| BR-05 | Relative deadline dùng meeting anchor và timezone | date normalization service |
| BR-06 | Mic/system echo được filter ở tầng signal và text | EchoGate và TranscriptEcho |
| BR-07 | Batch ASR đi qua năm filter | filter pipeline với reason code |
| BR-08 | Thuật ngữ kỹ thuật được giữ qua translation | glossary + terminology regression set |
| BR-09 | LiveAssistant chỉ thấy context năm phút; NoteChat bắt buộc có citation | context builder và citation validator |
| BR-10 | Chỉ con người được publish | confirmation command và authorization policy |

## 5. Chính sách human review

Host có thể sửa text, gán owner, điều chỉnh deadline, chuyển classification của decision và từ chối item. Mọi mutation lưu JSON trước/sau, actor, reason và timestamp. Confirmation bị chặn khi:

- an item has an invalid evidence reference;
- an unassigned alert remains without an explicit host decision;
- the source meeting is outside the actor's organization;
- the pipeline is not in `VERIFIED_READY`;
- the output contract version is unsupported.

## 6. Ngữ nghĩa thời gian

Mọi instant được persist là UTC `TIMESTAMPTZ`. Meeting có IANA timezone/anchor tường minh, mặc định là `Asia/Bangkok` chỉ khi caller không cung cấp timezone khác. Việc chuyển đổi để hiển thị thuộc về client. Cụm tương đối như “thứ Năm tuần này” được resolve từ anchor date và ghi kèm giải thích normalization để audit.

## 7. Ngữ nghĩa privacy

Voice sample là asset giới hạn theo session. Đổi tên speaker chỉ thay đổi display reference trong meeting đó; không tạo reusable biometric identity. Deletion request cascade tới voice sample và embedding theo retention policy, còn audit record chỉ giữ metadata không nhạy cảm tối thiểu cần cho compliance.
