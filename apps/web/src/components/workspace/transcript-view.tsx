/** Hiển thị, lọc, sao chép và phát lại từng đoạn transcript. */
"use client";

import { memo, useMemo, useState } from "react";
import { Search, Play, Check, Copy } from "lucide-react";
import type { TranscriptUtterance } from "../../features/meetings/model";
import type { ApiPipelineStage } from "../../lib/api-client";

/** Định nghĩa dữ liệu transcript view props truyền giữa các thành phần. */
interface TranscriptViewProps {
  transcript: TranscriptUtterance[];
  activeSource: string;
  onSeekTo: (sourceId: string) => void;
  progress: "complete" | "processing" | "failed" | "pending";
  pipelineStages?: ApiPipelineStage[];
}

/** Định dạng số giây thành mốc thời gian dễ đọc. */
function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Hiển thị các phát ngôn, lọc theo speaker và tìm kiếm văn bản. */
function TranscriptViewComponent({ transcript, activeSource, onSeekTo, progress, pipelineStages }: TranscriptViewProps) {
  const [search, setSearch] = useState("");
  const [activeSpeaker, setActiveSpeaker] = useState("Tất cả");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const speakers = useMemo(() => {
    return ["Tất cả", ...Array.from(new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0])))];
  }, [transcript]);

  const filteredTranscript = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return transcript.filter((row) => {
      const speakerMatches = activeSpeaker === "Tất cả" || row.speakerLabel.startsWith(activeSpeaker);
      const searchMatches = !normalized || `${row.speakerLabel} ${row.text}`.toLowerCase().includes(normalized);
      return speakerMatches && searchMatches;
    });
  }, [activeSpeaker, transcript, search]);
  const transcriptPending = transcript.length === 0 && (progress === "pending" || progress === "processing");
  const transcriptFailed = progress === "failed";
  /** Đổi trạng thái pipeline thành nhãn hiển thị. */
  const stepStatus = (name: string) => {
    const status = pipelineStages?.find((stage) => stage.stage === name)?.status;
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

  return (
    <section className="transcript-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Nội dung chính</span>
          <h2>Bản ghi cuộc họp</h2>
          <p>{transcriptFailed ? "Bước ASR hoặc xác định người nói gặp lỗi. Các đoạn đã nhận dạng vẫn được giữ lại bên dưới." : transcriptPending ? "Bản ghi sẽ xuất hiện sau khi ASR và xác định người nói hoàn tất." : "Nhấn vào một câu để nghe lại đúng đoạn audio đó."}</p>
        </div>
        <span className="ready-label">
          <i /> {transcriptFailed ? "Gặp lỗi khi tạo bản ghi" : transcriptPending ? "Đang tạo bản ghi..." : `Đã nhận dạng ${transcript.length} đoạn`}
        </span>
      </div>

      <div className="transcript-stage-list" aria-label="Các bước tạo bản ghi">
        <div data-status={stepStatus("SPEECH_TO_TEXT")}><strong>ASR · Nhận dạng lời nói</strong><span>Chuyển âm thanh thành văn bản.</span><em>{stepStatus("SPEECH_TO_TEXT")}</em></div>
        <div data-status={stepStatus("SPEAKER_DIARIZATION")}><strong>Xác định người nói</strong><span>Gắn nhãn người nói cho từng đoạn thoại.</span><em>{stepStatus("SPEAKER_DIARIZATION")}</em></div>
      </div>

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
              {speaker}
            </button>
          ))}
        </div>
      </div>

      <div className="transcript-list" aria-label="Danh sách bản ghi" role="feed">
        {filteredTranscript.map((utterance) => {
          const isSelected = activeSource === utterance.sourceId;
          return (
            <div
              key={utterance.sourceId}
              className={`transcript-row ${isSelected ? "selected" : ""}`}
              onClick={() => onSeekTo(utterance.sourceId)}
              style={{ cursor: "pointer" }}
            >
              <span className="transcript-time">{formatTime(utterance.startTime)}</span>
              <span className="transcript-content">
                <span className="transcript-meta">
                  <strong>{utterance.speakerLabel}:</strong>
                  <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <button
                      type="button"
                      onClick={(e) => handleCopy(e, utterance.sourceId, utterance.text)}
                      title="Sao chép đoạn thoại"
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
                      {copiedId === utterance.sourceId ? <Check size={11} color="var(--success)" /> : <Copy size={11} />}
                      {copiedId === utterance.sourceId ? "Đã chép" : "Chép"}
                    </button>
                    <span className="listen-label">
                      <Play size={10} /> Nghe đoạn này
                    </span>
                    {utterance.isLive && <span className={`transcript-live-badge ${utterance.isFinal ? "final" : ""}`}>{utterance.isFinal ? "Đã chốt" : "Realtime"}</span>}
                  </span>
                </span>
                <span className="transcript-text">{utterance.text}</span>
              </span>
            </div>
          );
        })}

        {filteredTranscript.length === 0 && (
          <div className="empty-state">
            {transcriptPending ? <Play size={28} color="var(--faint)" /> : <Search size={28} color="var(--faint)" />}
            <strong>{transcriptFailed ? "Không thể hoàn tất bản ghi" : transcriptPending ? "Worker đang tạo bản ghi" : "Không tìm thấy nội dung phù hợp"}</strong>
            <span>{transcriptFailed ? "Hãy xem trạng thái lỗi ở phía trên và kiểm tra lại audio đầu vào." : transcriptPending ? "Bạn vẫn có thể nghe audio ở tab Xử lý âm thanh." : "Thử tìm kiếm bằng từ khóa hoặc tên người nói khác."}</span>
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
    previous.pipelineStages === next.pipelineStages;
}

export const TranscriptView = memo(TranscriptViewComponent, transcriptViewPropsAreStable);
