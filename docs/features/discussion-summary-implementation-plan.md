# Kế hoạch: tóm tắt cuộc họp theo từng vấn đề thảo luận

## 1. Mục tiêu và phạm vi

Áp dụng trước cho **AI Meeting Assistant bản web** (`apps/web`, `services/api`, `services/worker`). Mỗi vấn đề có nội dung thảo luận đáng kể trong transcript được thể hiện bằng **một gạch đầu dòng**. Nhiều lượt nói về cùng vấn đề được gom lại; vấn đề quay lại ở cuối cuộc họp được cập nhật, không tạo mục trùng. Mỗi mục diễn đạt cụ thể điều đã bàn, các phương án hoặc bất đồng quan trọng, và kết quả hiện tại. Quyết định, việc cần làm và câu hỏi chưa chốt vẫn có phần riêng.

“Mỗi ý” ở đây là một vấn đề/thông tin có giá trị khi xem lại cuộc họp. Lời chào, nhắc lại nguyên văn, nhiễu ASR và trao đổi không có nội dung nghiệp vụ không tạo gạch đầu dòng. Nếu một chủ đề chứa hai vấn đề độc lập có kết quả khác nhau thì tách thành hai mục.

**Đầu ra mẫu:**

> - **Lỗi đăng nhập trên Staging:** Nhóm ghi nhận lỗi khi nhiều yêu cầu đến đồng thời, thảo luận việc tăng Redis connection pool và kiểm tra timeout API. Chưa chốt cách sửa; cần đo tải trước. [Các đoạn transcript làm căn cứ]

Mục tiêu là **độ bao phủ chủ đề** và **khả năng kiểm chứng**, không phải kéo dài câu trả lời bằng nội dung chung chung. Không suy ra đồng thuận, người phụ trách hoặc thời hạn khi transcript không nói rõ.

## 2. Hiện trạng trong mã nguồn

- `services/worker/src/agents/extractor/llm_agent.py`: prompt chỉ yêu cầu 5–7 executive summary points, lấy toàn bộ transcript vào một lần gọi LLM.
- `services/worker/src/agents/extractor/contract.py`: cắt `executiveSummary` ở 7 mục; `technicalTopics` chỉ là chuỗi tên chủ đề; `overview` ghép các điểm tóm tắt.
- `services/worker/src/agents/verifier/grounding.py`: xác minh quote và source ID cho một số collection; chưa có collection cho thảo luận theo vấn đề. Bộ kiểm tra quote chứng minh câu trích có thật, chưa chứng minh mọi mệnh đề diễn giải đều đúng.
- `packages/contracts/src/meeting.ts` và `packages/contracts/json/meeting-output.schema.json`: hợp đồng kiểu dữ liệu và JSON Schema cần mở rộng. Hiện schema JSON chưa khai báo hai trường runtime đã trả là `executiveSummary` và `lateJoinerBriefingEvidence`; phải đồng bộ trước khi dùng schema làm cổng kiểm tra mới.
- `apps/web/src/components/workspace/summary-view.tsx`: hiện thị “Kết luận nhanh” và thẻ tên “Chủ đề chính được thảo luận”, chưa có diễn biến theo chủ đề.
- `services/worker/src/pipelines/exports/renderers.py` và `services/api/src/api/routes/meetings.py`: có hai đường xuất báo cáo; cả hai phải nhận mục thảo luận mới.
- `services/worker/src/pipelines/runner.py`: `_extract_and_verify` là điểm nối extractor → verifier → lưu summary. `INTELLIGENCE` đã có checkpoint theo meeting/revision.

## 3. Công nghệ cần dùng

Tận dụng công nghệ đang có; **chưa cần thêm vector database, framework agent hoặc model mới**.

- **Python 3.12, Celery, Pydantic/JSON Schema** ở worker: chia transcript, trích xuất JSON có cấu trúc, gom vấn đề, xác minh và lưu kết quả. Celery tiếp tục chạy stage `INTELLIGENCE` bất đồng bộ; không đưa tác vụ LLM vào request đồng bộ của FastAPI.
- **LLM provider hiện tại** qua `build_llm_provider`: Gemini API ở chế độ `auto`/`api_key` hoặc Ollama ở chế độ `local`. Prompt và schema giống nhau để có thể so sánh hai chế độ. Dùng `response_format=json_object` hiện có; kiểm tra schema tại worker vì tên schema trong prompt chưa tự bảo đảm output hợp lệ.
- **FastAPI + PostgreSQL JSON summary**: phục vụ summary có thêm trường mới, giữ khả năng đọc các meeting cũ. Không cần migration bảng nếu summary đang được lưu dưới dạng JSON; xác nhận bằng integration test với PostgreSQL.
- **TypeScript contracts + Next.js/React**: khai báo type, hiển thị một danh sách gạch đầu dòng có nút mở các đoạn transcript liên quan.
- **pytest, typecheck, E2E**: kiểm thử quy tắc gộp, bằng chứng, tương thích dữ liệu cũ, giao diện và export.

## 4. Hợp đồng dữ liệu đề xuất

Thêm `discussionItems?: DiscussionItem[]` vào `executiveSummary8Groups`. Trường là optional để báo cáo cũ tiếp tục mở được; báo cáo mới luôn trả mảng, kể cả rỗng. Không thay nghĩa hoặc giới hạn của `executiveSummary`, vốn vẫn là phần đọc nhanh.

```ts
type DiscussionItem = {
  topicId: string;                 // ổn định trong một meeting/revision
  title: string;                   // tên vấn đề cụ thể, không chỉ là từ khóa
  discussion: string;              // 1–3 câu mô tả điều đã trao đổi
  outcome: string | null;          // kết quả được nói rõ; null nếu chưa có
  status: "DECIDED" | "OPEN" | "DEFERRED" | "INFORMATIONAL";
  evidence: Array<{
    sourceId: string;
    exactQuote: string;
    startTime: number;             // backend điền từ transcript
    endTime: number;               // backend điền từ transcript
    verificationScore: number;     // độ khớp quote với phát ngôn nguồn
  }>;
};
```

`evidence` là mảng vì một gạch đầu dòng có thể dựa trên nhiều lượt nói. Model chỉ trả `sourceId` và `exactQuote`; backend tự điền thời gian và điểm khớp, không tin timestamp do model tạo. Quy tắc dữ liệu: `title` và `discussion` không rỗng; `evidence` có ít nhất một nguồn hợp lệ; `DECIDED` phải có câu chốt làm bằng chứng; `outcome` không tự suy đoán. Kiểm tra từng phần tử evidence; nếu một trích dẫn bị loại, phải viết lại hoặc loại phần diễn giải phụ thuộc vào nó. Không giữ nguyên mục `DECIDED` khi mất trích dẫn chốt.

Trước khi mở rộng schema, đồng bộ JSON Schema với output runtime hiện tại. Sau đó thêm trường mới vào TypeScript và JSON Schema, thêm fixture mới và kiểm tra serialization. Giữ `schemaVersion=1.0.0` cho bước triển khai cộng thêm trường optional; client mới đọc được báo cáo cũ. Client cũ dùng schema nghiêm ngặt có thể từ chối trường mới, nên cập nhật client/schema cùng đợt. Nếu sản phẩm muốn coi thay đổi shape là phiên bản công khai mới thì tạo `1.1.0` và cho client đọc cả hai phiên bản, không đổi version một phía.

## 5. Thuật toán trích xuất

### Bước A — Chuẩn bị transcript

Chỉ dùng transcript final sau ASR/diarization. Mỗi utterance có `sourceId`, nội dung, thời gian và `speakerLabel` nếu nhận dạng được. Gửi nhãn người nói làm ngữ cảnh phụ ngoài tiền tố `[sourceId]` để không phá heuristic parser; nhãn âm thanh không chứng minh tên thật hoặc sự đồng thuận. Loại các dòng trống, giữ nguyên thứ tự và ID. Không xóa một đoạn chỉ vì trông “ít quan trọng” trước bước kiểm tra độ bao phủ; ASR có thể sai và một câu ngắn có thể là quyết định.

### Bước B — Chia cuộc họp dài

Đặt ngân sách đầu vào theo khả năng provider, đo bằng token hoặc ước lượng bảo thủ theo ký tự, không chia theo số câu cố định. Chia ở ranh giới utterance; chồng lấn một số utterance giữa hai cửa sổ để không cắt đứt vấn đề. Với một cửa sổ, tạo `discussionItems` cùng các phần summary khác trong **một** lần gọi LLM. Với nhiều cửa sổ, mỗi cửa sổ trả ứng viên rồi dùng bước reduce để hợp nhất và viết mục thảo luận; tránh các lần gọi tuần tự không cần thiết trên Ollama local.

### Bước C — Hợp nhất vấn đề

Hợp nhất các ứng viên cùng vấn đề theo nội dung và nguồn, không chỉ so khớp tên. Có thể dùng một lần gọi LLM có cấu trúc cho bước merge; bắt buộc đưa các candidate và nguồn đã trích, không cho thêm sự kiện mới. Duy trì `topicId` theo thứ tự xuất hiện đầu tiên. Khi vấn đề được bàn lại, cập nhật diễn biến và trạng thái sau cùng; giữ lại phương án/bất đồng quan trọng trước khi chốt. Tách khi hai vấn đề có câu hỏi hoặc kết quả độc lập. Khử mục trùng giữa các cửa sổ.

### Bước D — Viết gạch đầu dòng

Với từng vấn đề, tạo `title`, `discussion`, `outcome`, `status`, `evidence`. Prompt yêu cầu nêu **đã bàn điều gì, lý do/phương án nào, kết quả ra sao**; dùng câu cụ thể có chủ thể/sự kiện thay vì “nhóm đã thảo luận về X”. Không ép số lượng 5–7; giới hạn theo độ dài từng mục và ngân sách tổng, có phân trang hoặc thu gọn ở giao diện nếu nhiều mục. `executiveSummary` 3–5 ý chỉ được tạo sau hoặc song song từ các vấn đề đã xác minh.

### Bước E — Xác minh và kiểm tra bao phủ

Mở rộng `GroundingVerifier` để kiểm tra **từng** `evidence.sourceId` tồn tại, `exactQuote` khớp văn bản nguồn, và hydrate thời gian. Kiểm tra cấu trúc/status; không coi kiểm tra quote là xác minh ngữ nghĩa hoàn toàn. Coverage audit chỉ gọi LLM bổ sung khi có đoạn thảo luận đáng kể chưa được bao phủ; gom các utterance liên tiếp và kèm ngữ cảnh trước/sau. Các câu chốt, phản đối hoặc giao việc ngắn phải được xem xét dù dưới ngưỡng từ. Dừng sau một vòng sửa có giới hạn để tránh vòng lặp vô hạn và tăng chi phí bất ngờ. Lưu số mục bị từ chối, nguồn chưa bao phủ và nguyên nhân vào checkpoint/log để đánh giá.

### Bước F — Lưu và phục vụ

Trong `PipelineRunner._extract_and_verify`, lưu cả `discussionItems` và các collection hiện tại. API `GET /summary` trả trường mới. Khi retry summary, dùng revision hiện có theo cơ chế pipeline; không ghi đè xác nhận của người dùng mà không có quy tắc rõ ràng. Báo cáo cũ không có trường mới thì UI hiển thị nội dung cũ.

## 6. Giao diện và export

- Đặt phần **“Nội dung thảo luận theo vấn đề”** ngay sau “Kết luận nhanh”. Mỗi `<li>` hiển thị tên vấn đề, 1–3 câu thảo luận, trạng thái/kết quả và các mốc nghe lại. Thứ tự theo lần xuất hiện đầu tiên; nếu hơn khoảng 10 mục thì thu gọn phần sau hoặc thêm mục lục, **không cắt dữ liệu**.
- `technicalTopics` có thể giữ để tương thích nhưng không dùng làm thay thế cho nội dung thảo luận. Quyết định và việc cần làm vẫn ở các phần riêng; nếu cùng một sự kiện xuất hiện trong mục thảo luận, viết ngắn để tránh lặp nguyên văn.
- Cập nhật export Markdown ở **cả** worker renderer và API route; JSON tự mang trường mới. Kiểm tra PDF hiện tại vì renderer chỉ lấy 58 dòng đầu và thay ký tự Unicode bằng ASCII, có nguy cơ mất mục và hỏng chữ tiếng Việt khi nội dung dài. Trước khi coi PDF là đầu ra đạt yêu cầu, cần renderer có font Unicode và phân trang; đây là việc phụ thuộc trực tiếp vào yêu cầu tóm tắt đầy đủ.
- Nếu cần người dùng sửa từng gạch đầu dòng, bổ sung ở một phase riêng: API sửa mục với lịch sử chỉnh sửa và nhãn “đã sửa thủ công”. Luồng review hiện tại chỉ xác nhận/từ chối toàn bộ summary, chưa sửa discussion item.

## 7. Thứ tự triển khai đề xuất

1. **Baseline và dữ liệu mẫu:** chọn 10–20 cuộc họp đã được phép dùng để đánh giá, gồm cuộc họp ngắn/dài và có vấn đề quay lại nhiều lần. Gán nhãn thủ công danh sách vấn đề quan trọng, trạng thái và đoạn bằng chứng. Ghi baseline của output hiện tại trước khi sửa.
2. **Contract + kiểm chứng:** đồng bộ JSON Schema hiện có, thêm `DiscussionItem`, thêm validator và fixture. Đây là lớp nền trước khi đổi prompt/UI.
3. **Extractor v2:** thêm phân cửa sổ, trích xuất ứng viên, merge, coverage audit và cấu hình ngân sách token/thời gian. Dùng fake provider trong unit test để test logic, gọi provider thật trên bộ mẫu nhỏ.
4. **Pipeline + lưu trữ:** nối extractor v2 vào `INTELLIGENCE`, giữ revision/checkpoint, logging về số cửa sổ, số mục, nguồn bị bỏ và mục bị verifier từ chối. Kiểm tra retry và PostgreSQL.
5. **UI + export:** thêm section mới, liên kết nghe transcript, trạng thái và tương thích summary cũ; cập nhật cả hai đường Markdown export, rồi xử lý PDF nếu PDF thuộc phạm vi phát hành.
6. **Đánh giá và phát hành:** chạy thử trên bộ mẫu, sửa prompt/merge theo lỗi thật; bật theo cờ cấu hình cho một nhóm dữ liệu thử trước, theo dõi latency, token/chi phí, lỗi JSON và độ bao phủ. Sau khi đạt tiêu chí mới bật mặc định. Không cần triển khai lại ASR/RAG.

### Danh sách thay đổi theo tệp

- `services/worker/src/agents/extractor/llm_agent.py`: tách prompt tìm vấn đề, prompt hợp nhất và prompt viết mục; bỏ giới hạn 5–7 khỏi danh sách thảo luận (giữ phần executive summary ngắn).
- `services/worker/src/agents/extractor/`: thêm module chia transcript ở ranh giới utterance, merge theo topic và coverage audit; giữ interface của `LlmExtractor` rõ ràng để có thể fake provider trong test.
- `services/worker/src/providers/llm/openai_compatible.py` và config liên quan: thêm ngân sách đầu ra có thể cấu hình nếu provider chấp nhận tham số tương ứng; xác nhận tương thích riêng cho Gemini/Ollama trước khi gửi request. Ghi số request và thời gian xử lý, không log transcript hay API key.
- `services/worker/src/agents/verifier/grounding.py`: xác minh mọi evidence của `discussionItems`, hydrate thời gian, từ chối ID/quote sai và lưu lý do.
- `services/worker/src/agents/extractor/contract.py`, `services/worker/src/pipelines/runner.py`: nối các mục đã xác minh vào output, không cắt ở 7, giữ các trường cũ.
- `packages/contracts/src/meeting.ts`, `packages/contracts/json/meeting-output.schema.json`: đồng bộ schema hiện tại rồi thêm trường optional mới; kiểm thử hai bản báo cáo cũ/mới.
- `apps/web/src/components/workspace/summary-view.tsx` và CSS liên quan: một `<li>` cho một vấn đề, điều hướng theo source ID, trạng thái và phần thu gọn khi dài.
- `services/worker/src/pipelines/exports/renderers.py` **và** `services/api/src/api/routes/meetings.py`: đồng nhất Markdown/JSON export. API hiện không gọi chung renderer worker; muốn chia sẻ hàm phải đóng gói cho cả hai image, hoặc dùng kiểm thử đối chiếu đầu ra. Cải thiện PDF trước khi dùng PDF làm bản báo cáo đầy đủ.
- `services/worker/tests/`, `services/api/tests/` và kiểm tra frontend: thêm fixture nhiều chủ đề, kiểm chứng evidence, compatibility và E2E.

Cờ triển khai: `DISCUSSION_SUMMARY_V2_ENABLED` ở worker, mặc định bật cho môi trường phát triển; đặt `false` để quay về prompt cũ cho các lần xử lý sau. Khi bật, nếu model trả JSON không hợp lệ hoặc bước hợp nhất lỗi, báo lỗi stage rõ ràng và giữ transcript; không âm thầm xuất một bản “đầy đủ” nhưng thiếu chủ đề. Có thể retry ở revision mới sau khi sửa cấu hình.

## 8. Kiểm thử và tiêu chí nghiệm thu

**Unit/contract:** ít nhất các ca: 1 vấn đề qua nhiều lượt nói; cùng vấn đề xuất hiện ở hai cửa sổ; hai vấn đề tên gần giống nhưng kết quả khác; quyết định bị đảo ở cuối; >7 vấn đề; nguồn ID sai; quote không khớp; meeting rỗng; output JSON thiếu/trùng ID; báo cáo cũ không có `discussionItems`. Kiểm tra schema cả output worker và API.

**Integration/UI:** một meeting chạy từ transcript đã align đến summary lưu trong PostgreSQL, hiển thị ở Next.js, nghe lại đúng đoạn, xuất Markdown/JSON và kiểm tra PDF sau khi cải thiện. Test cả API và Ollama local ở mức smoke; fake provider dùng cho CI để tránh phụ thuộc key/model.

**Đánh giá chất lượng thủ công:** trên tập mẫu được gán nhãn, đo recall của vấn đề quan trọng, số gạch trùng, độ đúng của trạng thái và tỷ lệ phát biểu không có căn cứ. Mục tiêu khởi đầu đề xuất: ≥90% vấn đề quan trọng được ghi nhận, 100% gạch có ID nguồn hợp lệ, ≥95% trạng thái đúng theo người đánh giá; sau baseline có thể điều chỉnh ngưỡng. Chỉ công bố các số đo khi đã chạy benchmark thực tế. Kiểm tra thêm chi phí và thời gian xử lý so với baseline, đặt ngưỡng vận hành dựa trên môi trường triển khai.

## 9. Rủi ro cần xử lý trong thiết kế

- **ASR bỏ sót lời nói:** bộ tóm tắt không thể khôi phục ý không có trong transcript; hiển thị bằng chứng và giữ đường nghe audio gốc.
- **Hợp nhất sai:** hai vấn đề gần giống có thể bị nhập một; kiểm tra theo câu hỏi/kết quả và dùng tập mẫu có ca khó.
- **Cuộc họp dài:** dễ vượt context/output token hoặc tốn nhiều request; chia theo utterance, giới hạn vòng audit, đo token/latency và lưu checkpoint.
- **Bằng chứng đúng chữ nhưng diễn giải sai:** verifier hiện tại chỉ so quote; cần đánh giá ngữ nghĩa thủ công trên mẫu và cân nhắc kiểm tra từng mệnh đề ở phase tiếp theo.
- **Nhiều chủ đề trên giao diện:** thu gọn và điều hướng, không áp trần số vấn đề trong dữ liệu.

## 10. Ngoài phạm vi đợt đầu

`VietNote/` là ứng dụng desktop có pipeline tóm tắt riêng (`keyPoints`, prompt Rust, ngân sách đầu ra 1.800 token). Không tự động nhận thay đổi của bản web. Sau khi bản web được nghiệm thu, có thể chuyển cùng hợp đồng `DiscussionItem` và tiêu chí đánh giá sang VietNote; riêng phần tóm tắt realtime cần cơ chế merge theo thời gian và tăng ngân sách đầu ra phù hợp.

## 11. Trạng thái sau đợt triển khai đầu

Đã nối `discussionItems` từ extractor, verifier, contract, API response, giao diện đến Markdown/PDF export. Transcript ngắn được trích trong một lần gọi; transcript dài được chia cửa sổ và hợp nhất. Có bước audit bổ sung khi xuất hiện khoảng trống đáng kể hoặc câu chốt ngắn chưa được bao phủ. PDF dùng font Unicode và phân trang. Cờ `DISCUSSION_SUMMARY_V2_ENABLED` bật mặc định trong môi trường phát triển và có thể tắt để quay về prompt cũ cho lần xử lý tiếp theo.

Đã kiểm tra bằng test worker/API, build và kiểm tra kiểu/lint web, cùng PDF mẫu nhiều trang. Image Docker sạch đã dựng thành công; API health và trang `/meetings` trả HTTP 200, worker kết nối Redis. Bằng chứng hiển thị của từng vấn đề phải khớp nguyên văn sau khi chuẩn hóa hoa/thường và khoảng trắng; câu model ghi gần giống được thay bằng utterance gốc khi source ID hợp lệ, thay vì hiển thị một câu trích sai. Một lần gọi Gemini với transcript giả lập đã trả ba vấn đề; chưa có benchmark chất lượng trên bộ 10–20 cuộc họp thực được gán nhãn, cũng chưa có số đo độ trễ/chi phí của nhiều cuộc họp dài. Vì vậy các mục tiêu chất lượng ở phần 8 vẫn là tiêu chí nghiệm thu cần đo, chưa phải kết quả đạt được.

Trong lần chạy cuộc họp dài đầu tiên, Gemini 3.5 Flash-Lite trả HTTP 503 nhiều lần. Worker hiện thử lại với giãn cách, luân phiên các khóa cấu hình và chuyển sang Gemini 3.1 Flash-Lite sau hai lỗi máy chủ liên tiếp; metadata ghi các model thực sự đã dùng. Giới hạn cửa sổ mặc định giảm xuống 6.000 ký tự. Nếu model ghi sai câu trích nhưng source ID tồn tại, verifier thay bằng nguyên văn utterance gốc và ghi nhận việc sửa; quyết định thiếu câu chốt khớp vẫn không được công nhận. Đây là kiểm chứng nguồn dẫn, chưa thay cho đánh giá ngữ nghĩa của toàn bộ câu diễn giải.

Lần chạy thực đầu tiên còn cho thấy bước merge bằng LLM có thể gom mất các ý khác nhau. Bản sửa tiếp theo dùng phép hợp nhất bảo toàn: giữ mọi mục từ từng cửa sổ, chỉ gộp khi tiêu đề giống nhau **và** nguồn dẫn chồng nhau. Cách này ưu tiên không bỏ sót vấn đề; các vấn đề được nhắc lại xa nhau có thể xuất hiện ở hai gạch khác nhau và cần đánh giá thêm trên tập mẫu trước khi triển khai merge ngữ nghĩa an toàn.
