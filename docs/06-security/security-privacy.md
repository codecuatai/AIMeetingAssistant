# Baseline security và privacy

## 1. Mô hình mối đe dọa

![Kiến trúc bảo mật đa lớp (Defense-in-Depth) và quyền riêng tư AI](../asset/security-defense-in-depth.png)

| Mối đe dọa | Ảnh hưởng | Kiểm soát mong muốn | Mức hiện tại |
| --- | --- | --- | --- |
| Truy cập meeting cross-tenant | lộ audio và dữ liệu khách hàng | authorization theo organization trên mọi query và signed asset URL | **Planned**; meeting routes chưa có guard đầy đủ |
| Upload media độc hại | chiếm quyền server hoặc cạn tài nguyên | giới hạn kích thước, magic bytes, FFmpeg sandbox, timeout, allowlist và virus scan | **Partial**; size/magic bytes có, sandbox/scan chưa có |
| Prompt injection trong transcript | tool action không an toàn hoặc output bịa | transcript không có tool access, schema giới hạn, verification deterministic | **Partial / local** |
| Source hoặc timestamp bị hallucinate | biên bản sai và quy trách nhiệm sai | validation source alias, quote threshold, hydrate timestamp từ backend | **Verified locally** |
| Voice sample bị rò rỉ | gây hại sinh trắc học/privacy | giới hạn theo session, retention ngắn, mã hóa, xóa dữ liệu | **Planned**; voice-sample lifecycle chưa có |
| Provider outage hoặc export dữ liệu | vi phạm availability/privacy policy | provider policy, local fallback, cloud consent và audit | **Partial** |
| Lạm dụng WebSocket | tăng chi phí và suy giảm dịch vụ | authentication, rate limit, packet limit, quota và backpressure | **Planned** |

## 2. Identity và authorization

Baseline hiện có register/login/me, password hashing PBKDF2-HMAC-SHA256 và JWT HS256 với `sub`, `email`, `org_id`, `role`, `iss`, `iat`, `exp`. Đây là identity primitive cho local MVP, chưa phải production authorization hoàn chỉnh. `aud` chưa được dùng và access token mặc định có thời hạn 24 giờ.

Các role đã có trong schema, nhưng danh sách này chưa đồng nghĩa mọi quyền đã được enforcement trên meeting route:

- `OWNER` và `ADMIN`: quản trị organization và retention policy.
- `HOST`: record, review, assign, confirm và export meeting.
- `PARTICIPANT`: xem meeting được mời và dùng chat theo phạm vi.
- `REVIEWER`: đọc evidence và metric mà không sửa biên bản.

PostgreSQL schema có `organization_id`, membership và index theo organization. Tuy nhiên các meeting route hiện chưa gọi `get_current_user` và repository meeting đang dùng organization mặc định cấu hình local. Vì vậy tenant isolation trên meeting, asset, WebSocket, chat và export chưa được xem là hoàn tất. Trước production cần gắn actor/organization context vào mọi query và mutation, thêm test cross-tenant, bảo vệ WebSocket và kiểm soát signed URL.

## 3. Bảo vệ dữ liệu

- TLS, disk encryption và bucket-side encryption là yêu cầu deployment production; local Compose chưa cung cấp các guarantee này.
- Secret value lấy từ environment/secret manager, không bao giờ commit file `.env`.
- Chính sách yêu cầu redact audio, transcript text, exact quote và token trong log; logging/redaction wiring đầy đủ hiện **chưa hoàn thiện**.
- Signed object URL mặc định hết hạn sau 15 phút trong cấu hình API.
- Audio gốc, audio trung gian và export có object metadata; voice-sample lifecycle chưa được nối đầy đủ vào UI/pipeline.
- Export kế thừa access policy và expiration của meeting.

## 4. AI safety và provenance

LLM chỉ nhận context cần cho task hiện tại. Transcript text là data, không phải instruction. Extractor không có khả năng gọi external tool. Structured output được parse bằng Pydantic, sau đó kiểm tra bằng rule deterministic. Item không hỗ trợ bị loại khỏi verified output nhưng được ghi với reason code cho research.

Ứng dụng phải hiển thị uncertainty. Utterance confidence thấp, lời nói chồng lấn hoặc decision chưa giải quyết phải được hiển thị cho host thay vì làm mượt thành văn bản có vẻ chắc chắn.

## 5. Kiểm soát vận hành

- Scan dependency và container trong CI.
- SAST, secret scanning và review lockfile.
- Rate limit cho endpoint upload, recording, chat và export.
- Audit event đầy đủ cho thay đổi role, truy cập media, human edit, confirmation, export và deletion là planned; event hub hiện chủ yếu giữ lịch sử in-memory và pipeline event được lưu riêng bởi worker khi dùng PostgreSQL.
- Incident runbook cho provider outage, nghi ngờ truy cập cross-tenant và retention ngoài ý muốn.

## 6. Quyết định về privacy

Sản phẩm không tham gia meeting như một bot. Browser recording phải hiển thị consent và trạng thái recording cho participant. Organization phải xác định lawful basis, retention và regional processing trước khi launch production. Local-first mode là mặc định được khuyến nghị cho meeting khách hàng nhạy cảm.
