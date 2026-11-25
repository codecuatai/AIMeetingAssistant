# Tính năng: Thu âm giọng mẫu, Quản lý gán tên và Tự động nhận diện người nói trong cuộc họp

> **Lịch sử tài liệu:** Phiên bản cũ (ngày 29/10/2026) chỉ đề xuất ý tưởng gán nhãn *sau* cuộc họp khi hệ thống chưa tích hợp model trích xuất vector giọng nói. Từ nhánh `feat/speaker-voice-enrollment`, dự án mở rộng sang quy trình đầy đủ **Thu âm mẫu trước (Pre-meeting Voice Enrollment) → Quản lý duyệt & gán tên (Manager Review) → Tự động nhận diện trong cả cuộc họp Realtime và Batch**.

---

## 1. Tính năng này giải quyết bài toán gì?

Hiện tại, pipeline diarization của hệ thống chỉ có thể tách giọng nói thành các nhãn tạm theo từng cuộc họp như `SPEAKER_01`, `SPEAKER_02`. Nhãn này **chỉ có nghĩa cục bộ trong 1 cuộc họp** — `SPEAKER_01` hôm nay có thể là anh An, nhưng sang ngày mai `SPEAKER_01` có thể là chị Bình.

Tính năng **Voice Enrollment & Automatic Speaker Identification** giải quyết triệt để vấn đề này theo vòng đời 4 bước:

1. **Nhân viên tự thu âm mẫu giọng nói (Voice Enrollment):** Trước khi tham gia các cuộc họp, nhân viên vào ứng dụng để thu âm một đoạn thoại ngắn (hoặc tải tệp âm thanh có sẵn). Hệ thống trích xuất đặc trưng giọng nói (*voiceprint / speaker embedding*) từ âm thanh đó và lưu thành hồ sơ chờ duyệt (`PENDING_REVIEW`).
2. **Quản lý nghe kiểm tra & gán tên (Manager Labeling):** Quản lý mở danh sách mẫu giọng chờ duyệt, bấm nghe lại âm thanh mẫu, gán tên thật của nhân viên (`display_name`), phòng ban hoặc tài khoản `user_id`, rồi kích hoạt hồ sơ (`ACTIVE`).
3. **Tự động gán tên trong cuộc họp (Realtime & Batch Identification):**
   - **Khi họp trực tiếp (Realtime Streaming):** Ngay khi nhân viên cất tiếng nói trong lúc ghi âm live, hệ thống đối sánh vector giọng với danh bạ giọng đã kích hoạt và **hiển thị ngay tên thật của nhân viên** lên dòng transcript trực tiếp.
   - **Khi xử lý tệp ghi âm (Batch Pipeline):** Sau khi tách lượt nói (`SPEAKER_01`, `SPEAKER_02`...), worker đối sánh từng cụm giọng với danh bạ `voice_profiles` đang `ACTIVE` và tự động thay thế nhãn ẩn danh bằng tên thật trước khi đưa qua bước tóm tắt AI (`INTELLIGENCE`) và lập chỉ mục hỏi đáp (`RAG_INDEXING`).
4. **Hiệu chỉnh & Học bổ sung (In-meeting Correction):** Nếu có người mới chưa từng thu âm mẫu hoặc có đoạn nói ngắn bị nhận diện nhầm, quản lý có thể sửa tên ngay trong transcript cuộc họp hoặc lưu đoạn nói sạch đó làm mẫu giọng bổ sung cho các cuộc họp sau.

---

## 2. Sơ đồ luồng nghiệp vụ tổng thể

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ GIAI ĐOẠN 1: THU ÂM MẪU & ĐỊNH DANH (TRƯỚC CUỘC HỌP)                       │
│                                                                             │
│  [Nhân viên thu âm 8–15s / Upload WAV]                                      │
│        │                                                                    │
│        ▼                                                                    │
│  Chuẩn hóa PCM16 Mono 16kHz + Lọc khoảng lặng (rms >= 0.004)                │
│        │                                                                    │
│        ▼                                                                    │
│  Trích xuất vector 256 chiều qua WeSpeaker (:8770/v1/speaker-embedding)     │
│        │                                                                    │
│        ▼                                                                    │
│  Lưu S3 (VOICE_SAMPLE) + DB voice_profiles (status = PENDING_REVIEW)        │
│        │                                                                    │
│        ▼                                                                    │
│  [Quản lý nghe thử] ──► Điền display_name / user_id ──► Kích hoạt (ACTIVE) │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ GIAI ĐOẠN 2: TỰ ĐỘNG NHẬN DIỆN TRONG CUỘC HỌP (REALTIME & BATCH)            │
│                                                                             │
│  A. Luồng Realtime (OnlineSpeakerTracker)                                   │
│     • Nạp sẵn centroid của các voice_profiles ACTIVE thuộc tổ chức          │
│     • Segment mới ──► WeSpeaker 256-dim ──► Cosine vs Danh bạ               │
│     • Khớp (sim >= 0.48, margin >= 0.08) ──► Gán tên thật ngay trên Live UI │
│     • Không khớp ──► Fallback về SPEAKER_01, SPEAKER_02...                  │
│                                                                             │
│  B. Luồng Batch (Worker PipelineRunner._diarize)                            │
│     • Diarizer tách cụm giọng cục bộ (SPEAKER_01, SPEAKER_02...)            │
│     • Chọn 2–4 đoạn sạch (>= 2.5s) mỗi cụm ──► Tính centroid cụm           │
│     • Đối sánh 1-1 (Greedy Margin / Hungarian) với danh bạ ACTIVE           │
│     • Gán display_name + voice_profile_id + match_confidence vào DB         │
│     • Chuyển sang INTELLIGENCE (AI tóm tắt/Action Items gọi đúng tên thật) │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Phân tích chi tiết từng bước kỹ thuật

### 3.1. Công nghệ trích xuất đặc trưng giọng nói (Đã có sẵn trong repo)

Hệ thống sử dụng chung **một không gian vector** duy nhất ở cả lúc thu mẫu, lúc họp realtime và lúc xử lý batch:
- **Model:** `pyannote/wespeaker-voxceleb-resnet34-LM` (vector embedding **256 chiều**, chuẩn hóa đơn vị L2).
- **Định dạng âm thanh chuẩn:** WAV **PCM16 mono 16kHz**.
- **Dịch vụ chạy sẵn:**
  - Realtime embedding service tại `services/worker/src/realtime_embed_server.py` (`_WarmEmbedder`, giữ ấm model trên RAM, lắng nghe cổng `8770`, endpoint `POST /v1/speaker-embedding`).
  - Batch acoustic verification tại `services/worker/src/pipelines/speaker_diarization/acoustic.py` (`_inference`, `_unit`, `_cosine`).

> **Quan trọng:** Không dùng vector của văn bản RAG (`pgvector` 1536 chiều trong `transcript_chunks`) cho nhận diện giọng nói. Hai loại vector này hoàn toàn tách biệt về bản chất và số chiều.

### 3.2. Bước 1 — Thu âm giọng mẫu & Kiểm tra chất lượng đầu vào

Khi nhân viên bấm **Thu âm mẫu giọng** trên giao diện Web (gợi ý đọc một đoạn văn bản mẫu 8–15 giây) hoặc tải lên file âm thanh (`.wav`, `.mp3`, `.m4a`, `.webm`):

1. **Chuẩn hóa âm thanh:** Backend API (`services/api`) chuyển đổi file tải lên về chuẩn **PCM16 mono 16kHz** (bằng `ffmpeg` / pipeline chuẩn hóa).
2. **Kiểm tra cổng chất lượng (Quality Gates):**
   - Loại bỏ khoảng lặng / tiếng nền nhỏ.
   - Yêu cầu tổng thời lượng có tiếng nói thực **$\ge 3.0$ giây** và độ lớn tín hiệu **`rms >= 0.004`** (khớp ngưỡng của `_WarmEmbedder.embed_pcm16` trong `realtime_embed_server.py`).
   - Chia đoạn thoại sạch thành các cửa sổ trượt **3.0 – 4.0 giây** (tối thiểu 2 cửa sổ nếu audio $\ge 6\text{s}$), gọi WeSpeaker lấy từng vector 256 chiều.
   - Kiểm tra độ nhất quán nội bộ: nếu có từ 2 cửa sổ trở lên, cosine giữa các cửa sổ với trung bình không được quá phân tán (tránh file chứa 2 người nói lẫn nhau hoặc nhiễu nặng).
3. **Tính Vector Trung tâm (Centroid) & Lưu trữ:**
   - Tổng hợp các vector cửa sổ thành **centroid chuẩn hóa L2**.
   - Lưu file audio mẫu gốc (định dạng WAV chuẩn) vào Object Storage (`VOICE_SAMPLE`) để quản lý nghe lại.
   - Lưu hồ sơ vào PostgreSQL với `status = 'PENDING_REVIEW'` (hoặc `ACTIVE` nếu người tạo là Quản lý/Admin đã nhập sẵn tên).

### 3.3. Bước 2 — Quản lý duyệt, gán tên & Bổ sung mẫu giọng

Trong giao diện **Danh bạ giọng nói (`/voices`)**:

- **Hàng chờ duyệt (`PENDING_REVIEW`):** Quản lý nhìn thấy các bản thu âm mới kèm thời lượng, ngày gửi, nút **▶ Nghe lại giọng mẫu**, ô nhập **Tên hiển thị (`display_name`)**, phòng ban/chức danh và liên kết tùy chọn tới tài khoản `users`. Khi bấm **Lưu & Kích hoạt**, hồ sơ chuyển sang `ACTIVE`.
- **Gộp mẫu / Thu thêm mẫu (`ACTIVE`):** Nếu một nhân viên có nhiều điều kiện mic khác nhau (ví dụ: một mẫu thu bằng mic laptop, một mẫu thu bằng tai nghe), quản lý có thể gắn thêm mẫu mới vào hồ sơ sẵn có. Centroid được cập nhật theo công thức trung bình có trọng số theo thời lượng giọng nói:
  $$\vec{c}_{\text{new}} = \text{normalize}\left(\frac{w_{\text{old}} \cdot \vec{c}_{\text{old}} + d_{\text{new}} \cdot \vec{v}_{\text{new}}}{w_{\text{old}} + d_{\text{new}}}\right)$$
- **Lưu trữ & Xóa an toàn:** Xóa hoặc lưu trữ (`ARCHIVED`) một `voice_profile` sẽ ngay lập tức loại bỏ hồ sơ đó khỏi các lần nhận diện cuộc họp tiếp theo, đồng thời giữ nguyên lịch sử tên hiển thị đã chốt ở các cuộc họp cũ trong quá khứ (hoặc cho phép ẩn danh nếu cần).

### 3.4. Bước 3 — Đối sánh tự động trong Cuộc họp

#### A. Chế độ Realtime Streaming (`OnlineSpeakerTracker`)

Hiện tại `services/api/src/modules/realtime/speaker_tracker.py` duy trì `profiles: list[_SpeakerProfile]` để gom cụm động các nhãn `SPEAKER_01`, `SPEAKER_02` với ngưỡng `SAME_SPEAKER_SIMILARITY = 0.42`.

Khi nâng cấp tính năng nhận diện:
1. Lúc khởi tạo phiên ghi âm cho cuộc họp (`session.py`), API truy vấn toàn bộ `voice_profiles` đang `ACTIVE` của `organization_id` tương ứng và truyền vào `OnlineSpeakerTracker(enrolled_profiles=...)`.
2. Khi có segment **partial** ($\ge 0.9\text{s}$) hoặc **final** ($\ge 1.2\text{s}$) có vector embedding `unit` từ WeSpeaker:
   - **Bước ưu tiên 1 (Đối sánh danh bạ đã biết):** Tính điểm cosine $s_i = \langle \text{unit}, \vec{c}_i \rangle$ với tất cả hồ sơ đã đăng ký.
   - Tìm ứng viên cao nhất ($s_1$) và cao nhì ($s_2$). Chỉ gán tên thật nếu thỏa **cả 2 điều kiện bảo thủ**:
     - $s_1 \ge 0.48$ (`ENROLLED_MATCH_THRESHOLD`)
     - Nếu có $\ge 2$ hồ sơ trong danh bạ: $s_1 - s_2 \ge 0.08$ (`ENROLLED_MARGIN_THRESHOLD`) để tránh gán nhầm giữa 2 giọng giống nhau.
   - **Bước ưu tiên 2 (Fallback ẩn danh):** Nếu chưa đủ chắc chắn, tiếp tục chạy `_match_or_spawn` trên pool ẩn danh `SPEAKER_01`, `SPEAKER_02` như hiện tại.
3. Khi gặp đoạn thoại dài hơn của người nói `SPEAKER_01` chưa nhận diện được ở câu đầu, ở các lượt nói tiếp theo khi centroid cụm `SPEAKER_01` tích lũy đủ thời lượng và vượt ngưỡng khớp với một nhân viên trong danh bạ, tracker có thể hồi tố gán tên thật cho cả cụm đó trong phiên.

#### B. Chế độ Batch Worker (`PipelineRunner._diarize`)

Trong `services/worker/src/pipelines/runner.py`, sau bước diarization chính (Gemini, Pyannote hoặc Nemotron) và căn chỉnh timestamp:
1. Hệ thống có tập các nhãn cục bộ (`SPEAKER_01`, `SPEAKER_02`, ...) gắn trên các utterance.
2. **Bước mới `_identify_enrolled_speakers`:**
   - Với mỗi nhãn cục bộ (trừ `SPEAKER_UNKNOWN`), lọc ra tối đa 3–4 utterance sạch nhất có thời lượng $\ge 2.5\text{s}$ (lấy cửa sổ 3–4s ở giữa mỗi lượt nói).
   - Trích xuất WeSpeaker embedding và tính centroid riêng cho từng nhãn cục bộ trong cuộc họp (kiểm tra tính nhất quán nội bộ của cụm đó).
   - Tạo ma trận điểm cosine giữa `{cụm giọng cuộc họp}` $\times$ `{danh bạ voice_profiles ACTIVE}`.
   - Áp dụng **gán 1-1 (Greedy Margin / Hungarian Matching)**:
     - Sắp xếp các cặp `(cụm, hồ sơ)` theo điểm giảm dần.
     - Một cặp được chấp nhận khi điểm $\ge 0.48$, chênh lệch với ứng viên hồ sơ thứ 2 của cụm đó $\ge 0.08$, và hồ sơ nhân viên đó chưa được gán cho một cụm giọng khác rõ hơn trong cùng cuộc họp.
3. **Lưu kết quả & Bảo toàn truy vết:**
   - Cập nhật bảng `speakers` của cuộc họp: giữ nguyên `provider_label = 'SPEAKER_01'`, điền `display_name = 'Nguyễn Văn A'`, `voice_profile_id = <uuid>`, `identity_source = 'AUTO'`, `match_confidence = 0.7420`.
   - Do bước này chạy **trước** `INTELLIGENCE` (tóm tắt LLM) và `RAG_INDEXING`, toàn bộ **Tóm tắt cuộc họp, Quyết định, Việc cần làm (Action Items)** và **Tìm kiếm/Hỏi đáp RAG** sẽ tự động nhắc đúng tên *"Nguyễn Văn A"* thay vì *"SPEAKER_01"*.

### 3.5. Bước 4 — Sửa tay & Học bổ sung từ cuộc họp

- **Ưu tiên chỉnh sửa của con người:** Tương tự `SPEAKER_CORRECTIONS` hiện có trong `runner.py`, mọi thao tác gán lại tên hoặc sửa nhãn thủ công của quản lý (`identity_source = 'MANUAL'`) luôn có độ ưu tiên cao nhất và không bị ghi đè khi đối sánh tự động chạy lại trong cùng revision.
- **Nâng cấp chất lượng theo thời gian:** Tại trang chi tiết cuộc họp, với một nhãn còn `Chưa xác định` (hoặc `SPEAKER_02`) có nhiều câu nói rõ, quản lý có thể bấm **"Lưu thành giọng mẫu mới"** hoặc **"Bổ sung vào hồ sơ của nhân viên X"** chỉ bằng 1 cú click mà không cần nhân viên thu âm lại từ đầu.

---

## 4. Kiến trúc dữ liệu & Bảo toàn tương thích

| Khía cạnh | Giải pháp thiết kế |
| --- | --- |
| **Tách biệt phạm vi** | Bảng `voice_profiles` và `voice_profile_samples` quản lý giọng nói ở cấp **Organization**. Bảng `speakers` hiện tại tiếp tục quản lý speaker trong phạm vi **1 Meeting** và liên kết sang `voice_profiles` qua `voice_profile_id`. |
| **Đồng bộ phiên bản Model** | Lưu cột `embedding_model` (`pyannote/wespeaker-voxceleb-resnet34-LM`) và `embedding_dim` (`256`) trên từng hồ sơ để không bao giờ so sánh chéo vector sinh ra từ 2 model khác nhau. |
| **Không làm mất nhãn gốc** | Luôn lưu `provider_label` (`SPEAKER_01`) và `match_confidence` song song với `display_name`. Giao diện hiển thị badge phân biệt rõ **Tự nhận diện** vs **Quản lý đã xác nhận**. |
| **Quyền riêng tư** | Chỉ thu thập mẫu giọng phục vụ ghi chú cuộc họp nội bộ tổ chức; hỗ trợ xem lại âm thanh mẫu, chỉnh sửa, lưu trữ (`ARCHIVED`) hoặc xóa vĩnh viễn cả file trên Object Storage lẫn vector trong DB. |

---

## 5. Tài liệu liên quan

- **Kế hoạch triển khai chi tiết (Implementation Plan):** [voice-enrollment-implementation-plan.md](voice-enrollment-implementation-plan.md)
- **Kiến trúc Diarization hiện tại:** [diarization.md](diarization.md) và [speaker-diarization-redesign.md](speaker-diarization-redesign.md)
- **Mô hình dữ liệu & API:** [data-model.md](../05-data/data-model.md) và [api-contract.md](../04-api/api-contract.md)
