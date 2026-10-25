# AI Meeting Assistant

**Mới tìm hiểu dự án?** Đọc [bản giới thiệu ngắn, dễ hiểu](docs/README.md) và [hướng dẫn phát triển](docs/00-getting-started.md); phần dưới hướng dẫn chạy toàn bộ hệ thống trên Windows.

> Baseline kỹ thuật và MVP chạy local cho trợ lý họp tiếng Việt dựa trên bằng chứng.

**Trạng thái dự án:** backend MVP end-to-end đang phát triển. Web/API, PostgreSQL, Redis, Celery và LocalStack S3 chạy được bằng Compose. Tóm tắt, việc cần làm, quyết định, hỏi đáp và xuất biên bản luôn được bật. Cần cấu hình LLM hợp lệ cho API và worker (Ollama local hoặc Gemini có key); heuristic là chế độ quy tắc dành cho phát triển offline. Model và chất lượng production vẫn cần đánh giá riêng.

**Cấu hình nhanh:** sao chép `.env.example` thành `.env` nếu chưa có, chuẩn bị hai nhóm local/API rồi chọn bằng `AI_MODE` ở đầu file. File mẫu chỉ giữ cấu hình thường dùng; các tùy chọn khác xem [tra cứu env nâng cao](docs/07-operations/environment-reference.md). `.env` chứa thông tin thật của từng máy nên được Git ignore.

Đây là monorepo baseline theo định hướng production cho trợ lý họp kỹ thuật tiếng Việt, hỗ trợ thu âm realtime, audit sau cuộc họp ở chế độ offline, biên bản dựa trên bằng chứng và quy trình human-in-the-loop.

Repository chuyển đặc tả nguồn `docs/source/AI_Meeting_Assistant_v3.docx` thành một baseline kỹ thuật có thể chạy được. Bản Markdown chuẩn để cập nhật nằm trong `docs/01-product/master-prd.md`. Sản phẩm bắt đầu dưới dạng modular monolith kết hợp boundary worker bất đồng bộ. Cách này giúp một team nhỏ vận hành được bản phát hành đầu tiên, đồng thời giữ các ranh giới rõ ràng để tách service về sau.

Điểm cần phân biệt được ghi rõ trong toàn bộ repository: interface và bộ xử lý deterministic được triển khai trước, còn provider AI bên ngoài và hạ tầng production được bổ sung phía sau các adapter. README này không coi provider đã kết nối chỉ vì port tương ứng đã tồn tại.

## Định hướng sản phẩm

- Nhận bản ghi từ microphone và system audio trên trình duyệt, hoặc media upload offline tối đa 200 MB.
- Tạo transcript tiếng Việt cho lời nói IT code-switching, có speaker diarization và voice sample tạm thời để con người gán nhãn.
- Tạo biên bản, quyết định và Agile action item theo hướng thận trọng.
- Mục tiêu là mọi claim do AI tạo phải trỏ tới source alias như `[s2]`. API vertical slice kiểm tra toàn bộ source ID; worker verifier còn thiếu kiểm tra trường hợp item chứa lẫn source hợp lệ và source không tồn tại, còn action thêm thủ công hiện không có source ID.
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

## Khởi động toàn bộ dự án trên Windows (môi trường phát triển)

Quy trình này chạy web, API, worker, PostgreSQL, Redis và S3 giả lập bằng Docker Compose; **Ollama chạy trên máy Windows**, còn Faster-Whisper chạy trong worker. Dùng dữ liệu thử trên máy tin cậy. Đây chưa phải cấu hình triển khai cho doanh nghiệp; xem [hướng dẫn tự host theo từng doanh nghiệp](docs/07-operations/self-hosted-deployment.md) trước khi dùng dữ liệu thật.

Sau ASR và diarization, pipeline luôn chạy trích xuất LLM và lập chỉ mục hỏi đáp. Cờ cũ `ENABLE_LLM_FEATURES` không còn được sử dụng. Với cuộc họp cũ đang ở `TRANSCRIPT_READY`, mở tab **AI tóm tắt** và chọn **Tạo tóm tắt** để tiếp tục bằng transcript đã lưu.

Hỏi đáp và worker dùng cùng profile do `AI_MODE` chọn. Xem [hướng dẫn cấu hình local/API](docs/07-operations/ai-mode-configuration.md). API tìm các đoạn transcript liên quan, yêu cầu LLM trả lời kèm nguồn dẫn, rồi đối chiếu source ID và trích dẫn nguyên văn. Khi không có bằng chứng phù hợp, API thông báo chưa tìm thấy thông tin; khi model lỗi, API trả lỗi rõ ràng. Endpoint SSE gửi câu trả lời sau khi đã kiểm tra nguồn dẫn.

Để áp dụng thay đổi này cho stack Docker đã chạy trước đó, dựng lại mã API, worker và web bằng `docker compose up -d --build api worker web`.

### 1. Chuẩn bị máy và clone repo

Cài Git, Docker Desktop (bật Linux containers và Compose) và Ollama cho Windows; khởi động Docker Desktop và ứng dụng Ollama. Cần mạng ở lần đầu để tải Docker image, package và model. Dành dung lượng cho image, model, database, audio; CPU chạy được nhưng sẽ chậm hơn GPU. Node.js, pnpm, Python và FFmpeg trên host **không cần** cho cách chạy toàn bộ bằng Docker này.

Mở PowerShell ở thư mục muốn đặt mã nguồn, rồi chạy (nếu đã có repo, chỉ cần mở PowerShell tại thư mục gốc của repo):

```powershell
git clone https://github.com/codecuatai/AIMeetingAssistant.git
Set-Location .\AIMeetingAssistant
docker version
docker compose version
ollama --version
```

Nếu Docker báo không kết nối được daemon, chờ Docker Desktop chạy xong. Bản clone không chứa `.env`, Ollama, model weights hoặc dữ liệu cuộc họp.

### 2. Tạo `.env` và chọn LLM local

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Trong `.env`, thay `JWT_SECRET` và `POSTGRES_PASSWORD` trước khi đưa stack lên máy khác. Mật khẩu PostgreSQL phải dùng ký tự an toàn trong URL (chẳng hạn chuỗi hex); với volume đã khởi tạo, sửa `.env` không tự đổi mật khẩu trong database. Khi đổi tên miền, cập nhật `WEB_ORIGINS`, `NEXT_PUBLIC_API_BASE_URL` và `S3_PUBLIC_ENDPOINT`; build lại `web` vì URL API được đóng vào frontend lúc build. Nếu dùng object storage khác LocalStack, cấu hình các biến `S3_*` trong file mẫu. File mẫu đã chọn Ollama local với `qwen3:4b-instruct`:

```dotenv
AI_MODE=local
ASR_LOCAL_MODEL=large-v3-turbo
# Hoặc thử PhoWhisper-large cho tiếng Việt:
# ASR_LOCAL_MODEL=kiendt/PhoWhisper-large-ct2
LLM_LOCAL_PROVIDER=ollama
LLM_LOCAL_BASE_URL=http://host.docker.internal:11434/v1
LLM_LOCAL_API_KEY=ollama
LLM_LOCAL_MODEL=qwen3:4b-instruct
LLM_REQUEST_TIMEOUT_SECONDS=300
```

`host.docker.internal` cho phép worker container gọi Ollama trên host. `LLM_LOCAL_API_KEY=ollama` chỉ là chuỗi giả để đáp ứng adapter hiện tại, không phải khóa cloud. Cả Compose và worker chạy trực tiếp đều đọc một biến `LLM_LOCAL_MODEL`. `LLM_REQUEST_TIMEOUT_SECONDS` là thời gian tối đa chờ một lần gọi LLM; tăng giá trị này nếu model local xử lý transcript dài quá chậm. Đừng commit `.env` hoặc khóa thật.

### 3. Tải model vào máy chạy dự án

Nếu muốn weights Ollama ở **trong thư mục repo trên máy này**, đặt `OLLAMA_MODELS` trước khi pull. Chạy một lần từ root repo:

```powershell
$modelsDir = (Resolve-Path .\models\ollama).Path
[Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $modelsDir, 'User')
$env:OLLAMA_MODELS = $modelsDir
```

Thoát hẳn và mở lại ứng dụng Ollama để nó nhận biến mới. Model đã tải trước đó ở cache cũ không tự chuyển sang thư mục mới. Nếu bỏ qua bước này, Ollama lưu weights trong kho mặc định của nó trên máy. Cả `models/asr/` và `models/ollama/` đều bị Git ignore: **clone repo sang máy khác vẫn phải tải hoặc cấp phát weights riêng**. Xem [models/README.md](models/README.md).

Khi Ollama đang chạy, mở terminal mới và tải LLM:

```powershell
ollama pull qwen3:4b-instruct
ollama list
Invoke-RestMethod http://localhost:11434/api/tags
```

`ollama list` phải có `qwen3:4b-instruct`. Nếu chưa chạy ứng dụng Ollama, có thể chạy `ollama serve` trong terminal riêng; không mở thêm server khi cổng `11434` đã được ứng dụng dùng. ASR model đang chọn trong `.env` được tải tự động từ Hugging Face khi xử lý audio lần đầu; bước 4 cho phép tải trước vào `models/asr/`.

### 4. Khởi động và kiểm tra từng phần

Tại root repo, chạy:

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8000/api/health/live
Invoke-RestMethod http://localhost:8000/api/health/ready
```

`docker compose ps` cần hiển thị `web`, `api`, `worker`, `postgres`, `redis`, `storage` đang chạy; `live` và `ready` trả `status: ok`. `ready` kiểm tra API/PostgreSQL/Redis, nhưng chưa thử đọc ghi S3 và chưa kiểm tra ASR/LLM. Lần build đầu có thể mất thời gian vì phải tải image và dependency.

Tải sẵn ASR model và xác nhận **worker** nhìn thấy Ollama:

```powershell
docker compose exec worker python -c "from core.config import settings; from faster_whisper.utils import download_model; print(download_model(settings.asr_model, cache_dir=settings.asr_model_dir))"
docker compose exec worker python -c "import json,urllib.request; d=json.load(urllib.request.urlopen('http://host.docker.internal:11434/api/tags',timeout=5)); print([m['name'] for m in d['models']])"
```

Lệnh đầu tải model đang chọn trong `.env` và in đường dẫn dưới `/app/models/asr/`, tương ứng `models/asr/` trong repo. Lệnh cuối phải in tên `qwen3:4b-instruct`. Hai lệnh này xác nhận weights và kết nối, chưa phải kiểm thử chất lượng ASR hoặc bản tóm tắt.

### 5. Xử lý một cuộc họp thử

Mở [trang tạo cuộc họp](http://localhost:3000/meetings/new), tạo meeting, upload một file audio thử hoặc ghi âm trong trình duyệt, rồi bắt đầu xử lý batch trên giao diện. Mở [danh sách cuộc họp](http://localhost:3000/meetings) để xem transcript và biên bản. [API docs](http://localhost:8000/docs) dùng để xem route. Ghi âm trên UI hiện được upload rồi xử lý batch; WebSocket realtime chưa được UI sử dụng.

Theo dõi tiến trình hoặc lỗi:

```powershell
docker compose logs -f worker
```

Nhấn `Ctrl+C` để ngừng xem log; worker vẫn chạy. Nếu có lỗi, xem [bảng xử lý sự cố](docs/00-getting-started.md#44-khi-có-lỗi). `ready: ok` không bảo đảm cuộc họp đã xử lý xong.

### 6. Dừng, chạy lại và dữ liệu local

```powershell
docker compose down
docker compose up -d
```

`down` giữ volume PostgreSQL và LocalStack; weights ASR/Ollama trong thư mục máy cũng còn. `docker compose down -v` **xóa các volume dữ liệu** nên chỉ dùng khi chủ động muốn reset môi trường thử. Dừng Ollama riêng nếu cần. Khi sửa `.env`, chạy `docker compose up -d --force-recreate api worker` để container nhận cấu hình mới.

Compose phát hành cổng `3000`, `8000`, `5432`, `6379`, `4566` trên host và dùng credential phát triển. Lần tải/build đầu truy cập registry của Docker, npm/PyPI, Hugging Face và Ollama; suy luận với cấu hình trên dùng model local. Cấu hình này chưa cưỡng chế offline hoặc phân quyền đầy đủ trên meeting, asset, export và WebSocket. **Không dùng nguyên trạng cho dữ liệu họp mật.** Chi tiết luồng native/test ở [hướng dẫn phát triển](docs/00-getting-started.md), còn thiết kế và điều kiện để mỗi doanh nghiệp tự host ở [tài liệu triển khai riêng](docs/07-operations/self-hosted-deployment.md).

## Route UI demo

Frontend hiện dùng API local cho danh sách, tạo mới, chi tiết, upload và pipeline. Fixture có type vẫn được giữ trong `apps/web/src/mocks/fixtures/` để test/demo deterministic và không phải nguồn dữ liệu chính của các route này:

```text
http://localhost:3000/meetings
http://localhost:3000/meetings/new
http://localhost:3000/meetings/mtg_sprint14_auth_hotfix
```

Demo bao gồm trang tổng quan, form tạo cuộc họp, danh sách cuộc họp đã lưu, tìm kiếm bản ghi, nghe lại theo từng đoạn, thanh phát ghi âm, tóm tắt, quyết định, việc cần làm và mục hỏi đáp. Fixture tại `apps/web/src/mocks/fixtures/` chỉ phục vụ test/demo deterministic; UI chính gọi API qua `apps/web/src/features/meetings/api.ts`.

Đọc [docs/00-getting-started.md](docs/00-getting-started.md) để xem đầy đủ quy trình onboarding và hướng xử lý lỗi.

## Chạy local vertical slice đã triển khai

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

Bắt đầu với [trang giới thiệu dễ đọc](docs/README.md). Muốn chạy dự án, xem [hướng dẫn chạy thử](docs/00-getting-started.md). Tài liệu kỹ thuật chuyên sâu được liên kết ở cuối trang giới thiệu.

## Đóng góp và vệ sinh dự án

Đọc [CONTRIBUTING.md](CONTRIBUTING.md) trước khi tạo thay đổi. Không commit `.env`, credential, bản ghi của khách hàng, voice sample hoặc transcript gốc. Mọi thay đổi hành vi phải cập nhật test, contract và tài liệu phụ trách.

## Trạng thái baseline hiện tại

Repository hiện có backend MVP end-to-end: meeting lifecycle, PostgreSQL adapter, object storage, upload policy, transcript/evidence verification, review, action update, NoteChat citation, SSE/WebSocket event, export và Celery worker pipeline. Worker local đã chạy FFmpeg, waveform/VAD, Faster-Whisper local (mặc định `small` INT8), Groq/OpenAI-compatible hoặc sidecar ASR, diarization năng lượng, grounding verifier, hashing embedding, pgvector indexing và Markdown/JSON/PDF renderer. JWT register/login/me đã có, nhưng meeting route chưa áp dụng đầy đủ actor/organization authorization. Soniox streaming, Pyannote, dịch thuật Qwen, voice-sample HITL, benchmark quality và cross-instance event fan-out vẫn là phần cần triển khai/evaluation riêng. Xem [technology-stack.md](docs/02-architecture/technology-stack.md) để đọc ma trận triển khai.

## License

Repository hiện chưa chọn license open source. Trước khi công khai hoặc nhận đóng góp bên ngoài, chủ dự án phải thêm license và quy định chính sách cho PRD nguồn, dataset, bản ghi và credential của model/provider.
