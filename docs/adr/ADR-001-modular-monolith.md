# ADR 001 Modular monolith với worker boundary

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

Chạy API dưới dạng modular monolith và cô lập công việc media/AI chạy lâu trong Celery worker. Giữ các domain module độc lập bên trong API và giao tiếp bất đồng bộ qua typed job và event.

## Lý do

Sản phẩm có invariant cross-domain chặt quanh evidence, state transition và human review. Tách microservice sẽ tạo chi phí distributed transaction và schema evolution trước khi traffic hoặc quy mô team thực sự yêu cầu. Worker boundary vẫn bảo vệ latency của API và cho phép scale GPU worker độc lập.

## Hệ quả

Tích cực: local development đơn giản hơn, một transaction boundary cho review rule và seam rõ ràng để tách về sau. Tiêu cực: API repository cần kỷ luật để tránh module coupling; ownership và dependency rule phải được kiểm tra trong review.
