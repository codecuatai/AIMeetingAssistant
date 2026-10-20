# Baseline security và privacy

## 1. Mô hình mối đe dọa

![Kiến trúc bảo mật đa lớp (Defense-in-Depth) và quyền riêng tư AI](../asset/security-defense-in-depth.png)

| Mối đe dọa | Ảnh hưởng | Kiểm soát mong muốn | Mức hiện tại |
| --- | --- | --- | --- |
| Truy cập meeting giữa người dùng không có quyền | lộ audio và dữ liệu cuộc họp | authorization theo actor/meeting trên mọi query và signed asset URL | **Planned**; meeting routes chưa có guard đầy đủ |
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

Mô hình triển khai mục tiêu là **mỗi doanh nghiệp một stack, database, storage và secret riêng**. PostgreSQL schema vẫn có `organization_id`, membership và index theo organization. Tuy nhiên các meeting route hiện chưa gọi `get_current_user` và repository meeting đang dùng organization mặc định cấu hình local. Vì vậy người dùng trong cùng một bản cài có thể chưa được cách ly theo meeting, asset, WebSocket, chat và export; tách stack theo doanh nghiệp không sửa được lỗ hổng này. Trước khi nhận dữ liệu thật cần gắn actor/organization context vào mọi query và mutation, thêm test quyền giữa người dùng và meeting, bảo vệ WebSocket và kiểm soát signed URL. Xem [điều kiện tự host](../07-operations/self-hosted-deployment.md).

## 3. Bảo vệ dữ liệu

- TLS, disk encryption và bucket-side encryption là yêu cầu deployment production; local Compose chưa cung cấp các guarantee này.
- Secret value lấy từ environment/secret manager, không bao giờ commit file `.env`.
- Chính sách yêu cầu redact audio, transcript text, exact quote và token trong log; logging/redaction wiring đầy đủ hiện **chưa hoàn thiện**.
- Signed object URL mặc định hết hạn sau 15 phút trong cấu hình API.
- Audio gốc, audio trung gian và export có object metadata; voice-sample lifecycle chưa được nối đầy đủ vào UI/pipeline.
- Export API hiện chỉ kiểm tra meeting và summary tồn tại, chưa kiểm tra actor/organization hoặc yêu cầu human confirmation; route download cũng chưa có auth guard. Bảo vệ export theo quyền meeting là yêu cầu production chưa triển khai.

### Phạm vi của lệnh khởi động local

`docker compose up -d --build` trong [hướng dẫn bắt đầu](../00-getting-started.md) là lệnh **phát triển bằng dữ liệu thử**. `docker-compose.yml` công bố web, API, PostgreSQL, Redis và LocalStack ra các cổng host; các cổng không chỉ định địa chỉ bind cụ thể. PostgreSQL/LocalStack dùng credential thử nghiệm và `.env.example` có JWT secret thử nghiệm. Chọn ASR/Ollama local chỉ đổi nơi suy luận model, không bổ sung xác thực, mã hóa, phân quyền hay chính sách ngăn kết nối ra ngoài. File mẫu chọn Ollama local; nếu đổi sang Gemini, transcript dùng để trích xuất được gửi tới Gemini.

Mỗi doanh nghiệp tự host cần cấu hình triển khai riêng trước khi đưa dữ liệu họp thật vào hệ thống: giới hạn cổng và egress, cấp secret riêng, bật TLS, bảo vệ storage/backup, và hoàn thiện authorization trên meeting/asset/export/WebSocket. Chưa có profile triển khai doanh nghiệp đáp ứng đủ các điều kiện này trong repo; [runbook và gate mục tiêu](../07-operations/self-hosted-deployment.md) ghi rõ phần phải xây dựng.

## 4. AI safety và provenance

LLM chỉ nhận context cần cho task hiện tại. Transcript text là data, không phải instruction. Extractor không có khả năng gọi external tool. Structured output được parse bằng Pydantic, sau đó kiểm tra bằng rule deterministic. Item không hỗ trợ bị loại khỏi verified output nhưng được ghi với reason code cho research.

Ứng dụng phải hiển thị uncertainty. Utterance confidence thấp, lời nói chồng lấn hoặc decision chưa giải quyết phải được hiển thị cho host thay vì làm mượt thành văn bản có vẻ chắc chắn.

## 5. Kiểm soát vận hành

- Scan dependency và container trong CI.
- SAST, secret scanning và review lockfile.
- Rate limit cho endpoint upload, recording, chat và export.
- Audit event đầy đủ cho thay đổi role, truy cập media, human edit, confirmation, export và deletion là planned; event hub hiện chủ yếu giữ lịch sử in-memory và pipeline event được lưu riêng bởi worker khi dùng PostgreSQL.
- Incident runbook cho provider outage, nghi ngờ truy cập trái quyền giữa người dùng/cuộc họp và retention ngoài ý muốn.

## 6. Quyết định về privacy

Sản phẩm không tham gia meeting như một bot. Browser recording phải hiển thị consent và trạng thái recording cho participant. Organization phải xác định lawful basis, retention và regional processing trước khi launch production. Local-first mode là mặc định được khuyến nghị cho meeting khách hàng nhạy cảm.
