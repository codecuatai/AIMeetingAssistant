# Quyết định kiến trúc đã chấp nhận

Ba quyết định dưới đây áp dụng cho baseline hiện tại. [Bản đồ D-01 đến D-12](../01-product/architecture-decision-map.md) là các mục tiêu từ PRD và có trạng thái khác.

## ADR 001 Modular monolith với worker boundary

### Trạng thái

Đã chấp nhận cho baseline.

### Quyết định

Chạy API dưới dạng modular monolith và cô lập công việc media/AI chạy lâu trong Celery worker. Giữ các domain module độc lập bên trong API và giao tiếp bất đồng bộ qua job payload/event có schema ổn định.

Trong baseline hiện tại, job được dispatch qua Celery và event được biểu diễn bằng
model/event dictionary dùng chung giữa API và worker; package contracts mới chủ yếu
định nghĩa domain schema và chưa phải một typed-job transport hoàn chỉnh. Typed job
được giữ như hướng tiến hóa của boundary, không phải tuyên bố rằng mọi message đã
được kiểm tra tĩnh end-to-end.

### Lý do

Sản phẩm có invariant cross-domain chặt quanh evidence, state transition và human review. Tách microservice sẽ tạo chi phí distributed transaction và schema evolution trước khi traffic hoặc quy mô team thực sự yêu cầu. Worker boundary vẫn bảo vệ latency của API và cho phép scale GPU worker độc lập.

### Hệ quả

Tích cực: local development đơn giản hơn, seam rõ ràng để tách về sau và transaction
boundary rõ trong repository PostgreSQL của Compose. Native in-memory path không có
durability hoặc distributed transaction. Tiêu cực: API repository cần kỷ luật để
tránh module coupling; ownership và dependency rule phải được kiểm tra trong review.

## ADR 002 Output ưu tiên evidence

### Trạng thái

Đã chấp nhận cho baseline.

### Quyết định

LLM output là proposal không đáng tin cậy. Decision và action item chỉ được publish
khi có source alias và quote text hợp lệ; các citation trong NoteChat cũng phải trỏ
được về evidence đã persist. Backend resolve alias tới utterance, kiểm tra quote
similarity và hydrate timestamp value.

Baseline hiện tại chưa kiểm tra claim-level evidence cho toàn bộ overview và
technical topics, vì hai trường này vẫn là text summary. NoteChat trả citation riêng
cho câu trả lời nhưng chưa có một validator claim-level độc lập. Hai phần này là
hạng mục nghiên cứu/implementation tiếp theo, không được xem là đã hoàn tất chỉ vì
schema có trường citation.

### Lý do

Quyết định này xử lý trực tiếp timestamp bị hallucinate, quote bịa và việc vô tình nâng một thảo luận chưa giải quyết thành final decision. Nó cũng cung cấp product primitive Click-to-Seek.

### Hệ quả

Extractor có thể ít đầy đủ hơn free-form summarizer, nhưng hệ thống giải thích được
mọi decision/action/citation được chấp nhận và từ chối nội dung không có hỗ trợ.
Verification failure trở thành research metric hạng nhất; độ bao phủ evidence của
overview/topics cần được đo riêng khi validator được bổ sung.

## ADR 003 Provider adapter

### Trạng thái

Đã chấp nhận cho baseline.

### Quyết định

Implementation ASR, diarization, translation và LLM trên cloud hoặc local phải tuân
theo provider port nội bộ. Mỗi pipeline run phải hướng tới việc lưu provider name,
model revision, prompt revision và privacy mode để tái lập kết quả.

Khoảng cách của baseline hiện tại: `PipelineStateStore` mới lưu checkpoint, stage
output và event; metadata tái lập của model/provider/prompt/glossary/hardware chưa
được persist đầy đủ vào pipeline run. Đây là yêu cầu cần hoàn thiện trước khi dùng
run làm bằng chứng benchmark hoặc ablation.

### Lý do

PRD yêu cầu cloud path realtime và local audit path, còn research project cần ablation có kiểm soát và khả năng tái lập offline.

### Hệ quả

Có thêm adapter code và test component/provider; package contracts hiện chưa có bộ
contract test thực thi (script test đang không có test file). Chuyển từ Soniox sang
stub hoặc từ Whisper local sang cloud fallback không làm thay đổi domain model, nhưng
phải ghi lại provider/model metadata khi capability này được hoàn thiện.
