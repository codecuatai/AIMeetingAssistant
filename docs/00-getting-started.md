# Bắt đầu với dự án

Trang này là con đường ngắn nhất từ một checkout mới tới vòng lặp phát triển local đã được kiểm tra.

## 1. Repository này là gì

AI Meeting Assistant là trợ lý họp kỹ thuật tiếng Việt, được thiết kế cho hai chế độ:

- thu realtime và cập nhật transcript provisional;
- audit sau cuộc họp với biên bản, quyết định và action item dựa trên bằng chứng.

Repository hiện cung cấp local MVP slice deterministic xoay quanh meeting lifecycle và evidence verification. Provider boundary cho media, ASR, diarization, LLM và RAG đã có, nhưng adapter/port không đồng nghĩa provider đã được benchmark hoặc production-ready.

## 2. Trạng thái hiện tại

| Khu vực | Mức trạng thái | Ý nghĩa thực tế |
| --- | --- | --- |
| Khung workspace Next.js | Implemented locally | Có UI chạy được; một số route vẫn dùng mock fixture. |
| Health và meeting vertical slice bằng FastAPI | Verified locally | Có test API cho lifecycle/evidence slice. |
| Evidence validation và contract serialization | Verified | Có test source ID, quote, timestamp và output schema. |
| Celery task, checkpoint và pipeline boundary | Implemented locally | Có Celery chain và PostgreSQL state store; cần kiểm tra integration khi chạy đầy đủ stack. |
| PostgreSQL/Redis/S3-compatible storage | Partial | Compose dùng adapter bền; native `.env` mặc định API dùng memory. |
| FFmpeg, ASR, diarization, LLM và RAG | Prototype / Partial | Có local/provider-compatible path; chưa có benchmark chất lượng production. |
| Đăng ký/đăng nhập/JWT | Verified locally | Register/login/me có test; đây chưa phải authorization đầy đủ cho meeting. |
| Tenant authorization trên meeting resource | Planned / incomplete | Meeting routes hiện chưa bắt buộc JWT và chưa lọc đầy đủ theo organization. |

## 3. Điều kiện cần

- Node.js 22 trở lên;
- pnpm 9 trở lên;
- Python 3.12 trở lên;
- Docker Desktop;
- FFmpeg chỉ cần khi triển khai xử lý media thật.

GPU và credential AI bên ngoài không bắt buộc đối với bộ test deterministic.

## 4. Thiết lập local

Chạy các lệnh sau từ thư mục gốc repository:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

Lệnh Compose trên khởi động toàn bộ stack local: `web`, `api`, `worker`, PostgreSQL/pgvector, Redis và LocalStack S3-compatible. Storage local expose tại `http://localhost:4566`; đây là endpoint tương thích S3 để thay thế MinIO trong development. Khi chạy API/web native bên ngoài Docker, giữ `S3_ENDPOINT=http://localhost:4566` trong `.env`.

Sau khi stack sẵn sàng, mở web tại `http://localhost:3000` và API docs tại `http://localhost:8000/docs`. Khi cần hot reload frontend, cài dependency bằng `pnpm install`, dừng service `web` bằng `docker compose stop web`, rồi chạy `pnpm dev:web` trên host.

Trong terminal khác, cài đặt và chạy API:

```powershell
python -m venv services/api/.venv
.\services\api\.venv\Scripts\Activate.ps1
python -m pip install -e "services/api[dev]"
python -m uvicorn app.main:app --app-dir services/api/src --reload --port 8000
```

`.env` ở thư mục gốc được nạp vì Uvicorn được khởi động từ repository root. Web shell có tại `http://localhost:3000`; tài liệu API có tại `http://localhost:8000/docs`.

### Route UI demo

Frontend hiện dùng mock repository có type để review trực quan luồng sản phẩm trước khi kết nối persistence/API đầy đủ:

```text
http://localhost:3000/meetings
http://localhost:3000/meetings/new
http://localhost:3000/meetings/mtg_sprint14_auth_hotfix
```

Demo bao gồm trang tổng quan, form tạo cuộc họp, danh sách cuộc họp đã lưu, tìm kiếm bản ghi, nghe lại theo từng đoạn, thanh phát ghi âm, tóm tắt, quyết định, việc cần làm và mục hỏi đáp. Dữ liệu demo nằm tại `apps/web/src/mocks/fixtures/` và được truy cập qua repository interface thay vì gọi trực tiếp từ UI component.

Kiểm tra liveness và readiness:

```powershell
Invoke-RestMethod http://localhost:8000/api/health/live
Invoke-RestMethod http://localhost:8000/api/health/ready
```

Readiness có thể ở trạng thái `degraded` nếu dependency chưa sẵn sàng. API có durable adapter trong Compose, nhưng cấu hình native mặc định vẫn dùng in-memory repository/object storage để test nhanh.

## 5. Lệnh kiểm tra

```powershell
$env:PYTHONPATH = "services/api/src;services/worker/src"
python -m pytest services/api/tests services/worker/tests -q
ruff check services/api/src services/api/tests services/worker/src services/worker/tests
pnpm typecheck
pnpm lint:web
pnpm build:web
docker compose config --quiet
```

Baseline hiện tại vẫn còn lỗi TypeScript typed-route tại `apps/web/src/app/login/page.tsx` và `apps/web/src/app/register/page.tsx`; vì vậy không ghi frontend là release-ready chỉ vì lint đã pass.

## 6. Chạy thử local vertical slice

![Môi trường phát triển Local và luồng Vertical Slice Deterministic](asset/local-vertical-slice-flow.png)

Luồng API là:

```text
POST /api/v1/meetings
POST /api/v1/meetings/{meetingId}/process
GET  /api/v1/meetings/{meetingId}/summary
```

Candidate input có thể tái sử dụng là [`sprint14_process.json`](../services/api/tests/fixtures/sprint14_process.json). Luồng này kiểm tra source ID và quote, hydrate timestamp từ transcript evidence, gắn cờ action chưa được giao và từ chối candidate không được hỗ trợ.

Đây không phải demo provider giả: fixture cung cấp utterance đã normalize và kết quả extraction candidate để domain contract được kiểm tra độc lập với credential model.

## 7. Nên thay đổi ở đâu

| Loại thay đổi | Bắt đầu tại |
| --- | --- |
| HTTP request/response | `services/api/src/app/api` và module phụ trách dưới `modules/` |
| Lifecycle hoặc evidence rule | `services/api/src/app/domain` hoặc domain layer của module phụ trách |
| Media/ASR/diarization/RAG stage | `services/worker/src/worker/pipelines/` |
| External SDK integration | `services/worker/src/worker/providers/` |
| Browser feature | `apps/web/src/features/` |
| Cross-language payload | `packages/contracts/` |
| Thay đổi database | `infra/postgres/migrations/` cùng repository/integration test |
| Quyết định kiến trúc | `adr/` |

## 8. Đọc tiếp

1. [`business-overview.md`](01-product/business-overview.md) nếu cần hiểu sản phẩm trước khi đọc kỹ thuật;
2. [`technology-stack.md`](02-architecture/technology-stack.md) để hiểu ownership và trạng thái triển khai;
3. [`codebase-guide.md`](02-architecture/codebase-guide.md) để hiểu quy tắc dependency;
4. [`system-architecture.md`](02-architecture/system-architecture.md) để hiểu hành vi runtime và pipeline;
5. [`api-contract.md`](04-api/api-contract.md) để hiểu wire contract;
6. [`CONTRIBUTING.md`](../CONTRIBUTING.md) để hiểu quy trình phát triển và review.
