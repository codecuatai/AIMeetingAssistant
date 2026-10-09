# Kế hoạch research và đánh giá

## 1. Nguyên tắc đánh giá

Hệ thống vừa là artifact kỹ thuật phần mềm vừa là research prototype. Mọi claim cần dataset split cố định, model/provider version, prompt/glossary revision, hardware profile, run ID và raw metric. Không báo cáo target đã làm tròn nếu thiếu confidence interval hoặc số lượng mẫu.

## 2. Protocol cho dataset

Xây dựng corpus họp kỹ thuật tiếng Việt đã có consent, gồm code-switching, speaker, overlap, echo, silence và relative deadline. Gán nhãn:

- transcript truth ở word-level hoặc segment-level;
- speaker turn và vùng overlap;
- thuật ngữ kỹ thuật;
- decision với status FINAL/TENTATIVE/UNRESOLVED;
- action item, assignee, deadline và task chưa được giao;
- source evidence cho mọi ground-truth output.

Dùng train/dev/test split không trùng speaker khi có thể. Giữ scenario Sprint 14 làm smoke fixture deterministic, không dùng nó làm dataset research duy nhất.

## 3. Metric

| Metric | Định nghĩa | Target từ PRD |
| --- | --- | --- |
| WER | `(substitutions + deletions + insertions) / reference words` | ≤ 12% |
| Technical term recall | glossary term nhận diện đúng / term trong reference | ≥ 92% |
| DER | diarization error rate với overlap policy được ghi rõ | ≤ 15% |
| Action Item F1 | trung bình điều hòa của precision và recall | ≥ 0.85 |
| Unassigned recall | task chưa giao được phát hiện đúng / task chưa giao trong reference | ≥ 90% |
| Hallucination rate | claim được publish nhưng không có evidence hợp lệ / tổng claim được publish | < 2% |
| Timestamp error | chênh lệch tuyệt đối giữa timestamp source và timestamp đã hydrate | lookup error 0 ms |
| Time-to-minutes | mức giảm so với baseline làm thủ công | ≥ 70% |
| SUS | System Usability Scale | ≥ 80 |

## 4. Ablation study

![Thiết kế thực nghiệm NCKH: 4 nghiên cứu Ablation (A1–A4) và bộ chỉ số đánh giá](../asset/research-ablation-and-metrics.png)

### A1 — glossary và năm filter

So sánh Whisper-large-v3 vanilla với Faster-Whisper Turbo có IT glossary và năm filter. Đo WER, technical term recall, hallucination signature và duplicate boundary rate. Kỳ vọng: WER thấp hơn và không sinh boilerplate từ silence.

### A2 — echo shield hai lớp

So sánh Mic + System Audio thô với EchoGate kết hợp TranscriptEcho. Dùng bản ghi loa được kiểm soát với độ trễ đã biết. Đo duplicate utterance rate, recall của speech thật và false suppression. Hệ thống phải báo cáo trade-off thay vì tuyên bố loại bỏ hoàn toàn mà không đo.

### A3 — extractor/verifier so với single prompt

So sánh summarization bằng single prompt với Extractor + Verifier + mapping `[sN]` + validation deterministic. Đo hallucination rate, invalid quote rate, source coverage và timestamp error. Timestamp error kỳ vọng sau hydration là zero so với source metadata đã lưu.

### A4 — phân loại task chưa giao và decision

So sánh extractor baseline luôn điền assignee với classifier thận trọng được đề xuất. Đo unassigned recall, false assignment rate, FINAL precision và UNRESOLVED recall.

## 5. Record tái lập kết quả

Mỗi experiment run nên lưu:

```json
{
  "runId": "exp_2026_10_06_001",
  "datasetVersion": "meeting-it-vi-0.1",
  "split": "test",
  "provider": "faster-whisper",
  "modelRevision": "large-v3-turbo-int8",
  "promptRevision": "extractor-v1",
  "glossaryRevision": "it-glossary-v1",
  "hardware": "RTX-3060-6GB",
  "pipelineRevision": 1
}
```

Lưu raw prediction và validation report bên ngoài production database, kèm link từ research run metadata. Redact dữ liệu cá nhân trước khi công bố paper hoặc demo.
