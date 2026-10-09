# Các quyết định baseline kiến trúc D-01 đến D-12

![Bản đồ kiến trúc quyết định: 3 trụ cột ADR và 12 ràng buộc D-01 đến D-12](../asset/adr-decision-map.png)

| ID | Quyết định | Hệ quả triển khai |
| --- | --- | --- |
| D-01 | Next.js 15 TypeScript + Python FastAPI là các ngôn ngữ product duy nhất | contract dùng chung; không có ngôn ngữ ứng dụng thứ ba trong runtime |
| D-02 | Hỗ trợ dual capture trên browser và upload offline | một audio pipeline đã normalize sau ingestion |
| D-03 | Dùng EchoGate kết hợp TranscriptEcho | suppression ở signal và text là hai stage có thể quan sát riêng |
| D-04 | Dùng streaming ASR cùng batch/local ASR và năm filter | provider adapter và filter reason code |
| D-05 | Load Pyannote và Whisper tuần tự | worker resource profile và GPU checkpoint |
| D-06 | Dùng sample 3–5 giây cho HITL naming | sample giới hạn theo meeting, không có biometric store toàn cục |
| D-07 | Map utterance UUID sang `[s1..sN]` trước LLM | source alias table theo meeting và prompt serializer |
| D-08 | Validate evidence deterministic | backend sở hữu timestamp và điều kiện publish |
| D-09 | Tách FINAL, TENTATIVE và UNRESOLVED | enum tường minh và UI tách biệt |
| D-10 | Không bao giờ suy ra assignee | assignee nullable kết hợp unassigned alert state |
| D-11 | Resolve relative deadline từ anchor datetime | date normalization có timezone và audit reason |
| D-12 | Precompute peaks.json | waveform UI không tải full media chỉ để vẽ peak |

Các quyết định này là ràng buộc baseline. Mọi thay đổi cần một ADR mới giải thích migration, ảnh hưởng compatibility, ảnh hưởng benchmark và rollback.
