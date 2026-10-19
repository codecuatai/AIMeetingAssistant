# TÀI LIỆU ĐẶC TẢ YÊU CẦU SẢN PHẨM & KIẾN TRÚC KỸ THUẬT (MASTER PRD)

> **Phạm vi của tài liệu:** Đây là đặc tả mục tiêu hợp nhất v3.0, được chuyển từ `docs/source/AI_Meeting_Assistant_v3.docx`. Tên model, ngưỡng NFR/KPI, release gate và các tính năng P0/P1/P2 trong tài liệu là yêu cầu/target, không phải bằng chứng rằng code hiện tại đã đạt. Trạng thái triển khai phải đọc tại `docs/00-getting-started.md`, `docs/02-architecture/technology-stack.md`, `docs/04-api/api-contract.md` và `docs/07-operations/quality-and-release.md`.
## AI MEETING ASSISTANT
### Nghiên cứu hệ thống trợ lý thông minh hỗ trợ nhận dạng, tóm tắt và quản lý công việc từ cuộc họp Daily


| Thuộc tính Tài liệu | Nội dung Chi tiết |
| --- | --- |
| Mã hiệu Tài liệu | AIMEETING-V3.0-MASTER (Bản Hợp nhất Chính thức từ v1.2 & v2.0) |
| Phiên bản & Trạng thái | Version 3.0 — Baseline Chính thức (Đã đồng bộ cấu trúc, chuẩn hóa cỡ chữ & loại bỏ trùng lặp) |
| Lĩnh vực Ứng dụng | Kỹ thuật Phần mềm (Software Outsourcing), Quản trị Dự án Agile & Nghiên cứu Khoa học (NLP/Speech) |
| Kiến trúc Vận hành | Hybrid Dual-Mode: Chế độ 1 (Web Real-Time Streaming) & Chế độ 2 (Offline Post-Meeting Audit) |
| Ngăn xếp Công nghệ | Frontend: Next.js 15 (TypeScript, WaveSurfer.js) \| Backend: Python FastAPI, Pydantic v2, PostgreSQL 16 (pgvector) |

## TÓM TẮT ĐIỀU HÀNH (EXECUTIVE SUMMARY)

AI Meeting Assistant  là hệ thống trợ lý cuộc họp thông minh thế hệ mới được thiết kế chuyên biệt cho môi trường Gia công Phần mềm (Software Outsourcing) tại Việt Nam. Tài liệu phiên bản 3.0 này hợp nhất toàn diện thế mạnh của Kiến trúc Kiểm toán Hậu kỳ Độ chính xác cao (từ phiên bản v1) và Kiến trúc Thu âm Thời gian thực, Khử vọng Kép & Dịch thuật Trực tiếp trên nền tảng Web (từ phiên bản v2) trên một ngăn xếp 2 ngôn ngữ duy nhất: Next.js 15 (TypeScript) và Python FastAPI.

Khác biệt hoàn toàn với các công cụ ghi chú thương mại vốn chỉ tóm tắt văn xuôi tự do và thường xuyên mắc lỗi 'ảo giác' (hallucination), AI Meeting Assistant v3.0 giải quyết triệt để 5 bài toán cốt lõi của kỹ nghệ phần mềm: (1) Nhận dạng chính xác tiếng Việt trộn lẫn thuật ngữ IT (Code-switching) kết hợp 5 màng lọc chống ảo giác Whisper; (2) Khử vọng âm thanh 2 tầng (EchoGate & TranscriptEcho) khi thu đồng thời Micro và Âm thanh hệ thống; (3) Phân tách người nói đa chế độ kèm giao diện nghe mẫu giọng 3–5 giây (Human-in-the-Loop); (4) Trích xuất biên bản 8 nhóm bảo thủ phân ranh giới rõ ràng giữa Quyết định đã chốt (FINAL), Tạm thời (TENTATIVE) và Chưa ngã ngũ (UNRESOLVED), cùng danh sách Action Items chuẩn Agile có cảnh báo đỏ [⚠️ CHƯA GIAO] cho công việc vô chủ; và (5) Cơ chế hậu kiểm tất định validate_summary_with() neo mọi thông tin vào mã câu thoại [s1..sN] để người dùng nhấp chuột nghe lại ngay lập tức (Click-to-Seek).

> [!IMPORTANT]
> **[KIẾN TRÚC BẤT BIẾN] BẰNG CHỨNG BẮT BUỘC & HẬU KIỂM TẤT ĐỊNH (EVIDENCE-FIRST & ZERO-HALLUCINATION)**
>
> 1. **Cấm LLM tự sinh mốc thời gian (Timestamp):** Mọi câu thoại sau khi căn chỉnh được Backend gán mã bí danh ngắn [s1, s2, ..., sN]. LLM chỉ được phép trích xuất mã nguồn [sN] và câu trích dẫn nguyên văn (exact_quote).
> 2. **Đối soát Tất định tại Backend:** Hàm alidate_summary_with() của FastAPI/Pydantic tự động kiểm tra sự tồn tại của [sN], đối chiếu độ khớp của trích dẫn và tự động tra cứu mốc giờ (start_time, end_time) chính xác 100% từ Cơ sở dữ liệu. Mọi mục tóm tắt không có bằng chứng hợp lệ đều bị loại bỏ hoàn toàn trước khi hiển thị lên giao diện.

## CẤU TRÚC TỔNG QUAN TÀI LIỆU (DOCUMENT STRUCTURE)


| Phần | Tên Phần Nội dung | Trọng tâm Kỹ thuật & Nghiệp vụ |
| --- | --- | --- |
| Phần 1 | Bối cảnh, Mục tiêu & Phân tích Đối thủ (Gap Analysis) | 5 nỗi đau thực tiễn trong họp IT, mục tiêu NCKH, giới hạn phạm vi & Ma trận đối sánh (Hình 1). |
| Phần 2 | Chân dung Người dùng & Nhu cầu Nghiệp vụ (Personas) | Đặc tả 4 nhóm người dùng: Chủ trì (PM/Tech Lead), Kỹ sư (Dev/QA), Người vào trễ, Hội đồng NCKH. |
| Phần 3 | Phạm vi Sản phẩm & Phân tầng Ưu tiên (P0 / P1 / P2) | Phân bổ lộ trình tính năng hợp nhất giữa MVP Cốt lõi (P0), Tương tác Nâng cao (P1) và Mở rộng (P2). |
| Phần 4 | Kiến trúc Hệ thống & Đường ống Xử lý 5 Giai đoạn | Pipeline 5 giai đoạn (Hình 2), Ngăn xếp 4 tầng Next.js + FastAPI (Hình 3) & Hậu kiểm [s1..sN] (Hình 4). |
| Phần 5 | Tổ hợp Mô hình AI & Thuật toán Xử lý Tín hiệu | Đặc tả mô hình ASR, Diarization, Translation, LLM Agents và chế độ vận hành Cloud / Local. |
| Phần 6 | Đặc tả Yêu cầu Chức năng (FR-01..FR-20) & Trạng thái | Bảng 20 yêu cầu chức năng hợp nhất kèm tiêu chí nghiệm thu và vòng đời trạng thái thực thể. |
| Phần 7 | Kịch bản Họp Mẫu & Hợp đồng Dữ liệu Đầu ra (JSON) | Kịch bản họp Sprint 14 Hotfix thực tế, bảng Ground Truth đầu ra và JSON Schema chuẩn Pydantic v2. |
| Phần 8 | Quy tắc Nghiệp vụ & Kiểm soát Chất lượng (BR-01..BR-10) | 10 quy tắc nghiệp vụ bất biến về chống ảo giác, cảnh báo task vô chủ và chuẩn hóa ISO-8601. |
| Phần 9 | Đặc tả Trải nghiệm Người dùng & Giao diện (UI/UX) | Thiết kế Workspace 2 cột, sóng âm WaveSurfer.js <100ms, Click-to-Seek 2 chiều & HITL 3–5 giây. |
| Phần 10 | Yêu cầu Phi Chức năng (NFR) & Quản trị Chi phí (FinOps) | Chỉ tiêu hiệu năng thời gian thực, quản lý VRAM và bảng dự toán chi phí cho 1 giờ họp. |
| Phần 11 | Chỉ số Thành công (KPIs) & Kịch bản Nghiệm thu (AT) | Hệ thống thước đo WER, DER, F1-Score, Hallucination Rate và 8 kịch bản kiểm thử nghiệm thu. |
| Phần 12 | Ma trận Rủi ro & Phương án Dự phòng Kỹ thuật | Nhận diện 6 rủi ro kỹ thuật trọng yếu (OOM, đứt mạng, vọng âm, lỗi JSON...) và cơ chế tự phục hồi. |
| Phần 13 | Kế hoạch Phát hành (G0–G4) & Kịch bản Demo 5 Phút | 5 cổng kiểm soát chất lượng (Release Gates) và kịch bản trình diễn trực tiếp trước Hội đồng. |
| Phần 14 | Quyết định Kiến trúc (D-01..D-12) & Thực nghiệm NCKH | 12 quyết định thiết kế đã chốt, 4 thí nghiệm đối chứng (Ablation Studies) và Tài liệu tham khảo. |


---

## ▌ PHẦN 1: BỐI CẢNH, MỤC TIÊU & PHÂN TÍCH ĐỐI THỦ CẠNH TRANH


### 1.1. Bối cảnh Thực tiễn & 5 Nỗi đau Cốt lõi trong Họp Kỹ thuật Phần mềm

Trong ngành công nghiệp Gia công Phần mềm (Software Outsourcing) và phát triển sản phẩm theo quy trình Agile/Scrum, mỗi nhóm dự án trải qua trung bình từ 8 đến 15 giờ họp kỹ thuật mỗi tuần (Sprint Planning, Daily Standup, Architecture Review, Bug Triage, Post-mortem). Tuy nhiên, quá trình chuyển hóa nội dung thảo luận thành hành động thực thi đang gặp 5 rào cản nghiêm trọng:

1. Thất thoát cam kết & Hiệu ứng 'Cha chung không ai khóc' (Unassigned Tasks & Implicit Subject): Trong văn hóa giao tiếp tiếng Việt, các kỹ sư thường phát biểu câu tỉnh lược chủ ngữ (ví dụ: 'Tối nay phải viết xong kịch bản stress-test 5.000 CCU nhé' hoặc 'Cần kiểm tra lại cấu hình Redis pool'). Khi kết thúc cuộc họp, các công việc không được gán đích danh người chịu trách nhiệm thường bị bỏ quên, dẫn đến trễ hạn phát hành (Release Delay).

2. Hiện tượng Trộn mã Ngôn ngữ & Thuật ngữ Chuyên ngành (Code-Switching & Technical Jargon): Kỹ sư Việt Nam liên tục đan xen tiếng Việt với thuật ngữ tiếng Anh chuyên ngành (refactor, hotfix, pod, latency, k6, CCU, staging, deadlock, race condition). Các mô hình nhận dạng giọng nói (ASR) phổ thông thường phiên âm sai các từ khóa này thành từ tiếng Việt đồng âm vô nghĩa, làm hỏng toàn bộ ngữ cảnh kỹ thuật.

3. Nhiễu Vọng Âm thanh Kép (Acoustic Crosstalk/Echo) & Nói Chồng lấn (Overlapping Speech): Khi thu âm trực tiếp trên máy tính bằng cả Micro cá nhân và Âm thanh hệ thống (System Audio), tiếng của người họp từ xa phát ra loa ngoài dễ bị Micro thu ngược lại tạo thành bản sao trễ 40–200ms, khiến ASR nhân đôi câu thoại. Đồng thời, các cuộc tranh luận kỹ thuật gay gắt thường có 2–3 người nói đè lên nhau.

4. Hiện tượng 'Ảo giác' của Mô hình Ngôn ngữ Lớn (LLM Hallucination & Unverified Decisions): Khi yêu cầu LLM tóm tắt bản ghi âm dài bằng một câu lệnh đơn giản (Single-Prompt), mô hình rất dễ tự suy diễn người nhận việc, tự bịa ra mốc thời gian (timestamp) sai lệch, hoặc nguy hiểm hơn là đánh đồng một ý kiến đề xuất đang tranh luận thành Quyết định kỹ thuật đã chốt (FINAL Decision).

5. Đứt gãy Ngữ cảnh khi Tham gia Muộn (Late-Joiner Context Loss) & Chi phí Rà soát Thủ công: Thành viên vào họp muộn 15–20 phút thường làm gián đoạn cuộc họp để hỏi lại từ đầu. Sau cuộc họp, PM/Tech Lead phải mất 30–45 phút nghe lại băng ghi âm để kiểm chứng xem ai đã nói câu gì vào phút thứ mấy vì các công cụ hiện tại không có liên kết nhảy âm thanh (Click-to-Seek) chính xác.


### 1.2. Mục tiêu Sản phẩm (Product Goals) & Mục tiêu Khoa học (NCKH Goals)


| Nhóm Mục tiêu | Chỉ tiêu Định lượng & Định tính Cụ thể | Giá trị Mang lại cho Doanh nghiệp & NCKH |
| --- | --- | --- |
| Mục tiêu Sản phẩm (Product Engineering) | • Cung cấp nền tảng Web hoàn chỉnh hỗ trợ cả Thu âm Trực tiếp (Real-time) và Tải tệp Hậu kỳ (Offline <= 200MB).• Tự động trích xuất Biên bản 8 nhóm bảo thủ và bảng Action Items chuẩn Agile.• Tích hợp sóng âm tương tác (< 100ms) và cơ chế Click-to-Seek chính xác 100%. | Giảm >= 70% thời gian lập và rà soát biên bản họp của PM/Tech Lead; ngăn chặn 100% tình trạng bỏ sót công việc chưa có người nhận. |
| Mục tiêu Khoa học (Scientific Research) | • Đạt tỷ lệ lỗi từ (WER) <= 12% trên tập dữ liệu họp kỹ thuật tiếng Việt có Code-switching.• Đạt điểm F1-Score >= 0.85 cho bài toán trích xuất Action Items và Recall >= 90% cho phát hiện Task vô chủ.• Kéo tỷ lệ Ảo giác (Hallucination Rate) xuống < 2% nhờ cơ chế [s1..sN] và hậu kiểm tất định. | Đóng góp quy trình kết hợp Đa tác nhân (Extractor + Verifier) với Kiểm chứng Tất định (Deterministic Grounding) có thể tái lập và công bố khoa học. |


### 1.3. Giới hạn Phạm vi — Những gì Hệ thống Chủ động Không làm (Out of Scope)

Không sử dụng Bot ảo tự động xâm nhập phòng họp (Zero Meeting-Bot Intrusion): Hệ thống không dùng bot tự động gọi vào Zoom/Google Meet/MS Teams như Otter hay Fireflies nhằm tránh tâm lý e ngại bảo mật của khách hàng Outsourcing. Việc thu âm được thực hiện minh bạch qua Web Audio API trên trình duyệt của người chủ trì hoặc tải lên tệp ghi âm hợp lệ.

Không lưu trữ sinh trắc học giọng nói vĩnh viễn trái phép (Privacy-by-Design): Hệ thống chỉ sử dụng vector đặc trưng giọng nói tạm thời trong phạm vi phiên họp và cắt mẫu âm thanh 3–5 giây để người dùng gán tên (HITL), không xây dựng cơ sở dữ liệu nhận diện sinh trắc học ngầm.

Không tự động tạo Ticket lên Jira/GitLab khi chưa qua bước con người xác nhận (No Blind Automation): Mọi Action Item do AI đề xuất đều ở trạng thái 'Proposed' cho đến khi PM/Tech Lead rà soát và nhấn xác nhận trên giao diện.


### 1.4. Phân tích Đối thủ Cạnh tranh & Khoảng trống Công nghệ (Gap Analysis)


| Tiêu chí Đánh giá | Microsoft Copilot (Teams) | Otter.ai / Fireflies.ai | FPT.AI / Vbee (Nội địa) | AI Meeting Assistant v3.0 (Hệ thống Đề xuất) |
| --- | --- | --- | --- | --- |
| Phương thức Thu nhận Âm thanh | Khóa chặt trong hệ sinh thái Microsoft 365 trả phí cao. | Dùng Bot ảo nhảy vào phòng họp; dễ bị chặn bởi chính sách bảo mật. | Chủ yếu xử lý tệp tải lên hoặc API STT đơn lẻ. | Hybrid Kép: Thu trực tiếp trên Web (Mic + System Audio) & Upload tệp Offline <= 200MB. |
| Khử vọng Kép & Chống Ảo giác ASR | Hộp đen đóng kín; không xử lý được khi họp qua loa ngoài. | Dễ nhân đôi câu thoại khi thu qua loa ngoài laptop. | Chỉ có VAD cơ bản; dễ sinh câu lặp vô nghĩa khi nhiễu. | Khử vọng 2 tầng (EchoGate 20ms + TranscriptEcho) + 5 màng lọc chống ảo giác Whisper. |
| Tiếng Việt Trộn Mã IT (Code-Switching) | Trung bình; thường nhận sai các từ viết tắt kỹ thuật (k6, CCU, pod). | Rất kém với tiếng Việt; làm biến dạng hoàn toàn câu thoại kỹ thuật. | Tốt tiếng Việt phổ thông nhưng thiếu từ điển chuyên ngành phần mềm. | Tối ưu hóa sâu với Soniox / Faster-Whisper Large-v3-Turbo + Nạp IT Domain Glossary. |
| Phân tách & Gán tên Người nói (HITL) | Dựa vào tài khoản Teams; sai khi nhiều người ngồi chung phòng. | Không có giao diện nghe mẫu giọng ngắn để gán tên tiếng Việt. | Gặp khó khăn lớn khi >= 3 người nói chồng lấn (Overlapping speech). | Pyannote 3.1 + Majority-Overlap Alignment + Giao diện nghe mẫu giọng 3–5s đổi tên tức thì. |
| Biên bản Kỹ thuật & Cảnh báo Task Vô chủ | Tóm tắt văn xuôi tự do; không tách FINAL vs UNRESOLVED. | Hay gán nhầm người nêu vấn đề thành người nhận việc. | Không hỗ trợ bóc tách thực thể quản lý dự án Agile. | Biên bản 8 nhóm bảo thủ (tách FINAL / UNRESOLVED) + Cảnh báo đỏ [⚠️ CHƯA GIAO]. |
| Kiểm chứng Nguồn & Trợ lý Vào Muộn | Không neo từng dòng tóm tắt về đúng mốc âm thanh gốc. | Thiếu cơ chế hậu kiểm tất định loại bỏ câu trích dẫn bịa đặt. | Không có tính năng tóm tắt cho người vào muộn hay Q&A. | Hậu kiểm tất định validate_summary_with([s1..sN]) + Click-to-Seek + Late-Joiner 30s. |


![Hình 1: Ma trận đối sánh năng lực cạnh tranh và khoảng trống công nghệ](../asset/prd-v3-hinh-1-gap-analysis.png)


---

## ▌ PHẦN 2: CHÂN DUNG NGƯỜI DÙNG & NHU CẦU NGHIỆP VỤ (PERSONAS)

Hệ thống được thiết kế xoay quanh 4 nhóm người dùng thực tế trong quy trình phát triển phần mềm và đánh giá học thuật, đảm bảo mỗi tính năng đều giải quyết trực tiếp một nhu cầu công việc cụ thể:


| Chân dung (Persona) | Vai trò & Đặc điểm | Nỗi đau Hiện tại (Pain Points) | Nhu cầu Nghiệp vụ Cốt lõi (User Stories & Value) |
| --- | --- | --- | --- |
| 1. Người Chủ trì (Tech Lead / PM / Scrum Master) | Điều phối cuộc họp kỹ thuật, chốt kiến trúc và phân bổ công việc cho cả nhóm. | Vừa phải dẫn dắt tranh luận vừa phải ghi chép; dễ bỏ sót các task chưa gán tên người làm; mất 45 phút sau họp để soạn biên bản. | • Muốn hệ thống tự động tách biệt các quyết định Đã chốt (FINAL) và Chưa chốt (UNRESOLVED).• Muốn nhìn thấy ngay cờ đỏ [⚠️ CHƯA GIAO] cho các task bị bỏ ngỏ chủ ngữ.• Muốn nghe mẫu giọng 3–5s để gán tên thành viên trong 10 giây và xuất biên bản chuẩn Agile. |
| 2. Kỹ sư Phần mềm (Backend / Frontend / QA / DevOps) | Trực tiếp thảo luận giải pháp kỹ thuật, báo cáo lỗi và nhận các đầu việc (Action Items). | Nhận biên bản họp mơ hồ, không rõ bối cảnh kỹ thuật tại sao lại chốt phương án đó, hoặc bị gán nhầm task chỉ vì mình là người phát hiện bug. | • Muốn hệ thống không gán nhầm người nêu vấn đề thành người làm.• Muốn nhấp vào mã [sN] trên thẻ công việc để nghe lại đúng 15 giây thảo luận gốc (Click-to-Seek).• Muốn xem bản dịch tiếng Việt chuẩn xác khi họp với khách hàng nước ngoài. |
| 3. Thành viên Vào Muộn (Late-Joiner Participant) | Kỹ sư hoặc Quản lý tham gia trễ 15–20 phút do kẹt xử lý sự cố (Incident) hoặc trùng lịch họp. | Vào phòng họp không nắm được ngữ cảnh trước đó; nếu hỏi lại sẽ làm đứt mạch thảo luận của 10 người khác. | • Muốn bấm nút 'Tóm tắt 30s (Late-Joiner Briefing)' hoặc hỏi nhanh LiveAssistant để nắm ngay các quyết định và công việc đã bàn từ đầu buổi đến thời điểm hiện tại. |
| 4. Hội đồng Nghiệm thu (Giám khảo NCKH / Kiểm toán) | Đánh giá tính khoa học, độ tin cậy, khả năng chống ảo giác và giá trị thực tiễn của đề tài. | Các đề tài AI thông thường chỉ gọi API LLM đơn giản (Wrapper), thiếu kiểm chứng định lượng và không giải quyết được lỗi bịa đặt thông tin. | • Muốn kiểm chứng cơ chế hậu kiểm tất định validate_summary_with() loại bỏ 100% trích dẫn sai.• Muốn xem các chỉ số thực nghiệm chuẩn (WER, DER, F1-Score, Ablation Studies) rõ ràng, minh bạch. |


---

## ▌ PHẦN 3: PHẠM VI SẢN PHẨM & PHÂN TẦNG ƯU TIÊN (SCOPE & PRIORITIZATION)

Để đảm bảo tiến độ nghiên cứu khoa học và chất lượng kỹ thuật ở mức Production-Ready, toàn bộ tính năng sau khi hợp nhất được phân bổ thành 3 tầng ưu tiên rõ ràng (P0, P1, P2):


| Phân tầng | Nhóm Chức năng Hợp nhất | Chi tiết Kỹ thuật Cần Đạt (Deliverables) |
| --- | --- | --- |
| P0 — Cốt lõi Bắt buộc (Core Baseline cho MVP & Nghiệm thu NCKH) | 1. Tiếp nhận Âm thanh Kép & Khử vọng 2 Tầng2. Nhận dạng Giọng nói 2 Nhánh & 5 Bộ lọc Whisper3. Phân tách Người nói & Định danh HITL 3–5s4. Trích xuất 8 Nhóm Bảo thủ & Hậu kiểm [s1..sN]5. Workspace 2 Cột & Đồng bộ Click-to-Seek | • Hỗ trợ cả Thu âm Trực tiếp trên trình duyệt (Mic + System Audio 16kHz) và Upload tệp Offline (.wav, .mp3, .mp4, .m4a <= 200MB) kèm tạo peaks.json < 100ms.• Vận hành EchoGate (20ms RMS) + TranscriptEcho (thu hồi câu lặp 15s) và 5 màng lọc chống ảo giác Whisper.• Căn chỉnh Majority-Overlap, nghe mẫu giọng 3–5s đổi tên hàng loạt.• Tách biệt FINAL / TENTATIVE / UNRESOLVED; phát hiện task vô chủ [⚠️ CHƯA GIAO]; quy đổi Deadline sang ISO-8601; hậu kiểm tất định validate_summary_with(). |
| P1 — Tương tác Nâng cao (Advanced Interactive Features) | 1. Dịch thuật Song ngữ Thời gian thực 2 Tầng2. Bản Tóm tắt 30s cho Người vào Muộn3. Trợ lý AI Kép (LiveAssistant & NoteChat SSE)4. Xuất Biên bản Đa định dạng | • Dịch trực tiếp EN/ZH sang tiếng Việt (Live Token + Qwen 3.7 Flash dịch đoạn hoàn chỉnh, giữ nguyên thuật ngữ IT).• Tạo bản tóm tắt nhanh 30 giây (Late-Joiner Briefing) theo mốc thời gian tham gia.• LiveAssistant (cửa sổ trượt 5 phút trong lúc họp) & NoteChat (hỏi đáp RAG/SSE sau họp có đính kèm nhãn [[s1]] Click-to-Seek).• Xuất biên bản chuẩn ra Markdown (.md), PDF, JSON và định dạng copy nhanh cho Slack/Jira. |
| P2 — Lộ trình Mở rộng (Enterprise Roadmap sau NCKH) | 1. Tích hợp 2 chiều Jira / GitLab / Linear2. Đồ thị Tri thức Liên cuộc họp (Cross-Meeting RAG)3. Tinh chỉnh Mô hình ASR Nội bộ (LoRA Fine-tuning) | • Tự động đẩy các Action Items đã được PM duyệt (Confirmed) thành Issue trên Jira/GitLab qua Webhook.• Truy vấn lịch sử quyết định kỹ thuật xuyên suốt toàn bộ các buổi họp trong một Sprint hoặc một Dự án.• Huấn luyện bổ sung Adapter LoRA cho Faster-Whisper trên tập dữ liệu giọng nói kỹ sư Việt Nam. |


---

## ▌ PHẦN 4: KIẾN TRÚC HỆ THỐNG & ĐƯỜNG ỐNG XỬ LÝ DỮ LIỆU 5 GIAI ĐOẠN


### 4.1. Sơ đồ Tổng quan Đường ống Xử lý Dữ liệu 5 Giai đoạn Hợp nhất

Kiến trúc hợp nhất v3.0 tích hợp liền mạch cả luồng thu âm trực tiếp (Real-time Streaming) và luồng xử lý tệp hậu kỳ (Offline Batch) vào một đường ống 5 giai đoạn thống nhất từ lúc tiếp nhận tín hiệu âm thanh thô đến khi tạo ra biên bản đã kiểm chứng:


![Hình 2: Đường ống xử lý dữ liệu 5 giai đoạn hợp nhất](../asset/prd-v3-hinh-2-five-stage-pipeline.png)


### 4.2. Đặc tả Kỹ thuật Chi tiết 5 Giai đoạn Xử lý (Input → Output)


#### Giai đoạn 1: Tiếp nhận Âm thanh Kép, Tiền xử lý & Khử vọng Hai tầng (Audio Ingestion & Echo Cancellation)

Chế độ 1 — Thu âm Trực tiếp trên Trình duyệt (Real-Time Web Capture): Frontend Next.js sử dụng kết hợp navigator.mediaDevices.getUserMedia() (thu kênh Micro cá nhân) và getDisplayMedia() (thu kênh System Audio từ tab họp trực tuyến). Luồng âm thanh được đưa vào AudioWorkletNode để lấy mẫu lại (resample) về chuẩn 16kHz, 16-bit, Mono PCM. Hệ thống áp dụng hàng đợi kiểm soát áp lực ngược (Backpressure Queue tối đa 25 gói tin) và đồng hồ đếm mẫu (Sample-Count Clock: totalSamples / 16000) giúp mốc thời gian không bao giờ bị trôi khi mạng giật cục.

Chế độ 2 — Tải tệp Ghi âm/Video Hậu kỳ (Offline File Upload): Hỗ trợ tải lên các định dạng .wav, .mp3, .mp4, .m4a (dung lượng tối đa 200MB). Backend gọi FFmpeg tách bỏ luồng hình ảnh (nếu là MP4), chuẩn hóa âm thanh về 16kHz Mono PCM WAV, đồng thời trích xuất trước mảng biên độ sóng âm lưu thành tệp tĩnh peaks.json giúp trình duyệt vẽ toàn bộ thanh sóng âm dài 60 phút trong thời gian dưới 100ms.

Cơ chế Khử vọng Hai tầng (Dual-Layer Echo Cancellation): Khi thu đồng thời Micro và System Audio, hệ thống kích hoạt 2 lớp bảo vệ: (1) Tầng tín hiệu (EchoGate): Tính độ tương quan Pearson trên năng lượng log10(RMS) theo từng khung 20ms; nếu hệ số tương quan >= 0.6 (tiếng loa ngoài dội vào mic), khung âm thanh mic bị triệt tiêu ngay lập tức. (2) Tầng văn bản (TranscriptEcho): Đối chiếu văn bản mới nhận từ kênh Mic với lịch sử kênh System trong cửa sổ trượt 15 giây; nếu tỷ lệ trùng lặp từ >= 60%, Backend phát sự kiện transcript_retract qua WebSocket để thu hồi câu bị vọng trên giao diện.


#### Giai đoạn 2: Nhận dạng Giọng nói 2 Nhánh (Dual-Path ASR) & 5 Màng lọc Chống Ảo giác Whisper

Nhánh A — Streaming ASR (Độ trễ thấp < 1.5s cho họp trực tiếp): Sử dụng mô hình Soniox stt-rt-v5 kết nối qua WebSocket, được bơm ngữ cảnh chuyên ngành (IT Domain Glossary Context) và bộ ngắt đoạn thông minh (cut_long_turn) tự động ngắt câu khi vượt quá 25 từ hoặc 10 giây liên tục để giao diện hiển thị tức thời.

Nhánh B — Batch / Local ASR (Độ chính xác cao & Bảo mật nội bộ): Sử dụng bộ phát hiện tiếng nói thích ứng (Adaptive Energy VAD 20ms / Silero-VAD) cắt các đoạn có tiếng người gửi tới Faster-Whisper Large-v3-Turbo (lượng tử hóa int8 chạy trên GPU nội bộ) hoặc Groq Whisper-large-v3. Đặc biệt, đầu ra bắt buộc đi qua 5 màng lọc tuần tự: (1) normalize_meeting_terms() chuẩn hóa từ lóng IT bị phiên âm sai; (2) is_repetitive() chặn lỗi lặp chuỗi vô tận của bộ giải mã; (3) is_implausibly_fast() loại bỏ đoạn có tốc độ > 6.0 từ/giây hoặc > 32 ký tự/giây; (4) is_hallucination_signature() chặn các câu rác kinh điển khi im lặng (như 'Hãy đăng ký kênh', 'Subtitles by...'); và (5) deduplicate() khử trùng lặp biên giữa hai đoạn âm thanh liên tiếp.


#### Giai đoạn 3: Phân tách Người nói, Căn chỉnh Majority-Overlap, Định danh HITL & Dịch thuật 2 Tầng

Quản lý VRAM Tuần tự & Căn chỉnh Majority-Overlap: Ở chế độ Local GPU, hệ thống nạp Pyannote.audio 3.1 thực hiện phân tách người nói (Speaker Diarization), sau đó giải phóng hoàn toàn VRAM (torch.cuda.empty_cache()) rồi mới nạp Faster-Whisper, giúp hệ thống vận hành mượt mà trên card đồ họa tầm trung (4GB–6GB VRAM) mà không bao giờ bị tràn bộ nhớ (OOM). Thuật toán Majority-Overlap Alignment tính tỷ lệ giao thoa thời gian giữa từng câu chữ và từng lượt người nói để gán nhãn SPEAKER_00, SPEAKER_01 chuẩn xác.

Định danh Người nói bằng Giọng mẫu 3–5 giây (HITL Voice Sample): Hệ thống tự động chọn và cắt 1 đoạn âm thanh rõ nhất (3–5 giây) của mỗi SPEAKER_XX. Trên giao diện, người chủ trì chỉ cần bấm nghe thử 3 giây và nhập tên thật (ví dụ: SPEAKER_00 → 'Hải - Backend Dev'), toàn bộ biên bản và bảng công việc sẽ tự động cập nhật đồng bộ.

Dịch thuật Song ngữ 2 Tầng (Dual-Tier Translation EN/ZH → VI): Hỗ trợ các cuộc họp Outsourcing đa quốc gia với Tầng 1 dịch nhanh theo luồng từ (Live Token) và Tầng 2 dịch chuẩn xác toàn đoạn văn bằng mô hình Qwen 3.7 Flash (cấu hình reasoning: none để tối ưu độ trễ), giữ nguyên các thuật ngữ kỹ thuật không dịch nghĩa đen.


#### Giai đoạn 4: Trích xuất Đa tác nhân (Extractor + Verifier) theo 8 Nhóm Bảo thủ & Chuẩn hóa Thời gian

Cơ chế Gán Bí danh Ngắn [s1..sN]: Trước khi đưa Transcript vào LLM, Backend ánh xạ toàn bộ mã định danh phức tạp sang dãy ký hiệu ngắn gọn [s1], [s2], ..., [sN]. Cách tiếp cận này ngăn chặn hoàn toàn lỗi LLM viết sai ký tự UUID và tiết kiệm hơn 40% lượng token đầu vào.

Trích xuất Biên bản 8 Nhóm Bảo thủ (8-Group Conservative Summary): Extractor Agent phân tích toàn bộ cuộc họp thành 8 nhóm cấu trúc: (1) Bối cảnh & Mục tiêu cuộc họp; (2) Các vấn đề kỹ thuật chính đã thảo luận; (3) Quyết định Đã chốt (FINAL Decisions); (4) Phương án Tạm thời (TENTATIVE Decisions); (5) Vấn đề Chưa ngã ngũ (UNRESOLVED — bắt buộc gắn nhãn 'No final decision'); (6) Danh sách Công việc chuẩn Agile (Action Items gồm Task, Assignee, Priority, Category, Deadline ISO-8601); (7) Cảnh báo Công việc Vô chủ ([⚠️ CHƯA GIAO]); và (8) Bản Tóm tắt 30 giây cho người vào muộn (Late-Joiner Briefing).


#### Giai đoạn 5: Hậu kiểm Tất định validate_summary_with(), Trình diễn 2 Cột & Trợ lý Ngữ cảnh

Hậu kiểm Tất định tại Backend (Deterministic Validation): Verifier Agent và hàm validate_summary_with() của Pydantic v2 kiểm tra từng mục đầu ra: đối chiếu mã [sN] với danh sách câu gốc, kiểm tra độ khớp của câu trích dẫn (Fuzzy Match >= 85%), tự động điền mốc thời gian start_time / end_time từ cơ sở dữ liệu và gắn cờ is_unassigned = True nếu câu giao việc khuyết chủ ngữ.

Trợ lý AI Kép (LiveAssistant & NoteChat): Trong lúc họp, LiveAssistant sử dụng cửa sổ ngữ cảnh trượt 5 phút gần nhất để giải đáp nhanh thuật ngữ hoặc tóm tắt tức thì. Sau cuộc họp, NoteChat hỗ trợ hỏi đáp chuyên sâu qua luồng Server-Sent Events (SSE) với bộ giải mã SseDecoder an toàn UTF-8 tiếng Việt, tự động nối tiếp nếu đứt dòng (Max-token Auto-continue) và đính kèm thẻ trích dẫn [[s1]] hỗ trợ nhấp chuột tua âm thanh.


### 4.3. Kiến trúc Công nghệ 4 Tầng (2-Language Production Stack)

Toàn bộ hệ thống được chuẩn hóa trên ngăn xếp 2 ngôn ngữ duy nhất là TypeScript (Frontend Next.js 15) và Python (Backend FastAPI & AI Workers), loại bỏ hoàn toàn sự phụ thuộc vào ứng dụng Desktop cục bộ, giúp triển khai linh hoạt trên Docker/Cloud hoặc máy chủ nội bộ của doanh nghiệp:


![Hình 3: Kiến trúc hệ thống công nghệ 4 tầng Next.js 15 và FastAPI](../asset/prd-v3-hinh-3-system-architecture.png)


| Tầng Kiến trúc | Công nghệ & Thư viện Cốt lõi | Trách nhiệm Kỹ thuật Chính |
| --- | --- | --- |
| Tầng 1: Giao diện & Thu âm (Presentation Layer) | Next.js 15 (App Router), TypeScript, Tailwind CSS, shadcn/ui, WebAudio API (AudioWorklet), WaveSurfer.js | Thu âm kép (Mic + System Audio), khử vọng tầng 1 (EchoGate 20ms), hiển thị sóng âm tức thời từ peaks.json, Workspace 2 cột, Click-to-Seek và trình phát mẫu giọng 3–5s. |
| Tầng 2: Cổng API & Điều phối (API & Orchestration) | Python 3.12+, FastAPI, WebSocket, Pydantic v2, Celery Worker Pool, Redis Message Broker | Xử lý luồng âm thanh thời gian thực qua WebSocket, điều phối hàng đợi tác vụ nặng, thực thi TranscriptEcho, chuẩn hóa ISO-8601 và chạy hàm hậu kiểm validate_summary_with(). |
| Tầng 3: Tổ hợp Mô hình AI (Core AI & Speech Engines) | Soniox stt-rt-v5, Faster-Whisper Large-v3-Turbo (int8), Pyannote.audio 3.1, Qwen 3.7 Flash, Gemini 1.5 Flash / Llama 3.3 70B | Nhận dạng giọng nói 2 nhánh, áp dụng 5 màng lọc chống ảo giác, phân tách người nói giải phóng VRAM tuần tự, dịch thuật song ngữ và bóc tách đa tác nhân. |
| Tầng 4: Lưu trữ & Truy hồi (Persistence & Vector DB) | PostgreSQL 16, pgvector Extension, MinIO / S3 Object Storage, FFmpeg Audio Processing | Lưu trữ bền vững cấu trúc cuộc họp, câu thoại [s1..sN], quyết định, Action Items, lịch sử chỉnh sửa HITL, chỉ mục vector cho NoteChat và tệp âm thanh/peaks.json. |


### 4.4. Cơ chế Ánh xạ Bí danh [s1..sN] & Hậu kiểm Tất định Chống Ảo giác

Sơ đồ dưới đây mô tả chi tiết luồng kiểm chứng chống ảo giác từ lúc gán bí danh ngắn [s1..sN] cho đến khi qua 4 chốt chặn [V1–V4] tại Verifier Agent và Backend Pydantic:


![Hình 4: Cơ chế ánh xạ bí danh và hậu kiểm tất định](../asset/prd-v3-hinh-4-evidence-verification.png)


---

## ▌ PHẦN 5: TỔ HỢP MÔ HÌNH AI & THUẬT TOÁN XỬ LÝ TÍN HIỆU CỐT LÕI

Hệ thống không phụ thuộc vào một mô hình đơn lẻ mà kết hợp có chọn lọc các mô hình AI chuyên biệt (Best-of-Breed) cùng các thuật toán xử lý tín hiệu số (DSP) tất định để đạt sự cân bằng tối ưu giữa tốc độ, chi phí và độ chính xác:


| Tác vụ Kỹ thuật | Mô hình / Thuật toán Chính | Phương án Dự phòng / Offline | Cấu hình & Lý do Lựa chọn Kỹ thuật |
| --- | --- | --- | --- |
| 1. Khử vọng & Phát hiện Tiếng nói (AEC & VAD) | EchoGate (Pearson RMS 20ms >= 0.6) + TranscriptEcho (15s window >= 60%) | Silero-VAD v5 / Adaptive Energy VAD (khung 20ms) | Loại bỏ hoàn toàn hiện tượng loa ngoài dội vào micro mà không làm méo giọng nói gốc; cắt bỏ khoảng lặng giúp giảm 35% tải GPU. |
| 2. Nhận dạng Giọng nói Trực tiếp (Streaming ASR) | Soniox stt-rt-v5 (WebSocket Streaming API) | Chunked Faster-Whisper Streaming | Độ trễ cực thấp (< 1.2 giây), hỗ trợ nạp từ điển ngữ cảnh IT (Domain Glossary) và tự động ngắt câu dài (> 25 từ hoặc > 10 giây). |
| 3. Nhận dạng Giọng nói Hậu kỳ (Batch / Local ASR) | Faster-Whisper Large-v3-Turbo (CTranslate2 int8) | Groq Cloud Whisper-large-v3 API | Chạy cục bộ trên GPU 4GB–6GB VRAM với tốc độ nhanh gấp 4 lần Whisper gốc; kết hợp 5 màng lọc chống ảo giác đặc thù. |
| 4. Phân tách Người nói (Speaker Diarization) | Pyannote.audio 3.1 + Majority-Overlap Alignment | Soniox Server Diarization / Nemotron 3 Nano 4B GGUF | Xử lý tốt hiện tượng nói chồng lấn (Overlapping speech) trong họp kỹ thuật; giải phóng VRAM tuần tự chống tràn bộ nhớ. |
| 5. Dịch thuật Song ngữ (Real-time Translation) | Qwen 3.7 Flash (chế độ reasoning: none) | Gemini 1.5 Flash Translation | Tốc độ phản hồi cực nhanh cho dịch đoạn văn hoàn chỉnh từ Tiếng Anh/Trung sang Tiếng Việt, bảo toàn nguyên vẹn thuật ngữ IT. |
| 6. Trích xuất & Thẩm định (Extractor & Verifier) | Gemini 1.5 Flash / Llama 3.3 70B + Pydantic v2 Structured Outputs | GPT-4o-mini / Qwen 2.5 32B Instruct (Local vLLM) | Cửa sổ ngữ cảnh lớn, tuân thủ tuyệt đối JSON Schema 8 nhóm bảo thủ, kết hợp hàm hậu kiểm tất định validate_summary_with(). |


### Chế độ Vận hành Linh hoạt (Dual Operational Modes)


| Tiêu chí | Chế độ 1: Real-Time Cloud / Hybrid Mode (Họp Trực tiếp) | Chế độ 2: Offline Local Audit Mode (Kiểm toán Bảo mật Nội bộ) |
| --- | --- | --- |
| Đầu vào Âm thanh | Thu trực tiếp từ Trình duyệt (Mic + System Audio) qua WebSocket. | Tải lên tệp ghi âm/video (.wav, .mp3, .mp4, .m4a <= 200MB). |
| Luồng Xử lý ASR & Diarization | Soniox Streaming ASR + EchoGate + Dịch thuật trực tiếp 2 tầng. | FFmpeg + peaks.json + Pyannote 3.1 (Sequential VRAM) + Faster-Whisper Turbo int8. |
| Trích xuất & Kiểm chứng | Tạo biên bản tức thì ngay khi bấm kết thúc họp + LiveAssistant 5 phút. | Trích xuất đa tác nhân + Verifier đối soát sâu + Late-Joiner Briefing & NoteChat. |
| Tình huống Sử dụng Tối ưu | Họp Daily, Sprint Planning, họp với khách hàng quốc tế cần phụ đề/dịch trực tiếp. | Họp Architecture Review quan trọng, dự án yêu cầu bảo mật dữ liệu âm thanh nội bộ. |


---

## ▌ PHẦN 6: ĐẶC TẢ YÊU CẦU CHỨC NĂNG HỢP NHẤT & VÒNG ĐỜI TRẠNG THÁI


### 6.1. Bảng Yêu cầu Chức năng Hợp nhất (Functional Requirements FR-01 đến FR-20)


| Mã FR | Tên Chức năng | Mô tả Chi tiết & Tiêu chí Nghiệm thu (Acceptance Criteria) | Ưu tiên |
| --- | --- | --- | --- |
| FR-01 | Thu âm Trực tiếp Kép trên Trình duyệt | Thu đồng thời Micro (getUserMedia) và System Audio (getDisplayMedia) qua AudioWorklet chuẩn 16kHz Mono PCM; có hàng đợi Backpressure <= 25 gói và đồng hồ Sample-Count. | P0 |
| FR-02 | Tải lên & Tiền xử lý Tệp Đa phương tiện | Chấp nhận tệp .wav, .mp3, .mp4, .m4a <= 200MB. Tự động kiểm tra Magic Bytes, dùng FFmpeg tách âm thanh 16kHz WAV và sinh tệp sóng âm peaks.json. | P0 |
| FR-03 | Khử vọng Âm thanh Hai tầng (Dual-Layer AEC) | EchoGate chặn khung 20ms có tương quan Pearson >= 0.6; TranscriptEcho thu hồi câu thoại trùng lặp >= 60% trong cửa sổ 15 giây qua sự kiện transcript_retract. | P0 |
| FR-04 | Nhận dạng Giọng nói 2 Nhánh (Dual-Path ASR) | Hỗ trợ chuyển đổi giữa Streaming ASR (Soniox, ngắt câu > 25 từ/10s) và Batch ASR (Faster-Whisper Large-v3-Turbo int8 / Groq) có nạp từ điển thuật ngữ IT. | P0 |
| FR-05 | 5 Màng lọc Chống Ảo giác Whisper | Tự động chuẩn hóa từ IT, lọc câu lặp vô tận, lọc tốc độ nói phi lý (> 6 từ/s), chặn mẫu câu rác khi im lặng và khử trùng lặp nối đoạn. | P0 |
| FR-06 | Phân tách Người nói & Căn chỉnh Majority-Overlap | Thực thi Pyannote 3.1 (giải phóng VRAM tuần tự) hoặc Server Diarization; ghép chữ vào người nói theo tỷ lệ giao thoa thời gian lớn nhất. | P0 |
| FR-07 | Định danh Người nói kèm Giọng mẫu 3–5s (HITL) | Tự động cắt đoạn âm thanh mẫu 3–5 giây cho mỗi SPEAKER_XX; cho phép nghe thử và đổi tên thật hàng loạt trên toàn bộ biên bản. | P0 |
| FR-08 | Dịch thuật Song ngữ Thời gian thực 2 Tầng | Dịch trực tiếp EN/ZH sang tiếng Việt ở cấp độ từ (Live Token) và cấp độ đoạn văn (Qwen 3.7 Flash, reasoning: none), giữ nguyên thuật ngữ chuyên ngành IT. | P1 |
| FR-09 | Ánh xạ Bí danh Ngắn [s1..sN] | Ánh xạ toàn bộ câu thoại sang mã ngắn [s1..sN] trước khi gọi LLM; đảm bảo 100% tham chiếu ngắn gọn, chính xác và không lộ UUID phức tạp. | P0 |
| FR-10 | Trích xuất Biên bản 8 Nhóm Bảo thủ | Tổng hợp cuộc họp thành 8 nhóm chuẩn; phân tách nghiêm ngặt Quyết định đã chốt (FINAL), Tạm thời (TENTATIVE) và Chưa ngã ngũ (UNRESOLVED — 'No final decision'). | P0 |
| FR-11 | Bóc tách Action Items Chuẩn Agile | Trích xuất đầy đủ: Nội dung công việc (Task), Người nhận (Assignee), Mức ưu tiên (Priority: HIGH/MEDIUM/LOW), Phân loại (Category) và Bối cảnh kỹ thuật. | P0 |
| FR-12 | Phát hiện & Cảnh báo Công việc Vô chủ | Không tự đoán mò người nhận khi câu giao việc khuyết chủ ngữ; tự động gán assignee = null, is_unassigned = true và hiển thị nhãn đỏ [⚠️ CHƯA GIAO]. | P0 |
| FR-13 | Chuẩn hóa Deadline sang ISO-8601 | Dựa vào ngày giờ gốc của cuộc họp (Anchor Date) để quy đổi các cụm từ tương đối ('trước 17h thứ Năm tới', 'cuối tuần này') sang chuẩn ISO-8601. | P0 |
| FR-14 | Hậu kiểm Tất định validate_summary_with() | Kiểm tra sự tồn tại của mã [sN], đối soát độ khớp câu trích dẫn (>= 85%) và tự động tra cứu mốc giờ start_time / end_time từ DB; cắt bỏ mọi mục ảo giác. | P0 |
| FR-15 | Hiển thị Sóng âm Tức thời (< 100ms) | Sử dụng WaveSurfer.js nạp tệp peaks.json để dựng thanh sóng âm tương tác ngay lập tức mà không cần tải toàn bộ tệp âm thanh nặng về trình duyệt. | P0 |
| FR-16 | Đồng bộ Hai chiều Click-to-Seek | Nhấp vào nhãn [sN] ở bất kỳ mục tóm tắt/công việc/câu chat nào sẽ tua trình phát nhạc đến đúng giây đó và cuộn sáng câu thoại gốc ở Cột Trái. | P0 |
| FR-17 | Tóm tắt 30 Giây cho Người vào Muộn | Cung cấp thẻ Late-Joiner Catch-up Briefing tóm tắt cô đọng các quyết định và đầu việc đã diễn ra tính đến thời điểm thành viên mới tham gia. | P1 |
| FR-18 | Trợ lý Trong Cuộc họp (LiveAssistant) | Hộp thoại Dynamic Island cho phép hỏi nhanh hoặc giải thích thuật ngữ dựa trên cửa sổ trượt 5 phút thảo luận gần nhất mà không làm phiền cuộc họp. | P1 |
| FR-19 | Trợ lý Hỏi đáp Sau Cuộc họp (NoteChat SSE) | Chatbot RAG trả lời câu hỏi về toàn bộ cuộc họp qua luồng SSE (SseDecoder an toàn UTF-8, tự nối tiếp khi chạm giới hạn token) kèm trích dẫn [[sN]]. | P1 |
| FR-20 | Chỉnh sửa Trực tiếp (HITL) & Xuất Biên bản | Cho phép PM/Tech Lead sửa, duyệt hoặc xóa các mục đề xuất của AI và xuất biên bản hoàn chỉnh ra Markdown (.md), PDF, JSON hoặc copy vào Jira/Slack. | P0 |


### 6.2. Vòng đời Trạng thái Hệ thống & Thực thể (State Lifecycles)


| Thực thể (Entity) | Chuỗi Trạng thái Chuẩn (State Transitions) | Quy tắc Chuyển đổi & Kiểm soát |
| --- | --- | --- |
| 1. Phiên Họp (Meeting Session) | CREATED → RECORDING / UPLOADING → PROCESSING_SPEECH → ALIGNING_SPEAKERS → EXTRACTING_LLM → VERIFIED_READY → EXPORTED (hoặc FAILED) | Mỗi bước chuyển trạng thái đều cập nhật phần trăm tiến độ qua WebSocket/SSE. Nếu gặp lỗi ở bất kỳ bước nào, hệ thống lưu mã lỗi chi tiết và cho phép chạy lại (Retry) từ đúng bước đó. |
| 2. Công việc (Action Item) | PROPOSED_BY_AI → UNASSIGNED_ALERT [⚠️ CHƯA GIAO] → CONFIRMED_BY_HUMAN → IN_PROGRESS → DONE (hoặc REJECTED) | Mọi công việc khuyết người nhận bắt buộc đi vào trạng thái UNASSIGNED_ALERT với viền đỏ cảnh báo cho đến khi người chủ trì gán tên thành viên hợp lệ. |
| 3. Quyết định Kỹ thuật (Decision Item) | FINAL (Đã chốt thực thi) \| TENTATIVE (Phương án tạm thời) \| UNRESOLVED (Chưa ngã ngũ / No final decision) | Nếu trong cuộc họp còn ý kiến phản biện hoặc hẹn kiểm tra thêm số liệu mà chưa có lời chốt cuối cùng của chủ trì, hệ thống bắt buộc xếp vào trạng thái UNRESOLVED. |


---

## ▌ PHẦN 7: KỊCH BẢN HỌP MẪU & HỢP ĐỒNG DỮ LIỆU ĐẦU RA (JSON SCHEMA)


### 7.1. Kịch bản Họp Mẫu Thực tế (Benchmark Scenario: Sprint 14 Review & Auth Hotfix)

Để minh họa trực quan cách hệ thống xử lý trọn vẹn một cuộc họp kỹ thuật phần mềm có trộn mã ngôn ngữ (Code-switching), câu giao việc đủ chủ ngữ, câu tỉnh lược chủ ngữ (Task vô chủ) và tranh luận kiến trúc chưa ngã ngũ, dưới đây là kịch bản chuẩn với Ngày giờ họp gốc (Anchor Date) là Thứ Ba, ngày 06/10/2026 lúc 14:00 (GMT+7):


| Mã [sN] | Mốc giờ | Người nói (Đã gán HITL) | Nội dung Câu thoại Đã Căn chỉnh & Chuẩn hóa Thuật ngữ IT |
| --- | --- | --- | --- |
| [s1] | 00:00 - 00:15 | Duy (Tech Lead) | Chào anh em, mình bắt đầu buổi họp khẩn Sprint 14 nhé. Hiện tại dịch vụ Auth trên môi trường Staging đang bị lỗi timeout khi tải cao. |
| [s2] | 00:16 - 00:42 | Duy (Tech Lead) | Hải ơi, em nhận task refactor lại API refresh token và bổ sung Rate Limiting ở tầng API Gateway nhé, phải xong trước 17h chiều thứ Năm tuần này. |
| [s3] | 00:43 - 00:58 | Hải (Backend Dev) | Dạ vâng anh Duy, để em chỉnh lại Redis connection pool và cấu hình Rate Limit luôn. Em cam kết hoàn thành trước 17h chiều thứ Năm ạ. |
| [s4] | 00:59 - 01:25 | Linh (QA Lead) | Anh Duy ơi, còn vụ chuyển đổi hệ thống hàng đợi từ RabbitMQ sang Kafka cho module Notification thì sao ạ? Team mình chốt dùng Kafka luôn trong Sprint này chứ? |
| [s5] | 01:26 - 01:55 | Duy (Tech Lead) | Khoan Linh ơi, vụ Kafka hay giữ nguyên RabbitMQ thì chưa chốt được đâu nhé, phải đợi tuần sau benchmark xong chi phí hạ tầng đã rồi mới quyết định. |
| [s6] | 01:56 - 02:14 | Trọng (Project Manager) | Ok, vậy thống nhất chốt phương án giữ nguyên kiến trúc PostgreSQL có sẵn cho bản Release v1.4 tuần này nhé, tuyệt đối không đổi schema DB lúc này. |
| [s7] | 02:15 - 02:38 | Trọng (Project Manager) | À, trước khi golive vào cuối tháng này thì bắt buộc phải viết một kịch bản k6 để stress-test đạt ngưỡng 5.000 CCU trên Staging nhé, hiện tại chưa biết giao cho ai. |
| [s8] | 02:39 - 02:55 | Linh (QA Lead) | Riêng phần kiểm thử hồi quy (Regression Test) cho luồng đăng nhập OAuth2 thì em sẽ tự chạy trên bộ test tự động Playwright vào sáng mai luôn ạ. |


### 7.2. Đầu ra Chuẩn hóa (Ground Truth Outputs) từ Kịch bản Mẫu


#### Bảng 1: Danh sách Công việc (Action Items) Chuẩn Agile sau khi qua Verifier & Backend


| Mã Task | Nội dung Công việc (Task) | Người nhận (Assignee) | Ưu tiên & Loại | Hạn chót (ISO-8601) | Bằng chứng & Trạng thái |
| --- | --- | --- | --- | --- | --- |
| ACT-01 | Refactor API refresh token, tối ưu Redis pool và thêm Rate Limiting tại API Gateway | Hải (Backend Dev) | HIGH / HOTFIX | 2026-10-08T17:00:00 | Nguồn: [s2, s3] (00:16 - 00:58)Trạng thái: Đã xác thực (Confirmed) |
| ACT-02 | Viết kịch bản k6 thực hiện stress-test đạt ngưỡng 5.000 CCU trên môi trường Staging | NULL (Chưa có người nhận) | HIGH / TESTING | 2026-10-31T23:59:59 | Nguồn: [s7] (02:15 - 02:38)Trạng thái: [⚠️ CHƯA GIAO] (is_unassigned=true) |
| ACT-03 | Chạy kiểm thử hồi quy (Regression Test) luồng OAuth2 bằng công cụ Playwright | Linh (QA Lead) | MEDIUM / QA | 2026-10-07T12:00:00 | Nguồn: [s8] (02:39 - 02:55)Trạng thái: Đã xác thực (Confirmed) |


#### Bảng 2: Danh mục Quyết định Kỹ thuật & Vấn đề Chưa ngã ngũ (Decisions vs Unresolved)


| Mã mục | Phân loại Trạng thái | Nội dung Quyết định / Vấn đề Kỹ thuật | Lý do & Bối cảnh (Rationale) | Bằng chứng [sN] |
| --- | --- | --- | --- | --- |
| DEC-01 | FINAL (Đã chốt thực thi) | Giữ nguyên kiến trúc cơ sở dữ liệu PostgreSQL hiện tại cho bản phát hành Release v1.4, không thay đổi DB Schema. | Đảm bảo an toàn tiến độ phát hành trong tuần hiện tại. | [s6] (01:56 - 02:14) |
| ISS-01 | UNRESOLVED (No final decision) | Đề xuất chuyển đổi Message Queue từ RabbitMQ sang Kafka cho module Notification. | Cần thực hiện benchmark chi phí hạ tầng vào tuần tới trước khi ra quyết định. | [s4, s5] (00:59 - 01:55) |


#### Bảng 3: Bản Tóm tắt 30 Giây cho Người vào Muộn (Late-Joiner Catch-up Briefing)

> [!NOTE]
> [LATE-JOINER BRIEFING (30 GIÂY)] BẢN TÓM TẮT NHANH CHO THÀNH VIÊN VÀO HỌP MUỘN (TÍNH ĐẾN PHÚT 02:55)
> • Trọng tâm hiện tại: Nhóm đang xử lý sự cố timeout của dịch vụ Auth trên môi trường Staging trong Sprint 14 [s1].
> • Quyết định đã chốt (FINAL): Giữ nguyên schema PostgreSQL cho bản Release v1.4 tuần này [s6]. Vấn đề chuyển từ RabbitMQ sang Kafka chưa được chốt (UNRESOLVED), chờ benchmark tuần sau [s4, s5].
> • Công việc đã giao: Hải (Backend) nhận task refactor API refresh token & thêm Rate Limiting trước 17h thứ Năm (08/10) [s2, s3]; Linh (QA) chạy Regression Test OAuth2 vào sáng mai (07/10) [s8].
> • Cần chú ý ngay [⚠️ CHƯA GIAO]: Còn 01 đầu việc viết kịch bản k6 stress-test 5.000 CCU trước cuối tháng hiện chưa có người nhận [s7].


### 7.3. Hợp đồng Dữ liệu Đầu ra (Unified JSON Schema Contract)

Dưới đây là cấu trúc JSON Schema chuẩn hóa được kiểm chứng bởi Pydantic v2 tại Backend FastAPI và tiêu thụ trực tiếp bởi Frontend Next.js 15 TypeScript:

```json
// UNIFIED OUTPUT PAYLOAD (VALIDATED BY PYDANTIC V2)
{
  "meeting_id": "mtg_20261006_sprint14_hotfix",
  "anchor_datetime": "2026-10-06T14:00:00+07:00",
  "operational_mode": "HYBRID_AUDIT",
  "executive_summary_8_groups": {
    "overview": "Họp khẩn Sprint 14 xử lý lỗi timeout dịch vụ Auth trên Staging và rà soát kế hoạch Release v1.4 [s1, s6].",
    "final_decisions": [
      {
        "decision_id": "DEC-01",
        "status": "FINAL",
        "statement": "Giữ nguyên kiến trúc PostgreSQL hiện tại cho bản Release v1.4, không đổi DB Schema.",
        "source_ids": [
          "s6"
        ],
        "exact_quote": "thống nhất chốt phương án giữ nguyên kiến trúc PostgreSQL có sẵn cho bản Release v1.4",
        "start_time": 116.0,
        "end_time": 134.0
      }
    ],
    "unresolved_issues": [
      {
        "issue_id": "ISS-01",
        "status": "UNRESOLVED",
        "resolution_note": "No final decision",
        "topic": "Chuyển đổi Message Queue từ RabbitMQ sang Kafka cho module Notification.",
        "source_ids": [
          "s4",
          "s5"
        ],
        "start_time": 59.0,
        "end_time": 115.0
      }
    ]
  },
  "action_items": [
    {
      "task_id": "ACT-01",
      "task_description": "Refactor API refresh token, tối ưu Redis pool và bổ sung Rate Limiting tại Gateway",
      "assignee": "Hải (Backend Dev)",
      "is_unassigned": false,
      "priority": "HIGH",
      "category": "HOTFIX",
      "deadline_iso": "2026-10-08T17:00:00+07:00",
      "source_ids": [
        "s2",
        "s3"
      ],
      "exact_quote": "Hải ơi, em nhận task refactor lại API refresh token và bổ sung Rate Limiting",
      "start_time": 16.0,
      "end_time": 58.0,
      "verification_score": 0.98
    },
    {
      "task_id": "ACT-02",
      "task_description": "Viết kịch bản k6 stress-test đạt ngưỡng 5.000 CCU trên môi trường Staging",
      "assignee": null,
      "is_unassigned": true,
      "alert_badge": "[⚠️ CHƯA GIAO]",
      "priority": "HIGH",
      "category": "TESTING",
      "deadline_iso": "2026-10-31T23:59:59+07:00",
      "source_ids": [
        "s7"
      ],
      "exact_quote": "bắt buộc phải viết một kịch bản k6 để stress-test đạt ngưỡng 5.000 CCU... chưa biết giao cho ai",
      "start_time": 135.0,
      "end_time": 158.0,
      "verification_score": 0.96
    }
  ]
}
```


---

## ▌ PHẦN 8: QUY TẮC NGHIỆP VỤ & CƠ CHẾ KIỂM SOÁT CHẤT LƯỢNG (BUSINESS RULES)

Hệ thống áp đặt 10 Quy tắc Nghiệp vụ Bất biến (Business Rules BR-01 đến BR-10) ở tầng Backend nhằm đảm bảo tính chính xác, an toàn và khả năng kiểm toán của mọi biên bản cuộc họp:


| Mã Quy tắc | Tên Quy tắc Nghiệp vụ | Nội dung Ràng buộc & Cơ chế Thực thi Kỹ thuật |
| --- | --- | --- |
| BR-01 | Bằng chứng Bắt buộc (Mandatory Grounding) | 100% Quyết định kỹ thuật và Action Items bắt buộc phải chứa mảng mã câu thoại nguồn (source_ids: ['sN']) và đoạn trích dẫn nguyên văn (exact_quote). Mọi mục thiếu nguồn đều bị hàm validate_summary_with() loại bỏ. |
| BR-02 | Cấm LLM Tự sinh Mốc giờ (Deterministic Timestamp) | LLM hoàn toàn không được phép tự viết hoặc tự cộng trừ số giây (start_time, end_time). Backend Python tự động ánh xạ từ mã [sN] sang mốc thời gian thực tế trong Cơ sở dữ liệu (sai số = 0ms). |
| BR-03 | Phân định Rạch ròi Thảo luận & Quyết định | Chỉ những phương án có sự đồng thuận hoặc kết luận dứt khoát mới được gắn nhãn FINAL. Các ý kiến đang bàn bạc hoặc chờ khảo sát thêm bắt buộc đưa vào nhóm UNRESOLVED kèm ghi chú 'No final decision'. |
| BR-04 | Cấm Đoán mò Chủ ngữ & Cảnh báo Task Vô chủ | Khi câu giao việc bị tỉnh lược chủ ngữ hoặc chưa có người nhận rõ ràng, hệ thống tuyệt đối không gán đại cho người đang phát biểu; bắt buộc đặt assignee = null, is_unassigned = true và gắn nhãn [⚠️ CHƯA GIAO]. |
| BR-05 | Quy đổi Thời gian Tương đối sang ISO-8601 | Mọi mốc thời hạn tương đối ('chiều mai', 'thứ Năm tuần này', 'cuối tháng') phải được quy đổi tất định dựa trên mốc Anchor Date của cuộc họp sang định dạng chuẩn ISO-8601 (YYYY-MM-DDTHH:mm:ss). |
| BR-06 | Khử vọng Kép Tín hiệu & Văn bản | Khi thu đồng thời Mic và System Audio, khung âm thanh Mic có độ tương quan RMS >= 0.6 với System Audio bị chặn ở tầng tín hiệu; câu văn bản trùng lặp >= 60% trong 15 giây bị thu hồi qua sự kiện transcript_retract. |
| BR-07 | Chốt chặn 5 Màng lọc Chống Ảo giác Whisper | Mọi đầu ra từ nhánh Whisper bắt buộc đi qua 5 bộ lọc: chuẩn hóa thuật ngữ IT, lọc chuỗi lặp, lọc tốc độ nói phi lý (> 6 từ/giây), chặn câu chữ ký ảo giác khi im lặng và khử trùng lặp biên. |
| BR-08 | Bảo toàn Thuật ngữ Kỹ thuật khi Dịch thuật | Khi dịch từ Tiếng Anh/Trung sang Tiếng Việt, các thuật ngữ chuyên ngành phần mềm (API, Gateway, Pod, Redis, Kafka, Sprint, Hotfix, Merge Request...) phải được giữ nguyên để không làm biến dạng nghĩa chuyên môn. |
| BR-09 | Giới hạn Ngữ cảnh Trợ lý AI (Context Scoping) | LiveAssistant trong cuộc họp chỉ truy cập cửa sổ trượt 5 phút gần nhất để phản hồi dưới 2 giây. NoteChat sau cuộc họp bắt buộc đính kèm nhãn [[sN]] cho mọi câu trả lời. |
| BR-10 | Xác nhận Con người trước khi Phát hành (HITL Gate) | Biên bản do AI trích xuất mang trạng thái 'Draft / Proposed'. Chỉ sau khi Chủ trì rà soát các cảnh báo [⚠️ CHƯA GIAO] và nhấn 'Xác nhận Biên bản', tài liệu mới chuyển sang trạng thái 'Confirmed' để xuất bản. |


---

## ▌ PHẦN 9: ĐẶC TẢ TRẢI NGHIỆM NGƯỜI DÙNG & GIAO DIỆN (UI/UX SPECIFICATION)


### 9.1. Bố cục Không gian Làm việc 2 Cột (Dual-Column Workspace Layout)

Giao diện Web ứng dụng triết lý 'Tất cả trong một màn hình' (Zero-Context-Switching Workspace), được chia thành 3 khu vực trực quan:

1. Thanh Điều khiển & Sóng âm Cố định Phía dưới (Sticky Audio & Waveform Bar): Tích hợp trình phát WaveSurfer.js nạp tệp peaks.json hiển thị toàn bộ biểu đồ sóng âm trong < 100ms. Bao gồm nút Thu âm Trực tiếp (chọn nguồn Mic + System Audio), nút Tải tệp Offline, điều chỉnh tốc độ phát (0.75x – 2.0x) và đánh dấu các mốc có quyết định quan trọng hoặc công việc vô chủ trên thanh thời gian.

2. Cột Trái (45% diện tích) — Bảng Transcript Tương tác & Định danh Người nói: Hiển thị danh sách các lượt lời theo mã [s1..sN] kèm mốc thời gian, nhãn người nói có màu sắc phân biệt và bản dịch tiếng Việt song song (nếu bật chế độ dịch). Khi nhấp vào tên SPEAKER_XX, một Popover hiện ra phát ngay đoạn giọng mẫu 3–5 giây để người dùng gõ tên thật và cập nhật hàng loạt chỉ bằng một cú nhấp chuột.

3. Cột Phải (55% diện tích) — Không gian Quản trị Thông minh Đa Tab: Bao gồm 4 Tab chuyên biệt: (Tab 1) Biên bản 8 nhóm bảo thủ với khu vực riêng cho Quyết định FINAL và Vấn đề UNRESOLVED; (Tab 2) Bảng Kanban Action Items có bộ lọc nhanh các thẻ mang nhãn đỏ [⚠️ CHƯA GIAO]; (Tab 3) Thẻ Late-Joiner Briefing 30 giây; và (Tab 4) Khung trò chuyện NoteChat & nút mở nhanh LiveAssistant dạng Dynamic Island.


### 9.2. Cơ chế Đồng bộ Hai chiều (Bi-directional Click-to-Seek)


| Chiều Đồng bộ | Thao tác của Người dùng | Phản hồi Tức thì của Giao diện (Latency < 50ms) |
| --- | --- | --- |
| Chiều 1: Từ Biên bản / Task / Chat → Âm thanh & Câu gốc | Người dùng nhấp chuột vào huy hiệu bằng chứng [s2] (00:16) trên thẻ Action Item, Quyết định hoặc trong câu trả lời của NoteChat. | 1. Trình phát WaveSurfer.js lập tức nhảy (seek) tới đúng giây thứ 16.0 và phát âm thanh.2. Cột Trái tự động cuộn mượt (smooth scroll) tới đúng dòng câu thoại [s2] và tô sáng nền màu vàng nhạt trong 2 giây. |
| Chiều 2: Từ Trình phát Âm thanh → Transcript (Karaoke Sync) | Người dùng bấm nghe cuộc họp hoặc kéo thanh trượt sóng âm đến bất kỳ vị trí nào. | Câu thoại [sN] tương ứng với thời điểm đang phát tự động được làm nổi bật (Active Highlight) và tự động cuộn theo mạch nghe. |


---

## ▌ PHẦN 10: YÊU CẦU PHI CHỨC NĂNG (NFR) & QUẢN TRỊ CHI PHÍ (FINOPS)


### 10.1. Bảng Yêu cầu Phi Chức năng (Non-Functional Requirements NFR-01 đến NFR-07)


| Mã NFR | Nhóm Chỉ tiêu | Ngưỡng Kỹ thuật Cam kết (SLA / Benchmark Target) | Cơ chế Đảm bảo Kỹ thuật |
| --- | --- | --- | --- |
| NFR-01 | Độ trễ Nhận dạng Trực tiếp (Streaming Latency) | Hiển thị chữ trên màn hình < 1.5 giây kể từ khi người nói phát âm; dịch thuật đoạn văn < 2.5 giây. | Sử dụng WebSocket nhị phân 16kHz PCM trực tiếp tới Soniox và mô hình Qwen 3.7 Flash tắt suy luận trung gian (reasoning: none). |
| NFR-02 | Tốc độ Xử lý Tệp Hậu kỳ (Batch Processing Speed) | Tổng thời gian xử lý toàn trình cho 1 cuộc họp dài 60 phút đạt <= 6–8 phút (Real-time Factor RTF <= 0.12). | Lọc khoảng lặng bằng Silero-VAD kết hợp Faster-Whisper Large-v3-Turbo lượng tử hóa int8. |
| NFR-03 | Tốc độ Dựng Sóng âm & Click-to-Seek | Thời gian vẽ sóng âm < 100ms cho tệp 60 phút; độ trễ nhảy âm thanh Click-to-Seek < 50ms. | Tiền tính toán tệp biên độ tĩnh peaks.json bằng FFmpeg ngay khi tải tệp lên. |
| NFR-04 | Độ chính xác Mốc giờ (Timestamp Accuracy) | Sai số ánh xạ giữa thẻ bằng chứng [sN] và câu thoại trong Transcript = 0ms (chính xác tuyệt đối 100%). | Tra cứu tất định từ Cơ sở dữ liệu qua hàm validate_summary_with(), cấm LLM tự tính giờ. |
| NFR-05 | Tối ưu Bộ nhớ Đồ họa (GPU VRAM Footprint) | Vận hành ổn định trên GPU phổ thông từ 4GB – 6GB VRAM, tỷ lệ lỗi tràn bộ nhớ (CUDA OOM) = 0%. | Cơ chế nạp và giải phóng VRAM tuần tự (Sequential Loading) giữa Pyannote 3.1 và Faster-Whisper. |
| NFR-06 | Độ tin cậy Luồng Streaming & Tự phục hồi | Tự động kết nối lại WebSocket (Exponential Backoff) khi mạng chập chờn; không làm rách ký tự tiếng Việt. | Bộ giải mã SseDecoder xử lý an toàn mảng byte UTF-8 đa byte và cơ chế tự nối tiếp khi chạm Max-Token. |
| NFR-07 | Bảo mật & Quyền riêng tư (Security & Privacy) | Kiểm tra định dạng tệp bằng Magic Bytes; phân quyền truy cập theo phiên họp; hỗ trợ chạy Offline 100%. | Xác thực JWT, lưu trữ tệp cô lập trên MinIO/S3 nội bộ và hỗ trợ cấu hình Local LLM/ASR. |


### 10.2. Phân tích Chi phí Vận hành cho 1 Giờ Họp (FinOps & Unit Economics)

Một ưu điểm vượt trội của kiến trúc Hybrid v3.0 là chi phí vận hành cực thấp so với việc mua bản quyền các công cụ SaaS thương mại (như Microsoft Copilot hay Otter Enterprise có giá từ $20 – $30/người dùng/tháng). Bảng dưới đây phân tích chi phí thực tế cho 1 giờ họp (60 phút):


| Hạng mục Xử lý (Cho 1 Giờ Họp) | Cấu hình 1: Hybrid Local-First (Tiết kiệm Tối đa & Bảo mật) | Cấu hình 2: Full Cloud Real-Time (Trực tiếp Tốc độ cao) |
| --- | --- | --- |
| 1. Nhận dạng Giọng nói (ASR) & Phân tách Người nói | Chạy Faster-Whisper Turbo (int8) + Pyannote 3.1 trên GPU nội bộ:Chi phí API = $0.00 (Tiêu thụ điện GPU ~ 150đ) | Sử dụng Soniox Streaming API hoặc Groq Whisper Cloud:Chi phí ~ $0.04 – $0.08 / giờ họp |
| 2. Dịch thuật Song ngữ (Tuỳ chọn khi họp Quốc tế) | Chỉ bật khi cần thiết qua Qwen 3.7 Flash:Chi phí ~ $0.005 / giờ họp | Dịch liên tục toàn bộ buổi họp qua Qwen 3.7 Flash:Chi phí ~ $0.015 / giờ họp |
| 3. Trích xuất Đa tác nhân (Extractor + Verifier + Q&A) | Sử dụng Gemini 3.5 Flash (~25.000 input tokens + 3.000 output tokens):Chi phí ~ $0.004 – $0.008 / giờ họp | Sử dụng Gemini 3.5 Flash / Llama 3.3 70B Cloud:Chi phí ~ $0.010 – $0.020 / giờ họp |
| TỔNG CHI PHÍ ƯỚC TÍNH / 1 GIỜ HỌP | ~ $0.005 – $0.012 / giờ họp (Tương đương ~ 150đ – 300đ / giờ) | ~ $0.065 – $0.115 / giờ họp (Tương đương ~ 1.600đ – 2.900đ / giờ) |


---

## ▌ PHẦN 11: CHỈ SỐ THÀNH CÔNG & KỊCH BẢN KIỂM THỬ NGHIỆM THU


### 11.1. Hệ thống Thước đo Kỹ thuật & Nghiên cứu Khoa học (KPIs & Scientific Metrics)


| Nhóm Chỉ số | Tên Thước đo (Metric) | Công thức / Phương pháp Đo lường | Mục tiêu Cam kết |
| --- | --- | --- | --- |
| Chất lượng Nhận dạng & Âm thanh | 1. Word Error Rate (WER)2. Technical Term Recall3. Diarization Error Rate (DER) | • WER = (S + D + I) / N trên tập dữ liệu họp IT tiếng Việt có Code-switching.• Tỷ lệ nhận dạng đúng các thuật ngữ chuyên ngành phần mềm trong Glossary.• DER đo độ chính xác phân tách người nói và gán nhãn lượt lời. | • WER <= 12.0%• Term Recall >= 92.0%• DER <= 15.0% |
| Chất lượng Trích xuất & Chống Ảo giác | 4. Action Item F1-Score5. Unassigned Task Recall6. Hallucination Rate | • Trung bình điều hòa giữa Precision và Recall khi bóc tách công việc.• Tỷ lệ phát hiện đúng các công việc bị bỏ ngỏ chủ ngữ [⚠️ CHƯA GIAO].• Tỷ lệ mục tóm tắt không có căn cứ trong bài nói gốc sau hậu kiểm. | • F1-Score >= 0.85• Recall >= 90.0%• Hallucination < 2.0% (100% hợp lệ mã nguồn) |
| Hiệu quả Nghiệp vụ & Trải nghiệm | 7. Time-to-Minutes Reduction8. System Usability Scale (SUS) | • Tỷ lệ tiết kiệm thời gian lập và kiểm chứng biên bản của PM/Tech Lead.• Điểm khảo sát trải nghiệm người dùng theo thang đo chuẩn quốc tế SUS. | • Giảm >= 70% thời gian• Điểm SUS >= 80 / 100 |


### 11.2. Danh mục Kịch bản Kiểm thử Nghiệm thu (Acceptance Test Cases AT-01 đến AT-08)


| Mã Kịch bản | Tên Kịch bản Nghiệm thu | Đầu vào & Thao tác Kiểm thử | Kết quả Kỳ vọng Đạt Chuẩn (Pass Criteria) |
| --- | --- | --- | --- |
| AT-01 | Kiểm thử Thu âm Kép & Khử vọng Hai tầng | Phát âm thanh cuộc họp qua loa ngoài trong khi bật cả Mic và System Audio trên trình duyệt. | EchoGate và TranscriptEcho loại bỏ các câu bị vọng lại từ loa; không xuất hiện dòng văn bản bị nhân đôi trên Transcript. |
| AT-02 | Kiểm thử Nhận dạng Tiếng Việt Trộn Mã IT & 5 Bộ lọc | Đưa đoạn âm thanh có chứa các từ 'refactor API, k6, 5000 CCU, Redis pool' và 10 giây im lặng cuối bài. | Nhận dạng đúng 100% thuật ngữ IT; 5 màng lọc chặn sạch các câu ảo giác lúc im lặng (không sinh câu 'Cảm ơn đã xem video'). |
| AT-03 | Kiểm thử Định danh Người nói bằng Giọng mẫu 3–5s | Nhấp vào nhãn SPEAKER_00 trên Cột Trái, bấm nghe mẫu âm thanh 3 giây và đổi tên thành 'Hải (Backend Dev)'. | Âm thanh mẫu phát tức thì; sau khi lưu, toàn bộ câu thoại, thẻ Action Items và Quyết định của SPEAKER_00 đều đổi sang tên mới. |
| AT-04 | Kiểm thử Phát hiện Công việc Vô chủ [⚠️ CHƯA GIAO] | Chạy trích xuất trên kịch bản có câu tỉnh lược chủ ngữ: 'Cuối tháng phải viết kịch bản stress-test 5.000 CCU nhé'. | Hệ thống tạo Action Item với assignee = null, is_unassigned = true và hiển thị huy hiệu cảnh báo đỏ [⚠️ CHƯA GIAO] trên bảng Kanban. |
| AT-05 | Kiểm thử Phân tách Quyết định FINAL vs UNRESOLVED | Kịch bản có 1 quyết định đã chốt (giữ PostgreSQL) và 1 đề xuất đang tranh luận chưa chốt (RabbitMQ sang Kafka). | Quyết định PostgreSQL nằm ở mục FINAL; đề xuất Kafka bắt buộc nằm ở mục UNRESOLVED kèm nhãn 'No final decision'. |
| AT-06 | Kiểm thử Hậu kiểm Tất định validate_summary_with() | Giả lập phản hồi LLM chứa mã nguồn không tồn tại [s999] hoặc câu trích dẫn bịa đặt không có trong bài nói. | Hàm validate_summary_with() tại Backend tự động phát hiện và cắt bỏ mục [s999] trước khi trả kết quả về Frontend. |
| AT-07 | Kiểm thử Chuẩn hóa Thời gian ISO-8601 từ Anchor Date | Cuộc họp có Anchor Date là Thứ Ba (06/10/2026), người nói giao hạn chót 'trước 17h chiều thứ Năm tuần này'. | Trường deadline_iso của Action Item được chuẩn hóa chính xác thành '2026-10-08T17:00:00+07:00'. |
| AT-08 | Kiểm thử Sóng âm < 100ms, Click-to-Seek & NoteChat | Mở phiên họp 60 phút, nhấp vào huy hiệu [s2] trên thẻ công việc và đặt câu hỏi trong NoteChat. | Sóng âm hiển thị dưới 100ms; nhấp [s2] tua trình phát đến đúng giây 16.0; NoteChat trả lời qua SSE kèm trích dẫn [[s2]]. |


---

## ▌ PHẦN 12: MA TRẬN RỦI RO & PHƯƠNG ÁN DỰ PHÒNG KỸ THUẬT (RISK MATRIX)

Mọi rủi ro tiềm ẩn về phần cứng, mạng truyền dẫn và mô hình AI đều được thiết kế sẵn cơ chế phòng ngừa và chuyển đổi dự phòng tự động (Graceful Fallback):


| Mã Rủi ro | Mô tả Rủi ro Kỹ thuật | Mức độ | Cơ chế Phòng ngừa & Phương án Dự phòng Tự động (Mitigation & Fallback) |
| --- | --- | --- | --- |
| R-01 | Tràn bộ nhớ GPU (CUDA Out-Of-Memory) khi chạy đồng thời Pyannote và Whisper trên máy cấu hình thấp. | Cao | Áp dụng cơ chế Nạp & Giải phóng VRAM Tuần tự (Sequential Model Loading): chạy xong Pyannote 3.1 phải giải phóng bộ nhớ rồi mới nạp Faster-Whisper int8. Nếu không có GPU, tự động chuyển sang Groq/Soniox Cloud API. |
| R-02 | Đứt kết nối mạng tạm thời hoặc nghẽn băng thông khi đang thu âm trực tiếp qua WebSocket. | Trung bình | AudioWorklet duy trì hàng đợi đệm (Backpressure Queue) kết hợp đồng hồ Sample-Count Clock để giữ chuẩn mốc giờ; tự động kết nối lại (Auto-reconnect) đồng thời lưu bản ghi dự phòng trên trình duyệt. |
| R-03 | Tiếng loa ngoài vọng ngược vào Micro gây nhân đôi câu thoại trong cuộc họp kết hợp (Hybrid Meeting). | Cao | Kích hoạt mặc định bộ lọc kép EchoGate (tương quan năng lượng 20ms >= 0.6) và TranscriptEcho (thu hồi câu trùng lặp >= 60% trong 15 giây). |
| R-04 | LLM trả về JSON sai cấu trúc hoặc bị cắt cụt nội dung do chạm giới hạn Max Output Tokens. | Trung bình | Sử dụng Pydantic v2 Structured Outputs kèm cơ chế tự thử lại (Retry tối đa 2 lần với cảnh báo lỗi cú pháp) và tính năng Auto-continue tự động nối tiếp luồng văn bản bị đứt. |
| R-05 | Nhiều thành viên tranh luận gay gắt nói đè lên nhau (Overlapping Speech) làm giảm độ chính xác ASR. | Trung bình | Sử dụng Pyannote 3.1 hỗ trợ phát hiện vùng chồng lấn kết hợp thuật toán Majority-Overlap Alignment; những câu có độ tự tin thấp được gắn nhãn để người chủ trì nghe lại qua Click-to-Seek. |
| R-06 | LLM nhầm lẫn tên người phát biểu với tên người được nhắc đến trong câu chuyện. | Cao | Kết hợp bước gán tên thật qua giọng mẫu 3–5 giây (HITL) trước khi trích xuất biên bản và áp dụng quy tắc Verifier kiểm tra chéo vai trò người giao – người nhận. |


---

## ▌ PHẦN 13: KẾ HOẠCH PHÁT HÀNH (G0–G4) & KỊCH BẢN DEMO 5 PHÚT


### 13.1. Lộ trình Phát hành theo 5 Cổng Kiểm soát Chất lượng (Release Gates G0 – G4)


| Cổng (Gate) | Tên Giai đoạn Phát triển | Hạng mục Bàn giao Trọng tâm (Key Deliverables) | Tiêu chí Vượt Cổng (Exit Criteria) |
| --- | --- | --- | --- |
| Gate G0 | Chốt Kiến trúc Hợp nhất & Bộ Dữ liệu Chuẩn | Hoàn thiện tài liệu Master PRD v3.0, JSON Schema hợp nhất và bộ dữ liệu họp mẫu IT tiếng Việt có gán nhãn Ground Truth. | 100% Schema Pydantic v2 và TypeScript đồng bộ; hoàn tất kịch bản mẫu Sprint 14. |
| Gate G1 | Đường ống Âm thanh Kép, Khử vọng & ASR | Hoàn thành WebAudio Capture (Mic + System), EchoGate, FFmpeg + peaks.json, Soniox Streaming và Faster-Whisper + 5 màng lọc. | WER <= 12% trên tập kiểm thử; thời gian dựng sóng âm < 100ms; không bị lỗi OOM. |
| Gate G2 | Phân tách Người nói, Định danh HITL & Dịch thuật | Tích hợp Pyannote 3.1, thuật toán Majority-Overlap Alignment, giao diện nghe mẫu giọng 3–5s và dịch thuật 2 tầng Qwen 3.7 Flash. | DER <= 15%; đổi tên SPEAKER_XX cập nhật tức thì toàn bộ phiên họp. |
| Gate G3 | Đa tác nhân, Biên bản 8 Nhóm & Hậu kiểm [s1..sN] | Xây dựng Extractor Agent, Verifier Agent, hàm validate_summary_with(), cảnh báo [⚠️ CHƯA GIAO] và quy đổi ISO-8601. | F1-Score Action Items >= 0.85; 100% mục tóm tắt có mã [sN] hợp lệ; tỷ lệ ảo giác < 2%. |
| Gate G4 | Tích hợp UI 2 Cột, Trợ lý Kép & Nghiệm thu NCKH | Hoàn thiện giao diện Dual-Column, Click-to-Seek 2 chiều, Late-Joiner Briefing 30s, LiveAssistant, NoteChat SSE và báo cáo thực nghiệm. | Vượt qua toàn bộ 8 kịch bản nghiệm thu AT-01..AT-08; sẵn sàng trình diễn Live Demo 5 phút. |


### 13.2. Kịch bản Phân cảnh Trình diễn Trực tiếp 5 Phút (Live Demo Storyboard)


| Thời lượng | Phân cảnh Trình diễn (Demo Scene) | Thao tác trên Giao diện & Điểm nhấn Thuyết trình trước Hội đồng |
| --- | --- | --- |
| Phút 0:00 – 1:00 | Cảnh 1: Tiếp nhận Kép & Dựng Sóng âm Tức thời | Trình diễn chế độ Thu âm trực tiếp trên trình duyệt (kèm khử vọng EchoGate) và chuyển sang mở tệp ghi âm cuộc họp 'Sprint 14 Review & Auth Hotfix'. Sóng âm WaveSurfer.js hiện ra tức thì (< 100ms) nhờ tệp peaks.json. |
| Phút 1:00 – 2:00 | Cảnh 2: Nhận dạng Thuật ngữ IT & Định danh Giọng mẫu 3 giây | Chỉ rõ Cột Trái nhận dạng chính xác các thuật ngữ 'refactor API, Rate Limiting, k6, 5.000 CCU, RabbitMQ, Kafka'. Nhấp vào SPEAKER_01, bấm nghe mẫu giọng 3 giây và đổi tên thành 'Hải (Backend Dev)'. |
| Phút 2:00 – 3:15 | Cảnh 3: Biên bản 8 Nhóm, Cảnh báo [⚠️ CHƯA GIAO] & Click-to-Seek | Mở Cột Phải: chỉ rõ sự tách biệt giữa quyết định FINAL (giữ PostgreSQL) và vấn đề UNRESOLVED (chưa chốt Kafka). Chuyển sang bảng Kanban: chỉ vào thẻ cảnh báo đỏ [⚠️ CHƯA GIAO] của task 'k6 stress-test 5.000 CCU'. Nhấp vào huy hiệu [s2] để trình phát tự động tua tới đúng giây 16.0. |
| Phút 3:15 – 4:15 | Cảnh 4: Trợ lý Người vào Muộn (30s) & Hỏi đáp NoteChat SSE | Bật thẻ 'Late-Joiner Briefing 30s' cho thành viên vào trễ. Sau đó gõ câu hỏi vào NoteChat: 'Tại sao nhóm chưa chuyển sang dùng Kafka?', hệ thống trả lời mượt qua SSE kèm thẻ trích dẫn [[s5]] nhấp để nghe lại. |
| Phút 4:15 – 5:00 | Cảnh 5: Rà soát HITL, Xuất Biên bản & Tổng kết Thực nghiệm | Người chủ trì gán người nhận cho task [⚠️ CHƯA GIAO], nhấn 'Xác nhận & Xuất Biên bản' ra định dạng Markdown/PDF chuẩn Agile và trình chiếu bảng kết quả thực nghiệm đối chứng (Ablation Studies). |


---

## ▌ PHẦN 14: QUYẾT ĐỊNH KIẾN TRÚC BASELINE & THIẾT KẾ THỰC NGHIỆM NCKH


### 14.1. Bảng 12 Quyết định Kiến trúc Cốt lõi Đã Chốt (Architectural Decisions D-01 đến D-12)


| Mã QĐ | Chủ đề Kiến trúc | Phương án Kỹ thuật Đã Chốt (Baseline Decision) | Lý do Kỹ thuật & Giá trị Đạt được |
| --- | --- | --- | --- |
| D-01 | Ngăn xếp Công nghệ 2 Ngôn ngữ | Chuẩn hóa toàn bộ dự án trên Next.js 15 (TypeScript) và Python FastAPI. | Loại bỏ sự phân mảnh công nghệ, dễ dàng triển khai Web/Cloud và tận dụng tối đa hệ sinh thái AI của Python. |
| D-02 | Chiến lược Đầu vào Âm thanh Kép | Hỗ trợ đồng thời Web Real-Time Capture (Mic + System Audio) và Offline File Upload. | Đáp ứng trọn vẹn cả nhu cầu trợ lý trực tiếp trong lúc họp và nhu cầu kiểm toán biên bản sau cuộc họp. |
| D-03 | Khử vọng Hai tầng (Dual-Layer AEC) | Kết hợp EchoGate (tương quan RMS 20ms >= 0.6) và TranscriptEcho (thu hồi câu lặp >= 60% trong 15s). | Triệt tiêu hoàn toàn hiện tượng nhân đôi câu thoại khi âm thanh từ loa ngoài dội ngược vào micro. |
| D-04 | Nhận dạng Giọng nói 2 Nhánh & 5 Bộ lọc | Kết hợp Soniox Streaming và Faster-Whisper Large-v3-Turbo (int8) đi qua 5 màng lọc chống ảo giác. | Đảm bảo độ trễ thấp khi họp trực tiếp và độ chính xác cao, bảo mật dữ liệu khi xử lý nội bộ. |
| D-05 | Quản lý VRAM Tuần tự (Sequential VRAM) | Chạy Pyannote 3.1 xong giải phóng VRAM rồi mới nạp Faster-Whisper. | Cho phép chạy toàn bộ pipeline AI nặng trên GPU 4GB–6GB VRAM mà không bao giờ bị lỗi tràn bộ nhớ (OOM). |
| D-06 | Định danh Người nói HITL 3–5 giây | Cắt mẫu giọng nói rõ nhất 3–5 giây cho từng SPEAKER_XX để người chủ trì nghe và gán tên thật. | Giải quyết triệt để bài toán gán tên người nói chính xác 100% mà không cần thu thập sinh trắc học từ trước. |
| D-07 | Ánh xạ Bí danh Ngắn [s1..sN] | Ánh xạ UUID câu thoại sang mã ngắn [s1..sN] trước khi đưa vào ngữ cảnh của LLM. | Tiết kiệm > 40% token, ngăn chặn lỗi LLM chép sai mã ID và phục vụ trực tiếp cho nút nhấn Click-to-Seek. |
| D-08 | Hậu kiểm Tất định validate_summary_with() | Kiểm chứng mã [sN], đối soát trích dẫn và tự tra cứu mốc giờ tại Backend Pydantic. | Đưa tỷ lệ Ảo giác về < 2% và đảm bảo mốc thời gian (Timestamp) chính xác tuyệt đối 100%. |
| D-09 | Biên bản 8 Nhóm Bảo thủ | Phân tách cứng giữa FINAL Decisions, TENTATIVE Decisions và UNRESOLVED Issues. | Ngăn chặn rủi ro nghiêm trọng khi LLM biến một ý kiến đang tranh luận thành quyết định kỹ thuật đã chốt. |
| D-10 | Cảnh báo Công việc Vô chủ [⚠️ CHƯA GIAO] | Không đoán mò người nhận khi câu giao việc khuyết chủ ngữ; bật cờ is_unassigned = true. | Khắc phục triệt để tình trạng thất thoát cam kết công việc trong các cuộc họp phần mềm tại Việt Nam. |
| D-11 | Chuẩn hóa Thời hạn ISO-8601 từ Anchor Date | Quy đổi mọi cụm từ chỉ thời gian tương đối sang chuẩn ISO-8601 dựa trên ngày giờ gốc của cuộc họp. | Giúp dữ liệu ngày hạn chót đồng nhất, sẵn sàng sắp xếp trên Kanban và tích hợp với lịch/Jira. |
| D-12 | Sóng âm Tức thời với peaks.json | Dùng FFmpeg tính toán trước biên độ sóng âm ra tệp tĩnh peaks.json ngay khi tiếp nhận tệp. | Giúp WaveSurfer.js vẽ thanh sóng âm dài 60 phút trong < 100ms, không gây đơ trình duyệt. |


### 14.2. Thiết kế 4 Thí nghiệm Đối chứng Khoa học (Ablation Studies cho Báo cáo NCKH)

Để chứng minh tính mới và đóng góp khoa học của đề tài trước Hội đồng Nghiệm thu NCKH, nhóm nghiên cứu thiết kế 4 thí nghiệm đối chứng (Ablation Studies) định lượng:


| Thí nghiệm Đối chứng | Cấu hình Cơ sở (Baseline) | Cấu hình Đề xuất (Proposed v3.0) | Chỉ số Đo lường & Kết quả Kỳ vọng |
| --- | --- | --- | --- |
| Thí nghiệm 1: Hiệu quả của Từ điển Ngữ cảnh IT & 5 Màng lọc Whisper | Chạy Whisper-large-v3 mặc định không có Glossary Prompt và không có bộ lọc hậu kỳ. | Faster-Whisper Large-v3-Turbo + IT Domain Glossary Prompt + 5 màng lọc chống ảo giác. | Đo WER và Technical Term Recall trên 20 cuộc họp IT tiếng Việt. Kỳ vọng giảm WER từ ~19.5% xuống <= 11.5% và loại bỏ 100% câu lặp vô nghĩa. |
| Thí nghiệm 2: Hiệu quả của Khử vọng Hai tầng (EchoGate + TranscriptEcho) | Thu âm trực tiếp Mic + System Audio không bật bộ lọc khử vọng. | Bật đồng thời EchoGate (20ms RMS >= 0.6) và TranscriptEcho (cửa sổ 15s >= 60%). | Đo tỷ lệ câu bị nhân đôi (Duplicate Utterance Rate) khi họp qua loa ngoài. Kỳ vọng giảm tỷ lệ câu vọng từ ~28% xuống < 1.5%. |
| Thí nghiệm 3: Đa tác nhân + Hậu kiểm Tất định [s1..sN] so với Single-Prompt LLM | Dùng 1 câu lệnh (Single-Prompt) yêu cầu LLM tóm tắt và tự xuất mốc thời gian (Timestamp). | Extractor Agent + Verifier Agent + Ánh xạ [s1..sN] + Hàm hậu kiểm validate_summary_with(). | Đo tỷ lệ Ảo giác (Hallucination Rate) và sai số Timestamp. Kỳ vọng giảm ảo giác từ ~14.2% xuống < 1.8% và đưa sai số Timestamp về 0ms. |
| Thí nghiệm 4: Phát hiện Task Vô chủ [⚠️ CHƯA GIAO] & Phân loại Quyết định | Trích xuất Action Items thông thường (ép LLM luôn phải điền tên người nhận). | Cơ chế nhận diện câu tỉnh lược chủ ngữ ([⚠️ CHƯA GIAO]) & tách nhóm FINAL / UNRESOLVED. | Đo Recall phát hiện task vô chủ và Precision phân loại quyết định. Kỳ vọng đạt Recall >= 90% và ngăn chặn > 95% lỗi gán nhầm người nhận việc. |


### 14.3. Danh mục Tài liệu Tham khảo Khoa học Chính (Key Scientific References)

[1] Radford, A., Kim, J. W., Xu, T., Brockman, G., McLeavey, C., & Sutskever, I. (2023): 'Robust Speech Recognition via Large-Scale Weak Supervision (Whisper)', Proceedings of the 40th International Conference on Machine Learning (ICML).

[2] Bredin, H. (2023): 'pyannote.audio 2.1 speaker diarization pipeline: principle, benchmark, and recipe', Proceedings of INTERSPEECH 2023.

[3] Madaan, A., Tandon, N., Gupta, P., et al. (2023): 'Self-Refine: Iterative Refinement with Self-Feedback and Verification in Large Language Models', Advances in Neural Information Processing Systems (NeurIPS).

[4] Gao, Y., Xiong, Y., Gao, X., et al. (2024): 'Retrieval-Augmented Generation for Large Language Models: A Survey on Grounded Generation and Hallucination Mitigation', arXiv preprint arXiv:2312.10997.
