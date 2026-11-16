# Kế hoạch Triển khai RAG Pro cho Tính năng Hỏi đáp Cuộc họp

## Mục tiêu
Nâng cấp toàn diện tính năng Hỏi đáp (Q&A) từ mức lọc từ khóa cơ bản hiện tại lên hệ thống **RAG Pro tiêu chuẩn production**: kết hợp Hybrid Search (pgvector + PostgreSQL Full-Text Search), Semantic Dense Embedding đa chế độ (API & Local), Speaker-Aware Chunking, Re-Ranking (Cross-Encoder) và Query Rewriting cho hội thoại nhiều lượt.

---

## Danh sách công việc thực hiện (Tasks)

- [x] **Task 1: CSDL PostgreSQL Migration cho Full-Text Search và Metadata**
  - Tạo tệp migration `infra/postgres/migrations/0005_rag_pro.sql`.
  - Thêm cột `tsv tsvector` tự động cập nhật qua trigger và đánh chỉ mục GIN (`transcript_chunks_tsv_idx`).
  - Thêm các cột metadata: `speaker_name`, `speaker_id`, `start_time`, `end_time` vào bảng `transcript_chunks`.
  - **Kiểm chứng:** File migration đã tạo thành công và đồng bộ với Docker compose volume.

- [x] **Task 2: Bộ cung cấp Dense Embedding đa chế độ trong `packages/ai-runtime`**
  - Mở rộng thư viện dùng chung `packages/ai-runtime/src/ai_runtime/embeddings/`:
    - `ports.py`: Định nghĩa giao diện `EmbeddingProvider` chuẩn.
    - `gemini.py`: Provider Gemini Embedding (`text-embedding-004`) tích hợp pool API keys.
    - `openai_compatible.py`: Provider tương thích chuẩn OpenAI (hỗ trợ Ollama `bge-m3`, vLLM, LiteLLM, OpenAI).
    - `hashing.py`: Provider hashing xác định phục vụ test và offline nhẹ.
    - `factory.py`: Tự động chọn provider theo biến môi trường `AI_MODE=auto|api_key|local`.
  - **Kiểm chứng:** Đã viết và chạy `pytest packages/ai-runtime/tests/test_embeddings.py` đạt 32/32 tests passed (100%), ruff check passed.

- [x] **Task 3: Module Cắt đoạn thông minh theo lượt hội thoại (Speaker-Aware Chunking)**
  - Tạo `services/api/src/modules/rag/chunker.py`:
    - Gom nhóm các lượt trao đổi thoại kế tiếp nhau theo cửa sổ trượt (sliding window, overlap turns).
    - Giữ trọn vẹn ngữ cảnh người nói kèm mốc thời gian `start_time`, `end_time` và `source_ids`.
  - **Kiểm chứng:** Đã viết và chạy `pytest services/api/tests/test_rag_chunker.py` đạt 3/3 tests passed, ruff check passed.

- [ ] **Task 4: Bộ truy xuất lai Hybrid Retriever (Dense Vector + BM25 Full-Text + RRF)**
  - Tạo `services/api/src/modules/rag/hybrid_retriever.py`:
    - Truy vấn song song: Dense Vector (khoảng cách cosine qua `pgvector`) và Sparse Search (`tsvector` rank qua PostgreSQL).
    - Hợp nhất và chuẩn hóa điểm số bằng thuật toán **Reciprocal Rank Fusion (RRF)** với $k=60$ để lấy Top 20–25 ứng viên.
  - **Kiểm chứng:** Test truy vấn với từ đồng nghĩa (ví dụ: câu hỏi dùng "ngân sách" trong khi transcript dùng "kinh phí") vẫn lọt vào Top candidates.

- [ ] **Task 5: Lớp chấm điểm và xếp hạng lại (Cross-Encoder Re-Ranker)**
  - Tạo `services/api/src/modules/rag/reranker.py`:
    - Tích hợp bộ re-ranking siêu nhẹ (FlashRank / Cross-Encoder) hoặc LLM Zero-shot scoring.
    - Chấm điểm tương tác trực tiếp cặp (Câu hỏi, Đoạn văn bản) từ Top 20 xuống **Top 5 đoạn chính xác nhất**.
  - **Kiểm chứng:** Đưa 15 đoạn văn bản ngẫu nhiên có độ tương đồng từ khóa thấp/cao, xác nhận Top 3 trả về đúng đoạn trả lời trực tiếp cho câu hỏi.

- [ ] **Task 6: Bộ làm rõ câu hỏi hội thoại nhiều lượt (Query Rewriter)**
  - Tạo `services/api/src/modules/rag/query_rewriter.py`:
    - Khi có lịch sử chat (Multi-turn conversation), gọi prompt LLM nhẹ để làm rõ các đại từ thay thế (ví dụ: *"Thế việc đó ai làm?"* $\rightarrow$ *"Ai phụ trách sửa lỗi outro bug?"*).
    - Tự động bỏ qua nếu là câu hỏi độc lập lượt đầu tiên.
  - **Kiểm chứng:** Test viết lại câu hỏi tiếp nối dựa trên 3 tin nhắn mẫu trước đó.

- [ ] **Task 7: Refactor API Service & Tích hợp vào Luồng Chat**
  - Tạo `services/api/src/modules/rag/service.py` (`RagService`) điều phối trọn gói: Query Rewrite $\rightarrow$ Hybrid Retrieval $\rightarrow$ Re-Ranking $\rightarrow$ Context Assembly.
  - Nâng cấp `services/api/src/api/routes/meetings.py` và `services/api/src/modules/intelligence/chat.py`:
    - Thay thế hàm lọc từ khóa `_rank_citations` cũ bằng `RagService`.
    - Duy trì lớp bảo vệ hậu kiểm chứng (Grounding Verifier) đối chiếu `exactQuote` chống ảo giác.
  - **Kiểm chứng:** Chạy `pytest services/api/tests/test_chat_llm.py` và kiểm tra endpoint `/meetings/{id}/chat` trả về câu trả lời kèm trích dẫn chính xác.

- [ ] **Task 8: Nâng cấp quy trình lập chỉ mục ở Worker Pipeline**
  - Cập nhật `services/worker/src/pipelines/runner.py` và `tasks/pipeline_tasks.py`:
    - Khi cuộc họp kết thúc bước Diarization, tác vụ `index_rag` gọi `SpeakerAwareChunker` và `EmbeddingProvider` mới để lập chỉ mục chuẩn vào PostgreSQL.
  - **Kiểm chứng:** Chạy `pytest services/worker/tests/` đảm bảo không phát sinh lỗi hồi quy trong pipeline.

- [ ] **Task 9: Kiểm thử toàn diện & Chuẩn hóa chất lượng (Linting & CI)**
  - Chạy toàn bộ suite kiểm tra:
    - `ruff check src tests` trên cả `services/api` và `services/worker`.
    - `pytest` toàn bộ hệ thống.
    - `pnpm typecheck` và `pnpm lint:web`.
  - **Kiểm chứng:** Tất cả các lệnh kiểm tra đều đạt mã thoát 0 (All checks passed).

---

## Điều kiện hoàn thành (Done When)
- [ ] Tính năng hỏi đáp hiểu được từ đồng nghĩa, thuật ngữ chuyên ngành và trả lời chính xác kèm mốc thời gian / trích dẫn audio.
- [ ] Hỗ trợ hội thoại nhiều lượt mượt mà, tự hiểu câu hỏi tiếp nối.
- [ ] Hoạt động trơn tru trên cả 3 chế độ `AI_MODE=auto|api_key|local`.
- [ ] Toàn bộ CI (API, Worker, Web) xanh 100%.
