# Tra cứu các tùy chọn env nâng cao

`.env.example` chỉ giữ phần thường cần sửa: chế độ, model/dịch vụ, credential và
hạ tầng. Các biến dưới đây có mặc định trong runtime hoặc Docker Compose, nên
không cần khai báo nếu chưa muốn thay đổi.

Muốn chỉnh một biến, thêm dòng đó vào cuối `.env`, rồi tạo lại API/worker:

```powershell
docker compose up -d --force-recreate api worker
```

## Cấu hình chung

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `AI_MODE` | `auto` | API trước, tự chuyển local khi HTTP 429/402; `api_key`: chỉ API; `local`: chỉ model trên máy. |
| `SPEAKER_AUTO_MERGE` | `true` | Trong mode `auto` với Nemotron local dự phòng, tự đối chiếu nhãn giọng ngắn bị tách lẻ bằng audio trước khi chốt transcript. |
| `ASR_LANGUAGE` | `vi` | Ngôn ngữ nhận dạng giọng nói. |
| `LLM_REQUEST_TIMEOUT_SECONDS` | `300` | Thời gian tối đa chờ một lần gọi LLM, tính bằng giây. |
| `CELERY_WORKER_CONCURRENCY` | `4` | Số tác vụ worker có thể xử lý đồng thời trong Compose. |

## ASR local

Dùng khi `AI_MODE=local` hoặc fallback của `auto`, và provider là Faster-Whisper.

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `ASR_LOCAL_DEVICE` | `auto` | Tự chọn thiết bị; có thể đặt `cpu` hoặc `cuda` nếu môi trường hỗ trợ. |
| `ASR_LOCAL_COMPUTE_TYPE` | `int8` | Kiểu lượng tử hóa cho model. |
| `ASR_LOCAL_BEAM_SIZE` | `5` | Số nhánh tìm kiếm khi giải mã. |
| `ASR_LOCAL_MODEL_DIR` | `models/asr` | Thư mục cache trên máy. Compose dùng `/app/models/asr`, được mount từ `./models/asr`. |

Đường dẫn cache tương đối khi chạy native được tính từ root repository, nên
không đổi vị trí chỉ vì chạy lệnh từ thư mục service.

## Diarization local

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `DIARIZATION_LOCAL_DEVICE` | `auto` | Thiết bị cho Pyannote local. |
| `DIARIZATION_LOCAL_MODEL_DIR` | `models/diarization` | Cache model local; Compose dùng `/app/models/diarization`. |
| `DIARIZATION_LOCAL_NUM_SPEAKERS` | Trống | Ép số người nói cố định khi dùng Pyannote. |
| `DIARIZATION_LOCAL_MIN_SPEAKERS` | Trống | Số người nói tối thiểu khi dùng Pyannote. |
| `DIARIZATION_LOCAL_MAX_SPEAKERS` | Trống | Số người nói tối đa khi dùng Pyannote. |

Chọn số cố định **hoặc** khoảng min/max; không dùng đồng thời. Để trống cả ba
thì model tự xác định. Nemotron và energy không hỗ trợ các giới hạn này.

Ví dụ giới hạn Pyannote từ 2 đến 4 người:

```dotenv
DIARIZATION_LOCAL_MIN_SPEAKERS=2
DIARIZATION_LOCAL_MAX_SPEAKERS=4
```

## ASR và diarization API

Dùng khi `AI_MODE=api_key` hoặc `auto`.

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `ASR_API_MAX_FILE_BYTES` | `24000000` | Giới hạn của adapter ASR tương thích OpenAI; Gemini dùng giới hạn riêng của Files API. |
| `DIARIZATION_API_MODEL` | `gemini-3.5-transcribe` khi chọn Gemini | Phải trùng `ASR_API_MODEL` khi cả hai bước dùng Gemini. |
| `DIARIZATION_API_NUM_SPEAKERS` | Trống | Số người cố định nếu dịch vụ hỗ trợ. |
| `DIARIZATION_API_MIN_SPEAKERS` | Trống | Giới hạn dưới của số người nói. |
| `DIARIZATION_API_MAX_SPEAKERS` | Trống | Giới hạn trên của số người nói. |
| `DIARIZATION_API_TIMEOUT_SECONDS` | `1800` | Tổng thời gian chờ job diarization, tính bằng giây. |
| `DIARIZATION_API_POLL_SECONDS` | `5` | Khoảng cách giữa các lần hỏi trạng thái job, tính bằng giây. |

Các lựa chọn số speaker tuân theo cùng quy tắc số cố định hoặc khoảng min/max.
Gemini tự xác định số người nói nên ba biến giới hạn speaker phải để trống.
File mẫu dùng Gemini cho ASR, diarization và LLM với pool `GEMINI_API_KEYS`.
Các key phân cách bằng dấu phẩy hoặc xuống dòng; `GEMINI_API_KEY` vẫn được giữ
lại để tương thích cấu hình một key. Pool chỉ xoay vòng request, còn key cùng
Google Cloud project vẫn chia sẻ quota.
Adapter `groq`, `openai_compatible` và `pyannoteai` vẫn dùng được khi chọn provider
tương ứng và điền key riêng.

## Phân biệt hai file env

| File | Vai trò | Có trên Git? |
| --- | --- | --- |
| `.env.example` | Mẫu gọn, giá trị giả hoặc key trống để mọi người sao chép. | Có. |
| `.env` | Cấu hình thật của từng máy, có thể chứa token và key riêng. | Được Git ignore. |

Tạo cấu hình cho máy mới:

```powershell
Copy-Item .env.example .env
```

Chỉ chạy lệnh sao chép khi chưa có `.env`, để giữ cấu hình đang dùng trên máy.
Xem [hướng dẫn chuyển local/API](ai-mode-configuration.md) để chọn provider và
chuẩn bị hai nhóm cấu hình trước khi đổi `AI_MODE`.
