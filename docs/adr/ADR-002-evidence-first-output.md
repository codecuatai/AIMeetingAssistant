# ADR 002 Output ưu tiên evidence

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

LLM output là proposal không đáng tin cậy. Decision và action item chỉ được publish
khi có source alias và quote text hợp lệ; các citation trong NoteChat cũng phải trỏ
được về evidence đã persist. Backend resolve alias tới utterance, kiểm tra quote
similarity và hydrate timestamp value.

Baseline hiện tại chưa kiểm tra claim-level evidence cho toàn bộ overview và
technical topics, vì hai trường này vẫn là text summary. NoteChat trả citation riêng
cho câu trả lời nhưng chưa có một validator claim-level độc lập. Hai phần này là
hạng mục nghiên cứu/implementation tiếp theo, không được xem là đã hoàn tất chỉ vì
schema có trường citation.

## Lý do

Quyết định này xử lý trực tiếp timestamp bị hallucinate, quote bịa và việc vô tình nâng một thảo luận chưa giải quyết thành final decision. Nó cũng cung cấp product primitive Click-to-Seek.

## Hệ quả

Extractor có thể ít đầy đủ hơn free-form summarizer, nhưng hệ thống giải thích được
mọi decision/action/citation được chấp nhận và từ chối nội dung không có hỗ trợ.
Verification failure trở thành research metric hạng nhất; độ bao phủ evidence của
overview/topics cần được đo riêng khi validator được bổ sung.
