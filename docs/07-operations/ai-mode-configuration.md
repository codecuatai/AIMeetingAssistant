# Chọn chế độ API, local hoặc auto

API và worker đọc cùng `.env` thông qua `packages/ai-runtime`. Chỉ đổi `AI_MODE`:

```dotenv
# Mặc định: ưu tiên API, tự chuyển sang local khi hết hạn mức
AI_MODE=auto
# Chỉ dùng API, không chuyển local
AI_MODE=api_key
# Chỉ dùng model trên máy
AI_MODE=local
```

Ở chế độ `local`, Faster-Whisper nhận dạng giọng nói, provider diarization local
tách người nói và Ollama làm tóm tắt, hỏi đáp, trích xuất công việc. Ở chế độ
`api_key`, Gemini xử lý nhận dạng giọng nói **và** phân tách người nói trong cùng
một yêu cầu; Gemini Flash-Lite xử lý các tính năng LLM. `auto` là mặc định
trong runtime, Docker Compose và `.env.example`: ưu tiên API, tự chuyển sang
local khi API hết quota. `api_key` chỉ dùng API và báo lỗi khi API lỗi.

Ở chế độ `auto`, các bước batch thử API trước. Khi API trả HTTP **429** (quota
hoặc giới hạn tần suất) hoặc **402** (hạn mức thanh toán), bước đó chạy lại bằng
provider trong nhóm `*_LOCAL_*`. Cơ chế này áp dụng cho ASR file, diarization,
tạo biên bản/tóm tắt và hỏi đáp. Đường preview WebM cũ cũng có quota fallback.
Gemini Live dùng kết nối PCM streaming v2 riêng: hiện chưa chuyển một phiên live
sang local khi Gemini Live lỗi hoặc hết quota. UI giữ bản thu gốc, báo gián đoạn;
sau khi dừng, worker xử lý file theo profile `auto` và có thể fallback local
theo quy tắc batch. Lỗi sai key/quyền (401/403), mất mạng, 5xx và phản hồi
không hợp lệ ở các bước batch vẫn báo lỗi, không kích hoạt fallback.

Với Gemini dùng chung ASR/diarization, khi ASR chuyển sang local, lựa chọn được
lưu cùng audio trong object storage để diarization và các lần retry của cùng
audio cũng dùng local. Audio/revision mới thử API lại. LLM và provider API khác
thử API lại ở mỗi thao tác; hệ thống không tự sửa `.env` hoặc đổi mode toàn cục.
Khi có nhiều key, fallback xảy ra nếu key được chọn cho request bị giới hạn;
không thử hết pool key trước khi chuyển local.

`auto` cần cấu hình hợp lệ cho **cả hai nhóm** và chuẩn bị model local trước:
cache Faster-Whisper, Ollama với đúng `LLM_LOCAL_MODEL`, cùng dịch vụ Nemotron
nếu chọn `DIARIZATION_LOCAL_PROVIDER=nemotron` (hoặc model/HF token cho Pyannote).
Provider local chỉ được khởi tạo khi fallback; nếu local cũng lỗi, tác vụ báo
lỗi để người dùng chạy lại, không lặp vô hạn. Không tự đổi provider diarization
sang energy khi provider đã chọn chưa sẵn sàng.

Checkpoint của pipeline ghi `mode=auto`, `executionMode=api_key|local` và tên
provider/model thực tế đã dùng, không ghi key hoặc endpoint.

## Tự động đối chiếu người nói

`SPEAKER_AUTO_MERGE=true` bật mặc định. Khi đang dùng `auto`, API diarization
tạo nhãn giọng có tổng thời lượng 0,5–3 giây và đã có giọng ổn định >=8 giây,
worker lấy các trích đoạn đại diện từ audio và đối chiếu bằng Nemotron local.
Bước này không cần người dùng chọn nhãn hoặc bấm gộp.

Mỗi giọng tham chiếu có bốn mẫu 2 giây; tổng audio đối chiếu tối đa 60 giây.
Chỉ gộp khi nhãn ngắn và duy nhất một nhãn ổn định được model độc lập gán về
cùng giọng với độ phủ thời gian >=80%, giọng cạnh tranh <=20%. Đây là tiêu chí
đối chiếu theo thời gian, không phải xác suất chính xác. Không gộp hai nhãn nói
đồng thời, giọng thứ ba thật, hoặc trường hợp chưa đủ bằng chứng. Không dùng
nội dung chữ để đoán danh tính giọng và không bảo đảm sửa mọi lỗi diarization.

Chỉ chạy khi Nemotron là local fallback đã cấu hình. Mode `api_key` không gọi
model local; mode `local` và tác vụ đã fallback sang Nemotron không đối chiếu
Nemotron với chính nó. Kết quả đối chiếu được cache theo nội dung trích đoạn,
audit lưu ở stage `SPEAKER_AUTO_MERGE`; việc gộp tay vẫn được ưu tiên hơn kết
quả tự động trong cùng revision. Nếu model local không sẵn sàng hoặc hết thời
gian chờ 120 giây, giữ nhãn gốc và ghi audit `unavailable`, không làm hỏng ASR.

Giao diện hiển thị trạng thái bật đối chiếu tự động; phần chỉnh nhãn thủ công
được thu gọn để dùng khi cần. Tắt riêng bước này bằng `SPEAKER_AUTO_MERGE=false`
và tạo lại API/worker.

## Cấu hình `.env`

Sao chép `.env.example` thành `.env` nếu máy chưa có file này. File `.env` được
Git ignore; chỉ điền key thật vào file đó. Không gửi key vào issue, log hoặc commit.

```dotenv
AI_MODE=api_key
# Nhiều key: phân cách bằng dấu phẩy hoặc xuống dòng.
GEMINI_API_KEYS=key-1,key-2,key-3
# Hoặc chỉ một key (tương thích cấu hình cũ):
GEMINI_API_KEY=

ASR_API_PROVIDER=gemini
ASR_API_MODEL=gemini-3.5-transcribe
ASR_API_BASE_URL=https://generativelanguage.googleapis.com
ASR_API_KEY=

DIARIZATION_API_PROVIDER=gemini
DIARIZATION_API_MODEL=gemini-3.5-transcribe
DIARIZATION_API_BASE_URL=https://generativelanguage.googleapis.com
DIARIZATION_API_KEY=

LLM_API_PROVIDER=gemini
LLM_API_MODEL=gemini-3.5-flash-lite
LLM_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_API_KEY=
```

Ba biến key riêng để trống sẽ lấy key đầu tiên trong `GEMINI_API_KEYS` (hoặc
`GEMINI_API_KEY` nếu danh sách trống). Pool xoay vòng key giữa các request; một
request nhận dạng dài dùng cùng một key cho upload, interaction và polling.
Nếu một nhóm dùng dịch vụ
khác, điền key của nhóm đó vào biến riêng và chọn provider tương ứng. Khi cả
ASR và diarization là Gemini, model, key và base URL phải khớp để dùng chung
kết quả, tránh gọi API hai lần. Local mode vẫn đọc riêng nhóm `*_LOCAL_*` trong
`.env.example`; key Gemini không được dùng ở mode local.

Gemini Transcribe cho file hỗ trợ timestamp từng từ và nhãn người nói, tối đa
8 người nói; từ 3 người nói trở lên, diarization đang ở mức thử nghiệm. Worker
chia file thành đoạn chính mặc định 120 giây (`GEMINI_ASR_CHUNK_SECONDS`, cho
phép 30–240 giây), thêm ngữ cảnh chồng lấn ở ranh giới. Nhãn người nói giữa các
đoạn dài **chưa** được đối chiếu lại, nên cùng một người có thể nhận hai nhãn
khi cuộc họp vượt qua ranh giới đoạn. Gemini Live là model/phiên riêng và hiện
không trả timestamp từng từ hoặc nhãn người nói.

Gemini không nhận cấu hình ép số người nói. Để trống
`DIARIZATION_API_NUM_SPEAKERS`, `DIARIZATION_API_MIN_SPEAKERS` và
`DIARIZATION_API_MAX_SPEAKERS`. Nếu đặt các biến này, hệ thống báo lỗi cấu hình.

## Áp dụng và kiểm tra

Sau khi sửa source hoặc đổi mode:

```powershell
docker compose up -d --build api worker web
```

Lần sau chỉ đổi `.env`, dùng `docker compose up -d --force-recreate api worker`.
Đợi các cuộc họp đang xử lý kết thúc trước khi chuyển mode. Kiểm tra mode và khả
năng diarization tại `GET /api/v1/system/ai-capabilities`. Endpoint này không trả key.

Tải audio và chạy pipeline cho một cuộc họp mới để kiểm tra bản chép lời, nhãn
người nói, tóm tắt, việc cần làm và hỏi đáp. Cuộc họp cũ không tự xử lý lại;
chạy lại endpoint `/pipeline` để tạo revision mới. Endpoint `/summary/retry`
chỉ chạy lại LLM trên transcript đã lưu.

Các key thuộc cùng một Google Cloud project vẫn chia sẻ quota TPM/RPM/RPD của
project; nhiều key chỉ giúp phân phối request, không tự tăng hạn mức. Muốn có
quota độc lập, gán key từ các project khác nhau và kiểm tra điều khoản/quota của
Google trước khi dùng production.

Embedding hiện dùng hashing và translation là identity, không tải model học máy.
Các bước này không cần API key. Xem [tùy chọn env](environment-reference.md).

## Tài liệu dịch vụ

- [Gemini Transcribe và diarization](https://ai.google.dev/gemini-api/docs/transcribe)
- [Gemini 3.5 Transcribe](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-transcribe)
- [Gemini Files API](https://ai.google.dev/gemini-api/docs/file-input-methods)
