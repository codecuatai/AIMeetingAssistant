# Kế hoạch chuyển toàn bộ AI bằng một biến môi trường

**Cập nhật 29/10/2026:** kế hoạch hai chế độ bên dưới là mốc thiết kế ngày 25/10. Runtime hiện có ba chế độ, mặc định `AI_MODE=auto` ưu tiên API và fallback local khi HTTP 429/402; `api_key` và `local` vẫn là lựa chọn riêng. Các đoạn ghi “không tự fallback” hoặc ví dụ `AI_MODE=local` bên dưới mô tả thiết kế ban đầu. Dùng [hướng dẫn hiện hành](../07-operations/ai-mode-configuration.md) và [báo cáo kiểm thử 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md) khi cấu hình hoặc đánh giá trạng thái triển khai.

Ngày lập: 25/10/2026. Trạng thái: đã triển khai bộ chọn profile dùng chung, adapter
cloud pyannoteAI và khả năng UI từ backend. Gemini API chọn `gemini-3.5-flash-lite`;
ASR/diarization API để trống theo yêu cầu, cần điền trước khi chạy mode API.
Hướng dẫn thực tế: [cấu hình AI_MODE](../07-operations/ai-mode-configuration.md).

## 1. Hành vi cần đạt

```dotenv
# local: ASR, diarization và LLM dùng model local.
# api_key: cả ba bước dùng các dịch vụ API đã cấu hình.
AI_MODE=local
```

Sau khi điền sẵn hai nhóm cấu hình, người vận hành chỉ đổi `AI_MODE=local` hoặc
`AI_MODE=api_key` rồi khởi động lại API và worker. Không phải đổi từng provider hoặc
build lại web để chuyển chế độ. Đây là cấu hình lúc khởi động, không phải chuyển
model ngay giữa một tác vụ đang chạy.

| Thành phần | `local` | `api_key` |
| --- | --- | --- |
| ASR upload và ghi âm trực tiếp | Faster-Whisper hoặc provider local được hỗ trợ | ASR API được hỗ trợ |
| Diarization | Nemotron hoặc Pyannote theo cấu hình local | Adapter cloud theo dịch vụ được chọn |
| Tóm tắt, quyết định, việc cần làm | LLM trên Ollama hoặc endpoint local được hỗ trợ | LLM API được hỗ trợ |
| Hỏi đáp | Dùng cùng cấu hình LLM local với worker | Dùng cùng cấu hình LLM API với worker |

Các tính năng tóm tắt, việc cần làm, quyết định, hỏi đáp và xuất biên bản luôn được bật.
`AI_MODE` chỉ chọn nơi thực hiện suy luận. Một biến chọn chế độ không có nghĩa là
cả ba dịch vụ dùng chung một API key.

Hashing embedding và identity translation hiện là các bộ xử lý bằng quy tắc,
không tải model học máy. Kế hoạch này bao phủ các bước suy luận AI hiện có là ASR,
diarization và LLM; khi bổ sung model embedding hoặc dịch thuật thật, provider mới
cũng phải tuân theo `AI_MODE`.

## 2. Kết quả rà soát hiện tại

- Worker đọc ASR/diarization trong `services/worker/src/core/config.py`, nhưng LLM
  lại đọc biến môi trường riêng trong `providers/llm/config.py` và extractor.
- API có settings riêng cho ASR trực tiếp và hỏi đáp; cần đồng bộ với worker.
- ASR và LLM đã có adapter API. Diarization hiện có energy, Pyannote và server
  Nemotron local; chưa có adapter dịch vụ cloud.
- Có API key trên server Nemotron local vẫn là suy luận local. `HF_TOKEN` dùng
  truy cập/tải model Pyannote cũng không biến suy luận đó thành dịch vụ cloud.
- Compose chưa truyền đầy đủ cấu hình ASR API. Web còn dùng
  `NEXT_PUBLIC_DIARIZATION_PROVIDER` để quyết định các nút/ô nhập ngay lúc build.
- Nhánh chạy lại diarization trong API và worker đang kiểm tra trực tiếp tên/class
  Pyannote và Nemotron; cần chuyển sang khả năng do provider khai báo.

## 3. Quy ước cấu hình

Đặt hai nhóm cấu hình trong cùng `.env`. Mẫu tên biến dưới đây là thiết kế cần
triển khai; tham khảo `.env.example` để lấy các giá trị đang được hỗ trợ.

```dotenv
# Biến DUY NHẤT dùng để chuyển chế độ cho toàn bộ AI.
AI_MODE=local

# Nhóm local: giữ tên model và thiết bị phù hợp với máy hiện tại.
ASR_LOCAL_PROVIDER=faster_whisper
ASR_LOCAL_MODEL=large-v3-turbo
ASR_LOCAL_DEVICE=auto
ASR_LOCAL_COMPUTE_TYPE=int8

# Ví dụ chọn Nemotron local. Có thể cấu hình Pyannote khi cần.
DIARIZATION_LOCAL_PROVIDER=nemotron
DIARIZATION_LOCAL_BASE_URL=http://host.docker.internal:8765
DIARIZATION_LOCAL_API_KEY=
# Bổ sung tên/đường dẫn model, thiết bị và HF_TOKEN nếu chọn Pyannote.

LLM_LOCAL_PROVIDER=ollama
LLM_LOCAL_BASE_URL=http://host.docker.internal:11434/v1
LLM_LOCAL_MODEL=qwen3:4b-instruct
# Chuỗi xác thực giả cho endpoint Ollama tương thích OpenAI.
LLM_LOCAL_API_KEY=ollama

# Nhóm API: điền theo các dịch vụ được chọn trước khi chuyển chế độ.
ASR_API_PROVIDER=
ASR_API_BASE_URL=
ASR_API_MODEL=
ASR_API_KEY=

DIARIZATION_API_PROVIDER=
DIARIZATION_API_BASE_URL=
DIARIZATION_API_KEY=
# Chỉ thêm tên model nếu dịch vụ diarization đó yêu cầu.

LLM_API_PROVIDER=
LLM_API_BASE_URL=
LLM_API_MODEL=
LLM_API_KEY=
```

Trong bản triển khai, `.env.example` phải có comment tiếng Việt cho các biến này,
các tùy chọn Pyannote/Nemotron, timeout, giới hạn kích thước và đường dẫn model.
Các giá trị local khi cập nhật `.env` cá nhân phải lấy từ cấu hình thực tế đang dùng,
không mặc định đổi máy sang Nemotron chỉ vì ví dụ trên dùng Nemotron.

Nguyên tắc đọc cấu hình:

1. Chỉ chấp nhận `local` và `api_key`; mặc định `local` khi chưa đặt biến.
2. Biến môi trường tiến trình được ưu tiên hơn giá trị trong `.env`.
3. Chỉ kiểm tra đầy đủ nhóm đang được chọn. Local không yêu cầu key cloud.
4. Chế độ API thiếu provider/key/model/endpoint cần thiết phải báo rõ cấu hình
   còn thiếu trước khi nhận xử lý AI. Không âm thầm dùng model local hoặc heuristic.
5. Hai nhóm không được ghi đè lẫn nhau qua các tên biến cũ như `ASR_MODEL`,
   `LLM_MODEL`, `MEETING_LLM_MODEL` hoặc key Groq còn trong môi trường máy.
6. Tách việc xác thực cấu hình khỏi việc kiểm tra dịch vụ đang kết nối được.
   Không tự tải model hoặc gửi audio thật chỉ để đọc settings.

## 4. Các bước triển khai và file liên quan

### Bước 1 — Tạo bộ đọc cấu hình AI dùng chung

- Thêm package Python nội bộ `packages/ai-runtime/`, gồm cấu hình đã chuẩn hóa và
  hàm chọn profile theo `AI_MODE`. Dùng chung cho API và worker để tránh hai cách
  chọn chế độ khác nhau.
- Cấu hình được tạo tại lúc khởi động, cho phép truyền cấu hình giả lập trong test;
  tránh đọc biến môi trường một lần ngay khi định nghĩa class như một số trường
  của `WorkerSettings` hiện tại.
- Dùng một cách xác định file `.env` cho các lệnh chạy native; Docker nhận biến do
  Compose truyền vào. Không phụ thuộc ngẫu nhiên vào thư mục chạy lệnh.
- Cập nhật `services/api/src/core/config.py`,
  `services/worker/src/core/config.py` và
  `services/worker/src/providers/llm/config.py` để dùng kết quả đã chọn.
- Cập nhật `services/api/pyproject.toml`, `services/worker/pyproject.toml`, Dockerfile,
  CI và hướng dẫn cài môi trường để package nội bộ được cài trước hai service.
- Đổi các biến cũ trong `.env.example` sang hai nhóm; khi cập nhật `.env` cá nhân,
  giữ credential hiện có và không in nội dung key ra log hoặc đưa vào Git.

### Bước 2 — Nối ASR và LLM vào cấu hình đã chọn

- Cập nhật các factory ASR/LLM trong `services/worker/src/providers/`.
- Truyền settings/provider đã chọn vào
  `services/worker/src/agents/extractor/llm_agent.py` và
  `services/worker/src/pipelines/runner.py`; extractor không tự đọc một cấu hình LLM
  khác với phần còn lại của worker.
- Cập nhật `services/api/src/modules/realtime/asr.py` và
  `services/api/src/modules/intelligence/chat.py` để chọn cùng profile.
- API key và endpoint của ASR trực tiếp phải theo provider đang chọn; tránh dùng
  nhầm `GROQ_API_KEY` còn tồn tại khi đã cấu hình một dịch vụ khác.
- API mode không khởi tạo model local, không gọi Ollama/Nemotron local và không
  tải weights. Local mode không gọi các endpoint suy luận cloud của nhóm API.
- Giữ dạng transcript, timestamp, source ID, output biên bản và quy tắc xác minh
  nguồn dẫn hiện có để UI và dữ liệu cuộc họp tiếp tục dùng được.

### Bước 3 — Bổ sung diarization cloud

- Chốt dịch vụ trước khi viết adapter; đọc tài liệu chính thức về upload, xác thực,
  phản hồi speaker/timestamp, giới hạn audio, xử lý bất đồng bộ và retry.
- Thêm adapter trong `services/worker/src/providers/diarization/` và đăng ký trong
  `factory.py`. Chuẩn hóa kết quả thành `SpeakerTurn` để dùng lại bước alignment.
- Nếu API xử lý bằng job bất đồng bộ, lưu job ID để retry không tạo lại job một
  cách không cần thiết; polling có timeout và xử lý lỗi/giới hạn tần suất.
- Nếu cần URL audio, xác nhận dịch vụ cloud truy cập được URL đó. Không gửi địa chỉ
  LocalStack `localhost`, `storage:4566` hoặc `host.docker.internal` làm URL tải audio
  cho dịch vụ bên ngoài. Ưu tiên upload trực tiếp nếu dịch vụ hỗ trợ.
- Định nghĩa khả năng provider: có hỗ trợ chạy lại và giới hạn số speaker hay không.
  Cập nhật `ports.py`, `runner.py` và endpoint retry diarization theo khả năng này.

### Bước 4 — Đồng bộ Docker và giao diện

- Cập nhật `docker-compose.yml` để API và worker nhận cùng `AI_MODE` và hai nhóm
  cấu hình. Giá trị của nhóm chưa chọn có thể để trống.
- Cập nhật `infra/docker/api.Dockerfile`, `infra/docker/worker.Dockerfile` để cài
  package cấu hình dùng chung. Model chỉ được nạp khi provider local thực sự chạy.
- Bổ sung endpoint cấu hình công khai về khả năng AI, ví dụ
  `GET /api/v1/system/ai-capabilities`. Chỉ trả mode và khả năng cần cho UI, không
  trả API key, token hoặc endpoint riêng tư.
- Cập nhật `services/api/src/api/router.py`, module route/schema mới,
  `apps/web/src/lib/api-client.ts`, model/load dữ liệu cuộc họp và
  `apps/web/src/components/workspace/transcript-view.tsx`.
- Thay kiểm tra `isNemotron` lúc build bằng các khả năng đọc từ backend. Nút chạy
  lại và ô giới hạn speaker phải theo đúng provider của chế độ đang chạy.
- Bỏ `NEXT_PUBLIC_DIARIZATION_PROVIDER` khỏi Compose và
  `infra/docker/web.Dockerfile`. Sau lần cập nhật code ban đầu, chuyển mode chỉ
  cần tạo lại API/worker, không cần build lại web.

### Bước 5 — Quản lý chuyển chế độ và dữ liệu đã xử lý

- Đổi mode sau khi các tác vụ đang chạy đã hoàn tất; khởi động lại cả API và worker
  để tránh hai service chạy khác chế độ.
- Ghi mode/provider/model vào metadata tác vụ hoặc checkpoint phục vụ chẩn đoán,
  không ghi credential.
- Đọc lại cuộc họp cũ không tự gọi API hoặc xử lý lại audio.
- Khi người dùng chủ động xử lý lại toàn bộ cuộc họp bằng mode mới, dùng revision
  phù hợp để không vô tình nhận lại checkpoint hoàn tất của lượt cũ.
- Lệnh chỉ tạo lại tóm tắt vẫn có thể dùng transcript đã lưu như chức năng hiện tại;
  không bắt chạy lại ASR chỉ vì đổi nơi chạy LLM.

### Bước 6 — Kiểm thử và tài liệu

- Test chọn profile cho API và worker: local, api_key, mode sai, biến cũ xung đột,
  thiếu key của nhóm đang chọn và thiếu key của nhóm chưa chọn.
- Test API mode bằng mock HTTP, đồng thời chặn constructor/local endpoints để
  chứng minh không có model local bị nạp hoặc gọi nhầm.
- Test local mode khi mọi API key cloud để trống; chặn endpoint cloud trong test.
- Test ASR upload/ghi âm trực tiếp, diarization và chạy lại speaker, pipeline đầy đủ,
  tóm tắt, hỏi đáp có nguồn dẫn và khả năng UI sau khi đổi mode.
- Test lỗi 401/403, 429, timeout, JSON sai và nguồn dẫn không hợp lệ; lỗi không làm
  lộ key hoặc tự chuyển sang chế độ khác.
- Chạy test API/worker, kiểm tra contract/TypeScript, lint, build web và xác thực
  cấu hình Docker cho cả hai mode. Với key giả, chỉ kiểm tra Compose/config và mock;
  kiểm tra API thật cần credential hợp lệ của các dịch vụ đã chọn.
- Cập nhật `.env.example`, `README.md`, `services/worker/README.md`,
  `docs/00-getting-started.md` và tài liệu triển khai liên quan bằng tiếng Việt.

## 5. Tiêu chí hoàn thành

- Hai nhóm đã cấu hình sẵn: đổi một dòng `AI_MODE` và khởi động lại backend là đủ.
- ASR, diarization và LLM đều dùng đúng nhóm; ASR trực tiếp và chat thống nhất với
  pipeline worker.
- API mode chạy được khi Ollama và Nemotron local đã dừng, model local chưa nạp.
- Local mode hoạt động với key cloud để trống và model local đã chuẩn bị sẵn.
- Provider/credential sai dẫn tới lỗi rõ ràng; không âm thầm đổi chế độ.
- Các tính năng tóm tắt, việc cần làm, quyết định, hỏi đáp và xuất biên bản luôn bật.
- UI cập nhật đúng khả năng diarization mà không cần build lại khi đổi mode.
- Key chỉ tồn tại phía backend và không xuất hiện trong phản hồi, log hay bundle web.

## 6. Thông tin cần chốt để triển khai kết nối API thật

Nhà cung cấp API cho ASR, diarization và LLM. ASR/LLM có thể tận dụng adapter đã có
nếu dịch vụ tương thích; diarization cần adapter theo đúng giao thức dịch vụ được
chọn. Chỉ cần tên dịch vụ để thiết kế adapter, không cần gửi API key trong chat.

Các bước cấu hình dùng chung và tổ chức profile có thể thực hiện trước khi có key.
Chưa chọn dịch vụ diarization thì chưa thể coi nhánh cloud đã hoàn thành.
