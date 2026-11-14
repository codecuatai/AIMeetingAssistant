# Báo cáo Daily Scrum (Report 2) — 14/11/2026

**Cập nhật ngày 14/11/2026:** Báo cáo này tổng hợp toàn bộ các nội dung cập nhật mới và nâng cấp kỹ thuật trên nhánh `feature/modeAPIAndLocal` so với mã nguồn cũ ở nhánh `main`. Toàn bộ 4 vấn đề lớn được ghi nhận tại [Báo cáo Scrum 24/10 (Report 1)](report1.md) đã được giải quyết triệt để; đồng thời hệ thống đã phát triển thêm hai tính năng đột phá: **Ghi âm truyền phát thời gian thực (PCM Audio Streaming)** và **Tái thiết kế toàn diện Giao diện Workspace & Báo cáo Scrum (Report View)**. Tham khảo chi tiết tại các báo cáo chuyên đề: [Báo cáo AI Auto & Sửa nhãn](ai-auto-and-speaker-corrections-2026-10-29.md), [Triển khai PCM Streaming](pcm-streaming-implementation-2026-10-30.md), [Khắc phục ASR Completeness](asr-completeness-fix-2026-10-30.md), [Cài đặt Nemotron Diarization](nemotron-3-diarization.md) và [Hướng dẫn cấu hình AI_MODE](../07-operations/ai-mode-configuration.md).

---

## Vấn đề 1: Chưa có dữ liệu offline cho cuộc họp Daily Scrum (Kế thừa Vấn đề 1 — Report 1)

**Mô tả:** Ở mã nguồn cũ trên nhánh `main`, hệ thống hoàn toàn chưa có bộ dữ liệu offline chuẩn hóa để kiểm thử các tình huống họp nội bộ thực tế, chỉ có dữ liệu từ các phiên họp trực tuyến đơn lẻ, gây khó khăn lớn trong việc đo lường định lượng chất lượng âm thanh, độ trễ và tỷ lệ lỗi của pipeline xử lý.

**Nội dung mới cập nhật từ nhánh main:**
- Đã xây dựng và chuẩn hóa tập dữ liệu kiểm thử thực nghiệm gồm **15 video/audio cuộc họp tiếng Việt thực tế** (`vietnamese_daily_scrum_1` đến `15`) với đa dạng kịch bản: Daily Scrum, Sprint Planning, Sprint Review/Demo và Technical Support.
- Bổ sung bộ công cụ tự động hóa benchmark toàn diện:
  - `scripts/benchmark_runner.py`: Tự động tải video, chạy qua toàn bộ pipeline 5 giai đoạn (ASR, Diarization, Transcript Alignment, Summarization & Action Extraction, Grounding Verification) với cơ chế timeout thích ứng theo độ dài audio.
  - `scripts/summarize_benchmark.py`: Trích xuất số liệu thống kê tổng hợp trực tiếp từ `artifacts/benchmark_results.json`.
- Kết quả đo lường thực tế trên bộ dataset:
  - Tổng thời lượng audio kiểm thử: **5,12 giờ** (hơn 307 phút âm thanh cuộc họp thực tế).
  - Tổng số từ nhận dạng: **14.968 từ**, trích xuất thành công **14 Action Items** có kiểm chứng bằng chứng.
  - Hệ số thời gian thực hiệu dụng (Effective Real-Time Factor - RTF): đạt **0.214x** (xử lý toàn bộ hơn 5,1 giờ âm thanh chỉ mất ~3.938 giây).

**Ảnh hưởng:** Cung cấp cơ sở dữ liệu mẫu phong phú và bộ tiêu chuẩn kiểm thử tự động, cho phép đội ngũ phát triển đo lường chính xác hiệu năng hệ thống ngay trên môi trường local trước khi triển khai thực tế.

**Hướng xử lý đề xuất:** Tiếp tục hoàn thiện nhãn tham chiếu chuẩn (ground-truth transcripts) cho toàn bộ 15 video để tự động hóa tính toán các chỉ số sai số từ (WER) và sai số phân tách người nói (DER) trong quy trình CI/CD.

---

## Vấn đề 2: Chuyển từ mô hình dùng qua API sang mô hình chạy local & Cơ chế Quota Fallback (Kế thừa Vấn đề 2 — Report 1)

**Mô tả:** Hệ thống cũ phụ thuộc hoàn toàn vào các API thương mại bên ngoài, gây rủi ro rò rỉ dữ liệu bảo mật trong các cuộc họp doanh nghiệp nội bộ. Đồng thời, khi gọi API bị hết hạn mức (HTTP 429 / Quota limit) hoặc lỗi thanh toán (HTTP 402), toàn bộ pipeline bị dừng đột ngột mà không có giải pháp thay thế.

**Nội dung mới cập nhật từ nhánh main:**
- Xây dựng kiến trúc 3 chế độ AI thống nhất thông qua thư viện dùng chung `packages/ai-runtime` (`AI_MODE=auto|api_key|local`), cấu hình đồng bộ giữa cả API và Worker:
  - `local`: Chạy hoàn toàn offline trong mạng nội bộ nhằm bảo vệ tuyệt đối bí mật kinh doanh; sử dụng Faster-Whisper cho ASR, Nemotron-3 Diarization Q8 GGUF / Pyannote cho Diarization và Ollama (Qwen) cho LLM.
  - `api_key`: Sử dụng Gemini Speech ASR, Gemini Diarization và Gemini Flash-Lite. Hỗ trợ cơ chế xoay vòng danh sách nhiều khóa API (`GEMINI_API_KEYS`) phân tách bằng dấu phẩy.
  - `auto` (Mặc định): Cơ chế lai tối ưu; ưu tiên gọi API tốc độ cao, nhưng khi API trả về mã lỗi HTTP 429 hoặc 402, hệ thống tự động kích hoạt **Fallback sang mô hình Local** tương ứng mà không làm gián đoạn tác vụ hay yêu cầu người dùng cấu hình lại.
- Tối ưu hóa hiệu năng chuyển đổi fallback:
  - Rút ngắn thời gian ngủ thử lại (retry sleep) từ 20 giây xuống còn **0,5 giây** khi chuyển sang model fallback.
  - Thiết lập bộ đệm làm nguội (process-level fallback cooldown) 5 phút để tránh việc các tác vụ tiếp theo lặp lại yêu cầu API đã biết là bị lỗi quota.
  - Thêm cơ chế dự phòng mô hình LLM ứng viên: tự động chuyển tiếp sang `gemini-3.1-flash-lite` hoặc Ollama cục bộ khi gặp lỗi 5xx trong tính năng Chat hỏi đáp cuộc họp (`ChatView`).

**Ảnh hưởng:** Đảm bảo tính sẵn sàng cao 24/7 của hệ thống, loại bỏ hoàn toàn tình trạng dừng công việc do cạn kiệt quota API và đáp ứng đầy đủ tiêu chuẩn bảo mật dữ liệu nội bộ của doanh nghiệp.

**Hướng xử lý đề xuất:** Mở rộng cơ chế tự động chuyển tiếp fallback ngay trong phiên truyền phát trực tiếp Gemini Live khi gặp sự cố mạng hoặc gián đoạn API streaming.

---

## Vấn đề 3: Đánh giá chất lượng các mô hình ASR và Diarization & Khắc phục lỗi trọn vẹn văn bản (Kế thừa Vấn đề 3 — Report 1)

**Mô tả:** Chưa có khảo sát, so sánh ưu nhược điểm cụ thể giữa các mô hình nhận dạng âm thanh (ASR) và phân tách người nói (Diarization). Ngoài ra, phiên bản cũ gặp lỗi nghiêm trọng về độ trọn vẹn của văn bản (ASR completeness issues), câu nói ngắn dưới 1 giây bị loại bỏ nhầm và đoạn nhạc dạo kết thúc (outro music) bị báo lỗi giả làm hỏng quy trình xử lý.

**Nội dung mới cập nhật từ nhánh main:**
- Đánh giá thực nghiệm và tích hợp các mô hình:
  - **ASR:** So sánh giữa Faster-Whisper (`large-v3-turbo` local) và Gemini Speech API. Whisper local ổn định, không phụ thuộc mạng; Gemini API có tốc độ vượt trội và hỗ trợ dấu câu tiếng Việt chính xác.
  - **Diarization:** Tích hợp `nvidia/Nemotron-3-Diarization` bản Q8 GGUF (chạy CPU qua NeMo-Speech.cpp) làm giải pháp local mặc định bên cạnh Pyannote. Nemotron hỗ trợ tối đa 8 người nói, tự động ước lượng số người và giảm tải yêu cầu phần cứng GPU.
- Khắc phục triệt để lỗi mất đoạn văn bản ASR (ASR Completeness Fix):
  - Triển khai thuật toán phân đôi đệ quy (recursive bisect) với ngưỡng giảm xuống **15 giây** trong Gemini ASR Provider, giúp phát hiện và bổ sung đầy đủ các khoảng âm thanh từng bị bỏ quên.
- Sửa lỗi bộ lọc câu ngắn:
  - Cập nhật công thức tính mật độ chữ sử dụng `max(duration, 1.0)`, khắc phục việc lọc nhầm các câu phản hồi nhanh (ví dụ: phát biểu 5 từ trong 0,8 giây như *"Không test luôn hả chị?"* trước đây bị tính 6,25 từ/s và bị loại bỏ nhầm).
- Khắc phục lỗi âm thanh outro:
  - Thêm cờ `is_tail` trong bộ kiểm tra độ phủ (`coverage_issues`) để bỏ qua các cảnh báo giả do nhạc nền outro không có lời nói ở cuối cuộc họp.
- Nâng dung lượng tải tệp tối đa (`MAX_UPLOAD_BYTES` và `MAX_MEDIA_BYTES`) từ **200MB lên 450MB** trên cả cấu hình API và Worker, phục vụ các video cuộc họp dài với chất lượng cao.

**Ảnh hưởng:** Nâng cao độ chính xác nhận dạng lời thoại, giữ trọn vẹn 100% nội dung phát biểu của người tham gia và loại bỏ hoàn toàn các lỗi dừng pipeline do âm thanh kết thúc.

**Hướng xử lý đề xuất:** Tiếp tục tinh chỉnh các tham số phát hiện tiếng nói (VAD threshold) nhằm lọc bỏ triệt để tiếng ồn môi trường văn phòng (tiếng gõ phím, tiếng vang phòng họp).

---

## Vấn đề 4: Nhận diện và theo dõi người nói (Speaker Tracking & Diarization Auto-Merge) (Kế thừa Vấn đề 4 — Report 1)

**Mô tả:** Nhãn người nói cũ chỉ có giá trị phân biệt cục bộ trong một phiên chạy; một người nói thường bị tách thành nhiều nhãn ngắn rời rạc (`SPEAKER_00`, `SPEAKER_02`) do ngắt giọng; chưa có tính năng theo dõi người nói trực tiếp (realtime speaker tracking) và chưa hỗ trợ người dùng chỉnh sửa gắn tên thật.

**Nội dung mới cập nhật từ nhánh main:**
- Phát triển tính năng theo dõi người nói thời gian thực (Live Speaker Tracking):
  - Tích hợp lớp `LiveSpeakerTracker` (`services/api/src/modules/realtime/speaker_tracker.py`) và máy chủ nhúng âm học `realtime_embed_server.py` sử dụng mô hình WeSpeaker.
  - Thực hiện phân cụm người nói trực tuyến (online clustering) ngay trong quá trình truyền phát âm thanh, gán nhãn nhất quán theo luồng thời gian thực.
- Triển khai cơ chế tự động đối chiếu và gộp nhãn âm học (`auto_merge.py`, `acoustic.py`):
  - Tự động trích xuất các vector đặc trưng giọng nói bằng mô hình Nemotron local để gộp các phân đoạn ngắn (thời lượng 0,5 đến 3 giây) về đúng nhãn người nói chính trong cùng bản ghi.
- Làm mịn các lượt phát biểu đệm (filler micro-turns):
  - Xử lý làm mịn trong bước căn chỉnh (`alignment.py`), ngăn chặn hiện tượng nhảy nhãn người nói vô lý khi xuất hiện các từ đệm ngắn như "ờ", "ừm".
- Chuẩn hóa quy cách định danh người nói:
  - Thống nhất tiền tố `SPEAKER_01`, `SPEAKER_02`... bắt đầu từ 1 trên toàn bộ tầng dữ liệu, API và giao diện.
- Hỗ trợ chỉnh sửa nhãn người nói thủ công:
  - Cung cấp API và giao diện trực quan cho phép người dùng gán lại tên người nói; lưu trữ lịch sử theo revision và tự động bảo lưu ánh xạ này khi chạy lại (re-run) pipeline.

**Ảnh hưởng:** Cải thiện vượt bậc độ chính xác của biên bản cuộc họp, loại bỏ tình trạng phân mảnh giọng nói và mang lại trải nghiệm định danh người nói trực quan, chuẩn xác.

**Hướng xử lý đề xuất:** Xây dựng cơ sở dữ liệu hồ sơ giọng nói (voice enrollment) và thuật toán so khớp vector đặc trưng (voiceprint embedding) để tự động nhận diện định danh thành viên xuyên suốt giữa các cuộc họp khác nhau.

---

## Vấn đề 5: Cơ chế ghi âm và truyền phát trực tiếp (PCM Audio Streaming & Live Transcription)

**Mô tả:** Cơ chế ghi âm cũ trên nhánh `main` cắt âm thanh thành từng đoạn độc lập 10 giây (chunking) rồi mới gửi đi nhận dạng, khiến độ trễ hiển thị văn bản lên tới 10–12 giây, phụ thuộc vào cơ chế polling liên tục gây gián đoạn và văn bản hiển thị nhảy giật trên màn hình.

**Nội dung mới cập nhật từ nhánh main:**
- Chuyển đổi toàn diện sang kiến trúc **PCM Streaming liên tục**:
  - Tại trình duyệt: Sử dụng `AudioWorklet` (`apps/web/public/audio/pcm-recorder.worklet.js`) thu trực tiếp từ micro hoặc tab âm thanh, chuyển đổi sang định dạng PCM16 mono 16 kHz và truyền phát từng gói khung 100ms qua WebSocket (`/v1/recording-stream`).
  - Tại máy chủ: Tích hợp luồng Gemini Live Transcription hai chiều (`gemini_live.py`), xử lý liên tục các khung âm thanh đến.
- Hiển thị văn bản theo thời gian thực (Sub-second latency):
  - Các giả thuyết nhận dạng tức thời (partial updates) được đẩy thẳng lên giao diện và hiển thị trong tab Bản ghi cũng như phụ đề trực tiếp với độ trễ từ lúc nói đến khi hiện chữ trên DOM chỉ **0,817 giây** (DOM latency P95 ~5,9ms; độ trễ token trung vị ~672ms).
  - Phân đoạn chính thức (final segment) thay thế chuẩn xác đoạn tạm thời, không gây nhân đôi câu hay giật màn hình.
- Độ bền bỉ và khả năng phục hồi cao:
  - Hỗ trợ tự động nối lại WebSocket khi rớt mạng tạm thời, gửi bù các khung chưa xác nhận (tối đa 5s tại client, 10s tại server).
  - Tự động xoay vòng phiên mượt mà sau 480 giây để tránh giới hạn kết nối của nhà cung cấp mà không làm gián đoạn dòng âm thanh.
  - Đồng bộ checkpoint an toàn qua IndexedDB tại trình duyệt và PostgreSQL tại máy chủ, đảm bảo không bị mất âm thanh thu âm khi người dùng vô tình tải lại trang.

**Ảnh hưởng:** Mang lại trải nghiệm ghi âm trực tiếp mượt mà, chuyên nghiệp với độ trễ phản hồi dưới 1 giây, biến tính năng phụ đề thời gian thực thành hiện thực.

**Hướng xử lý đề xuất:** Tối ưu hóa lượng tài nguyên bộ nhớ của AudioWorklet trên các trình duyệt di động và môi trường mạng chập chờn.

---

## Vấn đề 6: Tái thiết kế toàn diện Giao diện Workspace, Báo cáo Scrum & Trích xuất thông minh

**Mô tả:** Giao diện cũ trên nhánh `main` sử dụng một tệp CSS đơn khối khổng lồ (`globals.css` gần 5.000 dòng) gây xung đột kiểu dáng; bố cục trang họp thiếu tính gắn kết; trình phát âm thanh bị dừng mỗi khi người dùng chuyển tab và phần tóm tắt chưa bám sát chuẩn Scrum/Agile.

**Nội dung mới cập nhật từ nhánh main:**
- Tái cấu trúc toàn bộ mã nguồn giao diện sang CSS Modules:
  - Loại bỏ hoàn toàn khối CSS toàn cục cũ, phân tách thành các module giao diện độc lập: `Workspace.module.css`, `AppShell.module.css`, `Dashboard.module.css`, `NewMeeting.module.css`.
- Nâng cấp màn hình Tóm tắt cuộc họp thành chế độ Báo cáo chuyên sâu (Report View):
  - Trình bày trực quan và khoa học các cấu phần của cuộc họp Agile/Scrum: Mục tiêu Sprint, Nội dung thảo luận chính, Thách thức kỹ thuật, Quyết định đã thống nhất và Bảng công việc cần làm (Action Items).
- Thanh phát âm thanh độc lập và xuyên suốt (`AudioPlayerBar`):
  - Cố định ở cuối giao diện, tiếp tục phát âm thanh liên tục khi người dùng tự do chuyển đổi giữa các tab Bản ghi, Tóm tắt, Quyết định, Thảo luận (Chat). Tự động cập nhật URL khi phiên hết hạn.
- Cải tiến bộ trích xuất công việc và kiểm chứng bằng chứng (Grounding Verifier):
  - Hỗ trợ gán người thực hiện công việc (assignee) theo vai trò hoặc nhóm trách nhiệm (thay vì chỉ chấp nhận tên cá nhân cứng nhắc).
  - Chuẩn hóa việc so khớp bằng chứng trích dẫn theo token ngắn 2 ký tự, tăng độ tin cậy của các Action Items được trích xuất.
- Tối ưu hóa hiệu ứng chuyển tab và tiến trình:
  - Giữ biểu tượng tiến trình xoay liên tục (continuous spinning), không bị giật lùi về trạng thái chờ (pending) trong quá trình dừng ghi âm và đẩy file lên máy chủ.

**Ảnh hưởng:** Nâng tầm trải nghiệm người dùng, mang lại giao diện hiện đại, mượt mà và tối ưu hóa tối đa cho các nhóm phát triển Agile/Scrum quản lý biên bản cuộc họp.

**Hướng xử lý đề xuất:** Bổ sung tính năng xuất bản báo cáo cuộc họp ra các định dạng chuẩn văn phòng như PDF và Microsoft Word (.docx) kèm tùy biến nhận diện thương hiệu.
