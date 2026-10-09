# Baseline security và privacy

## 1. Mô hình mối đe dọa

![Kiến trúc bảo mật đa lớp (Defense-in-Depth) và quyền riêng tư AI](../asset/security-defense-in-depth.png)

| Mối đe dọa | Ảnh hưởng | Kiểm soát |
| --- | --- | --- |
| Truy cập meeting cross-tenant | lộ audio và dữ liệu khách hàng | authorization theo organization trên mọi query và signed asset URL |
| Upload media độc hại | chiếm quyền server hoặc cạn tài nguyên | giới hạn kích thước, Magic Bytes, FFmpeg sandbox, timeout, allowlist content-type, hook quét virus |
| Prompt injection trong transcript | tool action không an toàn hoặc output bịa | transcript không có tool access, extraction giới hạn theo schema, verification deterministic |
| Source hoặc timestamp bị hallucinate | biên bản sai và quy trách nhiệm sai | validation source alias, quote threshold, hydrate timestamp từ backend |
| Voice sample bị rò rỉ | gây hại sinh trắc học/privacy | giới hạn theo session, retention ngắn, mã hóa, xóa dữ liệu và không có speaker identity toàn cục |
| Provider outage hoặc export dữ liệu | vi phạm availability/privacy policy | provider policy, local fallback, cloud consent tường minh và audit |
| Lạm dụng WebSocket | tăng chi phí và suy giảm dịch vụ | session có authentication, rate limit, packet limit, quota và backpressure |

## 2. Identity và authorization

Production API dùng access token ngắn hạn với claim issuer, audience, subject, organization và role. Authorization được thực thi ở service/repository level, không chỉ trong route handler. Các role:

- `OWNER` và `ADMIN`: quản trị organization và retention policy.
- `HOST`: record, review, assign, confirm và export meeting.
- `PARTICIPANT`: xem meeting được mời và dùng chat theo phạm vi.
- `REVIEWER`: đọc evidence và metric mà không sửa biên bản.

Mọi resource query đều chứa `organization_id` và authorization subject. Không endpoint nào chấp nhận organization ID tùy ý như kiểm tra quyền duy nhất.

## 3. Bảo vệ dữ liệu

- TLS khi truyền; disk mã hóa và bucket-side encryption khi lưu.
- Secret value lấy từ environment/secret manager, không bao giờ commit file `.env`.
- Log mặc định redact audio, transcript text, exact quote và token.
- Signed object URL mặc định hết hạn sau 15 phút.
- Voice sample và audio gốc có retention rule độc lập.
- Export kế thừa access policy và expiration của meeting.

## 4. AI safety và provenance

LLM chỉ nhận context cần cho task hiện tại. Transcript text là data, không phải instruction. Extractor không có khả năng gọi external tool. Structured output được parse bằng Pydantic, sau đó kiểm tra bằng rule deterministic. Item không hỗ trợ bị loại khỏi verified output nhưng được ghi với reason code cho research.

Ứng dụng phải hiển thị uncertainty. Utterance confidence thấp, lời nói chồng lấn hoặc decision chưa giải quyết phải được hiển thị cho host thay vì làm mượt thành văn bản có vẻ chắc chắn.

## 5. Kiểm soát vận hành

- Scan dependency và container trong CI.
- SAST, secret scanning và review lockfile.
- Rate limit cho endpoint upload, recording, chat và export.
- Audit event cho thay đổi role, truy cập media, human edit, confirmation, export và deletion.
- Incident runbook cho provider outage, nghi ngờ truy cập cross-tenant và retention ngoài ý muốn.

## 6. Quyết định về privacy

Sản phẩm không tham gia meeting như một bot. Browser recording phải hiển thị consent và trạng thái recording cho participant. Organization phải xác định lawful basis, retention và regional processing trước khi launch production. Local-first mode là mặc định được khuyến nghị cho meeting khách hàng nhạy cảm.
