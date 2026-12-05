# Đặc tả Thiết kế: Mô hình 3 Vai trò (`ADMIN` / `MANAGER` / `MEMBER`), Admin Cấp phát Tài khoản & Đổi mật khẩu Nhân viên

> **Trạng thái:** Đã chốt yêu cầu nghiệp vụ — Sẵn sàng triển khai  
> **Liên quan:** [Đặc tả Doanh nghiệp, Phòng ban & Voice Enrollment](enterprise-department-voice-enrollment-spec.md), [Trò chuyện Nội bộ theo Phòng ban](department-chat-collaboration-spec.md), [Nghe & Kiểm định Mẫu Giọng nói](admin-voice-sample-qa-spec.md), [API contract](../04-api/api-contract.md), [Bảo mật & riêng tư](../06-security/security-privacy.md)

---

## 1. Mục tiêu & Quyết định Nghiệp vụ đã Chốt

Để hệ thống gọn gàng, chặt chẽ và sát quy trình vận hành thực tế của doanh nghiệp nội bộ, đặc tả này chốt 4 thay đổi cốt lõi so với mô hình cũ:

1. **Rút gọn hoàn thiện từ 5 vai trò xuống đúng 3 vai trò chính:**
   - Gộp/thay thế `OWNER`, `ADMIN`, `HOST`, `PARTICIPANT`, `REVIEWER` thành đúng **3 role rõ trách nhiệm**:
     - **`ADMIN`** (*Admin doanh nghiệp*)
     - **`MANAGER`** (*Quản lý* — Trưởng phòng / Quản lý dự án)
     - **`MEMBER`** (*Nhân viên*)
2. **Xóa hẳn trang tự tạo tài khoản công khai (`/register`) — Admin doanh nghiệp tự tạo tài khoản cho nhân viên:**
   - Gỡ bỏ hoàn toàn giao diện `/register` và đóng các API tự đăng ký công khai.
   - Mọi tài khoản nhân viên đều do **Admin doanh nghiệp** tạo trực tiếp trong `/org/admin` (gắn sẵn Họ tên, Email, Phòng ban, Vai trò và mật khẩu tạm) → tài khoản ở trạng thái `ACTIVE` ngay lập tức và tự động gia nhập kênh chat `# Chung` + kênh phòng ban tương ứng, **bỏ hẳn luồng mã mời `companyCode` và trạng thái chờ duyệt `PENDING`**.
3. **Phân quyền chặt chẽ — `MEMBER` không được tạo cuộc họp:**
   - Chỉ **`ADMIN`** và **`MANAGER`** mới được tạo cuộc họp, ghi âm, tải tệp media, chạy lại diarization, gán tên người nói, duyệt/chốt biên bản hoặc tạo Dự án mới.
   - **`MEMBER`** chỉ được xem/nghe lại các cuộc họp thuộc phạm vi của mình, hỏi đáp AI/RAG, cập nhật đầu việc được giao, thu/cập nhật mẫu giọng cá nhân và trò chuyện nội bộ.
4. **Cho phép nhân viên tự đổi mật khẩu (kèm đổi mật khẩu lần đầu khi nhận mật khẩu tạm):**
   - Nhân viên được chủ động đổi mật khẩu bất cứ lúc nào sau khi đăng nhập (xác thực bằng mật khẩu cũ).
   - Khi Admin tạo tài khoản mới hoặc đặt lại mật khẩu cho nhân viên, tài khoản được gắn cờ `must_change_password = true` để yêu cầu nhân viên đặt mật khẩu riêng ngay lần đăng nhập đầu tiên.

---

## 2. Ma trận Phân quyền 3 Vai trò (`ADMIN` / `MANAGER` / `MEMBER`)

| Chức năng / Nhóm tài nguyên | `ADMIN` (Admin doanh nghiệp) | `MANAGER` (Quản lý) | `MEMBER` (Nhân viên) |
| --- | :---: | :---: | :---: |
| **Trang Quản trị doanh nghiệp (`/org/admin`)** | Toàn quyền | Không | Không |
| Tạo / Sửa phòng ban, vai trò / Xóa tài khoản nhân viên | Có | Không | Không |
| Đặt lại mật khẩu tạm cho nhân viên | Có | Không | Không |
| Nghe mẫu giọng & Yêu cầu thu lại (`Admin Voice QA`) | Có | Không | Không |
| Cấu hình chính sách doanh nghiệp (yêu cầu mẫu giọng, `# Chung`) | Có | Không | Không |
| **Quản lý Dự án (`/projects`)** | Toàn quyền mọi dự án trong công ty | Tạo dự án mới; quản lý thành viên & cấu hình dự án mình quản lý | Chỉ xem & hỏi đáp RAG các dự án mình là thành viên |
| **Tạo cuộc họp mới (`/meetings/new`, `POST /meetings`)** | Có | Có | **Không (`403`)** |
| **Ghi âm trực tiếp / Tải file lên / Xử lý / Chạy lại Diarization** | Có | Có (cuộc họp được phép truy cập) | **Không (`403`)** |
| **Gán tên người nói / Gộp speaker / Duyệt chốt biên bản / Xóa họp** | Có | Có (cuộc họp do mình tạo hoặc thuộc dự án/phòng ban quản lý) | **Không (`403`)** |
| **Xem biên bản, nghe audio gốc, xuất file, hỏi đáp AI/RAG** | Mọi cuộc họp trong công ty | Cuộc họp `ORG_ALL`, phòng ban mình, dự án mình tham gia, hoặc do mình tạo | Cuộc họp `ORG_ALL`, phòng ban mình, hoặc dự án mình tham gia |
| **Cập nhật trạng thái Đầu việc (`Action Items`)** | Có | Có | Có (trên cuộc họp mình được xem) |
| **Danh bạ giọng nói (`Voice Directory` — `/api/v1/voice-directory/*`)** | Xem / Nghe / Thêm / Sửa / Xóa | Xem / Nghe / Thêm / Sửa / Xóa | **Không (`403`)** — chỉ dùng *"Giọng nói của tôi"* |
| **Hồ sơ giọng nói cá nhân (`Giọng nói của tôi` — `/api/v1/users/me/voice-profile`)** | Tự thu / Cập nhật / Xóa | Tự thu / Cập nhật / Xóa | Tự thu / Cập nhật / Xóa |
| **Trò chuyện nội bộ (`/chat`)** | Nhắn tin ở `# Chung` & **tất cả** kênh phòng ban | Đọc `# Chung` (nhắn nếu mở), nhắn ở kênh phòng ban của mình | Đọc `# Chung` (nhắn nếu mở), nhắn ở kênh phòng ban của mình |
| **Tự đổi mật khẩu cá nhân** | Có | Có | Có |

> **Lưu ý nhất quán với phân quyền cấp Dự án (`project_members`):** Cột `project_members.role` (`MANAGER`, `MEMBER`, `VIEWER`) vẫn giữ nguyên cho phạm vi nội bộ từng dự án — trong đó người có org role `MANAGER` hoặc `ADMIN` có thể tạo dự án và chỉ định bất kỳ `MANAGER`/`ADMIN` nào làm quản lý dự án.

---

## 3. Luồng Nghiệp vụ Chính

### 3.1. Khởi tạo Tài khoản Admin đầu tiên (Bootstrap — thay cho `/register`)
Vì trang `/register` công khai bị xóa hoàn toàn, cần đảm bảo hệ thống mới cài đặt (DB trống) luôn có tài khoản `ADMIN` đầu tiên để đăng nhập:
- Bổ sung cấu hình bootstrap trong `services/api/src/core/config.py` và `.env.example`:
  - `BOOTSTRAP_ORG_NAME` (mặc định: `"Doanh nghiệp mặc định"`)
  - `BOOTSTRAP_ADMIN_EMAIL` (mặc định trống trong môi trường prod; ví dụ `admin@company.local` ở môi trường dev)
  - `BOOTSTRAP_ADMIN_PASSWORD` (chỉ dùng lúc seed lần đầu, không bao giờ log ra console)
  - `BOOTSTRAP_ADMIN_NAME` (mặc định: `"Quản trị viên"`)
- Trong `lifespan` startup của API (`PostgresIdentityRepository.ensure_bootstrap_admin()`):
  - **Idempotent:** Chỉ chạy nếu trong DB chưa có bất kỳ bản ghi `ADMIN` nào thuộc `organization_memberships` (hoặc email bootstrap chưa tồn tại). Nếu đã có doanh nghiệp & Admin (như DB hiện tại đã có `admin@gmail.com`), bỏ qua hoàn toàn không ghi đè.

### 3.2. Admin tạo tài khoản nhân viên (`POST /api/v1/org/members`)
1. Tại `/org/admin`, Admin bấm **"+ Tạo tài khoản nhân viên"** và điền:
   - **Họ và tên** (`displayName`, bắt buộc, `2..120` ký tự)
   - **Email đăng nhập** (`email`, bắt buộc, duy nhất toàn hệ thống, tự chuẩn hóa chữ thường)
   - **Phòng ban** (`departmentId`, tùy chọn — bắt buộc chọn nếu doanh nghiệp có phòng ban và vai trò là `MEMBER`/`MANAGER`)
   - **Vai trò** (`role`: `MEMBER` mặc định, `MANAGER`, hoặc `ADMIN`)
   - **Mật khẩu tạm** (`temporaryPassword`, tùy chọn: nếu để trống, backend tự sinh ngẫu nhiên an toàn dài 12 ký tự gồm chữ hoa, chữ thường, số)
   - **Bắt đổi mật khẩu ở lần đăng nhập đầu** (`mustChangePassword`, mặc định `true`)
2. Backend thực hiện trong 1 transaction:
   - Kiểm tra email chưa tồn tại (`409 EMAIL_ALREADY_EXISTS`), kiểm tra `departmentId` thuộc đúng `organization_id` (`422 DEPARTMENT_NOT_FOUND`).
   - Tạo `users` với `password_hash = hash_password(temp_pwd)`, `must_change_password = request.must_change_password`.
   - Tạo `organization_memberships` với `status = 'ACTIVE'`, `role = request.role`, `approved_by = admin.id`, `approved_at = now()`.
   - Ghi `audit_events` (`MEMBER_CREATED`, payload gồm `createdUserId`, `email`, `role`, `departmentId` — **tuyệt đối không lưu mật khẩu vào audit log**).
   - Gọi hook `chat_service.on_member_approved(...)` để nhân viên tự động vào `# Chung` và nhóm phòng ban ngay lập tức.
3. Response `201 Created` trả về hồ sơ nhân viên kèm `temporaryPassword` **duy nhất 1 lần trong response tạo mới** để UI hiển thị hộp thoại "Sao chép thông tin đăng nhập" cho Admin bàn giao.

### 3.3. Admin đặt lại mật khẩu tạm (`POST /api/v1/org/members/{userId}/reset-password`)
- Khi nhân viên quên mật khẩu, Admin bấm **"Đặt lại mật khẩu"** trên hàng nhân viên trong `/org/admin`:
  - Admin có thể để hệ thống tự sinh mật khẩu tạm ngẫu nhiên hoặc tự nhập mật khẩu mới (`>= 8` ký tự).
  - Backend cập nhật `users.password_hash`, bật `must_change_password = true`, ghi `audit_events` (`MEMBER_PASSWORD_RESET`).
  - Trả về `temporaryPassword` 1 lần duy nhất để Admin gửi lại cho nhân viên.
  - Admin không tự dùng API này cho tài khoản đã `REMOVED` (`409 MEMBER_REMOVED`).

### 3.4. Nhân viên tự đổi mật khẩu (`POST /api/v1/auth/change-password`)
- Áp dụng cho **mọi tài khoản đã đăng nhập** (`ADMIN`, `MANAGER`, `MEMBER`) kể cả khi đang bị gắn cờ `must_change_password = true`:
  - Request: `{ currentPassword, newPassword }` (`newPassword` tối thiểu 8 ký tự, phải khác `currentPassword`).
  - Backend xác minh `verify_password(currentPassword, user.password_hash)` (sai → `400 INVALID_CURRENT_PASSWORD`).
  - Cập nhật `password_hash = hash_password(newPassword)`, đặt `must_change_password = false`, `password_changed_at = now()`, ghi `audit_events` (`PASSWORD_CHANGED`).
- **Luồng ép đổi mật khẩu lần đầu:**
  - Nếu `user.mustChangePassword === true`:
    - Các endpoint nghiệp vụ khác (`/meetings`, `/projects`, `/chat`) có thể kiểm tra trong `get_active_user` trả `403 PASSWORD_CHANGE_REQUIRED` (ngoại trừ `/auth/me`, `/auth/change-password`).
    - Frontend tự động chuyển hướng sang `/account/password` (hiển thị lời nhắc *"Đây là lần đăng nhập đầu tiên hoặc mật khẩu vừa được Quản trị viên cấp lại. Vui lòng đặt mật khẩu cá nhân mới."*). Đổi xong sẽ đi tiếp vào `/onboarding/voice` (nếu công ty yêu cầu mẫu giọng và chưa thu) hoặc `/meetings`.

---

## 4. Thiết kế Cơ sở dữ liệu (`0010_three_role_rbac_and_admin_provisioning.sql`)

```sql
-- 0010_three_role_rbac_and_admin_provisioning.sql
-- 1. Chuẩn hóa 5 role cũ về đúng 3 role: ADMIN, MANAGER, MEMBER
ALTER TABLE organization_memberships
    DROP CONSTRAINT IF EXISTS organization_memberships_role_check;

UPDATE organization_memberships
SET role = CASE
    WHEN role IN ('OWNER', 'ADMIN') THEN 'ADMIN'
    WHEN role = 'HOST' THEN 'MANAGER'
    ELSE 'MEMBER'
END
WHERE role NOT IN ('ADMIN', 'MANAGER', 'MEMBER');

ALTER TABLE organization_memberships
    ADD CONSTRAINT organization_memberships_role_check
    CHECK (role IN ('ADMIN', 'MANAGER', 'MEMBER'));

-- 2. Chuyển mọi tài khoản đang PENDING (nếu còn từ dữ liệu cũ) hoặc giữ nguyên an toàn
-- Lưu ý: không xóa cột company_code / require_member_approval để giữ tương thích migration cũ 0006.

-- 3. Bổ sung trường quản lý mật khẩu tạm & đổi mật khẩu cá nhân
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ;
```

> Đồng bộ tương tự trong hàm `PostgresMeetingRepository.initialize()` để database hiện tại trên Docker tự động áp dụng mà **không cần xóa volume dữ liệu**.

---

## 5. Thiết kế API Contract & Phân quyền Backend

### 5.1. Enum `UserRole` mới (`services/api/src/modules/identity/schemas.py` & `packages/contracts/src/auth.ts`)
```python
class UserRole(str, Enum):
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    MEMBER = "MEMBER"
```

### 5.2. Dependency Guards (`services/api/src/dependencies.py`)
- `get_active_user`: kiểm tra thêm `if current_user.must_change_password: raise 403 PASSWORD_CHANGE_REQUIRED`.
- `require_org_admin`: chỉ cho phép `current_user.role == UserRole.ADMIN`.
- **`require_meeting_manager`** *(mới)*: chỉ cho phép `current_user.role in {UserRole.ADMIN, UserRole.MANAGER}`; nếu là `MEMBER` trả `403 MANAGER_OR_ADMIN_REQUIRED` (*"Chỉ Quản lý hoặc Admin doanh nghiệp mới có quyền thực hiện thao tác này."*).
  - Gắn `Depends(require_meeting_manager)` vào các endpoint:
    - `POST /api/v1/meetings` (tạo cuộc họp)
    - `PATCH /api/v1/meetings/{id}`, `DELETE /api/v1/meetings/{id}`
    - `POST /api/v1/meetings/{id}/upload-session`, `POST /api/v1/meetings/{id}/upload-complete`, `POST /api/v1/meetings/{id}/process`
    - `POST /api/v1/meetings/{id}/recording/start`, `POST /api/v1/meetings/{id}/recording/stop`, `WS /api/v1/meetings/{id}/recording/stream`
    - `POST /api/v1/meetings/{id}/diarization/retry`, `POST /api/v1/meetings/{id}/speakers/merge`, `POST /api/v1/meetings/{id}/speakers/{label}/assign`, `POST /api/v1/meetings/{id}/review`
    - `POST /api/v1/projects` (tạo dự án mới)
    - `POST/PATCH/DELETE /api/v1/voice-directory/*` (quản lý danh bạ giọng nói)

### 5.3. Bảng Endpoints thay đổi

| Method & Path | Trạng thái | Quyền | Mô tả |
| --- | --- | --- | --- |
| `POST /api/v1/auth/register` | **Vô hiệu hóa (`403 REGISTRATION_DISABLED`)** | Public | Không cho tự tạo tài khoản từ bên ngoài. |
| `POST /api/v1/auth/register-organization` | **Vô hiệu hóa (`403 REGISTRATION_DISABLED`)** | Public | Không cho tự tạo tổ chức công khai. |
| `POST /api/v1/auth/register-member` | **Vô hiệu hóa (`403 REGISTRATION_DISABLED`)** | Public | Thay thế bằng `POST /api/v1/org/members`. |
| `GET /api/v1/organizations/lookup` | **Vô hiệu hóa (`403 REGISTRATION_DISABLED`)** | Public | Không lộ danh sách phòng ban qua mã công ty công khai. |
| `POST /api/v1/auth/change-password` | **Thêm mới** | `get_current_user` (chỉ cần đăng nhập & chưa `REMOVED`) | Nhân viên tự đổi mật khẩu (`{ currentPassword, newPassword }`). |
| `POST /api/v1/org/members` | **Thêm mới** | `require_org_admin` | Admin tạo tài khoản nhân viên mới, trả về `member` + `temporaryPassword` (1 lần). |
| `POST /api/v1/org/members/{userId}/reset-password` | **Thêm mới** | `require_org_admin` | Admin cấp lại mật khẩu tạm mới + bật `mustChangePassword = true`. |
| `GET /api/v1/auth/me` | Mở rộng | `get_current_user` | Bổ sung trường `mustChangePassword: boolean`. |

---

## 6. Thiết kế Giao diện Frontend (`apps/web/`)

1. **Xóa trang `/register` & gỡ mọi link đăng ký công khai:**
   - Xóa thư mục `apps/web/src/app/register/`.
   - Trên `/login`: bỏ link *"Chưa có tài khoản? Đăng ký ngay"*, thay bằng dòng hướng dẫn ngắn: *"Tài khoản được cấp bởi Quản trị viên doanh nghiệp. Liên hệ Admin nếu bạn chưa có tài khoản hoặc quên mật khẩu."*
   - Trên trang chủ `/` (nếu có CTA đăng ký): chỉ giữ nút **Đăng nhập**.
2. **Nâng cấp `/org/admin` (Trang Quản trị Doanh nghiệp):**
   - **Bỏ** card *Mã doanh nghiệp (`companyCode`)* và công tắc *Duyệt thành viên mới (`PENDING`)* vì Admin là người tạo tài khoản trực tiếp.
   - **Thêm nút nổi bật `+ Tạo tài khoản nhân viên`** mở modal gồm: Họ tên, Email, Phòng ban, Vai trò (**Admin doanh nghiệp / Quản lý / Nhân viên**), Mật khẩu tạm (có nút *Tạo ngẫu nhiên* hoặc nhập tay), checkbox *Yêu cầu đổi mật khẩu ở lần đăng nhập đầu*.
   - **Modal bàn giao thông tin (1 lần):** Sau khi tạo thành công hoặc bấm **"Đặt lại mật khẩu"**, hiện Email + Mật khẩu tạm kèm nút **Sao chép** và cảnh báo mật khẩu chỉ hiển thị 1 lần.
   - **Dropdown Vai trò** chỉ còn đúng 3 lựa chọn gọn gàng:
     - `Admin doanh nghiệp` (`ADMIN`)
     - `Quản lý` (`MANAGER`)
     - `Nhân viên` (`MEMBER`)
   - Thêm nút **"Đặt lại mật khẩu"** cạnh nút Xóa ở từng dòng nhân viên.
3. **Trang Đổi mật khẩu (`/account/password`) & Guard tự động:**
   - Tạo trang `/account/password` với form: Mật khẩu hiện tại, Mật khẩu mới (tối thiểu 8 ký tự), Xác nhận mật khẩu mới.
   - Gắn nút **"Đổi mật khẩu"** (icon `KeyRound`) ở phần chân Sidebar (`AppShell.tsx`) cho mọi tài khoản (`ADMIN`, `MANAGER`, `MEMBER`).
   - Tại `meetings/layout.tsx`, `chat/layout.tsx`, `projects/layout.tsx`: nếu `user.mustChangePassword === true`, tự động điều hướng về `/account/password` trước khi cho vào các màn hình chính.
4. **Ẩn thao tác bị cấm đối với `MEMBER`:**
   - `AppShell.tsx`: chỉ hiện nút **"Cuộc họp mới"** khi `user.role === "ADMIN" || user.role === "MANAGER"`, đồng thời hiển thị nhãn **"Giọng nói của tôi"** (thay cho *"Danh bạ giọng nói"*) đối với `MEMBER`.
   - `/onboarding/voice`: đối với `MEMBER`, ẩn hẳn tab **Danh bạ người nói** và không gọi `GET /api/v1/voice-directory`; chỉ hiển thị phần **Giọng nói của tôi** để thu/cập nhật/xóa mẫu giọng cá nhân.
   - `/meetings/new`: nếu `user.role === "MEMBER"`, hiển thị thông báo không đủ quyền kèm nút quay lại `/meetings`.
   - `/projects`: chỉ hiện nút **"Tạo dự án mới"** với `ADMIN` và `MANAGER`.
   - `MeetingWorkspace` / `MeetingHeader` / `TranscriptView`: ẩn các nút ghi âm, tải file, chạy lại phân tách người nói, gán/gộp speaker, lưu vào Danh bạ giọng nói, duyệt chốt biên bản, xóa cuộc họp khi `user.role === "MEMBER"`.

---

## 7. Bảo mật, Kiểm toán & Ma trận Kiểm thử Nghiệm thu

### 7.1. Bảo mật & Kiểm toán
- Mật khẩu tạm **chỉ trả về 1 lần** trong HTTP response của `POST /org/members` và `POST /org/members/{id}/reset-password`, không lưu plaintext trong DB, không ghi vào `audit_events` hay log server.
- Tự động từ chối nếu Admin hạ cấp hoặc xóa `ADMIN` duy nhất còn lại của doanh nghiệp (`LAST_ADMIN_CANNOT_BE_DEMOTED` / `LAST_ADMIN_CANNOT_BE_REMOVED`).
- Mọi endpoint ghi dữ liệu cuộc họp đều kiểm tra quyền ở **backend** (`require_meeting_manager`), không chỉ ẩn nút ở frontend.

### 7.2. Kịch bản Kiểm thử Bắt buộc (API + Frontend)
1. **Đóng đăng ký công khai:** Gọi `POST /auth/register`, `POST /auth/register-organization`, `POST /auth/register-member`, `GET /organizations/lookup` đều trả `403 REGISTRATION_DISABLED`.
2. **Migration 3 role:** Kiểm tra dữ liệu cũ (`OWNER`, `HOST`, `PARTICIPANT`, `REVIEWER`) được quy đổi chuẩn về `ADMIN`, `MANAGER`, `MEMBER`; mọi role lạ ngoài 3 giá trị này bị reject `422`.
3. **Admin cấp phát tài khoản & đồng bộ Chat:** Admin gọi `POST /org/members` tạo `MANAGER` và `MEMBER` → tài khoản `ACTIVE` ngay, nhận `temporaryPassword`, vào thẳng `# Chung` + kênh phòng ban, ghi `audit_events` (`MEMBER_CREATED`).
4. **Ép đổi mật khẩu lần đầu & Tự đổi mật khẩu:**
   - Nhân viên vừa được tạo (`mustChangePassword = true`) đăng nhập → gọi `/meetings` trả `403 PASSWORD_CHANGE_REQUIRED`.
   - Gọi `POST /auth/change-password` với mật khẩu cũ sai → `400`; với mật khẩu mới hợp lệ → `200`, `mustChangePassword` về `false`, đăng nhập lại bằng mật khẩu mới thành công và mật khẩu tạm cũ hết hiệu lực.
   - Admin gọi `POST /org/members/{id}/reset-password` → cấp mật khẩu tạm mới, `mustChangePassword` bật lại `true`.
5. **Chặn `MEMBER` tạo/sửa/xóa cuộc họp, tạo Dự án & truy cập Danh bạ giọng nói:**
   - `MEMBER` gọi `POST /api/v1/meetings`, `POST /api/v1/meetings/{id}/upload-session`, `POST /api/v1/meetings/{id}/review`, `DELETE /api/v1/meetings/{id}`, `POST /api/v1/projects`, `GET/POST/PATCH/DELETE /api/v1/voice-directory*` → tất cả đều trả `403 MANAGER_OR_ADMIN_REQUIRED`.
   - `MEMBER` vẫn truy cập bình thường `GET/POST/DELETE /api/v1/users/me/voice-profile` (*"Giọng nói của tôi"*).
   - `MANAGER` và `ADMIN` thực hiện các thao tác trên → `200/201` bình thường.
   - `MANAGER` gọi vào `/api/v1/org/*` → vẫn bị chặn `403 ORG_ADMIN_REQUIRED`.
6. **Cập nhật bộ test cũ:** Cập nhật fixture tạo user/tổ chức trong các file `services/api/tests/` (dùng helper repository / bootstrap admin + `POST /api/v1/org/members`) để toàn bộ `pytest`, `ruff`, `pnpm typecheck`, `pnpm lint:web`, `pnpm build:web` pass 100%.
