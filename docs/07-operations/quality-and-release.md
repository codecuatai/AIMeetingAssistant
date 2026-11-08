# Kế hoạch Chất lượng, Vận hành và Phát hành

Tài liệu này tách rõ chất lượng đã kiểm tra trong repository khỏi các target của Master PRD v3. Các ngưỡng latency, WER, DER, F1 và chi phí chỉ được đánh dấu **đạt** khi có benchmark record gồm dataset, model/provider version, hardware và raw result.

## 1. Quality baseline hiện tại

| Hạng mục                                                  | Trạng thái hiện tại                                                                                                                             | Bằng chứng                                                                                                                                 |
| --------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| API lifecycle/evidence validation                         | Verified locally cho API vertical slice; worker verifier còn nhận item có lẫn source hợp lệ và source không tồn tại                             | `services/api/tests/`, `services/worker/src/agents/verifier/grounding.py`                                                                  |
| JWT register/login/me                                     | Verified locally                                                                                                                                | `services/api/tests/test_auth_api.py`                                                                                                      |
| Upload magic bytes/size policy                            | Verified locally                                                                                                                                | `test_media_policy.py`, `test_backend_routes.py`                                                                                           |
| Worker media/checkpoint/ASR/filter/diarization/RAG/export | Implemented locally; component/fixture tests, chưa phải full production integration                                                             | `services/worker/tests/`                                                                                                                   |
| Auto fallback khi hết quota                               | E2E qua với cloud giả lập HTTP 429 và local model thật; không phải kiểm thử quota cloud thật                                                    | `scripts/e2e_auto_fallback.py`                                                                                                             |
| Gộp nhãn speaker tự động/thủ công                         | E2E qua trên mẫu đã chọn; evidence giữ nguyên, gộp tay giữ sau retry; chưa đo tỷ lệ gộp nhầm trên dataset                                       | `scripts/e2e_speaker_auto_merge.py`, `scripts/e2e_speaker_merge.py`                                                                        |
| Frontend production build                                 | Verified locally                                                                                                                                | `pnpm build:web` và Docker web build                                                                                                       |
| Recording và transcript trực tiếp                         | Implemented locally: MediaRecorder giữ file gốc, AudioWorklet PCM v2/Gemini Live khi khả dụng, WebM preview dự phòng và worker ASR sau khi dừng | `test_recording_stream.py`, `scripts/test_recording_stream.cjs`, [báo cáo pilot PCM](../report/pcm-streaming-implementation-2026-10-30.md) |
| EchoGate/TranscriptEcho                                   | Prototype / Partial: primitive + unit test; chưa nối suppression runtime đầy đủ                                                                 | `audio_preprocessing/`                                                                                                                     |
| Tenant authorization                                      | Planned / incomplete                                                                                                                            | meeting routes chưa có current-user dependency                                                                                             |
| WER/DER/F1/hallucination và latency đa điều kiện          | Chưa benchmark trên tập họp đa dạng; chỉ có phép đo latency pilot ngắn cho PCM streaming                                                        | [báo cáo pilot PCM](../report/pcm-streaming-implementation-2026-10-30.md), research protocol/target                                        |

Lệnh kiểm tra baseline:

```powershell
$env:PYTHONPATH = "services/api/src"
.\.venv\Scripts\python.exe -m pytest services/api/tests -q
$env:PYTHONPATH = "services/worker/src"
.\.venv\Scripts\python.exe -m pytest services/worker/tests -q
.\.venv\Scripts\ruff.exe check services/api/src services/api/tests services/worker/src services/worker/tests
node --test scripts/test_recording_stream.cjs
pnpm lint:web
pnpm typecheck
docker compose config --quiet
```

`pnpm typecheck` phải được xử lý lỗi trước khi gọi frontend release-ready. Test Python và lint không thay thế benchmark model hoặc security review.

Lệnh khởi động, tải trước ASR model và kiểm tra Ollama từ worker nằm trong [hướng dẫn bắt đầu](../00-getting-started.md#4-chạy-toàn-bộ-dự-án-với-asr-và-llm-local). `/api/health/ready` và `scripts/e2e_smoke.py` kiểm tra phạm vi service/contract tương ứng; chúng không xác nhận chất lượng ASR/LLM, quyền truy cập trên mọi route hoặc chế độ offline. Cấu hình Compose hiện là development baseline; không xem việc `docker compose ps` hiển thị `Up` là release gate cho doanh nghiệp. Xem [điều kiện tự host](self-hosted-deployment.md) và [ranh giới bảo mật](../06-security/security-privacy.md).

Đợt triển khai ngày **2026-10-29** đã ghi nhận API **56 passed**, worker **70 passed** (tổng **126**), Ruff, `pnpm typecheck`, `pnpm lint:web` và Docker web build qua. E2E quota fallback qua trong **82,53 giây** với endpoint giả lập 429 và Faster-Whisper/Nemotron/Ollama thật; E2E tự gộp nhãn qua trong **7,56 giây** với ASR cache và suy luận Nemotron mới. Không xem hai số thời gian này là benchmark cho video mới. Xem [báo cáo 29/10](../report/ai-auto-and-speaker-corrections-2026-10-29.md) để biết phạm vi, artifact và cách tái kiểm tra. Đây là kết quả đợt triển khai, không phải chạy lại test trong lần chỉ sửa tài liệu.

Mốc lịch sử ngày **2026-10-20** đã chạy lại: API **23 passed** và worker
**21 passed**. Live E2E smoke, `pnpm typecheck` và `pnpm lint:web` chưa được chạy
lại trong lần rà soát này; các kết quả pass trước đó không xác nhận trạng thái
hiện tại. E2E smoke cũng không đo chất lượng ASR/diarization/LLM trên dataset
nghiên cứu thật hoặc provider cloud thực tế. Package contracts hiện có script
`test` nhưng chưa có test file nên không được dùng làm bằng chứng coverage.

## 2. NFR và target chưa được chứng minh

| Mã     | Target từ PRD                                    | Cách đo bắt buộc                                                | Trạng thái                                                                                                  |
| ------ | ------------------------------------------------ | --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| NFR-01 | Realtime transcript < 1,5 s; translation < 2,5 s | browser capture → event/DOM, theo provider/model và tập dữ liệu | Đã đo pilot Gemini Live ngắn (lượt cuối 0,817 s đến DOM); chưa nghiệm thu SLA đa điều kiện hoặc translation |
| NFR-02 | 60 phút xử lý trong 6–8 phút                     | wall-clock, RTF, hardware profile                               | Chưa đo                                                                                                     |
| NFR-03 | waveform < 100 ms; seek < 50 ms                  | peaks loaded → paint; click → seek                              | Chưa đo; UI chưa dùng WaveSurfer                                                                            |
| NFR-04 | timestamp lookup error 0 ms                      | so sánh source evidence với hydrated output                     | Invariant đã test trên vertical slice; chưa phải quality benchmark                                          |
| NFR-05 | GPU 4–6 GB, OOM 0%                               | nhiều run với model profile cụ thể                              | Faster-Whisper local đã có; cần benchmark cùng Pyannote trước khi cam kết                                   |
| NFR-06 | reconnect/UTF-8/continue ổn định                 | fault injection trên WebSocket/SSE                              | Partial; chưa có SseDecoder/auto-continue như PRD                                                           |
| NFR-07 | JWT + tenant isolation + offline mode            | auth, cross-tenant, storage and provider policy tests           | JWT có; tenant isolation và offline model chưa hoàn tất                                                     |

## 3. FinOps

Không dùng các con số chi phí trong PRD như số đã đạt. Chi phí thực tế phụ thuộc Groq/Gemini/OpenAI-compatible provider, audio duration, chunk count, model revision và retry. Mỗi run production cần lưu:

```json
{
  "provider": "groq",
  "modelRevision": "whisper-large-v3-turbo",
  "llmProvider": "gemini",
  "llmModel": "configured-model",
  "audioSeconds": 0,
  "inputTokens": 0,
  "outputTokens": 0,
  "retryCount": 0,
  "hardware": "host-profile",
  "estimatedCostUsd": 0
}
```

Local deterministic/sidecar path không tự động đồng nghĩa với chi phí bằng 0; cần đo điện, compute, storage và vận hành nếu dùng cho báo cáo khoa học.

## 4. Acceptance tests

Các AT dưới đây là target backlog, không phải tuyên bố đã pass toàn bộ:

| Mã    | Nội dung                                | Hiện trạng                                                                                                                                   |
| ----- | --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| AT-01 | Mic + system audio và echo suppression  | Primitive echo có test; end-to-end suppression chưa có                                                                                       |
| AT-02 | IT code-switching và 5 text filters     | Filters có test; ASR quality chưa benchmark                                                                                                  |
| AT-03 | Speaker voice sample 3–5 giây và rename | Chưa có runtime/UI đầy đủ                                                                                                                    |
| AT-04 | Unassigned action item                  | Có trong contract, domain rule và test                                                                                                       |
| AT-05 | FINAL/TENTATIVE/UNRESOLVED              | Có trong contract và vertical slice                                                                                                          |
| AT-06 | Reject source/quote không hợp lệ        | API `validate_summary_with()` kiểm tra mọi source; worker `GroundingVerifier` chưa từ chối item có lẫn source hợp lệ và source không tồn tại |
| AT-07 | Relative deadline → ISO-8601            | Schema hỗ trợ; parser tự động từ transcript chưa hoàn thiện                                                                                  |
| AT-08 | Peaks/WaveSurfer/NoteChat citation      | NoteChat citation và seek cơ bản có; WaveSurfer/latency target chưa có                                                                       |

## 5. Risk matrix hiện tại

| Rủi ro                              | Mitigation hiện tại                                                                               | Việc còn thiếu                                         |
| ----------------------------------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Provider hết quota hoặc lỗi         | `auto` fallback local với 429/402; lỗi key/quyền, mạng, 5xx vẫn báo lỗi; cần chuẩn bị model local | retry policy production và kiểm thử outage rộng hơn    |
| Một giọng bị tách nhãn hoặc gộp sai | đối chiếu audio độc lập cho nhãn ngắn, giữ nguyên khi mơ hồ; chỉnh thủ công theo revision         | DER và tỷ lệ gộp nhầm trên tập họp gán nhãn            |
| Audio upload độc hại/quá lớn        | filename, size và magic bytes validation                                                          | sandbox FFmpeg, virus scan, quota/rate limit           |
| Echo khi trộn Mic/System            | browser echo cancellation + primitive EchoGate                                                    | giữ far-end reference riêng và nối suppression runtime |
| ASR hallucination/duplicate         | 5 text filters và chunk merge                                                                     | glossary version, recall/false suppression benchmark   |
| Sai source/quote/timestamp          | deterministic verifier hydrate timestamp                                                          | durable audit log và benchmark coverage                |
| Cross-tenant access                 | schema có organization/membership                                                                 | auth guard trên meeting/resource/WebSocket routes      |
| Worker retry duplicate              | pipeline revision/checkpoint/idempotent stage                                                     | outbox và external side-effect policy                  |

## 6. Release gates

![Lộ trình 5 cổng phát hành (Release Gates G0..G4), chiến lược Test và SLO](../asset/release-gates-and-slo.png)

| Gate | Điều kiện tối thiểu                                         | Trạng thái hiện tại                                                                                                |
| ---- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| G0   | PRD, JSON Schema, fixture và ownership docs                 | Baseline đã có; dataset nghiên cứu thật chưa có                                                                    |
| G1   | capture, media stages, ASR, filter, waveform và benchmark   | Partial: pipeline local có, provider/benchmark target chưa đủ                                                      |
| G2   | diarization thật, HITL voice sample, translation            | Chưa đạt đầy đủ; đã có Gemini/Pyannote/Nemotron và sửa nhãn, voice enrollment/rename và translation thật còn thiếu |
| G3   | extractor/verifier, evidence rejection, unassigned/deadline | Evidence/verifier có; deadline parser và benchmark còn thiếu                                                       |
| G4   | UI, review, NoteChat, export, security và acceptance suite  | Partial; chưa được tuyên bố release-ready                                                                          |

Gate chỉ được chuyển sang **Passed** khi có checklist, test run ID và artifact kết quả. Có code hoặc có port không đủ để đóng gate.

## 7. Demo hiện tại và demo mục tiêu

### Demo hiện tại

Có thể trình diễn local meeting workspace, upload/recording flow, transcript, summary 8 nhóm, unassigned alert, review, lexical NoteChat citation, audio player seek cơ bản và Markdown/JSON export. Các route chính đọc dữ liệu từ API; mock fixture chỉ là dữ liệu deterministic cho demo/test riêng.

### Demo mục tiêu theo PRD

Soniox streaming, Pyannote production, voice sample rename, WaveSurfer peaks, Qwen translation, LiveAssistant và benchmark ablation chỉ được đưa vào storyboard chính thức sau khi implementation và acceptance test tương ứng hoàn tất. Faster-Whisper local hiện đã có adapter, nhưng chất lượng và OOM vẫn cần benchmark.
