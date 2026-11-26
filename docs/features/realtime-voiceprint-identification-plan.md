# Kế hoạch Cải thiện: Nhận diện Giọng nói Realtime & Tách đúng Nhiều Người nói trong Doanh nghiệp

> **Trạng thái:** Kế hoạch chi tiết (chờ chốt trước khi triển khai)  
> **Nhánh hiện tại:** `feat/enterprise-department-voice-enrollment`  
> **Liên quan:** [Đặc tả Doanh nghiệp, Phòng ban & Voice Enrollment](enterprise-department-voice-enrollment-spec.md), [Gán tên & nhận diện người nói](speaker-identification.md), [Kế hoạch ghi âm trực tiếp & ASR streaming](live-recording-streaming-plan.md)

---

## 1. Xác nhận Kịch bản & Nguyên tắc Phạm vi Doanh nghiệp

### Kịch bản mục tiêu
- Doanh nghiệp **A** có tài khoản **Admin** (`admin@gmail.com`, có thể **không** đăng ký mẫu giọng nói) và 2 nhân viên **đã lưu mẫu giọng nói** (`văn tài`, `gia linh`, trạng thái `ACTIVE`).
- Tài khoản **Admin** tạo và mở cuộc họp cho 2 nhân viên nói chuyện với nhau (trực tiếp hoặc ghi âm tải lên).
- **Kỳ vọng:**
  1. Hệ thống nhận diện và hiển thị tên thật (`văn tài`, `gia linh`) **ngay trong lúc đang ghi âm (realtime)** và giữ chính xác sau khi kết thúc cuộc họp (hậu kỳ).
  2. Tập ứng viên giọng nói **chỉ truy vấn trong đúng `organization_id` của cuộc họp** (`WHERE vp.organization_id = :org_id AND m.status = 'ACTIVE' AND u.deleted_at IS NULL`), **không phụ thuộc `created_by`** (nên Admin mở họp vẫn nhận diện được toàn bộ nhân viên đã lưu giọng trong doanh nghiệp) và **tuyệt đối không truy vấn sang doanh nghiệp khác**.
  3. Khách ngoài doanh nghiệp hoặc nhân viên chưa lưu giọng giữ nhãn tạm `SPEAKER_XX` / Chưa xác định, không gán nhầm tên đồng nghiệp.

### Bằng chứng thực nghiệm từ đợt test ngày 26/11/2026
Kiểm tra trực tiếp PostgreSQL trên doanh nghiệp **Công ty cổ phần ABC**:
- Hai voiceprint đã lưu (`văn tài` `15.24s`, `gia linh` `19.92s`) có độ tương đồng cosine giữa nhau chỉ **`0.2953`** → model WeSpeaker (`pyannote/wespeaker-voxceleb-resnet34-LM`) phân tách 2 giọng rất tốt.
- Ở `planing6` và `planning5`, worker đã nhận diện đúng `SPEAKER_01 → văn tài` (`score = 0.6357, margin = 0.4178` và `score = 0.6195, margin = 0.3546`).
- Tuy nhiên cả `planing6`, `planning5`, `planing4` chỉ sinh ra **1 đoạn duy nhất `s1` dài 19–23 giây mang nhãn `SPEAKER_01`** (gộp cả 2 người nói vào cùng 1 nhãn); còn `planing1` tách được `SPEAKER_01` (`0–13.4s`) và `SPEAKER_02` (`13.4–17.6s`) nhưng cả 2 đều bị `unmatchedLabels`.

---

## 2. Phân tích 4 Nguyên nhân Gốc rễ

| Mã | Vấn đề quan sát được | Nguyên nhân gốc rễ trong code hiện tại |
| --- | --- | --- |
| **R1** | Nhận diện tên nhân viên **không chạy realtime** (chỉ hiện `SPEAKER_01` lúc ghi âm, dừng họp xong mới có tên). | `OnlineSpeakerTracker` ([speaker_tracker.py](../../services/api/src/modules/realtime/speaker_tracker.py)) chỉ phân cụm ẩn danh trong RAM, chưa nạp `user_voice_profiles` của doanh nghiệp. Sự kiện WebSocket `transcript.speaker.updated` ([session.py](../../services/api/src/modules/realtime/session.py#L187-L222)) và [live-transcript.ts](../../apps/web/src/lib/live-transcript.ts#L34-L68) chưa truyền `speakerDisplayName` / `speakerUserId` / `identitySource` / `matchScore`. |
| **R2** | 2 người nói nối tiếp nhau bị **gom thành đúng 1 đoạn `s1` (`19–23s`, `SPEAKER_01`)**, mất hoàn toàn `SPEAKER_02`. | (a) Gemini Live phát 1 segment text dài liên tục khi 2 người không dừng ngắt quãng đủ lâu; `OnlineSpeakerTracker` chỉ gán **1 nhãn** cho cả segment đó.<br>(b) Khi dừng ghi âm, `_has_usable_live_speakers()` trong [runner.py](../../services/worker/src/pipelines/runner.py#L714-L748) thấy `1/1 = 100% >= 75%` nên **bỏ qua hoàn toàn bước Diarization hậu kỳ**, giữ nguyên 1 nhãn duy nhất từ live. |
| **R3** | Đoạn dài chứa 2 người nói hoặc câu ngắn bị trượt nhận diện (`unmatchedLabels`). | `_speaker_centroid()` trong [identification.py](../../services/worker/src/pipelines/speaker_diarization/identification.py#L43-L68) chỉ cắt **1 cửa sổ 4s ở đúng chính giữa đoạn (`fraction = 0.5`)** — dễ rơi ngay vào vùng chuyển giọng / trộn 2 giọng. Đồng thời bỏ qua mọi đoạn `< 3.0s`. |
| **R4** | Ngưỡng đối chiếu cố định (`0.58`) hơi chặt với mic phòng họp thực tế và thiếu log điểm số để hiệu chỉnh. | `DEFAULT_MATCH_THRESHOLD = 0.58` trong [identification.py](../../services/worker/src/pipelines/speaker_diarization/identification.py#L22) không cấu hình được qua env; audit JSON `speakerIdentification` chưa ghi điểm cosine top-2 cho các nhãn bị `unmatchedLabels`. |

---

## 3. Kiến trúc Đích (2 Tầng: Realtime + Hậu kỳ Chuẩn hóa)

```text
[1. Mở phiên ghi âm (Admin hoặc bất kỳ thành viên ACTIVE nào)]
      │
      ▼
  Nạp voiceprints ACTIVE của đúng meeting.organization_id
  (PostgreSQL user_voice_profiles -> giữ trong RAM của RecordingSession)
      │
      ├──► [TẦNG REALTIME — services/api]
      │      • Nhận PCM16 16kHz vào vòng đệm pcm_ring
      │      • Gọi speaker-embed theo cửa sổ trượt (2.5–4s)
      │      • Đối chiếu cosine trực tiếp với voiceprints của doanh nghiệp:
      │          - Khớp chắc chắn -> gắn speakerDisplayName, speakerUserId, AUTO_VOICEPRINT, matchScore
      │          - Phát hiện đổi giọng bên trong đoạn dài -> tự tách lượt / đánh dấu cần hậu kiểm
      │      • Đẩy qua WebSocket (transcript.speaker.updated / partial / final)
      │      • UI TranscriptView hiển thị tên thật ngay khi đang nói
      │
      └──► [TẦNG HẬU KỲ — services/worker sau khi Dừng ghi âm]
             • Kiểm tra chất lượng nhãn live:
                 - Nếu live chỉ có <= 1 speaker HOẶC có đoạn đơn lẻ dài > 10s
                   => KHÔNG bỏ qua diarization; chạy tách người nói hậu kỳ trên audio đầy đủ
                 - Nếu diarizer chỉ trả 1 nhãn nhưng đoạn dài > 8s có 2 cụm giọng WeSpeaker rõ rệt
                   => chạy bộ tách theo cửa sổ trượt WeSpeaker để phân tách đúng lượt đổi người
             • Đối chiếu đa cửa sổ (0.25, 0.5, 0.75) với voiceprints của meeting.organization_id
             • Ghi kết quả cuối + audit điểm cosine vào speakers & pipeline_stage_runs
```

---

## 4. Kế hoạch Triển khai Chi tiết (5 Tasks)

### Task 1: Repository nạp Voiceprint theo `organization_id` cho API Realtime
- **File cần sửa:**
  - `services/api/src/infrastructure/database/postgres.py` (`PostgresIdentityRepository`)
  - `services/api/src/infrastructure/database/in_memory.py` (`InMemoryIdentityRepository`)
  - `services/api/src/modules/identity/service.py` (`IdentityApplicationService`)
- **Chi tiết triển khai:**
  - Thêm phương thức `list_organization_voice_profiles(organization_id: str, embedding_model: str)` trả về danh sách `{userId, displayName, departmentId, embedding}` với bộ lọc bắt buộc:
    - `vp.organization_id = :org_id`
    - `vp.embedding_model = :model`
    - `m.status = 'ACTIVE'` và `u.deleted_at IS NULL`
  - **Không** lọc theo `created_by`, đảm bảo Admin không có mẫu giọng mở họp vẫn nạp đủ hồ sơ giọng của tất cả nhân viên đang hoạt động trong doanh nghiệp đó, và **không bao giờ** đọc sang doanh nghiệp khác.
- **Tiêu chí kiểm chứng:**
  - Unit test chứng minh: org A (Admin không có voiceprint + 2 nhân viên có voiceprint) trả đúng 2 nhân viên của org A; không trả nhân viên `PENDING`, `REMOVED`, hoặc nhân viên của org B.

---

### Task 2: Nhận diện Giọng nói Realtime & Phát hiện Đổi Người nói trong `RecordingSession`
- **File cần sửa:**
  - `services/api/src/modules/realtime/speaker_tracker.py`
  - `services/api/src/modules/realtime/session.py`
  - `services/api/src/api/routes/recording_stream.py`
- **Chi tiết triển khai:**
  1. **Mở rộng `OnlineSpeakerTracker`**:
     - Nhận tham số `enrolled_profiles: list[EnrolledVoiceProfile]` (đã chuẩn hóa L2) khi khởi tạo phiên.
     - Mở rộng `SpeakerDecision` thêm các trường: `display_name: str | None`, `user_id: str | None`, `identity_source: str | None`, `match_score: float | None`.
     - Khi nhận vector từ `speaker-embed`:
       - Nếu khớp một `enrolled_profile` với `top1 >= threshold` và `top1 - top2 >= margin`: gán trực tiếp danh tính nhân viên đó và giữ ổn định ánh xạ `user_id <-> SPEAKER_XX` trong suốt phiên (nhân viên A luôn giữ cùng 1 `SPEAKER_XX`, nhân viên B tự động nhận nhãn `SPEAKER_YY` riêng biệt ngay cả khi nói nối tiếp sát nhau!).
       - Nếu không khớp nhân viên nào (khách ngoài): rơi về phân cụm ẩn danh `SPEAKER_XX` hiện tại (`identity_source = "UNASSIGNED"`).
  2. **Phát hiện đổi người nói giữa đoạn dài (intra-segment speaker change)**:
     - Hiện tại `classify_partial` chỉ chạy 1 lần cho mỗi bucket của `sourceId` và không đổi nhãn nếu đoạn đã có nhãn tạm.
     - Nâng cấp: trong lúc một `partial` đang kéo dài, mỗi `2.5s` (từ `4.0s` trở đi) lấy cửa sổ **2.5–3.0s gần nhất** gửi `speaker-embed`.
     - Nếu cửa sổ mới khớp mạnh sang một **nhân viên khác** (hoặc cosine với speaker hiện tại `< 0.30` trong 2 cửa sổ liên tiếp):
       - Đánh dấu cờ `speakerChangeDetected = true` trên phiên (để worker hậu kỳ bắt buộc tách lại đoạn dài này), đồng thời phát cập nhật nhãn/tách lượt hiển thị ngay trên preview realtime khi có ranh giới từ mới!
  3. **Nạp voiceprint khi mở phiên (`recording_stream.py` & `session.py`)**:
     - Khi `recording_stream` gọi `recording_sessions.acquire(...)`, lấy `record.organization_id` từ `meeting_service.get(meeting_id)` rồi nạp `enrolled_profiles` qua `identity_service.list_organization_voice_profiles(record.organization_id)` (bọc `try/except` để nếu lỗi DB/không có profile thì ghi âm vẫn hoạt động bình thường).
     - `_apply_speaker_decision` đính kèm `speakerDisplayName`, `speakerUserId`, `identitySource`, `matchScore` vào `row` trước khi emit `transcript.speaker.updated` và `persist()`.
- **Tiêu chí kiểm chứng:**
  - Unit test trong `services/api/tests/test_live_speaker_tracker.py` & `test_recording_stream.py`:
    - Admin mở phiên, 2 nhân viên nói lần lượt → `transcript.speaker.updated` trả đúng `speakerDisplayName` cho cả 2 người ngay trong lúc streaming.
    - Khách ngoài nói → giữ `SPEAKER_XX`, `speakerDisplayName = None`.
    - Nhân viên ở org khác không bao giờ bị gán nhầm.

---

### Task 3: Chống gộp 2 người vào 1 đoạn ở Worker (`PipelineRunner`)
- **File cần sửa:**
  - `services/worker/src/pipelines/runner.py`
  - `services/worker/src/pipelines/speaker_diarization/identification.py`
- **Chi tiết triển khai:**
  1. **Sửa điều kiện tái sử dụng nhãn live `_has_usable_live_speakers` trong `runner.py`**:
     - Hiện tại: chỉ cần `>= 75%` segment có nhãn khác `SPEAKER_UNKNOWN` là bỏ qua diarization hậu kỳ (dẫn tới `planing6` / `planning5` chỉ có 1 đoạn `s1` dài 20s cũng bỏ qua diarization!).
     - Sửa thành: chỉ tái sử dụng thẳng nhãn live khi **TẤT CẢ** điều kiện sau thỏa mãn:
       - Có ít nhất **2 speaker khác nhau** được phát hiện ở live (`distinct_speakers >= 2`), **VÀ**
       - Không có đoạn đơn lẻ nào dài hơn `12.0s` bị nghi trộn giọng (hoặc phiên không bật cờ `speakerChangeDetected`).
     - Nếu không đạt (ví dụ live chỉ có 1 đoạn dài `19–23s` như `planing6`/`planning5`): **bắt buộc chạy bước Diarization hậu kỳ** trên audio chuẩn hóa!
  2. **Bổ sung bộ tách theo cửa sổ trượt WeSpeaker (Voiceprint/Acoustic Window Splitting) khi diarizer chỉ trả 1 nhãn trên đoạn dài**:
     - Trong trường hợp cả Gemini batch hoặc local diarizer (`energy`) vẫn trả về 1 nhãn duy nhất trên 1 đoạn dài (`> 6s`), nhưng doanh nghiệp có `>= 2` voiceprints đã đăng ký (hoặc âm thanh có đổi giọng rõ):
       - Quét cửa sổ trượt `2.5s` bước nhảy `1.5s` dọc theo audio bằng `speaker-embed`.
       - Đối chiếu từng cửa sổ với voiceprints của doanh nghiệp → nếu phát hiện chuỗi cửa sổ chuyển rõ ràng từ nhân viên A sang nhân viên B (ít nhất 2 cửa sổ liên tiếp hoặc chuyển đổi rõ ràng kèm word timestamps / tỉ lệ thời gian), tạo các `SpeakerTurn` tương ứng rồi gọi `split_transcript_at_speaker_turns` để tách thành 2 lượt riêng biệt cho A và B!
- **Tiêu chí kiểm chứng:**
  - Unit test mô phỏng đúng trường hợp `planing6` (1 đoạn `s1` dài 20s, 0–10s giọng A, 10–20s giọng B): worker **không** bỏ qua diarization, tách ra thành 2 lượt riêng và gán đúng `văn tài` + `gia linh`.

---

### Task 4: Nâng cấp Thuật toán Trích mẫu Đa cửa sổ & Audit điểm số trong `identification.py`
- **File cần sửa:**
  - `services/worker/src/pipelines/speaker_diarization/identification.py`
  - `services/worker/src/core/config.py`
  - `docker-compose.yml` & `.env.example` (nếu thêm biến env tùy chọn)
- **Chi tiết triển khai:**
  1. **Trích đa cửa sổ thay vì 1 điểm giữa `0.5`**:
     - Với đoạn có thời lượng `>= 8.0s`, lấy 3 cửa sổ ở `0.2`, `0.5`, `0.8` (mỗi cửa sổ tối đa 4s); với đoạn `2.0s–8.0s`, lấy 1 cửa sổ ở giữa (`0.5`).
     - Giảm `MIN_SEGMENT_SECONDS` từ `3.0s` xuống `2.0s` để không bỏ lỡ lượt trả lời ngắn của người thứ 2.
     - Khi tổng hợp vector của 1 nhãn `SPEAKER_XX`: loại bỏ cửa sổ nhiễu/outlier (nếu có 3 cửa sổ mà 2 cửa sổ nhất quán cao `>= 0.45`, lấy centroid của cụm nhất quán thay vì hủy toàn bộ nhãn).
  2. **Hiệu chỉnh ngưỡng có thể cấu hình**:
     - `VOICEPRINT_MATCH_THRESHOLD` (mặc định **`0.50`**, thay vì cứng `0.58` dễ bỏ sót ở phòng họp thật).
     - `VOICEPRINT_MATCH_MARGIN` (mặc định **`0.08`** khi có `>= 2` nhân viên).
  3. **Ghi audit chi tiết để dễ chẩn đoán**:
     - Trong `speakerIdentification` lưu ở `pipeline_stage_runs`, bổ sung `diagnostics` cho từng `SPEAKER_XX` (top-2 `displayName` + `score`, lý do unmatched như `below_threshold`, `low_margin`, `segment_too_short`) — không ghi raw vector.
- **Tiêu chí kiểm chứng:**
  - Unit test trong `services/worker/tests/test_voiceprint_identification.py`:
    - Đoạn dài 12s bị nhiễu ở giữa (`0.5`) nhưng sạch ở đầu/cuối (`0.2`, `0.8`) vẫn nhận diện đúng.
    - Đoạn 2.5s của người thứ 2 vẫn nhận diện đúng.
    - `diagnostics` ghi rõ lý do và điểm top-2 cho các nhãn unmatched.

---

### Task 5: Cập nhật Frontend hiển thị Tên thật Realtime (`apps/web/`)
- **File cần sửa:**
  - `apps/web/src/lib/api-client.ts` (`ApiTranscriptPreview["segments"]`)
  - `apps/web/src/lib/live-transcript.ts` (`applyLiveTranscriptEvent`)
  - `apps/web/src/components/workspace/MeetingWorkspace.tsx` (map `speakerDisplayName`, `speakerUserId`, `identitySource`, `matchScore` từ `recordingPreview` sang `TranscriptUtterance`)
  - `apps/web/src/components/workspace/TranscriptView.tsx` (đảm bảo hiển thị tên thật + badge `Tự nhận diện` cả khi `isLive = true`, và cho phép lọc chip theo tên hiển thị)
- **Chi tiết triển khai:**
  - `applyLiveTranscriptEvent` khi nhận `transcript.speaker.updated` cập nhật đủ cả `speakerLabel`, `speakerDisplayName`, `speakerUserId`, `identitySource`, `matchScore`.
  - Khi đang ghi âm trực tiếp, dòng thoại hiện ngay: **`văn tài (SPEAKER_01) [Tự nhận diện · 64%]`** và khi người thứ 2 cất tiếng hiện **`gia linh (SPEAKER_02) [Tự nhận diện · 61%]`**.
- **Tiêu chí kiểm chứng:**
  - `pnpm typecheck`, `pnpm lint:web`, `pnpm build:web` pass 0 lỗi, 0 cảnh báo.

---

## 5. Ma trận Nghiệm thu Cuối (Acceptance Criteria)

| # | Kịch bản kiểm thử | Kết quả mong đợi |
| --- | --- | --- |
| 1 | **Admin (chưa lưu giọng)** mở cuộc họp trực tiếp; `văn tài` nói 8–10s rồi `gia linh` nói 8–10s (cùng doanh nghiệp). | Trong lúc đang ghi âm, UI hiển thị tên `văn tài` rồi `gia linh` (realtime). Sau khi bấm Dừng và pipeline hoàn tất, transcript tách đúng 2 lượt và gán đủ cả 2 tên `văn tài` & `gia linh`. |
| 2 | **Upload file ghi âm** cuộc hội thoại 2 nhân viên (`văn tài` + `gia linh`) do Admin tạo. | Worker tách đủ 2 speaker, gán đúng cả 2 tên, điểm cosine và audit lưu đầy đủ trong `speakers` và `pipeline_stage_runs`. |
| 3 | **Cô lập giữa 2 doanh nghiệp**: Doanh nghiệp B có nhân viên đã lưu giọng nói. | Cuộc họp tạo trong Doanh nghiệp A **chỉ** nạp voiceprint của Doanh nghiệp A; không bao giờ nhận nhầm nhân viên Doanh nghiệp B. |
| 4 | **Khách ngoài** (chưa đăng ký giọng) nói cùng `văn tài`. | `văn tài` được gán đúng tên; khách ngoài giữ nhãn `SPEAKER_02` (Chưa xác định), không bị gán nhầm thành `gia linh`. |
| 5 | **Hiệu năng & An toàn lỗi**: Tắt container `speaker-embed` tạm thời. | Ghi âm realtime và pipeline xử lý cuộc họp vẫn chạy bình thường, chỉ bỏ qua bước tự gán tên (graceful fallback), không crash phiên họp. |
