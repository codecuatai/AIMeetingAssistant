# Bắt đầu với dự án

Trang này là hướng dẫn đầy đủ để **chạy và phát triển local bằng dữ liệu thử**. [README repository](../README.md) có lệnh chạy nhanh; các bước bên dưới giải thích cấu hình, cách kiểm tra, chạy native và xử lý lỗi. Mặc định `AI_MODE=auto` ưu tiên API và tự chạy tiếp bằng local khi bước batch hết quota (HTTP 429/402), không cần thao tác chuyển mode. Phiên Gemini Live đang ghi không có fallback local tức thì. Mục 4 hướng dẫn chọn `local` để chỉ chạy model trên máy. Xem [cấu hình `AI_MODE`](07-operations/ai-mode-configuration.md) và [tra cứu biến môi trường](07-operations/environment-reference.md) khi cần tùy chỉnh. Bản triển khai cho dữ liệu thật còn thiếu các điều kiện trong [hướng dẫn tự host](07-operations/self-hosted-deployment.md).

**Đi thẳng đến phần cần đọc:** [điều kiện cần](#3-điều-kiện-cần-và-những-gì-clone-repo-không-mang-theo) · [chạy Docker](#4-chạy-toàn-bộ-dự-án-với-asr-và-llm-local) · [xử lý lỗi](#44-khi-có-lỗi) · [chạy native](#45-cách-chạy-khác-cho-phát-triển) · [kiểm tra](#5-lệnh-kiểm-tra) · [vị trí sửa code](#7-nên-thay-đổi-ở-đâu).

## 1. Repository này là gì

AI Meeting Assistant là trợ lý họp kỹ thuật tiếng Việt, hỗ trợ hai đường làm việc:

- ghi âm với PCM streaming v2 khi Gemini Live khả dụng; nếu không, UI dùng preview WebM theo đoạn khoảng 8 giây. Upload file có preview trong lúc batch xử lý;
- audit sau cuộc họp với biên bản, quyết định và action item dựa trên transcript chính thức.

Player audio gốc tiếp tục phát khi chuyển tab; mỗi artifact ở bước xử lý có player riêng và phát nguồn này sẽ tự dừng nguồn khác. Xem [quy trình audio và preview](features/audio-processing-flow.md) để hiểu giới hạn preview.

Repository hiện cung cấp local MVP slice deterministic xoay quanh meeting lifecycle và evidence verification. Provider boundary cho media, ASR, diarization, LLM và RAG đã có, nhưng adapter/port không đồng nghĩa provider đã được benchmark hoặc production-ready.

## 2. Trạng thái hiện tại

| Khu vực                                       | Mức trạng thái                        | Ý nghĩa thực tế                                                                                                                                                              |
| --------------------------------------------- | ------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Khung workspace Next.js                       | Implemented locally                   | Danh sách, tạo mới và chi tiết meeting dùng API; fixture chỉ giữ cho demo/test deterministic.                                                                                |
| Health và meeting vertical slice bằng FastAPI | Verified locally                      | Có test API cho lifecycle/evidence slice.                                                                                                                                    |
| Evidence validation và contract serialization | Verified cho API vertical slice       | Có test source ID, quote, timestamp và output schema; worker verifier còn thiếu kiểm tra mọi source ID.                                                                      |
| Celery task, checkpoint và pipeline boundary  | Implemented locally                   | Có Celery chain và PostgreSQL state store; cần kiểm tra integration khi chạy đầy đủ stack.                                                                                   |
| PostgreSQL/Redis/S3-compatible storage        | Partial                               | Compose dùng adapter bền; native `.env` mặc định API dùng memory.                                                                                                            |
| FFmpeg, ASR, diarization, LLM và RAG          | Prototype / Partial                   | Có local/provider-compatible path; chưa có benchmark chất lượng production.                                                                                                  |
| AI auto và sửa nhãn người nói                 | Verified locally trong phạm vi đã thử | API trước, quota fallback local; tự đối chiếu nhãn ngắn và gộp tay theo revision. [Báo cáo 29/10](report/ai-auto-and-speaker-corrections-2026-10-29.md) ghi E2E và giới hạn. |
| Đăng ký/đăng nhập/JWT                         | Verified locally                      | Register/login/me có test; đây chưa phải authorization đầy đủ cho meeting.                                                                                                   |
| Tenant authorization trên meeting resource    | Planned / incomplete                  | Meeting routes hiện chưa bắt buộc JWT và chưa lọc đầy đủ theo organization.                                                                                                  |

## 3. Điều kiện cần và những gì clone repo không mang theo

Để chạy **toàn bộ ứng dụng bằng Docker trên Windows**, cần Git, Docker Desktop với Docker Compose và Ollama cài trên máy host. Docker phải có đủ dung lượng cho image, database, audio và model; CPU có thể chạy model local nhưng xử lý sẽ chậm hơn GPU. Cần kết nối mạng cho lần tải Docker image, Ollama model và Faster-Whisper model đầu tiên. Node.js 22+, pnpm 9+ và Python 3.12+ chỉ cần khi chạy/test service trực tiếp trên host hoặc dùng `scripts/setup-local.ps1`; Docker image tự cài dependency của từng service. FFmpeg đã nằm trong image worker; chạy worker native thì phải cài FFmpeg trên host.

Bản clone từ Git **không có model weights, không cài Ollama và không tự `ollama pull`**. `.env` cũng bị ignore khỏi Git. `.env.example` chọn Ollama local với `qwen3:4b-instruct`; cần cài Ollama và tải model này trên mỗi máy. Các thư mục `models/asr/` và `models/ollama/` không làm model xuất hiện tự động. Ollama mặc định lưu model trong kho riêng của nó; chỉ dùng `models/ollama/` nếu đã cấu hình `OLLAMA_MODELS` cho runtime Ollama trước khi tải model. ASR Faster-Whisper `large-v3-turbo` sẽ tải vào `models/asr/` ở lần xử lý đầu, hoặc có thể tải trước theo bước 4.3.

| Hoạt động                                                                   | Kết nối bên ngoài                                                          | Có gửi dữ liệu cuộc họp không?                                                               |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `docker compose up -d --build` lần đầu                                      | Docker registry cho image nền/service; PyPI và npm registry cho dependency | Không phải bước trích xuất cuộc họp.                                                         |
| Tải Faster-Whisper `large-v3-turbo` lần đầu                                 | Hugging Face                                                               | Tải weights; audio không được gửi tới Hugging Face bởi adapter local.                        |
| Tải PhoWhisper-large CTranslate2 lần đầu (nếu chọn trong `ASR_LOCAL_MODEL`) | Hugging Face                                                               | Tải weights; audio không được gửi tới Hugging Face bởi adapter local.                        |
| `ollama pull qwen3:4b-instruct`                                             | Ollama model registry                                                      | Tải weights; lệnh này không gửi transcript.                                                  |
| Worker trích xuất với `AI_MODE=api_key` và Gemini                           | Gemini API                                                                 | **Có gửi nội dung transcript dùng cho trích xuất.**                                          |
| Worker trích xuất với `LLM_LOCAL_PROVIDER=ollama` và URL Ollama local       | Ollama trên máy host                                                       | Xử lý trong máy; cấu hình phát triển hiện chưa áp dụng chính sách chặn mọi kết nối ra ngoài. |

Vì vậy, “model local” và “hoàn toàn offline” là hai mức khác nhau. Muốn vận hành không có kết nối ra ngoài cần chuẩn bị sẵn image, package, weights, kiểm soát egress và xác minh toàn bộ dependency trước khi chạy; hướng dẫn này chưa triển khai chế độ đó.

## 4. Chạy toàn bộ dự án với ASR và LLM local

Các lệnh dưới đây dành cho **PowerShell tại thư mục gốc repo**. Nếu chưa có checkout, clone repo trước (cần quyền truy cập nếu repository là private):

```powershell
git clone https://github.com/codecuatai/AIMeetingAssistant.git
Set-Location .\AIMeetingAssistant
```

Không cần chạy `setup-local.ps1` nếu chỉ dùng Docker.

### 4.1. Tạo cấu hình cá nhân

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Lệnh trên giữ nguyên `.env` có sẵn. Trong `.env`, thay các dòng LLM bằng cấu hình sau; giữ ASR local như ví dụ:

File mẫu còn có `JWT_SECRET`, `POSTGRES_PASSWORD`, URL web/API/S3 và thông tin LocalStack để chuẩn bị đổi theo môi trường triển khai. Khi chạy local có thể dùng giá trị mẫu; trước khi chuyển máy hoặc tên miền, thay chúng theo [hướng dẫn triển khai](07-operations/self-hosted-deployment.md). Đổi `POSTGRES_PASSWORD` sau khi volume đã khởi tạo cần đổi mật khẩu ngay trong PostgreSQL; đổi `NEXT_PUBLIC_API_BASE_URL` cần build lại web.

```dotenv
AI_MODE=local
ASR_LOCAL_MODEL=large-v3-turbo
LLM_LOCAL_PROVIDER=ollama
LLM_LOCAL_BASE_URL=http://host.docker.internal:11434/v1
LLM_LOCAL_API_KEY=ollama
LLM_LOCAL_MODEL=qwen3:4b-instruct
```

`host.docker.internal` là địa chỉ từ container API/worker tới Ollama trên máy host. `LLM_LOCAL_API_KEY=ollama` là giá trị giả vì adapter hiện yêu cầu chuỗi không rỗng; nó không phải credential cloud. Compose và worker native đều đọc `LLM_LOCAL_MODEL`. ASR dùng Faster-Whisper local nên `.env` không cần key Groq hay URL ASR cloud.

ASR mặc định là `ASR_LOCAL_PROVIDER=faster_whisper` và `ASR_LOCAL_MODEL=large-v3-turbo`. Muốn thử PhoWhisper-large, đổi dòng model trong `.env` thành:

```dotenv
ASR_LOCAL_MODEL=kiendt/PhoWhisper-large-ct2
```

Đây là bản CTranslate2 cộng đồng chuyển đổi từ [`vinai/PhoWhisper-large`](https://huggingface.co/vinai/PhoWhisper-large), dùng trực tiếp được với Faster-Whisper. Giữ `ASR_LOCAL_COMPUTE_TYPE=int8` để chạy lượng tử hóa INT8. `.env` và model weights đều không commit lên Git; mỗi người clone repo tự chọn model và máy của họ tải/cache weights riêng dưới `models/asr/`.

Nếu chạy worker native thay vì trong Docker, đổi `LLM_LOCAL_BASE_URL` thành `http://localhost:11434/v1`; trước khi quay lại Docker, đổi về `host.docker.internal`. `.env` chỉ là cấu hình local, không commit file này hoặc API key thật.

### 4.2. Chuẩn bị Ollama trên máy host

Cài Ollama riêng theo hệ điều hành của máy. **Trước khi tải model**, nếu muốn weights Ollama nằm trong thư mục repo trên máy host, đặt biến môi trường của người dùng Windows:

```powershell
$modelsDir = (Resolve-Path .\models\ollama).Path
[Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $modelsDir, 'User')
$env:OLLAMA_MODELS = $modelsDir
```

Nếu không đặt `OLLAMA_MODELS`, Ollama dùng kho mặc định của nó ngoài repo. Sau khi đổi biến, thoát hẳn và khởi động lại ứng dụng Ollama. Model đã tải ở kho cũ **không tự di chuyển**. Thư mục `models/ollama/` vẫn bị `.gitignore` bỏ qua, nên clone từ Git không mang theo weights; xem [models/README.md](../models/README.md). Đây là lựa chọn nơi lưu dữ liệu của Ollama trên host, không có nghĩa Ollama đã chạy trong Docker. Compose hiện chưa có service Ollama.

Trên Windows, mở ứng dụng Ollama **hoặc** chạy `ollama serve` nếu chưa có server; không chạy thêm `ollama serve` khi ứng dụng đã chiếm cổng 11434. Trong terminal mới:

```powershell
ollama pull qwen3:4b-instruct
ollama list
Invoke-RestMethod http://localhost:11434/api/tags
```

`ollama list` phải có đúng tên model trong `.env`. Model được tải xuống máy của **người clone**, không lấy từ repo của người tạo. Có thể dùng model khác, nhưng phải sửa hai biến tên model và kiểm tra model đó trả được JSON cho yêu cầu trích xuất. Adapter gửi `response_format: {"type":"json_object"}` tới endpoint `/v1/chat/completions`; chất lượng trích xuất của model local hiện chưa được benchmark.

### 4.3. Khởi động và kiểm tra kết nối

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8000/api/health/live
Invoke-RestMethod http://localhost:8000/api/health/ready
docker compose exec worker python -c "from core.config import settings; from faster_whisper.utils import download_model; print(download_model(settings.asr_model, cache_dir=settings.asr_model_dir))"
docker compose exec worker python -c "import json,urllib.request; d=json.load(urllib.request.urlopen('http://host.docker.internal:11434/api/tags',timeout=5)); print([m['name'] for m in d['models']])"
```

Lệnh tải ASR nạp đúng model đã chọn trong `.env` vào volume bind `models/asr/` **trước** khi có audio; chạy lại sẽ dùng cache đã có. Lệnh cuối phải liệt kê `qwen3:4b-instruct`: nó kiểm tra **từ worker container** tới Ollama, điều mà `ollama list` trên host không kiểm tra được. Health của API kiểm tra process, PostgreSQL và Redis; kiểm tra object storage hiện chỉ xác nhận adapter đã cấu hình, chưa thử thao tác S3. Health cũng chưa chứng minh ASR hay LLM đã tạo kết quả tốt trên audio. Compose khởi động `web`, `api`, `worker`, PostgreSQL/pgvector, Redis và LocalStack S3-compatible; **Ollama không nằm trong Compose**. Compose cấp PostgreSQL/S3 cho các container. Storage local có endpoint `http://localhost:4566`.

Mở `http://localhost:3000/meetings/new` để tạo cuộc họp, upload audio/video hoặc ghi âm trong trình duyệt. Với key Gemini và `REALTIME_ASR_ENABLED=true`, UI gửi PCM 100 ms tới Gemini Live; chữ tạm/chốt hiện ngay trong tab `ASR / Bản ghi` và phần phụ đề ở tab `Ghi âm`. Nếu streaming không khả dụng, UI báo và dùng preview WebM theo đoạn khoảng 8 giây. Khi dừng, bản ghi đầy đủ được upload; worker chỉ dùng lại transcript v2 đã chốt và đủ coverage, còn các phiên khác được nhận dạng lại từ file. Speaker và các bước hậu xử lý vẫn chạy sau khi dừng. Thanh phát bên dưới giữ audio đang nghe khi chuyển các tab của cuộc họp. Xem `http://localhost:3000/meetings` để vào cuộc họp đã lưu và bản tóm tắt. API docs nằm tại `http://localhost:8000/docs`. Nếu bỏ qua bước tải ASR trước, lần xử lý file bằng Faster-Whisper đầu tiên sẽ tải model đang chọn trong `.env` vào `models/asr/`. Có thể theo dõi worker bằng:

```powershell
docker compose logs -f worker
```

Sau khi kiểm tra, nhấn `Ctrl+C` để ngừng xem log; worker vẫn chạy. Dừng stack bằng `docker compose down` (giữ database và storage volume). Dừng Ollama riêng nếu muốn. Không dùng `docker compose down -v` nếu cần giữ dữ liệu local.

### 4.4. Khi có lỗi

| Triệu chứng                                                           | Kiểm tra và xử lý                                                                                                                                                                                                                                                                                                            |
| --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `docker compose ps` không có đủ service hoặc API readiness `degraded` | Xem `docker compose logs --tail=100 api worker postgres redis storage`; chờ dependency khởi động xong và kiểm tra cổng 3000, 8000, 5432, 6379, 4566 có bị ứng dụng khác chiếm không.                                                                                                                                         |
| Worker báo không kết nối được Ollama                                  | Xác nhận Ollama đang chạy bằng `/api/tags` trên host, rồi chạy lại lệnh kiểm tra `docker compose exec worker ...` ở trên. Kiểm tra `LLM_LOCAL_BASE_URL` là `host.docker.internal:11434/v1` trong Docker, không phải `localhost`; trên Windows, Docker Desktop phải truy cập được dịch vụ host.                               |
| Worker báo `model not found` hoặc JSON lỗi                            | So khớp `ollama list` với `LLM_LOCAL_MODEL`; kiểm tra model hỗ trợ JSON output và xem `docker compose logs worker`.                                                                                                                                                                                                          |
| Bước AI tóm tắt báo `timed out`                                       | Model local chưa trả lời trước giới hạn thời gian. Kiểm tra `ollama ps` và log worker; cấu hình `LLM_REQUEST_TIMEOUT_SECONDS` (mặc định 300 giây) trong `.env`, rồi tạo lại worker bằng `docker compose up -d --build worker` và bấm **Tóm tắt lại**. Transcript dài hoặc máy thiếu tài nguyên có thể cần thời gian lớn hơn. |
| ASR lỗi khi tải model hoặc không ghi được vào cache                   | Kiểm tra mạng ở lần chạy đầu, dung lượng đĩa, thư mục `models/asr/` và log worker. Model không được đóng gói trong repo/image.                                                                                                                                                                                               |
| UI mở được nhưng không có bản tóm tắt                                 | Kiểm tra đã upload/ghi âm và dispatch pipeline; xem `docker compose logs worker`, sau đó xác nhận cả ASR và LLM đã sẵn sàng. Trang `/api/health/ready` tự nó chưa kiểm tra model.                                                                                                                                            |

### 4.5. Cách chạy khác cho phát triển

Muốn chuyển toàn bộ AI sang Gemini API, điền `GEMINI_API_KEYS` hoặc `GEMINI_API_KEY` trong `.env` và đặt `AI_MODE=api_key`. File mẫu đã chọn provider và model Gemini cho ASR, diarization và LLM; xem [hướng dẫn cấu hình `AI_MODE`](07-operations/ai-mode-configuration.md) trước khi chuyển. Nếu chỉ test logic offline, `LLM_LOCAL_PROVIDER=heuristic` trong `AI_MODE=local` dùng quy tắc, không phải model ngôn ngữ.

Để hot reload frontend, cài Node.js/pnpm trên host, chạy `pnpm install`, `docker compose stop web`, rồi `pnpm dev:web`. Để debug API/worker native, cài Node.js 22+, pnpm 9+, Python 3.12+ và FFmpeg (nếu xử lý media). Giữ PostgreSQL, Redis và LocalStack trong Docker; chạy `docker compose stop api` trước khi mở API native. Trong terminal API, từ repo root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-local.ps1
.\.venv\Scripts\Activate.ps1
$env:PERSISTENCE_BACKEND = 'postgres'
$env:OBJECT_STORAGE_BACKEND = 's3'
python -m uvicorn main:app --app-dir services/api/src --reload --port 8000
```

Các override trên chỉ áp dụng trong terminal API, để API và worker cùng dùng database/object storage. API native mặc định là `memory`; nếu giữ mặc định đó, pipeline worker không thể đọc meeting do API tạo trong bộ nhớ. API mặc định kết nối PostgreSQL ở `localhost` bằng driver `asyncpg`.

Khi debug worker native, chạy `docker compose stop worker`, rồi mở terminal khác từ repo root. Worker dùng `psycopg`, nên cần DSN `postgresql://` riêng và địa chỉ Ollama là `localhost`:

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "services/worker/src"
$env:DATABASE_URL = 'postgresql://meeting:meeting@localhost:5432/meeting_assistant'
$env:LLM_LOCAL_BASE_URL = 'http://localhost:11434/v1'
celery -A celery_app:celery_app worker --loglevel=INFO --queues=meeting-processing,media-processing,speech-processing,llm-extraction,rag-indexing,exports
```

Script setup tạo `.venv`, cài dependency frontend/Python và tạo thư mục model; không tải Ollama model. Model weight vẫn ở ngoài `.venv`, nên có thể tạo lại môi trường Python mà không cần tải lại model đã lưu. API và worker có địa chỉ Redis/LocalStack mặc định ở `localhost`; Docker Compose cấp tên service nội bộ cho container. Khi chạy worker native, đặt `DATABASE_URL` như lệnh ở trên.

### 4.6. Ranh giới của cấu hình phát triển

Các bước ở mục 4 giúp chạy MVP trên máy tin cậy bằng dữ liệu thử. Chúng **không** triển khai chế độ doanh nghiệp hay chế độ offline được kiểm soát. Compose hiện công bố cổng 3000, 8000, 5432, 6379 và 4566 ra host; `.env.example` chứa credential local cho PostgreSQL/LocalStack và JWT secret thử nghiệm. Ollama trên host là tiến trình riêng. Meeting, asset, export và WebSocket chưa có kiểm tra quyền đầy đủ. Không dùng cấu hình này nguyên trạng cho bản ghi họp mật hoặc máy có người dùng không tin cậy.

Mỗi doanh nghiệp có thể có một stack, database, storage, model cache và secret riêng, nhưng người dùng trong cùng doanh nghiệp vẫn cần phân quyền theo cuộc họp. Bản thiết kế, dòng dữ liệu, nguồn image/model và checklist nghiệm thu nằm trong [self-hosted-deployment.md](07-operations/self-hosted-deployment.md). Thêm Ollama vào Compose hoặc chuyển weights vào `models/ollama/` **không tự giải quyết** các yêu cầu này.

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
và xóa meeting. Script này dùng dữ liệu/fixture kiểm tra contract, không xác nhận
Faster-Whisper hoặc Ollama đã xử lý tốt một file audio thật.

Chỉ coi type/lint là đạt cho checkout hiện tại sau khi chính các lệnh trên chạy thành công. Chúng không thay thế kiểm tra authorization, observability và benchmark chất lượng model.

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

| Loại thay đổi                   | Bắt đầu tại                                                      |
| ------------------------------- | ---------------------------------------------------------------- |
| HTTP request/response           | `services/api/src/api` và module phụ trách dưới `modules/`       |
| Lifecycle hoặc evidence rule    | `services/api/src/domain` hoặc domain layer của module phụ trách |
| Media/ASR/diarization/RAG stage | `services/worker/src/pipelines/`                                 |
| External SDK integration        | `services/worker/src/providers/`                                 |
| Browser feature                 | `apps/web/src/features/`                                         |
| Cross-language payload          | `packages/contracts/`                                            |
| Thay đổi database               | `infra/postgres/migrations/` cùng repository/integration test    |
| Quyết định kiến trúc            | `02-architecture/accepted-decisions.md`                          |

## 8. Đọc tiếp

1. [Trang giới thiệu](README.md) nếu cần hiểu sản phẩm trước khi đọc kỹ thuật;
2. [`technology-stack.md`](02-architecture/technology-stack.md) để hiểu ownership và trạng thái triển khai;
3. [`codebase-guide.md`](02-architecture/codebase-guide.md) để hiểu quy tắc dependency;
4. [`system-architecture.md`](02-architecture/system-architecture.md) để hiểu hành vi runtime và pipeline;
5. [`api-contract.md`](04-api/api-contract.md) để hiểu wire contract;
6. [`CONTRIBUTING.md`](../CONTRIBUTING.md) để hiểu quy trình phát triển và review.
7. [`self-hosted-deployment.md`](07-operations/self-hosted-deployment.md) nếu chuẩn bị bản cài riêng cho một doanh nghiệp.
