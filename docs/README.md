# Tài liệu dự án

Hệ thống tài liệu này tập hợp và chuẩn hóa các nội dung chính của Master PRD v3.0 (bản gốc nằm tại `docs/source/AI_Meeting_Assistant_v3.docx`) thành Markdown có cấu trúc. Cần phân biệt hai loại tài liệu:

- `01-product/master-prd.md` là đặc tả mục tiêu sản phẩm/nghiên cứu. Các model, ngưỡng KPI, release gate và tính năng nâng cao trong tài liệu này là target cho tới khi có code, test và benchmark chứng minh.
- `00-getting-started.md`, `02-architecture/`, `03-domain/`, `04-api/`, `05-data/`, `06-security/`, `07-operations/`, `08-research/`, `09-frontend/`, `features/` và `adr/` là tài liệu triển khai. Đây là nơi phải phản ánh trạng thái code hiện tại, kể cả giới hạn hoặc phần chưa hoàn thiện.

Khi có mâu thuẫn, code và test là nguồn sự thật cho trạng thái triển khai; Master PRD là nguồn sự thật cho mục tiêu và phạm vi sản phẩm.

Để khởi động dự án, bắt đầu từ [README ở root](../README.md#khởi-động-toàn-bộ-dự-án-trên-windows-môi-trường-phát-triển), sau đó dùng [hướng dẫn phát triển local](00-getting-started.md) khi cần chạy native hoặc xử lý lỗi. Hai hướng dẫn này chỉ dùng dữ liệu thử. Mô hình **mỗi doanh nghiệp một bản cài độc lập**, nguồn image/model và các gate chưa đạt nằm ở [tài liệu tự host](07-operations/self-hosted-deployment.md).

Lần rà soát đồng bộ code và tài liệu gần nhất: **2026-10-20**.

## Quy tắc lưu trữ

- `docs/01-product/master-prd.md` là bản Markdown chuẩn để chỉnh sửa và review hằng ngày.
- `docs/source/` chứa tài liệu gốc được cung cấp hoặc xuất từ công cụ khác, không chỉnh sửa trực tiếp khi chưa cập nhật lại bản Markdown chuẩn.
- `docs/asset/` chứa hình ảnh, sơ đồ và tài nguyên được các tài liệu Markdown tham chiếu.
- README ở root và README cạnh từng service vẫn được giữ tại vị trí gần code để onboarding và công cụ repository tìm thấy dễ dàng.

![Bản đồ hệ thống tài liệu và lộ trình đọc theo vai trò](asset/docs-navigation-map.png)

## Chọn đường đọc

| Bạn là | Đọc trước |
| --- | --- |
| Người mới vào dự án | `00-getting-started.md` |
| Người dùng nghiệp vụ / non-tech | `01-product/business-overview.md` |
| Kỹ sư frontend | `04-api/api-contract.md`, `02-architecture/system-architecture.md` |
| Kỹ sư backend | `03-domain/domain-model.md`, `04-api/api-contract.md`, `05-data/data-model.md` |
| Kỹ sư AI/audio | `02-architecture/pipeline-boundaries.md`, `08-research/experiments.md` |
| Người vận hành/deploy | `07-operations/self-hosted-deployment.md`, `06-security/security-privacy.md`, `07-operations/quality-and-release.md` |
| Người review kiến trúc | `02-architecture/technology-stack.md`, `adr/` |
| Kỹ sư frontend / thiết kế sản phẩm | `09-frontend/ui-design.md`, `04-api/api-contract.md` |
| Phân tích một tính năng cụ thể | `features/<feature>.md` |
| Tóm tắt theo từng loại cuộc họp Agile/Scrum | `features/agile-meeting-summaries.md` |

## Quy tắc sở hữu tài liệu

Tài liệu [Hiểu Agile từ đầu và áp dụng vào AI Meeting Assistant](features/agile-meeting-summaries.md) bắt đầu bằng giải thích cho người không chuyên, sơ đồ chu trình và ví dụ hai tuần; sau đó nối từng ngữ cảnh với cách sản phẩm hỗ trợ Planning, Daily, Review, Retrospective và Refinement. Phần thiết kế đầu ra, evidence và tích hợp là đề xuất; các profile chuyên biệt chưa được coi là đã triển khai.

| Phạm vi | Tài liệu chuẩn | Người sở hữu |
| --- | --- | --- |
| Onboarding và phát triển local | `00-getting-started.md` | Engineering |
| Mục tiêu, phạm vi, persona, ưu tiên | `01-product/master-prd.md` | Product + Tech Lead |
| Kiến trúc runtime và pipeline | `02-architecture/system-architecture.md` | Tech Lead |
| Công nghệ, ownership và scaling path | `02-architecture/technology-stack.md` | Tech Lead |
| Domain, state machine, business rule | `03-domain/domain-model.md` | Backend + Product |
| REST/WebSocket/SSE và lỗi API | `04-api/api-contract.md` | Backend + Frontend |
| Schema, migration, retention | `05-data/data-model.md` | Backend + Data |
| Mô hình mối đe dọa, privacy, access control | `06-security/security-privacy.md` | Security owner |
| SLO, observability, gate, rollback | `07-operations/quality-and-release.md` | Engineering |
| Topology mỗi doanh nghiệp, dữ liệu/model và điều kiện tự host | `07-operations/self-hosted-deployment.md` | Engineering + Security owner |
| Metric, benchmark, ablation study | `08-research/experiments.md` | Research owner |
| Phân tích tính năng, trạng thái as-built và giới hạn | `features/` | Product + Engineering |
| Decision map mục tiêu D-01..D-12 | `01-product/architecture-decision-map.md` | Product + Tech Lead |
| Quyết định kiến trúc ổn định trong ngắn hạn | `adr/` | Architecture group |
| JSON contract cross-language | `../packages/contracts/` | API + Web |
| Thiết kế giao diện và từ ngữ hiển thị | `09-frontend/ui-design.md` | Product + Frontend |

## Mục lục theo 14 phần của Master PRD

| Phần PRD | Nội dung | Tài liệu triển khai |
| --- | --- | --- |
| 1 | Bối cảnh, mục tiêu, gap analysis | `01-product/master-prd.md` |
| 2 | Personas và nhu cầu | `01-product/master-prd.md` |
| 3 | Scope P0/P1/P2 | `01-product/master-prd.md` |
| 4 | Kiến trúc và pipeline 5 giai đoạn | `02-architecture/system-architecture.md` |
| 5 | AI models và signal processing | `02-architecture/system-architecture.md` |
| 6 | FR-01..FR-20 và state lifecycle | `03-domain/domain-model.md`, `04-api/api-contract.md` |
| 7 | Benchmark scenario và JSON contract | `04-api/api-contract.md`, `packages/contracts/` |
| 8 | BR-01..BR-10 | `03-domain/domain-model.md` |
| 9 | Dual-column UI và Click-to-Seek | `02-architecture/system-architecture.md`, `04-api/api-contract.md` |
| 10 | NFR, FinOps, SLO | `07-operations/quality-and-release.md` |
| 11 | KPI, AT-01..AT-08 | `07-operations/quality-and-release.md`, `08-research/experiments.md` |
| 12 | Risk matrix và fallback | `07-operations/quality-and-release.md` |
| 13 | Gates G0..G4 và demo | `07-operations/quality-and-release.md` |
| 14 | D-01..D-12 và ablation studies | `01-product/architecture-decision-map.md`, `adr/`, `08-research/experiments.md` |

## Phân tích theo tính năng

Mỗi tính năng có một file Markdown riêng trong `features/`. File tính năng là điểm vào để đọc mục tiêu, kỹ thuật, công nghệ, module code, trạng thái và giới hạn; không thay thế API contract, data model hoặc tài liệu kiến trúc chuyên sâu.

| Tính năng | Tài liệu |
| --- | --- |
| Meeting lifecycle và upload | `features/meeting-lifecycle-and-upload.md` |
| Ghi âm browser và xử lý transcript batch | `features/realtime-audio-and-transcription.md` |
| Quy trình xử lý âm thanh chi tiết | `features/audio-processing-flow.md` |
| Speaker diarization | `features/speaker-diarization.md` |
| Evidence-grounded summary | `features/evidence-grounded-summary.md` |
| NoteChat và RAG | `features/notechat-rag.md` |
| Human review và export | `features/human-review-and-export.md` |
| Tóm tắt theo từng loại cuộc họp Agile/Scrum (đề xuất) | `features/agile-meeting-summaries.md` |

## Cách đọc

1. Bắt đầu với `00-getting-started.md` nếu cần chạy code hoặc test.
2. Đọc `01-product/master-prd.md` để hiểu phạm vi và tiêu chí nghiệm thu.
3. Đọc `02-architecture/system-architecture.md` để hiểu boundary giữa web, API, worker và provider.
4. Đọc `03-domain/domain-model.md` cùng `packages/contracts/json/meeting-output.schema.json` trước khi thêm tính năng.
5. Đọc `07-operations/self-hosted-deployment.md` và `07-operations/quality-and-release.md` trước khi chuẩn bị hoặc đánh dấu gate của một bản cài doanh nghiệp.
6. Đọc `09-frontend/ui-design.md` trước khi thêm màn hình hoặc thay đổi tên gọi trên giao diện.
7. Với một tính năng cụ thể, bắt đầu từ file tương ứng trong `features/`, sau đó mở các tài liệu chuyên sâu được liên kết trong file đó.

## Quy ước trạng thái

| Trạng thái | Ý nghĩa trong docs |
| --- | --- |
| **Planned / Target** | Có trong PRD hoặc roadmap, chưa có hành vi code được xác nhận. |
| **Prototype / Partial** | Có một phần code, adapter, primitive hoặc demo; chưa đủ để cam kết production. |
| **Implemented locally** | Có code chạy được trong cấu hình local và có test/fixture liên quan; chưa đồng nghĩa production-ready. |
| **Verified** | Có integration/acceptance test hoặc benchmark record đủ để xác nhận phạm vi cụ thể. |
| **Production-ready** | Đã qua security, authorization, observability, reliability và release gate của môi trường mục tiêu. |
| **Not measured** | Chưa có dataset, run record hoặc benchmark; không được trình bày như kết quả đạt. |

Code có thể tồn tại trước khi một tính năng đạt `Verified`; adapter hoặc port không tự động có nghĩa là provider đã chạy trong production.

## Nguyên tắc về mục tiêu và cam kết

Các ngưỡng WER, DER, F1, latency và chi phí trong PRD là target cần đo, không phải tuyên bố đã đạt. Codebase phải lưu kết quả benchmark, dataset version, model version và hardware profile cho từng lần đo để tránh biến mục tiêu thành claim không kiểm chứng.

## Trạng thái baseline hiện tại

Baseline hiện tại có meeting lifecycle, evidence validation, PostgreSQL/S3 adapter, worker pipeline local, Faster-Whisper local mặc định, Groq/OpenAI-compatible ASR, energy diarization, heuristic/Gemini-compatible LLM, RAG indexing, export và UI meeting workspace ở mức local MVP. Các provider Soniox, Pyannote, Qwen translation, WaveSurfer/AudioWorklet, voice-sample HITL, tenant authorization đầy đủ và benchmark chất lượng vẫn là partial, planned hoặc not measured tùy mục.
