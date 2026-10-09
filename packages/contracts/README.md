# Contract dùng chung

Package này là boundary cross-language giữa Next.js, FastAPI và worker.

## Quy tắc

- Thêm schema version mới thay vì âm thầm thay đổi ý nghĩa của field hiện có.
- Giữ tên wire ở dạng `camelCase`; Python model dùng alias thay vì để `snake_case` lọt ra public API.
- Reference tới source luôn dùng format alias local của meeting là `s1`, `s2`, ... . UUID nội bộ không bao giờ đi vào LLM prompt hoặc UI evidence link.
- `startTime` và `endTime` được backend hydrate từ source utterance. Client và model không được tự ghi các giá trị này.
- Output được tạo ra là proposal cho tới khi human review gate thay đổi state của action item.
- Event payload tuân theo cùng kỷ luật versioning với REST response. Consumer phải deduplicate theo `eventId` vì queue có semantics at-least-once.

## Tương thích

API nên công khai contract version đang hoạt động trong `X-Contract-Version` và chỉ chấp nhận version mà endpoint khai báo hỗ trợ. Breaking change cần route `/api/v2` mới hoặc contract version mới kèm migration note.
