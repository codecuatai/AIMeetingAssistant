# Kế hoạch Research và Đánh giá Thực nghiệm

## 1. Nguyên tắc Đánh giá Khoa học

Repository hiện là research prototype/baseline kỹ thuật, chưa phải kết quả thực nghiệm đã chứng minh. Mọi công bố kết quả đều yêu cầu:
- Tập dữ liệu kiểm thử (Test Split) cố định, có gán nhãn Ground Truth.
- Phiên bản mô hình, adapter, prompt và từ điển thuật ngữ (IT Glossary) được ghim phiên bản cụ thể.
- Hồ sơ phần cứng (Hardware Profile), Run ID và kết quả đo thô (Raw Metrics).
- Không báo cáo các chỉ tiêu làm tròn nếu thiếu khoảng tin cậy (Confidence Interval) hoặc kích thước mẫu kiểm thử.

## 2. Giao thức Tập Dữ liệu (Dataset Protocol)

Kịch bản `Sprint 14 Review & Auth Hotfix` trong repository là smoke fixture deterministic, không phải dataset nghiên cứu. Dataset họp kỹ thuật tiếng Việt thực tế cần được thu thập riêng với consent và bao gồm:
- Hiện tượng trộn mã ngôn ngữ tiếng Việt - tiếng Anh IT (Code-switching).
- Lượt lời người nói, vùng nói chồng lấn (Overlapping Speech).
- Nhiễu vọng loa ngoài (Acoustic Crosstalk / Echo) và khoảng lặng kéo dài.
- Câu giao việc tỉnh lược chủ ngữ (Task vô chủ) và mốc thời gian tương đối.

Nhãn Ground Truth bao gồm:
1. Transcript chuẩn ở cấp độ từ và phân đoạn (Word / Segment Level).
2. Phân tách người nói (Speaker Turns) và gán nhãn thực tế.
3. Danh mục thuật ngữ kỹ thuật IT.
4. Quyết định kỹ thuật phân loại nghiêm ngặt: `FINAL`, `TENTATIVE`, `UNRESOLVED`.
5. Action Items, người nhận (Assignee), hạn chót ISO-8601, và cờ công việc chưa giao (`is_unassigned = true`).
6. Liên kết bằng chứng nguyên văn (`exact_quote`) và mã câu thoại `[s1..sN]`.

## 3. Hệ thống Thước đo Kỹ thuật & Nghiên cứu Khoa học (KPIs)

Bảng dưới đây là target theo **Phần 11.1 của Master PRD v3.0**, chưa có kết quả đo trong repository:

| Nhóm Chỉ số | Tên Thước đo (Metric) | Công thức / Phương pháp Đo lường | Mục tiêu Cam kết (Target) |
| --- | --- | --- | --- |
| **Chất lượng Nhận dạng & Âm thanh** | 1. Word Error Rate (WER)<br>2. Technical Term Recall<br>3. Diarization Error Rate (DER) | • $WER = (S + D + I) / N$ trên tập dữ liệu họp IT tiếng Việt có Code-switching.<br>• Tỷ lệ nhận dạng đúng các thuật ngữ chuyên ngành phần mềm trong Glossary.<br>• DER đo độ chính xác phân tách người nói và gán nhãn lượt lời. | • **WER <= 12.0%**<br>• **Term Recall >= 92.0%**<br>• **DER <= 15.0%** |
| **Chất lượng Trích xuất & Chống Ảo giác** | 4. Action Item F1-Score<br>5. Unassigned Task Recall<br>6. Hallucination Rate | • Trung bình điều hòa giữa Precision và Recall khi bóc tách công việc.<br>• Tỷ lệ phát hiện đúng các công việc bị bỏ ngỏ chủ ngữ [⚠️ CHƯA GIAO].<br>• Tỷ lệ mục tóm tắt không có căn cứ trong bài nói gốc sau hậu kiểm. | • **F1-Score >= 0.85**<br>• **Recall >= 90.0%**<br>• **Hallucination < 2.0%** (100% hợp lệ mã nguồn) |
| **Hiệu quả Nghiệp vụ & Trải nghiệm** | 7. Time-to-Minutes Reduction<br>8. System Usability Scale (SUS) | • Tỷ lệ tiết kiệm thời gian lập và kiểm chứng biên bản của PM/Tech Lead.<br>• Điểm khảo sát trải nghiệm người dùng theo thang đo chuẩn quốc tế SUS. | • **Giảm >= 70% thời gian**<br>• **Điểm SUS >= 80 / 100** |

## 4. Thiết kế 4 Thí nghiệm Đối chứng Khoa học (Ablation Studies)

![Thiết kế thực nghiệm NCKH: 4 nghiên cứu Ablation (A1–A4) và bộ chỉ số đánh giá](../asset/research-ablation-and-metrics.png)

Đây là thiết kế thí nghiệm đề xuất theo **Phần 14.2 của Master PRD v3.0**. Chưa được coi là đã thực hiện cho tới khi có dataset, predictions, raw metrics và statistical report:

| Thí nghiệm Đối chứng | Cấu hình Cơ sở (Baseline) | Cấu hình Đề xuất (Proposed v3.0) | Chỉ số Đo lường & Kết quả Kỳ vọng |
| --- | --- | --- | --- |
| **Thí nghiệm 1: Từ điển IT & 5 text filters** | ASR baseline không glossary/filter. | Cấu hình provider hiện tại + glossary/filter version cố định; Faster-Whisper chỉ là proposed provider khi đã tích hợp. | Đo WER, term recall, hallucination signature và duplicate boundary rate. Không ghi số kỳ vọng như kết quả đã đạt. |
| **Thí nghiệm 2: EchoGate + TranscriptEcho** | Mic + System Audio không suppression. | Primitive EchoGate/TranscriptEcho hiện có; trước khi đo phải nối vào runtime pipeline. | Đo duplicate utterance rate, speech recall và false suppression. Chưa có baseline/proposed result trong repository. |
| **Thí nghiệm 3: Grounded extraction so với single prompt** | Single-prompt không deterministic verification. | Worker `GroundingVerifier` hoặc API `validate_summary_with()` + source IDs. | Đo invalid source rate, invalid quote rate, source coverage và timestamp hydration error. Không tuyên bố hallucination < 2% nếu chưa có dataset. |
| **Thí nghiệm 4: Task vô chủ và decision status** | Extractor ép assignee hoặc gom mọi ý kiến vào một nhóm. | Contract/domain policy cho `isUnassigned`, `FINAL`, `TENTATIVE`, `UNRESOLVED`. | Đo unassigned recall, false assignment rate, FINAL precision và UNRESOLVED recall. |

## 5. Bản ghi Tái lập Kết quả Thực nghiệm (Reproducibility Record)

Mỗi lần chạy thực nghiệm phải lưu vết cấu hình độc lập. Ví dụ dưới đây là template, không phải run đã thực hiện:

```json
{
  "runId": "exp_2026_10_06_001",
  "datasetVersion": "meeting-it-vi-0.1",
  "split": "test",
  "provider": "groq-or-sidecar",
  "modelRevision": "pin-after-run",
  "promptRevision": "extractor-v1",
  "glossaryRevision": "it-glossary-v1",
  "hardware": "RTX-3060-6GB",
  "pipelineRevision": 1
}
```

Repository hiện chưa chứa dataset research, raw predictions, confidence interval hoặc benchmark report. Fixture `services/api/tests/fixtures/sprint14_process.json` chỉ dùng để kiểm tra contract/domain.

## 6. Danh mục Tài liệu Tham khảo Khoa học Chính (Key Scientific References)

Theo **Phần 14.3 của Master PRD v3.0**:

- **[1]** Radford, A., Kim, J. W., Xu, T., Brockman, G., McLeavey, C., & Sutskever, I. (2023): *Robust Speech Recognition via Large-Scale Weak Supervision (Whisper)*, Proceedings of the 40th International Conference on Machine Learning (ICML).
- **[2]** Bredin, H. (2023): *pyannote.audio 2.1 speaker diarization pipeline: principle, benchmark, and recipe*, Proceedings of INTERSPEECH 2023.
- **[3]** Madaan, A., Tandon, N., Gupta, P., et al. (2023): *Self-Refine: Iterative Refinement with Self-Feedback and Verification in Large Language Models*, Advances in Neural Information Processing Systems (NeurIPS).
- **[4]** Gao, Y., Xiong, Y., Gao, X., et al. (2024): *Retrieval-Augmented Generation for Large Language Models: A Survey on Grounded Generation and Hallucination Mitigation*, arXiv preprint arXiv:2312.10997.
