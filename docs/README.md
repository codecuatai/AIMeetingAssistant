# Tài liệu dự án

Bộ tài liệu này chuyển Master PRD v3.0 thành hệ thống tài liệu kỹ thuật có thể duy trì trong codebase. Tài liệu gốc vẫn được giữ ở thư mục gốc để đối chiếu; các file Markdown bên dưới là nơi nhóm phát triển cập nhật quyết định, hợp đồng và cách vận hành.

![Bản đồ hệ thống tài liệu và lộ trình đọc theo vai trò](asset/docs-navigation-map.png)

## Chọn đường đọc

| Bạn là | Đọc trước |
| --- | --- |
| Người mới vào dự án | `00-getting-started.md` |
| Kỹ sư frontend | `04-api/api-contract.md`, `02-architecture/system-architecture.md` |
| Kỹ sư backend | `03-domain/domain-model.md`, `04-api/api-contract.md`, `05-data/data-model.md` |
| Kỹ sư AI/audio | `02-architecture/pipeline-boundaries.md`, `08-research/experiments.md` |
| Người vận hành/deploy | `06-security/security-privacy.md`, `07-operations/quality-and-release.md` |
| Người review kiến trúc | `02-architecture/technology-stack.md`, `adr/` |
| Kỹ sư frontend / thiết kế sản phẩm | `09-frontend/ui-design.md`, `04-api/api-contract.md` |

## Quy tắc sở hữu tài liệu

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
| Metric, benchmark, ablation study | `08-research/experiments.md` | Research owner |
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
| 14 | D-01..D-12 và ablation studies | `adr/`, `08-research/experiments.md` |

## Cách đọc

1. Bắt đầu với `00-getting-started.md` nếu cần chạy code hoặc test.
2. Đọc `01-product/master-prd.md` để hiểu phạm vi và tiêu chí nghiệm thu.
3. Đọc `02-architecture/system-architecture.md` để hiểu boundary giữa web, API, worker và provider.
4. Đọc `03-domain/domain-model.md` cùng `packages/contracts/json/meeting-output.schema.json` trước khi thêm tính năng.
5. Đọc `07-operations/quality-and-release.md` trước khi đánh dấu một gate là hoàn tất.
6. Đọc `09-frontend/ui-design.md` trước khi thêm màn hình hoặc thay đổi tên gọi trên giao diện.

## Nguyên tắc về mục tiêu và cam kết

Các ngưỡng WER, DER, F1, latency và chi phí trong PRD là target cần đo, không phải tuyên bố đã đạt. Codebase phải lưu kết quả benchmark, dataset version, model version và hardware profile cho từng lần đo để tránh biến mục tiêu thành claim không kiểm chứng.
