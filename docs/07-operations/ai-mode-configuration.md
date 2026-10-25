# Chuyển giữa model local và dịch vụ API

API và worker dùng chung package Python `packages/ai-runtime`. Một biến duy nhất
chọn nhóm cấu hình cho ASR, diarization và LLM:

```dotenv
# Model local: Faster-Whisper, Nemotron/Pyannote và Ollama.
AI_MODE=local

# Muốn dùng dịch vụ API cho cả ba bước thì đổi dòng trên thành:
# AI_MODE=api_key
```

Các tính năng tóm tắt, trích xuất công việc/quyết định, hỏi đáp và xuất biên bản
luôn được bật. `AI_MODE` chỉ chọn nơi suy luận AI. Không tự đổi sang model local
hoặc heuristic khi dịch vụ API gặp lỗi.

## 1. Cấu hình trên máy hiện tại

`.env` đã được chuyển sang hai nhóm, giữ lựa chọn local đang dùng. Nhóm LLM API
chọn Gemini với tên model chuẩn `gemini-3.5-flash-lite`. ASR API và diarization API
để trống theo yêu cầu của nhóm dự án. Key của Gemini nằm ở `LLM_API_KEY`, không
dùng `LLM_LOCAL_API_KEY` cho cloud.

Do hai dịch vụ API còn trống, hãy dùng `AI_MODE=local` trong lúc chuẩn bị. Chuyển
sang `api_key` bây giờ sẽ báo danh sách các biến còn thiếu và từ chối khởi động xử
lý AI. Đây là kiểm tra cấu hình, không phải lỗi model tự chuyển về local.

`.env.example` được rút gọn thành bốn phần: chọn chế độ, local, API và hạ tầng.
Các biến thường cần sửa nằm trong file mẫu; thiết bị, timeout, giới hạn speaker
và thư mục cache dùng mặc định, có thể thêm vào `.env` theo
[bảng tùy chọn nâng cao](environment-reference.md). `.env` cá nhân được Git ignore;
file mẫu không chứa key thật được đưa lên Git để cả nhóm sử dụng.
Các biến cũ `ASR_PROVIDER`, `ASR_MODEL`, `DIARIZATION_PROVIDER`, `LLM_PROVIDER`,
`MEETING_LLM_MODEL`, `LLM_MODEL`, `GROQ_API_KEY`, `NEMOTRON_API_KEY` không còn được
dùng để chọn provider runtime; cập nhật cấu hình triển khai sang tên mới.

## 2. Chuẩn bị nhóm local

- `ASR_LOCAL_*`: provider, tên model, thiết bị và lượng tử hóa Faster-Whisper.
- `DIARIZATION_LOCAL_*`: provider `energy`, `pyannote` hoặc `nemotron` cùng cấu hình
  tương ứng. Energy là baseline một speaker; Pyannote/Nemotron phân tách giọng nói.
- `LLM_LOCAL_*`: provider `ollama`, địa chỉ server, model và chuỗi xác thực local.

Ví dụ:

```dotenv
ASR_LOCAL_PROVIDER=faster_whisper
ASR_LOCAL_MODEL=large-v3-turbo
DIARIZATION_LOCAL_PROVIDER=nemotron
DIARIZATION_LOCAL_BASE_URL=http://host.docker.internal:8765
DIARIZATION_LOCAL_API_KEY=key-cua-server-nemotron-local
LLM_LOCAL_PROVIDER=ollama
LLM_LOCAL_BASE_URL=http://host.docker.internal:11434/v1
LLM_LOCAL_MODEL=qwen3:4b-instruct
LLM_LOCAL_API_KEY=ollama
```

Khi chạy backend native trên Windows, dùng `localhost` thay cho
`host.docker.internal`. Token `DIARIZATION_LOCAL_HF_TOKEN` phục vụ tải model
Pyannote có điều kiện, không phải key của dịch vụ diarization cloud.

## 3. Chuẩn bị nhóm API

Điền các dịch vụ đã chọn trước khi đặt `AI_MODE=api_key`. Mỗi dịch vụ có thể cần
API key riêng. Không cần cài hoặc chạy Ollama/Nemotron để suy luận ở chế độ này.

```dotenv
# ASR: adapter groq hoặc openai_compatible, theo dịch vụ bạn chọn.
ASR_API_PROVIDER=
ASR_API_BASE_URL=
ASR_API_MODEL=
ASR_API_KEY=

# Diarization: adapter cloud đã triển khai là pyannoteai.
# Khi chọn dịch vụ đó: provider=pyannoteai, base URL=https://api.pyannote.ai/v1.
DIARIZATION_API_PROVIDER=
DIARIZATION_API_BASE_URL=
DIARIZATION_API_KEY=
DIARIZATION_API_MODEL=

# LLM đã chọn theo cấu hình dự án.
LLM_API_PROVIDER=gemini
LLM_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_API_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=
```

ASR API cần trả timestamp của các đoạn nói qua giao thức tương thích adapter.
API và worker đều dùng `ASR_API_KEY` đã chọn, không dùng nhầm key Groq còn tồn tại
trong môi trường máy. Adapter pyannoteAI upload bytes của audio chuẩn hóa lên URL
tạm do dịch vụ cấp, sau đó tạo job và hỏi trạng thái đến khi hoàn tất. Không yêu
cầu dịch vụ cloud truy cập URL LocalStack trên máy bạn.

Job ID được lưu trong object store ngay khi nhận phản hồi tạo job. Retry sau lỗi
kết nối hoặc hết thời gian chờ sẽ tiếp tục job đó; cùng audio, endpoint, model và
tham số có thể dùng lại kết quả đã lưu. Timeout tổng và khoảng hỏi trạng thái nằm
ở `DIARIZATION_API_TIMEOUT_SECONDS` và `DIARIZATION_API_POLL_SECONDS`. Nếu mất kết
nối ngay lúc dịch vụ nhận yêu cầu tạo job nhưng trước khi trả job ID, client không
thể xác nhận job nào đã tạo; cần kiểm tra dashboard nhà cung cấp trước khi thử lại
để tránh gửi trùng trong trường hợp này.

Hashing embedding và identity translation hiện không tải model học máy. Hai bước
này vẫn là xử lý bằng quy tắc, không phát sinh API key AI riêng.

## 4. Áp dụng cấu hình

Lần đầu cập nhật source/package, dựng lại các service:

```powershell
docker compose up -d --build api worker web
```

Những lần sau, đợi các tác vụ đang chạy kết thúc, đổi một dòng `AI_MODE`, rồi:

```powershell
docker compose up -d --force-recreate api worker
```

Không cần build lại web chỉ để chuyển mode. Giao diện đọc khả năng diarization từ
`GET /api/v1/system/ai-capabilities` khi tải/làm mới trang cuộc họp. Endpoint chỉ
trả mode và khả năng retry/giới hạn speaker, không trả key hoặc endpoint riêng tư.

Chạy native: dùng cùng `.env` ở root cho cả hai service, cài package chung trước:

```powershell
.\.venv\Scripts\python.exe -m pip install -e packages/ai-runtime
```

Sau đó khởi động lại API và worker đang chạy native. Biến môi trường tiến trình
được ưu tiên hơn `.env`, nên xóa hoặc cập nhật giá trị `AI_MODE` cũ trong terminal
nếu thấy chương trình vẫn đọc chế độ cũ.

## 5. Dữ liệu cuộc họp và kiểm tra kết quả

Đọc lại cuộc họp cũ không tự gọi API hay xử lý lại audio. Endpoint `/pipeline` chạy
lại toàn bộ cuộc họp đã hoàn tất, gặp lỗi hoặc đang ở `TRANSCRIPT_READY` bằng revision mới,
tránh lấy nhầm checkpoint của model cũ. Endpoint `/summary/retry` dùng transcript
đã lưu để bổ sung/chạy lại LLM, giữ nguyên revision và các checkpoint ASR.

Checkpoint ASR, diarization và intelligence có metadata mode/provider/model để
chẩn đoán. Metadata không chứa API key, endpoint hay đường dẫn đầy đủ tới weights.

Các unit/integration test giả lập HTTP kiểm tra hai mode và việc API mode không
khởi tạo provider local. Để xác nhận chất lượng/dịch vụ API thật, điền credential
hợp lệ và thử một bản ghi mẫu; key giả chỉ dùng kiểm tra cấu hình và mock HTTP.

## Tài liệu giao thức

- [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
- [Tham số Gemini 3.5/3.6](https://ai.google.dev/gemini-api/docs/generate-content/whats-new-gemini-3.6)
- [Upload audio pyannoteAI](https://docs.pyannote.ai/tutorials/how-to-upload-files)
- [Tạo job diarization](https://docs.pyannote.ai/api-reference/diarize)
- [Đọc kết quả job](https://docs.pyannote.ai/api-reference/get-job)
