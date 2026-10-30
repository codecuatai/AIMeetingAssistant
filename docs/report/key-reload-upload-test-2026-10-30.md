# Build lại, nạp key mới và kiểm thử upload

Ngày: 30/10/2026.

## Kết quả

Đã build và tạo lại API, web và cả 3 Celery worker. So sánh fingerprint trong bộ nhớ xác nhận credential hiệu lực của tất cả service liên quan khớp `.env`; không ghi key hoặc fingerprint vào báo cáo.

Luồng upload đã vượt qua lỗi quota và hoàn thành pipeline, nhưng chưa nghiệm thu độ đầy đủ/chính xác của transcript cho file dài.

| Kiểm tra                               | Kết quả                                                                                           |
| -------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Build API/web/worker                   | Passed; service chạy lại bình thường                                                              |
| Runtime nhận credential mới            | Passed: API và 3 worker                                                                           |
| Key thứ nhất và thứ hai với model file | HTTP 429; phản hồi ghi hết 25 requests/ngày của Free Tier                                         |
| Key thứ ba với model file              | Nhận yêu cầu thành công                                                                           |
| Pipeline file từng bị lỗi              | `VERIFIED_READY`, revision 3; mọi stage completed                                                 |
| Transcript trả về qua API/UI           | 34 đoạn, 10.828 ký tự, 3 nhãn người nói; UI ASR/diarization hiện “Đã xong”                        |
| Realtime với key mới                   | Passed trên đoạn thử 20 giây; chữ đầu trong DOM ~763 ms, 34 partial updates, không lỗi JavaScript |
| Worker regression tests                | 84 tests passed; Ruff passed                                                                      |

Số liệu tổng hợp không chứa transcript/key: [JSON kết quả](key-reload-upload-test-2026-10-30.json). Bằng chứng chi tiết và ảnh UI nằm ở `artifacts/e2e/pcm-streaming-2026-10-30/`, đã ignore khỏi Git.

## Lỗi code đã sửa

Provider trước đây xoay key giữa các yêu cầu, nhưng một yêu cầu gặp quota kết thúc ngay. Một task/runner mới lại khởi tạo pool từ đầu, nên retry có thể tiếp tục dùng key đầu dù key cuối còn hạn mức.

`GeminiSpeechProvider._recognize` nay thử mỗi credential đã cấu hình tối đa một lần khi gặp lỗi quota. Upload, interaction và polling trong cùng một attempt giữ nguyên key. Partial của attempt lỗi được rút về prefix của những chunk đã hoàn tất trước khi thử key tiếp theo. Lỗi không phải quota truyền lên ngay; chỉ báo hết hạn mức toàn bộ sau khi đã thử hết pool. Giữ `AI_MODE=api_key`, không tự đổi sang local.

Kiểm thử bao phủ: hai key hết quota rồi key thứ ba thành công; toàn bộ key hết quota với số lần thử giới hạn; lỗi không phải quota không bị che; prefix được giữ và partial lỗi bị rút; cùng một key được giữ xuyên upload/interaction trong một attempt.

## Bất thường chất lượng còn lại

Audio chuẩn hóa dài khoảng **1.357 giây (22 phút 37 giây)**, trong khi timestamp cuối của transcript sau filter chỉ tới **877,3 giây (14 phút 37 giây)**. Cache ASR trước filter có 37 đoạn, timestamp lớn nhất 887,8 giây và có một đoạn cuối quay về mốc 16,8–19,9 giây. Vì vậy, kết quả timestamp/coverage đang có bất thường, không thể coi trạng thái `VERIFIED_READY` là bằng chứng đã nhận dạng đầy đủ cả file.

Đã thử tăng ngân sách output theo giới hạn model, tạo cache mới và chạy revision mới; kết quả vẫn có cùng bất thường. Thay đổi thử nghiệm đó đã được rút lại vì chưa chứng minh cải thiện. Bản chạy giữ thay đổi đã xác minh có tác dụng: thử key kế tiếp khi quota.

Bản Gemini API cũ của cùng audio cũng có 34 đoạn và timestamp cuối 877,3 giây; hiện tượng không chỉ xuất hiện sau lần thay credential này. Cần đối chiếu audio/text, kiểm tra annotation từ provider và đánh giá cách xử lý file dài trước khi khẳng định chất lượng transcript đạt yêu cầu.

Nhánh tạo biên bản đã chạy xong, có 4 technical topics và không có action item. Không dùng trạng thái completed để khẳng định nội dung tóm tắt đã được người dùng duyệt.

## Tham chiếu

Google áp dụng quota theo project và model, nên thay key không tự chứng minh project có thêm quota. [Tài liệu rate limits](https://ai.google.dev/gemini-api/docs/rate-limits). Kết quả 25 lượt/ngày ở trên là phản hồi thực tế của hai credential được thử, không phải hạn mức chung cho mọi tài khoản.
