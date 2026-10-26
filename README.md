# AI Meeting Assistant

Trợ lý họp tiếng Việt: ghi âm hoặc tải audio, tạo transcript, gợi ý tóm tắt, quyết định và việc cần làm, rồi cho người dùng kiểm tra lại nội dung theo đoạn âm thanh gốc.

```text
Ghi âm / tải file → Xử lý âm thanh → Transcript → AI gợi ý → Người dùng xác nhận
```

**Trạng thái:** MVP chạy trên máy phát triển. Web, API, worker và các dịch vụ lưu trữ có thể chạy bằng Docker Compose. Chất lượng ASR, phân biệt người nói và tóm tắt trên dữ liệu họp thực tế chưa được đánh giá đầy đủ. Các meeting route chưa có phân quyền theo người dùng và tổ chức hoàn chỉnh; chỉ dùng dữ liệu thử trên máy tin cậy. Xem [hiện trạng chi tiết](docs/00-getting-started.md#2-trạng-thái-hiện-tại) và [điều kiện tự host](docs/07-operations/self-hosted-deployment.md).

## Chạy thử trên Windows

Cần Git, Docker Desktop (Linux containers và Compose) và Ollama chạy trên Windows. Lần đầu cần mạng để tải image, package và model. Nếu chưa có checkout, chạy hai lệnh đầu từ thư mục muốn đặt repository. Các lệnh còn lại chạy tại thư mục gốc repository:

```powershell
git clone https://github.com/codecuatai/AIMeetingAssistant.git
Set-Location .\AIMeetingAssistant
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
ollama pull qwen3:4b-instruct
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:8000/api/health/ready
```

Nếu đã clone repository, bắt đầu từ lệnh tạo `.env`. File mẫu chọn `AI_MODE=local`, Faster-Whisper `large-v3-turbo` và Ollama `qwen3:4b-instruct`. Ollama chạy trên host; Compose chạy web, API, worker, PostgreSQL, Redis và LocalStack. Model ASR tải khi xử lý audio đầu tiên, nên lần chạy đầu có thể lâu. `.env` và model weights không được lưu trong Git.

Mở [trang tạo cuộc họp](http://localhost:3000/meetings/new), tải audio thử hoặc ghi âm, rồi bắt đầu xử lý trên giao diện. [Danh sách cuộc họp](http://localhost:3000/meetings) và [API docs](http://localhost:8000/docs) giúp kiểm tra kết quả. Nếu gặp lỗi, xem [hướng dẫn từng bước và bảng xử lý sự cố](docs/00-getting-started.md#44-khi-có-lỗi).

```powershell
docker compose logs -f worker  # Ctrl+C chỉ ngừng xem log
docker compose down            # Giữ dữ liệu trong volume
```

Không dùng `docker compose down -v` nếu cần giữ dữ liệu local. Khi đổi `.env`, tạo lại API và worker theo [hướng dẫn cấu hình](docs/07-operations/ai-mode-configuration.md).

## Chọn đường đọc

| Mục tiêu | Tài liệu |
| --- | --- |
| Cài đặt, chạy native, kiểm tra và xử lý lỗi | [Bắt đầu với dự án](docs/00-getting-started.md) |
| Chuyển giữa model local và Gemini API | [Cấu hình `AI_MODE`](docs/07-operations/ai-mode-configuration.md) |
| Tìm biến môi trường | [Tra cứu cấu hình](docs/07-operations/environment-reference.md) |
| Hiểu tính năng, kiến trúc và các tài liệu khác | [Mục lục tài liệu](docs/README.md) |
| Sửa code hoặc gửi pull request | [Hướng dẫn đóng góp](CONTRIBUTING.md) |

## Cấu trúc repository

| Thư mục | Vai trò |
| --- | --- |
| `apps/web/` | Giao diện Next.js |
| `services/api/` | API FastAPI và quy tắc domain |
| `services/worker/` | Pipeline media, ASR, diarization, LLM và export |
| `packages/contracts/` | JSON Schema và kiểu dữ liệu dùng chung |
| `infra/` | Docker và migration dữ liệu |
| `docs/` | Sản phẩm, kiến trúc, vận hành và nghiên cứu |
| `models/` | Cache model local, được Git ignore |

Output do AI tạo phải được kiểm tra evidence và được con người xác nhận trước khi sử dụng. API vertical slice có kiểm tra source ID, quote và timestamp; các giới hạn còn lại được ghi trong [hướng dẫn bắt đầu](docs/00-getting-started.md). Repository hiện chưa có giấy phép open source.
