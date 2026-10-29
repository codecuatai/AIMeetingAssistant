# Ranh giới pipeline

Tài liệu này là bản đồ triển khai cho các stage xử lý. Ranh giới folder trước hết là ranh giới code; nó chỉ trở thành ranh giới deploy khi độ trễ queue, khả năng cô lập tài nguyên hoặc ownership của team thực sự cần.

Các stage dưới đây mô tả cả boundary đã có và target boundary. `voice sample`, translation thật và suppression echo runtime chưa phải output đã hoàn thiện của pipeline hiện tại.

![Ranh giới 7 stage trong Pipeline và hướng tách Worker Service](../asset/pipeline-boundaries-and-scaling.png)

```text
media_ingestion
  → audio_preprocessing
  → speech_to_text
  → speaker_diarization
  → intelligence
  → rag.indexing
  → exports
```

## Phạm vi sở hữu của từng stage

| Stage | Phụ trách | Input | Output | Tài nguyên chính |
| --- | --- | --- | --- | --- |
| `media_ingestion` | signature, kích thước và đăng ký asset | upload/object key | asset đã kiểm tra | API + storage |
| `audio_preprocessing` | FFmpeg, resampling, VAD, peak và echo primitive | media asset | audio đã normalize | CPU |
| `speech_to_text` | ASR batch/realtime adapter và năm text filters | audio đã normalize | transcript segment | CPU/API; GPU local chưa có |
| `speaker_diarization` | provider API/local, overlap/word alignment và đối chiếu nhãn ngắn bằng Nemotron khi đủ điều kiện | audio + segment | segment đã gán nhãn, audit tự động và áp dụng mapping thủ công theo revision | CPU/GPU hoặc API theo provider |
| `intelligence` | alias và chuẩn bị input cho agent | transcript đã gán nhãn | proposal JSON | CPU |
| `rag.indexing` | chunking và embedding | transcript đã verify | vector chunk | CPU/GPU/API |
| `exports` | Markdown/JSON API export và Markdown/JSON/PDF worker renderer | meeting summary | export asset | CPU |

## Ranh giới bắt buộc

`AI_MODE=auto` (mặc định) ưu tiên API và fallback local khi HTTP 429/402 theo thao tác; `api_key` và `local` chọn riêng từng nhóm. Bước `SPEAKER_AUTO_MERGE` nằm trong stage diarization, trước khi lưu transcript, không phải một lượt ASR/LLM mới. Chỉnh sửa tay lưu riêng tại `SPEAKER_CORRECTIONS` và được áp dụng sau kết quả tự động. Xem [cấu hình hiện hành](../07-operations/ai-mode-configuration.md) và [báo cáo 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md).

- Các stage giao tiếp qua typed model và checkpoint; worker có durable checkpoint khi cấu hình PostgreSQL, còn API local vertical slice có thể dùng memory.
- Provider SDK chỉ được import từ adapter trong `providers/`.
- Agent trả về proposal. API/domain intelligence module quyết định output có hợp lệ và được publish hay không.
- Code frontend không bao giờ gọi trực tiếp model provider.
- Worker retry được thiết kế idempotent theo `(meeting_id, pipeline_revision, stage)`; external side effects/outbox production còn cần hardening.

## Hướng tách service về sau

Bản deploy đầu tiên có thể chạy tất cả stage trong một worker image với các queue khác nhau. Về sau, các nhóm sau là ứng viên an toàn để tách:

```text
media-worker        ← media_ingestion + audio_preprocessing
speech-worker       ← speech_to_text + speaker_diarization
intelligence-worker ← agents + intelligence
rag-worker          ← rag.indexing + retrieval
export-worker       ← exports
```

API contract và event envelope vẫn phải ổn định trong quá trình tách.
