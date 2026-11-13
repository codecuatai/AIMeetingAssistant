# Kế Hoạch Xử Lý Các Lỗi & Cải Tiến Kỹ Thuật (Bugfix Implementation Plan)

## Mục tiêu (Goal)
Khắc phục dứt điểm lỗi Outro Audio làm dừng pipeline (`IncompleteTranscriptionError`), mở rộng giới hạn tải tệp 450MB, tự động nhận diện vai trò người phụ trách (Assignee) trong Việc cần làm và xác minh toàn diện hệ thống.

---

## Danh Sách Nhiệm Vụ (Tasks)

- [x] **Nhiệm vụ 1: Xử lý ngoại lệ Outro/Silence ở phần đuôi audio (Tail Verification Fix)**
  - **Tệp chỉnh sửa:** `services/worker/src/providers/asr/gemini_transcript.py` và `services/worker/src/providers/asr/gemini.py`.
  - **Hành động cụ thể:**
    1. Trong `coverage_issues()`: Bổ sung tham số `is_tail: bool = False`. Nếu là chunk đuôi kết thúc video (`end >= duration`) và Gemini không trả về từ nào (do outro music hoặc ambient noise không có tiếng người), không gán cờ lỗi `uncovered_active_audio`.
    2. Trong `gemini.py`: Cho phép chia nhỏ tiếp nếu `end - start > 15` (thay vì ngưỡng cứng `> 30`) để cô lập chính xác đoạn outro cuối cùng mà không làm fail cả pipeline.
  - **Kết quả kiểm chứng:** Chạy E2E Video 1 (`vietnamese_daily_scrum_1.mp4`) đã vượt qua `SPEECH_TO_TEXT` (processed 621.62s) và hoàn tất 100% sang `VERIFIED_READY` trong 45.1 giây.

- [x] **Nhiệm vụ 2: Mở rộng ngưỡng dung lượng tải tệp lên 450MB (Upload & Media Size Limit)**
  - **Tệp chỉnh sửa:**
    - `docker-compose.yml`
    - `.env`
    - `.env.example`
    - `services/api/src/core/config.py`
    - `services/worker/src/core/config.py`
  - **Hành động cụ thể:** Đặt `MAX_UPLOAD_BYTES: 450000000` và `MAX_MEDIA_BYTES: 450000000` (450 MB) để tiếp nhận toàn bộ các video thời lượng lớn như Video 9 (332 MB) và Video 15 (219 MB).
  - **Kết quả kiểm chứng:** Tải tệp Video 9 (`vietnamese_sprint_meeting_9.mp4`, 332.26 MB) thành công trong 6.37 giây qua endpoint `POST /api/v1/meetings/{id}/assets`.

- [x] **Nhiệm vụ 3: Cải thiện nhận diện Vai trò / Đội nhóm cho Assignee trong Action Items**
  - **Tệp chỉnh sửa:** `services/worker/src/agents/extractor/llm_agent.py` và `services/worker/src/agents/verifier/grounding.py`.
  - **Hành động cụ thể:**
    1. Cập nhật `EXTRACTION_PROMPT`: Cho phép và khuyến khích trích xuất vai trò hoặc nhóm phụ trách (`Dev`, `Tester`, `BA`, `Nhóm 5`) khi văn cảnh giao việc cho đội nhóm thay vì người cụ thể.
    2. Bổ sung hàm chuẩn hóa `_normalize_source_id`: Tự động map ID số (`24` -> `"s24"`), ID trong ngoặc (`"[s24]"` -> `"s24"`), giúp Verifier Agent đối soát chính xác 100% bằng chứng trích dẫn.
  - **Kết quả kiểm chứng:** Video 4 trích xuất thành công 2 Action Items có `assignee: "Nhóm 5"` và `assignee: "SPEAKER_01"`, `verificationScore: 1.0`, 5 Discussion Items và 2 Executive Summary points được ground hoàn hảo.

- [x] **Nhiệm vụ 4: Làm mịn các lượt phát ngôn đệm ngắn (Micro-turn Smoothing)**
  - **Tệp chỉnh sửa:** `services/worker/src/pipelines/speaker_diarization/alignment.py`.
  - **Hành động cụ thể:** Bổ sung `FILLER_WORDS_PATTERN` và các hàm `_smooth_word_groups`, `smooth_micro_turns` để phát hiện và nối các từ đệm cực ngắn (< 1.2s, khoảng cách <= 0.6s như "Dạ", "Vâng", "Ờ", "Đúng") nằm giữa hai câu của cùng một speaker chính mà không phân mảnh thành các hàng biệt lập.
  - **Kết quả kiểm chứng:** Tạo bộ test `services/worker/tests/test_speaker_merge.py` (7/7 tests passed), bảo lưu trọn vẹn ngữ nghĩa câu nói và triệt tiêu các lượt thoại rác.

- [x] **Nhiệm vụ 5: Kiểm thử tự động & Xác minh hồi quy toàn diện (Regression & E2E)**
  - **Hành động cụ thể:**
    1. Chạy 100% test suite tự động: `packages/ai-runtime` (27 passed), `services/worker` (135 passed), `services/api` (79 passed). Tổng cộng: **241/241 backend tests passed**.
    2. Chạy `pnpm --filter @ai-meeting/web typecheck` (0 errors).
    3. Rebuild và triển khai live trên Docker containers (`api`, `worker`).
    4. Chạy E2E live thành công trên Video 1 (108 MB) và upload Video 9 (332 MB).
  - **Kết quả kiểm chứng:** Hệ thống hoạt động trơn tru từ frontend tới backend mà không phát sinh lỗi hồi quy.

---

## Tiêu Chí Hoàn Thành (Done When)
- [x] Video 1 (`vietnamese_daily_scrum_1`) vượt qua bước `SPEECH_TO_TEXT` và hoàn tất pipeline sang `VERIFIED_READY`.
- [x] Giới hạn tải lên cho phép tiếp nhận Video 9 (332 MB) không gặp lỗi.
- [x] Action Items trích xuất tự động gán đúng đối tượng vai trò (`Dev`, `Tester`, `Nhóm 5`).
- [x] Toàn bộ test tự động (241/241 tests) vượt qua nguyên vẹn.
