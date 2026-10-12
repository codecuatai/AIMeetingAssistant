# NoteChat và RAG

| Trạng thái | Partial / Prototype |
| --- | --- |
| Dành cho | Product, Người dùng nghiệp vụ, Backend, AI |
| Bằng chứng | RAG indexing/retrieval code và API citation path; chưa có retrieval benchmark |

## Tóm tắt cho người dùng

Người dùng có thể hỏi về một cuộc họp và nhận câu trả lời kèm đoạn ghi âm/bản ghi liên quan. Câu trả lời chỉ nên được dùng như trợ lý tra cứu; người dùng vẫn cần mở citation khi thông tin có ảnh hưởng đến quyết định.

## 1. Mục tiêu

Cho phép hỏi đáp sau cuộc họp trên transcript/index đã tạo, kèm citation có thể click-to-seek về source utterance.

## 2. Kỹ thuật và công nghệ hiện tại

- Chunk transcript theo source/time boundary.
- Indexing tách khỏi retrieval bằng provider ports.
- Retrieval hiện có lexical path và PostgreSQL adapter; embedding production chưa được xác nhận.
- API hỗ trợ chat response và SSE stream.
- Citation dùng source alias để liên kết tới transcript và timestamp đã hydrate.

## 3. Trạng thái

**Partial:** RAG indexing/retrieval, NoteChat API, SSE và citation path đã có. LiveAssistant trong lúc họp, semantic embedding quality, authenticated retrieval filter và citation benchmark chưa hoàn thiện.

## 4. Liên kết implementation

- Frontend: `apps/web/src/features/note-chat/`, `apps/web/src/components/workspace/chat-view.tsx`
- Worker RAG: `services/worker/src/worker/pipelines/rag/`
- API assistant/chat: `services/api/src/app/modules/assistant/`
- Evidence rule: [`evidence-grounded-summary.md`](evidence-grounded-summary.md)
- API contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)

## 5. Đánh giá cần bổ sung

Đo retrieval recall/precision theo source, citation coverage, answer rejection rate, first-token latency và hành vi khi query vượt phạm vi meeting hoặc cross-tenant.
