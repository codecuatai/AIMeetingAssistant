# Video 11: kiểm tra thiếu lời và transcript dừng sớm

Ngày kiểm tra: 30/10/2026. Phạm vi: đọc dữ liệu đã lưu, đọc code, trích audio và nhận dạng đối chứng cục bộ; không sửa logic, không gọi lại API ASR tính phí.

## Kết luận đã xác minh

Có hai dạng mất nội dung ở những vị trí xử lý khác nhau. Không đủ bằng chứng để quy tất cả cho model hoặc quota.

1. Ngay đoạn đầu, một số cụm từ vắng mặt trong cache đã parse của Gemini. Chữ của đoạn đầu giữ nguyên qua filter và API, nên thiếu chữ này xảy ra trước bộ lọc và trước giao diện.
2. Bộ lọc của ứng dụng thực sự xóa thêm ba đoạn. Một đoạn lời ngắn ở phút 02:33 bị loại chỉ vì vượt nhẹ ngưỡng tốc độ; hai đoạn cuối bị loại sau khi timestamp đã bất thường.
3. Mốc cuối 14:37 không chứng minh API chỉ xử lý 14 phút audio: cache vẫn chứa một số lời gần cuối video, nhưng gán timestamp sai. Cần kiểm tra đồng thời mất chữ và mất tính đúng đắn của timeline.

## Dữ liệu và cách đối chiếu

- Meeting hiện tại: `576721bc-6ed9-45ef-b1b2-1e63e018b2b4`, revision 1.
- File gốc: `data/raw/vietnamese_scrum_case_11.mp4`, 75.245.775 bytes. SHA-256 khớp asset gốc của meeting: `dd5e5c466c5a69f8387cd957be6bcf59491f28bcaa749b96c6f0304c199022fd`.
- Provider được checkpoint ghi nhận: `api_key / gemini / gemini-3.5-transcribe`.
- Đọc cache theo đúng công thức hash audio + model hiện tại; không gọi `_result` có thể tạo yêu cầu mới khi cache không tồn tại.
- So sánh cache sau parser → checkpoint `SPEECH_TO_TEXT` sau filter → transcript API.
- Trích ba cửa sổ từ cả video gốc và WAV chuẩn hóa: 00:08–00:48, 02:28–02:40, 22:00–22:37.
- Nhận dạng các clip bằng Faster-Whisper `large-v3-turbo` đã có trên máy, CPU/int8, beam 3, không VAD, không dùng ngữ cảnh clip trước. Đây là đối chứng chẩn đoán, không thay provider của ứng dụng.

| Đầu ra | Kết quả |
| --- | --- |
| Audio gốc giải mã và WAV chuẩn hóa | Cùng dài 1.357,0438125 giây, khoảng 22:37 |
| Cache Gemini sau parser, trước filter | 37 đoạn; 2.951 word annotations được giữ; timestamp cuối lớn nhất 887,8 giây |
| Checkpoint sau filter | 34 đoạn; timestamp cuối 877,3 giây |
| Transcript API | 34 đoạn, text từng đoạn bằng checkpoint sau filter |
| Đoạn đầu cache → filter → API | Text bằng nhau |
| Trạng thái meeting | `VERIFIED_READY` dù có bất thường trên |

“Cache sau parser” không phải phản hồi JSON/SSE nguyên bản của Google. Parser có thể đã bỏ annotation trước thời điểm lưu cache. Không thể khôi phục số annotation bị bỏ hoặc text gốc đầy đủ từ cache này.

## Bằng chứng đoạn đầu

Trong cửa sổ 00:08–00:48, nhận dạng đối chứng trên cả audio gốc và audio chuẩn hóa đều trả về:

| Mốc xấp xỉ trong file gốc | Đối chứng | Cache Gemini hiện tại |
| --- | --- | --- |
| 00:14,1–00:14,8 | `Strom Master`, ứng viên thuật ngữ Scrum Master | Sau “mình đang nói” chuyển thẳng sang “trong môi trường” |
| 00:17,8–00:19,1 | `developer team` | Sau “trong môi trường” chuyển sang “Nhưng mà…” |

Đối chứng còn nhận ra các biến thể của Scrum Team ở phần sau của clip. Chưa dùng các cách viết này làm bản chuẩn chính tả: cần người nghe xác nhận thuật ngữ. Tuy nhiên, hai nguồn audio cùng còn thông tin để nhận dạng các cụm trên, trong khi chúng vắng mặt trong cache Gemini. Điều này làm giả thuyết preprocessing đã xóa hẳn các cụm ấy kém phù hợp hơn, nhưng chưa chứng minh preprocessing không ảnh hưởng chất lượng nói chung.

Với hai cụm này, loại trừ được việc filter xóa riêng từ hoặc UI cắt chữ: đoạn chứa chúng vốn đã thiếu trong cache sau parser; đoạn đó không bị filter sửa text và API trả cùng text. Chưa phân biệt được model bỏ từ, text có nhưng thiếu annotation, hoặc cách ghép SSE/parser làm mất annotation, vì phản hồi provider nguyên bản không được lưu.

## Bằng chứng bộ lọc xóa nội dung

Các số thứ tự dưới đây là thứ tự trong cache trước filter; không dùng làm `sourceId` của transcript cuối vì các đoạn được đánh số lại.

| Đoạn cache | Timestamp | Kích thước | Lý do bị loại thực tế |
| --- | --- | --- | --- |
| 5 | 153,00–156,31 giây | 79 ký tự, 20 đơn vị tách bằng khoảng trắng | 6,042 đơn vị/giây > ngưỡng 6 |
| 36 | 881,00–887,80 giây | 979 ký tự, 231 đơn vị | 33,971 đơn vị/giây; timestamp bên trong quay lùi |
| 37 | 16,80–19,90 giây | 174 ký tự, 44 đơn vị | 14,194 đơn vị/giây; lời gần cuối bị gán về đầu file |

Cả ba không khớp điều kiện lặp hoặc chữ ký hallucination. Điều kiện tốc độ là nguyên nhân trực tiếp loại chúng trong dữ liệu hiện tại.

Đoạn 5 bắt đầu bằng “Chờ chờ em một chút…”. Cả clip gốc và clip chuẩn hóa đều được ASR đối chứng nhận ra câu tương ứng khoảng 02:33–02:36, với vài khác biệt từ vựng. Đây là bằng chứng việc xóa cả đoạn đã làm mất lời thực, không chỉ dọn nội dung rỗng. Đếm khoảng trắng ở tiếng Việt thường đếm âm tiết; dùng ngưỡng này như quyết định xóa cứng có thể loại lời nói hợp lệ.

## Bằng chứng timeline hỏng ở phần sau

- Có 8 lần start timestamp quay lùi hơn một giây giữa các word annotations liên tiếp trong cache; chúng tập trung ở đoạn 36–37. Đây là chỉ số chẩn đoán, không mặc định mọi đảo thứ tự nhỏ giữa người nói đều sai.
- Lần quay lùi lớn đầu tiên: từ `887.7` giây xuống `13.0` giây trong cùng đoạn 36.
- Hàm gom nhóm chỉ tách khi đổi speaker hoặc có khoảng nghỉ dương >3 giây, nên chấp nhận các từ quay về đầu timeline vào cùng nhóm. Nhóm có rất nhiều chữ nhưng khoảng thời gian tổng hợp chỉ 6,8 giây rồi bị filter loại.
- Đoạn 37 có câu bắt đầu “Và nếu mà mình làm quản lý…”. Nội dung tương ứng xuất hiện gần 22:16–22:25 trong transcript đối chứng cũ của cùng Video 11 và trong clip cuối vừa trích; cache lại gán đoạn này 16,8–19,9 giây.
- Vì thế, không được lấy `22:37 - 14:37` để kết luận chính xác tám phút lời đều không được model nhận dạng. Một phần lời cuối đã có nhưng bị đặt sai thời gian rồi bị xóa; mức thiếu chữ thật cần đo trên bản chuẩn có người nghe xác nhận.

## Những gì chưa kết luận được

- Chưa có phản hồi provider nguyên bản để xác định điểm phát sinh đầu tiên của timestamp quay lùi và từ bị thiếu.
- Transcript local cũ và đối chứng mới đều là ASR, không phải bản chép do người kiểm duyệt. Clip cuối đối chứng còn phát sinh một câu kêu gọi đăng ký ở cuối; không dùng câu đó làm bằng chứng có lời trong audio.
- Không dùng năng lượng tín hiệu hoặc VAD như bằng chứng mỗi từ đã được nhận dạng đủ.
- Chưa có bằng chứng quota 10K TPM gây ra kiểu cắt ở phút 14. Theo [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), vượt hạn mức tạo lỗi rate limit và quota áp dụng theo project. Không đồng nhất TPM với số token output tối đa.
- Video 22:37 nằm dưới giới hạn 30 phút khi bật timestamp/diarization mà [tài liệu transcription](https://ai.google.dev/gemini-api/docs/transcribe) công bố. Tài liệu cũng lưu ý bật word timestamps có thể giảm độ chính xác. Đây là giả thuyết cần A/B, không phải kết luận cho lần chạy hiện tại.

## Bằng chứng lưu cục bộ

Trong thư mục đã được ignore `artifacts/e2e/pcm-streaming-2026-10-30/asr-gap-audit/` có transcript tham chiếu, `current-stages-and-cache.json`, `audit-summary.json`, các clip `original-*.wav`/`normalized-*.wav` và `independent-clip-asr.json`. Không đưa toàn bộ transcript/audio hoặc credential vào tài liệu tracked.

Kế hoạch điều tra tiếp và sửa hai lỗi: [ASR đầy đủ nội dung và đúng timeline](../features/asr-completeness-and-missing-speech-plan.md).
