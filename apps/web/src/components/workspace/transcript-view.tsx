/** Hiển thị, lọc, sao chép và phát lại từng đoạn transcript. */
"use client";

import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Search, Play, Check, Copy, Loader2 } from "lucide-react";
import type { TranscriptUtterance } from "../../features/meetings/model";
import type { ApiPipelineStage } from "../../lib/api-client";

/** Định nghĩa dữ liệu transcript view props truyền giữa các thành phần. */
interface TranscriptViewProps {
  transcript: TranscriptUtterance[];
  activeSource: string;
  onSeekTo: (sourceId: string) => void;
  progress: "complete" | "processing" | "failed" | "pending" | "blocked";
  pipelineStages?: ApiPipelineStage[];
  onRetryDiarization?: (minSpeakers?: number, maxSpeakers?: number) => Promise<void>;
  diarizationCapabilities?: { canRetry: boolean; supportsSpeakerBounds: boolean };
  retryingSpeakers?: boolean;
  speakerRetryError?: string | null;
  onMergeSpeakers?: (source: string, target: string) => Promise<void>;
  autoMergeSpeakers?: boolean;
  liveRecording?: boolean;
  asrProcessing?: boolean;
}

interface SpeakerTurnView {
  speakerLabel: string;
  startTime: number;
  endTime: number;
  segments: TranscriptUtterance[];
}

/** ASR chia câu nhỏ; giao diện gom các câu liền mạch của cùng người nói. */
function groupSpeakerTurns(transcript: TranscriptUtterance[]): SpeakerTurnView[] {
  const turns: SpeakerTurnView[] = [];
  const maxPauseSeconds = 3;
  for (const segment of transcript) {
    const current = turns.at(-1);
    const canAppend = current && current.speakerLabel === segment.speakerLabel &&
      current.speakerLabel !== "SPEAKER_UNKNOWN" &&
      segment.startTime - current.endTime <= maxPauseSeconds &&
      !(segment.isLive && !segment.isFinal);
    if (canAppend) {
      current.segments.push(segment);
      current.endTime = Math.max(current.endTime, segment.endTime);
    } else {
      turns.push({
        speakerLabel: segment.speakerLabel,
        startTime: segment.startTime,
        endTime: segment.endTime,
        segments: [segment],
      });
    }
  }
  return turns;
}

/** Định dạng số giây thành mốc thời gian dễ đọc. */
function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Hiển thị các phát ngôn, lọc theo speaker và tìm kiếm văn bản. */
function TranscriptViewComponent({ transcript, activeSource, onSeekTo, progress, pipelineStages, diarizationCapabilities, onRetryDiarization, retryingSpeakers, speakerRetryError, onMergeSpeakers, autoMergeSpeakers, liveRecording, asrProcessing }: TranscriptViewProps) {
  const listRef = useRef<HTMLDivElement>(null);
  const followTail = useRef(true);
  useEffect(() => {
    const list = listRef.current;
    if (liveRecording && followTail.current && list) list.scrollTop = list.scrollHeight;
  }, [transcript, liveRecording]);
  const [search, setSearch] = useState("");
  const [activeSpeaker, setActiveSpeaker] = useState("Tất cả");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [minSpeakers, setMinSpeakers] = useState(1);
  const [maxSpeakers, setMaxSpeakers] = useState(6);
  const [mergeSource, setMergeSource] = useState("");
  const [mergeTarget, setMergeTarget] = useState("");
  const [merging, setMerging] = useState(false);
  const [mergeMessage, setMergeMessage] = useState<string | null>(null);
  const [mergeError, setMergeError] = useState<string | null>(null);
  const supportsSpeakerBounds = diarizationCapabilities?.supportsSpeakerBounds ?? false;
  const speakers = useMemo(() => {
    return ["Tất cả", ...Array.from(new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0])))];
  }, [transcript]);

  const turns = useMemo(() => groupSpeakerTurns(transcript), [transcript]);
  const livePreviewVisible = transcript.some((segment) => segment.isLive);
  const mergeOptions = speakers.filter((speaker) => speaker !== "Tất cả" && speaker !== "SPEAKER_UNKNOWN");
  const selectedSource = mergeOptions.includes(mergeSource) ? mergeSource : "";
  const selectedTarget = mergeOptions.includes(mergeTarget) ? mergeTarget : "";

  const filteredTurns = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return turns.filter((turn) => {
      const speakerMatches = activeSpeaker === "Tất cả" || turn.speakerLabel.startsWith(activeSpeaker);
      const searchMatches = !normalized || `${turn.speakerLabel} ${turn.segments.map((row) => row.text).join(" ")}`.toLowerCase().includes(normalized);
      return speakerMatches && searchMatches;
    });
  }, [activeSpeaker, turns, search]);
  const transcriptPending = transcript.length === 0 && (progress === "pending" || progress === "processing");
  const transcriptFailed = progress === "failed";
  /** Đổi trạng thái pipeline thành nhãn hiển thị. */
  const stepStatus = (name: string) => {
    const retry = name === "SPEAKER_DIARIZATION" ? pipelineStages?.find((stage) => stage.stage === "SPEAKER_DIARIZATION_RETRY")?.status : undefined;
    const status = retry === "RUNNING" || retry === "FAILED" ? retry : pipelineStages?.find((stage) => stage.stage === name)?.status;
    if (status === "FAILED") return "Gặp lỗi";
    if (status === "COMPLETED" || (!status && progress === "complete")) return "Đã xong";
    if (status === "RUNNING") return "Đang xử lý";
    return "Chờ xử lý";
  };

  /** Sao chép nội dung phát ngôn mà không kích hoạt tua audio. */
  const handleCopy = (e: React.MouseEvent, id: string, text: string) => {
    e.stopPropagation();
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  async function mergeSelectedSpeakers() {
    if (!onMergeSpeakers || merging || !selectedSource || !selectedTarget || selectedSource === selectedTarget) return;
    setMerging(true);
    setMergeError(null);
    setMergeMessage(null);
    try {
      await onMergeSpeakers(selectedSource, selectedTarget);
      setActiveSpeaker("Tất cả");
      setMergeMessage(`Đã gộp ${selectedSource} vào ${selectedTarget}. Nội dung và mốc thời gian được giữ nguyên.`);
      setMergeSource("");
      setMergeTarget("");
    } catch (reason) {
      setMergeError(reason instanceof Error ? reason.message : "Chưa gộp được người nói. Hãy thử lại.");
    } finally {
      setMerging(false);
    }
  }

  return (
    <section className="transcript-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Nội dung chính</span>
          <h2>Bản ghi cuộc họp</h2>
          <p>{transcriptFailed ? "Bước ASR hoặc xác định người nói gặp lỗi. Các đoạn đã nhận dạng vẫn được giữ lại bên dưới." : liveRecording ? asrProcessing ? "ASR đang xử lý đoạn mới; các câu đã nhận dạng được hiển thị ngay bên dưới. Nhãn người nói sẽ được chốt sau khi dừng ghi." : "Đang thu âm; chữ được cập nhật dần khi bạn nói. Phần đang nhận dạng có thể được chỉnh lại trước khi chốt." : livePreviewVisible ? "Bản ghi realtime đã được giữ lại; hệ thống chỉ đang chốt nhãn người nói và các bước hậu xử lý." : transcriptPending ? "Bản ghi và nhãn người nói sẽ xuất hiện khi các bước xử lý hoàn tất." : "Các câu liền mạch của cùng người được gom thành một lượt nói. Nhấn vào câu để nghe lại."}</p>
        </div>
        <span className="ready-label">
          <i /> {transcriptFailed ? "Gặp lỗi khi tạo bản ghi" : liveRecording ? asrProcessing ? "Đang nhận dạng..." : "Đang ghi âm" : livePreviewVisible ? "Đang chốt người nói..." : transcriptPending ? "Đang tạo bản ghi..." : `${transcript.length} đoạn · ${turns.length} lượt nói`}
        </span>
      </div>

      <div className="transcript-stage-list" aria-label="Các bước tạo bản ghi">
        <div data-status={livePreviewVisible && !liveRecording ? "COMPLETED" : asrProcessing ? "RUNNING" : stepStatus("SPEECH_TO_TEXT")}><strong>ASR · Nhận dạng lời nói</strong><span>Chuyển âm thanh thành văn bản.</span><em>{(!livePreviewVisible && (asrProcessing || stepStatus("SPEECH_TO_TEXT") === "Đang xử lý")) && <Loader2 size={13} className="animate-spin" />} {livePreviewVisible && !liveRecording ? "Đã nhận dạng realtime" : asrProcessing ? "Đang xử lý" : stepStatus("SPEECH_TO_TEXT")}</em></div>
        <div data-status={stepStatus("SPEAKER_DIARIZATION")}><strong>Xác định người nói</strong><span>Gắn nhãn người nói cho từng đoạn thoại.</span><em>{stepStatus("SPEAKER_DIARIZATION") === "Đang xử lý" && <Loader2 size={13} className="animate-spin" />} {stepStatus("SPEAKER_DIARIZATION")}</em></div>
      </div>

      {!liveRecording && !livePreviewVisible && diarizationCapabilities?.canRetry && onRetryDiarization && transcript.length > 0 && (
        <div className="diarization-retry" role="group" aria-label="Nhận diện lại người nói">
          <div><strong>Nhận diện lại người nói</strong><span>{supportsSpeakerBounds ? "Chọn khoảng số người dự kiến. Dùng audio và kết quả ASR đã lưu để phân tách lại người nói." : "Tự ước lượng số người từ audio đã lưu; không chạy lại ASR."}</span></div>
          {supportsSpeakerBounds && <label>Từ <input type="number" min={1} max={12} value={minSpeakers} onChange={(event) => setMinSpeakers(Number(event.target.value))} aria-label="Số người tối thiểu" /></label>}
          {supportsSpeakerBounds && <label>Đến <input type="number" min={1} max={12} value={maxSpeakers} onChange={(event) => setMaxSpeakers(Number(event.target.value))} aria-label="Số người tối đa" /></label>}
          <button className="button button-ghost" type="button" disabled={Boolean(retryingSpeakers) || (supportsSpeakerBounds && (minSpeakers < 1 || maxSpeakers > 12 || minSpeakers > maxSpeakers))} onClick={() => void (supportsSpeakerBounds ? onRetryDiarization(minSpeakers, maxSpeakers) : onRetryDiarization())}>{retryingSpeakers ? "Đang xử lý..." : "Chạy lại"}</button>
          {speakerRetryError && <span role="alert">{speakerRetryError}</span>}
        </div>
      )}

      {!liveRecording && autoMergeSpeakers && <div className="speaker-auto-status" role="status"><strong>Tự động đối chiếu giọng nói đang bật</strong><p>Các nhãn giọng bị tách lẻ được kiểm tra bằng model local và tự gộp khi đủ bằng chứng. Trường hợp chưa chắc chắn được giữ nguyên.</p></div>}
      {onMergeSpeakers && mergeOptions.length > 1 && progress === "complete" && !retryingSpeakers && (
        <details className="speaker-merge">
          <summary>Chỉnh nhãn thủ công khi cần</summary>
          <div role="group" aria-label="Gộp người nói">
          <div><strong>Cùng một giọng nhưng bị chia thành nhiều nhãn?</strong><p>Nghe đối chiếu rồi chọn hai nhãn cần gộp. Tất cả câu của nhãn nguồn sẽ chuyển sang nhãn đích.</p></div>
          <div className="speaker-merge-controls">
            <label>Gộp nhãn<select value={selectedSource} disabled={merging} onChange={(event) => { setMergeSource(event.target.value); setMergeError(null); setMergeMessage(null); }}><option value="">Chọn nhãn nguồn</option>{mergeOptions.map((speaker) => <option key={speaker} value={speaker}>{speaker}</option>)}</select></label>
            <span aria-hidden="true">→</span>
            <label>Vào nhãn<select value={selectedTarget} disabled={merging} onChange={(event) => { setMergeTarget(event.target.value); setMergeError(null); setMergeMessage(null); }}><option value="">Chọn nhãn đích</option>{mergeOptions.filter((speaker) => speaker !== selectedSource).map((speaker) => <option key={speaker} value={speaker}>{speaker}</option>)}</select></label>
            <button className="button button-ghost" type="button" disabled={merging || !selectedSource || !selectedTarget || selectedSource === selectedTarget} onClick={() => void mergeSelectedSpeakers()}>{merging ? "Đang gộp..." : "Gộp người nói"}</button>
          </div>
          {mergeError && <p role="alert">{mergeError}</p>}
          </div>
        </details>
      )}
      {mergeMessage && <p role="status" className="speaker-merge-success">{mergeMessage}</p>}

      <div className="transcript-tools">
        <label className="search-field">
          <Search size={16} color="var(--muted)" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Tìm kiếm trong bản ghi..."
            aria-label="Tìm trong bản ghi"
          />
        </label>

        <div className="speaker-filter" aria-label="Lọc theo người nói">
          {speakers.map((speaker) => (
            <button
              type="button"
              className={`filter-chip ${activeSpeaker === speaker ? "active" : ""}`}
              key={speaker}
              onClick={() => setActiveSpeaker(speaker)}
            >
              {speaker === "SPEAKER_UNKNOWN" && (liveRecording || livePreviewVisible) ? "Đang xác định người nói" : speaker}
            </button>
          ))}
        </div>
      </div>

      <div className="transcript-list" ref={listRef} onScroll={() => {
        const list = listRef.current;
        if (list) followTail.current = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
      }} aria-label="Danh sách bản ghi" role="feed">
        {filteredTurns.map((turn) => {
          const firstSource = turn.segments[0].sourceId;
          const isSelected = turn.segments.some((segment) => segment.sourceId === activeSource);
          const turnText = turn.segments.map((segment) => segment.text.trim()).join(" ");
          return (
            <div
              key={firstSource}
              className={`transcript-row ${isSelected ? "selected" : ""}`}
              onClick={() => onSeekTo(firstSource)}
              style={{ cursor: "pointer" }}
            >
              <span className="transcript-time">{formatTime(turn.startTime)}</span>
              <span className="transcript-content">
                <span className="transcript-meta">
                  <strong>{turn.speakerLabel === "SPEAKER_UNKNOWN" && turn.segments.some((segment) => segment.isLive) ? "Đang xác định người nói" : turn.speakerLabel}:</strong>
                  <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <button
                      type="button"
                      onClick={(e) => handleCopy(e, firstSource, turnText)}
                      title="Sao chép lượt nói"
                      style={{
                        padding: "2px 6px",
                        borderRadius: "4px",
                        fontSize: "10px",
                        color: "var(--muted)",
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "4px",
                      }}
                    >
                      {copiedId === firstSource ? <Check size={11} color="var(--success)" /> : <Copy size={11} />}
                      {copiedId === firstSource ? "Đã chép" : "Chép"}
                    </button>
                    <span className="listen-label">
                      <Play size={10} /> Nghe đoạn này
                    </span>
                    {turn.segments.some((segment) => segment.isLive) && <span className={`transcript-live-badge ${turn.segments.every((segment) => segment.isFinal) ? "final" : ""}`}>{turn.segments.every((segment) => segment.isFinal) ? "Đã chốt" : "Realtime"}</span>}
                  </span>
                </span>
                <span className="transcript-text">
                  {turn.segments.map((segment, index) => (
                    <span key={segment.sourceId}>
                      {index > 0 && " "}
                      <button
                        type="button"
                        className={`transcript-segment ${activeSource === segment.sourceId ? "active" : ""} ${segment.isLive && !segment.isFinal ? "is-partial" : ""}`}
                        onClick={(event) => { event.stopPropagation(); onSeekTo(segment.sourceId); }}
                        title={`${segment.timestampSource === "capture_approximate" ? "Mốc thời gian ước lượng · " : ""}Nghe từ ${formatTime(segment.startTime)}`}
                      >{segment.text.trim()}</button>
                    </span>
                  ))}
                </span>
              </span>
            </div>
          );
        })}

        {filteredTurns.length === 0 && (
          <div className="empty-state">
            {asrProcessing ? <Loader2 size={28} className="animate-spin" color="var(--brand)" /> : liveRecording ? <Play size={28} color="var(--faint)" /> : transcriptPending ? <Play size={28} color="var(--faint)" /> : <Search size={28} color="var(--faint)" />}
            <strong>{transcriptFailed ? "Không thể hoàn tất bản ghi" : liveRecording ? asrProcessing ? "Đang nhận dạng audio" : "Đang thu âm" : transcriptPending ? "Worker đang tạo bản ghi" : "Không tìm thấy nội dung phù hợp"}</strong>
            <span>{transcriptFailed ? "Hãy xem trạng thái lỗi ở phía trên và kiểm tra lại audio đầu vào." : liveRecording ? asrProcessing ? "Đoạn văn bản sẽ hiện ngay khi ASR nhận dạng xong; hiện đang chờ kết quả của đoạn mới." : "Đang chờ đoạn âm thanh tiếp theo được gửi tới ASR." : transcriptPending ? "Bạn vẫn có thể nghe audio ở tab Xử lý âm thanh." : "Thử tìm kiếm bằng từ khóa hoặc tên người nói khác."}</span>
          </div>
        )}
      </div>
    </section>
  );
}

/** Tránh render lại danh sách transcript khi các prop liên quan không đổi. */
function transcriptViewPropsAreStable(previous: TranscriptViewProps, next: TranscriptViewProps): boolean {
  return previous.transcript === next.transcript &&
    previous.activeSource === next.activeSource &&
    previous.onSeekTo === next.onSeekTo &&
    previous.progress === next.progress &&
    previous.pipelineStages === next.pipelineStages &&
    previous.diarizationCapabilities === next.diarizationCapabilities &&
    previous.retryingSpeakers === next.retryingSpeakers &&
    previous.speakerRetryError === next.speakerRetryError &&
    previous.onRetryDiarization === next.onRetryDiarization &&
    previous.onMergeSpeakers === next.onMergeSpeakers &&
    previous.autoMergeSpeakers === next.autoMergeSpeakers &&
    previous.liveRecording === next.liveRecording &&
    previous.asrProcessing === next.asrProcessing;
}

export const TranscriptView = memo(TranscriptViewComponent, transcriptViewPropsAreStable);
