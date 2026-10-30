# Tự host một bản triển khai cho mỗi doanh nghiệp

Tài liệu này mô tả **mô hình triển khai mục tiêu và điều kiện cần hoàn thành**, không phải lệnh cài production đã sẵn sàng. Với hiện trạng ngày 2026-10-20, repository chỉ có [Compose cho phát triển](../../docker-compose.yml). Dùng [hướng dẫn bắt đầu](../00-getting-started.md#4-chạy-toàn-bộ-dự-án-với-asr-và-llm-local) để chạy thử bằng dữ liệu mẫu; chưa đưa bản ghi họp mật vào stack đó.

## 1. Ranh giới của mỗi bản cài

Mỗi doanh nghiệp nhận **một stack và một tập dữ liệu độc lập**: web, API, worker, PostgreSQL, Redis, object storage, Ollama (nếu chọn LLM local), ASR weights, secret, backup và log. Không dùng chung database, bucket, volume, model cache có dữ liệu nhạy cảm, khóa ký JWT hoặc network giữa các doanh nghiệp. Một doanh nghiệp vẫn có nhiều người dùng và nhiều cuộc họp; ứng dụng phải xác thực người dùng và kiểm tra quyền đối với từng meeting và asset. Tách stack theo doanh nghiệp chỉ tạo ranh giới hạ tầng, không thay thế authorization trong ứng dụng.

```text
Người dùng doanh nghiệp
        │ HTTPS/VPN
        ▼
Reverse proxy / ingress
        ├── Web ── API ── PostgreSQL + object storage
        │           └──── Redis / Celery worker
        │                     ├── Faster-Whisper weights
        │                     └── Ollama + LLM weights (nếu dùng local)
        └── chỉ cổng truy cập được phê duyệt; dịch vụ dữ liệu nằm trong mạng riêng
```

Sơ đồ là topology **cần xây dựng**. Compose hiện tại không có reverse proxy/TLS/Ollama, mở các cổng của web, API, PostgreSQL, Redis và LocalStack ra host; `.env.example` chứa credential thử nghiệm. `docker compose up -d --build` trong README chỉ khởi động môi trường phát triển; một file override đơn giản thêm cấu hình bảo mật không tự loại bỏ mọi cổng `ports` của file gốc. Cần một manifest triển khai riêng được kiểm tra cấu hình cuối cùng trước khi dùng.

### Biến cấu hình cần cấp cho mỗi bản cài

`.env.example` là danh sách gọn để chuẩn bị cấu hình; `.env` thật không được commit. Các giá trị sau cần chọn lại theo môi trường đích:

| Biến | Công dụng |
| --- | --- |
| `JWT_SECRET` | Khóa ký token riêng cho bản cài; Compose yêu cầu có giá trị. |
| `POSTGRES_PASSWORD` | Mật khẩu PostgreSQL do Compose khởi tạo và dùng trong API/worker; Compose yêu cầu có giá trị. Dùng chuỗi URL-safe như hex vì Compose đặt nó vào database URL. |
| `WEB_ORIGINS` | Origin HTTPS của web được API cho phép gọi. |
| `NEXT_PUBLIC_API_BASE_URL` | URL API nhìn thấy từ trình duyệt, gồm `/api`; giá trị được đóng vào image lúc build web. |
| `S3_PUBLIC_ENDPOINT` | URL object storage nhìn thấy từ trình duyệt để truy cập signed URL. |
| `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `S3_REGION` | Kết nối và thông tin xác thực object storage bền thay cho LocalStack. |
| `LLM_API_KEY` | Key Gemini cho `AI_MODE=api_key`; `LLM_LOCAL_API_KEY` dành cho endpoint local. |

`ASR_LOCAL_MODEL`, `ASR_LOCAL_DEVICE`, `ASR_LOCAL_COMPUTE_TYPE`, `ASR_LANGUAGE`, `LLM_LOCAL_PROVIDER`, `LLM_LOCAL_BASE_URL` và `LLM_LOCAL_MODEL` chỉ cần chỉnh khi đổi model, phần cứng hoặc LLM endpoint. Redis dùng địa chỉ service nội bộ mặc định; `REDIS_URL` là tùy chọn nếu topology khác. Compose hiện vẫn gắn service PostgreSQL và LocalStack cục bộ, nên việc điền URL/secret vào `.env` **chưa biến file Compose phát triển thành manifest production**. Khi dùng PostgreSQL bên ngoài hoặc object storage thực, tạo manifest riêng, cấp endpoint và secret tương ứng, đóng cổng dịch vụ dữ liệu và kiểm tra cấu hình cuối.

Đổi `POSTGRES_PASSWORD` trong `.env` sau khi volume PostgreSQL đã khởi tạo không tự xoay mật khẩu trong database. Cần đổi credential tại database rồi cập nhật API/worker đồng bộ. Đổi `NEXT_PUBLIC_API_BASE_URL` phải build lại image `web`.

## 2. Dòng dữ liệu, model và registry

| Thành phần | Hiện trạng trong repo | Quy tắc cho bản cài doanh nghiệp |
| --- | --- | --- |
| ASR | Worker dùng Faster-Whisper `large-v3-turbo`; model tải từ Hugging Face lần đầu vào `models/asr/` nếu chưa cache | Chốt model/revision, checksum và license; cấp phát weights riêng cho mỗi bản cài, kiểm tra cache trước khi nhận audio. |
| LLM | `.env.example` chọn Ollama `qwen3:4b-instruct` trên host; worker vẫn hỗ trợ endpoint Gemini/OpenAI-compatible | Dùng endpoint local được phép nếu chính sách cấm gửi transcript ra ngoài. Cấu hình cloud chỉ sau khi doanh nghiệp chấp thuận luồng dữ liệu và hợp đồng xử lý. |
| Ollama weights | `ollama pull` tải vào kho Ollama trên máy chạy nó; có thể đặt `OLLAMA_MODELS` trỏ tới `models/ollama/` | Nếu chạy Ollama trong container, mount một volume hoặc thư mục weights bền cho **từng** bản cài và kiểm tra model hiện diện. Repo hiện chưa có service Ollama. |
| Git/weights | `models/asr/` và `models/ollama/` bị Git ignore | Clone Git không chuyển weights. Dùng kho artifact nội bộ hoặc gói triển khai riêng có version/checksum; không đẩy weight lớn hay dữ liệu nhạy cảm vào Git chỉ để cài đặt. |
| Build/install | Docker image nền, npm/PyPI package, Ollama và ASR model có thể tải từ registry bên ngoài | Chuẩn bị image, package và model từ nguồn được duyệt; pin version/digest, scan và lưu inventory/SBOM trước khi phân phối. |

Nếu muốn **người khác clone repo và nhận luôn weights**, trạng thái hiện tại chưa đáp ứng: `.gitignore` loại cả hai thư mục model. Có thể thiết kế kho Git private với Git LFS và LFS server nội bộ, chốt file/model revision rồi yêu cầu `git lfs pull`; cần kiểm tra dung lượng, license, checksum, quyền truy cập và cơ chế backup. Đây là thay đổi cần triển khai thêm, **chưa có `.gitattributes`/LFS pipeline trong repo**. Phương án khác là phát hành source cùng một gói weights có version trong kho artifact nội bộ; script cài đặt kiểm checksum và copy vào `models/asr/` hoặc volume Ollama. Với môi trường không Internet, gói cài phải mang sẵn cả image, dependency và weights, không dựa vào `ollama pull` lúc chạy.

Sau khi image và model đã nằm tại máy/registry nội bộ, suy luận local không cần cloud provider. Điều đó **chưa chứng minh** hệ thống hoàn toàn offline: cần chặn và quan sát egress ở hạ tầng, thử toàn bộ luồng trên môi trường không Internet, và xác minh không còn URL cloud trong cấu hình cuối. `LLM_LOCAL_PROVIDER=gemini` sẽ gửi nội dung transcript dùng để trích xuất tới Gemini. `LLM_LOCAL_PROVIDER=ollama` chỉ local khi `LLM_LOCAL_BASE_URL` thực sự trỏ tới Ollama trong mạng riêng.

## 3. Khoảng cách phải đóng trước dữ liệu thật

| Gate | Hiện trạng và bằng chứng | Điều kiện nghiệm thu |
| --- | --- | --- |
| Phân quyền | Auth register/login/me và JWT đã có, nhưng meeting route chưa bắt buộc actor/organization; export download và WebSocket thiếu guard đầy đủ. Xem [security baseline](../06-security/security-privacy.md). | Mọi request meeting, media, transcript, chat, export và WebSocket kiểm tra người dùng cùng quyền trên tài nguyên; test truy cập chéo giữa người dùng/cuộc họp và giữa organization nếu schema vẫn hỗ trợ. |
| Mạng và mã hóa | [Compose phát triển](../../docker-compose.yml) publish nhiều cổng, chưa có TLS/proxy; PostgreSQL/LocalStack dùng credential thử nghiệm. | Chỉ mở HTTPS/VPN ingress; DB, Redis, storage, worker và Ollama ở mạng riêng; TLS, mã hóa lưu trữ, firewall và egress policy được kiểm tra từ bên ngoài host. |
| Secret và cấu hình | `.env.example` có credential local; Compose yêu cầu `JWT_SECRET` và `POSTGRES_PASSWORD` nhưng vẫn đưa secret qua biến môi trường. | Secret riêng theo doanh nghiệp, cấp qua secret manager hoặc cơ chế tương đương, có rotation; không nằm trong image/Git/log; không còn giá trị mặc định trong cấu hình cuối. |
| Dữ liệu và lưu trữ | LocalStack là S3 giả lập cho phát triển; readiness chưa thử đọc ghi S3. | Dùng object storage bền được doanh nghiệp vận hành; policy bucket, signed URL, retention/xóa và quyền backup được test. Health/monitor phải kiểm tra dependency thực tế. |
| Quan sát và khôi phục | Log redaction, audit đầy đủ, backup/restore và rollback doanh nghiệp chưa được xác nhận. | Có log không lộ transcript/token, audit truy cập và chỉnh sửa, cảnh báo, backup mã hóa, diễn tập restore và kế hoạch rollback có kết quả lưu lại. |
| Chất lượng AI | ASR/diarization/LLM local là prototype/partial; chưa có benchmark trên dữ liệu mục tiêu. | Ghi model revision, phần cứng, dataset và kết quả WER/DER/evidence/latency theo [release gates](quality-and-release.md); xác nhận output phù hợp trước triển khai. |

Không đóng gate chỉ bằng `docker compose ps`, `/api/health/ready` hoặc smoke test dùng fixture. Health hiện không xác nhận S3, ASR, LLM hoặc authorization; [smoke test](../../scripts/e2e_smoke.py) kiểm tra contract và route với dữ liệu thử.

## 4. Quy trình triển khai khi các gate đã đạt

1. **Đóng gói một phiên bản:** chốt commit, lockfile, migration, image digest, SBOM và model revision/checksum; lưu release artifact trong registry/kho nội bộ được doanh nghiệp phê duyệt.
2. **Cấp hạ tầng riêng:** tạo namespace/host hoặc mạng riêng, PostgreSQL, Redis, S3-compatible storage bền, volume model và backup riêng. Chỉ public ingress HTTPS/VPN; kiểm tra cổng cuối cùng của manifest thay vì dựa vào file Compose phát triển.
3. **Cấp secret và model:** sinh JWT/database/storage credential riêng; đặt cấu hình provider local; đưa weights ASR/Ollama vào volume hoặc kho artifact đã kiểm checksum. Nếu Ollama trong Docker, định nghĩa service/volume, health và URL nội bộ trong manifest triển khai mới.
4. **Chạy migration và kiểm tra:** áp migration có version, kiểm tra kết nối DB/Redis/S3, kiểm tra worker thấy ASR/Ollama, sau đó chạy E2E với audio thử đại diện, test phân quyền và kiểm thử egress không Internet.
5. **Vận hành:** giám sát lỗi API/worker, queue, disk và model, log/audit đã redact, retention/xóa, sao lưu dữ liệu và restore thử định kỳ. Trước nâng cấp, backup; sau nâng cấp kiểm tra migration và luồng meeting; có kế hoạch quay lại image/model trước nếu phát hiện lỗi.

Danh sách trên là **runbook mục tiêu**, chưa có script hay manifest production trong repo thực hiện trọn vẹn. Khi xây dựng profile triển khai, cần ghi lệnh cụ thể, giá trị cấu hình không bí mật, người phụ trách và bằng chứng chạy thử tại môi trường đích. Xem [quality and release](quality-and-release.md) cho trạng thái gate và [security and privacy](../06-security/security-privacy.md) cho giới hạn bảo mật hiện tại.

Tài liệu Docker tham khảo cho profile triển khai sau này: [production với Compose](https://docs.docker.com/compose/how-tos/production/), [secrets trong Compose](https://docs.docker.com/compose/how-tos/use-secrets/) và [hành vi publish port](https://docs.docker.com/engine/network/port-publishing/).
