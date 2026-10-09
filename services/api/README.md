# Dịch vụ API

API được thiết kế là business boundary stateless. API phụ trách authentication, tenant authorization, meeting lifecycle, review policy, evidence validation, signed asset access, WebSocket/SSE adapter và repository transaction. Local vertical slice hiện vẫn dùng in-memory repository; durable adapter là bước production tiếp theo đã được ghi trong tài liệu.

## Chạy local

```powershell
# Chạy từ repository root để nạp .env ở thư mục gốc.
$env:PYTHONPATH = "services/api/src;services/worker/src"
python -m uvicorn app.main:app --app-dir services/api/src --reload --port 8000
```

Baseline hiện tại cung cấp liveness và readiness `degraded` một cách rõ ràng cho tới khi probe database, Redis và object storage được nối. Domain module và infrastructure port đã có để thêm endpoint mà không đặt provider logic vào route handler.

## Local vertical slice đã triển khai

Các meeting route được giữ nhỏ nhưng có thể chạy được:

| Method | Route | Hành vi |
| --- | --- | --- |
| `POST` | `/api/v1/meetings` | Tạo meeting ở state `CREATED` bằng in-memory repository. |
| `GET` | `/api/v1/meetings/{meetingId}` | Đọc lifecycle status của meeting. |
| `DELETE` | `/api/v1/meetings/{meetingId}` | Xóa meeting, dữ liệu cascade và các object audio/export liên quan. |
| `POST` | `/api/v1/meetings/{meetingId}/process` | Nhận utterance đã normalize và candidate output, kiểm tra evidence, hydrate timestamp rồi chuyển meeting sang `VERIFIED_READY`. |
| `GET` | `/api/v1/meetings/{meetingId}/summary` | Trả về meeting output có version sau khi xử lý. |

Route này là contract/domain slice, không phải provider demo: `utterances` và candidate decision/action được cung cấp bởi test fixture. Docker Compose hiện dùng PostgreSQL và LocalStack S3; memory adapter vẫn được giữ cho test nhanh.

Chạy API test từ repository root:

```powershell
$env:PYTHONPATH = "services/api/src;services/worker/src"
python -m pytest services/api/tests services/worker/tests -q
```
