# Đóng góp cho dự án

## Quy trình phát triển

1. Đọc [hướng dẫn bắt đầu](docs/00-getting-started.md). Nếu chạy native, dùng `scripts/setup-local.ps1` để tạo `.venv` và cài dependency; tạo `.env` từ `.env.example` nếu chưa có.
2. Khởi động PostgreSQL, Redis và LocalStack bằng `docker compose up -d postgres redis storage` khi phát triển API/worker native.
3. Chạy API và worker test từ thư mục gốc repository theo [các lệnh kiểm tra](docs/00-getting-started.md#5-lệnh-kiểm-tra).
4. Chạy `ruff check`, `pnpm typecheck`, `pnpm lint:web` và `pnpm build:web` trước khi mở pull request.
5. Đặt lời gọi model/provider phía sau adapter và dùng stub deterministic trong unit test.
6. Cập nhật docs và contract fixture cùng trong thay đổi hành vi tương ứng.

## Yêu cầu đối với pull request

- Giải thích requirement hoặc business rule được thay đổi.
- Kèm test và lệnh đã dùng để chạy chúng.
- Nêu rõ ảnh hưởng tới migration, retention, privacy và chi phí.
- Không commit credential, bản ghi khách hàng, voice sample hoặc transcript gốc.
- Không đánh dấu summary là verified nếu thiếu evidence link và quy trình human confirmation.
- Không tuyên bố metric mục tiêu, provider integration hoặc release gate đã hoàn tất nếu không có test/evaluation record có thể tái lập.

## Phạm vi phụ trách thay đổi

- Phạm vi product và acceptance: `docs/01-product/`.
- Kiến trúc runtime và pipeline boundary: `docs/02-architecture/`.
- Hành vi API/domain/data: `services/api/` và `docs/03-domain/` đến `docs/05-data/`.
- Thí nghiệm AI/audio: `services/worker/` và `docs/08-research/`.
- Tương thích cross-language: `packages/contracts/`.
