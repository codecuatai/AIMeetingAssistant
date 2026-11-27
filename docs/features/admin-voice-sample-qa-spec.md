# Đặc tả Thiết kế: Nghe & Kiểm định Mẫu Giọng nói trong Quản trị Doanh nghiệp (Admin Voice Sample QA)

> **Trạng thái:** Đề xuất thiết kế (Sẵn sàng triển khai Đợt 1)  
> **Liên quan:** [Đặc tả Doanh nghiệp, Phòng ban & Voice Enrollment](enterprise-department-voice-enrollment-spec.md), [Nhận diện Giọng nói Realtime](realtime-voiceprint-identification-plan.md), [API contract](../04-api/api-contract.md), [Bảo mật & riêng tư](../06-security/security-privacy.md)

---

## 1. Mục tiêu & Hiện trạng

### 1.1. Bài toán giải quyết
Trong quy trình nhận diện người nói bằng voiceprint (WeSpeaker), độ chính xác của toàn bộ các cuộc họp phụ thuộc trực tiếp vào **chất lượng mẫu giọng nói ban đầu** mà từng nhân viên thu tại `/onboarding/voice`. Thực tế triển khai dễ gặp 3 sự cố:
1. Nhân viên thu âm ở nơi ồn, mic rè hoặc âm lượng quá nhỏ → vector giọng bị nhiễu, cuộc họp sau không nhận diện được tên.
2. Thu nhầm người / nhờ người khác đọc hộ khi tạo tài khoản → nhận diện sai người nói trong biên bản.
3. Hai tài khoản cùng công ty bị thu trùng giọng (ví dụ test nhiều nick bằng cùng 1 giọng) → làm giảm khoảng cách an toàn (`margin`) khiến hệ thống bỏ qua nhận diện.

Tính năng **Admin Voice Sample QA** cho phép **Admin doanh nghiệp (`OWNER`/`ADMIN`)** trong trang `/org/admin`:
- **Nghe lại trực tiếp** file mẫu giọng nói đã lưu của từng nhân viên thuộc doanh nghiệp mình một cách an toàn và có nhật ký kiểm toán.
- **Xem chỉ số chất lượng mẫu** (thời lượng, mức âm lượng RMS, ngày cập nhật) và **cảnh báo trùng/gần giống giọng** giữa các nhân viên cùng công ty.
- **Yêu cầu nhân viên thu lại mẫu giọng nói** (reset mẫu cũ trên DB & S3) ngay khi phát hiện mẫu kém chất lượng hoặc sai người.

### 1.2. Đối chiếu Hiện trạng Codebase

| Thành phần | Hiện trạng trong repository | Phần cần bổ sung |
| --- | --- | --- |
| **Database (`user_voice_profiles`, `audit_events`)** | Đã lưu `sample_object_key`, `embedding vector(256)`, `sample_duration_seconds`, `sample_rms`, `updated_at` theo `(user_id, organization_id)` và bảng `audit_events`. | **Không cần tạo bảng mới ở Đợt 1**; chỉ bổ sung query lấy metadata chất lượng mẫu + so khớp chéo cosine nội bộ doanh nghiệp + ghi sự kiện `VOICE_SAMPLE_ACCESSED`, `VOICE_PROFILE_RESET`. |
| **Object Storage (S3)** | File WAV chuẩn hóa mono 16 kHz đã lưu tại `voice-samples/{org_id}/{user_id}.wav`. | Thêm endpoint API proxy stream `audio/wav` có xác thực `require_org_admin` (tránh lộ presigned URL dài hạn). |
| **Admin API (`org_admin.py`)** | `GET /api/v1/org/members` mới trả cờ boolean `voiceEnrollmentCompleted`. | Mở rộng thông tin chất lượng mẫu & cảnh báo trùng giọng; thêm `GET /members/{userId}/voice-sample` và `POST /members/{userId}/voice-profile/reset`. |
| **Frontend (`/org/admin`, `/onboarding/voice`)** | `/org/admin` mới hiện badge *"Đã có giọng nói"* / *"Chưa có"*. | Thêm trình phát âm thanh inline (tắt nút tải về), chỉ số chất lượng, cảnh báo trùng giọng, nút *"Yêu cầu thu lại"*, và dòng thông báo minh bạch ở `/onboarding/voice`. |

---

## 2. Quy tắc Nghiệp vụ & Phân quyền

### 2.1. Quyền truy cập & Cô lập Doanh nghiệp
- **Chỉ `OWNER` hoặc `ADMIN` đang `ACTIVE`** của chính `organization_id` chứa tài khoản mục tiêu mới được phép:
  - Nghe file mẫu giọng nói (`GET /api/v1/org/members/{userId}/voice-sample`).
  - Xem cảnh báo trùng giọng và chỉ số chất lượng mẫu trong `GET /api/v1/org/members`.
  - Xóa/yêu cầu thu lại mẫu giọng (`POST /api/v1/org/members/{userId}/voice-profile/reset`).
- Nhân viên thông thường (`PARTICIPANT`, `HOST`, `REVIEWER`) bị từ chối `403 ORG_ADMIN_REQUIRED`.
- Admin của doanh nghiệp khác gọi vào `userId` không thuộc doanh nghiệp mình trả `404 MEMBER_NOT_FOUND` (không lộ sự tồn tại của tài khoản khác doanh nghiệp).
- Cho phép Admin nghe mẫu ngay cả khi nhân viên đang ở trạng thái **`PENDING`** (để xác minh giọng trước khi bấm Duyệt), nhưng **không** cho nghe khi nhân viên đã bị xóa (`REMOVED`, vì hồ sơ giọng nói đã bị xóa khỏi DB & S3 khi gỡ nhân viên).

### 2.2. Phân loại Chất lượng Mẫu Giọng nói (`voiceSampleQuality`)
Backend tính nhãn chất lượng từ `sample_duration_seconds` và `sample_rms` đang lưu trong `user_voice_profiles`:

| Nhãn | Điều kiện | Ý nghĩa hiển thị cho Admin |
| --- | --- | --- |
| `GOOD` | `duration >= 8.0s` và `rms >= 0.015` | Mẫu rõ ràng, đạt chuẩn nhận diện. |
| `LOW_VOLUME` | `rms < 0.015` | Âm lượng hơi nhỏ, nên nghe kiểm tra hoặc yêu cầu thu lại gần mic hơn. |
| `SHORT` | `duration < 8.0s` (nhưng `>= 5.0s`) | Mẫu ngắn, vẫn dùng được nhưng khuyến nghị thu 10–15 giây để ổn định hơn. |
| `MISSING` | Chưa có hồ sơ giọng nói | Chưa đăng ký mẫu giọng nói. |

### 2.3. Cảnh báo Trùng / Gần giống Giọng nội bộ (`voiceCollisionWarnings`)
- Trong phạm vi **duy nhất `organization_id` của Admin**, backend tính cosine similarity giữa cặp vector `256` chiều của các thành viên chưa bị xóa (`status IN ('PENDING', 'ACTIVE')`).
- Nếu cặp `(user A, user B)` có độ tương đồng **`>= 0.72`** (cấu hình được qua `VOICE_COLLISION_WARNING_THRESHOLD`, mặc định `0.72`):
  - Gắn cảnh báo vào cả 2 dòng nhân viên tương ứng: `[{ userId, displayName, similarity }]` (làm tròn 2 chữ số, ví dụ `0.86`).
  - **Tuyệt đối không trả raw vector `embedding` ra API response.**
- Admin có thể bấm nghe trực tiếp mẫu giọng của cả hai tài khoản để kiểm tra xem có bị thu nhầm cùng một người hay không, rồi bấm *"Yêu cầu thu lại"* nếu cần.

### 2.4. Luồng "Yêu cầu Thu lại Mẫu Giọng nói" (Reset)
Khi Admin bấm **"Yêu cầu thu lại"** cho một nhân viên (`POST /api/v1/org/members/{userId}/voice-profile/reset`):
1. Xóa bản ghi trong `user_voice_profiles` của `(user_id, organization_id)` và xóa object WAV tương ứng trên S3 (`sample_object_key`).
2. Ghi sự kiện vào `audit_events` với `event_type = 'VOICE_PROFILE_RESET'` và `payload = { "targetUserId": user_id, "reason": reason }`.
3. Ở phía nhân viên: `voiceEnrollmentCompleted` lập tức chuyển về `false`. Nếu doanh nghiệp bật `requireVoiceEnrollment = true`, lần tải trang/gọi API tiếp theo nhân viên sẽ tự động được điều hướng về `/onboarding/voice` để thu lại mẫu chuẩn.

---

## 3. Thiết kế API Contract

### 3.1. Mở rộng `GET /api/v1/org/members` (`OrganizationMemberResponse`)
Bổ sung các trường tùy chọn (tương thích ngược hoàn toàn với client cũ):

```json
{
  "userId": "8f3bb0c1-8ac4-4483-b990-8a0c42a2a7ae",
  "email": "1clone@gmail.com",
  "displayName": "văn tài",
  "role": "PARTICIPANT",
  "departmentId": "...",
  "departmentName": "Ban Công nghệ thông tin",
  "membershipStatus": "ACTIVE",
  "voiceEnrollmentCompleted": true,
  "voiceSampleAvailable": true,
  "voiceSampleDurationSeconds": 15.24,
  "voiceSampleRms": 0.0421,
  "voiceSampleQuality": "GOOD",
  "voiceSampleUpdatedAt": "2026-11-26T09:15:00Z",
  "voiceCollisionWarnings": [
    {
      "userId": "uuid-other",
      "displayName": "Nhân viên B",
      "similarity": 0.84
    }
  ]
}
```

### 3.2. `GET /api/v1/org/members/{userId}/voice-sample`
- **Quyền:** `Depends(require_org_admin)`
- **Chức năng:** Phát luồng âm thanh WAV mẫu giọng nói của thành viên thuộc cùng doanh nghiệp.
- **Xử lý:**
  1. Kiểm tra `userId` thuộc `current_admin.organization_id` (không thấy → `404 MEMBER_NOT_FOUND`).
  2. Đọc `user_voice_profiles` lấy `sample_object_key` (chưa enroll hoặc không còn file trên S3 → `404 VOICE_SAMPLE_NOT_FOUND`).
  3. Đọc bytes từ `object_storage.get(sample_object_key)`.
  4. Ghi `audit_events`: `event_type = 'VOICE_SAMPLE_ACCESSED'`, `payload = { "targetUserId": user_id }`.
  5. Trả về `Response(content=wav_bytes, media_type="audio/wav")` kèm headers:
     - `Content-Disposition: inline; filename="voice-sample.wav"`
     - `Cache-Control: private, no-store, max-age=0`
     - `Pragma: no-cache`
     - `X-Content-Type-Options: nosniff`
- **Lý do dùng API proxy stream thay vì mở link S3 trực tiếp:** Kiểm tra lại quyền Admin + trạng thái tài khoản tại thời điểm phát, tự động ghi `audit_events`, và tránh lộ URL công khai có thể chia sẻ cho người ngoài.

### 3.3. `POST /api/v1/org/members/{userId}/voice-profile/reset`
- **Quyền:** `Depends(require_org_admin)`
- **Request Body:**
  ```json
  {
    "reason": "Âm thanh bị rè quạt, vui lòng thu lại ở nơi yên tĩnh."
  }
  ```
  (`reason` tùy chọn, tối đa `300` ký tự).
- **Response (`200 OK`):** Trả về `OrganizationMemberResponse` đã cập nhật (`voiceEnrollmentCompleted: false`, `voiceSampleAvailable: false`, `voiceSampleQuality: "MISSING"`).
- **Lỗi:**
  - `404 MEMBER_NOT_FOUND` nếu không cùng doanh nghiệp.
  - `404 VOICE_PROFILE_NOT_FOUND` nếu nhân viên chưa có mẫu giọng nói.

---

## 4. Thiết kế Giao diện Frontend (`apps/web/`)

### 4.1. Cột "Giọng nói" & Trình phát Inline trong `/org/admin`
Trong bảng Nhân viên của [org/admin/page.tsx](file:///d:/AIMeetingAssistant/apps/web/src/app/org/admin/page.tsx):
1. **Hiển thị trạng thái & chất lượng:**
   - Nếu `voiceEnrollmentCompleted = true`: hiển thị badge theo `voiceSampleQuality` (*Đạt chuẩn · 15.2s* màu xanh, hoặc *Âm lượng nhỏ* / *Mẫu ngắn* màu vàng) + ngày cập nhật.
   - Nếu `voiceCollisionWarnings.length > 0`: hiển thị badge cảnh báo màu cam: *"Giống giọng với {displayName} ({Math.round(sim * 100)}%)"* để Admin nghe đối chiếu ngay.
2. **Nút "Nghe mẫu" & Inline Player:**
   - Bấm **Nghe** → frontend gọi `GET /api/v1/org/members/{userId}/voice-sample` kèm header `Authorization: Bearer <token>`, nhận `Blob`, tạo `URL.createObjectURL(blob)` tạm trong RAM và hiển thị thẻ `<audio controls controlsList="nodownload" autoPlay />` gọn ngay dưới hàng nhân viên (hoặc trong thanh nghe dính ở đầu bảng).
   - Chỉ phát 1 mẫu tại một thời điểm; khi chuyển sang nghe nhân viên khác, đóng trình phát hoặc rời trang → bắt buộc gọi `URL.revokeObjectURL(url)` để giải phóng bộ nhớ.
3. **Nút "Yêu cầu thu lại":**
   - Bấm **Thu lại** → mở hộp thoại xác nhận (có ô nhập lý do ngắn tùy chọn) → gọi `POST /api/v1/org/members/{userId}/voice-profile/reset` và tải lại bảng nhân viên.

### 4.2. Thông báo Minh bạch tại `/onboarding/voice`
Bổ sung 1 dòng lưu ý ngắn gọn ở màn hình thu mẫu giọng nói ([onboarding/voice/page.tsx](file:///d:/AIMeetingAssistant/apps/web/src/app/onboarding/voice/page.tsx)):
> *"Mẫu giọng nói chỉ được lưu trữ trong phạm vi doanh nghiệp để tự động nhận diện người nói trong cuộc họp. Quản trị viên doanh nghiệp có thể nghe kiểm tra chất lượng mẫu hoặc yêu cầu thu lại khi cần; mẫu sẽ bị xóa vĩnh viễn nếu bạn xóa hồ sơ giọng nói hoặc rời doanh nghiệp."*

---

## 5. Bảo mật, Quyền riêng tư & Kiểm toán

1. **Chống rò rỉ dữ liệu sinh trắc học:**
   - Không bao giờ trả `embedding` hoặc `sample_object_key` thô về frontend.
   - Header `Cache-Control: private, no-store` ngăn trình duyệt/proxy lưu cache lâu dài file WAV giọng nói.
   - `controlsList="nodownload"` và vô hiệu hóa menu ngữ cảnh mặc định trên trình phát giúp hạn chế tải xuống ngoài ý muốn.
2. **Kiểm toán đầy đủ (`audit_events`):**
   - `VOICE_SAMPLE_ACCESSED`: ghi `organization_id`, `actor_user_id` (Admin), `payload.targetUserId`, `created_at` mỗi lần phát mẫu.
   - `VOICE_PROFILE_RESET`: ghi `organization_id`, `actor_user_id`, `payload.targetUserId`, `payload.reason`.
3. **Giới hạn tần suất (Rate Limit):**
   - Giới hạn gọi `GET /voice-sample` tối đa `30 lần / phút / Admin` để tránh kịch bản quét tải hàng loạt file giọng nói.
4. **Mở rộng Bảo mật Đợt 2 *(tùy chọn theo yêu cầu doanh nghiệp)*:**
   - Thêm cấu hình cấp tổ chức `retain_raw_voice_samples BOOLEAN DEFAULT TRUE` và nút **"Duyệt mẫu & Xóa file âm thanh gốc"** — sau khi Admin nghe kiểm tra đạt chuẩn, xóa file WAV trên S3 nhưng vẫn giữ vector `embedding` trong DB để nhận diện cuộc họp (tối đa hóa bảo mật sinh trắc học).

---

## 6. Lộ trình Triển khai & Tiêu chí Nghiệm thu

### Đợt 1 — MVP Nghe & Kiểm định Mẫu Giọng nói *(Không cần migration mới)*
1. **Backend:**
   - Bổ sung hàm đọc metadata chất lượng + tính cảnh báo trùng giọng nội bộ (`cosine >= 0.72`) trong `PostgresIdentityRepository` & `InMemoryIdentityRepository`.
   - Thêm `GET /api/v1/org/members/{userId}/voice-sample` (stream WAV + `no-store` + `audit_events` + rate limit) và `POST /api/v1/org/members/{userId}/voice-profile/reset` trong `org_admin.py`.
2. **Contracts & Frontend:**
   - Cập nhật `OrganizationMember` trong `packages/contracts/src/auth.ts` và `apps/web/src/lib/api-client.ts`.
   - Nâng cấp bảng nhân sự `/org/admin` với chỉ số chất lượng, cảnh báo trùng giọng, trình phát inline an toàn (thu hồi Blob URL khi đóng) và nút *"Yêu cầu thu lại"*.
   - Thêm thông báo minh bạch tại `/onboarding/voice`.

### Đợt 2 — Kiểm duyệt & Xóa file gốc tùy chọn *(Mở rộng sau)*
- Migration bổ sung `retain_raw_voice_samples` trên `organizations` và `reviewed_at` / `reviewed_by` trên `user_voice_profiles`.
- Gửi thông báo tự động vào kênh chat hoặc hộp thư khi Admin yêu cầu nhân viên thu lại mẫu giọng nói.

### Ma trận Kiểm thử Bắt buộc (API + UI)
1. **Phân quyền & Cô lập:**
   - Nhân viên thường gọi `GET /members/{id}/voice-sample` hoặc `POST /voice-profile/reset` → `403 ORG_ADMIN_REQUIRED`.
   - Admin doanh nghiệp B gọi vào nhân viên doanh nghiệp A → `404 MEMBER_NOT_FOUND`.
2. **Phát âm thanh & Header bảo mật:**
   - Admin doanh nghiệp A gọi `GET /members/{id}/voice-sample` → `200 OK`, `Content-Type: audio/wav`, bytes bắt đầu bằng `RIFF`, có `Cache-Control: private, no-store`, ghi `VOICE_SAMPLE_ACCESSED` vào `audit_events`.
   - Nhân viên chưa enroll → trả `404 VOICE_SAMPLE_NOT_FOUND`.
3. **Cảnh báo trùng giọng nội bộ:**
   - Hai nhân viên cùng công ty có vector giống nhau (`cosine >= 0.72`) → cả 2 đều xuất hiện `voiceCollisionWarnings`, tuyệt đối không có trường `embedding` trong JSON trả về.
   - Hai nhân viên thuộc 2 công ty khác nhau có vector giống nhau → **không** cảnh báo chéo doanh nghiệp.
4. **Reset & Thu lại:**
   - Admin gọi `POST /members/{id}/voice-profile/reset` → `user_voice_profiles` bị xóa, file WAV trên S3 bị xóa, `GET /voice-sample` sau đó trả `404`, nhân viên bị chặn `403 VOICE_ENROLLMENT_REQUIRED` cho đến khi thu lại mẫu mới.
