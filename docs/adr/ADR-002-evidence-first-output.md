# ADR 002 Output ưu tiên evidence

## Trạng thái

Đã chấp nhận cho baseline.

## Quyết định

LLM output là proposal không đáng tin cậy. Mỗi decision, action item, summary claim và NoteChat answer được publish phải chứa source alias và quote text. Backend resolve alias tới utterance đã persist, kiểm tra quote similarity và hydrate timestamp value.

## Lý do

Quyết định này xử lý trực tiếp timestamp bị hallucinate, quote bịa và việc vô tình nâng một thảo luận chưa giải quyết thành final decision. Nó cũng cung cấp product primitive Click-to-Seek.

## Hệ quả

Extractor có thể ít đầy đủ hơn free-form summarizer, nhưng hệ thống giải thích được mọi claim được chấp nhận và từ chối nội dung không có hỗ trợ. Verification failure trở thành research metric hạng nhất.
