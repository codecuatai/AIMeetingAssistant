# Báo cáo tính năng: gán tên và nhận diện người nói qua nhiều cuộc họp

## 1. Tính năng này giải quyết việc gì?

Sau khi xử lý một cuộc họp, hệ thống hiện có thể chia lời nói thành các nhãn như `SPEAKER_00` và `SPEAKER_01`. Các nhãn này chỉ có nghĩa **trong cuộc họp đó**. `SPEAKER_00` của cuộc họp hôm nay không nhất thiết là `SPEAKER_00` của cuộc họp ngày mai.

Tính năng đề xuất hoạt động như sau: lúc đầu hệ thống **chưa biết người nói là ai**; nó chỉ chia âm thanh thành `SPEAKER_00`, `SPEAKER_01`... Người quản lý cuộc họp (manager hoặc host) nghe và gán tên thật cho từng nhãn. Hệ thống lưu đặc điểm giọng nói gắn với tên đó vào cơ sở dữ liệu. Từ cuộc họp sau, khi giọng mới khớp đủ chắc chắn với hồ sơ đã lưu, hệ thống **tự gán tên người đó vào bản ghi**. Chỉ khi không nhận diện đủ chắc chắn, hệ thống mới để **Chưa xác định** cho manager xử lý.

**Trạng thái ngày 29/10/2026:** đã có ASR, diarization, gộp nhãn thủ công và tự đối chiếu bằng Nemotron local để gộp nhãn giọng ngắn bị tách lẻ **trong cùng bản ghi**. Chức năng manager gán tên thật, lưu hồ sơ giọng và tự nhận diện tên giữa các cuộc họp **chưa được triển khai**. Các phần đăng ký/nhận diện giọng bên dưới vẫn là đề xuất; xem [báo cáo cập nhật](../report/ai-auto-and-speaker-corrections-2026-10-29.md) cho phạm vi đã làm.

## 2. Ví dụ dễ hình dung

| Thời điểm | Manager thấy gì? | Hệ thống làm gì? |
| --- | --- | --- |
| Cuộc họp đầu tiên | `SPEAKER_00` và `SPEAKER_01` trong bản ghi | Chia audio theo giọng, chưa biết tên thật. |
| Manager xem lại | Nghe vài đoạn và gán `SPEAKER_00 → Nguyễn An`, `SPEAKER_01 → Trần Bình` | Lưu tên và tạo hồ sơ giọng từ những đoạn audio đã xác nhận. |
| Cuộc họp tiếp theo | Bản ghi có thể lại có `SPEAKER_00`, `SPEAKER_01`, nhưng thứ tự khác | So sánh giọng trong cuộc họp mới với hồ sơ đã lưu, rồi tự hiển thị tên Nguyễn An hoặc Trần Bình nếu khớp đủ chắc chắn. |
| Giọng mới hoặc audio khó nghe | **Chưa xác định** | Đề nghị manager xác nhận, không tự gán một tên thiếu căn cứ. |

Khi manager gán tên, hệ thống thực hiện **hai việc**: cập nhật tên cho speaker trong cuộc họp hiện tại và lưu hồ sơ giọng từ audio đã xác nhận vào cơ sở dữ liệu để dùng ở các cuộc họp sau. Nếu audio quá ngắn hoặc quá nhiễu để tạo hồ sơ đáng tin cậy, hệ thống báo cần thêm mẫu giọng; tên trong cuộc họp hiện tại vẫn được lưu.

## 3. Các khái niệm cần biết

| Thuật ngữ | Giải thích bằng ngôn ngữ thông thường |
| --- | --- |
| ASR | Nghe audio và chép thành chữ, kèm thời gian. |
| Diarization | Xác định *ai nói lúc nào* trong một bản ghi; kết quả là các nhãn tạm như `SPEAKER_00`. |
| Speaker embedding / vector giọng | Một dãy số ngắn mô tả đặc điểm giọng nói. Nó không phải bản chép lời và không phải tên người. |
| Đăng ký giọng (enrollment) | Lưu một hoặc nhiều vector giọng đã được manager xác nhận là của một người cụ thể. |
| Nhận diện người nói (identification) | So sánh giọng mới với các hồ sơ đã đăng ký để tự gán tên khi đủ chắc chắn. |

**Không cần huấn luyện lại model mỗi khi manager gán tên.** Model trích xuất vector giọng đã được huấn luyện sẵn; sản phẩm chỉ lưu vector tham chiếu và so sánh. Chỉ cân nhắc huấn luyện hoặc tinh chỉnh model khi có dữ liệu đánh giá đủ lớn cho thấy model hiện tại không đạt yêu cầu.

## 4. Cách tính năng hoạt động

### 4.1. Cuộc họp dùng để đăng ký giọng

```text
Audio cuộc họp
  ├─ ASR → nội dung lời nói và mốc thời gian
  └─ Diarization → đoạn nào thuộc SPEAKER_00, SPEAKER_01...
                    ↓
             Manager nghe và gán tên
                    ↓
       Chọn các đoạn chỉ có một người nói, đủ rõ
                    ↓
       Model chuyển giọng thành vector đặc trưng
                    ↓
       Lưu hồ sơ: người + vector + thông tin model
```

Nên chọn nhiều đoạn nói rõ của cùng người rồi tổng hợp thành hồ sơ giọng. Bỏ qua đoạn quá ngắn, nhiều nhiễu, tiếng cười hoặc hai người nói chồng nhau. Văn bản ASR giúp manager tìm đoạn để nghe, nhưng **vector phải lấy từ âm thanh**.

### 4.2. Các cuộc họp sau

1. Diarization lại chia audio thành các nhãn tạm của **cuộc họp mới**.
2. Với mỗi nhãn, hệ thống chọn các đoạn giọng rõ và tạo vector bằng **cùng model và cùng phiên bản** đã dùng cho hồ sơ tham chiếu.
3. Hệ thống tính mức giống nhau giữa vector mới và các hồ sơ, thường bằng *cosine similarity*.
4. Nếu kết quả tốt nhất vượt ngưỡng đã hiệu chỉnh và hơn kết quả thứ hai đủ rõ, hệ thống **tự gán tên** cho nhãn speaker đó trong cuộc họp mới. Nếu không, giữ **Chưa xác định**.
5. Manager có thể sửa tên bị gán nhầm hoặc gán tên cho người mới. Chỉ dùng các đoạn được manager xác nhận để bổ sung hồ sơ giọng; không tự học từ một kết quả nhận diện chưa được kiểm tra.

Ví dụ: giọng của `SPEAKER_01` trong cuộc họp mới khớp rõ với hồ sơ Nguyễn An. Transcript tự hiển thị **“Nguyễn An”** cho các đoạn thuộc `SPEAKER_01`. Hệ thống vẫn lưu nhãn gốc `SPEAKER_01` và đánh dấu tên này là **“tự nhận diện”** để manager có thể sửa nếu cần.

Không có một ngưỡng cosine dùng đúng cho mọi model, microphone và môi trường. Ngưỡng phải được chọn từ dữ liệu họp thật, với mục tiêu ưu tiên giảm gán nhầm người hơn là cố đặt tên cho mọi đoạn.

## 5. Công nghệ và cách ghép vào dự án

| Thành phần | Dự án đang có | Cần phát triển cho tính năng này |
| --- | --- | --- |
| Audio và ASR | Audio được chuẩn hóa; ASR tạo transcript có timestamp. | Dùng lại audio và mốc thời gian đã có. |
| Diarization | Worker hỗ trợ `energy`, `pyannote` và `nemotron`; kết quả gồm nhãn speaker theo cuộc họp. | Giữ kết quả diarization làm đầu vào chọn mẫu giọng. Model `energy` chỉ tìm vùng có tiếng, nên cần provider thật sự phân biệt nhiều người trước khi đăng ký giọng. |
| Model vector giọng | Chưa có luồng lưu vector giọng lâu dài. Provider Nemotron hiện chỉ đọc các đoạn `start`, `end`, `speaker` từ API. | Thêm một bộ trích xuất *speaker embedding* chạy trên các đoạn audio đã chọn. Có thể thử model của [pyannote.audio](https://github.com/pyannote/pyannote-audio) hoặc một model speaker embedding khác; chọn một model sau khi đánh giá trên dữ liệu thực tế. |
| So khớp | Chưa có. | Chuẩn hóa vector, so sánh cosine, áp ngưỡng nhận diện và ngưỡng chênh lệch giữa hai ứng viên. Lưu model/version để không so sánh lẫn vector từ hai model khác nhau. |
| Giao diện | Transcript đang hiển thị `SPEAKER_00`... và có nút chạy lại diarization. | Thêm thao tác nghe mẫu, chọn/tạo người, hiển thị tên tự nhận diện và sửa gán nhầm. |
| Dữ liệu | Bảng `speakers` trong migration có `display_name` và `voice_sample_asset_id`, nhưng phạm vi của bảng là **một meeting**. | Tạo hồ sơ người/giọng ở phạm vi tổ chức và bảng ánh xạ từ `meeting + revision + speaker label` tới hồ sơ đó. Không dùng `SPEAKER_00` làm ID người lâu dài. |

Lựa chọn thực tế cho bản đầu là dùng **một model embedding độc lập** cho cả đăng ký và nhận diện, dù cuộc họp được diarize bằng pyannote hay Nemotron. Cách này không phụ thuộc việc provider diarization có xuất vector nội bộ hay không. [Tài liệu model embedding của pyannote](https://huggingface.co/pyannote/embedding) minh họa việc trích xuất vector từ một đoạn audio và so sánh bằng cosine; cần kiểm tra tương thích phiên bản, điều kiện truy cập và giấy phép trước khi chọn checkpoint cụ thể.

### Dữ liệu tối thiểu cần lưu

- **Hồ sơ người:** ID ổn định, tên hiển thị, phạm vi tổ chức, trạng thái hoạt động.
- **Mẫu giọng:** ID người, vector hoặc mẫu audio được phép lưu, model và phiên bản, thời điểm tạo, nguồn cuộc họp/đoạn audio, trạng thái được manager xác nhận.
- **Ánh xạ theo cuộc họp:** ID cuộc họp, pipeline revision, nhãn speaker tạm, ID người được gán, nguồn gán (`manager` hoặc `auto`), điểm tương đồng và trạng thái xác nhận.
- **Lịch sử sửa/xóa:** ai đổi tên, ai xác nhận, lúc nào; xóa hồ sơ giọng phải ngừng nhận diện người đó trong các cuộc họp tiếp theo.

Vector giọng ở đây **khác** vector của transcript dùng cho tìm kiếm nội dung (`pgvector` trong thiết kế dữ liệu). Không dùng vector của câu chữ để nhận diện người nói và không trộn vector tạo từ các model giọng khác nhau.

### Điểm nối kỹ thuật đề xuất

1. **Worker:** sau diarization, chọn các đoạn audio theo từng nhãn speaker và gọi một `SpeakerEmbeddingProvider` mới. Việc này dùng audio đã chuẩn hóa, không lấy vector từ văn bản ASR. Kết quả nên chứa `meetingId`, `revision`, `speakerLabel`, vector, model version và lý do loại các đoạn không đạt chất lượng.
2. **Database:** migration mới tạo hồ sơ người dùng lại qua nhiều cuộc họp, các mẫu/vector đã xác nhận và ánh xạ theo meeting/revision. Bảng `speakers` hiện tại có thể tiếp tục đại diện cho speaker trong một meeting, nhưng cần liên kết tới hồ sơ người lâu dài. Với số người nhỏ trong một tổ chức, so sánh trực tiếp với từng hồ sơ là đủ cho bản đầu; chỉ thêm chỉ mục tìm vector khi đo thấy thực sự cần.
3. **API:** thêm thao tác lấy danh sách speaker của meeting, gán/sửa/xóa tên và quản lý hồ sơ giọng. API transcript trả thêm `displayName`, `identityStatus` (`auto` hoặc `manager`) và `matchScore` (khi có), nhưng vẫn giữ `speakerLabel` để truy vết nhãn gốc.
4. **Web:** tab transcript hiển thị tên tự nhận diện hoặc tên manager đã gán. Manager được nghe mẫu và sửa tên tại một chỗ; sau khi lưu, bộ lọc speaker và mọi đoạn liên quan cùng cập nhật.
5. **Xử lý lại:** mỗi lần chạy diarization mới tạo revision mới cho ánh xạ. Tên đã xác nhận ở revision cũ chỉ là dữ liệu tham khảo để manager xem lại, không tự gán theo số thứ tự nhãn.

## 6. Giao diện và hành vi mong muốn

Trong tab bản ghi, mỗi speaker có thể có ba trạng thái: **Chưa xác định**, **tên do hệ thống tự nhận diện**, **tên do manager gán hoặc sửa**. Ở lần đầu, manager bấm vào nhãn, nghe các đoạn mẫu, tìm hoặc tạo tên người, rồi lưu. Một thao tác gán tên phải cập nhật mọi đoạn của cùng nhãn trong **cuộc họp hiện tại** và tạo hồ sơ giọng để nhận diện ở các cuộc họp sau.

Nếu người dùng chạy lại diarization, số nhãn hoặc thứ tự nhãn có thể thay đổi. Ánh xạ cũ phải gắn với revision cũ; hệ thống yêu cầu kiểm tra lại kết quả mới, không tự mang `SPEAKER_00 → tên` sang revision mới.

Khi kết quả nhận diện mơ hồ, giao diện hiển thị **Chưa xác định**, kèm nút nghe và gán tên. Tên tự gán phải có dấu hiệu “tự nhận diện” để phân biệt với tên do manager đã xác nhận.

## 7. Kế hoạch phát triển theo giai đoạn

| Giai đoạn | Việc cần làm | Kết quả có thể kiểm tra |
| --- | --- | --- |
| 1. Gán tên thủ công | API lưu ánh xạ theo meeting/revision; UI nghe và gán tên cho nhãn speaker. | Manager gán `SPEAKER_00 → Nguyễn An`; toàn bộ transcript của meeting hiển thị tên đúng, kể cả sau khi tải lại trang. |
| 2. Đăng ký giọng | Chọn đoạn audio sạch, chạy model embedding, lưu hồ sơ giọng đã xác nhận và phiên bản model. | Hồ sơ Nguyễn An có thể được dùng ở meeting khác; xóa hồ sơ thì hệ thống không dùng lại. |
| 3. Tự gán tên | Tạo vector cho speaker mới, so khớp với hồ sơ cùng phạm vi tổ chức, áp ngưỡng và trả tên tự động hoặc **Chưa xác định**. | Cùng một người được tự gán đúng tên ở meeting mới dù nhãn `SPEAKER_00/01` đổi thứ tự. |
| 4. Sửa lỗi và đo chất lượng | Cho manager sửa, ghi lịch sử, hiệu chỉnh ngưỡng trên tập họp thật. | Báo được tỷ lệ tự gán đúng, gán nhầm, bỏ trống và số lần manager phải sửa. |

Mục tiêu sản phẩm là **tự gán tên**, không yêu cầu manager xác nhận lại mỗi cuộc họp. Trước khi bật chế độ này, cần hiệu chỉnh ngưỡng trên audio thật; trường hợp thiếu bằng chứng phải để **Chưa xác định** thay vì đoán tên.

## 8. Cách đánh giá trước khi dùng rộng

Tạo một tập cuộc họp đã được người nghe xác nhận danh tính, tách người hoặc ít nhất tách cuộc họp dùng để hiệu chỉnh ngưỡng khỏi cuộc họp dùng để đánh giá cuối. Đo riêng:

- **Diarization:** hệ thống chia đúng các lượt người nói đến đâu. Sai ở bước này có thể làm bẩn mẫu giọng.
- **Nhận diện:** trong các tên hệ thống đã tự gán, bao nhiêu tên đúng và bao nhiêu tên bị gán nhầm.
- **Độ phủ:** bao nhiêu speaker được tự gán tên, bao nhiêu bị để **Chưa xác định**.
- **Công sức của manager:** thời gian nghe, số lần sửa, mức giảm thao tác so với gán tên thủ công hoàn toàn.
- **Điều kiện khó:** giọng ngắn, microphone khác nhau, tiếng ồn, nhiều người nói đồng thời, người mới và hai giọng tương tự.

Không công bố tỷ lệ chính xác hoặc chọn ngưỡng cố định trước khi đo trên dữ liệu họp thật của dự án. Cần kiểm tra cả trường hợp **người chưa từng đăng ký**; nếu hệ thống luôn chọn tên gần nhất thì sẽ gán nhầm người mới.

## 9. Quyền riêng tư và giới hạn

Hồ sơ giọng là dữ liệu nhạy cảm. Chỉ tạo hồ sơ khi có cơ sở cho phép phù hợp, giới hạn người được xem/sửa, bảo vệ khi lưu và truyền, quy định thời gian lưu, và cho phép xóa. Bản cài hiện tại còn thiếu một số kiểm soát phân quyền và vòng đời mẫu giọng; xem [tài liệu bảo mật](../06-security/security-privacy.md). Không đưa audio, vector giọng hoặc tên người vào log kỹ thuật.

Nhận diện giọng ở đây dùng để **tự điền tên trong bản ghi**, không phải xác thực bảo mật. Một người có thể thay microphone, bị ốm, nói quá ít hoặc bị lẫn tiếng người khác; hệ thống có thể sai. Manager có thể sửa tên tự gán khi phát hiện lỗi.

## 10. Tài liệu liên quan

- [Diarization trong dự án](diarization.md) và [báo cáo triển khai hiện tại](../report/diarization-implementation.md).
- [Nemotron 3 diarization đang thử trên máy phát triển](../report/nemotron-3-diarization.md).
- [Mô hình dữ liệu](../05-data/data-model.md), [hợp đồng API](../04-api/api-contract.md) và [bảo mật](../06-security/security-privacy.md).
- [pyannote.audio](https://github.com/pyannote/pyannote-audio) và [model speaker embedding của pyannote](https://huggingface.co/pyannote/embedding) để tham khảo kỹ thuật; đây chưa phải quyết định model cuối cùng cho tính năng.
