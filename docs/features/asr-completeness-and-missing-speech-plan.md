# Kế hoạch sửa ASR dừng sớm và thiếu lời

Ngày: 30/10/2026. Đây là kế hoạch gốc. Bản sửa đầu tiên và kết quả Video 11 được ghi tại [báo cáo triển khai](../report/asr-completeness-fix-2026-10-30.md); các hạng mục đánh giá chất lượng rộng hơn bên dưới không mặc định đã hoàn thành.

## Mục tiêu và phạm vi

Sửa hai vấn đề người dùng gặp với Video 11:

1. Video 22:37 nhưng transcript cuối chỉ có timestamp đến 14:37.
2. Có lời nghe được, kể cả thuật ngữ ngay đoạn đầu, nhưng transcript thiếu.

Giữ hướng dùng ASR API. Ưu tiên luồng upload đang lỗi; không thay đổi pipeline realtime đã có nếu chưa có kiểm chứng riêng. Không dùng LLM tóm tắt để đoán và chèn từ thiếu. Giữ bản transcript hiện tại, bản người dùng sửa và nguồn dẫn khi tạo revision sửa lỗi.

## Căn cứ để lập kế hoạch

[Báo cáo kiểm tra Video 11](../report/video11-asr-gap-audit-2026-10-30.md) ghi dữ liệu và giới hạn bằng chứng. Các phát hiện chính:

- File gốc và audio chuẩn hóa đều dài 22:37. Không có dấu hiệu file bị cắt vật lý còn 14 phút trong bước chuẩn hóa.
- Thiếu cụm từ đầu file đã tồn tại trong cache sau parser, trước filter; text đoạn đầu không thay đổi qua filter/API.
- Cache trước filter có 37 đoạn, sau filter còn 34. Câu 02:33–02:36 bị loại do vượt rất nhẹ ngưỡng tốc độ nói.
- Hai đoạn cuối có timestamp sai/quay lùi, chứa một số lời gần cuối video rồi bị filter xóa. Chưa thể kết luận toàn bộ tám phút cuối mất từ model.
- Không lưu raw response Google, nên chưa thể chốt model hay SSE/parser là điểm mất đầu tiên.
- Pipeline vẫn đánh dấu hoàn thành; thiếu kiểm tra chất lượng trước khi công bố kết quả đã đầy đủ.

## 1. Điều tra để xác định điểm mất đầu tiên

### 1.1. Tạo bộ đối chiếu nhỏ có người nghe xác nhận

Lấy các cửa sổ đầu file 00:08–00:48, câu 02:28–02:40, vùng quanh 14:40–15:10, một cửa sổ giữa 16–20 phút và phần 22:00–22:37. Chốt câu thực nghe được, từ bắt buộc, khoảng im lặng và mốc xấp xỉ. Bản local chỉ gợi ý vị trí, không làm đáp án mặc định.

Đặc biệt xác nhận các ứng viên “Scrum Master”, “developer team”, câu “Chờ chờ em một chút…” và câu cuối về tỷ lệ fail/pass. Chấm riêng thiếu từ, thay từ và sai timestamp; không đánh đồng cả ba.

### 1.2. Ghi lại dữ liệu tại từng ranh giới

Trong chế độ chẩn đoán có thời hạn lưu, thu thập có cấu trúc:

`audio gốc → decoded → denoised → normalized → provider text/SSE → word annotations → parsed segments → filter → alignment → DB/API → UI`.

- Mỗi lượt: model, cấu hình transcription, revision, hash đầu vào, thời lượng, offset chunk, mã attempt/request, status/finish reason/usage nếu API cung cấp.
- Lưu model output text, annotations và thứ tự/index các event SSE cần cho tái hiện; loại credential/header/token URI và không lưu reasoning.
- Mỗi annotation bị bỏ phải có lý do đếm được: thiếu field, offset không parse được, timestamp đảo, text rỗng, không có speaker. Đối chiếu text tổng với text được annotations bao phủ, tôn trọng byte indices theo schema.
- Mỗi filter ghi quyết định giữ/đánh dấu/loại và lý do; giữ provenance về annotation gốc. Đo chênh lệch text và số đoạn qua mỗi stage.
- Raw response/audio chỉ ở kho chẩn đoán có quyền truy cập và chính sách xóa; báo cáo chung chỉ chứa số liệu và trích đoạn cần thiết.

### 1.3. A/B có giới hạn, thay từng yếu tố

Không re-upload toàn bộ 22 phút lặp lại để dò lỗi. Batch đầu tối đa 3 yêu cầu ngắn: cùng clip đầu chuẩn hóa với config hiện tại chạy SSE và unary; clip gốc chạy cùng config SSE. Giữ payload tương đương trừ yếu tố cần so sánh. Chờ quota theo project, không chạy song song ba worker.

Chỉ mở batch tiếp theo khi cần, tối đa 3 yêu cầu ngắn để kiểm tra giả thuyết ưu tiên: clip quanh điểm lỗi cuối, tắt word timestamps hoặc thêm language hint trên cùng audio. Nếu thử nhiều yếu tố hơn, ghi thành batch mới với mục tiêu và ngân sách rõ ràng. Không coi khác biệt một lần chạy là bằng chứng chắc chắn do tính biến động của model.

| Kết quả đối chiếu | Nhánh sửa |
| --- | --- |
| Provider text có từ, annotations thiếu hoặc parser bỏ | Sửa bảo toàn text và annotation; không đổi model trước |
| Unary đúng nhưng SSE mất, cùng config/audio | Sửa ghép delta, step/index và reconciliation với kết quả final |
| Raw annotations đã quay lùi | Đánh dấu timing lỗi; nhận dạng/align lại đoạn tương ứng, thử chia file |
| Chỉ audio qua preprocessing thiếu từ | A/B từng bộ lọc âm thanh, giữ tín hiệu ít xử lý hơn cho ASR |
| Cả raw text và annotation cùng thiếu từ | Kiểm thử language hint, cấu hình tính năng và chất lượng model trên bộ nghe chuẩn |
| Text đủ ở checkpoint nhưng API/UI thiếu | Kiểm tra persist, revision, retraction và bộ lọc hiển thị |

Điều tra kết thúc khi mỗi mẫu lỗi có stage mất đầu tiên, artifact tái hiện và nhánh sửa được chứng minh; nếu provider tiếp tục không ổn định thì ghi giới hạn đó thay vì gán nguyên nhân giả.

## 2. Sửa mất chữ do ứng dụng trước

Vị trí: `services/worker/src/providers/asr/gemini.py`, bộ lọc `speech_to_text/filters/filters.py` và `pipelines/runner.py`.

1. Tách tính hợp lệ của text khỏi timestamp và speaker. Text có nguồn từ provider nhưng thiếu metadata phải được giữ ở vùng cần kiểm tra/căn chỉnh; không tự bỏ chữ chỉ vì thiếu speaker/timestamp.
2. Chuẩn hóa annotations theo schema chính thức; ghi lỗi có cấu trúc, không `continue` âm thầm. Reconcile text cuối với delta đã ghép và annotations; không tùy tiện ghép hai bản thành chữ lặp.
3. Kiểm tra thời gian hữu hạn, nằm trong chunk, thứ tự hợp lý theo speaker/overlap. Chặn lỗi quay lùi lớn như 887,7 → 13 giây trước khi gom thành lượt nói. Không sắp xếp toàn bộ theo timestamp hỏng hoặc tự cộng offset để che lỗi.
4. Chuyển ngưỡng “nói quá nhanh” thành tín hiệu kiểm tra, không quyết định xóa cả lượt nói. Có thể chia lượt theo word timings hợp lệ, kiểm tra đoạn bất thường và chỉ loại nội dung có căn cứ. Phân biệt âm tiết tiếng Việt với lexical word.
5. Các luật lặp/chữ ký hallucination cũng không được xóa nguyên lượt chỉ vì chứa một cụm; giữ dấu vết và nội dung lân cận. Chưa dùng việc tắt mọi filter làm bản sửa chính thức.

Sửa này phải giữ được câu thật 02:33–02:36; hai đoạn timing hỏng được bảo toàn để sửa/chờ kiểm tra, không đưa lên vị trí 00:13 như thể timestamp đúng.

## 3. Sửa file dài và timeline

1. Sau khi A/B xác nhận lợi ích, thí điểm chunk khoảng 120 giây, cắt gần khoảng nghỉ với overlap khoảng 2 giây. Đây là giá trị thử nghiệm; chọn độ dài bằng ngân sách token/request thực tế và kết quả chất lượng, không chỉ dựa giới hạn tối đa 30 phút.
2. Ghi manifest bao phủ toàn file: chunk ID, source offset, cửa sổ chính/overlap, hash, trạng thái và attempt. Mỗi chunk có checkpoint; resume/retry đúng chunk lỗi, không gửi lại tất cả.
3. Chuyển timing tương đối sang timeline gốc đúng một lần; kiểm tra phạm vi trước và sau chuyển đổi. Ghép overlap bằng nội dung + thời gian + provenance, không loại lặp từ hợp lệ chỉ vì chữ giống nhau.
4. Không coi `speaker_0` của hai chunk là cùng người. Cần cơ chế đối chiếu speaker xuyên chunk hoặc diarization toàn cục; giữ unknown khi chưa chắc. Kiểm tra giới hạn request/thời lượng của lượt diarization toàn cục riêng.
5. Version cache theo parser/config/chunking/preprocessing; cache chỉ thành công khi validation đạt. Giữ legacy cache để audit nhưng không tái dùng nó làm kết quả đã sửa.
6. Dùng limiter chung qua các worker, theo project/model và cả RPM/TPM/RPD. Tôn trọng retry/backoff; lỗi quota không được kết thúc với kết quả xanh. Nhiều key cùng project không tạo thêm ngân sách.

Đánh đổi: file 22:37 chia mỗi 120 giây sẽ cần khoảng 12 lượt ASR thay vì 1, cộng overlap, chưa tính repair. Vì quota ngày thấp, chỉ bật cấu hình này sau benchmark và tính ngân sách; có thể cần nâng quota hoặc chunk dài hơn. Chia file còn làm khó giữ speaker và tăng công ghép, không tự bảo đảm hết thiếu từ.

## 4. Phát hiện thiếu và sửa đúng đoạn

Vị trí: runner, checkpoint/contract chất lượng, API meeting và giao diện transcript.

- Theo dõi ba việc riêng: bao phủ audio đầu vào, tính hợp lệ timing và mức bao phủ lời nói. Có đủ chunk không đồng nghĩa đã nhận dạng đủ từng từ.
- Kết hợp voice spans, khoảng trống word timings, text chưa được annotations biểu diễn và lỗi timestamp để đề xuất vùng cần kiểm tra. Kiểm tra VAD hiện có trước khi dùng: đây là energy gate đơn giản, không phải ground truth lời nói.
- Không yêu cầu timestamp cuối luôn bằng thời lượng file; video có thể có đuôi im lặng. VAD chỉ giúp phát hiện nghi vấn, không chứng minh không thiếu từ ngắn/thuật ngữ.
- Thêm trạng thái chất lượng riêng `complete / needs_review / incomplete` và nguyên nhân cùng khoảng thời gian nghi vấn. Nếu chunk chưa xử lý hoặc timing hỏng chưa sửa, không công bố kết quả cuối như bản đã xác minh đầy đủ. Trạng thái API/UI phải thống nhất; kết quả từng phần vẫn xem được.
- Nhận dạng lại có giới hạn các vùng nghi vấn với ngữ cảnh hai bên, kiểm tra xung đột rồi tạo revision. Bảo toàn chữ người dùng đã sửa, speaker corrections và nguồn dẫn; không ghi đè âm thầm.
- Tóm tắt từ kết quả thiếu phải mang trạng thái/phạm vi tương ứng; tạo lại các kết quả phụ thuộc khi revision được sửa hoàn tất.

Với thiếu thuật ngữ đầu file, thử language hint và cấu hình tính năng theo kết quả điều tra. Tài liệu Google cho biết word timestamps có thể giảm độ chính xác; `custom_vocabulary` không kết hợp được với word timestamps/diarization. Vì vậy không chỉ thêm glossary vào request hiện tại. Nếu cần text pass có glossary rồi alignment/diarization riêng, phải benchmark thêm chi phí và việc căn chỉnh, giữ nguyên text đã xác minh. Chỉ đánh giá ASR API khác nếu cấu hình hiện tại vẫn không đạt bộ chuẩn.

## 5. Kiểm thử và điều kiện nghiệm thu

| Nhóm | Ca kiểm thử cần thiết |
| --- | --- |
| Parser/SSE | Text có nhưng thiếu annotation; metadata lỗi; final khác delta; nhiều step/index; stream ngắt; không ghép lặp hoặc bỏ chữ âm thầm |
| Timing | Fixture 887,7 → 13 giây; đoạn chứa từ ngoài phạm vi; overlap người nói hợp lệ; zero-duration và offset cộng hai lần |
| Filter | Câu 20 âm tiết/3,31 giây còn nguyên; lời lặp thật; cụm chữ ký nằm trong câu thật; timing hỏng được giữ và đánh dấu |
| Chunk/resume | Ranh giới giữa từ/câu, overlap lặp, speaker đổi, chunk cuối lỗi, retry không nhân đôi text, cache legacy không được tái sử dụng |
| Chất lượng | Đuôi im lặng hợp lệ; lời thật sau phút 20; thiếu lời giữa file; chunk đủ nhưng provider text thiếu; quota không bị biến thành completed |
| API/UI/revision | Nội dung và trạng thái chất lượng nhất quán; reload giữ đúng revision; vùng cần sửa được hiển thị; giữ sửa tay và nguồn dẫn |

Nghiệm thu trên Video 11 đầy đủ và ít nhất một audio có đuôi im lặng, một audio pha Việt/Anh:

1. Toàn bộ audio có manifest/checkpoint đúng, không có phần chưa xử lý bị bỏ qua.
2. Các từ/câu người nghe đã xác nhận ở đầu, giữa và cuối đều còn trong kết quả, hoặc có lỗi cần kiểm tra minh bạch; ca Video 11 chỉ đạt khi các anchor bắt buộc được khôi phục đúng và không còn lỗi thiếu chưa giải quyết trên bộ chuẩn.
3. Câu 02:33–02:36 không bị filter loại; những câu cuối có thời gian đúng phần cuối, không xuất hiện ở đầu file. Mục tiêu sai số anchor ≤1 giây trên bộ nghe chuẩn; kiểm tra thủ công trước khi chốt.
4. Không còn timestamp quay lùi lớn chưa giải thích; không đánh dấu đầy đủ khi còn lỗi coverage/timing bắt buộc.
5. Đo deletion rate, substitution rate và CER/WER trên các cửa sổ đã chép chuẩn; báo riêng thuật ngữ Việt/Anh. Không công bố WER trên toàn file khi chưa có bản chuẩn toàn file.
6. Ghi số request, token, thời gian xử lý, số repair và quota thực tế. Chỉ chạy lại full Video 11 sau khi fixture và các clip ngắn đã đạt.

## Thứ tự triển khai

1. Chốt bộ nghe chuẩn và capture ranh giới provider để hết mơ hồ về nguyên nhân.
2. Sửa bảo toàn text, parser/timing/filter và thêm kiểm tra chất lượng để không còn mất chữ âm thầm.
3. Thử chunking + limiter + ghép speaker/timeline, so sánh chất lượng/chi phí trước khi chọn mặc định.
4. Bổ sung repair từng vùng và luồng revision; chạy full Video 11 để nghiệm thu hai lỗi cùng nhau.

Không bắt đầu bằng đổi key, tăng token output hoặc tăng timeout: chưa có bằng chứng chúng sửa được hai lỗi chất lượng này.

## Tài liệu kỹ thuật đối chiếu

- [Google audio transcription](https://ai.google.dev/gemini-api/docs/transcribe): cấu hình verbatim, giới hạn thời lượng, ảnh hưởng word timestamps và các tính năng không tương thích.
- [Google WordInfo schema](https://googleapis.github.io/js-genai/release_docs/types/gaos_models_interactions_word-info.WordInfo.html): text, timing, speaker và byte indices của annotations.
- [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits): RPM/TPM/RPD, phạm vi project và lỗi khi vượt quota.
