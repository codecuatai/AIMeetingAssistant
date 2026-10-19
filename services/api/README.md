# Dịch vụ API

API được thiết kế là business boundary stateless. API đã có authentication primitives, meeting lifecycle, review policy, evidence validation, object-storage adapter và WebSocket/SSE adapter. Register/login/me đã được bảo vệ bằng JWT; các meeting route hiện vẫn là local MVP route và chưa áp dụng đầy đủ actor/organization authorization. Native mặc định dùng in-memory repository; Docker Compose có thể bật PostgreSQL và LocalStack S3 adapter.

## Chạy local

```powershell
# Chạy từ repository root để tạo environment dùng chung và nạp .env ở thư mục gốc.
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1
.\services\api\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "services/api/src"
python -m uvicorn main:app --app-dir services/api/src --reload --port 8000
```

Baseline hiện tại cung cấp liveness và readiness; readiness phản ánh dependency cấu hình thực tế. Domain module và infrastructure port đã có để thêm endpoint mà không đặt provider logic vào route handler.

## Local vertical slice đã triển khai

Các meeting route được giữ nhỏ nhưng có thể chạy được:

| Method | Route | Hành vi |
| --- | --- | --- |
| `POST` | `/api/v1/meetings` | Tạo meeting ở state `CREATED` bằng in-memory repository. |
| `GET` | `/api/v1/meetings/{meetingId}` | Đọc lifecycle status của meeting. |
| `DELETE` | `/api/v1/meetings/{meetingId}` | Xóa meeting, dữ liệu cascade và các object audio/export liên quan. |
| `POST` | `/api/v1/meetings/{meetingId}/process` | Nhận utterance đã normalize và candidate output, kiểm tra evidence, hydrate timestamp rồi chuyển meeting sang `VERIFIED_READY`. |
| `GET` | `/api/v1/meetings/{meetingId}/summary` | Trả về meeting output có version sau khi xử lý. |

Route này là contract/domain slice, không phải provider demo: `utterances` và candidate decision/action được cung cấp bởi test fixture. Docker Compose dùng PostgreSQL và LocalStack S3; memory adapter vẫn được giữ cho test nhanh và native local.

Chạy API test từ repository root:

```powershell
$env:PYTHONPATH = "services/api/src"
python -m pytest services/api/tests -q
```
