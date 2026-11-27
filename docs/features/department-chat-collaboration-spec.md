# Đặc tả Thiết kế: Trò chuyện Nội bộ theo Phòng ban & Doanh nghiệp (Department & Org Chat)

> **Trạng thái:** Đã chốt thiết kế — Đang triển khai **Phase 1** (Chat nội bộ Doanh nghiệp & Phòng ban realtime)  
> **Liên quan:** [Đặc tả Doanh nghiệp, Phòng ban & Voice Enrollment](enterprise-department-voice-enrollment-spec.md), [Nhận diện Giọng nói Realtime](realtime-voiceprint-identification-plan.md), [Mô hình domain](../03-domain/domain-model.md), [API contract](../04-api/api-contract.md), [Mô hình dữ liệu](../05-data/data-model.md), [Bảo mật & riêng tư](../06-security/security-privacy.md)

---

## 1. Mục tiêu & Giá trị Nghiệp vụ

### 1.1. Bài toán giải quyết
Hiện tại hệ thống đã có đầy đủ cấu trúc **Doanh nghiệp (`ENTERPRISE`) / Team (`TEAM`) → Phòng ban (`departments`) → Nhân viên (`organization_memberships`)** cùng luồng duyệt thành viên và nhận diện giọng nói trong cuộc họp. Tuy nhiên, sau khi cuộc họp kết thúc hoặc trước khi họp, nhân viên trong cùng phòng ban / cùng doanh nghiệp chưa có không gian trao đổi tập trung ngay trên nền tảng.

Tính năng **Trò chuyện Nội bộ theo Phòng ban & Doanh nghiệp** giải quyết hai mục tiêu:
1. **Tự động hóa nhóm chat theo cơ cấu tổ chức:**
   - Khi doanh nghiệp được tạo, hệ thống tự khởi tạo **1 Nhóm chung toàn doanh nghiệp (`# Chung`)** và **1 Nhóm riêng cho từng phòng ban**.
   - Khi nhân viên đăng ký tài khoản (chọn phòng ban) và được **Admin doanh nghiệp duyệt (`PENDING → ACTIVE`)**, tài khoản đó **tự động tham gia** nhóm phòng ban đã chọn và nhóm chung của doanh nghiệp — không cần mời thủ công.
2. **Gắn chặt trò chuyện với Cuộc họp & Trợ lý AI (Khác biệt so với app chat thông thường):**
   - Tự động gửi **thẻ Biên bản & Action Items** sau khi cuộc họp kết thúc vào đúng kênh phòng ban hoặc kênh chung.
   - Cho phép gõ **`@AI`** trực tiếp trong nhóm chat để hỏi đáp RAG dựa trên các cuộc họp thuộc phạm vi phòng ban/doanh nghiệp đó.
   - Bắt đầu cuộc họp mới cho phòng ban hoặc đẩy nhanh 1 câu thoại / đầu việc từ biên bản vào khung chat để thảo luận.

### 1.2. Đối chiếu Hiện trạng Codebase

| Thành phần | Hiện trạng trong repository | Phần cần bổ sung |
| --- | --- | --- |
| **Tổ chức & Nhân sự** (`0006_enterprise_departments_voice.sql`, `org_admin.py`) | Đã có `organizations`, `departments`, `organization_memberships` (`PENDING`/`ACTIVE`/`REMOVED`, `department_id`, `role`), `approve_member`, `update_member`, `remove_member`. | Tự tạo/cập nhật/lưu trữ kênh chat trong cùng transaction khi tạo org, tạo/sửa/xóa phòng ban, duyệt/chuyển phòng/xóa nhân viên. |
| **Realtime Transport** (`recording_stream.py`, Redis `redis://redis:6379/0`) | Đã có FastAPI WebSocket và Redis đang chạy sẵn trong `docker-compose.yml`. | Thêm WebSocket chat `/api/v1/chat/ws` dùng **Redis Pub/Sub** để phát tin nhắn realtime, trạng thái đọc và thu hồi phiên ngay khi xóa nhân viên. |
| **AI & Cuộc họp** (`modules/rag/service.py`, `services/worker/src/pipelines/runner.py`) | Đã có `RagService`, `meetings.visibility` (`ORG_ALL`/`DEPARTMENT`/`PRIVATE`), worker trích xuất tóm tắt + action items. | Thêm hook worker tự đăng `MEETING_CARD` vào kênh phù hợp và mở rộng RAG truy vấn theo danh sách cuộc họp thuộc phạm vi kênh. |
| **Frontend** (`apps/web/src/components/layout/AppShell.tsx`) | Đã có sidebar điều hướng, `AuthContext`, trang `/meetings`, `/org/admin`, `/onboarding/voice`. | Thêm mục **Trò chuyện** (kèm badge số tin chưa đọc), trang `/chat`, và cấu hình kênh trong `/org/admin`. |

---

## 2. Kiến trúc Nghiệp vụ & Quy tắc Phân quyền

### 2.1. Phân loại Kênh Trò chuyện (`channel_type`)

| Loại kênh | Phạm vi hiển thị | Khởi tạo & Vòng đời |
| --- | --- | --- |
| **`ORG_GENERAL`** (Nhóm chung doanh nghiệp / team) | Mọi thành viên `ACTIVE` trong `organization_id`. | Tự tạo 1 kênh duy nhất khi tạo `organizations` (tên mặc định: `Chung - <Tên doanh nghiệp>` hoặc `# Chung`). Không được xóa. |
| **`DEPARTMENT`** (Nhóm phòng ban) | Thành viên `ACTIVE` có `membership.department_id = channel.department_id` và `OWNER`/`ADMIN` của doanh nghiệp. | Tự tạo khi tạo `departments`. Đổi tên phòng ban → tự đổi tên kênh. Xóa phòng ban → `archived_at = now()` (chỉ đọc với Admin, giữ lịch sử). |
| **`CUSTOM_GROUP`** *(Phase 3)* | Các thành viên được mời trong cùng `organization_id` (nhóm dự án liên phòng ban). | Thành viên hoặc Admin tự tạo; quản lý qua bảng `chat_channel_members`. |
| **`DIRECT`** *(Phase 3)* | Nhắn tin 1-1 giữa 2 thành viên `ACTIVE` cùng `organization_id`. | Tạo lười (lazy create) khi bắt đầu nhắn 1-1. |

### 2.2. Nguyên tắc "Nguồn chân lý duy nhất" cho Kênh Hệ thống
Với hai loại kênh hệ thống (`ORG_GENERAL` và `DEPARTMENT`), **không lưu bản sao danh sách thành viên riêng dễ bị lệch dữ liệu**:
- Quyền truy cập kênh được xác định trực tiếp bằng truy vấn ghép với `organization_memberships`:
  - `ORG_GENERAL`: `m.organization_id = c.organization_id AND m.status = 'ACTIVE'`.
  - `DEPARTMENT`: `m.organization_id = c.organization_id AND m.status = 'ACTIVE' AND (m.department_id = c.department_id OR m.role IN ('OWNER', 'ADMIN'))`.
- Lợi ích: Mọi thay đổi ở trang quản trị nhân sự (`/org/admin`) lập tức phản ánh chính xác 100% vào quyền đọc/ghi kênh chat mà không lo bug đồng bộ trễ.

### 2.3. Ma trận Trạng thái Tài khoản & Vòng đời Đồng bộ

| Sự kiện / Trạng thái | Hành vi đối với Kênh Trò chuyện |
| --- | --- |
| **Nhân viên mới đăng ký (`PENDING`)** | Bị chặn hoàn toàn (`403 MEMBERSHIP_PENDING`). Chưa thấy danh sách kênh, không mở được WebSocket. |
| **Admin duyệt thành viên (`approve_member`)** | Nhân viên chuyển sang `ACTIVE` → tự động vào `# Chung` và kênh `DEPARTMENT` tương ứng. Hệ thống chèn 1 tin nhắn `SYSTEM`: *"{displayName} đã tham gia phòng {departmentName}."* và đẩy event realtime tới kênh. |
| **Nhân viên `ACTIVE` chưa hoàn tất Voice Enrollment** *(nếu doanh nghiệp bật `require_voice_enrollment = true`)* | Giữ đồng nhất với `get_active_user` hiện tại: trả `403 VOICE_ENROLLMENT_REQUIRED` cho đến khi hoàn tất thu mẫu giọng nói (~8 giây) tại `/onboarding/voice`. |
| **Admin đổi phòng ban nhân viên (`update_member`)** | Quyền chuyển tức thì từ kênh phòng cũ sang kênh phòng mới. API phát lệnh Redis `membership.updated` → đóng subscription kênh cũ, subscribe kênh mới trên WebSocket đang mở; ghi tin `SYSTEM` ở kênh mới. |
| **Admin xóa nhân viên (`remove_member`)** | Membership thành `REMOVED` → API phát lệnh Redis `membership.revoked` → đóng ngay mọi kết nối WebSocket của user đó (`code = 4403`). Tin nhắn cũ trong kênh vẫn giữ nguyên tên hiển thị để bảo toàn ngữ cảnh lịch sử. |
| **Admin tạo phòng ban mới (`create_department`)** | Tự động tạo 1 bản ghi `chat_channels` (`type = 'DEPARTMENT'`, `department_id = new_dept.id`) trong cùng transaction. |
| **Admin xóa phòng ban (`delete_department`)** | Không xóa cứng tin nhắn; gán `chat_channels.archived_at = now()`. Nhân viên bị gỡ khỏi phòng không còn thấy kênh; Admin có thể xem lại ở mục "Kênh đã lưu trữ" (chỉ đọc). |
| **Workspace loại `TEAM`** | Hoạt động y hệt trên cùng schema: mọi thành viên `TEAM` đều tự động vào `# Chung` (`ORG_GENERAL`); nếu team có tạo phòng ban/nhóm nhỏ thì vẫn có kênh `DEPARTMENT`. |

### 2.4. Quyền Gửi tin & Quản trị Kênh
- **Chế độ Thông báo (`is_announcement_only`)**:
  - **Kênh Chung (`ORG_GENERAL`)**: Mặc định **`true`** ngay từ đầu — chỉ `OWNER`/`ADMIN` doanh nghiệp được gửi tin nhắn thông báo, nhân viên đọc và theo dõi; Admin có thể tắt `is_announcement_only = false` nếu muốn mở thảo luận toàn công ty.
  - **Kênh Phòng ban (`DEPARTMENT`)**: Mặc định **`false`** — mọi thành viên `ACTIVE` trong phòng ban và `OWNER`/`ADMIN` doanh nghiệp đều nhắn tin trao đổi bình thường.
- **Tự động đăng Biên bản cuộc họp (`auto_post_meeting_summary`)**:
  - Mặc định `true` trên cả `# Chung` và kênh `DEPARTMENT`; Admin có thể tắt riêng cho từng kênh trong `/org/admin` hoặc cài đặt kênh.
- **Xóa / Thu hồi tin nhắn**:
  - Người gửi có thể thu hồi tin nhắn của chính mình (soft-delete: `deleted_at = now()`, nội dung hiển thị *"Tin nhắn đã được thu hồi"*).
  - `OWNER`/`ADMIN` doanh nghiệp có thể thu hồi tin nhắn bất kỳ trong doanh nghiệp mình (ghi `audit_events` loại `CHAT_MESSAGE_DELETED`).

---

## 3. Tích hợp Chặt với Cuộc họp & Trợ lý AI (Phase 2)

### 3.1. Tự động đăng Thẻ Biên bản sau khi Họp xong (`MEETING_CARD`)
Khi worker hoàn tất giai đoạn `INTELLIGENCE` (trạng thái cuộc họp đạt `VERIFIED_READY`):
1. Xác định kênh đích dựa trên `meetings.visibility`:
   - `DEPARTMENT` (có `department_id`) → kênh `DEPARTMENT` tương ứng (nếu `auto_post_meeting_summary = true` và chưa lưu trữ).
   - `ORG_ALL` → kênh `ORG_GENERAL` (nếu `auto_post_meeting_summary = true`).
   - `PRIVATE` → **không bao giờ** tự động đăng lên kênh chung hay kênh phòng ban.
2. Tạo bản ghi `chat_messages` với `message_type = 'MEETING_CARD'`, `sender_user_id = NULL` (Bot Trợ lý họp) và `metadata_json`:
   ```json
   {
     "meetingId": "uuid",
     "title": "Họp triển khai Sprint 3",
     "anchorDatetime": "2026-11-27T09:00:00Z",
     "speakerNames": ["văn tài", "gia linh"],
     "summaryHighlights": ["Chốt kiến trúc chat phòng ban...", "Hoàn thiện UI trước thứ Sáu."],
     "actionItemCount": 3,
     "decisionCount": 2
   }
   ```
3. Đẩy sự kiện `message.created` qua Redis Pub/Sub `chat:channel:{channel_id}` để toàn bộ thành viên trong kênh nhận thẻ ngay lập tức.

### 3.2. Hỏi đáp `@AI` theo Phạm vi Kênh (`AI_ANSWER`)
Khi thành viên gửi tin nhắn bắt đầu bằng `@AI ` (không phân biệt hoa thường):
1. Tin nhắn câu hỏi của nhân viên được lưu và phát realtime bình thường (`message_type = 'TEXT'`).
2. API kiểm tra giới hạn tần suất (rate limit: tối đa **10 câu `@AI` / kênh / 5 phút** để bảo vệ quota LLM).
3. Xác định tập `meeting_ids` được phép truy vấn RAG (**nghiêm ngặt chống rò rỉ dữ liệu**):
   - Ở kênh `DEPARTMENT` (thuộc `dept_id`): chỉ lấy các cuộc họp thuộc cùng `organization_id` có `(visibility = 'DEPARTMENT' AND department_id = dept_id) OR visibility = 'ORG_ALL'`.
   - Ở kênh `ORG_GENERAL`: **chỉ** lấy các cuộc họp thuộc cùng `organization_id` có `visibility = 'ORG_ALL'` (tuyệt đối không lộ nội dung cuộc họp `DEPARTMENT` hay `PRIVATE`).
4. Gọi `RagService` trên tập `meeting_ids` đã lọc; lưu câu trả lời dưới dạng `message_type = 'AI_ANSWER'`, `reply_to_message_id = question.id`, `metadata_json` chứa danh sách `citations` (`meetingId`, `meetingTitle`, `sourceId`, `startTime`, `quote`) để người dùng bấm nhảy thẳng tới đúng giây trong cuộc họp.

### 3.3. Liên kết Hai chiều giữa Khung Chat và Màn hình Cuộc họp
- **Từ Khung Chat → Cuộc họp:** Nút **"Tạo cuộc họp cho phòng này"** trên header kênh `DEPARTMENT` điều hướng tới `/meetings/new?departmentId={deptId}&visibility=DEPARTMENT` (tự điền sẵn phòng ban và phạm vi hiển thị).
- **Từ Cuộc họp → Khung Chat:** Tại tab *Bản ghi* (`TranscriptView`) và tab *Đầu việc* (`ActionItemsView`), nút **"Thảo luận trong nhóm"** cho phép chọn kênh hợp lệ (`# Chung` hoặc kênh phòng ban gắn với cuộc họp) để gửi 1 thẻ trích dẫn (`UTTERANCE_QUOTE` hoặc `ACTION_ITEM_CARD`) kèm ghi chú của người gửi.

---

## 4. Thiết kế Cơ sở dữ liệu (`0007_department_chat_channels.sql`)

```text
organizations (id, ...)
  ├──< chat_channels (id, organization_id, channel_type, department_id, name, is_announcement_only, auto_post_meeting_summary, archived_at, ...)
  │      ├──< chat_messages (id, channel_id, organization_id, sender_user_id, message_type, content, metadata_json, reply_to_message_id, deleted_at, created_at)
  │      └──< chat_read_states (channel_id, user_id, last_read_message_id, last_read_at)
  └──< departments (id, organization_id, name, ...)
```

### 4.1. Đặc tả Bảng & Chỉ mục (SQL Migration Dự kiến)

```sql
-- 0007_department_chat_channels.sql

CREATE TABLE IF NOT EXISTS chat_channels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    channel_type TEXT NOT NULL CHECK (channel_type IN ('ORG_GENERAL', 'DEPARTMENT', 'CUSTOM_GROUP', 'DIRECT')),
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    description TEXT,
    is_announcement_only BOOLEAN NOT NULL DEFAULT FALSE,
    auto_post_meeting_summary BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_chat_channel_department_binding CHECK (
        (channel_type = 'ORG_GENERAL' AND department_id IS NULL)
        OR (channel_type = 'DEPARTMENT' AND (department_id IS NOT NULL OR archived_at IS NOT NULL))
        OR (channel_type IN ('CUSTOM_GROUP', 'DIRECT'))
    )
);

-- Mỗi doanh nghiệp có duy nhất 1 kênh ORG_GENERAL đang hoạt động
CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_org_general
    ON chat_channels (organization_id)
    WHERE channel_type = 'ORG_GENERAL' AND archived_at IS NULL;

-- Mỗi phòng ban có duy nhất 1 kênh DEPARTMENT đang hoạt động
CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_department
    ON chat_channels (department_id)
    WHERE channel_type = 'DEPARTMENT' AND department_id IS NOT NULL AND archived_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_chat_channels_org_active
    ON chat_channels (organization_id, channel_type)
    WHERE archived_at IS NULL;

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sender_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    message_type TEXT NOT NULL DEFAULT 'TEXT'
        CHECK (message_type IN ('TEXT', 'SYSTEM', 'MEETING_CARD', 'AI_ANSWER', 'UTTERANCE_QUOTE', 'ACTION_ITEM_CARD')),
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    reply_to_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL,
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ,
    deleted_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Cursor pagination tải lịch sử tin nhắn cực nhanh (mới nhất trước)
CREATE INDEX IF NOT EXISTS idx_chat_messages_channel_timeline
    ON chat_messages (channel_id, created_at DESC, id DESC);

-- Đếm số tin chưa đọc & tìm kiếm theo doanh nghiệp
CREATE INDEX IF NOT EXISTS idx_chat_messages_org_created
    ON chat_messages (organization_id, created_at DESC);

CREATE TABLE IF NOT EXISTS chat_read_states (
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_read_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL,
    last_read_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (channel_id, user_id)
);

-- Backfill tự động cho các doanh nghiệp và phòng ban đã tồn tại trước migration 0007
INSERT INTO chat_channels (organization_id, channel_type, name)
SELECT o.id, 'ORG_GENERAL', 'Chung'
FROM organizations o
WHERE NOT EXISTS (
    SELECT 1 FROM chat_channels c
    WHERE c.organization_id = o.id AND c.channel_type = 'ORG_GENERAL' AND c.archived_at IS NULL
);

INSERT INTO chat_channels (organization_id, channel_type, department_id, name)
SELECT d.organization_id, 'DEPARTMENT', d.id, d.name
FROM departments d
WHERE NOT EXISTS (
    SELECT 1 FROM chat_channels c
    WHERE c.department_id = d.id AND c.channel_type = 'DEPARTMENT' AND c.archived_at IS NULL
);
```

> **Ghi chú mở rộng Phase 3:** Khi triển khai `CUSTOM_GROUP` hoặc `DIRECT`, chỉ cần bổ sung thêm bảng `chat_channel_members (channel_id, user_id, member_role, joined_at)` mà không phải thay đổi cấu trúc 3 bảng cốt lõi ở trên.

---

## 5. Thiết kế API Contract & Giao thức Realtime

Tất cả các REST API yêu cầu `Depends(get_active_user)` (đã xác thực JWT, `membership_status = ACTIVE`, và hoàn tất voice enrollment nếu doanh nghiệp bắt buộc).

### 5.1. REST Endpoints (`/api/v1/chat/...`)

| Method & Path | Quyền | Mô tả |
| --- | --- | --- |
| `GET /api/v1/chat/channels` | `ACTIVE` | Trả về danh sách kênh người dùng được phép truy cập trong cùng `organization_id` (gồm `# Chung`, kênh phòng ban của user, và tất cả kênh phòng ban nếu user là `OWNER`/`ADMIN`), kèm `unreadCount`, `lastMessagePreview`, `memberCount`. |
| `PATCH /api/v1/chat/channels/{channelId}` | `OWNER`/`ADMIN` | Cập nhật `description`, `isAnnouncementOnly`, `autoPostMeetingSummary`. |
| `GET /api/v1/chat/channels/{channelId}/members` | Thành viên kênh | Danh sách thành viên `ACTIVE` trong kênh (`userId`, `displayName`, `role`, `departmentName`, `voiceEnrollmentCompleted`, `isOnline`). |
| `GET /api/v1/chat/channels/{channelId}/messages` | Thành viên kênh | Lấy lịch sử tin nhắn theo cursor (`?before=<iso_or_uuid>&limit=50&q=<keyword>`), trả về `{ items, nextCursor, hasMore }`. |
| `POST /api/v1/chat/channels/{channelId}/messages` | Thành viên kênh *(kiểm tra `isAnnouncementOnly`)* | Gửi tin nhắn mới (`{ content, replyToMessageId? }`, tối đa `4000` ký tự). Nếu bắt đầu bằng `@AI ` (Phase 2), trả `201` tin nhắn người dùng ngay và chạy nền sinh `AI_ANSWER` phát qua WebSocket. |
| `DELETE /api/v1/chat/channels/{channelId}/messages/{messageId}` | Người gửi hoặc `OWNER`/`ADMIN` | Thu hồi tin nhắn (soft-delete) và phát `message.deleted` tới toàn kênh. |
| `POST /api/v1/chat/channels/{channelId}/read` | Thành viên kênh | Cập nhật `chat_read_states` (`{ lastReadMessageId }`) và trả về `unreadCount = 0`. |
| `POST /api/v1/chat/channels/{channelId}/share-meeting-item` *(Phase 2)* | Thành viên kênh + quyền xem cuộc họp | Chia sẻ `UTTERANCE_QUOTE` hoặc `ACTION_ITEM_CARD` từ cuộc họp hợp lệ vào kênh. |

### 5.2. WebSocket Realtime & Redis Pub/Sub

**Endpoint:** `WS /api/v1/chat/ws`
- **Xác thực:** Kiểm tra `Origin` nằm trong `settings.web_origins`. Client gửi frame mở đầu `{ "type": "auth", "token": "<JWT>" }` trong vòng 5 giây (tránh lộ JWT dài hạn trên access log URL; có thể hỗ trợ fallback `?token=` tương tự SSE nếu cần). Server xác thực `get_active_user` từ DB, lấy danh sách `allowed_channel_ids` của user và đăng ký Redis Pub/Sub.
- **Kênh Redis Pub/Sub:**
  - `chat:channel:{channel_id}`: phát các sự kiện trong kênh (`message.created`, `message.deleted`, `channel.updated`, `typing.started`).
  - `chat:user:{user_id}`: phát sự kiện điều khiển phiên riêng của user (`membership.updated` khi đổi phòng ban → server tự đổi subscription; `membership.revoked` khi bị Admin xóa → đóng WS ngay với `code = 4403`).
- **Heartbeat & Reconnect:**
  - Client gửi `{ "type": "ping" }` mỗi 25s, server đáp `{ "type": "pong" }`.
  - Khi rớt mạng và kết nối lại, client gọi `GET /api/v1/chat/channels` và `GET /messages?after=<lastId>` để bù các tin nhắn bị lỡ trong khoảng mất kết nối (không mất tin).

**Danh sách Event Server → Client:**

```json
{ "eventType": "chat.ready", "payload": { "userId": "...", "channelIds": ["..."] } }
{ "eventType": "message.created", "payload": { "channelId": "...", "message": { ... } } }
{ "eventType": "message.deleted", "payload": { "channelId": "...", "messageId": "..." } }
{ "eventType": "channel.updated", "payload": { "channel": { ... } } }
{ "eventType": "typing.started", "payload": { "channelId": "...", "userId": "...", "displayName": "gia linh" } }
{ "eventType": "membership.revoked", "payload": { "reason": "ACCOUNT_REMOVED" } }
```

---

## 6. Thiết kế Giao diện Frontend (`apps/web/`)

### 6.1. Điều hướng & Cấu trúc Trang
- **Sidebar (`AppShell.tsx`):** Thêm mục **Trò chuyện** (`/chat`) nằm cạnh **Cuộc họp** (`/meetings`), hiển thị badge đỏ tổng số tin nhắn chưa đọc (`totalUnreadCount`).
- **Trang `/chat` (Layout 3 phần responsive):**
  1. **Cột trái — Danh sách Kênh:**
     - Nhóm **Toàn doanh nghiệp**: `# Chung` (có icon loa nếu bật chế độ Chỉ Admin nhắn).
     - Nhóm **Phòng ban của tôi**: kênh phòng ban gắn với nhân viên (ví dụ `# Công nghệ thông tin`).
     - *(Riêng `OWNER`/`ADMIN`)* Nhóm **Tất cả phòng ban**: liệt kê các kênh phòng ban khác trong công ty để điều phối.
     - Mỗi kênh hiển thị chấm đỏ / số tin chưa đọc (`unreadCount`) và dòng xem trước tin mới nhất.
  2. **Cột giữa — Khung Hội thoại chính:**
     - **Header kênh:** Tên kênh, số thành viên online/tổng số, ô tìm kiếm tin nhắn trong kênh, nút **"Tạo cuộc họp cho phòng này"** *(Phase 2)*, nút bật/tắt panel Thành viên và cài đặt kênh *(chỉ Admin)*.
     - **Danh sách tin nhắn:** Hỗ trợ cuộn ngược vô hạn (cursor pagination), phân tách theo ngày, hiển thị rõ 4 kiểu tin nhắn:
       - `TEXT`: Avatar chữ cái + tên hiển thị + vai trò (`Admin` badge nếu là quản trị) + thời gian + nút thu hồi (hover).
       - `SYSTEM`: Dòng căn giữa nền nhạt (*"gia linh đã tham gia phòng Thiết kế"*).
       - `MEETING_CARD` *(Phase 2)*: Thẻ tóm tắt cuộc họp nổi bật có danh sách người nói, điểm chính, số đầu việc và nút **"Mở biên bản"**.
       - `AI_ANSWER` *(Phase 2)*: Thẻ có badge **Trợ lý AI**, câu trả lời và các nút trích dẫn `[02:15 · văn tài]` bấm mở thẳng đúng câu thoại trong cuộc họp.
     - **Thanh soạn tin:** Textarea hỗ trợ `Enter` gửi / `Shift+Enter` xuống dòng, gợi ý gõ `@AI` *(Phase 2)*, trạng thái *"gia linh đang nhập..."*, khóa thanh nhập kèm thông báo *"Chỉ quản trị viên được gửi tin nhắn trong kênh này"* nếu `isAnnouncementOnly = true` và user không phải Admin.
  3. **Cột phải (thu gọn được) — Thông tin Kênh & Thành viên:**
     - Danh sách thành viên `ACTIVE` trong kênh (trạng thái Online/Offline, vai trò, huy hiệu đã đăng ký giọng nói).
     - Danh sách nhanh các cuộc họp gần đây của phòng ban đó *(Phase 2)*.

### 6.2. Tích hợp vào `/org/admin`
- Trong tab **Phòng ban** của `/org/admin`, hiển thị thêm nút **"Mở nhóm chat"** cạnh mỗi phòng ban và toggle bật/tắt `Chỉ Admin gửi tin` / `Tự đăng biên bản họp` cho `# Chung` và từng phòng ban.

---

## 7. Bảo mật, Kiểm soát Rủi ro & Hiệu năng

1. **Cô lập tuyệt đối giữa các Doanh nghiệp (Strict Tenant Isolation):**
   - Mọi query `chat_channels` và `chat_messages` đều kèm điều kiện `organization_id = current_user.organization_id`.
   - Không bao giờ chấp nhận `organizationId` hoặc `senderUserId` từ body client.
   - Kênh WebSocket xác thực lại quyền thành viên kênh trước khi gửi hoặc subscribe; khi `remove_member` chạy, lập tức cắt kết nối WebSocket cũ.
2. **Chống rò rỉ dữ liệu qua `@AI` RAG:**
   - Tập `meeting_ids` cấp cho `RagService` được tính ở backend theo đúng quyền kênh (`ORG_GENERAL` tuyệt đối không đọc cuộc họp `DEPARTMENT` hay `PRIVATE`).
3. **Chống spam & quá tải:**
   - Rate limit gửi tin nhắn: tối đa `30 tin / phút / user`.
   - Rate limit gọi `@AI`: tối đa `10 lượt / 5 phút / kênh`.
   - Giới hạn độ dài nội dung: `1..4000` ký tự; cắt khoảng trắng thừa; render bằng React text node an toàn (không dùng `dangerouslySetInnerHTML`).
4. **Kiểm toán (`audit_events`):**
   - Ghi audit khi Admin thay đổi cấu hình kênh (`CHAT_CHANNEL_UPDATED`) hoặc xóa tin nhắn của nhân viên khác (`CHAT_MESSAGE_DELETED`).

---

## 8. Lộ trình Triển khai theo Giai đoạn

### Phase 1 — MVP Trò chuyện Doanh nghiệp & Phòng ban *(Ưu tiên triển khai trước)*
- **Database:** Migration `0007_department_chat_channels.sql` (3 bảng + backfill org/department hiện có) + triển khai song song `PostgresChatRepository` & `InMemoryChatRepository` cho unit test.
- **Đồng bộ vòng đời nhân sự:** Gắn hook tự tạo/cập nhật/lưu trữ kênh và gửi `SYSTEM` message vào `create_organization_account`, `create_department`, `update_department`, `delete_department`, `approve_member`, `update_member`, `remove_member`.
- **Backend API & Realtime:** Module `services/api/src/modules/chat/` + routes REST `/api/v1/chat/*` + WebSocket `/api/v1/chat/ws` qua Redis Pub/Sub + thu hồi phiên realtime khi xóa/đổi phòng ban.
- **Contracts & Frontend:** Schema chung trong `packages/contracts/src/chat.ts`, client API/WS trong `apps/web/src/lib/chat-client.ts`, trang `/chat`, badge chưa đọc trên `AppShell`.

### Phase 2 — Tích hợp Cuộc họp & Trợ lý `@AI` trong Kênh
- **Worker Auto-post:** Sau khi stage `INTELLIGENCE` hoàn tất (`VERIFIED_READY`), tự đăng `MEETING_CARD` vào kênh `DEPARTMENT` / `ORG_GENERAL` tương ứng và publish qua Redis.
- **Lệnh `@AI` Scoped RAG:** Gọi `RagService` lọc theo phạm vi kênh và trả `AI_ANSWER` kèm citation nhảy thẳng tới timestamp cuộc họp.
- **Liên kết hai chiều:** Nút *"Tạo cuộc họp cho phòng này"* trên header kênh và nút *"Thảo luận trong nhóm"* trên `TranscriptView` / `ActionItemsView`.

### Phase 3 — Cộng tác Nâng cao *(Mở rộng về sau)*
- Trả lời theo luồng (Thread / `reply_to_message_id` mở rộng), `@mention` nhân viên kèm thông báo, đính kèm tài liệu qua Object Storage (S3) có sẵn, tạo kênh dự án liên phòng ban (`CUSTOM_GROUP`) và nhắn tin 1-1 (`DIRECT`).

---

## 9. Tiêu chí Nghiệm thu & Kế hoạch Kiểm thử

### 9.1. Kịch bản Kiểm thử Bắt buộc (API + E2E)
1. **Tự động khởi tạo kênh:** Đăng ký doanh nghiệp mới với 2 phòng ban (`Kỹ thuật`, `Thiết kế`) → tự sinh đủ 3 kênh: `# Chung`, `# Kỹ thuật`, `# Thiết kế`.
2. **Luồng duyệt nhân viên:**
   - Nhân viên A chọn phòng `Kỹ thuật` (đang `PENDING`) → gọi `/api/v1/chat/channels` trả `403 MEMBERSHIP_PENDING`.
   - Admin duyệt A → (hoàn tất voice enrollment nếu bật) → A thấy đúng 2 kênh (`# Chung` + `# Kỹ thuật`), **không thấy** `# Thiết kế`, và trong `# Kỹ thuật` có tin `SYSTEM` chào mừng A.
3. **Cô lập doanh nghiệp & phòng ban:**
   - Nhân viên A (phòng `Kỹ thuật`) gọi thẳng `GET/POST` vào `channelId` của `# Thiết kế` → trả `403`.
   - Nhân viên doanh nghiệp B gọi vào `channelId` của doanh nghiệp A → trả `403/404`.
4. **Đổi phòng ban & Xóa nhân viên realtime:**
   - Admin chuyển A từ `Kỹ thuật` sang `Thiết kế` → A mất quyền đọc `# Kỹ thuật`, lập tức vào `# Thiết kế`.
   - Admin xóa A (`REMOVED`) → kết nối WebSocket của A bị đóng ngay (`4403`), không thể gửi/đọc tin mới, nhưng tin nhắn cũ A đã gửi trước đó vẫn hiển thị nguyên vẹn trong lịch sử kênh.
5. **Chế độ Chỉ Admin gửi tin (`isAnnouncementOnly`):** Bật trên `# Chung` → nhân viên gửi tin trả `403`, Admin gửi bình thường.
6. **Realtime 2 trình duyệt & Đếm chưa đọc:** User A nhắn trong `# Kỹ thuật`, User B mở song song thấy tin xuất hiện dưới `500 ms`; nếu B đang ở trang `/meetings`, badge chưa đọc trên sidebar tự tăng và về `0` sau khi B mở kênh.
7. *(Phase 2)* **Auto-post & `@AI` chống rò rỉ:** Cuộc họp `PRIVATE` tuyệt đối không đăng lên kênh và `@AI` ở `# Chung` không được trả lời thông tin từ cuộc họp `DEPARTMENT` hay `PRIVATE`.

---

## 10. Các Quyết định Thiết kế đã Chốt

Các quyết định sau đã được xác nhận cho đợt triển khai:

1. **Phạm vi triển khai tách 2 Phase:** Triển khai **Phase 1** trước (Chat phòng ban + `# Chung` realtime qua WebSocket/Redis + tự đồng bộ theo vòng đời duyệt/đổi phòng/xóa nhân viên + UI `/chat` & `/org/admin`), sau đó mới nối **Phase 2** (`MEETING_CARD` tự đăng & `@AI` Scoped RAG).
2. **Quyền mặc định trên kênh `# Chung` (`ORG_GENERAL`):** Mặc định **`is_announcement_only = true` (chỉ `OWNER`/`ADMIN` được gửi tin ngay từ đầu)**; Admin có thể bật/tắt linh hoạt. Các kênh phòng ban (`DEPARTMENT`) mặc định `is_announcement_only = false`.
3. **Quyền Admin doanh nghiệp trên kênh phòng ban:** `OWNER`/`ADMIN` có quyền xem, tham gia và nhắn tin trong **tất cả kênh phòng ban** thuộc doanh nghiệp của mình để tiện điều phối.
