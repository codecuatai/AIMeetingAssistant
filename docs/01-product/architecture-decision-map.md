# Các quyết định baseline kiến trúc D-01 đến D-12

![Bản đồ kiến trúc quyết định: 3 trụ cột ADR và 12 ràng buộc D-01 đến D-12](../asset/adr-decision-map.png)

Bảng dưới đây chuẩn hóa 12 Quyết định Kiến trúc Cốt lõi (Architectural Decisions D-01 đến D-12) theo **Master PRD v3.0** (AIMEETING-V3.0-MASTER). Đây là baseline/target decision map, không đồng nghĩa mọi implementation đã hoàn tất.

Trạng thái khi đối chiếu code: D-01 và D-07–D-10 có implementation nền tảng; D-02 và D-12 có implementation một phần; D-03 có primitive nhưng chưa nối suppression runtime; D-04 có Faster-Whisper local mặc định, Groq/OpenAI-compatible ASR và text filters nhưng chưa có Soniox; D-05, D-06 và D-11 chưa hoàn thiện. Các target latency, token saving, OOM, hallucination và accuracy phải được xác nhận bằng benchmark riêng.

| Mã QĐ | Chủ đề Kiến trúc | Phương án Kỹ thuật Định hướng (Baseline/Target) | Lý do Kỹ thuật & Giá trị Kỳ vọng |
| --- | --- | --- | --- |
| **D-01** | Ngăn xếp Công nghệ 2 Ngôn ngữ | Chuẩn hóa toàn bộ dự án trên Next.js 15 (TypeScript) và Python FastAPI. | Loại bỏ sự phân mảnh công nghệ, dễ dàng triển khai Web/Cloud và tận dụng tối đa hệ sinh thái AI của Python. |
| **D-02** | Chiến lược Đầu vào Âm thanh Kép | Hỗ trợ đồng thời Web Real-Time Capture (Mic + System Audio) và Offline File Upload. | Đáp ứng trọn vẹn cả nhu cầu trợ lý trực tiếp trong lúc họp và nhu cầu kiểm toán biên bản sau cuộc họp. |
| **D-03** | Khử vọng Hai tầng (Dual-Layer AEC) | Kết hợp EchoGate (tương quan RMS 20ms >= 0.6) và TranscriptEcho (thu hồi câu lặp >= 60% trong 15s). | Triệt tiêu hoàn toàn hiện tượng nhân đôi câu thoại khi âm thanh từ loa ngoài dội ngược vào micro. |
| **D-04** | Nhận dạng Giọng nói 2 Nhánh & 5 Bộ lọc | Kết hợp Soniox Streaming và Faster-Whisper Large-v3-Turbo (int8) đi qua 5 màng lọc chống ảo giác. | Đảm bảo độ trễ thấp khi họp trực tiếp và độ chính xác cao, bảo mật dữ liệu khi xử lý nội bộ. |
| **D-05** | Quản lý VRAM Tuần tự (Sequential VRAM) | Chạy Pyannote 3.1 xong giải phóng VRAM rồi mới nạp Faster-Whisper. | Cho phép chạy toàn bộ pipeline AI nặng trên GPU 4GB–6GB VRAM mà không bao giờ bị lỗi tràn bộ nhớ (OOM). |
| **D-06** | Định danh Người nói HITL 3–5 giây | Cắt mẫu giọng nói rõ nhất 3–5 giây cho từng SPEAKER_XX để người chủ trì nghe và gán tên thật. | Giải quyết triệt để bài toán gán tên người nói chính xác 100% mà không cần thu thập sinh trắc học từ trước. |
| **D-07** | Ánh xạ Bí danh Ngắn [s1..sN] | Ánh xạ UUID câu thoại sang mã ngắn [s1..sN] trước khi đưa vào ngữ cảnh của LLM. | Tiết kiệm > 40% token, ngăn chặn lỗi LLM chép sai mã ID và phục vụ trực tiếp cho nút nhấn Click-to-Seek. |
| **D-08** | Hậu kiểm Tất định validate_summary_with() | Kiểm chứng mã [sN], đối soát trích dẫn và tự tra cứu mốc giờ tại Backend Pydantic. | Đưa tỷ lệ Ảo giác về < 2% và đảm bảo mốc thời gian (Timestamp) chính xác tuyệt đối 100%. |
| **D-09** | Biên bản 8 Nhóm Bảo thủ | Phân tách cứng giữa FINAL Decisions, TENTATIVE Decisions và UNRESOLVED Issues. | Ngăn chặn rủi ro nghiêm trọng khi LLM biến một ý kiến đang tranh luận thành quyết định kỹ thuật đã chốt. |
| **D-10** | Cảnh báo Công việc Vô chủ [⚠️ CHƯA GIAO] | Không đoán mò người nhận khi câu giao việc khuyết chủ ngữ; bật cờ is_unassigned = true. | Khắc phục triệt để tình trạng thất thoát cam kết công việc trong các cuộc họp phần mềm tại Việt Nam. |
| **D-11** | Chuẩn hóa Thời hạn ISO-8601 từ Anchor Date | Quy đổi mọi cụm từ chỉ thời gian tương đối sang chuẩn ISO-8601 dựa trên ngày giờ gốc của cuộc họp. | Giúp dữ liệu ngày hạn chót đồng nhất, sẵn sàng sắp xếp trên Kanban và tích hợp với lịch/Jira. |
| **D-12** | Sóng âm Tức thời với peaks.json | Dùng FFmpeg tính toán trước biên độ sóng âm ra tệp tĩnh peaks.json ngay khi tiếp nhận tệp. | Giúp WaveSurfer.js vẽ thanh sóng âm dài 60 phút trong < 100ms, không gây đơ trình duyệt. |

Đây là decision map mục tiêu được đối chiếu từ PRD, không phải danh sách tính năng đã hoàn tất. Các quyết định đã chấp nhận cho baseline hiện tại nằm trong [tài liệu quyết định kiến trúc](../02-architecture/accepted-decisions.md). Khi thêm quyết định ảnh hưởng đến runtime hoặc compatibility, ghi rõ đường nâng cấp, ảnh hưởng, test/benchmark và phương án quay lại.
