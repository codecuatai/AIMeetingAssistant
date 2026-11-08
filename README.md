# AI Meeting Assistant

Trợ lý họp tiếng Việt: ghi âm hoặc tải audio, tạo transcript, gợi ý tóm tắt, quyết định và việc cần làm, rồi cho người dùng kiểm tra lại nội dung theo đoạn âm thanh gốc.

```text
Ghi âm / tải file → Xử lý âm thanh → Transcript → AI gợi ý → Người dùng xác nhận
```

**Trạng thái:** MVP chạy trên máy phát triển. Web, API, worker và các dịch vụ lưu trữ có thể chạy bằng Docker Compose. Chất lượng ASR, phân biệt người nói và tóm tắt trên dữ liệu họp thực tế chưa được đánh giá đầy đủ. Các meeting route chưa có phân quyền theo người dùng và tổ chức hoàn chỉnh; chỉ dùng dữ liệu thử trên máy tin cậy. Xem [hiện trạng chi tiết](docs/00-getting-started.md#2-trạng-thái-hiện-tại) và [điều kiện tự host](docs/07-operations/self-hosted-deployment.md).

## Chạy thử trên Windows

Cần Git và Docker Desktop (Linux containers và Compose). Mặc định `auto` ưu tiên Gemini API: điền `GEMINI_API_KEYS` trong `.env` và chuẩn bị model local để hệ thống tự chạy tiếp khi API hết quota. Phần local cần Ollama và model/dịch vụ local tương ứng. Nếu chưa có checkout, chạy hai lệnh đầu từ thư mục muốn đặt repository. Các lệnh còn lại chạy tại thư mục gốc repository:

```powershell
git clone https://github.com/codecuatai/AIMeetingAssistant.git
Set-Location .\AIMeetingAssistant
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Điền GEMINI_API_KEYS trong .env (AI_MODE=auto mặc định, ưu tiên API).
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8000/api/health/ready
```

Nếu đã clone repository, bắt đầu từ lệnh tạo `.env`. File mẫu chọn `AI_MODE=auto`: Gemini xử lý speech/người nói và LLM trước; các bước xử lý file và hậu xử lý tự chuyển sang local khi API hết quota (HTTP 429/402). Không cần đổi cấu hình hoặc bấm chạy lại khi fallback batch. Phiên ghi âm Gemini Live đang chạy chưa tự chuyển sang local nếu streaming lỗi; file gốc vẫn được lưu để xử lý sau khi dừng. Có thể chọn `AI_MODE=api_key` để chỉ dùng API, hoặc `AI_MODE=local` để chỉ dùng local. Nhóm local chọn Faster-Whisper `large-v3-turbo`, energy diarization và Ollama `qwen3:4b-instruct`; cần chuẩn bị model local trước khi dùng local/auto. Compose chạy web, API, worker, PostgreSQL, Redis và LocalStack; Ollama chạy riêng trên host. `.env` và model weights không được lưu trong Git.

Mở [trang tạo cuộc họp](http://localhost:3000/meetings/new), tải audio thử hoặc ghi âm, rồi bắt đầu xử lý trên giao diện. [Danh sách cuộc họp](http://localhost:3000/meetings) và [API docs](http://localhost:8000/docs) giúp kiểm tra kết quả. Nếu gặp lỗi, xem [hướng dẫn từng bước và bảng xử lý sự cố](docs/00-getting-started.md#44-khi-có-lỗi).

```powershell
docker compose logs -f worker  # Ctrl+C chỉ ngừng xem log
docker compose down            # Giữ dữ liệu trong volume
```

Không dùng `docker compose down -v` nếu cần giữ dữ liệu local. Khi đổi `.env`, tạo lại API và worker theo [hướng dẫn cấu hình](docs/07-operations/ai-mode-configuration.md).

## Chọn đường đọc

| Mục tiêu                                       | Tài liệu                                                          |
| ---------------------------------------------- | ----------------------------------------------------------------- |
| Cài đặt, chạy native, kiểm tra và xử lý lỗi    | [Bắt đầu với dự án](docs/00-getting-started.md)                   |
| Chuyển giữa model local và Gemini API          | [Cấu hình `AI_MODE`](docs/07-operations/ai-mode-configuration.md) |
| Tìm biến môi trường                            | [Tra cứu cấu hình](docs/07-operations/environment-reference.md)   |
| Hiểu tính năng, kiến trúc và các tài liệu khác | [Mục lục tài liệu](docs/README.md)                                |
| Sửa code hoặc gửi pull request                 | [Hướng dẫn đóng góp](CONTRIBUTING.md)                             |

## Cấu trúc repository

| Thư mục               | Vai trò                                         |
| --------------------- | ----------------------------------------------- |
| `apps/web/`           | Giao diện Next.js                               |
| `services/api/`       | API FastAPI và quy tắc domain                   |
| `services/worker/`    | Pipeline media, ASR, diarization, LLM và export |
| `packages/contracts/` | JSON Schema và kiểu dữ liệu dùng chung          |
| `infra/`              | Docker và migration dữ liệu                     |
| `docs/`               | Sản phẩm, kiến trúc, vận hành và nghiên cứu     |
| `models/`             | Cache model local, được Git ignore              |

Output do AI tạo phải được kiểm tra evidence và được con người xác nhận trước khi sử dụng. API vertical slice có kiểm tra source ID, quote và timestamp; các giới hạn còn lại được ghi trong [hướng dẫn bắt đầu](docs/00-getting-started.md). Repository hiện chưa có giấy phép open source.
