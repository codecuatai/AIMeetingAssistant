# Hướng dẫn codebase

## 1. Cấu trúc thư mục mục tiêu

```text
apps/web/src/
  app/                         route, metadata, global style
  components/workspace/        transcript, player, summary, kanban, chat
  features/                    hook và view model theo feature
  lib/                         API client, auth client, realtime client

services/api/src/
  api/                         REST, WebSocket và SSE adapter
  core/                        setting và auth primitive
  domain/                      enum, value object, aggregate rule
  modules/
    identity/                  organization, role, authorization
    meetings/                  meeting lifecycle và command
    media/                     upload session và asset metadata
    transcript/                utterance và source alias
    speakers/                  diarization và HITL label
    intelligence/              extraction, verification, deadline
    review/                    human edit, confirmation và export
    assistant/                 retrieval và chat có citation
  infrastructure/              PostgreSQL, event hub và S3 adapter
  services/                    application orchestration và policy

services/worker/src/
  tasks/                       task entrypoint có retry, nhóm theo queue
  pipelines/                   orchestration năm nhóm runtime và processor deterministic
    media_ingestion/           kiểm tra upload và đăng ký media
    audio_preprocessing/       normalization, echo, VAD và waveform port
    speech_to_text/            ASR model, filter và provider port
    speaker_diarization/       turn, alignment và speaker provider port
    intelligence/              serialize source và extraction port
    rag/                       boundary indexing và retrieval
    exports/                   export port cho Markdown, JSON và PDF
  agents/                      contract extractor, verifier và late-joiner
  providers/                   adapter ASR, diarization, translation, embedding và LLM

packages/contracts/
  json/                        wire schema có version
  src/                         consumer type TypeScript

infra/
  postgres/migrations/         database migration chỉ tiến về phía trước
  docker/                      production image và runtime manifest
```

Baseline hiện đã có các API module và folder worker pipeline rõ ràng. Provider adapter nằm ở worker `providers/`; API `infrastructure/` chỉ giữ repository, event hub và object-storage adapter. Logic của stage giữ deterministic và có thể test. Feature mới nên tuân theo module layout thay vì tiếp tục thêm một folder utility dùng chung.

## 2. Quy tắc dependency

![Cấu trúc Codebase và quy tắc chiều phụ thuộc](../asset/clean-dependency-architecture.png)

1. `domain` chỉ import standard library và Pydantic; không bao giờ import FastAPI, SQLAlchemy, Celery hoặc provider SDK.
2. `api` chuyển HTTP message thành application command và không chứa provider logic.
3. `services` orchestration use case và phụ thuộc vào port, không phụ thuộc provider cụ thể.
4. `infrastructure` triển khai port và sở hữu chi tiết SDK/database.
5. Worker gọi application service hoặc pipeline port; không thay đổi table bằng SQL tùy tiện.
6. Web component dùng contract và API client; không triển khai lại business validation.

## 3. Quy ước đặt tên và schema

- Python: dùng `snake_case` bên trong; dùng Pydantic alias tường minh cho wire field `camelCase`.
- TypeScript: dùng `camelCase` cho contract và UI state.
- ID: UUID cho persistence; alias `sN` local theo meeting chỉ dùng cho evidence.
- Event: dạng quá khứ, phân tách bằng dấu chấm và version theo khả năng tương thích của payload.
- Error: code viết hoa ổn định, user message an toàn và diagnostic detail riêng tư.
- Mọi thay đổi public schema phải cập nhật contract version, fixture và compatibility test.

## 4. Checklist triển khai feature

Trước khi merge một feature, cần có:

- mapping tới requirement/business rule;
- domain test cho invariant;
- thay đổi API/contract và fixture;
- authorization test;
- observability event hoặc metric;
- ảnh hưởng tới migration và retention;
- acceptance test hoặc lý do rõ ràng nếu không áp dụng;
- cập nhật tài liệu và ADR nếu thay đổi một quyết định baseline.

## 5. Triển khai hiện tại và mở rộng production

Repository có local vertical slice có thể chạy trong `services/api`: tạo meeting, kiểm tra lifecycle, xử lý candidate dựa trên evidence, hydrate timestamp, policy cho task chưa giao và đọc summary. Slice dùng in-memory repository và nhận trực tiếp utterance/candidate đã normalize để test domain và contract mà không giả định ASR hoặc LLM provider đã kết nối.

Baseline hiện đã có các adapter/route chạy được cho FFmpeg, Groq/OpenAI-compatible hoặc sidecar ASR, energy diarization, heuristic/Gemini-compatible LLM, PostgreSQL/LocalStack S3 trong Compose, JWT register/login/me, WebSocket/SSE và export Markdown/JSON/PDF phía worker. Tuy nhiên đây chưa phải production readiness đầy đủ: tenant authorization trên meeting route, voice-sample diarization, provider/model pinning, outbox/durable fan-out, audit đầy đủ và benchmark NFR vẫn cần hoàn thiện. Interface và data contract được giữ ổn định để bổ sung các năng lực này mà không thay đổi invariant cốt lõi của sản phẩm.

When a provider is added, keep this dependency direction:

```text
HTTP/WebSocket/SSE adapter
          ↓
application service / use case
          ↓
domain rules + provider/repository ports
          ↓
infrastructure adapter or worker task
```

Không đặt FFmpeg, lời gọi SDK, SQL query hoặc prompt template trong route handler hay React component.
