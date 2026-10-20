# Evidence-grounded summary

| Trạng thái | Partial |
| --- | --- |
| Dành cho | Product, Reviewer, Backend, AI |
| Bằng chứng | Evidence validation tests, contract schema và worker verifier |

## Tóm tắt cho người dùng

Đường API vertical slice kiểm tra nguồn và thời điểm cho decision/action candidate do extraction tạo. Đường worker có verifier riêng nhưng còn một lỗ hổng với item chứa lẫn source hợp lệ và source không tồn tại. Action do người dùng thêm thủ công hiện không bắt buộc có source. AI được xem là công cụ đề xuất, không phải người phê duyệt cuối cùng.

## 1. Mục tiêu

Sinh summary, decision và action item có thể truy ngược về utterance gốc; loại các claim thiếu source hoặc quote không đủ mạnh trước khi publish.

## 2. Kỹ thuật và công nghệ hiện tại

- Source alias cục bộ theo meeting: `s1`, `s2`, ...
- Pydantic schema kiểm tra hình dạng output.
- API `validate_summary_with()` kiểm tra mọi source ID, quote similarity và hydrate timestamp từ utterance trong request.
- Worker có `GroundingVerifier` cho pipeline processing.
- Extractor provider được đặt sau port; heuristic/Gemini-compatible path có thể chạy local, nhưng chưa có benchmark model production.

## 3. Luồng hiện tại

1. Transcript đã normalize được gán source alias.
2. Extractor tạo candidate summary/decision/action.
3. API validator từ chối mọi source ID không tồn tại và quote yếu. Worker verifier hiện từ chối item chỉ có source không tồn tại, nhưng vẫn chấp nhận item có cả source hợp lệ lẫn source không tồn tại nếu quote khớp source hợp lệ.
4. Timestamp được lấy lại từ utterance trong request API hoặc segment đã align trong worker, không tin timestamp do model tạo.
5. Candidate được verifier chấp nhận đi vào output; item bị từ chối nằm trong `rejectedItems`. Route tạo action thủ công đi ngoài luồng này và lưu `sourceIds: []`.

## 4. Trạng thái

**Mức hiện tại: Partial.** Evidence validation, timestamp hydration và contract schema đã có. Cần đồng bộ worker verifier với API validator và xác định contract evidence cho action thủ công. Audit durable, model pinning, quality dataset và benchmark hallucination/coverage vẫn cần hoàn thiện.

## 5. Liên kết implementation

- API validator: `services/api/src/modules/intelligence/evidence.py`
- API service: `services/api/src/services/evidence_validation.py`
- Worker intelligence: `services/worker/src/pipelines/intelligence/`
- Contract: `packages/contracts/json/meeting-output.schema.json`
- API contract: [`../04-api/api-contract.md`](../04-api/api-contract.md)

## 6. Nguyên tắc đánh giá

Báo cáo riêng source coverage, invalid source rate, invalid quote rate và timestamp hydration error. Không gộp các chỉ số này thành một claim “không hallucination” nếu chưa có tập đánh giá độc lập.
