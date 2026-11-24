# Đặc tả Thiết kế: Quản lý Doanh nghiệp, Phòng ban, Teamwork và Voice Enrollment

> **Trạng thái:** Đề xuất thiết kế (Chốt kiến trúc trước khi triển khai trên nhánh `feat/enterprise-department-voice-enrollment`)  
> **Liên quan:** [Mô hình domain](../03-domain/domain-model.md), [API contract](../04-api/api-contract.md), [Mô hình dữ liệu](../05-data/data-model.md), [Bảo mật & riêng tư](../06-security/security-privacy.md), [Gán tên & nhận diện người nói](speaker-identification.md)

---

## 1. Mục tiêu và Phạm vi

Tài liệu này chốt thiết kế cho hai nhu cầu cốt lõi:

1. **Quản lý tổ chức linh hoạt theo Doanh nghiệp hoặc Teamwork tự do**:
   - Doanh nghiệp đăng ký với hệ thống để được cấp **Mã doanh nghiệp** (`companyCode`) duy nhất và **1 tài khoản Admin doanh nghiệp** (`ADMIN`/`OWNER` phạm vi nội bộ doanh nghiệp, **không** phải System Admin toàn hệ thống).
   - Doanh nghiệp có nhiều **Phòng ban** (ví dụ: Nhân sự, Công nghệ thông tin, Sale,...); mỗi phòng ban có nhiều nhân viên.
   - Admin doanh nghiệp có quyền quản lý phòng ban, quản lý thành viên và **xóa tài khoản nhân viên thuộc doanh nghiệp của mình**.
   - Nhân viên tự tạo tài khoản cá nhân, nhập **Mã doanh nghiệp** và chọn **Phòng ban** để tham gia.
   - Hỗ trợ song song chế độ **Teamwork tự do** (`TEAM`) trên cùng một mô hình dữ liệu mà không phải tách đôi codebase.
2. **Thu thập mẫu giọng nói khi đăng ký nhân viên (Voice Enrollment)**:
   - Khi nhân viên đăng ký tham gia doanh nghiệp, hệ thống yêu cầu cung cấp mẫu giọng nói để làm dữ liệu tham chiếu nhận diện người nói.
   - Hệ thống **không** phải huấn luyện lại (re-train/fine-tune) model AI cho từng nhân viên mới; thay vào đó sử dụng dịch vụ trích xuất vector đặc trưng giọng nói (`speaker-embed` dùng `pyannote/wespeaker-voxceleb-resnet34-LM`) để lưu **voiceprint embedding** và đối chiếu bằng độ tương đồng cosine trong các cuộc họp.

---

## 2. Đối chiếu Hiện trạng Codebase & Khoảng trống cần xử lý

| Thành phần | Hiện trạng trong repository | Khoảng trống cần bổ sung |
| --- | --- | --- |
| **Database (`0001_initial.sql`, `0004_user_authentication.sql`)** | Đã có `organizations`, `users` (có `deleted_at`, `password_hash`), `organization_memberships` (`OWNER`, `ADMIN`, `HOST`, `PARTICIPANT`, `REVIEWER`), `meetings.organization_id`, `speakers.voice_sample_asset_id`, extension `pgvector`. | Chưa có loại workspace (`ENTERPRISE`/`TEAM`), `company_code`, bảng `departments`, cột `department_id` trên membership/meeting, trạng thái duyệt/xóa thành viên, và bảng lưu vector giọng nói theo `user_id` (`user_voice_profiles`). |
| **Identity API (`services/api/src/modules/identity/`, `auth.py`)** | `POST /api/v1/auth/register` luôn tạo mới một `organizations` riêng cho mỗi người đăng ký và gán role `OWNER`. | Chưa có luồng đăng ký Doanh nghiệp vs Team tự do, chưa có tra cứu mã doanh nghiệp, chưa có luồng nhân viên đăng ký gia nhập bằng mã + phòng ban, chưa có API xóa/quản lý nhân viên. |
| **Authorization (`meetings.py`, `dependencies.py`)** | Đã có `get_current_user` và JWT HS256 chứa `sub`, `email`, `org_id`, `role`. Tuy nhiên các route `meetings` chưa gắn `get_current_user` và `PostgresMeetingRepository` vẫn dùng organization mặc định cấu hình local. | Bắt buộc gắn xác thực và kiểm tra phạm vi `organization_id` / `department_id` / membership `ACTIVE` trên toàn bộ route cuộc họp, asset, chat và export. |
| **Voice Embedding (`realtime_embed_server.py`, `acoustic.py`)** | Đã có HTTP service `speaker-embed` (cổng `8770`, endpoint `POST /v1/speaker-embedding`) chạy WeSpeaker ResNet34 và hàm tính centroid trên đoạn nói rõ (`>= 4s`) trong `acoustic.py`. | Chưa có API thu mẫu giọng nói cho user mới đăng ký, chưa lưu vector giọng nói cấp tổ chức, và worker diarization chưa so khớp vector để tự gán tên nhân viên vào bảng `speakers`. |

---

## 3. Kiến trúc Nghiệp vụ & Quy tắc Phân quyền

### 3.1. Hợp nhất mô hình Doanh nghiệp và Teamwork tự do

Thay vì tách hai hệ thống dữ liệu, mọi không gian làm việc đều là một bản ghi `organizations` với trường `workspace_type`:

| Thuộc tính | `ENTERPRISE` (Doanh nghiệp) | `TEAM` (Teamwork tự do) |
| --- | --- | --- |
| **Khởi tạo** | Đăng ký Doanh nghiệp → cấp `companyCode` + tài khoản `ADMIN` doanh nghiệp + tạo các phòng ban ban đầu. | Người tạo nhóm đăng ký Team → làm `OWNER`, nhận `companyCode` (mã mời nhóm). |
| **Phòng ban (`departments`)** | Bắt buộc có phòng ban; nhân viên phải chọn phòng ban khi tham gia. | Không bắt buộc; `department_id` có thể `NULL` (hoặc 1 nhóm mặc định). |
| **Gia nhập thành viên** | Nhập `companyCode` + chọn `departmentId`. **Mặc định vào trạng thái `PENDING` chờ Admin doanh nghiệp duyệt** (Admin có thể bật/tắt `requireMemberApproval`). | Nhập `companyCode` để vào thẳng team (`ACTIVE`, hoặc chờ `OWNER` duyệt nếu bật). |
| **Voice Enrollment** | **Bắt buộc** với nhân viên mới trước khi hoàn tất onboarding (`requireVoiceEnrollment = true`). | **Tùy chọn / Khuyến nghị** mặc định (`requireVoiceEnrollment = false`, có thể bật bắt buộc nếu team cần). |
| **Phạm vi dữ liệu cuộc họp** | Lọc theo `organization_id` và `department_id` / `visibility`. | Lọc theo `organization_id` (thành viên trong cùng team). |

### 3.2. Phân tách quyền: Admin Doanh nghiệp vs Quản trị Hệ thống

- Tài khoản Admin doanh nghiệp sử dụng role `ADMIN` (hoặc `OWNER` cho người đăng ký đầu tiên) trong `organization_memberships` gắn với **duy nhất `organization_id` của doanh nghiệp đó**.
- Hệ thống không cấp quyền xuyên tổ chức cho tài khoản doanh nghiệp. Mọi endpoint quản trị đều kiểm tra:
  1. Actor có `membership.status == 'ACTIVE'` và `role IN ('OWNER', 'ADMIN')`.
  2. Tài nguyên mục tiêu (phòng ban, nhân viên, cuộc họp) có cùng `organization_id` với actor trong DB (không tin dữ liệu `org_id` gửi từ client).

### 3.3. Vòng đời Thành viên & Quy tắc Xóa Nhân viên (Soft-Delete + Privacy)

Trạng thái `organization_memberships.status` gồm 3 giá trị:

- `PENDING`: Nhân viên vừa đăng ký qua `companyCode`, chờ Admin doanh nghiệp phê duyệt (nếu doanh nghiệp bật duyệt thủ công). Trong lúc `PENDING`, chưa xem được cuộc họp nội bộ.
- `ACTIVE`: Đang hoạt động bình thường.
- `REMOVED`: Đã bị Admin doanh nghiệp xóa khỏi doanh nghiệp.

**Quy tắc khi Admin doanh nghiệp xóa tài khoản nhân viên (`DELETE /api/v1/org/members/{userId}`):**

1. **Không `DELETE` cứng dòng `users`**: Bảng `meetings.created_by`, `action_items.assignee_user_id`, `summary_documents.confirmed_by`, `audit_events.actor_user_id` tham chiếu tới `users(id)`. Xóa cứng sẽ làm hỏng lịch sử cuộc họp và dấu vết kiểm chứng.
2. **Thực hiện trong một transaction**:
   - Đánh dấu `organization_memberships.status = 'REMOVED'`, ghi `removed_at = now()`, `removed_by = admin_user_id`.
   - Nếu user không còn membership `ACTIVE` nào khác, cập nhật `users.deleted_at = now()` (vô hiệu hóa đăng nhập).
   - **Xóa ngay hồ sơ sinh trắc học giọng nói** (`DELETE FROM user_voice_profiles WHERE user_id = :uid AND organization_id = :org_id`) và đánh dấu/xóa object audio mẫu tương ứng trên S3 để tuân thủ quyền riêng tư.
   - Ghi sự kiện vào `audit_events` (`MEMBER_REMOVED`).
3. **Thu hồi hiệu lực token cũ**: Middleware `get_current_user` kiểm tra trạng thái thực tế trong DB/cache (`users.deleted_at IS NULL` và `membership.status == 'ACTIVE'`) hoặc `token_version` để JWT đã cấp trước khi bị xóa lập tức trả `401/403`.
4. **Ràng buộc an toàn**: Admin không thể tự xóa chính mình nếu doanh nghiệp chỉ còn duy nhất 1 tài khoản `OWNER`/`ADMIN` đang `ACTIVE`.

### 3.4. Quyền truy cập Cuộc họp (`meetings`)

Mỗi cuộc họp gắn `organization_id`, `department_id` (nullable) và `visibility`:

- `ORG_ALL`: Mọi thành viên `ACTIVE` trong doanh nghiệp/team đều xem được.
- `DEPARTMENT`: Chỉ Admin doanh nghiệp (`OWNER`/`ADMIN`), người tạo cuộc họp, và nhân viên thuộc đúng `department_id` đó xem được.
- `PRIVATE`: Chỉ người tạo, Admin doanh nghiệp (`OWNER`/`ADMIN`), và danh sách người được mời xem được.

---

## 4. Thiết kế Cơ sở dữ liệu (`0006_enterprise_departments_voice.sql`)

```text
organizations (id, name, slug, workspace_type, company_code, require_member_approval, ...)
  ├──< departments (id, organization_id, name, slug, created_at)
  ├──< organization_memberships (organization_id, user_id, role, department_id, status, ...) >── users
  ├──< user_voice_profiles (id, user_id, organization_id, sample_asset_id, embedding, model_name, ...)
  └──< meetings (id, organization_id, department_id, visibility, created_by, ...)
         └──< speakers (id, meeting_id, provider_label, display_name, user_id, identity_source, match_score, ...)
```

### 4.1. Thay đổi trên các bảng hiện có

1. **`organizations`**:
   - `workspace_type TEXT NOT NULL DEFAULT 'TEAM' CHECK (workspace_type IN ('ENTERPRISE', 'TEAM'))`
   - `company_code TEXT NOT NULL UNIQUE` — Mã ngẫu nhiên dễ nhập nhưng khó đoán (ví dụ định dạng `ENT-XXXXXX` hoặc `TEAM-XXXXXX` với ký tự Base32 không gây nhầm lẫn `0/O`, `1/I`).
   - `require_member_approval BOOLEAN NOT NULL DEFAULT true` (với `ENTERPRISE` mặc định `true` hoặc cấu hình được; với `TEAM` có thể mặc định `false`).
   - `require_voice_enrollment BOOLEAN NOT NULL DEFAULT true` (mặc định `true` cho `ENTERPRISE`, tùy chọn cho `TEAM`).
2. **`departments` (bảng mới)**:
   - `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`
   - `organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE`
   - `name TEXT NOT NULL` (ví dụ: `"Ban Nhân sự"`, `"Ban Công nghệ thông tin"`, `"Ban Sale"`)
   - `slug TEXT NOT NULL`
   - `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
   - `UNIQUE (organization_id, slug)` và `UNIQUE (organization_id, name)`
3. **`organization_memberships`**:
   - `department_id UUID REFERENCES departments(id) ON DELETE SET NULL`
   - `status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('PENDING', 'ACTIVE', 'REMOVED'))`
   - `approved_by UUID REFERENCES users(id)`
   - `approved_at TIMESTAMPTZ`
   - `removed_by UUID REFERENCES users(id)`
   - `removed_at TIMESTAMPTZ`
   - Index hỗ trợ lọc nhân sự: `(organization_id, status, department_id)`.
4. **`meetings`**:
   - `department_id UUID REFERENCES departments(id) ON DELETE SET NULL`
   - `visibility TEXT NOT NULL DEFAULT 'ORG_ALL' CHECK (visibility IN ('ORG_ALL', 'DEPARTMENT', 'PRIVATE'))` — **Mặc định `ORG_ALL` (toàn doanh nghiệp/team)**; người tạo hoặc Admin có thể giới hạn về `DEPARTMENT` hoặc `PRIVATE`.
   - Index: `(organization_id, department_id, created_at DESC)`.
5. **`speakers`**:
   - `user_id UUID REFERENCES users(id) ON DELETE SET NULL` — Liên kết tới nhân viên thật sau khi nhận diện hoặc được gán tay.
   - `identity_source TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK (identity_source IN ('UNASSIGNED', 'AUTO_VOICEPRINT', 'MANUAL'))`
   - `match_score NUMERIC(5, 4)` — Lưu điểm cosine tương đồng khi tự nhận diện để hiển thị mức độ tin cậy trên UI.

### 4.2. Bảng mới cho Voice Enrollment

- **`user_voice_profiles`**:
  - `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`
  - `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE`
  - `organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE`
  - `sample_object_key TEXT` — Đường dẫn file audio mẫu đã chuẩn hóa lưu trên S3 (nếu chính sách tổ chức cho phép lưu lại để tái trích xuất khi đổi model).
  - `embedding vector(256) NOT NULL` *(hoặc khớp chính xác số chiều thực tế trả về từ model `pyannote/wespeaker-voxceleb-resnet34-LM` kiểm chứng lúc implement migration)*.
  - `embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM'`
  - `sample_duration_seconds NUMERIC(6, 2) NOT NULL`
  - `sample_rms NUMERIC(8, 6) NOT NULL`
  - `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `UNIQUE (user_id, organization_id)`
- **Lưu ý phiên bản model**: Mọi truy vấn so khớp đều lọc `embedding_model = :current_model`. Không so sánh vector sinh ra từ hai model khác nhau.

---

## 5. Luồng Voice Enrollment & Nhận diện Người nói trong Cuộc họp

### 5.1. Luồng Đăng ký Giọng nói (Onboarding sau tạo tài khoản)

1. Nhân viên tạo tài khoản qua form đăng ký (nhập `companyCode` + chọn `departmentId` + thông tin cá nhân). Tài khoản được tạo thành công và nhận JWT.
2. Nếu tổ chức bật `require_voice_enrollment = true`, giao diện chuyển ngay sang bước **Thu mẫu giọng nói** (hiển thị trạng thái `voiceEnrollmentRequired: true` từ `/auth/me`). Trước khi hoàn tất bước này, nhân viên chưa thể truy cập các tính năng cuộc họp (chỉ gọi được `/auth/me` và API voice profile).
3. Trên màn hình thu mẫu:
   - Hiển thị 2–3 câu văn bản tiếng Việt rõ ràng để nhân viên đọc to (tổng thời lượng mục tiêu **10–20 giây**).
   - Hỗ trợ ghi âm trực tiếp trên trình duyệt hoặc tải lên file âm thanh sạch.
4. Backend (`POST /api/v1/users/me/voice-profile`):
   - Validate kích thước, định dạng, dùng FFmpeg chuẩn hóa về **PCM16 mono 16kHz** (tương thích `realtime_embed_server.py`).
   - Kiểm tra chất lượng âm thanh: thời lượng hữu ích tối thiểu `>= 5.0` giây (khuyến nghị `>= 8.0` giây), mức năng lượng `rms >= 0.004` (không im lặng/quá nhỏ), không bị clipping nặng.
   - Cắt thành 2–3 cửa sổ (ví dụ 3–4 giây/đoạn), gọi `POST http://speaker-embed:8770/v1/speaker-embedding`, kiểm tra độ nhất quán nội tại giữa các đoạn (cosine giữa các đoạn cùng người nói đạt ngưỡng tối thiểu, tương tự `verify_long_turn_speakers` trong `acoustic.py`), rồi tính **vector trung bình chuẩn hóa L2 (centroid)**.
   - Lưu centroid vào `user_voice_profiles` và lưu audio mẫu vào S3 (`voice-samples/{org_id}/{user_id}.wav`).

### 5.2. Luồng Tự động Nhận diện Người nói trong Worker Pipeline

```text
Audio cuộc họp
  └─> ASR + Diarization (Gemini / Pyannote / Nemotron) -> nhãn tạm SPEAKER_00, SPEAKER_01...
        └─> Chọn các đoạn thoại sạch (>= 4 giây, không chồng lấn) theo từng nhãn
              └─> Gọi speaker-embed trích centroid vector cho từng SPEAKER_XX
                    └─> Truy vấn user_voice_profiles (ACTIVE, cùng org, ưu tiên department của meeting)
                          ├─ Cosine top1 >= T_match VÀ (top1 - top2) >= T_margin
                          │    └─> Gán speakers.user_id, display_name, AUTO_VOICEPRINT, match_score
                          └─ Ngược lại (khách ngoài / nhiễu / hai giọng gần nhau)
                               └─> Giữ UNASSIGNED ("Chưa xác định") để Host xác nhận trên UI
```

- **Ưu tiên độ chính xác (tránh gán nhầm người)**: Thà để `Chưa xác định` cho Host bấm chọn một lần trên UI còn hơn gán nhầm tên đồng nghiệp. Ngưỡng `T_match` và `T_margin` sẽ được hiệu chỉnh bằng tập dữ liệu test thực tế trước khi bật rộng rãi.
- **Không tự học từ nhãn chưa kiểm chứng**: Không tự động ghi đè `user_voice_profiles` từ kết quả tự nhận diện; chỉ cập nhật khi nhân viên chủ động thu lại mẫu giọng trong hồ sơ cá nhân.

---

## 6. Đặc tả API Contract (`/api/v1/...`)

Tất cả JSON request/response tuân thủ `camelCase` theo quy ước hiện tại của `ApiModel` trong `services/api/src/modules/identity/schemas.py`.

### 6.1. Đăng ký Doanh nghiệp / Team & Đăng ký Nhân viên

| Method | Route | Quyền truy cập | Mô tả |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register-organization` | Public | Đăng ký mới `ENTERPRISE` hoặc `TEAM`. Input: `workspaceType`, `organizationName`, `departments` (danh sách tên phòng ban khởi tạo nếu là `ENTERPRISE`), `adminEmail`, `password`, `displayName`, `requireMemberApproval`, `requireVoiceEnrollment`. Output: JWT + thông tin user (`OWNER`/`ADMIN`) + `companyCode`. |
| `GET` | `/api/v1/organizations/lookup?code={companyCode}` | Public (Rate-limited) | Kiểm tra mã doanh nghiệp/team trước khi đăng ký nhân viên. Trả về: `organizationId`, `organizationName`, `workspaceType`, `requireMemberApproval`, `requireVoiceEnrollment`, `departments: [{ id, name }]`. **Không** trả danh sách nhân viên hay dữ liệu nhạy cảm. Trả `404` nếu mã không tồn tại. |
| `POST` | `/api/v1/auth/register-member` | Public | Nhân viên tự đăng ký vào doanh nghiệp/team. Input: `companyCode`, `departmentId` (bắt buộc nếu `ENTERPRISE`), `email`, `password`, `displayName`. Tạo user + membership (`PENDING` hoặc `ACTIVE`), trả JWT + `membershipStatus` + `voiceEnrollmentRequired`. |
| `POST` | `/api/v1/auth/register` | Public | Giữ tương thích ngược (tạo `TEAM` cá nhân như hiện tại hoặc map sang `register-organization` loại `TEAM`). |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Bổ sung các trường: `workspaceType`, `companyCode` (chỉ trả cho `OWNER`/`ADMIN`), `departmentId`, `departmentName`, `membershipStatus`, `voiceEnrollmentCompleted`. |

### 6.2. Quản lý Hồ sơ Giọng nói (Voice Enrollment)

| Method | Route | Quyền truy cập | Mô tả |
| --- | --- | --- | --- |
| `GET` | `/api/v1/users/me/voice-profile` | Bearer JWT (`ACTIVE` hoặc `PENDING` onboarding) | Xem trạng thái đã đăng ký giọng nói (`enrolled`, `embeddingModel`, `sampleDurationSeconds`, `updatedAt`). Không trả raw vector. |
| `POST` | `/api/v1/users/me/voice-profile` | Bearer JWT | Upload file audio mẫu (multipart `file`), chuẩn hóa audio, kiểm tra độ dài/RMS, gọi `speaker-embed`, lưu vào `user_voice_profiles`. Trả `422` kèm thông báo cụ thể nếu âm thanh quá ngắn, quá nhỏ hoặc nhiễu không đạt chuẩn. |
| `DELETE` | `/api/v1/users/me/voice-profile` | Bearer JWT | Xóa mẫu giọng nói hiện tại (cho phép thu lại mẫu mới). |

### 6.3. Quản trị Doanh nghiệp (Dành cho Admin doanh nghiệp)

Yêu cầu: Bearer JWT hợp lệ + `membershipStatus == 'ACTIVE'` + `role IN ('OWNER', 'ADMIN')`. Mọi thao tác bị khóa chặt vào `current_user.org_id`.

| Method | Route | Mô tả |
| --- | --- | --- |
| `GET` | `/api/v1/org` | Xem thông tin doanh nghiệp/team, `companyCode`, cấu hình duyệt thành viên & yêu cầu giọng nói. |
| `PATCH` | `/api/v1/org` | Cập nhật tên tổ chức, `requireMemberApproval`, `requireVoiceEnrollment`. |
| `POST` | `/api/v1/org/company-code/rotate` | Cấp lại `companyCode` mới (vô hiệu hóa mã cũ khi cần thu hồi quyền mời). |
| `GET` | `/api/v1/org/departments` | Liệt kê phòng ban kèm số lượng nhân viên. |
| `POST` | `/api/v1/org/departments` | Tạo phòng ban mới (`name`). |
| `PATCH` | `/api/v1/org/departments/{departmentId}` | Đổi tên phòng ban. |
| `DELETE` | `/api/v1/org/departments/{departmentId}` | Xóa phòng ban (chặn nếu còn nhân viên `ACTIVE` hoặc chuyển nhân viên về chưa phân phòng ban theo tham số). |
| `GET` | `/api/v1/org/members` | Liệt kê nhân viên theo filter `status` (`PENDING`, `ACTIVE`, `REMOVED`), `departmentId`, kèm trạng thái `voiceEnrolled`. |
| `POST` | `/api/v1/org/members/{userId}/approve` | Duyệt nhân viên từ `PENDING` → `ACTIVE`. |
| `PATCH` | `/api/v1/org/members/{userId}` | Đổi `departmentId` hoặc `role` (`HOST`, `PARTICIPANT`, `REVIEWER`, `ADMIN`) trong doanh nghiệp. |
| `DELETE` | `/api/v1/org/members/{userId}` | Xóa nhân viên khỏi doanh nghiệp (soft-delete membership `REMOVED`, xóa `user_voice_profiles`, thu hồi truy cập). |

### 6.4. Cập nhật Meeting Endpoints

- Toàn bộ `/api/v1/meetings/...` gắn `Depends(get_current_user)` và yêu cầu `membershipStatus == 'ACTIVE'` + `voiceEnrollmentCompleted == true` (nếu tổ chức bật bắt buộc).
- `POST /api/v1/meetings`: hỗ trợ `departmentId` và `visibility` (`ORG_ALL` | `DEPARTMENT` | `PRIVATE`).
- `GET /api/v1/meetings` và mọi route theo `{meetingId}`: lọc theo `organization_id` và quyền truy cập `department_id`/`visibility`.
- `GET /api/v1/meetings/{meetingId}/transcript` & `GET /api/v1/meetings/{meetingId}/speakers`: trả thêm `userId`, `displayName`, `identitySource`, `matchScore` cho từng speaker; bổ sung API gán tên thủ công tới `userId` trong cùng doanh nghiệp (`POST /api/v1/meetings/{meetingId}/speakers/{speakerLabel}/assign`).

---

## 7. Đặc tả Giao diện Người dùng (`apps/web/`)

1. **Trang Đăng ký (`/register`) chia 2 tab rõ ràng**:
   - **Tab "Đăng ký Doanh nghiệp / Team"**: Chọn loại (`Doanh nghiệp` hoặc `Teamwork tự do`), nhập tên tổ chức, thêm nhanh danh sách phòng ban (nếu chọn Doanh nghiệp), nhập thông tin tài khoản Admin → hiển thị màn hình chào mừng kèm **Mã doanh nghiệp** để copy gửi cho nhân viên.
   - **Tab "Tham gia bằng Mã doanh nghiệp"**: Nhập mã → gọi `/organizations/lookup` hiển thị tên công ty/team và dropdown chọn Phòng ban → điền email, họ tên, mật khẩu → chuyển ngay sang bước Thu mẫu giọng nói.
2. **Màn hình Onboarding Thu mẫu Giọng nói (`/onboarding/voice`)**:
   - Hiển thị 2–3 câu mẫu tiếng Việt dễ đọc, nút Ghi âm / Dừng, đồng hồ đếm thời gian (tối thiểu 8–15s), thanh mức âm lượng mic, nút nghe lại và nút "Xác nhận & Lưu giọng nói".
   - Nếu mẫu chưa đạt (quá ngắn hoặc quá nhỏ), hiển thị lỗi cụ thể để thu lại ngay.
3. **Trang Quản trị Doanh nghiệp (`/org/admin`)** (chỉ hiện với `OWNER`/`ADMIN`):
   - Thẻ hiển thị **Mã doanh nghiệp** (nút Copy + nút Tạo lại mã mới).
   - Tab **Phòng ban**: Thêm / sửa / xóa phòng ban.
   - Tab **Nhân viên**: Lọc theo phòng ban và trạng thái (`Chờ duyệt`, `Đang hoạt động`), hiển thị trạng thái đã thu giọng nói hay chưa, nút Duyệt, Đổi phòng ban/vai trò, và Xóa nhân viên (kèm hộp thoại xác nhận nêu rõ nhân viên bị thu hồi quyền truy cập & xóa dữ liệu giọng nói nhưng lịch sử biên bản cũ vẫn giữ).
4. **Trang chi tiết Cuộc họp**:
   - Khi tạo cuộc họp mới, cho phép chọn Phòng ban và Phạm vi xem.
   - Trong tab Transcript, phân biệt rõ nhãn tự nhận diện từ voiceprint (ví dụ badge `Tự nhận diện • 87%`) và cho phép Host chỉnh lại sang nhân viên khác trong doanh nghiệp nếu cần.

---

## 8. Kế hoạch Triển khai Theo Giai đoạn & Tiêu chí Nghiệm thu

| Giai đoạn | Phạm vi công việc | Kiểm chứng (Done When) |
| --- | --- | --- |
| **Phase 1: DB & Identity Core** | Migration `0006_enterprise_departments_voice.sql`; cập nhật `PostgresIdentityRepository` & `InMemoryIdentityRepository`; API đăng ký Doanh nghiệp/Team, tra cứu mã, đăng ký Nhân viên. | `pytest services/api/tests/` pass; đăng ký được 2 doanh nghiệp tách biệt, nhân viên vào đúng phòng ban qua `companyCode`. |
| **Phase 2: Quản trị Doanh nghiệp & Tenant Guard** | API CRUD phòng ban, duyệt/sửa/xóa nhân viên (soft-delete + xóa voiceprint); gắn auth + tenant/department guard cho toàn bộ `meetings` routes và `PostgresMeetingRepository`. | Test phân quyền cross-org và cross-department trả `403/404`; nhân viên bị xóa nhận `401/403` ngay ở request kế tiếp. |
| **Phase 3: Voice Enrollment & Worker Matching** | API `POST/GET/DELETE /users/me/voice-profile` nối `speaker-embed`; cập nhật worker speaker diarization so khớp vector với `user_voice_profiles` của doanh nghiệp. | Thu mẫu giọng nói thật lưu được vào `user_voice_profiles`; test pipeline với audio mẫu tự gán đúng `user_id` & `display_name` khi vượt ngưỡng, giữ `UNASSIGNED` khi dưới ngưỡng. |
| **Phase 4: Web UI & E2E** | UI đăng ký 2 luồng, trang thu mẫu giọng nói (mic + upload), trang Admin doanh nghiệp, cập nhật UI tạo/xem cuộc họp. | `pnpm typecheck`, `pnpm lint:web`, `pnpm build:web`, `ruff check` toàn repo pass; test E2E trên Docker Compose thành công. |

---

## 9. Quyết định đã chốt & Bước kiểm tra kỹ thuật trước Phase 1

### Quyết định thiết kế đã chốt

1. **Duyệt nhân viên mới (`ENTERPRISE`)**: Mặc định nhân viên tự đăng ký qua `companyCode` + chọn phòng ban sẽ ở trạng thái **`PENDING`** chờ Admin doanh nghiệp bấm duyệt mới chuyển sang `ACTIVE` (Admin vẫn có cấu hình `requireMemberApproval` nếu sau này muốn bật tự duyệt).
2. **Mẫu giọng nói cho Teamwork tự do (`TEAM`)**: Ở chế độ `TEAM`, thu mẫu giọng nói là **tùy chọn / khuyến nghị** (`requireVoiceEnrollment = false` mặc định), còn với `ENTERPRISE` là **bắt buộc** (`requireVoiceEnrollment = true` mặc định).
3. **Phạm vi mặc định của cuộc họp**: Mặc định khi tạo cuộc họp là **Toàn doanh nghiệp (`ORG_ALL`)**, cho phép chọn thu hẹp về `DEPARTMENT` (chỉ phòng ban) hoặc `PRIVATE` khi tạo cuộc họp.

### Kiểm tra kỹ thuật duy nhất trước khi viết `0006_enterprise_departments_voice.sql`

- Xác nhận chính xác số chiều vector đầu ra của `pyannote/wespeaker-voxceleb-resnet34-LM` trên `speaker-embed` (cùng thông số dùng cho cột `embedding vector(N)`).
