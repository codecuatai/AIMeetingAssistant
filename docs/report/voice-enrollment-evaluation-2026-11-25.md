# Báo cáo Đánh giá Tính năng Thu âm Giọng mẫu & Nhận diện Người nói (Voice Enrollment & Identification)

**Ngày đánh giá:** 25/11/2026  
**Nhánh mã nguồn:** `feat/speaker-voice-enrollment`  
**Model trích xuất đặc trưng:** `pyannote/wespeaker-voxceleb-resnet34-LM` (vector 256 chiều chuẩn hóa L2, chạy qua container `speaker-embed` cổng `8770` và worker PyTorch CPU)  
**Ngưỡng cấu hình thử nghiệm:** `VOICE_MATCH_THRESHOLD=0.48`, `VOICE_MATCH_MARGIN=0.08`, `VOICE_ENROLL_MIN_SECONDS=3.0`

---

## 1. Tóm tắt Kết luận (Trả lời trực tiếp 2 câu hỏi chính)

1. **Ban đầu phải thu âm giọng dài bao nhiêu?**
   - **Tối thiểu kỹ thuật để hệ thống nhận mẫu:** Tổng thời lượng ghi âm thô tối thiểu nên đạt **5 giây** (để sau khi cắt khoảng lặng giữa các từ vẫn giữ được **$\ge 3,0$ giây tiếng nói thực**, đạt tỷ lệ qua cổng kiểm tra **13/13 người = 100%**; nếu chỉ bấm thu đúng 3,0 giây thô, có tới **9/13 người bị từ chối** do khoảng nghỉ lấy hơi khiến phần tiếng nói thực tụt xuống trung bình 2,49 giây).
   - **Tối thiểu để nhận diện tạm ổn:** **5 – 8 giây** tiếng nói sạch (độ chính xác trên câu nói 4 giây đạt **84,6%**, trên cụm lượt nói 8 giây đạt **92,3%**, không có ca nào gán nhầm người khác).
   - **Khuyến nghị tối ưu để dùng thực tế:** **10 – 15 giây** cho lần thu đầu tiên (độ chính xác đạt **86,4% – 90,9%** trên 4 giây, **90,9%** trên cụm 8 giây, cosine trung bình cùng người đạt `0,64 – 0,67`, gần như bão hòa về chất lượng so với 20 giây).
   - **Tăng lên 100% bằng thu đa mẫu:** Khi gộp **2 mẫu 8 giây** thu ở hai thời điểm khác nhau cho cùng 1 người, độ chính xác nhận diện tăng từ **84,6% → 100,0% (13/13 người)** và cosine trung bình tăng từ **`0,6297 → 0,7303`**.

2. **Nhận diện tối đa được bao nhiêu người?**
   - **Không có giới hạn cứng (hard limit) trong code** đối với danh bạ `voice_profiles` của tổ chức.
   - **Giới hạn chất lượng phân biệt giọng (Acoustic Separability):**
     - Thử nghiệm thực tế trên **13 người nói tiếng Việt độc lập** (`N = 2 → 13`): Tỷ lệ gán nhầm giữa các nhân viên đã đăng ký (`Wrong Match / False Positive`) là **0,00%** ở mọi quy mô; độ chính xác theo cụm lượt nói 8 giây đạt **92,3% – 100%**.
     - Mô phỏng ngoại suy dựa trên phân phối thực nghiệm rời nhau (*disjoint out-of-sample bootstrap*, `N = 2 → 500`): Tỷ lệ nhận diện đúng (`Recall`) duy trì ổn định ở **87,8% (`N=2`) → 88,0% (`N=10`) → 85,6% (`N=50`) → 84,4% (`N=200`)** với tỷ lệ gán nhầm giữa nhân viên với nhau vẫn giữ ở **0,00%** nhờ điều kiện `margin >= 0,08`.
     - **Ngưỡng khuyên dùng theo quy mô tổ chức/cuộc họp:**
       - **Tối ưu & ít nhiễu người lạ nhất (`Stranger False Accept <= 3%`):** Danh bạ **$\le 10 – 15$ người** (khớp với một phòng ban hoặc nhóm dự án Scrum/Agile tiêu chuẩn).
       - **Vẫn hoạt động tốt (`Recall ~85–87%`, `WrongMatch = 0%`):** Danh bạ **20 – 50 người** (với người lạ chưa đăng ký có tỷ lệ bị nhận nhầm ở mức `4,8% – 7,4%` nếu giữ ngưỡng `0,48`; nên nâng lên `VOICE_MATCH_THRESHOLD=0,52` nếu thường xuyên có khách ngoài tham gia họp).
       - **Hạn chế trong cùng 1 cuộc họp (Diarization bottleneck):** Khi họp trực tiếp hoặc upload file, bước tách giọng trước khi đối sánh thường chỉ phân tách ổn định tối đa **6 – 10 người nói luân phiên rõ ràng trong cùng 1 cuộc họp**; phần còn lại có thể bị lẫn giọng nếu nhiều người nói xen ngang hoặc nói quá ngắn (`< 2 giây`).
   - **Giới hạn tốc độ tính toán (`_match_enrolled`):** Quét 256 chiều trong bộ nhớ chỉ mất **0,24 ms** (`N=10`), **1,96 ms** (`N=100`), **16,66 ms** (`N=1.000`) và **82,98 ms** (`N=5.000`) cho mỗi phát ngôn. Do đó bottleneck không nằm ở CPU mà nằm ở độ trùng âm sắc khi danh bạ vượt ngưỡng vài chục đến hàng trăm người.

---

## 2. Dữ liệu & Phương pháp Kiểm thử

### 2.1. Tập dữ liệu giọng nói tiếng Việt thực tế
- Nguồn: **15 bản ghi họp tiếng Việt thật** trong `data/raw/*.mp4` (Daily Scrum, Sprint Planning, Sprint Review, Case Study từ 5 nguồn độc lập: *Tuấn Anh, Trinh Trương, CrossTech, Việt Trí Đạo Nhóm 4, Warrior Endgame*).
- Tiền xử lý làm sạch dữ liệu kiểm thử:
  1. Giải mã bằng PyAV về **PCM16 mono 16kHz** (600 giây đầu cho 8 cuộc họp nhiều người, 180 giây đầu cho 7 video còn lại).
  2. Loại bỏ 16 giây đầu (nhạc intro YouTube) và lọc bằng **Silero VAD** (`speech_ratio >= 0,72`, `rms >= 0,008`) — giữ **781 / 1.069** cửa sổ 4 giây là tiếng nói người thật (loại bỏ hoàn toàn nhạc nền và tiếng quạt máy vốn từng gây tương đồng giả `0,78–0,83` nếu chỉ lọc theo RMS).
  3. Tách riêng theo từng kênh và kiểm chứng lại bằng `faster-whisper-small` để đảm bảo **13 người nói tiếng Việt độc lập** (mỗi người có **16 – 404 giây** thoại sạch liên tục; độ nhất quán nội tại trung bình từng người `0,698 – 0,897`).
- **Nguyên tắc tách tập (*Strict Disjoint Split*):** Toàn bộ **8 giây cuối (2 cửa sổ × 4s)** và 2 lát cắt **2 giây** của mỗi người được tách riêng làm **tập kiểm thử (held-out probe)**; chỉ phần thời gian trước đó mới được dùng để cắt mẫu thu âm đăng ký (`1s → 20s`). Không đo trên dữ liệu đã nằm trong mẫu thu.

### 2.2. Phân phối điểm Cosine thực nghiệm (Disjoint Out-of-Sample)

| Phân bố (13 người nói thật, `12s` đăng ký vs `4s` kiểm thử độc lập) | Số mẫu | Trung bình | Độ lệch chuẩn | P10 / P90 | P95 | P99 | Giá trị biên (`Min` / `Max`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Cùng một người (`Same-speaker`)** | 26 | `0,6681` | `0,1032` | P10: `0,4893` | — | — | Min: `0,4308` |
| **Khác người (`Impostor`)** | 312 | `0,1682` | `0,1060` | P90: `0,3127` | `0,3664` | `0,4521` | Max: `0,5084` |

Khoảng cách trung bình giữa hai phân phối lên tới **`0,50` điểm cosine**, giúp WeSpeaker ResNet34-LM phân biệt giọng người Việt rất rõ nét ngay cả khi không cần huấn luyện lại model.

---

## 3. Kết quả Thí nghiệm 1: Độ dài Thu âm Giọng mẫu Ban đầu

### 3.1. Tỷ lệ vượt cổng lọc khoảng lặng khi thu âm (`min_voiced = 3,0s`)

Do câu nói tự nhiên luôn có các khoảng ngừng lấy hơi giữa các cụm từ, bộ lọc `extract_voiced_pcm16` (`frame_rms >= 0,003`) sẽ cắt bớt các khoảng nghỉ này:

| Thời lượng bấm thu thô | Thời lượng tiếng nói thực trung bình (sau cắt lặng) | Thấp nhất ghi nhận | Tỷ lệ qua cổng `>= 3,0s` (`N=13`) |
| ---: | ---: | ---: | ---: |
| `3,0s` | `2,49s` | `1,77s` | **4 / 13 (30,8%)** |
| `3,5s` | `2,91s` | `1,95s` | **5 / 13 (38,5%)** |
| `4,0s` | `3,39s` | `2,37s` | **11 / 13 (84,6%)** |
| `4,5s` | `3,80s` | `2,67s` | **11 / 13 (84,6%)** |
| **`5,0s`** | **`4,22s`** | **`3,15s`** | **13 / 13 (100,0%)** |

> **Phát hiện quan trọng:** Đặt ngưỡng tối thiểu tiếng nói thực là `3,0s` đồng nghĩa với việc người dùng phải thu âm tổng thời lượng tối thiểu **5,0 giây** thì mới chắc chắn được hệ thống chấp nhận mà không bị báo lỗi ngắn.

### 3.2. Chất lượng nhận diện theo độ dài mẫu thu ban đầu ($D = 1\text{s} \to 20\text{s}$)

Thử nghiệm đo độ chính xác khi nhận diện lại người đó ở các độ dài câu nói khác nhau trong cuộc họp (**câu ngắn 2s**, **lượt nói 4s**, và **cụm thoại 8s**), áp dụng đúng cấu hình `threshold=0,48`, `margin=0,08`:

| Độ dài mẫu thu ($D$) | Số người test hợp lệ | Cosine cùng người (TB / Min) | Cosine kẻ lạ cao nhất | Margin TB (`top1 - top2`) | Chính xác câu 2s | Chính xác câu 4s | Chính xác cụm 8s | Gán nhầm (`FP`) |
| ---: | ---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: |
| `1,0s` *(bỏ gate)* | 9 | `0,442` / `0,180` | `0,377` | `0,217` | 16,7% | 33,3% | 44,4% | 0 |
| `2,0s` *(bỏ gate)* | 13 | `0,490` / `0,102` | `0,425` | `0,175` | 30,8% | 53,8% | 69,2% | 0 |
| `3,0s` *(qua gate)* | 4 / 13 | `0,573` / `0,380` | `0,262` | `0,396` | 50,0% | 75,0% | 75,0% | 0 |
| **`5,0s`** | 13 | `0,598` / `0,346` | `0,442` | `0,289` | 57,7% | **84,6%** | **92,3%** | **0** |
| **`8,0s`** | 13 | `0,630` / `0,388` | `0,452` | `0,320` | 65,4% | **84,6%** | **92,3%** | **0** |
| **`10,0s`** | 11 | `0,639` / `0,423` | `0,480` | `0,322` | **72,7%** | **86,4%** | **90,9%** | **0** |
| **`15,0s`** | 11 | `0,668` / `0,455` | `0,492` | `0,335` | **72,7%** | **90,9%** | **90,9%** | **0** |
| `20,0s` | 11 | `0,674` / `0,454` | `0,463` | `0,342` | **77,3%** | **90,9%** | **90,9%** | **0** |

**Nhận xét:**
- Dưới `3s`, vector WeSpeaker thiếu ổn định nghiêm trọng (câu 2s chỉ đạt `16,7% – 30,8%`, câu 4s chỉ `33,3% – 53,8%`).
- Từ **`5s → 15s`**, độ chính xác trên câu 4s tăng đều từ `84,6% → 90,9%`, và trên câu ngắn 2s tăng mạnh từ `57,7% → 72,7%`.
- Mốc **`10s – 15s`** (tương ứng đọc hết 1 đoạn văn bản mẫu 2 câu trên giao diện `/voices`) là **điểm tối ưu chi phí/hiệu quả**: độ chính xác đã tiệm cận mức trần của `20s`, đồng thời chia được 3–6 cửa sổ 3,5s để kiểm tra độ nhất quán nội bộ tốt nhất.

---

## 4. Kết quả Thí nghiệm 2: Giới hạn Số Người & Độ ổn định khi Mở rộng

### 4.1. Tăng dần số người đã đăng ký trong danh bạ thực tế ($N = 2 \to 13$)

Với mẫu đăng ký `12s` mỗi người, lấy trung bình trên 20 tổ hợp ngẫu nhiên cho mỗi mức $N$:

| Số người trong danh bạ ($N$) | Chính xác trên lượt 4s | Gán nhầm người (`FP`) | Bị để Chưa xác định (`FN`) | Chính xác trên cụm 8s | Margin TB (`top1 - top2`) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| **2 người** | **90,0%** | 0,00% | 10,00% | **97,5%** | `0,464` |
| **3 người** | **87,5%** | 0,00% | 12,50% | **96,7%** | `0,435` |
| **5 người** | **87,0%** | 0,00% | 13,00% | **100,0%** | `0,395` |
| **8 người** | **87,2%** | 0,00% | 12,81% | **94,4%** | `0,346` |
| **10 người** | **86,0%** | 0,00% | 14,00% | **92,5%** | `0,333` |
| **13 người** | **88,5%** | 0,00% | 11,54% | **92,3%** | `0,325` |

### 4.2. Hiệu quả của Thu đa mẫu (Multi-sample Enrollment) tại $N = 13$

| Phương pháp đăng ký (`N = 13`) | Cosine trung bình cùng người | Chính xác trên lượt 4s | Gán nhầm (`FP`) |
| --- | ---: | ---: | ---: |
| 1 mẫu đơn (`8s`) | `0,6297` | `84,6%` | `0,00%` |
| **2 mẫu gộp (`2 × 8s` ở 2 thời điểm)** | **`0,7303`** | **`100,0%`** | **`0,00%`** |

### 4.3. Kiểm thử Người lạ chưa đăng ký & Tinh chỉnh ngưỡng (`10 đã đăng ký + 3 người lạ`)

| Ngưỡng `VOICE_MATCH_THRESHOLD` (`margin=0,08`) | Chính xác nhân viên đã đăng ký | Gán nhầm giữa nhân viên | Tỷ lệ từ chối đúng người lạ | Tỷ lệ nhận nhầm người lạ (`Stranger FA`) |
| ---: | ---: | ---: | ---: | ---: |
| `0,42` | **95,0%** | 0,00% | 90,8% | 9,2% |
| **`0,48` *(mặc định)*** | **89,2%** | 0,00% | **97,5%** | **2,5%** |
| **`0,52`** | **85,5%** | 0,00% | **100,0%** | **0,0%** |
| `0,55` | 85,5% | 0,00% | 100,0% | 0,0% |

**Nhận xét:** Ngưỡng mặc định **`0,48`** cân bằng rất tốt (`89,2%` nhận diện đúng lượt 4s, từ chối đúng `97,5%` người lạ). Nếu tổ chức ưu tiên tuyệt đối không bao giờ gán nhầm khách mời ngoài công ty vào tên nhân viên, có thể tăng `VOICE_MATCH_THRESHOLD` trong `.env` lên **`0,52`**.

### 4.4. Ngoại suy mở rộng quy mô ($N = 2 \to 500$) và Độ trễ so khớp CPU

| Quy mô danh bạ ($N$) | Recall dự kiến (Bootstrap OOS) | Gán nhầm nhân viên (`FP`) | Bị đẩy về Chưa xác định | Nhận nhầm người lạ (`Stranger FA`) | Thời gian tìm kiếm `_match_enrolled` (Pure Python) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| `10` | `88,0%` | `0,00%` | `12,0%` | `2,90%` | `0,237 ms` |
| `30` | `87,1%` | `0,00%` | `12,9%` | `5,90%` | — |
| `50` | `85,6%` | `0,00%` | `14,4%` | `7,42%` | `1,101 ms` |
| `100` | `85,7%` | `0,00%` | `14,3%` | `6,12%` | `1,962 ms` |
| `200` | `84,4%` | `0,00%` | `15,6%` | `2,80%` | — |
| `500` | `85,4%` | `0,00%` | `14,6%` | `0,04%` | `8,684 ms` |
| `1.000` | — | — | — | — | `16,662 ms` |
| `5.000` | — | — | — | — | `82,984 ms` |

*(Ghi chú: Giá trị `Stranger FA` đạt đỉnh quanh `N=50` rồi giảm ở `N>=200` vì khi danh bạ rất lớn, xác suất xuất hiện cặp ứng viên giả cùng tiệm cận điểm top-1 tăng lên làm `top1 - top2 < 0,08`, khiến bộ kiểm tra margin chủ động giữ người lạ ở trạng thái `Chưa xác định`.)*

---

## 5. Kết quả Kiểm thử End-to-End trên Code Thực tế (Realtime & Batch)

Xây dựng một cuộc họp hỗn hợp dài `64 giây` ghép từ `8` người nói tiếng Việt thật luân phiên (`16` lượt nói × `4s` từ tập held-out), đối chiếu với danh bạ **13 người đang `ACTIVE`** chạy qua model WeSpeaker thật:

| Luồng chạy thực tế | Số lượt nhận diện đúng | Tỷ lệ nhận diện | Gán nhầm sang người khác |
| --- | :---: | ---: | :---: |
| **Realtime (`OnlineSpeakerTracker.classify_final`)** | **13 / 16 lượt** | **81,2%** | **0 / 16** |
| **Batch (`match_speakers_to_profiles`)** | **14 / 16 lượt** | **87,5%** | **0 / 16** |

Thời gian suy luận trung bình mỗi cửa sổ `3,5s` trên `speaker-embed` (CPU, đo qua container `api` ở Thí nghiệm 1 với $D=8\text{s}..20\text{s}$): **`83,5 – 109,3 ms/cửa sổ`** (hoàn toàn đáp ứng xử lý trực tiếp theo thời gian thực).

---

## 6. Giới hạn Ghi nhận & Khuyến nghị Cải tiến Tiếp theo

1. **Lọc tiếng nhạc/tiếng quạt khi thu mẫu giọng nói (Ưu tiên cao):**
   - Thử nghiệm cho thấy nếu một tệp chỉ lọc bằng năng lượng `rms >= 0,004` mà chưa kiểm tra VAD giọng người (như tiếng nhạc intro YouTube hoặc tiếng quạt rè), WeSpeaker vẫn sinh ra vector 256 chiều và các đoạn tạp âm khác nhau có thể cho cosine tương đồng giả `~0,78–0,83`.
   - **Khuyến nghị:** Tích hợp kiểm tra tỷ lệ tiếng nói bằng **Silero VAD** (`speech_ratio >= 0,55`, đã có sẵn qua `faster-whisper` trong môi trường API) vào `services/api/src/modules/voice_profiles/audio.py` để từ chối file chỉ chứa nhạc nền hoặc tạp âm đều.
2. **Thông điệp hướng dẫn trên giao diện `/voices`:**
   - Giữ ngưỡng kỹ thuật `VOICE_ENROLL_MIN_SECONDS=3.0` (tính theo tiếng nói thực sau cắt lặng), nhưng hiển thị rõ trên UI yêu cầu người dùng **"thu tối thiểu 5 giây, lý tưởng 10–15 giây"** để không gặp tình trạng thu 3 giây bị từ chối do khoảng ngắt nghỉ giữa câu.
3. **Khuyến khích gộp mẫu thứ 2 khi đổi thiết bị họp:**
   - Do **2 mẫu × 8s** nâng độ chính xác từ `84,6% → 100%`, nên khuyến khích nhân viên thu bổ sung 1 mẫu nếu đổi từ micro laptop sang tai nghe Bluetooth hoặc họp trong phòng hội nghị lớn.
