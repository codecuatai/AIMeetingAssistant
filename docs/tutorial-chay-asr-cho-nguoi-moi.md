# Chạy thử nhận dạng lời nói trên Windows: hướng dẫn cho người mới

Trang này dành cho người muốn **tải một tệp ghi âm/video cuộc họp lên và xem bản ghi lời nói**. Bạn chỉ cần làm theo các bước, không cần cài Python, Node.js hay biết lập trình. Các lệnh bên dưới chạy trong **PowerShell**.

> Đây là bản chạy thử trên máy cá nhân. Hãy dùng một tệp không chứa thông tin nhạy cảm. Lần đầu cần Internet để tải phần mềm và model; thời gian xử lý phụ thuộc độ dài tệp và cấu hình máy.

## 1. Chuẩn bị

1. Cài [Git for Windows](https://git-scm.com/install/windows) và [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/). Nếu đồng nghiệp đã đưa bạn thư mục dự án đầy đủ, bạn không cần Git cho lần chạy đầu. Khi Docker yêu cầu WSL 2 hoặc khởi động lại Windows, làm theo hướng dẫn trên màn hình.
2. Mở Docker Desktop, đợi ứng dụng báo đã chạy. Chọn chế độ **Linux containers** nếu Docker đang ở chế độ Windows containers.
3. Chuẩn bị một tệp họp ngắn khoảng 1–3 phút để thử trước. Giao diện nhận MP4, MP3, WAV, M4A, WebM, OGG và giới hạn **200 MB**.
4. Bảo đảm ổ đĩa còn nhiều GB trống cho Docker và model. Máy không có GPU vẫn chạy được nhưng có thể chậm.

Nếu chỉ cần bản ghi lời nói, **không cần cài Ollama**.

## 2. Mở PowerShell tại thư mục dự án

Nếu **đã có thư mục dự án**, mở thư mục `AIMeetingAssistant` trong File Explorer, bấm vào thanh địa chỉ, gõ `powershell` rồi nhấn Enter. Cửa sổ PowerShell sẽ mở đúng tại thư mục đó.

Nếu **chưa có thư mục dự án**, mở PowerShell tại nơi muốn lưu dự án rồi chạy:

```powershell
git clone https://github.com/codecuatai/AIMeetingAssistant.git
Set-Location .\AIMeetingAssistant
```

Nếu kho Git yêu cầu quyền truy cập, nhờ người quản lý dự án cấp quyền hoặc gửi thư mục dự án. Để kiểm tra Docker đã sẵn sàng, chạy:

```powershell
docker compose version
docker version
```

Nếu lệnh `docker version` báo không kết nối được Docker, quay lại Docker Desktop và đợi nó khởi động xong.

## 3. Tạo cấu hình cá nhân và chọn model

Chạy hai lệnh sau tại thư mục dự án:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Lệnh đầu **giữ nguyên `.env` nếu bạn đã có**. Trong Notepad, tìm từng dòng sau và đặt giá trị như ví dụ. Mỗi tên chỉ để **một dòng đang có hiệu lực**, không thêm dòng trùng tên. Sau đó nhấn **Ctrl+S** và đóng Notepad.

```dotenv
ENABLE_LLM_FEATURES=false
ASR_PROVIDER=faster_whisper
ASR_MODEL=small
ASR_DEVICE=auto
ASR_COMPUTE_TYPE=int8
DIARIZATION_PROVIDER=energy
```

Đây là cấu hình dễ thử nhất: chỉ chạy nhận dạng lời nói (ASR), chọn model nhỏ và gắn tạm một nhãn người nói. Các tab tóm tắt, việc cần làm, quyết định và hỏi đáp vẫn hiện nhưng báo **Tạm tắt**; đó là điều bình thường trong chế độ này.

Bạn có thể thay **chỉ dòng `ASR_MODEL`** để chọn một trong ba model sau:

| Giá trị ghi trong `.env` | Nên dùng khi nào |
| --- | --- |
| `ASR_MODEL=small` | Thử luồng nhanh hơn trên máy ít tài nguyên; chất lượng có thể thấp hơn model lớn. |
| `ASR_MODEL=large-v3-turbo` | Model mặc định trong `.env.example`; thử cân bằng tốc độ và chất lượng. |
| `ASR_MODEL=kiendt/PhoWhisper-large-ct2` | Muốn thử bản PhoWhisper-large đã chuyển sang định dạng chạy với Faster-Whisper cho tiếng Việt; cần thêm tài nguyên/thời gian. |

Tên PhoWhisper ở bảng là **bản chuyển đổi CTranslate2**, không phải tên kho `vinai/PhoWhisper-large` gốc. Không cần tải cả ba model: máy chỉ tải model bạn chọn khi chạy ASR lần đầu. Model được lưu ở `models/asr/` và không được đưa lên Git. Kết quả nào tốt hơn với cuộc họp của bạn cần nghe và so sánh thực tế.

## 4. Mở ứng dụng

Trong PowerShell ở thư mục dự án, chạy:

```powershell
docker compose up -d --build
```

Lần đầu Docker có thể mất khá lâu để tải và dựng các thành phần. Khi lệnh kết thúc, chạy:

```powershell
docker compose ps
```

Đợi các dịch vụ khởi động; sau đó mở **<http://localhost:3000>** trong trình duyệt. Nếu trang chưa hiện, chờ thêm một chút rồi tải lại. Không cần mở cổng 8000 hay 4566 bằng trình duyệt để dùng giao diện.

## 5. Tạo bản ghi cuộc họp

1. Vào **<http://localhost:3000/meetings/new>**.
2. Giữ lựa chọn **Tải video hoặc audio** và chọn tệp thử. Chưa chọn **Ghi âm trực tiếp** cho lần thử đầu.
3. Đặt **Tên cuộc họp**, kiểm tra thời gian bắt đầu, rồi bấm **Tiếp tục**.
4. Ứng dụng tải tệp lên và bắt đầu xử lý. Mở tab **ASR / Bản ghi** để xem tiến độ **ASR · Nhận dạng lời nói** và **Xác định người nói**.
5. Khi bản ghi xuất hiện, bấm vào câu để nghe lại và đối chiếu với âm thanh. Nếu vừa tải model lần đầu, hãy chờ lâu hơn các lần sau.

Nếu đã thấy chữ nhưng mọi lượt đều là `SPEAKER_00`, đó là do cấu hình `DIARIZATION_PROVIDER=energy` chỉ đặt nhãn người nói tạm. Bước 7 giải thích cách bật phân biệt giọng nói.

## 6. Đổi model để so sánh

1. Mở lại cấu hình bằng `notepad .env`.
2. Thay dòng `ASR_MODEL` bằng một giá trị khác trong bảng ở bước 3. Lưu tệp.
3. Áp dụng cấu hình mới:

   ```powershell
   docker compose up -d --force-recreate api worker
   ```

4. **Tạo cuộc họp mới** với cùng tệp thử để so sánh. Bản ghi của cuộc họp cũ đã được lưu, nên đổi model không tự nhận dạng lại cuộc họp cũ.

Model mới sẽ được tải ở lần xử lý đầu tiên. Muốn xem model đã được cache trên máy, mở thư mục `models/asr/` trong dự án; tên thư mục có dạng `models--...`.

## 7. Phân biệt nhiều người nói bằng Nemotron 3

Trên Windows, cài runtime một lần theo [hướng dẫn chính thức của NVIDIA](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/docs/install.md). Mở PowerShell tại thư mục dự án rồi chạy:

```powershell
Invoke-WebRequest 'https://raw.githubusercontent.com/NVIDIA/NeMo-Speech.cpp/main/scripts/install.ps1' -OutFile '.\models\diarization\nemo-install.ps1'
& '.\models\diarization\nemo-install.ps1' -Backend cpu -BinaryOnly
& "$env:LOCALAPPDATA\Programs\NeMoSpeech\bin\nemo-speech.exe" pull nemotron-3-diarization
```

Lệnh `pull` lưu model trong cache của Windows. Chép model vào thư mục dự án bằng các lệnh sau; model không được đưa lên Git:

```powershell
$model = Get-ChildItem "$env:LOCALAPPDATA\NeMoSpeech\models\nvidia\Nemotron-3-Diarization" -Recurse -Filter 'Nemotron-3-Diarization.q8_0.gguf' | Select-Object -First 1 -ExpandProperty FullName
New-Item -ItemType Directory -Force '.\models\diarization\nemotron-3' | Out-Null
Copy-Item -LiteralPath $model -Destination '.\models\diarization\nemotron-3\Nemotron-3-Diarization.q8_0.gguf'
```

Mở `.env`, đặt `DIARIZATION_PROVIDER=nemotron`, `NEMOTRON_BASE_URL=http://host.docker.internal:8765` và `NEMOTRON_API_KEY=` bằng một chuỗi bí mật ngẫu nhiên. Có thể tạo chuỗi trong PowerShell bằng `[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))`; không chia sẻ chuỗi này. Sau đó chạy:

```powershell
& '.\scripts\start-nemotron.ps1'
docker compose up -d --build api worker web
```

Mỗi lần khởi động lại máy, chạy `scripts/start-nemotron.ps1` trước khi xử lý cuộc họp. Nemotron tự ước lượng tối đa 8 người nói; mục **Nhận diện lại người nói** chỉ chạy lại Nemotron trên audio và ASR đã lưu, không có ô ép số người. Whisper vẫn là model chuyển âm thanh thành chữ.

### Tùy chọn cũ: pyannote

Nếu muốn hiện `SPEAKER_00`, `SPEAKER_01`… theo giọng nói, cần bật pyannote. Bước này cần tài khoản Hugging Face và quyền truy cập model:

1. Đăng nhập Hugging Face, mở trang [pyannote speaker diarization community-1](https://huggingface.co/pyannote/speaker-diarization-community-1), điền thông tin được yêu cầu rồi bấm **Agree and access repository**. Bạn phải xem được danh sách tệp của model.
2. Tạo Hugging Face token có quyền **Read** đối với model này. Sao chép token, **không gửi token cho người khác**.
3. Mở `.env` bằng `notepad .env`, đặt:

   ```dotenv
   DIARIZATION_PROVIDER=pyannote
   DIARIZATION_NUM_SPEAKERS=
   HF_TOKEN=dan_token_cua_ban_vao_day
   ```

   Thay phần sau dấu `=` của `HF_TOKEN` bằng token thật, không thêm dấu nháy. Để trống `DIARIZATION_NUM_SPEAKERS` để model tự ước lượng số người nói. Lưu tệp.
4. Áp dụng cấu hình:

   ```powershell
   docker compose up -d --force-recreate api worker
   ```

5. Tạo cuộc họp mới để chạy cả ASR và pyannote. Lần đầu pyannote cũng cần tải model và có thể xử lý lâu. Nhãn speaker là ước lượng theo giọng; các câu ngắn, tiếng chồng lấn hoặc âm thanh kém có thể bị gán sai. Nếu đã biết khoảng số người, có thể dùng mục **Nhận diện lại người nói** trong tab bản ghi để thử lại.

Tệp `.env` chỉ lưu trên máy của bạn và không nên đưa lên Git. Nếu pyannote báo lỗi **401/403**, kiểm tra tài khoản đã được cấp quyền xem tệp model và token có quyền đọc đúng kho đó.

## 8. Dừng và mở lại

Khi dùng xong, chạy:

```powershell
docker compose down
```

Lần sau mở Docker Desktop và chạy lại trong thư mục dự án:

```powershell
docker compose up -d
```

`docker compose down` dừng ứng dụng nhưng giữ dữ liệu trong volume. **Đừng dùng `docker compose down -v`** nếu muốn giữ các cuộc họp đã lưu.

## 9. Lấy phiên bản code mới từ Git

Nếu bạn tải dự án bằng `git clone` và người phụ trách báo đã cập nhật code, mở PowerShell tại thư mục dự án rồi chạy:

```powershell
git pull
docker compose up -d --build
```

File `.env` và model đã tải ở `models/asr/` chỉ nằm trên máy bạn, không đi cùng Git. Nếu `git pull` báo xung đột vì bạn đã sửa code, nhờ người phụ trách hỗ trợ trước khi tiếp tục.

## Khi gặp lỗi

| Bạn thấy gì? | Cách xử lý đầu tiên |
| --- | --- |
| `docker` không được nhận diện | Cài Docker Desktop, mở PowerShell mới rồi thử lại. |
| Docker không kết nối được | Mở Docker Desktop và chờ ứng dụng chạy xong. |
| Trang `localhost:3000` không mở | Chạy `docker compose ps`; đợi web/API khởi động. Nếu có lỗi, chạy `docker compose logs --tail=80 web api`. |
| Đã tải tệp nhưng chưa có bản ghi | Model có thể đang tải hoặc xử lý. Chạy `docker compose logs --tail=80 worker` để xem tiến độ/lỗi. |
| Báo không tải được model | Kiểm tra Internet, tên `ASR_MODEL` và dung lượng trống. |
| Chỉ có `SPEAKER_00` | Với `energy`, đây là kết quả dự kiến. Làm bước 7 nếu cần phân biệt giọng nói. |
| Tab tóm tắt/việc cần làm báo **Tạm tắt** | Đây là kết quả dự kiến khi `ENABLE_LLM_FEATURES=false`; ASR vẫn chạy. |
| Đổi model nhưng bản ghi cũ không thay đổi | Tạo cuộc họp mới sau khi khởi động lại `api worker` như bước 6. |

Nếu vẫn lỗi, gửi cho người phụ trách dự án **ảnh lỗi**, tên bước đang làm và kết quả `docker compose ps` cùng `docker compose logs --tail=80 worker`. **Xóa token/mật khẩu nếu log có chứa chúng trước khi gửi.**

Muốn tìm hiểu cấu hình đầy đủ và cách chạy LLM, đọc [hướng dẫn phát triển chi tiết](00-getting-started.md). Danh sách model và nơi lưu weights nằm ở [models/README.md](../models/README.md).
