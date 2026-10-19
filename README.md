# AI Meeting Assistant

> Baseline kỹ thuật và MVP chạy local cho trợ lý họp tiếng Việt dựa trên bằng chứng.

**Trạng thái dự án:** backend MVP end-to-end đang phát triển. Repository chạy được local với API, PostgreSQL, Redis, Celery, LocalStack S3 và worker AI fallback; provider model production vẫn cần credential/evaluation riêng.

Đây là monorepo baseline theo định hướng production cho trợ lý họp kỹ thuật tiếng Việt, hỗ trợ thu âm realtime, audit sau cuộc họp ở chế độ offline, biên bản dựa trên bằng chứng và quy trình human-in-the-loop.

Repository chuyển đặc tả nguồn `docs/source/AI_Meeting_Assistant_v3.docx` thành một baseline kỹ thuật có thể chạy được. Bản Markdown chuẩn để cập nhật nằm trong `docs/01-product/master-prd.md`. Sản phẩm bắt đầu dưới dạng modular monolith kết hợp boundary worker bất đồng bộ. Cách này giúp một team nhỏ vận hành được bản phát hành đầu tiên, đồng thời giữ các ranh giới rõ ràng để tách service về sau.

Điểm cần phân biệt được ghi rõ trong toàn bộ repository: interface và bộ xử lý deterministic được triển khai trước, còn provider AI bên ngoài và hạ tầng production được bổ sung phía sau các adapter. README này không coi provider đã kết nối chỉ vì port tương ứng đã tồn tại.

## Định hướng sản phẩm

- Nhận bản ghi từ microphone và system audio trên trình duyệt, hoặc media upload offline tối đa 200 MB.
- Tạo transcript tiếng Việt cho lời nói IT code-switching, có speaker diarization và voice sample tạm thời để con người gán nhãn.
- Tạo biên bản, quyết định và Agile action item theo hướng thận trọng.
- Bắt buộc mỗi item được tạo phải trỏ tới source alias như `[s2]` và loại claim không có bằng chứng trước khi đưa lên UI.
- Tách quyết định chưa chốt khỏi quyết định FINAL và hiển thị rõ công việc chưa được giao.
- Cho phép mọi evidence reference seek tới audio player và highlight utterance gốc.

## Những gì đã chạy được

| Khả năng | Mức trạng thái | Ý nghĩa thực tế |
| --- | --- | --- |
| Khung workspace họp bằng Next.js | Implemented locally | Danh sách, tạo mới và chi tiết meeting dùng API; fixture chỉ giữ cho demo/test deterministic. |
| Health endpoint bằng FastAPI | Verified locally | Có liveness/readiness route và test liên quan. |
| Luồng create/process/get-summary cho meeting | Verified locally | Có vertical slice với in-memory repository. |
| Evidence validation và hydrate timestamp | Verified | Có test source/quote/timestamp và JSON Schema. |
| Worker pipeline, checkpoint và provider adapters | Partial | Có local path và PostgreSQL checkpoint; chưa phải full production integration. |
| Upload, storage, transcript, summary, review, chat, realtime và export | Partial | Có backend MVP; các route vẫn có giới hạn auth/provider/quality. |
| ASR/diarization model cloud/GPU và embedding production | Prototype / Partial | Có adapter/fallback; cần credential, model pinning và benchmark. |
| Đăng ký/đăng nhập/JWT và PostgreSQL/S3 adapter | Partial | Primitive và adapter đã test; cần harden và bật policy production. |
| Authentication trên toàn bộ meeting route và tenant isolation | Planned / incomplete | Chưa có guard đầy đủ theo actor/organization. |

## Bản đồ repository

```text
apps/web/              lớp presentation bằng Next.js 15
services/api/          HTTP boundary FastAPI, domain rule deterministic và realtime adapter theo kế hoạch
services/worker/       orchestration Celery cho job media, ASR, diarization và extraction
packages/contracts/    JSON Schema có version và contract type TypeScript
.venv/                 Python virtual environment dùng chung cho local development
models/                model weight local, bị ignore khỏi Git
infra/                 dependency local PostgreSQL/pgvector, Redis và S3-compatible storage
docs/                  tài liệu product, kiến trúc, API, data, vận hành và research
```

## Bắt đầu nhanh

Điều kiện cần: Node.js 22+, pnpm 9+, Python 3.12+ và Docker Desktop. FFmpeg và GPU chỉ cần khi triển khai media/model adapter thật.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1
docker compose up -d --build
```

Script setup chỉ tạo `.env` từ `.env.example` khi `.env` chưa tồn tại, nên không ghi đè credential đã cấu hình.

Sau khi Compose báo các container `healthy`/`Up`, mở web app tại `http://localhost:3000`, API tại `http://localhost:8000/docs` và S3-compatible storage tại `http://localhost:4566`.

Nếu cần hot reload khi phát triển frontend, dùng chế độ native thay cho service `web` trong Compose:

```powershell
pnpm install
pnpm dev:web
```

Trong trường hợp đó, dừng riêng container web bằng `docker compose stop web`; API, worker và infrastructure vẫn có thể chạy bằng Docker.

Nếu cần chạy API native để debug, vẫn chạy từ thư mục gốc repository trong terminal thứ hai:

```powershell
# Chạy một lần sau khi clone, hoặc chạy lại khi pyproject/package-lock thay đổi
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1

.\.venv\Scripts\Activate.ps1
python -m uvicorn main:app --app-dir services/api/src --reload --port 8000
```

Local development dùng một virtual environment chung tại `.venv/`. Model weight
được giữ ở `models/asr/` và `models/ollama/`; các thư mục này đã được ignore để
không commit file lớn lên Git. Ollama vẫn là runtime riêng, còn `.venv` chứa package
Python và adapter local.

API cung cấp `/api/health/live`, `/api/health/ready` và `/docs`. Web app chạy tại `http://localhost:3000`.

Lệnh `docker compose up -d --build` khởi động toàn bộ local stack gồm web, API, Celery worker, PostgreSQL/pgvector, Redis và LocalStack S3-compatible. LocalStack được dùng thay cho MinIO trong môi trường phát triển vì image MinIO không còn pull ổn định từ registry Docker Hub hiện tại; adapter production vẫn giữ chuẩn S3/MinIO-compatible.

### Route UI demo

Frontend hiện dùng API local cho danh sách, tạo mới, chi tiết, upload và pipeline. Fixture có type vẫn được giữ trong `apps/web/src/mocks/fixtures/` để test/demo deterministic và không phải nguồn dữ liệu chính của các route này:

```text
http://localhost:3000/meetings
http://localhost:3000/meetings/new
http://localhost:3000/meetings/mtg_sprint14_auth_hotfix
```

Demo bao gồm trang tổng quan, form tạo cuộc họp, danh sách cuộc họp đã lưu, tìm kiếm bản ghi, nghe lại theo từng đoạn, thanh phát ghi âm, tóm tắt, quyết định, việc cần làm và mục hỏi đáp. Fixture tại `apps/web/src/mocks/fixtures/` chỉ phục vụ test/demo deterministic; UI chính gọi API qua `apps/web/src/features/meetings/api.ts`.

Đọc [docs/00-getting-started.md](docs/00-getting-started.md) để xem đầy đủ quy trình onboarding và hướng xử lý lỗi.

### Chạy local vertical slice đã triển khai

Slice có thể chạy đầu tiên sử dụng in-memory repository và candidate input deterministic. Slice này dùng để kiểm tra contract và domain; không giả định rằng ASR hoặc LLM provider thật đang chạy.

```powershell
$env:PYTHONPATH = "services/api/src"
python -m pytest services/api/tests -q
$env:PYTHONPATH = "services/worker/src"
python -m pytest services/worker/tests -q
```

Khi API đang chạy, tạo và xử lý meeting qua:

```text
POST /api/v1/meetings
POST /api/v1/meetings/{meetingId}/process
GET  /api/v1/meetings/{meetingId}/summary
```

Request fixture có thể tái sử dụng là [sprint14_process.json](services/api/tests/fixtures/sprint14_process.json). API chỉ trả về decision/action item đã được kiểm tra evidence và đặt candidate bị từ chối vào `rejectedItems`.

## Quy tắc kỹ thuật

1. Nguồn sự thật chuẩn cho meeting output được tạo ra là contract có version tại `packages/contracts/json/meeting-output.schema.json`.
2. Không bao giờ tin trực tiếp output của LLM. Output phải qua kiểm tra evidence, đối chiếu quote và hydrate timestamp từ backend.
3. Gợi ý AI giữ ở trạng thái `PROPOSED` cho tới khi con người xác nhận. Không tự động tạo ticket bên ngoài.
4. Audio gốc và voice sample là private asset có retention policy rõ ràng; speaker embedding không bao giờ được lưu như cơ sở dữ liệu identity toàn cục.
5. Code realtime nhạy với latency và phải tách khỏi batch job nặng. Tác vụ nặng thuộc worker queue.
6. Mọi feature production phải có unit, integration và acceptance coverage liên kết với requirement hoặc business rule ID.

## Tài liệu

Bắt đầu với [docs/00-getting-started.md](docs/00-getting-started.md) để chạy dự án; nếu đọc theo góc nhìn nghiệp vụ, bắt đầu với [docs/01-product/business-overview.md](docs/01-product/business-overview.md). Sau đó dùng [docs/README.md](docs/README.md) để chọn tài liệu phù hợp với vai trò. Chỉ mục tài liệu ánh xạ đủ 14 phần của Master PRD và có các file phân tích riêng trong [docs/features/](docs/features/) cho từng tính năng cụ thể.

## Đóng góp và vệ sinh dự án

Đọc [CONTRIBUTING.md](CONTRIBUTING.md) trước khi tạo thay đổi. Không commit `.env`, credential, bản ghi của khách hàng, voice sample hoặc transcript gốc. Mọi thay đổi hành vi phải cập nhật test, contract và tài liệu phụ trách.

## Trạng thái baseline hiện tại

Repository hiện có backend MVP end-to-end: meeting lifecycle, PostgreSQL adapter, object storage, upload policy, transcript/evidence verification, review, action update, NoteChat citation, SSE/WebSocket event, export và Celery worker pipeline. Worker local đã chạy FFmpeg, waveform/VAD, Faster-Whisper local (mặc định `small` INT8), Groq/OpenAI-compatible hoặc sidecar ASR, diarization năng lượng, grounding verifier, hashing embedding, pgvector indexing và Markdown/JSON/PDF renderer. JWT register/login/me đã có, nhưng meeting route chưa áp dụng đầy đủ actor/organization authorization. Soniox streaming, Pyannote, dịch thuật Qwen, voice-sample HITL, benchmark quality và cross-instance event fan-out vẫn là phần cần triển khai/evaluation riêng. Xem [technology-stack.md](docs/02-architecture/technology-stack.md) để đọc ma trận triển khai.

## License

Repository hiện chưa chọn license open source. Trước khi công khai hoặc nhận đóng góp bên ngoài, chủ dự án phải thêm license và quy định chính sách cho PRD nguồn, dataset, bản ghi và credential của model/provider.
