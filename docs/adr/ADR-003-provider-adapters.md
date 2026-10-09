# ADR 003 Provider adapter

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

Implementation ASR, diarization, translation và LLM trên cloud hoặc local phải tuân theo provider port nội bộ. Provider name, model revision, prompt revision và privacy mode được lưu cùng mỗi pipeline run.

## Lý do

PRD yêu cầu cloud path realtime và local audit path, còn research project cần ablation có kiểm soát và khả năng tái lập offline.

## Hệ quả

Có thêm adapter code và contract test, nhưng chuyển từ Soniox sang stub hoặc từ Whisper local sang cloud fallback không làm thay đổi domain model.
