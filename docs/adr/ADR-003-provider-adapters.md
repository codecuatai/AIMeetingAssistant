# ADR 003 Provider adapter

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

Implementation ASR, diarization, translation và LLM trên cloud hoặc local phải tuân
theo provider port nội bộ. Mỗi pipeline run phải hướng tới việc lưu provider name,
model revision, prompt revision và privacy mode để tái lập kết quả.

Khoảng cách của baseline hiện tại: `PipelineStateStore` mới lưu checkpoint, stage
output và event; metadata tái lập của model/provider/prompt/glossary/hardware chưa
được persist đầy đủ vào pipeline run. Đây là yêu cầu cần hoàn thiện trước khi dùng
run làm bằng chứng benchmark hoặc ablation.

## Lý do

PRD yêu cầu cloud path realtime và local audit path, còn research project cần ablation có kiểm soát và khả năng tái lập offline.

## Hệ quả

Có thêm adapter code và test component/provider; package contracts hiện chưa có bộ
contract test thực thi (script test đang không có test file). Chuyển từ Soniox sang
stub hoặc từ Whisper local sang cloud fallback không làm thay đổi domain model, nhưng
phải ghi lại provider/model metadata khi capability này được hoàn thiện.
