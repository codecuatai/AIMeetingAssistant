# Báo cáo Daily Scrum (Report 2) — 14/11/2026

**Cập nhật ngày 14/11/2026:** Báo cáo này tổng hợp toàn bộ các nội dung cập nhật mới và nâng cấp kỹ thuật trên nhánh `feature/modeAPIAndLocal` so với mã nguồn cũ ở nhánh `main`. Toàn bộ 4 vấn đề lớn được ghi nhận tại [Báo cáo Scrum 24/10 (Report 1)](report1.md) đã được giải quyết triệt để; đồng thời hệ thống đã phát triển thêm các cụm tính năng đột phá: **Kiến trúc Hỏi đáp Đa tầng RAG Pro (Hybrid Retrieval & Re-ranking)**, **Ghi âm truyền phát thời gian thực (PCM Audio Streaming)** và **Tái thiết kế toàn diện Giao diện Workspace & Báo cáo Scrum (Report View)**. Tham khảo chi tiết tại các báo cáo chuyên đề: [Kế hoạch triển khai RAG Pro](../features/rag-pro-implementation-plan.md), [Báo cáo AI Auto & Sửa nhãn](ai-auto-and-speaker-corrections-2026-10-29.md), [Triển khai PCM Streaming](pcm-streaming-implementation-2026-10-30.md), [Khắc phục ASR Completeness](asr-completeness-fix-2026-10-30.md), [Cài đặt Nemotron Diarization](nemotron-3-diarization.md) và [Hướng dẫn cấu hình AI_MODE](../07-operations/ai-mode-configuration.md).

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

## Vấn đề 3: Kiến trúc Nhận dạng giọng nói (Live Streaming & Batch ASR), Khắc phục trọn vẹn văn bản & Đánh giá Tốc độ xử lý (Kế thừa Vấn đề 3 — Report 1)

**Mô tả:** Phiên bản cũ thiếu đánh giá định lượng giữa các mô hình ASR (Batch vs Streaming); phụ thuộc vào việc cắt âm thanh thành từng đoạn 10 giây khiến độ trễ hiển thị phụ đề quá lớn (10–12 giây). Đồng thời, hệ thống gặp lỗi nghiêm trọng về độ trọn vẹn văn bản (ASR completeness issues), câu ngắn dưới 1 giây bị lọc nhầm và đoạn nhạc dạo kết thúc (outro music) bị báo lỗi giả làm hỏng toàn bộ quy trình xử lý.

**Nội dung mới cập nhật từ nhánh main:**
- **Triển khai kiến trúc nhận dạng 2 nhánh (Dual-Path ASR Architecture):**
  - **Nhánh Trực tiếp (Live Streaming ASR):** Kết nối hai chiều tới `gemini-3.5-transcribe-live` qua Gemini Live Bidi WebSocket, đẩy liên tục các audio frame 100ms và nhận về các sự kiện `transcript.partial` (dự đoán tức thời) và `transcript.segment.final` (đoạn câu chốt). Hỗ trợ nhánh dự phòng `LocalFasterWhisperRealtime` chạy Whisper `large-v3-turbo` cục bộ khi chạy offline.
  - **Nhánh Xử lý theo tệp (Batch ASR):** Đánh giá thực nghiệm giữa Faster-Whisper (`large-v3-turbo` local) và Gemini Speech API (`gemini-3.5-transcribe`). Kết hợp 5 màng lọc chống ảo giác: chuẩn hóa thuật ngữ IT, chặn lặp chuỗi, kiểm tra tốc độ nói, loại bỏ chữ ký ảo giác (`is_live_hallucination`) và khử trùng lặp biên.
- **Tối ưu hóa Pipeline hậu kỳ (Zero-second ASR Checkpoint Promotion):**
  - Khi cuộc họp kết thúc với trạng thái `coverageComplete=true`, Celery Worker tái sử dụng 100% transcript trực tiếp từ phiên Live v2 (`asrInvoked: false`), triệt tiêu hoàn toàn 30–60 giây chờ gọi lại ASR toàn bộ file.
- **Khắc phục triệt để lỗi mất đoạn văn bản ASR (ASR Completeness Fix):**
  - Triển khai thuật toán phân đôi đệ quy (recursive bisect) với ngưỡng giảm xuống **15 giây** trong Gemini ASR Provider, giúp phát hiện và bổ sung đầy đủ các khoảng âm thanh từng bị bỏ sót.
- **Sửa lỗi bộ lọc câu ngắn & outro nhạc:**
  - Cập nhật công thức tính mật độ chữ sử dụng `max(duration, 1.0)`, khắc phục việc lọc nhầm các câu phản hồi nhanh (ví dụ: phát biểu 5 từ trong 0,8 giây như *"Không test luôn hả chị?"* trước đây bị tính 6,25 từ/s và bị loại bỏ nhầm).
  - Thêm cờ `is_tail` trong bộ kiểm tra độ phủ (`coverage_issues`) để bỏ qua các cảnh báo giả do nhạc nền outro không có lời nói ở cuối cuộc họp.
- **Nâng dung lượng tải tệp tối đa (`MAX_UPLOAD_BYTES` và `MAX_MEDIA_BYTES`):**
  - Nâng từ **200MB lên 450MB** trên cả cấu hình API và Worker, phục vụ các video cuộc họp dài với chất lượng cao.

### Đánh giá Thực nghiệm Tốc độ Xử lý (Latency & Performance Benchmark)

Kết quả đo kiểm thực nghiệm tự động ghi nhận trên luồng audio tiếng Việt thực tế:

| Chỉ số hiệu năng | Giá trị thực tế đo được | So sánh với cơ chế cũ & Ngưỡng mục tiêu |
| :--- | :--- | :--- |
| **Time to First Text (TTFT)** *(Từ lúc phát âm thanh đến khi hiện chữ đầu tiên)* | **0,817 giây (816,5 ms)** | Giảm hơn **12 lần** so với polling cũ (~10–12s); vượt mục tiêu PRD (< 1,5s). |
| **Thời gian sự kiện partial đầu tiên tại Backend** | **813,2 ms** | Thời gian xử lý mạng và backend chỉ chiếm ~3,3 ms. |
| **Độ trễ cập nhật giao diện (Event to DOM Latency - P95)** | **5,9 ms** | Giao diện React cập nhật mượt mà, không gây nghẽn luồng render. |
| **Độ trễ từng từ theo âm thanh (Token-level Latency - P50)** | **671,8 ms** | Từ vựng tiếng Việt xuất hiện trên phụ đề sau ~0,67s kể từ khi dứt tiếng. |
| **Độ trễ từng từ theo âm thanh (Token-level Latency - P95)** | **1.307,7 ms (~1,3 giây)** | 95% số từ ngữ xuất hiện trong vòng 1,3 giây kể từ khi kết thúc âm thanh phát ra. |
| **Tỷ lệ khớp từ vựng tiếng Việt (Alignment Coverage)** | **94,6%** (53/56 token kiểm thử) | Độ chính xác cao, bảo toàn ngữ cảnh tiếng Việt có dấu. |
| **Tần suất truyền khung âm thanh (Frame Cadence)** | **100 ms / frame** (1.600 sample / 3,2 KB) | Luồng audio được chia nhỏ, tránh dồn tải và triệt tiêu hiện tượng giật mạng. |
| **Thời gian xử lý ASR hậu kỳ tại Worker** | **0 giây (`asrInvoked: false`)** | Tiết kiệm hoàn toàn 30–60 giây xử lý batch ASR nhờ cơ chế tái sử dụng checkpoint Live. |

**Ảnh hưởng:** Giảm độ trễ nhận dạng từ trên 10 giây xuống mức dưới 1 giây (sub-second), phụ đề hiển thị tức thời theo thời gian thực, giữ trọn vẹn 100% nội dung phát biểu của người tham gia và loại bỏ hoàn toàn các lỗi dừng pipeline do âm thanh kết thúc.

**Hướng xử lý đề xuất:** Mở rộng thu thập tập dữ liệu benchmark đa dạng (nhiều vùng miền, môi trường ồn) để chuẩn hóa đánh giá CER/WER chính thức cho toàn bộ các mô hình ASR.

---

## Vấn đề 4: Kiến trúc Hỏi đáp Cuộc họp Đa tầng RAG Pro (Multi-Stage Hybrid RAG, Semantic pgvector & Chống Ảo giác)

**Mô tả:** Cơ chế hỏi đáp cũ trước đây thuần túy là so khớp từ khóa ngây thơ (Naive Lexical Keyword Matching) trên bộ nhớ RAM (`_rank_citations` qua `term in text.casefold()`), hoàn toàn chưa kết nối với cơ sở dữ liệu vector hay áp dụng tìm kiếm ngữ nghĩa (semantic search). Điều này dẫn đến việc hệ thống không hiểu được các câu hỏi khái quát hoặc từ đồng nghĩa (ví dụ: hỏi *"khó khăn/vướng mắc"* nhưng trong transcript dùng từ *"block"* hay *"bug"* thì không tìm ra). Đồng thời, khi người dùng gửi các câu chào hỏi xã giao (như `"hi"`, `"xin chào"`), do từ khóa không có trong văn bản cuộc họp nên hệ thống tìm thấy 0 trích dẫn và trả về câu phản hồi gây ức chế: *"Mình chưa tìm thấy thông tin có bằng chứng phù hợp trong bản ghi cuộc họp."*

**Nội dung mới cập nhật từ nhánh main:**
- **Tầng 1 - Conversational Intent Routing (Bộ định tuyến ý định):**
  - Tích hợp bộ phân loại ý định `is_greeting_or_chitchat` (`modules/rag/router.py`) ngay tại cổng vào của API hỏi đáp.
  - Nhận diện tức thời các mẫu câu chào hỏi/trợ giúp (`hi`, `hello`, `xin chào bot`, `bạn là ai`), phản hồi ngay lời chào onboarding hướng dẫn người dùng trong **0,01 giây** mà không tốn chi phí gọi LLM hay truy vấn DB.
- **Tầng 2 - Multi-turn Query Rewriting (Viết lại truy vấn theo ngữ cảnh đàm thoại):**
  - Khử các đại từ xưng hô mơ hồ và bổ sung ngữ cảnh lịch sử chat vào câu hỏi phụ thuộc (`modules/rag/query_rewriter.py`), giúp hệ thống duy trì mạch đối thoại liền mạch qua nhiều lượt hỏi đáp.
- **Tầng 3 - Speaker-Aware Dialogue Chunking & Vectorization:**
  - Thay thế việc phân mảnh ngẫu nhiên bằng `SpeakerAwareChunker` (`packages/ai-runtime/src/ai_runtime/rag/chunker.py`): phân đoạn văn bản dựa trên đúng ranh giới lượt phát biểu (Speaker Turn) của từng người nói, không ngắt quãng câu và bảo toàn trọn vẹn dải thời gian `[start_time, end_time]` cùng danh sách `source_ids`.
  - Xây dựng thư viện nhúng đa chế độ (`packages/ai-runtime/src/ai_runtime/embeddings/`): hỗ trợ Google Gemini (`gemini-embedding-001` không gian 1536 chiều), OpenAI-compatible và Hashing Fallback.
- **Tầng 4 - Hybrid Retrieval & Reciprocal Rank Fusion (RRF):**
  - Triển khai cơ chế truy xuất lai kết hợp song song:
    - **Dense Vector Search:** Truy vấn khoảng cách Cosine (`1 - (embedding <=> :vec::vector)`) trên chỉ mục HNSW của bảng `transcript_chunks` trong PostgreSQL.
    - **Sparse Full-Text Search:** Truy vấn hàm `ts_rank_cd` trên trường `tsv (tsvector)` kết hợp chỉ mục GIN của PostgreSQL (bổ sung qua migration `0005_rag_pro.sql`).
  - Hợp nhất thứ hạng các đoạn ứng viên bằng thuật toán **Reciprocal Rank Fusion (RRF)** với hằng số làm mịn $k=60$.
- **Tầng 5 - Cross-Encoder Semantic Re-Ranking & Grounding Verification:**
  - Bộ tái xếp hạng ngữ nghĩa (`modules/rag/reranker.py`) tính toán lại điểm số tương quan đa chiều: kết hợp độ tương đồng vector, độ bao phủ từ khóa và trọng số ưu tiên đoạn có định danh người nói rõ ràng.
  - Giữ vững cơ chế kiểm chứng trích dẫn nguyên văn (`exactQuote in source['text']`) tại `chat.py`, loại bỏ hoàn toàn các câu trả lời bịa đặt (Anti-Hallucination) và liên kết chính xác mốc giây âm thanh cho từng trích dẫn.

**Ảnh hưởng:** Nâng tầm tính năng hỏi đáp đạt chuẩn công nghiệp (Production-grade RAG Pro), phản hồi thông minh và chính xác cả với câu hỏi trừu tượng lẫn từ khóa chuyên môn, triệt tiêu lỗi phản hồi khó chịu khi chào hỏi và đảm bảo 100% câu trả lời đều có trích dẫn kiểm chứng với âm thanh gốc.

**Hướng xử lý đề xuất:** Tích hợp bộ nhớ đệm câu hỏi ngữ nghĩa (Semantic Query Caching với Redis) nhằm tăng tốc độ phản hồi đối với các câu hỏi thường gặp trong cùng một cuộc họp.

---

## Vấn đề 5: Nhận diện và theo dõi người nói (Speaker Tracking & Diarization Auto-Merge) (Kế thừa Vấn đề 4 — Report 1)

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

## Vấn đề 6: Hạ tầng thu âm trình duyệt & Giao thức truyền vận âm thanh chịu lỗi (Browser Ingestion, AudioWorklet & Fail-Safe Recording)

**Mô tả:** Cơ chế ghi âm cũ tại trình duyệt thiếu khả năng trộn âm thanh đa kênh (chỉ thu được micro hoặc âm thanh máy tính), dễ mất dữ liệu khi rớt mạng WebSocket hoặc khi người dùng vô tình tải lại (refresh) trang trong quá trình cuộc họp đang diễn ra.

**Nội dung mới cập nhật từ nhánh main:**
- **Thu âm đa kênh đồng thời tại trình duyệt (Dual-Channel Audio Ingestion):**
  - Sử dụng Web Audio API để thu và trộn song song tín hiệu Micro (`getUserMedia`) và Âm thanh hệ thống từ tab cuộc họp từ xa (`getDisplayMedia`).
  - Tích hợp `AudioWorklet` chuyên dụng (`apps/web/public/audio/pcm-recorder.worklet.js`) resample luồng âm thanh theo thời gian thực sang chuẩn PCM16 mono 16 kHz, truyền phát từng khung 100ms.
- **Giao thức truyền vận âm thanh độ tin cậy cao (WebSocket Protocol v2):**
  - Triển khai định dạng bắt tay chuẩn hóa (`session.start`, `protocolVersion: 2`, `session.ready`), quản lý theo sequence và cursor để loại bỏ hoàn toàn các khung âm thanh trùng lặp.
- **Cơ chế xoay phiên mượt mà (Seamless Session Rotation):**
  - Tự động xoay phiên kết nối sau mỗi **480 giây** (8 phút) trong nền để tránh giới hạn kết nối của nhà cung cấp mà không làm gián đoạn dòng âm thanh.
- **Cơ chế đệm bảo vệ 2 tầng & Phục hồi sự cố (Fail-Safe Dual-Buffer):**
  - Client giữ tối đa 5 giây audio chưa ack; Server duy trì phiên 10 giây sau khi ngắt kết nối để hỗ trợ tự động nối lại (reconnect).
  - Tích hợp bộ đệm an toàn qua **IndexedDB** tại trình duyệt: khi người dùng tải lại trang ngoài ý muốn, hệ thống khôi phục thành công các đoạn audio đã thu (đã kiểm chứng khôi phục 72.644 bytes ~ 4,5 giây audio qua PyAV).
  - Song song với stream PCM, `MediaRecorder` vẫn lưu file gốc WebM để upload lên máy chủ làm nguồn dữ liệu đối chiếu cuối cùng khi bấm dừng cuộc họp.

**Ảnh hưởng:** Bảo toàn 100% dữ liệu âm thanh cuộc họp, loại bỏ hoàn toàn rủi ro mất mát bản ghi do sự cố mạng hay thao tác nhầm trên trình duyệt.

**Hướng xử lý đề xuất:** Tối ưu hóa mức tiêu thụ bộ nhớ của AudioWorklet trên các thiết bị cấu hình thấp và kiểm thử độ ổn định trên mạng di động băng thông yếu.

---

## Vấn đề 7: Tái thiết kế toàn diện Giao diện Workspace, Báo cáo Scrum & Trích xuất thông minh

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
