# Evidence-grounded summary

| Trạng thái | Partial |
| --- | --- |
| Dành cho | Product, Reviewer, Backend, AI |
| Bằng chứng | Evidence validation tests, contract schema và worker verifier |

## Tóm tắt cho người dùng

Hệ thống chỉ đưa một quyết định hoặc việc cần làm vào kết quả đã xác nhận khi có thể chỉ ra câu nói gốc và thời điểm tương ứng. AI được xem là công cụ đề xuất, không phải người phê duyệt cuối cùng.

## 1. Mục tiêu

Sinh summary, decision và action item có thể truy ngược về utterance gốc; loại các claim thiếu source hoặc quote không đủ mạnh trước khi publish.

## 2. Kỹ thuật và công nghệ hiện tại

- Source alias cục bộ theo meeting: `s1`, `s2`, ...
- Pydantic schema kiểm tra hình dạng output.
- Deterministic validation kiểm tra source ID, quote similarity và hydrate timestamp từ transcript evidence.
- Worker có `GroundingVerifier` cho pipeline processing.
- Extractor provider được đặt sau port; heuristic/Gemini-compatible path có thể chạy local, nhưng chưa có benchmark model production.

## 3. Luồng hiện tại

1. Transcript đã normalize được gán source alias.
2. Extractor tạo candidate summary/decision/action.
3. Validator kiểm tra source và exact quote.
4. Timestamp được lấy lại từ utterance đã persist, không tin timestamp do model tạo.
5. Candidate hợp lệ được đưa vào verified output; candidate lỗi nằm trong `rejectedItems`/verification log.

## 4. Trạng thái

**Mức hiện tại: Partial.** Evidence validation, timestamp hydration và contract schema đã có. Audit durable, model pinning, quality dataset và benchmark hallucination/coverage vẫn cần hoàn thiện.

## 5. Liên kết implementation

- API validator: `services/api/src/app/modules/intelligence/evidence.py`
- API service: `services/api/src/app/services/evidence_validation.py`
- Worker intelligence: `services/worker/src/worker/pipelines/intelligence/`
- Contract: `packages/contracts/json/meeting-output.schema.json`
- API contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)

## 6. Nguyên tắc đánh giá

Báo cáo riêng source coverage, invalid source rate, invalid quote rate và timestamp hydration error. Không gộp các chỉ số này thành một claim “không hallucination” nếu chưa có tập đánh giá độc lập.
