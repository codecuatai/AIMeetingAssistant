# Định hướng phát triển Audio → Text cho cuộc họp tiếng Việt

## 1. Trải nghiệm cần đạt

Sau cuộc họp, người dùng nhận được bản ghi có thể đọc, tìm kiếm và bấm vào từng câu để nghe lại. Mỗi lượt nói có mốc thời gian và nhãn người nói ổn định trong cùng cuộc họp. Người dùng có thể sửa từ sai, đổi nhãn người nói và đánh dấu đoạn khó nghe. Bản ghi đã sửa là nguồn đáng tin cậy hơn cho phần tóm tắt cuộc họp.

Hai câu hỏi cần giải quyết riêng:

- **Audio → Text (ASR):** Người tham gia đã nói gì?
- **Speaker diarization:** Ai đang nói vào thời điểm nào?

Diarization tự động ban đầu chỉ tạo nhãn như “Người nói 1”, “Người nói 2”. Khi quản lý xác nhận “Người nói 1 là Lan”, hệ thống gắn tên Lan cho các lượt nói cùng giọng trong cuộc họp và dùng mẫu giọng đã xác nhận để nhận ra Lan ở các lượt tiếp theo. Nếu chưa đủ chắc chắn, vẫn hiển thị “Chưa rõ người nói” và yêu cầu xác nhận; không tự đoán tên.

## 2. Chọn model nhận dạng lời nói

| Ứng viên | Vai trò đề xuất | Điều cần kiểm chứng |
| --- | --- | --- |
| [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo), chạy qua [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md) | Mốc đầu tiên cho cuộc họp có tiếng Việt xen tiếng Anh và thuật ngữ kỹ thuật. | Từ chuyên ngành, tên riêng, giọng vùng miền, tốc độ trên máy triển khai thực tế. |
| [PhoWhisper-large](https://huggingface.co/vinai/PhoWhisper-large) | Ứng viên đối chiếu cho cuộc họp chủ yếu bằng tiếng Việt; model được tinh chỉnh trên dữ liệu tiếng Việt nhiều vùng giọng. | Có thực sự tốt hơn với hội thoại họp, tiếng Anh xen kẽ và tên sản phẩm hay không. |
| Model nhỏ hơn trong cùng họ Whisper hoặc PhoWhisper | Phương án cho máy ít tài nguyên hoặc cần trả kết quả nhanh hơn. | Mức giảm chất lượng có chấp nhận được so với lợi ích về thời gian và bộ nhớ không. |

**Đề xuất ban đầu:** dùng Whisper large-v3-turbo làm mốc; thử PhoWhisper-large trên cùng tập audio. Chỉ quyết định model mặc định sau khi đo trên dữ liệu họp của dự án. Kết quả công bố trên bộ dữ liệu khác không đủ để kết luận model nào tốt hơn cho cuộc họp tiếng Việt có thuật ngữ IT.

**ASR có tự ngắt câu không?** Tùy model. Họ Whisper thường xuất ra cả chữ hoa và dấu câu do model dự đoán, dù trong audio không có “âm thanh dấu chấm”. Tuy nhiên, dấu câu chỉ là suy đoán theo ngữ cảnh; một đoạn kết quả có mốc thời gian không nhất thiết trùng với một câu hoàn chỉnh. Với họp nhiều người, nên tách lượt nói theo mốc người nói, khoảng ngừng và dấu câu dự đoán; cho người dùng sửa khi dấu câu hoặc ranh giới câu sai. Giữ bản nhận dạng ban đầu để đối chiếu, vì ASR cũng có thể bỏ từ đệm, nghe sai hoặc tạo chữ ở đoạn im lặng.

Phần nhận dạng nên giữ nguyên lời nói, kể cả câu chưa trọn ý. Một mô hình ngôn ngữ có thể hỗ trợ dấu câu hoặc gợi ý cách viết thuật ngữ, nhưng không được tự thêm ý mà audio không có. Với tên riêng và thuật ngữ lặp lại, cho phép người dùng cung cấp danh sách từ vựng để ưu tiên rà soát hoặc hiệu chỉnh có đối chiếu âm thanh.

### Có nên thêm LLM sau ASR?

**Có, nhưng chỉ nên là lớp biên tập có kiểm soát.** LLM phù hợp để chuẩn hóa chữ hoa, dấu câu, cách xuống dòng và cách viết tên riêng/thuật ngữ khi có ngữ cảnh cuộc họp. Ví dụ người nói phát âm “cu-bơ-nét”, ASR ghi gần đúng, danh sách thuật ngữ có “Kubernetes”; LLM có thể đề xuất cách viết chuẩn để người dùng nghe lại xác nhận. Nghiên cứu về [sửa lỗi ASR bằng LLM](https://arxiv.org/abs/2409.09554) cũng xem các phương án nhận dạng khác nhau của cùng đoạn âm thanh là thông tin hữu ích hơn chỉ một bản chép duy nhất.

Không nên coi LLM chỉ nhận văn bản là cách khôi phục chắc chắn những từ ASR đã bỏ sót: nó không nghe được audio và có thể viết một câu hợp lý nhưng khác lời nói thật. Nếu người tham gia **nói nhầm nội dung** (ví dụ nói “thứ Tư” nhưng định nói “thứ Năm”), bản ghi trung thực vẫn phải giữ “thứ Tư”; phần tóm tắt có thể đánh dấu điểm cần xác nhận, không tự sửa thành “thứ Năm”.

Luồng đề xuất: giữ bản ASR gốc → phát hiện đoạn nghi vấn → nghe/nhận dạng lại riêng đoạn đó hoặc lấy thêm phương án ASR → cho LLM đề xuất thay đổi dựa trên ngữ cảnh và thuật ngữ → chỉ áp dụng thay đổi có thể đối chiếu âm thanh; phần còn mơ hồ để người dùng xác nhận. Lưu rõ bản gốc và bản đã biên tập. Đo WER/CER và tỷ lệ LLM sửa sai thêm trước/sau bước này trên cùng tập audio; chỉ bật mặc định nếu chất lượng thực sự tăng.

## 3. Nhận diện từng người nói

**Hướng ưu tiên cho bản ghi sau cuộc họp:** thử [pyannote speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1). Pipeline này có khả năng ước lượng số người nói, chia lượt nói và cung cấp một dạng kết quả thuận tiện để ghép với mốc thời gian của bản chép lời. Model chạy tại chỗ sau khi đáp ứng điều kiện truy cập của nhà phát hành.

Quá trình nhận diện gồm bốn ý tưởng:

1. **Tìm vùng có tiếng nói:** tách khoảng im lặng, nhạc, tiếng gõ bàn khỏi phần có lời. VAD của [Silero trong Faster-Whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md#vad-filter) là một lựa chọn để thử; cần kiểm tra xem nó có bỏ sót câu ngắn hoặc lời nói nhỏ không.
2. **Tìm điểm đổi người và đoạn chồng lời:** một người nói tiếp, hai người ngắt lời nhau và hai người nói đồng thời là ba tình huống khác nhau. Đoạn chồng lời có thể cần hai nhãn người nói, không nên ép tất cả vào một người.
3. **Gom các đoạn cùng giọng:** model tạo đặc trưng âm học của giọng nói, sau đó nhóm những đoạn có vẻ thuộc cùng một người. Kết quả là các nhãn ổn định trong một cuộc họp, dù người đó ngừng nói rồi quay lại.
4. **Ghép nhãn vào bản chép lời:** dùng thời gian của câu hoặc từ để xác định ai nói. Nếu một câu đi qua ranh giới đổi người, tách câu hoặc đánh dấu cần kiểm tra; không gán bừa cả câu cho một người.

Nếu biết trước cuộc họp có bao nhiêu người, thông tin đó có thể giúp hạn chế lỗi tách một người thành nhiều nhãn hoặc gộp hai người thành một. [Community-1 cho phép đặt số người nói hoặc khoảng số người nói](https://huggingface.co/pyannote/speaker-diarization-community-1). Người dùng vẫn cần cách sửa nhãn thủ công, vì mic chung, tiếng vọng, giọng giống nhau và câu quá ngắn đều làm diarization khó chính xác.

### Khi có người mới tham gia: học mẫu giọng và gán tên

1. **Phát hiện giọng chưa biết:** người mới nói, hệ thống tạm gắn “Người nói mới” và gom các đoạn có cùng đặc trưng giọng. Đoạn đầu tiên quá ngắn, nhiễu hoặc bị người khác nói chồng không được dùng ngay làm mẫu chuẩn; chờ thêm một vài lượt nói rõ tiếng.
2. **Quản lý xác nhận danh tính:** phát một đoạn giọng đại diện và cho chọn tên từ danh sách người tham gia hoặc nhập tên mới. Quản lý xác nhận một lần; tên được áp dụng cho các đoạn đã gom vào cùng giọng, kể cả những đoạn xuất hiện trước lúc xác nhận.
3. **Tạo hồ sơ giọng trong cuộc họp:** lấy đặc trưng âm học (*speaker embedding*) từ các đoạn đã được xác nhận, ưu tiên nhiều đoạn rõ tiếng. Đây là bước **đăng ký mẫu giọng (enrollment)**, không phải huấn luyện lại toàn bộ model mỗi khi có người mới. Các model nhận diện giọng có sẵn, chẳng hạn [TitaNet trong NVIDIA NeMo](https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/speaker_recognition/results.html), hỗ trợ lấy đặc trưng giọng và đối chiếu với tập người đã đăng ký.
4. **Nhận ra các lượt nói tiếp theo:** so sánh giọng của lượt nói mới với các hồ sơ đã xác nhận. Chỉ hiện “Lan” khi độ tương đồng đủ cao **và** phân biệt rõ với người gần giống nhất; ngưỡng cần được hiệu chỉnh trên audio họp thực tế. Nếu không đạt, giữ nhãn chưa rõ và mời quản lý gán tên hoặc xác nhận lại.
5. **Sửa sai và học thêm có kiểm soát:** khi quản lý đổi một nhãn sai, cập nhật các lượt nói liên quan và chỉ bổ sung mẫu giọng từ đoạn đã xác nhận, rõ tiếng. Không tự đưa mọi đoạn được dự đoán là “Lan” vào hồ sơ, vì một lần đoán sai có thể làm hồ sơ lệch dần.

Với **bản ghi sau cuộc họp**, diarization có thể gom tất cả lượt nói trước rồi quản lý đặt tên cho từng nhóm; tên sẽ hiện trên toàn bộ cuộc họp. Với **cuộc họp đang diễn ra**, cần cơ chế enrollment và đối chiếu giọng như trên để nhận ra người đó từ lúc được xác nhận trở đi. Mẫu giọng nên chỉ dùng trong cuộc họp hiện tại theo mặc định. Muốn nhận ra cùng một người ở cuộc họp khác cần có sự đồng ý rõ ràng, cách quản lý thời hạn lưu và cách xóa hồ sơ giọng.

### Bộ kỹ thuật cần sử dụng

| Bước | Kỹ thuật và lựa chọn đầu tiên | Tác dụng |
| --- | --- | --- |
| Chuẩn bị âm thanh | Giữ audio gốc; tạo bản âm thanh có định dạng và tần số phù hợp với từng model. Thử khử vọng/khử ồn khi chất lượng thu kém. | Tránh nhiễu làm sai cả chữ lẫn giọng; vẫn có bản gốc để nghe đối chiếu. |
| Phát hiện lời nói | **Voice Activity Detection (VAD)** bằng Silero VAD. | Chỉ xử lý các vùng có tiếng nói, nhưng cần đo tỷ lệ bỏ sót câu ngắn hoặc giọng nhỏ. |
| Chia lượt và phát hiện chồng lời | **Speaker segmentation / overlapped speech detection** qua pyannote Community-1. | Xác định lúc đổi người và lúc nhiều người cùng nói. |
| Gom các lượt cùng một người | **Speaker diarization** bằng pyannote Community-1 cho bản ghi hoàn chỉnh; thử NeMo Sortformer cho luồng trực tiếp. | Tạo nhãn người nói ổn định trước khi biết tên thật. |
| Tạo mẫu giọng sau khi quản lý gán tên | **Speaker embedding** bằng model nhận diện giọng đã huấn luyện sẵn, bắt đầu thử **TitaNet**. Gộp đặc trưng của nhiều đoạn rõ tiếng đã xác nhận thành một hồ sơ đại diện. | Đăng ký người mới ngay trong cuộc họp mà không cần huấn luyện lại model. |
| Nhận diện người đã đăng ký | **Open-set speaker identification:** so sánh embedding của lượt nói mới với hồ sơ bằng cosine similarity; kiểm tra cả ngưỡng khớp và khoảng cách với ứng viên đứng thứ hai. | Hiện tên khi đủ chắc chắn; giữ “Chưa rõ” khi gặp giọng mới hoặc kết quả nhập nhằng. |
| Chép lời và gắn tên vào câu | **ASR** bằng Whisper large-v3-turbo, đối chiếu PhoWhisper-large; ghép văn bản với nhãn người nói theo mốc thời gian. | Tạo bản ghi dạng “Lan: ...”, cho bấm nghe lại đúng đoạn. |

**Bộ chọn để thử nghiệm đầu tiên:** Silero VAD + Whisper large-v3-turbo + pyannote Community-1 cho bản sau cuộc họp; TitaNet embedding + so khớp open-set sau khi quản lý gán tên. PhoWhisper-large là model ASR đối chứng. Streaming Sortformer chỉ cần khi phát triển nhận diện ngay lúc cuộc họp đang diễn ra.

VAD dùng để hỗ trợ nhận dạng chữ và đánh dấu vùng lời nói; bước diarization nên được thử trên audio liên tục, không cắt bỏ cứng mọi đoạn VAD cho là im lặng vì có thể làm mất lời nói nhỏ hoặc mốc đổi người. Mẫu của một người và đoạn cần nhận diện phải được tạo bằng **cùng một model embedding** để so sánh có ý nghĩa. Ngưỡng tương đồng và chênh lệch với ứng viên đứng thứ hai phải đo trên giọng người tham gia thực tế; không lấy một con số mặc định rồi xem đó là “độ chắc chắn”. Đoạn chồng lời, quá ngắn hoặc nhiễu nặng không dùng để đăng ký mẫu giọng. Nếu muốn cải thiện thêm sau này, có thể thử model embedding khác như ECAPA-TDNN trên cùng tập đánh giá trước khi nghĩ đến huấn luyện riêng.

**Chọn cách thu âm cũng quyết định chất lượng.** Khi mỗi người có một kênh âm thanh riêng, có thể biết người nói từ kênh thu và dùng diarization để kiểm tra. Với một mic đặt giữa phòng, toàn bộ giọng bị trộn vào một kênh nên mô hình phải suy luận khó hơn nhiều. Nên ưu tiên giữ các kênh riêng nếu thiết bị hoặc nền tảng họp cho phép.

## 4. Luồng xử lý mong muốn

1. Giữ bản audio gốc; kiểm tra chất lượng, số kênh, tiếng vọng và các khoảng không có lời.
2. Tạo bản audio phù hợp cho nhận dạng. Thử khử ồn ở mức vừa phải, vì khử ồn quá mạnh có thể làm mất phụ âm và tên riêng.
3. Nhận dạng lời nói để có nội dung và mốc thời gian. Nếu cần bấm nghe theo từng từ, thử căn chỉnh từ; [Faster-Whisper hỗ trợ mốc thời gian theo từ](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md#word-level-timestamps). Với tiếng Việt, chỉ dùng bước căn chỉnh bổ sung sau khi xác nhận model căn chỉnh phù hợp.
4. Phân biệt người nói độc lập với bước nhận dạng; ghép hai kết quả theo thời gian. Giữ nhãn “chưa rõ người nói” cho đoạn quá ngắn hoặc hai người chồng lời mà hệ thống không chắc chắn.
5. Cho quản lý nghe mẫu giọng chưa biết, gán tên và xác nhận các trường hợp còn nghi vấn. Dùng mẫu đã xác nhận để nhận ra những lượt nói tiếp theo; áp dụng tên cho các lượt trước đó cùng một giọng khi phù hợp.
6. Cho người dùng nghe lại, sửa văn bản và đổi nhãn người nói. Kết quả cuối cùng ghi nhận rõ đâu là nhận dạng tự động và đâu là sửa thủ công.

## 5. Đánh giá để chọn hướng đi

Tạo một tập audio họp có sự đồng ý sử dụng, gồm giọng vùng miền, tiếng Việt xen tiếng Anh, thuật ngữ IT, mic gần/xa, tiếng ồn, nhiều người và chồng lời. Cần bản chép tay và nhãn người nói theo thời gian để đối chiếu. Tách audio dùng để thử nghiệm với audio dùng để đánh giá cuối cùng.

- **Chất lượng chữ:** đo WER và CER bằng [JiWER](https://github.com/jitsi/jiwer/blob/master/docs/usage.md); kiểm tra riêng tên người, tên sản phẩm và thuật ngữ. Với tiếng Việt, thống nhất cách tách từ, viết hoa, dấu câu trước khi so sánh.
- **Chất lượng bước LLM:** so sánh WER/CER và độ đúng thuật ngữ trước/sau chỉnh sửa; đếm riêng các trường hợp LLM thay một từ vốn đã đúng hoặc thêm thông tin không có trong audio.
- **Chất lượng người nói:** đo DER, đồng thời xem riêng lỗi bỏ sót lời nói, nhận nhầm người và số người nói dự đoán. Báo cả kết quả ở đoạn có chồng lời; [pyannote.metrics](https://github.com/pyannote/pyannote-metrics/blob/develop/doc/source/basics.rst) hỗ trợ đánh giá diarization và overlap. Sau khi quản lý gán tên, đo thêm tỷ lệ gán đúng tên ở lượt nói tiếp theo, tỷ lệ nhận nhầm người mới thành người đã biết và tỷ lệ phải hỏi lại.
- **Trải nghiệm:** đo tỷ lệ câu cần sửa, thời gian người dùng hoàn thiện bản ghi, tốc độ xử lý một giờ audio và tài nguyên cần dùng. Một model có WER tốt hơn đôi chút nhưng quá chậm có thể không phù hợp.

Không đặt ngưỡng chất lượng tùy ý trước khi có dữ liệu thực. Chọn model và cấu hình dựa trên kết quả theo từng loại cuộc họp, đặc biệt là audio nhiều người và audio có thuật ngữ.

## 6. Lộ trình phát triển

**Giai đoạn 1 — Bản chép lời đáng tin cậy.** So sánh Whisper large-v3-turbo với PhoWhisper-large; cải thiện xử lý im lặng, tiếng ồn, file dài và tên riêng. Sau khi có kết quả ASR làm mốc, thử LLM biên tập có kiểm soát và đo xem nó sửa đúng nhiều hơn hay gây thêm lỗi. Người dùng nghe lại và sửa được từng câu.

**Giai đoạn 2 — Bản ghi có người nói và tên được xác nhận.** Thử Community-1; gắn nhãn “Người nói 1/2/3”, để quản lý nghe mẫu và đặt tên một lần cho cả nhóm lượt nói. Cho sửa các đoạn bị gán sai. Đánh giá riêng hội thoại ngắt lời và chồng lời.

**Giai đoạn 3 — Nhận ra người mới ngay trong cuộc họp.** Ưu tiên tách kênh âm thanh khi có thể. Thử [Streaming Sortformer của NVIDIA NeMo](https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/speaker_diarization/models.html) để theo dõi người nói qua các đoạn âm thanh liên tiếp; kết hợp bước quản lý gán tên và enrollment để hiện đúng tên ở các lượt sau. Bản hiển thị trực tiếp chỉ là tạm thời, bản sau cuộc họp được xử lý lại để đạt chất lượng cao hơn.

**Giai đoạn nghiên cứu thêm.** Cá nhân hóa từ vựng theo nhóm; phát hiện đoạn chồng lời cần nghe lại; chỉ cân nhắc nhận diện cùng một người qua nhiều cuộc họp khi có đồng ý rõ ràng và chính sách giữ/xóa mẫu giọng.

**Thứ tự nên bắt đầu:** thu thập tập đánh giá nhỏ nhưng đa dạng, chạy hai model ASR trên cùng audio, rồi mới đưa diarization vào. Đây là cách xác định lỗi đang đến từ phần nghe sai chữ hay phần gán sai người nói.
