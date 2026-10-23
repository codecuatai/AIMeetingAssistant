# AI Meeting Assistant — bắt đầu ở đây

**Dự án làm gì?** Bạn tải file họp hoặc ghi âm trên trình duyệt. Hệ thống tạo bản ghi lời nói. Khi bật tính năng LLM, hệ thống còn có thể gợi ý bản tóm tắt, quyết định và việc cần làm. Khi cần kiểm tra một ý, bạn có thể mở lại đoạn âm thanh liên quan.

```text
Ghi âm / tải file → Xử lý âm thanh → Bản ghi → AI gợi ý → Người dùng xem lại
```

**Hiện trạng:** đây là bản chạy thử trên máy cá nhân. Có thể tạo cuộc họp, tải hoặc ghi âm, xử lý bản ghi, xem gợi ý và hỏi đáp cơ bản. Độ chính xác của nhận dạng giọng nói, phân biệt người nói và tóm tắt chưa được đo trên bộ dữ liệu họp thực tế. Nội dung AI tạo ra cần người dùng kiểm tra trước khi chia sẻ.

**Dữ liệu thật:** bản cài hiện tại chưa có đủ phân quyền, bảo vệ dữ liệu và hạ tầng để dùng nguyên trạng cho cuộc họp nhạy cảm. Xem [điều kiện cần trước khi triển khai](07-operations/self-hosted-deployment.md).

## Bạn muốn làm gì?

| Nhu cầu | Đọc trang này |
| --- | --- |
| Chạy thử nhận dạng lời nói trên Windows, chưa biết kỹ thuật | [Tutorial từng bước cho người mới](tutorial-chay-asr-cho-nguoi-moi.md) |
| Chạy cả bản tóm tắt và các tính năng LLM | [Hướng dẫn chạy toàn bộ hệ thống](../README.md#khởi-động-toàn-bộ-dự-án-trên-windows-môi-trường-phát-triển) |
| Gặp lỗi khi cài hoặc muốn chạy từng service | [Hướng dẫn chi tiết](00-getting-started.md) |
| Chuẩn bị đưa lên máy chủ | [Điều kiện triển khai](07-operations/self-hosted-deployment.md) |
| Bắt đầu sửa code | [Bản đồ code](02-architecture/codebase-guide.md) |

## Tài liệu chuyên sâu

Chỉ mở phần bạn đang cần. Những tài liệu này dành cho người phát triển hoặc người đánh giá dự án:

- **Sản phẩm:** [Mục tiêu và phạm vi trong PRD](01-product/master-prd.md); [các kiểu cuộc họp Agile](features/agile-meeting-summaries.md). PRD mô tả mục tiêu, không phải tất cả đã chạy được.
- **Cách hệ thống hoạt động:** [Kiến trúc](02-architecture/system-architecture.md), [các tính năng chính](features/core-features.md), [từng bước xử lý âm thanh](features/audio-processing-flow.md).
- **Xây dựng và vận hành:** [API](04-api/api-contract.md), [dữ liệu](05-data/data-model.md), [bảo mật](06-security/security-privacy.md), [chất lượng và phát hành](07-operations/quality-and-release.md).
- **Quyết định và nghiên cứu:** [quyết định kiến trúc đã chấp nhận](02-architecture/accepted-decisions.md), [thí nghiệm cần làm](08-research/experiments.md).

Bản đặc tả gốc nằm tại [source/AI_Meeting_Assistant_v3.docx](source/AI_Meeting_Assistant_v3.docx); hình minh họa nằm trong `asset/`. Khi tài liệu mục tiêu và hành vi hiện tại khác nhau, code và test xác định trạng thái đã triển khai.
