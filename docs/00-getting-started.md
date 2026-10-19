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
| Khung workspace Next.js | Implemented locally | Danh sách, tạo mới và chi tiết meeting dùng API; fixture chỉ giữ cho demo/test deterministic. |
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
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1
docker compose up -d --build
```

Script setup chỉ tạo `.env` từ `.env.example` khi `.env` chưa tồn tại, nên không ghi đè credential đã cấu hình.

Lệnh Compose trên khởi động toàn bộ stack local: `web`, `api`, `worker`, PostgreSQL/pgvector, Redis và LocalStack S3-compatible. Storage local expose tại `http://localhost:4566`; đây là endpoint tương thích S3 để thay thế MinIO trong development. Khi chạy API/web native bên ngoài Docker, giữ `S3_ENDPOINT=http://localhost:4566` trong `.env`.

Sau khi stack sẵn sàng, mở web tại `http://localhost:3000` và API docs tại `http://localhost:8000/docs`. Khi cần hot reload frontend, cài dependency bằng `pnpm install`, dừng service `web` bằng `docker compose stop web`, rồi chạy `pnpm dev:web` trên host.

Trong terminal khác, cài đặt và chạy API:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1
.\.venv\Scripts\Activate.ps1
python -m uvicorn main:app --app-dir services/api/src --reload --port 8000
```

Script setup tạo `.venv` ở thư mục gốc, hợp nhất dependency từ hai `pyproject.toml`, tạo
`models/asr/` và `models/ollama/`, cài dependency frontend bằng `pnpm` và không cài project
editable nên không sinh `egg-info` vào source tree. API và worker native dùng cùng
environment này; Docker vẫn giữ image/runtime riêng cho từng service.

`.env` ở thư mục gốc được nạp vì Uvicorn được khởi động từ repository root. Web shell có tại `http://localhost:3000`; tài liệu API có tại `http://localhost:8000/docs`.

Nếu cần debug worker native thay cho container worker, dùng terminal khác sau khi
Redis/PostgreSQL/LocalStack đang chạy:

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "services/worker/src"
celery -A celery_app:celery_app worker --loglevel=INFO --queues=meeting-processing,media-processing,speech-processing,llm-extraction,rag-indexing,exports
```

Model local không nằm trong `.venv`: ASR weight đặt dưới `models/asr/`; Ollama có
thể dùng `OLLAMA_MODELS` để đặt kho weight dưới `models/ollama/`. Tách package và
weight giúp tạo lại `.venv` mà không phải tải lại model.

### Route UI demo

Frontend hiện dùng API local cho danh sách, tạo mới, chi tiết, upload và pipeline. Fixture có type vẫn được giữ trong `apps/web/src/mocks/fixtures/` để test/demo deterministic và không phải nguồn dữ liệu chính của các route này:

```text
http://localhost:3000/meetings
http://localhost:3000/meetings/new
http://localhost:3000/meetings/mtg_sprint14_auth_hotfix
```

Demo bao gồm trang tổng quan, form tạo cuộc họp, danh sách cuộc họp đã lưu, tìm kiếm bản ghi, nghe lại theo từng đoạn, thanh phát ghi âm, tóm tắt, quyết định, việc cần làm và mục hỏi đáp. Fixture tại `apps/web/src/mocks/fixtures/` chỉ phục vụ test/demo deterministic; UI chính gọi API qua `apps/web/src/features/meetings/api.ts`.

Kiểm tra liveness và readiness:

```powershell
Invoke-RestMethod http://localhost:8000/api/health/live
Invoke-RestMethod http://localhost:8000/api/health/ready
```

Readiness có thể ở trạng thái `degraded` nếu dependency chưa sẵn sàng. API có durable adapter trong Compose, nhưng cấu hình native mặc định vẫn dùng in-memory repository/object storage để test nhanh.

## 5. Lệnh kiểm tra

```powershell
$env:PYTHONPATH = "services/api/src"
python -m pytest services/api/tests -q
$env:PYTHONPATH = "services/worker/src"
python -m pytest services/worker/tests -q
ruff check services/api/src services/api/tests services/worker/src services/worker/tests
pnpm typecheck
pnpm lint:web
pnpm build:web
docker compose config --quiet
```

Khi Docker stack đang chạy, smoke test live có thể chạy bằng:

```powershell
& ".\.venv\Scripts\python.exe" ".\scripts\e2e_smoke.py"
```

Smoke test bao phủ auth, meeting lifecycle, recording, evidence summary, transcript,
chat REST/SSE, action item, review, export, upload, event replay, WebSocket handshake
và xóa meeting.

Kiểm tra hiện tại đã pass `pnpm typecheck` và `pnpm lint:web`. Điều này xác nhận tính nhất quán type/lint của frontend local, chưa đồng nghĩa frontend đã production-ready vì authorization, observability và quality benchmark vẫn còn thiếu.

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
| HTTP request/response | `services/api/src/api` và module phụ trách dưới `modules/` |
| Lifecycle hoặc evidence rule | `services/api/src/domain` hoặc domain layer của module phụ trách |
| Media/ASR/diarization/RAG stage | `services/worker/src/pipelines/` |
| External SDK integration | `services/worker/src/providers/` |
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
