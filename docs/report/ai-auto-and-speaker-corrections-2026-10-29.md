# Báo cáo cập nhật AI auto và sửa nhãn người nói — 29/10/2026

## 1. Phạm vi và kết quả

Báo cáo ghi nhận triển khai và kiểm thử trên nhánh `feature/modeAPIAndLocal` tại ngày 29/10/2026. Đây là kết quả kiểm tra chức năng trên máy phát triển, chưa phải benchmark chất lượng model hoặc xác nhận sẵn sàng production.

| Hạng mục | Trạng thái đã triển khai |
| --- | --- |
| Chọn nơi chạy model | Ba chế độ `auto`, `api_key`, `local`; mặc định `auto`, ưu tiên API. |
| API hết quota | `auto` tự chạy bước bị giới hạn bằng model local khi nhận HTTP 429/402, không cần đổi `.env` hoặc bấm chạy lại. |
| Câu nói ngắn bị bộ lọc loại nhầm | Sửa cách tính tốc độ chữ với đoạn dưới một giây; giữ kiểm tra timestamp và nội dung bất thường. |
| Một giọng bị tách thành nhãn ngắn riêng | Tự đối chiếu audio bằng Nemotron local và gộp khi đủ bằng chứng, trong các điều kiện ở mục 3. |
| Người dùng sửa kết quả | Có API/UI gộp nhãn thủ công; ánh xạ lưu theo revision và được ưu tiên khi chạy lại diarization. |
| Hiển thị | Có trạng thái bật đối chiếu tự động; phần chỉnh nhãn thủ công được thu gọn. |

Hướng dẫn cấu hình hiện hành: [AI_MODE](../07-operations/ai-mode-configuration.md) và [biến môi trường](../07-operations/environment-reference.md).

## 2. Ba chế độ AI và fallback quota

| Chế độ | Hành vi |
| --- | --- |
| `auto` (mặc định) | Thử API trước; HTTP 429/402 kích hoạt fallback local cho thao tác tương ứng. Cần chuẩn bị cả API và local. |
| `api_key` | Chỉ gọi API; không tự chuyển local khi API lỗi. |
| `local` | Dùng provider local đã chọn cho ASR, diarization và LLM. |

Fallback được nối vào ASR, diarization, tạo biên bản/trích xuất công việc và hỏi đáp. Realtime qua adapter tương thích OpenAI có hỗ trợ fallback; Gemini Live API chưa được adapter hiện tại hỗ trợ. Upload vẫn chạy batch đầy đủ, đồng thời worker ghi text preview theo revision để UI hiển thị trong lúc ASR chạy. Provider cần phát kết quả từng phần thì preview mới tăng từng phần; preview không có diarization cuối.

## 2.1. ASR preview và player riêng cho từng nguồn audio

Upload video/audio: preview được lấy từ callback ASR batch; Faster-Whisper cập nhật theo segment, provider API cập nhật theo phần dữ liệu thực sự nhận được. Nếu provider không stream, preview chỉ đổi khi response hoàn tất. Transcript chính thức được ghi sau khi ASR/diarization batch hoàn tất.

Ghi âm: browser gửi các đoạn độc lập khoảng 10 giây qua WebSocket, API nhận dạng rồi nối chúng vào preview bền theo revision. Người dùng có thể đổi tab mà không dừng ghi âm và xem đoạn chữ trong tab ASR. Khi dừng, file đầy đủ upload và chạy lại qua batch để chốt transcript. Đây không phải streaming PCM liên tục; các đoạn preview chưa có speaker labels cuối và có thể khác kết quả batch.

Audio gốc có player riêng ở cuối workspace; mỗi artifact xử lý có player riêng trong bước tương ứng. Tất cả player tiếp tục phát khi đổi tab; phát nguồn mới tự dừng nguồn trước. Khi URL ký trước hết hạn, player lấy URL mới từ API và tự thử lại một lần.

Với Gemini dùng chung kết quả ASR/diarization, quyết định chuyển local được lưu theo audio để hai stage và retry dùng thống nhất. Audio/revision mới thử API lại. LLM và provider API khác thử API ở mỗi thao tác. Khi một key được chọn bị giới hạn, hệ thống chuyển local, chưa thử cạn toàn bộ pool key. HTTP 401/403, mất mạng, 5xx và phản hồi không hợp lệ không kích hoạt cơ chế quota fallback. Nếu local cũng lỗi, tác vụ báo lỗi thay vì lặp vô hạn.

Metadata checkpoint ghi `mode`, `executionMode`, provider và model thực tế theo stage. Lượt thử fallback có trường model của diarization còn mang giá trị cấu hình Pyannote trong khi provider là Nemotron; không dùng trường này để khẳng định phiên bản model Nemotron thực chạy.

## 3. Sửa nhãn người nói trong cùng bản ghi

### 3.1. Câu ngắn và nhãn bị thiếu

Trong mẫu đã kiểm tra, Gemini trả câu “Không test luôn hả chị?” tại 63,9–64,7 giây với nhãn `SPEAKER_01`. Bộ lọc cũ tính 5 từ/0,8 giây lớn hơn ngưỡng 6 từ/giây nên loại câu này, làm transcript hiển thị `SPEAKER_00` rồi `SPEAKER_02`.

Bộ lọc hiện dùng `max(duration, 1.0)` khi tính tốc độ chữ; thời lượng không hữu hạn hoặc không dương vẫn bị loại. Việc giữ câu ngắn và việc xác định cùng giọng là hai bước riêng. Số thứ tự nhãn không chứng minh có bao nhiêu người và không cần liên tục sau lọc/gộp.

### 3.2. Tự động đối chiếu audio

Điều kiện: `AI_MODE=auto`, `SPEAKER_AUTO_MERGE=true` (mặc định), Nemotron được cấu hình làm diarization local dự phòng và stage chính chưa fallback sang local. Cần có nhãn ngắn tổng thời lượng 0,5–3 giây cùng nhãn tham chiếu ít nhất 8 giây.

```text
Kết quả diarization chính + audio chuẩn hóa
  → lấy tối đa bốn mẫu 2 giây cho mỗi giọng ổn định và các đoạn nhãn ngắn
  → ghép audio đối chiếu riêng, giữ nguyên tốc độ, có khoảng lặng giữa mẫu
  → Nemotron local phân cụm độc lập
  → đối chiếu độ phủ theo thời gian
  → gộp nhãn ngắn nếu chỉ có một nhãn đích đủ bằng chứng
  → áp dụng chỉnh sửa thủ công đã lưu, rồi lưu transcript
```

Chỉ gộp nếu cả nhãn ngắn và nhãn đích khớp cùng giọng tham chiếu với độ phủ ít nhất 80%, giọng cạnh tranh không quá 20%. Hai nhãn có lời nói chồng lấp quá 0,05 giây không được gộp. Giữ nguyên khi có nhiều đích phù hợp, giọng thứ ba độc lập hoặc thiếu bằng chứng. Các tỷ lệ là độ phủ thời gian, không phải xác suất model đúng.

Giới hạn đối chiếu: tối đa tám nhãn, ngân sách audio 60 giây và timeout gọi Nemotron 120 giây. Kết quả được cache bằng SHA-256 audio trích đoạn; audit ở `SPEAKER_AUTO_MERGE` ghi `applied`, `no_confident_match` hoặc `unavailable`, cùng ánh xạ và bằng chứng. Nếu local lỗi hoặc vượt điều kiện trích mẫu, giữ nhãn gốc để pipeline tiếp tục. Không chạy kiểm chứng Nemotron với chính kết quả local Nemotron.

Đây là đối chiếu diarization độc lập trên audio; chưa triển khai hồ sơ speaker embedding lâu dài, đặt tên thật hoặc nhận diện một người qua nhiều cuộc họp. Cơ chế tập trung vào nhãn ngắn bị tách lẻ, không bảo đảm sửa mọi lỗi phân cụm hoặc hai cụm dài cùng giọng.

### 3.3. Gộp thủ công dự phòng

`POST /api/v1/meetings/{meetingId}/speakers/merge` đổi mọi utterance của nhãn nguồn sang nhãn đích trong revision hiện tại. Ánh xạ lưu tại `SPEAKER_CORRECTIONS` trong `pipeline_stage_runs`, không cần thêm bảng. Ánh xạ thủ công được áp dụng lại khi retry cùng revision và ưu tiên hơn kết quả tự động. Không đổi text, source ID hoặc timestamp chỉ vì gộp nhãn; không tự mang ánh xạ sang revision mới.

Giao diện hiện trạng thái bật tự động dựa trên capabilities cấu hình, không phải kết quả xác nhận một lượt gộp. Kết quả thực tế xem trong transcript/audit; form “Chỉnh nhãn thủ công khi cần” được thu gọn.

## 4. Kiểm thử đã thực hiện

| Kiểm tra ngày 29/10/2026 | Kết quả và giới hạn |
| --- | --- |
| API test suite | 60 passed. |
| Worker test suite | 75 passed, có 12 test cho đối chiếu/gộp tự động và ASR progress. Tổng API + worker: 135 passed. |
| Ruff, `pnpm typecheck`, `pnpm lint:web` | Qua; Docker web build qua. |
| E2E quota fallback | Qua trong 82,53 giây: endpoint cloud giả lập HTTP 429; ASR Faster-Whisper, diarization Nemotron và LLM Ollama chạy thật. Audio tiếng Anh tổng hợp; không phải thử tiêu hết quota của key thật. REST/WebSocket smoke qua. |
| E2E gộp thủ công | Qua: một utterance được đổi nhãn, còn hai speaker, evidence không đổi và ánh xạ giữ sau retry. |
| E2E gộp tự động | Qua trong 7,56 giây: tái sử dụng ASR/Gemini cache của mẫu hiện có, gọi Nemotron thật với audio đối chiếu mới; không dùng ánh xạ tay hoặc model giả. |
| Kiểm tra bản ghi hiện tại | 34 utterance, còn `SPEAKER_00` và `SPEAKER_02`; câu tại 01:03 thuộc `SPEAKER_02`; trạng thái `VERIFIED_READY`. |
| ASR upload preview E2E | Preview xuất hiện trước khi worker hoàn tất (95 ký tự ban đầu, sau đó tăng); pipeline batch tạo 37 utterance. |
| Ghi âm preview E2E | Browser gửi đoạn ghi âm, preview đạt 107 ký tự khi meeting vẫn ở `RECORDING`; đổi sang tab ASR không dừng ghi và file đầy đủ upload thành công sau khi bấm dừng. |
| Player audio E2E | Mỗi bước có player riêng; phát artifact dừng audio gốc và phát artifact khác dừng artifact đang chạy. Audio artifact vẫn phát khi đổi tab; audio gốc tiếp tục qua các tab và giữ playback rate 1,25x. URL tải đầu tiên mô phỏng hết hạn được tự làm mới. |

Audit E2E tự động ghi `SPEAKER_01 → SPEAKER_02`, `sourceAgreement=1.0`, `targetAgreement=0.9886`, `manualMappingUsed=false`, `evidencePreserved=true`, `freshReferenceInference=true`, `httpTranscriptVerified=true`. 7,56 giây là thời gian script kiểm tra trên cache ASR, không phải thời gian xử lý toàn bộ video mới.

Artifact cục bộ: [quota fallback](../../artifacts/e2e/auto-fallback.json), [gộp thủ công](../../artifacts/e2e/speaker-merge.json), [gộp tự động](../../artifacts/e2e/speaker-auto-merge.json) và [ảnh giao diện](../../artifacts/e2e/speaker-auto-ui.jpg). Artifact/model/audio phụ thuộc máy thử; báo cáo giữ số liệu tóm tắt để đọc được khi không có các file này.

### Tái kiểm tra

Chạy từ root repository với Docker stack, DB/object storage và các dịch vụ/model local sẵn sàng:

```powershell
.venv\Scripts\python.exe scripts/e2e_auto_fallback.py
.venv\Scripts\python.exe scripts/e2e_speaker_merge.py
.venv\Scripts\python.exe scripts/e2e_speaker_auto_merge.py --source-meeting-id <meeting-id-co-cache-mau>
```

Script cuối cần meeting còn tồn tại với normalized audio, cache Gemini/ASR và tình huống nhãn tách lẻ của mẫu đang kiểm tra; assertions hiện dành cho mẫu `SPEAKER_01 → SPEAKER_02`. Nó tạo meeting thử riêng và suy luận đối chiếu mới, không sửa meeting nguồn. Hai E2E speaker dọn meeting/object thử sau khi chạy. Script quota dùng container API/worker/Redis riêng và endpoint giả lập quota, cần model cache của máy thử.

## 5. Phần chưa được kết luận

Chưa đo WER/DER trên bộ dữ liệu họp tiếng Việt có nhãn đối chứng, tỷ lệ gộp nhầm trên nhiều cuộc họp, độ trễ p95 hoặc hiệu năng video dài. Preview không đảm bảo token streaming khi provider chỉ trả kết quả cuối; ghi âm nhận dạng từng đoạn độc lập và có thể khác batch cuối. Chưa có đăng ký giọng/tên thật hoặc nhận diện xuyên cuộc họp. Các kết quả chức năng ở trên không đóng các mục nghiên cứu này trong [báo cáo Daily Scrum 24/10](report1.md).
