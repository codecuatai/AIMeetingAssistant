# Chuyển giữa model local và Gemini API

API và worker đọc cùng `.env` thông qua `packages/ai-runtime`. Chỉ đổi `AI_MODE`:

```dotenv
AI_MODE=local
# hoặc
AI_MODE=api_key
```

Ở chế độ `local`, Faster-Whisper nhận dạng giọng nói, provider diarization local
tách người nói và Ollama làm tóm tắt, hỏi đáp, trích xuất công việc. Ở chế độ
`api_key`, Gemini xử lý nhận dạng giọng nói **và** phân tách người nói trong cùng
một yêu cầu; Gemini Flash-Lite xử lý các tính năng LLM. Nếu API lỗi, tác vụ báo
lỗi rõ ràng và có thể chạy lại; không tự chuyển sang model local.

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

Gemini Transcribe hỗ trợ timestamp từng từ và nhãn người nói, tối đa 8 người
nói; từ 3 người nói trở lên, diarization đang ở mức thử nghiệm. Ghi âm dài được
chia thành đoạn 25 phút để tuân thủ giới hạn 30 phút mỗi yêu cầu. Nhãn người nói
giữa các đoạn dài **chưa** được đối chiếu lại, nên cùng một người có thể nhận
hai nhãn khi cuộc họp vượt qua ranh giới đoạn.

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
