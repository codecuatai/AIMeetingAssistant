# Tài liệu AI Meeting Assistant

AI Meeting Assistant nhận audio cuộc họp, tạo transcript và gợi ý nội dung có nguồn dẫn để người dùng kiểm tra. Bắt đầu ở [README repository](../README.md) nếu bạn muốn chạy thử ngay.

**Hiện trạng:** đây là MVP cho môi trường phát triển. Các tài liệu PRD, lộ trình và kiến trúc đích mô tả cả phần chưa triển khai. Khi cần xác định hành vi hiện tại, đối chiếu code, test và [bảng trạng thái](00-getting-started.md#2-trạng-thái-hiện-tại). Không dùng cấu hình Compose hiện tại cho dữ liệu họp nhạy cảm.

## Đọc theo nhu cầu

| Bạn cần                                        | Bắt đầu từ                                                                                                                        |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Chạy toàn bộ hệ thống hoặc xử lý lỗi           | [Hướng dẫn bắt đầu](00-getting-started.md)                                                                                        |
| Chọn API, local hoặc auto và tự gộp nhãn giọng | [Cấu hình `AI_MODE`](07-operations/ai-mode-configuration.md) và [tra cứu biến môi trường](07-operations/environment-reference.md) |
| Hiểu luồng xử lý và ranh giới service          | [Kiến trúc hệ thống](02-architecture/system-architecture.md) và [ranh giới pipeline](02-architecture/pipeline-boundaries.md)      |
| Tìm chỗ sửa code                               | [Hướng dẫn codebase](02-architecture/codebase-guide.md) và [hướng dẫn đóng góp](../CONTRIBUTING.md)                               |
| Xem điều kiện triển khai và chất lượng         | [Tự host](07-operations/self-hosted-deployment.md) và [chất lượng, phát hành](07-operations/quality-and-release.md)               |

## Danh mục tài liệu

### Sản phẩm và tính năng

- [Master PRD](01-product/master-prd.md): yêu cầu và kiến trúc mục tiêu, không phải danh sách tính năng đã hoàn thành.
- [Bản đồ quyết định kiến trúc](01-product/architecture-decision-map.md): liên kết quyết định D-01 đến D-12.
- [Các tính năng chính](features/core-features.md): phạm vi và tình trạng theo tính năng.
- [Quy trình xử lý âm thanh](features/audio-processing-flow.md): các bước từ ghi âm đến transcript.
- [Kế hoạch sửa ASR thiếu lời và dừng sớm](features/asr-completeness-and-missing-speech-plan.md): bằng chứng Video 11, điều tra điểm mất chữ, sửa filter/timestamp, chia file và nghiệm thu.
- [Kế hoạch ghi âm trực tiếp và ASR streaming](features/live-recording-streaming-plan.md): hiện chữ theo từ/nhóm từ với mục tiêu khoảng 1 giây qua API streaming; partial/final, khôi phục phiên, benchmark và rollout.
- [Định hướng Audio → Text](features/audio-to-text-roadmap.md), [phân biệt người nói](features/diarization.md) và [gán tên người nói](features/speaker-identification.md): hướng phát triển và giới hạn.
- [Đặc tả Doanh nghiệp, Phòng ban, Teamwork và Voice Enrollment](features/enterprise-department-voice-enrollment-spec.md): kiến trúc đa tổ chức, mã doanh nghiệp, phân quyền Admin nội bộ, vòng đời nhân viên và đăng ký/nhận diện giọng nói qua WeSpeaker.
- [Kế hoạch cải thiện Nhận diện Giọng nói Realtime & Nhiều người nói](features/realtime-voiceprint-identification-plan.md): khắc phục nhận diện realtime theo doanh nghiệp, chống gộp nhiều người vào 1 đoạn, trích đa cửa sổ và ngưỡng đối chiếu.
- [Đặc tả Trò chuyện Nội bộ theo Phòng ban & Doanh nghiệp](features/department-chat-collaboration-spec.md): tự động tạo/đồng bộ kênh Chung và kênh Phòng ban theo vòng đời duyệt nhân sự, chat realtime qua WebSocket + Redis Pub/Sub, tự đăng biên bản họp và hỏi đáp `@AI` theo phạm vi kênh.
- [Đặc tả Nghe & Kiểm định Mẫu Giọng nói trong Quản trị Doanh nghiệp](features/admin-voice-sample-qa-spec.md): cho phép Admin doanh nghiệp nghe inline file mẫu giọng nói có xác thực và audit log, xem chỉ số chất lượng, cảnh báo trùng giọng nội bộ và yêu cầu nhân viên thu lại mẫu.
- [Đặc tả Mô hình 3 Vai trò (`ADMIN` / `MANAGER` / `MEMBER`), Admin Cấp phát Tài khoản & Đổi mật khẩu](features/enterprise-3-role-admin-provisioning-spec.md): rút gọn từ 5 role về 3 role chuẩn doanh nghiệp, xóa trang tự đăng ký công khai, cho Admin tạo/đặt lại mật khẩu nhân viên, chặn `MEMBER` tạo cuộc họp và bổ sung đổi mật khẩu cá nhân.
- [Tóm tắt cuộc họp Agile](features/agile-meeting-summaries.md): khái niệm nghiệp vụ và cách áp dụng.

### Thiết kế kỹ thuật

- [Quyết định kiến trúc đã chấp nhận](02-architecture/accepted-decisions.md) và [kế hoạch chuyển `AI_MODE`](02-architecture/ai-mode-migration-plan.md).
- [Công nghệ và trạng thái triển khai](02-architecture/technology-stack.md), [kiến trúc hệ thống](02-architecture/system-architecture.md), [ranh giới pipeline](02-architecture/pipeline-boundaries.md) và [hướng dẫn codebase](02-architecture/codebase-guide.md).
- [Mô hình domain](03-domain/domain-model.md), [API contract](04-api/api-contract.md), [mô hình dữ liệu](05-data/data-model.md) và [bảo mật, quyền riêng tư](06-security/security-privacy.md).
- [Thiết kế giao diện](09-frontend/ui-design.md).

### Vận hành, nghiên cứu và báo cáo

- [Sửa ASR thiếu lời và dừng sớm ngày 30/10/2026](report/asr-completeness-fix-2026-10-30.md): chia file có ngữ cảnh, giữ lời bị filter loại, kiểm tra timestamp và kết quả chạy lại Video 11.
- [Cấu hình API/local/auto và đối chiếu người nói](07-operations/ai-mode-configuration.md), [biến môi trường](07-operations/environment-reference.md), [tự host](07-operations/self-hosted-deployment.md) và [chất lượng, phát hành](07-operations/quality-and-release.md).
- [Báo cáo cập nhật ngày 29/10/2026](report/ai-auto-and-speaker-corrections-2026-10-29.md): quota fallback, sửa câu ngắn, tự động/thủ công gộp nhãn và kết quả E2E với model local thật.
- [Báo cáo triển khai bản ghi trực tiếp ngày 30/10/2026](report/live-recording-streaming-implementation-2026-10-30.md): preview chunk 2,5 giây, mốc thời gian, kiểm thử và giới hạn diarization live.
- [Báo cáo E2E spinner realtime ngày 30/10/2026](report/realtime-spinner-e2e-2026-10-30.md): xác nhận spinner đang animate ở Ghi âm, xử lý âm thanh trực tiếp và ASR; kiểm tra UI không hiện transcript tạm.
- [Báo cáo hiển thị transcript realtime ngày 30/10/2026](report/realtime-transcript-display-2026-10-30.md): transcript từ từng chunk xuất hiện ngay trong danh sách Bản ghi trước khi dừng; E2E xác nhận và ghi rõ giới hạn diarization.
- [Báo cáo PCM/API streaming ngày 30/10/2026](report/pcm-streaming-implementation-2026-10-30.md): chữ cập nhật trực tiếp, reconnect/rotation, khôi phục audio và số đo pilot; phân biệt kết quả thực tế với SLA mục tiêu.
- [Kế hoạch thí nghiệm](08-research/experiments.md): cách đo chất lượng trước khi công bố kết quả.
- [Báo cáo triển khai diarization](report/diarization-implementation.md), [thử Nemotron 3](report/nemotron-3-diarization.md), [đánh giá video 11](report/video-11-diarization-evaluation.md) và [báo cáo Daily Scrum 24/10/2026](report/report1.md): kết quả tại thời điểm ghi nhận.
- [Tài liệu nguồn](source/README.md): bản DOCX gốc và vai trò của nó.

Các hình minh họa nằm trong `asset/`. [Tài liệu nguồn DOCX](source/AI_Meeting_Assistant_v3.docx) được giữ để đối chiếu; tài liệu Markdown và code là nơi cập nhật thiết kế và triển khai hiện tại.
