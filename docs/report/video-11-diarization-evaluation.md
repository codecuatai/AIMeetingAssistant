# Đánh giá pyannote diarization trên video 11

**Ngày chạy:** 23/10/2026

**Kết luận:** Model chạy được và gán hai nhãn người nói. Chưa đủ dữ liệu tham chiếu để khẳng định độ chính xác của từng nhãn hoặc tính DER.

## 1. Đầu vào và cấu hình

- Video: `data/raw/vietnamese_scrum_case_11.mp4`, 75.245.775 byte, khoảng 22,6 phút. SHA-256: `dd5e5c466c5a69f8387cd957be6bcf59491f28bcaa749b96c6f0304c199022fd`.
- Lượt thử mới: meeting `fc1254da-9503-4c6f-80d6-1465a5bd93a3`; xem transcript tại <http://localhost:3000/meetings/fc1254da-9503-4c6f-80d6-1465a5bd93a3>.
- Video gốc và audio chuẩn hóa có SHA-256 trùng với lượt cũ `a9ab276c-5aa8-414e-9e80-8bfe088057e0`. Audio chuẩn hóa có SHA-256 `32d2e1b7e76ffb5b9f97897c2117edd2d0e004e65315f200d699bacab49ef804`.
- ASR: `kiendt/PhoWhisper-large-ct2`, `int8`, ngôn ngữ tiếng Việt theo cấu hình worker. Diarization: `pyannote/speaker-diarization-community-1`, không ép trước số speaker (`DIARIZATION_NUM_SPEAKERS` để trống). Worker dùng CPU; `torch.cuda.is_available()` trả `False`.
- Máy chạy: Intel Core i5-12450HX, 8 nhân/12 luồng. Token Hugging Face hợp lệ và đã được cấp quyền tải checkpoint; giá trị token không được ghi trong báo cáo.

## 2. Kết quả chạy thật

| Giai đoạn | Trạng thái | Thời gian |
| --- | --- | ---: |
| Media ingestion | Hoàn tất | 0,2 giây |
| Audio preprocessing | Hoàn tất | 24,9 giây |
| ASR PhoWhisper-large | Hoàn tất | 1.288,7 giây (21 phút 28,7 giây) |
| Pyannote diarization và căn chỉnh | Hoàn tất | 1.085,3 giây (18 phút 5,3 giây) |
| RAG indexing | Hoàn tất | 0,1 giây |
| Intelligence/tóm tắt LLM | Thất bại | `HTTP Error 400: Bad Request` |

Tại các lần quan sát trong lúc pyannote chạy, **toàn bộ worker container** dùng khoảng 5,7–6,8 GiB RAM và 550–590% CPU theo `docker stats` (xấp xỉ 5,5–5,9 luồng CPU); đây là mẫu quan sát, không phải giá trị đỉnh. Lượt thử cũ cũng thất bại ở bước Intelligence với HTTP 400, nên lỗi tóm tắt là vấn đề riêng; nó không xóa transcript hay kết quả diarization đã lưu. Trạng thái meeting thử hiện là `FAILED` vì bước cuối này.

## 3. Phân bố người nói trong transcript

| Chỉ số | Kết quả |
| --- | ---: |
| Đoạn ASR mới | 44 |
| `SPEAKER_00` | 11 đoạn; tổng độ dài đoạn 299,7 giây |
| `SPEAKER_01` | 32 đoạn; tổng độ dài đoạn 970,1 giây |
| `SPEAKER_UNKNOWN` | 1 đoạn; 27,2 giây |
| Lượt hiển thị theo quy tắc cùng nhãn và nghỉ không quá 3 giây | 6 (`SPEAKER_00`: 2; `SPEAKER_01`: 3; unknown: 1) |
| Điểm chuyển nhãn giữa các lượt hiển thị | 4, tính cả lượt unknown |

Các mốc chuyển nhãn để nghe kiểm tra: **04:44** (`00 → 01`), **06:45** (`01 → 00`), **07:15,8** (`00 → UNKNOWN`) và **07:44,8** (`UNKNOWN → 01`). Đây là mốc gán cho *đoạn ASR*, không phải ranh giới đổi giọng chính xác đến từng từ. Nhãn `SPEAKER_00`/`01` chỉ có ý nghĩa trong video này, không xác định tên thật.

## 4. So sánh với bản cũ và giới hạn chất lượng

Bản cũ dùng provider `energy`: **246/246 đoạn đều là `SPEAKER_00`**, và quy tắc hiển thị mới chỉ tạo 3 lượt rất dài. Bản thử pyannote đã có hai nhãn và một đoạn không chắc chắn, giải quyết được hiện tượng *toàn bộ transcript cùng một nhãn* trên video này.

Hai lượt chạy tạo **số đoạn ASR khác nhau** (246 so với 44), dù audio đầu vào giống hệt. Vì vậy số lượt hiển thị và số lần đổi nhãn không phải thước đo trực tiếp để kết luận pyannote chính xác hơn bao nhiêu. Chưa có bản gán người nói tham chiếu được nghe và đánh dấu thủ công; **không thể tính DER hay tỷ lệ gán đúng** từ đầu ra model một mình.

Độ phân giải ASR của lượt mới là vấn đề lớn: trung vị mỗi đoạn **30 giây**, **40/44 đoạn dài hơn 20 giây**, đoạn dài nhất 47,2 giây. Code hiện chỉ gán **một nhãn cho cả đoạn ASR** theo thời gian chồng lấp. Nếu hai người đổi lượt ở giữa đoạn dài, lời của họ vẫn nằm chung một hàng hoặc bị gán `SPEAKER_UNKNOWN`; ví dụ đoạn **07:15,8–07:43** dài 27,2 giây là unknown. Do đó giao diện đã gộp các đoạn liên tiếp cùng speaker, nhưng chưa đạt mức “người này nói xong đúng lúc nào thì sang speaker khác” ở ranh giới từng từ.

Đọc mẫu transcript còn thấy các thuật ngữ tiếng Anh trong chủ đề Scrum/QA/automation bị ghi theo âm tiếng Việt, và có một đoạn chỉ chứa dấu `.` dài 0,3 giây. Đây là lỗi chất lượng ASR/chuẩn hóa văn bản, tách biệt với diarization.

## 5. Đề xuất sau lượt thử

1. Giữ pyannote làm provider cho các meeting mới; `.env` local hiện đã đặt `DIARIZATION_PROVIDER=pyannote`. Việc chia transcript tại ranh giới speaker dựa trên timestamp mức từ đã được triển khai và chạy lại ở phần 6–7.
2. Nghe và đánh dấu thủ công một số khoảng quanh 04:44, 06:45, 07:15,8 và 07:44,8; tạo reference turns rồi tính DER và lỗi gán nhãn ở mức đoạn. Chưa nên dùng các số lượng nhãn ở trên như một chỉ số độ chính xác.
3. Nếu cần tốc độ gần thời gian thực, kiểm tra image có GPU và đo lại; lượt CPU này mất hơn 18 phút chỉ cho diarization, cộng hơn 21 phút ASR.
4. Điều tra riêng lỗi `INTELLIGENCE` HTTP 400 để meeting đạt trạng thái hoàn tất; lỗi này đã có ở lượt cũ và không phải lỗi tải hay suy luận pyannote.

## 6. Kiểm tra lại vùng bị gộp trong ảnh (5 phút đầu)

Sau khi phát hiện một khối `SPEAKER_00` chứa lời của nhiều người, worker đã được sửa để lấy timestamp **từng từ** từ Faster-Whisper. Bước căn chỉnh giờ so thời gian từng từ với lượt nói độc lập của pyannote, tách tại nơi nhãn thay đổi, rồi giữ các từ liên tiếp của cùng người trong một phát ngôn. Mã dẫn chứng sau khi tách được đánh số lại `s1`, `s2`, ... để API chấp nhận. Với ASR provider không có timestamp từng từ, đoạn chứa nhiều speaker đáng kể được để `SPEAKER_UNKNOWN` thay vì gán chắc chắn cho một người.

- Tệp thử: 5 phút đầu cắt từ chính video 11, lưu cục bộ tại `data/local/diagnostics/video11-first5min.mp4`; SHA-256 `91c98efc91f5f5c60d07c5dd2a8696d81689045ed4861e1ef0c6b897713fca34`.
- Meeting thử: `4d0553fd-e146-4004-9908-f950cd518a11`, xem tại <http://localhost:3000/meetings/4d0553fd-e146-4004-9908-f950cd518a11>.
- ASR: **13 đoạn**, tất cả đều có timestamp mức từ, tổng **931 từ**; thời gian **213,5 giây**.
- Pyannote và căn chỉnh: **326,9 giây**. Sau tách có **46 phát ngôn**: `SPEAKER_00` 23, `SPEAKER_01` 12, `SPEAKER_UNKNOWN` 11. API transcript đã trả lại được cả 46 phát ngôn.
- Ví dụ ranh giới được tách: khoảng **02:26** chuyển sang `SPEAKER_01`; khoảng **02:44** về `SPEAKER_00`; khoảng **03:14** lại sang `SPEAKER_01`. Bản cũ gán một nhãn cho cả cửa sổ ASR dài nên không thể biểu diễn những chỗ chuyển giọng này.

**Giới hạn còn lại:** Có các đoạn rất ngắn (ví dụ một từ ở 00:32,7–00:33,1) bị pyannote gán nhãn khác, và một số từ rơi vào `SPEAKER_UNKNOWN`. Mốc đổi giọng và số người đúng thực tế chưa được xác nhận bằng bản nghe gán nhãn thủ công. Việc chia theo từ giải quyết lỗi *gộp nhiều lượt nói vào một đoạn ASR*; chất lượng nhận diện giọng vẫn phụ thuộc pyannote, chất lượng âm thanh và timestamp ASR.

## 7. Chạy lại toàn bộ meeting video 11 trên trang cũ

Meeting `fc1254da-9503-4c6f-80d6-1465a5bd93a3` đã được xử lý lại tại revision 1 với code timestamp mức từ. Checkpoint trong PostgreSQL còn nhưng một số object audio cũ đã mất khỏi LocalStack; trước khi chạy, video gốc trong `data/raw` đã được đưa lại vào kho media và audio chuẩn hóa được dựng lại. Bản transcript 44 đoạn cũ được sao lưu cục bộ tại `data/local/diagnostics/video11-transcript-before-word-alignment.json`.

| Chỉ số | Kết quả chạy lại |
| --- | ---: |
| ASR PhoWhisper-large với timestamp mức từ | 49 đoạn, 5.157 từ; 969,6 giây |
| Pyannote | 307 lượt nói; 987,7 giây |
| Transcript sau chia tại ranh giới speaker | 182 phát ngôn |
| `SPEAKER_00` | 40 phát ngôn |
| `SPEAKER_01` | 91 phát ngôn |
| `SPEAKER_UNKNOWN` | 51 phát ngôn, trong đó 45 đoạn dài không quá 2 giây |
| Chỉ mục RAG cập nhật | 20 chunks |

API `/transcript` đã trả 200 với đủ **182** phát ngôn; các `sourceId` là duy nhất và mọi khoảng thời gian đều có `startTime < endTime`. Ở 5 phút đầu, khối dài trong ảnh nay tách ở khoảng **01:36** (một từ chưa chắc), **02:21–02:26** (đổi nhãn ngắn rồi sang lời người khác), **02:43** và nhiều chỗ về sau. Các từ `SPEAKER_UNKNOWN` được để riêng để tránh tự nhận chắc giọng khi thời gian chồng lấp không đủ rõ. Khi cùng một nhãn tiếp tục nói và khoảng nghỉ không quá 3 giây, giao diện vẫn gom các phát ngôn liên tiếp thành một lượt.

Meeting cũ vẫn có trạng thái tổng thể `FAILED` vì checkpoint `INTELLIGENCE`/LLM của lần chạy trước lỗi HTTP 400; **transcript, diarization và RAG đã được cập nhật**. Hai nhãn speaker là dự đoán của model, không phải tên thật hoặc đánh giá độ chính xác. Chưa có transcript gán nhãn thủ công để tính DER; đặc biệt những từ ngắn và các đoạn `SPEAKER_UNKNOWN` nên được nghe kiểm tra trước khi dùng làm bằng chứng xác định người nói.

## 8. Chế độ ASR và thử khoảng số speaker

Sau khi người dùng xác nhận tập trung vào ASR, cấu hình cục bộ được đặt `ENABLE_LLM_FEATURES=false`. Worker chỉ chạy media, ASR và diarization rồi lưu trạng thái `TRANSCRIPT_READY`; không tự gọi extractor, RAG hay xuất biên bản. API trả `409` khi gọi tóm tắt, việc cần làm, quyết định, hỏi đáp hoặc xuất biên bản. Trên web, bốn tab tương ứng vẫn hiện và báo tạm tắt khi mở; nút trong tab không gửi yêu cầu AI. Đây là cờ cấu hình, có thể bật lại sau.

Luồng chạy lại nhận diện người nói theo khoảng số người đã được thêm tại `POST /api/v1/meetings/{meetingId}/diarization/retry`. Yêu cầu gồm `minSpeakers` và `maxSpeakers`; worker đọc audio chuẩn hóa và checkpoint `SPEECH_TO_TEXT` cũ, chạy lại pyannote, căn chỉnh theo timestamp từng từ và cập nhật transcript. ASR không chạy lại. Tab bản ghi có ô chọn khoảng và nút chạy lại. Cấu hình mặc định của cuộc họp mới vẫn để pyannote tự ước lượng số người, tránh ép tối thiểu ba người cho mọi audio.

Lượt thử video 11 gửi khoảng **3–6 người** lúc 14:50:41 UTC ngày 23/10/2026, task `e11dedcb-23d6-4d3d-bca6-5dc515d4b8bc`, meeting `fc1254da-9503-4c6f-80d6-1465a5bd93a3`, revision 1. Trước lượt này, checkpoint ASR đã hoàn thành và transcript có 182 phát ngôn: 40 nhãn `SPEAKER_00`, 91 nhãn `SPEAKER_01`, 51 nhãn `SPEAKER_UNKNOWN`. `SPEAKER_UNKNOWN` thể hiện chỗ căn chỉnh thiếu bằng chứng, không có nghĩa là một người thứ ba; hệ thống không tự đổi chúng thành `SPEAKER_02`.

### Kết quả thực tế

Task thành công sau **985 giây (16 phút 25 giây)** trên CPU, trả `speakerCount=3`. Checkpoint ASR vẫn là checkpoint cũ; chỉ chạy lại pyannote và căn chỉnh. Ngay sau pyannote, transcript có 167 phát ngôn: `SPEAKER_00` 24, `SPEAKER_01` 64, `SPEAKER_02` 28, `SPEAKER_UNKNOWN` 51. Như vậy giới hạn 3–6 tạo ra nhãn thứ ba nhưng **không tự giải quyết** 51 đoạn thiếu bằng chứng ở mức từ.

Để một từ ngắn không tự tạo hàng `UNKNOWN` giữa lời nói liên tục của cùng một người, bước căn chỉnh nay nối khoảng trống khi **đúng một** phát ngôn `UNKNOWN` dài tối đa 2 giây nằm giữa hai phát ngôn cùng speaker đã biết, và khoảng cách tới mỗi bên tối đa 0,5 giây. Không áp dụng khi hai bên khác nhãn, khi thiếu một bên hoặc khi khoảng trống dài hơn. Quy tắc này gán lại 28 phát ngôn mà không chạy ASR hay pyannote thêm lần nữa.

| Nhãn sau khi nối khoảng trống | Số phát ngôn | Tổng thời lượng phát ngôn |
| --- | ---: | ---: |
| `SPEAKER_00` | 27 | 266,4 giây |
| `SPEAKER_01` | 87 | 626,9 giây |
| `SPEAKER_02` | 30 | 344,3 giây |
| `SPEAKER_UNKNOWN` | 23 | 30,9 giây |

Tổng cộng **167 phát ngôn**, 167 `sourceId` duy nhất; giao diện gom thành khoảng **70 lượt nói** với ngưỡng nghỉ tối đa 3 giây. Nhãn `SPEAKER_02` có nhiều vùng dài, chẳng hạn **12:04–12:32**, **16:40–17:10**, **17:40–18:10** và **20:11–20:41**, nên không chỉ là vài từ rời. Tuy vậy `minSpeakers=3` là ràng buộc đầu vào: kết quả ba cụm **chưa chứng minh** thực tế có đúng ba người. Cần nghe các khoảng này và gán nhãn tham chiếu để biết cluster thứ ba có đúng một giọng riêng hay là một giọng cũ bị tách đôi.

API transcript trả đầy đủ 167 phát ngôn, trạng thái meeting là `TRANSCRIPT_READY`, trang meeting trả HTTP 200. `/summary` và `/chat` trả HTTP 409 trong chế độ ASR. Các checkpoint `INTELLIGENCE` và `RAG_INDEXING` cũ đã được bỏ sau khi đổi nhãn speaker, để nếu sau này bật lại LLM thì nội dung dẫn xuất được dựng từ transcript mới. **23 đoạn `SPEAKER_UNKNOWN` còn lại vẫn phải giữ nhãn chưa xác định** vì không thỏa điều kiện nối an toàn; không nên đặt tên `SPEAKER_03` cho chúng chỉ để lấp chỗ trống.
