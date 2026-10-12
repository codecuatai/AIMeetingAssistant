# Speaker diarization

| Trạng thái | Partial / Prototype |
| --- | --- |
| Dành cho | Product, AI/audio, Backend |
| Bằng chứng | Energy provider + alignment code/test; chưa có DER benchmark |

## Tóm tắt cho người dùng

Tính năng này cố gắng cho biết câu nói thuộc về người nào. Bản hiện tại mới tạo nhãn tạm theo vùng có tiếng nói; chưa đủ chính xác để tự động khẳng định danh tính từng người trong cuộc họp.

## 1. Mục tiêu

Tách các voice span, gán speaker ổn định cho utterance và hỗ trợ con người đổi tên speaker khi có đủ bằng chứng.

## 2. Kỹ thuật và công nghệ hiện tại

- Diarization provider hiện tại là energy-based fallback.
- Majority-overlap alignment ghép utterance với speaker turn dựa trên vùng thời gian giao nhau lớn nhất.
- Worker offline hiện gán `SPEAKER_00` cho mỗi voice span do energy provider tạo ra; realtime ASR dùng `SPEAKER_01` như nhãn tạm. Đây chưa phải phân tách nhiều người nói thật sự.
- Port provider được tách khỏi pipeline để có thể thay bằng model khác.

## 3. Trạng thái

**Partial / prototype:** energy voice-span detection và majority-overlap alignment đã có. Pyannote/server diarization, sequential VRAM management, voice sample 3–5 giây và speaker rename xuyên suốt meeting chưa được nối hoàn chỉnh.

## 4. Liên kết implementation

- Provider: `services/worker/src/worker/providers/diarization/`
- Pipeline/alignment: `services/worker/src/worker/pipelines/speaker_diarization/`
- Domain speaker: `services/api/src/app/modules/speakers/`
- Domain model: [`../03-domain/domain-model.md`](../03-domain/domain-model.md)

## 5. Đánh giá cần bổ sung

Đo DER theo dataset có overlap, tỷ lệ utterance được gán speaker, độ ổn định ID sau khi merge turn và thời gian xử lý theo thời lượng audio. Không ghi các ngưỡng PRD như kết quả đạt được nếu chưa có benchmark.
