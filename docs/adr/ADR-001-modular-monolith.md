# ADR 001 Modular monolith với worker boundary

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

Chạy API dưới dạng modular monolith và cô lập công việc media/AI chạy lâu trong Celery worker. Giữ các domain module độc lập bên trong API và giao tiếp bất đồng bộ qua job payload/event có schema ổn định.

Trong baseline hiện tại, job được dispatch qua Celery và event được biểu diễn bằng
model/event dictionary dùng chung giữa API và worker; package contracts mới chủ yếu
định nghĩa domain schema và chưa phải một typed-job transport hoàn chỉnh. Typed job
được giữ như hướng tiến hóa của boundary, không phải tuyên bố rằng mọi message đã
được kiểm tra tĩnh end-to-end.

## Lý do

Sản phẩm có invariant cross-domain chặt quanh evidence, state transition và human review. Tách microservice sẽ tạo chi phí distributed transaction và schema evolution trước khi traffic hoặc quy mô team thực sự yêu cầu. Worker boundary vẫn bảo vệ latency của API và cho phép scale GPU worker độc lập.

## Hệ quả

Tích cực: local development đơn giản hơn, seam rõ ràng để tách về sau và transaction
boundary rõ trong repository PostgreSQL của Compose. Native in-memory path không có
durability hoặc distributed transaction. Tiêu cực: API repository cần kỷ luật để
tránh module coupling; ownership và dependency rule phải được kiểm tra trong review.
