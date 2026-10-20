# Thiết kế giao diện

Thiết kế này mô tả UI hiện tại và hướng phát triển gần. Không giả định WaveSurfer, voice-sample HITL, LiveAssistant hoặc dual-column workspace đã hoàn thiện nếu code chưa có component tương ứng.

## 1. Mục tiêu

Giao diện giúp người dùng mở lại một cuộc họp, đọc bản ghi, nghe lại đúng đoạn cần thiết và xử lý các việc sau cuộc họp mà không phải học thuật ngữ kỹ thuật.

Nguyên tắc chính:

- Mỗi màn hình chỉ có một việc chính.
- Bản ghi chỉ hiển thị bản ghi; nội dung tóm tắt, việc cần làm, quyết định và hỏi đáp nằm ở các tab riêng.
- Dùng tiếng Việt gần gũi: `Bản ghi`, `Việc cần làm`, `Điều đã thống nhất`, `Nghe đoạn liên quan`.
- Màu sắc dùng nền sáng, chữ đậm vừa phải và màu tím nhẹ làm điểm nhấn.
- Mọi nội dung do máy gợi ý đều có trạng thái để người dùng xem lại trước khi lưu hoặc gửi cho nhóm.

## 2. Sơ đồ màn hình

```text
Trợ lý họp
├── Tổng quan
│   ├── Cuộc họp gần nhất
│   ├── Cuộc họp đã lưu
│   └── Việc cần làm cần chú ý
├── Tạo cuộc họp
└── Cuộc họp đã lưu
    └── Chi tiết cuộc họp
        ├── Ghi âm
        ├── Xử lý âm thanh
        ├── Bản ghi
        ├── Tóm tắt
        ├── Việc cần làm
        ├── Quyết định
        └── Hỏi đáp
```

## 3. Thanh bên

Thanh bên luôn hiển thị trên màn hình lớn và gồm:

- tên ứng dụng và mô tả ngắn;
- lối tắt `Tổng quan`;
- lối tắt `Tạo cuộc họp`;
- danh sách `Cuộc họp đã lưu` để mở lại nhanh;
- thông tin tài khoản ở cuối thanh bên.

Trên màn hình nhỏ, thanh bên thu gọn thành các biểu tượng; nội dung cuộc họp vẫn có thể truy cập bằng các tab cuộn ngang.

## 4. Tạo cuộc họp

Màn hình tạo cuộc họp dùng toàn bộ chiều rộng khu vực làm việc, không đặt biểu mẫu trong một thẻ hẹp. Nội dung được sắp xếp theo đúng thứ tự sử dụng, không dùng thanh tiến trình riêng vì người dùng có thể nhìn thấy và điền tất cả thông tin trên cùng một màn hình:

1. `Chọn nội dung`: mặc định là `Tải video hoặc audio`, có vùng kéo-thả lớn, chọn tệp từ máy tính, hiển thị loại tệp, dung lượng và trạng thái sẵn sàng.
2. `Thông tin cuộc họp`: tên, thời gian bắt đầu và múi giờ nằm ở cột bên phải trên màn hình lớn, chuyển xuống bên dưới trên màn hình nhỏ.
3. `Bắt đầu xử lý`: người dùng tiếp tục sau khi đã chọn tệp hoặc chọn ghi âm trực tiếp.

Ghi âm trực tiếp là lựa chọn thứ hai vì sản phẩm cũng phục vụ trường hợp người dùng đã có file video/audio sau cuộc họp. Backend giới hạn upload mặc định 200 MB và kiểm tra lại filename, size, magic bytes.

## 5. Chi tiết màn hình cuộc họp

### Ghi âm

Đây là tab mặc định khi mở cuộc họp, trừ khi URL có hash trỏ tới một tab hợp lệ. Người dùng chọn microphone hoặc microphone cùng âm thanh tab/cửa sổ, ghi âm trong browser, nghe lại file ngay sau khi dừng, rồi upload và chạy pipeline batch. UI chưa hiển thị transcript provisional trong lúc ghi âm.

### Xử lý âm thanh

Đây là tab để người dùng xem các audio artifact và trạng thái pipeline khi API/worker đã cung cấp dữ liệu. Local pipeline có thể tạo decoded/echo-reduced/noise-reduced/VAD/normalized/peaks asset; không coi các artifact này là bằng chứng acoustic AEC production.

### Bản ghi

Tab này hiển thị:

- tên cuộc họp và thời gian;
- ô tìm kiếm trong bản ghi;
- bộ lọc theo người nói;
- từng câu nói cùng mốc thời gian;
- nút nghe lại đoạn liên quan;
- thanh phát ghi âm ở cuối màn hình.

Không hiển thị tóm tắt, việc cần làm hoặc câu hỏi trong màn hình này để người dùng tập trung nghe và đọc.

### Tóm tắt

Hiển thị nội dung ngắn gọn, chủ đề chính, điều đã thống nhất và điều còn bỏ ngỏ. Decision/action có source ID có thể mở lại đoạn ghi âm liên quan; các trường văn bản tự do như overview chưa có citation riêng cho từng ý.

### Việc cần làm

Mỗi việc hiển thị:

- nội dung công việc;
- người phụ trách;
- thời hạn;
- mức độ quan trọng;
- trạng thái chưa có người nhận nếu còn thiếu.

### Quyết định

Chia rõ `Đã thống nhất`, `Cần xem lại` và `Chưa thống nhất`. Không dùng một danh sách chung khiến người dùng nhầm ý kiến đang thảo luận với quyết định cuối cùng.

### Hỏi đáp

Người dùng đặt câu hỏi bằng ngôn ngữ tự nhiên. Câu trả lời cần hiển thị đoạn ghi âm liên quan để người dùng kiểm tra lại.

## 6. Từ ngữ hiển thị

| Không dùng | Dùng thay thế |
| --- | --- |
| Transcript | Bản ghi |
| Action item | Việc cần làm |
| Decision | Quyết định |
| Evidence | Đoạn ghi âm liên quan |
| Review | Xem lại / Duyệt |
| Upload | Tải lên |
| Realtime streaming | Ghi âm trực tiếp |
| Hybrid audit | Ghi âm để xem lại |
| NoteChat | Hỏi về cuộc họp |
| Technical topics | Chủ đề được nhắc tới |

## 7. Thành phần frontend

| Thành phần | File chính | Trách nhiệm |
| --- | --- | --- |
| Thanh bên | `apps/web/src/components/layout/app-shell.tsx` | điều hướng và cuộc họp đã lưu |
| Trang tổng quan | `apps/web/src/components/dashboard/meeting-dashboard.tsx` | tổng quan và danh sách cuộc họp |
| Chi tiết cuộc họp | `apps/web/src/components/workspace/meeting-workspace.tsx` | bảy tab nội dung và thanh phát |
| Tạo cuộc họp | `apps/web/src/components/meetings/new-meeting-form.tsx` | tạo phiên họp mới |
| Kiểu dữ liệu màn hình | `apps/web/src/features/meetings/model.ts` | dữ liệu dùng chung giữa các thành phần |
| Kiểu dáng | `apps/web/src/app/globals.css` | màu sắc, khoảng cách, đáp ứng màn hình |

## 8. Trạng thái cần giữ khi phát triển tiếp

Mỗi màn hình mới phải có tối thiểu các trạng thái: đang tải, chưa có dữ liệu, có lỗi, dữ liệu dài, thao tác thành công và thao tác cần xác nhận. Không đưa dữ liệu máy gợi ý thành nội dung đã chốt nếu người dùng chưa duyệt.
