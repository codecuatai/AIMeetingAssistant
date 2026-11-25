# Kế hoạch Triển khai Chi tiết: Thu âm Giọng mẫu, Quản lý Gán tên & Tự động Nhận diện Người nói

> **Nhánh phát triển:** `feat/speaker-voice-enrollment`  
> **Tài liệu giải thích nghiệp vụ:** [speaker-identification.md](speaker-identification.md)

---

## 1. Mục tiêu và Phạm vi

Xây dựng trọn vẹn quy trình **Pre-meeting Voice Enrollment → Manager Labeling → In-meeting Automatic Speaker Identification** trên nhánh `feat/speaker-voice-enrollment`:

1. **Nhân viên thu âm giọng mẫu (Employee Enrollment):** Nhân viên tự thu âm đoạn thoại 8–20 giây (hoặc upload tệp âm thanh) trên giao diện Web. Hệ thống chuẩn hóa về PCM16 mono 16kHz, trích xuất vector đặc trưng WeSpeaker 256 chiều và lưu mẫu ở trạng thái chờ duyệt (`PENDING_REVIEW`).
2. **Quản lý nghe kiểm tra & gán tên (Manager Review & Directory):** Quản lý nghe lại đoạn ghi âm mẫu trong trang **Danh bạ giọng nói (`/voices`)**, đặt tên hiển thị (`display_name`), phòng ban/tài khoản nhân viên (`user_id`), và kích hoạt (`ACTIVE`). Có thể bổ sung nhiều mẫu giọng vào cùng một hồ sơ để tăng độ ổn định khi dùng nhiều microphone khác nhau.
3. **Tự động gán tên trong cuộc họp (Cả 2 chế độ):**
   - **Realtime Streaming:** `OnlineSpeakerTracker` nạp sẵn danh sách centroid đã kích hoạt của tổ chức, đối sánh cosine trực tiếp và trả về tên thật ngay khi nhân viên phát biểu.
   - **Batch Worker:** Trước bước `INTELLIGENCE` và `RAG_INDEXING`, worker trích centroid từng cụm giọng (`SPEAKER_01`, `SPEAKER_02`...), đối sánh 1-1 với `voice_profiles` đang `ACTIVE` và tự động gán tên thật vào bảng `speakers` + transcript.
4. **Sửa tay & Học bổ sung trong cuộc họp:** Giữ nguyên ưu tiên cao nhất cho thao tác chỉnh sửa thủ công (`MANUAL`), đồng thời cho phép quản lý lưu một cụm giọng rõ trong cuộc họp thành mẫu giọng mới hoặc bổ sung vào hồ sơ sẵn có.

---

## 2. Hiện trạng trong Mã nguồn (Các điểm đã có sẵn)

| Thành phần | Tệp hiện có | Hiện trạng & Điểm kế thừa |
| --- | --- | --- |
| **WeSpeaker HTTP Server** | `services/worker/src/realtime_embed_server.py` | Đã giữ ấm model `pyannote/wespeaker-voxceleb-resnet34-LM` trên port `8770`, endpoint `POST /v1/speaker-embedding` nhận PCM16 mono 16kHz, kiểm tra `duration >= 0.25s` và `rms >= 0.004`, trả vector 256 chiều chuẩn hóa L2. |
| **Batch Acoustic Audit** | `services/worker/src/pipelines/speaker_diarization/acoustic.py` | Đã có `_inference`, `_unit`, `_cosine`, `_window` và hàm `verify_long_turn_speakers` dùng WeSpeaker để kiểm tra đối chiếu nhãn trong phạm vi 1 cuộc họp. |
| **Realtime Tracker** | `services/api/src/modules/realtime/speaker_tracker.py` | `OnlineSpeakerTracker` đang quản lý `profiles` ẩn danh (`SPEAKER_01`, `SPEAKER_02`...) bằng cosine similarity (`SAME_SPEAKER_SIMILARITY = 0.42`). Chưa có pool danh bạ `voice_profiles` của tổ chức. |
| **Worker Pipeline** | `services/worker/src/pipelines/runner.py` | Hàm `_diarize()` chạy diarizer, `_auto_merge_speakers()`, `_verify_acoustic()`, `normalize_one_based_speakers()` và `_correct_speakers()`. Chưa có bước đối sánh với danh bạ giọng toàn tổ chức. |
| **Database Schema** | `infra/postgres/migrations/0001_initial.sql` | Có bảng `organizations`, `users`, `meeting_assets` (đã có kind `VOICE_SAMPLE`), và bảng `speakers` cấp cuộc họp (`meeting_id`, `provider_label`, `display_name`, `voice_sample_asset_id`). Chưa có bảng cấp tổ chức cho voiceprint lâu dài. |
| **API Router** | `services/api/src/api/router.py` | Định tuyến dưới `/api/v1/...` (`auth`, `meetings`, `system`). Thư mục `services/api/src/modules/speakers/` hiện mới chỉ có `__init__.py`. |
| **Frontend Web** | `apps/web/src/components/layout/app-shell.tsx`, `apps/web/src/components/workspace/TranscriptView.tsx` | Đã có shell điều hướng và giao diện hiển thị transcript, gộp/sửa nhãn speaker theo cuộc họp. Chưa có trang `/voices` để thu âm mẫu và duyệt gán tên. |

---

## 3. Thiết kế Cơ sở dữ liệu (`infra/postgres/migrations/0006_voice_profiles.sql`)

Tạo migration mới tách biệt hoàn toàn vector giọng nói (256 chiều) khỏi vector chunk RAG (1536 chiều):

```sql
-- 0006_voice_profiles.sql: Voice enrollment profiles, samples, and speaker identity linkage

CREATE TABLE voice_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    display_name TEXT,
    department TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
        CHECK (status IN ('PENDING_REVIEW', 'ACTIVE', 'ARCHIVED')),
    embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM',
    embedding_dim INTEGER NOT NULL DEFAULT 256 CHECK (embedding_dim > 0),
    centroid_embedding JSONB NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 1 CHECK (sample_count >= 1),
    total_duration_seconds NUMERIC(10, 3) NOT NULL CHECK (total_duration_seconds > 0),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status <> 'ACTIVE' OR (display_name IS NOT NULL AND length(btrim(display_name)) > 0))
);

CREATE INDEX voice_profiles_org_status_idx
    ON voice_profiles (organization_id, status, updated_at DESC);

CREATE TABLE voice_profile_samples (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    voice_profile_id UUID NOT NULL REFERENCES voice_profiles(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL UNIQUE,
    content_type TEXT NOT NULL DEFAULT 'audio/wav',
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    sha256 TEXT NOT NULL,
    duration_seconds NUMERIC(10, 3) NOT NULL CHECK (duration_seconds > 0),
    rms NUMERIC(8, 6) NOT NULL CHECK (rms >= 0),
    embedding JSONB NOT NULL,
    source_meeting_id UUID REFERENCES meetings(id) ON DELETE SET NULL,
    source_speaker_label TEXT,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX voice_profile_samples_profile_idx
    ON voice_profile_samples (voice_profile_id, created_at DESC);

ALTER TABLE speakers
    ADD COLUMN IF NOT EXISTS voice_profile_id UUID REFERENCES voice_profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'DIARIZER'
        CHECK (identity_source IN ('DIARIZER', 'AUTO_VOICE_MATCH', 'MANUAL')),
    ADD COLUMN IF NOT EXISTS match_confidence NUMERIC(5, 4)
        CHECK (match_confidence IS NULL OR (match_confidence >= 0 AND match_confidence <= 1));

CREATE INDEX IF NOT EXISTS speakers_voice_profile_idx
    ON speakers (voice_profile_id) WHERE voice_profile_id IS NOT NULL;
```

> **Ghi chú về kiểu lưu vector:** Lưu `centroid_embedding` dạng `JSONB` (mảng 256 số float đã chuẩn hóa L2) giúp tương thích cả PostgreSQL lẫn kho `InMemoryStore` dùng trong test và không phụ thuộc index HNSW khi số nhân viên trong 1 tổ chức ở quy mô vài chục đến vài nghìn người (tính cosine bằng NumPy/Python chỉ mất < 1ms). Nếu tổ chức mở rộng trên 10.000 nhân viên có thể thêm cột `vector(256)` dùng `pgvector` sau.

---

## 4. Hợp đồng API & Contracts

### 4.1. Endpoints mới dưới `/api/v1/voice-profiles`

| Method & Path | Mô tả | Đầu vào chính | Đầu ra |
| --- | --- | --- | --- |
| `POST /api/v1/voice-profiles/enroll` | Nhân viên thu âm gửi mẫu mới (hoặc quản lý tạo kèm tên) | `multipart/form-data`: `audio` (WAV/WebM/MP3/M4A), `suggestedName?`, `department?`, `userId?`, `activateImmediately?` | `VoiceProfileResponse` (`201 Created`, mặc định `PENDING_REVIEW`) |
| `GET /api/v1/voice-profiles` | Lấy danh bạ giọng của tổ chức | Query: `status?` (`PENDING_REVIEW` \| `ACTIVE` \| `ARCHIVED`), `search?` | `VoiceProfileListResponse` |
| `GET /api/v1/voice-profiles/{profileId}` | Xem chi tiết hồ sơ và danh sách các mẫu thu âm | Path: `profileId` | `VoiceProfileDetailResponse` |
| `GET /api/v1/voice-profiles/{profileId}/samples/{sampleId}/audio` | Stream file WAV mẫu để quản lý nghe kiểm tra | Path: `profileId`, `sampleId` | `audio/wav` (`200 OK`, hỗ trợ Range header) |
| `PATCH /api/v1/voice-profiles/{profileId}` | Quản lý đặt/sửa tên, gán `userId`, đổi trạng thái `ACTIVE` / `ARCHIVED` | JSON: `{ displayName?, department?, userId?, status? }` | `VoiceProfileResponse` |
| `POST /api/v1/voice-profiles/{profileId}/samples` | Bổ sung mẫu giọng mới (hoặc gộp từ 1 đoạn trong cuộc họp) vào hồ sơ có sẵn và cập nhật centroid | `multipart/form-data` hoặc JSON `{ meetingId, sourceIds }` | `VoiceProfileDetailResponse` |
| `DELETE /api/v1/voice-profiles/{profileId}/samples/{sampleId}` | Xóa một mẫu bị nhiễu và tính lại centroid từ các mẫu còn lại | Path: `profileId`, `sampleId` | `VoiceProfileDetailResponse` |
| `DELETE /api/v1/voice-profiles/{profileId}` | Xóa hồ sơ giọng và xóa tệp audio mẫu trong Object Storage | Path: `profileId` | `204 No Content` |

### 4.2. Mở rộng Response của Transcript & Speakers cuộc họp

Cập nhật schema trong `services/api/src/modules/meetings/schemas.py` và `packages/contracts/src/`:
- Mỗi speaker / utterance trả thêm:
  - `speakerLabel`: nhãn gốc trong cuộc họp (`SPEAKER_01`, `SPEAKER_02`...) — luôn giữ để truy vết.
  - `displayName`: tên thật nhân viên nếu đã nhận diện hoặc quản lý đã gán (`"Nguyễn Văn A"` hoặc `null`).
  - `voiceProfileId`: UUID hồ sơ giọng đã liên kết (nếu có).
  - `identitySource`: `"DIARIZER" | "AUTO_VOICE_MATCH" | "MANUAL"`.
  - `matchConfidence`: điểm cosine tương đồng (`0.0` – `1.0`, ví dụ `0.7250`).
- Thêm endpoint gán nhanh từ cuộc họp:
  - `POST /api/v1/meetings/{meetingId}/speakers/{speakerLabel}/enroll`: Lấy các đoạn thoại sạch nhất của `speakerLabel` trong cuộc họp hiện tại, trích xuất centroid và tạo mới hoặc gộp vào `voiceProfileId` được chọn.

---

## 5. Thuật toán Trích xuất Centroid & Đối sánh 1-1

### 5.1. Trích xuất embedding cho mẫu thu âm (Multi-window Averaging)

1. Giải mã file đầu vào sang **PCM16 mono 16kHz** (bằng `ffmpeg` giống chuẩn `media_ingestion/normalizer.py`).
2. Cắt theo năng lượng (hoặc VAD hiện có ở `pipelines/audio_preprocessing/vad.py`) để loại bỏ đoạn im lặng đầu/cuối.
3. Kiểm tra ngưỡng tối thiểu:
   - Thời lượng tiếng nói có hiệu lực **`>= 3.0s`** (khuyến nghị UI thu 8–15s).
   - Độ lớn `rms >= 0.004`.
4. Chia audio sạch thành các cửa sổ trượt dài **3.5s**, bước nhảy **2.0s** (tối đa 6 cửa sổ). Gửi từng cửa sổ qua WeSpeaker (`:8770/v1/speaker-embedding` ở API, hoặc `_inference` trực tiếp ở Worker).
5. Kiểm tra **độ nhất quán nội bộ**: tính centroid sơ bộ; nếu có $\ge 2$ cửa sổ mà có cửa sổ lệch quá xa centroid ($\cos < 0.38$), từ chối mẫu với mã lỗi rõ ràng (`inconsistent_voice_sample` — tránh lưu nhầm đoạn thu có 2 người nói hoặc tiếng ồn đột ngột).
6. Tính centroid cuối cùng bằng trung bình cộng các vector cửa sổ rồi chuẩn hóa L2 (`_unit`).

### 5.2. Thuật toán Đối sánh Danh bạ trong Cuộc họp

Đặt các hằng số hiệu chỉnh được cấu hình qua biến môi trường (`VOICE_MATCH_THRESHOLD`, `VOICE_MATCH_MARGIN`):
- `VOICE_MATCH_THRESHOLD = 0.48` (cao hơn `SAME_SPEAKER_SIMILARITY = 0.42` để tránh gán nhầm người lạ vào nhân viên đã đăng ký).
- `VOICE_MATCH_MARGIN = 0.08` (hiệu số tối thiểu giữa điểm cao nhất và điểm cao nhì trong danh bạ).

#### Trong Realtime (`OnlineSpeakerTracker`):
- Nhận tham số `enrolled_profiles: list[EnrolledVoiceProfile]` khi khởi tạo phiên live.
- Trong `classify_final()` (và tùy chọn `classify_partial()` khi duration $\ge 2.0\text{s}$):
  1. Nếu có `enrolled_profiles`, tính `scores = [(cosine(unit, ep.centroid), ep) for ep in enrolled_profiles]`, sắp xếp giảm dần.
  2. Nếu `best_score >= VOICE_MATCH_THRESHOLD` **và** (`len(scores) == 1` hoặc `best_score - second_score >= VOICE_MATCH_MARGIN`):
     - Trả về `SpeakerDecision(speaker_label=ep.display_name, voice_profile_id=ep.id, match_confidence=best_score, identity_source="AUTO_VOICE_MATCH")`.
  3. Ngược lại, dùng `_match_or_spawn` phân cụm ẩn danh `SPEAKER_01`, `SPEAKER_02` như cũ.

#### Trong Batch Worker (`PipelineRunner._diarize`):
- Với mỗi nhãn cụm `SPEAKER_XX` (không xét `SPEAKER_UNKNOWN`):
  1. Chọn tối đa 4 utterance có thời lượng $\ge 2.5\text{s}$ (ưu tiên đoạn dài, lấy cửa sổ 4s ở giữa lượt nói).
  2. Trích xuất vector và kiểm tra nhất quán nội bộ giữa các đoạn của cùng cụm đó; tạo centroid $u_k$ cho cụm $k$.
  3. Tính ma trận điểm $S_{k, j} = \langle u_k, c_j \rangle$ với từng hồ sơ `ACTIVE` $j$.
  4. **Gán 1-1 ưu tiên biên độ (Greedy 1-to-1 Matching):**
     - Lọc các cụm có ứng viên tốt nhất thỏa $S_{k, j_1} \ge 0.48$ và biên độ $S_{k, j_1} - S_{k, j_2} \ge 0.08$.
     - Sắp xếp các cặp ứng viên hợp lệ theo $S_{k, j_1}$ giảm dần; gán tuần tự sao cho mỗi hồ sơ nhân viên `voice_profile_id` chỉ gán cho tối đa **1 cụm giọng** trong cùng một cuộc họp (người có độ khớp cao nhất).
  5. Áp dụng nhãn `display_name` vào các utterance (nhưng không ghi đè các dòng đã có `MANUAL` override ở `SPEAKER_CORRECTIONS`).

---

## 6. Danh sách Công việc Triển khai (Tasks 1 → 8)

- [x] **Task 1: Migration CSDL & Persistence Layer**
  - Tạo `infra/postgres/migrations/0006_voice_profiles.sql`.
  - Cập nhật repository ở `services/api/src/infrastructure/database/postgres.py` và `in_memory.py` để hỗ trợ CRUD `voice_profiles`, `voice_profile_samples` và các cột mới của bảng `speakers`.
  - Cập nhật `services/worker/src/infrastructure/meeting_store.py` để worker đọc được danh sách `voice_profiles` đang `ACTIVE` theo `organization_id` và lưu thông tin `voice_profile_id`, `identity_source`, `match_confidence` vào `speakers`.
  - **Kiểm chứng:** Migration chạy sạch trên PostgreSQL local/Docker; unit test repository pass trên cả InMemory và Postgres.

- [x] **Task 2: Shared Contracts (`packages/contracts`)**
  - Tạo `packages/contracts/src/voice.ts` định nghĩa `VoiceProfileStatus`, `VoiceProfile`, `VoiceProfileSample`, `SpeakerIdentitySource` và cập nhật `packages/contracts/src/index.ts`.
  - **Kiểm chứng:** `pnpm --filter @ai-meeting/contracts typecheck` (hoặc `pnpm typecheck`) pass.

- [x] **Task 3: Module Backend Enrollment & Voice Directory (`services/api`)**
  - Xây dựng `services/api/src/modules/voice_profiles/` (models, schemas, audio normalizer + multi-window embedding client gọi `realtime_embed_server`, centroid calculator, service).
  - Xây dựng `services/api/src/api/routes/voice_profiles.py` với đầy đủ 8 endpoint ở mục 4.1 và gắn vào `services/api/src/api/router.py` dưới prefix `/v1/voice-profiles`.
  - Cập nhật `services/api/src/api/routes/meetings.py` bổ sung `POST /v1/meetings/{meeting_id}/speakers/{speaker_label}/enroll` và trả đầy đủ `displayName`, `identitySource`, `matchConfidence` trong API transcript/speakers.
  - **Kiểm chứng:** Viết test suite `services/api/tests/test_voice_profiles.py` test enroll hợp lệ, từ chối audio im lặng/quá ngắn, manager gán tên & kích hoạt, cập nhật centroid khi thêm mẫu, xóa mẫu/xóa hồ sơ.

- [x] **Task 4: Tích hợp Nhận diện Realtime (`services/api/src/modules/realtime/`)**
  - Cập nhật `services/api/src/modules/realtime/speaker_tracker.py` (`OnlineSpeakerTracker`, `SpeakerDecision`) hỗ trợ danh sách `enrolled_profiles` và đối sánh ngưỡng + margin.
  - Cập nhật `services/api/src/modules/realtime/session.py` và `services/api/src/api/routes/recording_stream.py` để tự động nạp danh bạ giọng `ACTIVE` khi mở phiên ghi âm live và đẩy `displayName`, `voiceProfileId`, `matchConfidence` về WebSocket transcript events.
  - **Kiểm chứng:** Viết test trong `services/api/tests/test_realtime_speaker_tracker.py` mô phỏng 2 người đã thu âm mẫu + 1 người lạ nói xen vào cùng phiên live.

- [x] **Task 5: Tích hợp Nhận diện Batch Worker (`services/worker`)**
  - Mở rộng `services/worker/src/pipelines/speaker_diarization/acoustic.py` thêm hàm `identify_enrolled_speakers(...)` (trích centroid cụm + gán 1-1 với danh bạ).
  - Cập nhật `services/worker/src/pipelines/runner.py` gọi `identify_enrolled_speakers` trong `_diarize()` (trước `INTELLIGENCE` và `RAG_INDEXING`), lưu audit chi tiết vào checkpoint `SPEAKER_DIARIZATION`, giữ ưu tiên cao hơn cho `SPEAKER_CORRECTIONS` (`MANUAL`).
  - Đảm bảo `services/worker/src/agents/extractor/llm_agent.py` và RAG chunker ưu tiên dùng `displayName` thay cho `provider_label` khi có tên thật.
  - **Kiểm chứng:** Viết test `services/worker/tests/test_voice_enrollment_matching.py` kiểm tra đối sánh 1-1, không gán trùng 1 nhân viên cho 2 cụm, tôn trọng chỉnh sửa tay của quản lý, và tóm tắt LLM nhận đúng tên nhân viên.

- [x] **Task 6: Giao diện Web Thu âm mẫu & Quản lý Danh bạ (`apps/web`)**
  - Tạo API client `apps/web/src/features/voices/api.ts` và types.
  - Tạo trang `/voices` (`apps/web/src/app/voices/page.tsx`) cùng các component:
    - `VoiceEnrollmentRecorder.tsx`: Đoạn văn bản mẫu gợi ý đọc (8–15s), nút Thu âm / Dừng / Nghe lại / Upload file, hiển thị thanh âm lượng & đồng hồ đếm giây, nút Gửi mẫu giọng.
    - `VoiceDirectoryPanel.tsx`: 2 tab **Chờ duyệt & Gán tên** (`PENDING_REVIEW`) và **Danh bạ đã kích hoạt** (`ACTIVE`), có trình phát audio mẫu tại chỗ, ô sửa tên/phòng ban/tài khoản, nút kích hoạt, bổ sung mẫu và xóa.
  - Thêm liên kết điều hướng **Danh bạ giọng nói** vào `apps/web/src/components/layout/app-shell.tsx`.
  - **Kiểm chứng:** `pnpm typecheck` và `pnpm lint:web` pass không lỗi.

- [x] **Task 7: Nâng cấp Giao diện Chi tiết Cuộc họp (`apps/web`)**
  - Cập nhật `apps/web/src/components/workspace/TranscriptView.tsx` và `apps/web/src/lib/live-transcript.ts`:
    - Hiển thị tên nhân viên đã nhận diện kèm badge phân biệt **Tự nhận diện (độ khớp %)** vs **Đã xác nhận**.
    - Trong popover sửa speaker của từng nhãn ẩn danh (`SPEAKER_01`), bổ sung nút **"Lưu giọng này thành mẫu nhân viên"** / **"Bổ sung vào hồ sơ có sẵn"**.
  - **Kiểm chứng:** Kiểm tra hiển thị đúng ở cả phiên ghi âm Realtime và kết quả Batch sau xử lý.

- [ ] **Task 8: Kiểm thử E2E & Hiệu chỉnh Ngưỡng Thực tế**
  - Thêm biến cấu hình vào `.env.example` và `core/config.py`: `VOICE_MATCH_THRESHOLD=0.48`, `VOICE_MATCH_MARGIN=0.08`, `VOICE_ENROLL_MIN_SECONDS=3.0`.
  - Chạy toàn bộ test suite (`pytest` cho `services/api`, `services/worker`, `packages/ai-runtime`; `ruff check`; `pnpm typecheck`; `pnpm lint:web`).
  - Thử nghiệm thực tế bằng cách tự thu âm 2–3 giọng nhân viên khác nhau, để quản lý gán tên, rồi thu một cuộc họp mẫu có 2–3 người nói để đo tỷ lệ nhận diện đúng và tinh chỉnh lại ngưỡng `VOICE_MATCH_THRESHOLD` nếu cần.

---

## 7. Tiêu chí Nghiệm thu (Done When) & Rủi ro cần kiểm soát

### Tiêu chí hoàn thành
- [ ] Nhân viên thu âm giọng mẫu (8–15s) trên trang `/voices` tạo thành công hồ sơ `PENDING_REVIEW` kèm file WAV nghe lại được.
- [ ] Quản lý nghe thử, điền tên nhân viên và kích hoạt hồ sơ `ACTIVE` mà không cần khởi động lại service.
- [ ] Cuộc họp mới (cả **Realtime Streaming** lẫn **Upload Batch**) tự động hiển thị đúng tên nhân viên trên transcript và trong bản tóm tắt / Action Items của AI.
- [ ] Người lạ chưa từng thu âm mẫu vẫn giữ nhãn `SPEAKER_XX`, không bị ép gán nhầm vào tên một nhân viên đã đăng ký.
- [ ] Xóa hồ sơ giọng xóa sạch vector và file mẫu, ngừng nhận diện người đó ở các cuộc họp sau.

### Rủi ro & Biện pháp kiểm soát
- **Khác biệt thiết bị thu âm (mic laptop vs mic điện thoại / phòng họp):** Khuyến khích thu mẫu 10–15s ở điều kiện gần với lúc họp nhất và hỗ trợ tính năng **gộp nhiều mẫu giọng** vào cùng 1 `voice_profile` để làm mượt centroid.
- **Nhận diện nhầm người lạ (False Positive):** Đặt ngưỡng bảo thủ (`threshold >= 0.48`, `margin >= 0.08`) và ràng buộc gán 1-1 trong mỗi cuộc họp; thà để `SPEAKER_XX` để quản lý gán tay còn hơn gán nhầm tên đồng nghiệp khác.
- **Độ sẵn sàng của WeSpeaker embedder (`:8770`):** Cần đảm bảo container/tiến trình `realtime_embed_server.py` đang chạy khi thu âm mẫu và họp live; nếu server chưa warmup xong, API trả mã lỗi `503` rõ ràng để giao diện thông báo thử lại sau vài giây.
