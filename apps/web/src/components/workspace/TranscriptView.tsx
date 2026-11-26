/** Hiển thị bản ghi cuộc họp theo lượt nói, lọc người nói, gộp nhãn và tua nhanh tới câu thoại. */
"use client";

import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Check, Copy, Loader2, Pencil, Play, RotateCcw, Search } from "lucide-react";
import type { TranscriptUtterance } from "../../features/meetings/model";
import type { ApiPipelineStage } from "../../lib/api-client";
import styles from "./Workspace.module.css";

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
  onCorrectUtteranceSpeaker?: (sourceId: string, speakerLabel: string) => Promise<void>;
  autoMergeSpeakers?: boolean;
  liveRecording?: boolean;
  speechProcessing?: boolean;
}

interface SpeakerTurnView {
  speakerLabel: string;
  startTime: number;
  endTime: number;
  segments: TranscriptUtterance[];
}

const speakerPalette = [
  "var(--speaker-1)",
  "var(--speaker-2)",
  "var(--speaker-3)",
  "var(--speaker-4)",
  "var(--speaker-5)",
];

function speakerBorderColor(label: string): string {
  if (!label || label === "SPEAKER_UNKNOWN") return "var(--hairline-strong)";
  let hash = 0;
  for (let i = 0; i < label.length; i++) {
    hash = (hash * 31 + label.charCodeAt(i)) >>> 0;
  }
  return speakerPalette[hash % speakerPalette.length];
}

function groupSpeakerTurns(transcript: TranscriptUtterance[]): SpeakerTurnView[] {
  const turns: SpeakerTurnView[] = [];
  const maxPauseSeconds = 3;
  for (const segment of transcript) {
    const current = turns.at(-1);
    const canAppend =
      current &&
      current.speakerLabel === segment.speakerLabel &&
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

function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const remaining = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${remaining}`;
}

function TranscriptViewComponent({
  transcript,
  activeSource,
  onSeekTo,
  progress,
  pipelineStages,
  diarizationCapabilities,
  onRetryDiarization,
  retryingSpeakers,
  speakerRetryError,
  onMergeSpeakers,
  onCorrectUtteranceSpeaker,
  autoMergeSpeakers,
  liveRecording,
  speechProcessing,
}: TranscriptViewProps) {
  const listRef = useRef<HTMLDivElement>(null);
  const followTail = useRef(true);

  useEffect(() => {
    const list = listRef.current;
    if (liveRecording && followTail.current && list) {
      list.scrollTop = list.scrollHeight;
    }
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
  const [editingSource, setEditingSource] = useState<string | null>(null);
  const [editingSpeaker, setEditingSpeaker] = useState("");
  const [savingSpeaker, setSavingSpeaker] = useState(false);
  const [speakerEditError, setSpeakerEditError] = useState<string | null>(null);

  const supportsSpeakerBounds = diarizationCapabilities?.supportsSpeakerBounds ?? false;
  const speakers = useMemo(
    () => ["Tất cả", ...Array.from(new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0])))],
    [transcript],
  );
  const speakerNameByLabel = useMemo(() => {
    const map = new Map<string, string>();
    for (const row of transcript) {
      const base = row.speakerLabel.split(" · ")[0];
      if (row.speakerDisplayName && !map.has(base)) {
        map.set(base, row.speakerDisplayName);
      }
    }
    return map;
  }, [transcript]);
  const turns = useMemo(() => groupSpeakerTurns(transcript), [transcript]);
  const livePreviewVisible = transcript.some((segment) => segment.isLive);
  const mergeOptions = speakers.filter(
    (speaker) => speaker !== "Tất cả" && speaker !== "SPEAKER_UNKNOWN",
  );
  const selectedSource = mergeOptions.includes(mergeSource) ? mergeSource : "";
  const selectedTarget = mergeOptions.includes(mergeTarget) ? mergeTarget : "";

  const filteredTurns = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return turns.filter((turn) => {
      const speakerMatches =
        activeSpeaker === "Tất cả" || turn.speakerLabel.startsWith(activeSpeaker);
      const searchMatches =
        !normalized ||
        `${turn.speakerLabel} ${turn.segments[0]?.speakerDisplayName ?? ""} ${turn.segments.map((row) => row.text).join(" ")}`
          .toLowerCase()
          .includes(normalized);
      return speakerMatches && searchMatches;
    });
  }, [activeSpeaker, turns, search]);

  const transcriptPending =
    transcript.length === 0 && (progress === "pending" || progress === "processing");
  const transcriptFailed = progress === "failed";

  const stepStatus = (name: string) => {
    const retry =
      name === "SPEAKER_DIARIZATION"
        ? pipelineStages?.find((stage) => stage.stage === "SPEAKER_DIARIZATION_RETRY")?.status
        : undefined;
    const status =
      retry === "RUNNING" || retry === "FAILED"
        ? retry
        : pipelineStages?.find((stage) => stage.stage === name)?.status;
    if (status === "FAILED") return "Gặp lỗi";
    if (status === "COMPLETED" || (!status && progress === "complete")) return "Đã xong";
    if (status === "RUNNING") return "Đang xử lý";
    return "Chờ xử lý";
  };

  const handleCopy = (event: React.MouseEvent, id: string, text: string) => {
    event.stopPropagation();
    void navigator.clipboard.writeText(text);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId(null), 1500);
  };

  async function mergeSelectedSpeakers() {
    if (
      !onMergeSpeakers ||
      merging ||
      !selectedSource ||
      !selectedTarget ||
      selectedSource === selectedTarget
    ) {
      return;
    }
    setMerging(true);
    setMergeError(null);
    setMergeMessage(null);
    try {
      await onMergeSpeakers(selectedSource, selectedTarget);
      setActiveSpeaker("Tất cả");
      setMergeMessage(`Đã gộp ${selectedSource} vào ${selectedTarget}.`);
      setMergeSource("");
      setMergeTarget("");
    } catch (reason) {
      setMergeError(
        reason instanceof Error ? reason.message : "Chưa gộp được nhãn người nói. Hãy thử lại.",
      );
    } finally {
      setMerging(false);
    }
  }

  async function saveUtteranceSpeaker() {
    if (!onCorrectUtteranceSpeaker || !editingSource || !editingSpeaker || savingSpeaker) return;
    setSavingSpeaker(true);
    setSpeakerEditError(null);
    try {
      await onCorrectUtteranceSpeaker(editingSource, editingSpeaker);
      setEditingSource(null);
    } catch (reason) {
      setSpeakerEditError(reason instanceof Error ? reason.message : "Không thể sửa người nói.");
    } finally {
      setSavingSpeaker(false);
    }
  }

  return (
    <section aria-label="Bản ghi chi tiết theo người nói">
      <div className={styles.paneHeader}>
        <div>
          <h2>Bản ghi lời nói</h2>
          <p>
            {transcriptFailed
              ? "Bước chuyển lời nói hoặc tách người nói gặp lỗi. Các đoạn đã nhận dạng vẫn được giữ lại bên dưới."
              : liveRecording
                ? "Lời thoại hiển thị dần trong khi ghi âm. Nhãn người nói sẽ được hoàn thiện sau khi dừng."
                : livePreviewVisible
                  ? "Bản ghi tạm thời đã được giữ lại; hệ thống đang hoàn thiện phân tách người nói."
                  : transcriptPending
                    ? "Bản ghi đầy đủ sẽ xuất hiện ngay khi hệ thống xử lý xong tệp âm thanh."
                    : "Bấm vào mốc thời gian hoặc bất kỳ câu thoại nào để nghe lại đúng đoạn âm thanh gốc."}
          </p>
        </div>

        <span className="status-badge is-neutral mono-num">
          {transcriptFailed
            ? "Có lỗi"
            : liveRecording
              ? speechProcessing
                ? "Đang nhận dạng..."
                : "Đang ghi âm"
              : livePreviewVisible
                ? "Đang chốt người nói..."
                : transcriptPending
                  ? "Đang tạo bản ghi..."
                  : `${transcript.length} đoạn · ${turns.length} lượt nói`}
        </span>
      </div>

      <div className={styles.stageStrip} aria-label="Tiến trình tạo bản ghi">
        <div className={styles.stageBox}>
          <div>
            <strong>Chuyển giọng nói thành chữ</strong>
            <span>Ghi lại nội dung phát biểu kèm mốc thời gian</span>
          </div>
          <span className="status-badge is-neutral">
            {!livePreviewVisible &&
              (speechProcessing || stepStatus("SPEECH_TO_TEXT") === "Đang xử lý") && (
                <Loader2 size={12} className="animate-spin" />
              )}
            {livePreviewVisible && !liveRecording
              ? "Đã có bản ghi nhanh"
              : speechProcessing
                ? "Đang xử lý"
                : stepStatus("SPEECH_TO_TEXT")}
          </span>
        </div>

        <div className={styles.stageBox}>
          <div>
            <strong>Phân tách người nói</strong>
            <span>Gắn nhãn riêng cho từng giọng nói trong cuộc họp</span>
          </div>
          <span className="status-badge is-neutral">
            {stepStatus("SPEAKER_DIARIZATION") === "Đang xử lý" && (
              <Loader2 size={12} className="animate-spin" />
            )}
            {stepStatus("SPEAKER_DIARIZATION")}
          </span>
        </div>
      </div>

      {!liveRecording &&
        !livePreviewVisible &&
        diarizationCapabilities?.canRetry &&
        onRetryDiarization &&
        transcript.length > 0 && (
          <details className={styles.toolPanel}>
            <summary>Nhận diện lại người nói từ âm thanh đã lưu</summary>
            <p style={{ margin: "6px 0 0", color: "var(--ink-secondary)" }}>
              {supportsSpeakerBounds
                ? "Điều chỉnh khoảng số người tham gia dự kiến để tách lại giọng nói chính xác hơn."
                : "Tự ước lượng lại người nói từ tệp âm thanh gốc mà không cần chạy lại phần nhận dạng chữ."}
            </p>
            <div className={styles.inlineFormRow}>
              {supportsSpeakerBounds && (
                <>
                  <label className={styles.inlineField}>
                    <span>Tối thiểu</span>
                    <input
                      type="number"
                      min={1}
                      max={12}
                      value={minSpeakers}
                      onChange={(event) => setMinSpeakers(Number(event.target.value))}
                    />
                  </label>
                  <label className={styles.inlineField}>
                    <span>Tối đa</span>
                    <input
                      type="number"
                      min={1}
                      max={12}
                      value={maxSpeakers}
                      onChange={(event) => setMaxSpeakers(Number(event.target.value))}
                    />
                  </label>
                </>
              )}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={
                  Boolean(retryingSpeakers) ||
                  (supportsSpeakerBounds &&
                    (minSpeakers < 1 || maxSpeakers > 12 || minSpeakers > maxSpeakers))
                }
                onClick={() =>
                  void (supportsSpeakerBounds
                    ? onRetryDiarization(minSpeakers, maxSpeakers)
                    : onRetryDiarization())
                }
              >
                <RotateCcw size={13} />
                <span>{retryingSpeakers ? "Đang phân tách lại..." : "Chạy phân tách lại"}</span>
              </button>
            </div>
            {speakerRetryError && (
              <p role="alert" style={{ margin: "8px 0 0", color: "var(--status-err)" }}>
                {speakerRetryError}
              </p>
            )}
          </details>
        )}

      {onMergeSpeakers && mergeOptions.length > 1 && progress === "complete" && !retryingSpeakers && (
        <details className={styles.toolPanel}>
          <summary>Gộp nhãn người nói nếu cùng một giọng bị tách thành nhiều nhãn</summary>
          {!liveRecording && autoMergeSpeakers && (
            <p style={{ margin: "6px 0 0", color: "var(--ink-muted)" }}>
              Hệ thống đã tự kiểm tra và gộp các đoạn chắc chắn cùng giọng; bạn vẫn có thể chỉnh thêm ở đây.
            </p>
          )}
          <div className={styles.inlineFormRow}>
            <label className={styles.inlineField}>
              <span>Nhãn cần gộp</span>
              <select
                value={selectedSource}
                disabled={merging}
                onChange={(event) => {
                  setMergeSource(event.target.value);
                  setMergeError(null);
                  setMergeMessage(null);
                }}
              >
                <option value="">Chọn nhãn nguồn</option>
                {mergeOptions.map((speaker) => (
                  <option key={speaker} value={speaker}>
                    {speaker}
                  </option>
                ))}
              </select>
            </label>

            <label className={styles.inlineField}>
              <span>Gộp vào nhãn</span>
              <select
                value={selectedTarget}
                disabled={merging}
                onChange={(event) => {
                  setMergeTarget(event.target.value);
                  setMergeError(null);
                  setMergeMessage(null);
                }}
              >
                <option value="">Chọn nhãn đích</option>
                {mergeOptions
                  .filter((speaker) => speaker !== selectedSource)
                  .map((speaker) => (
                    <option key={speaker} value={speaker}>
                      {speaker}
                    </option>
                  ))}
              </select>
            </label>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={merging || !selectedSource || !selectedTarget || selectedSource === selectedTarget}
              onClick={() => void mergeSelectedSpeakers()}
            >
              {merging ? "Đang gộp..." : "Gộp người nói"}
            </button>
          </div>
          {mergeError && (
            <p role="alert" style={{ margin: "8px 0 0", color: "var(--status-err)" }}>
              {mergeError}
            </p>
          )}
        </details>
      )}

      {mergeMessage && (
        <p role="status" style={{ margin: "0 0 12px", fontSize: "var(--text-xs)", color: "var(--status-ok)" }}>
          {mergeMessage}
        </p>
      )}

      <div className={styles.transcriptTools}>
        <div style={{ position: "relative", width: "min(100%, 300px)" }}>
          <Search
            size={14}
            style={{
              position: "absolute",
              left: 10,
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--ink-faint)",
              pointerEvents: "none",
            }}
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Tìm từ khóa trong bản ghi..."
            aria-label="Tìm kiếm trong bản ghi"
            className="input-control"
            style={{ minHeight: 36, paddingLeft: 32 }}
          />
        </div>

        <div className={styles.speakerChips} role="group" aria-label="Lọc theo người nói">
          {speakers.map((speaker) => {
            const displayName = speakerNameByLabel.get(speaker);
            return (
              <button
                key={speaker}
                type="button"
                className={`${styles.speakerChip} ${activeSpeaker === speaker ? styles.active : ""}`}
                onClick={() => setActiveSpeaker(speaker)}
              >
                {speaker === "SPEAKER_UNKNOWN" && (liveRecording || livePreviewVisible)
                  ? "Đang nhận dạng..."
                  : displayName
                    ? `${displayName} (${speaker})`
                    : speaker}
              </button>
            );
          })}
        </div>
      </div>

      <div
        className={styles.transcriptFeed}
        ref={listRef}
        onScroll={() => {
          const list = listRef.current;
          if (list) followTail.current = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
        }}
        aria-label="Danh sách lời thoại"
        role="feed"
      >
        {filteredTurns.map((turn) => {
          const firstSource = turn.segments[0].sourceId;
          const isSelected = turn.segments.some((segment) => segment.sourceId === activeSource);
          const turnText = turn.segments.map((segment) => segment.text.trim()).join(" ");
          const threadColor = speakerBorderColor(turn.speakerLabel.split(" · ")[0]);
          const turnIdentity =
            turn.segments.find((segment) => Boolean(segment.speakerDisplayName)) ?? turn.segments[0];

          return (
            <article
              key={firstSource}
              className={`${styles.turnRow} ${isSelected ? styles.selected : ""}`}
              style={{ borderLeftColor: threadColor }}
            >
              <button
                type="button"
                className={styles.turnTimeBtn}
                onClick={() => onSeekTo(firstSource)}
                title={`Phát âm thanh từ ${formatTime(turn.startTime)}`}
              >
                <Play size={10} />
                <span>{formatTime(turn.startTime)}</span>
              </button>

              <div>
                <div className={styles.turnHead}>
                  <span className={styles.turnSpeaker}>
                    {turn.speakerLabel === "SPEAKER_UNKNOWN" &&
                    turn.segments.some((segment) => segment.isLive)
                      ? "Đang nhận dạng..."
                      : (turnIdentity?.speakerDisplayName || turn.speakerLabel)}
                    {turnIdentity?.speakerDisplayName && (
                      <small style={{ marginLeft: 6, fontWeight: 400, color: "var(--ink-muted)" }}>
                        ({turn.speakerLabel})
                      </small>
                    )}
                    {turnIdentity?.identitySource === "AUTO_VOICEPRINT" && (
                      <span
                        className="status-badge is-accent"
                        style={{ marginLeft: 8, fontSize: 11, verticalAlign: "middle" }}
                      >
                        Tự nhận diện
                        {typeof turnIdentity.matchScore === "number"
                          ? ` · ${Math.round(turnIdentity.matchScore * 100)}%`
                          : ""}
                      </span>
                    )}
                    {turnIdentity?.identitySource === "MANUAL" && (
                      <span
                        className="status-badge is-ok"
                        style={{ marginLeft: 8, fontSize: 11, verticalAlign: "middle" }}
                      >
                        Đã gán tên
                      </span>
                    )}
                    {turn.segments.some((segment) => segment.isSpeakerProvisional) &&
                      turn.speakerLabel !== "SPEAKER_UNKNOWN" && (
                        <small style={{ marginLeft: 6, fontWeight: 400, color: "var(--ink-muted)" }}>
                          (tạm tính)
                        </small>
                      )}
                  </span>

                  <span className={styles.turnActions}>
                    {turn.segments.some((segment) => segment.isLive) && (
                      <span
                        className={`status-badge ${
                          turn.segments.every((segment) => segment.isFinal) ? "is-ok" : "is-accent"
                        }`}
                      >
                        {turn.segments.every((segment) => segment.isFinal)
                          ? "Đã chốt"
                          : "Trực tiếp"}
                      </span>
                    )}
                    <button
                      type="button"
                      className={styles.copyBtn}
                      onClick={(event) => handleCopy(event, firstSource, turnText)}
                      title="Sao chép lượt nói"
                    >
                      {copiedId === firstSource ? (
                        <>
                          <Check size={11} color="var(--status-ok)" />
                          <span>Đã chép</span>
                        </>
                      ) : (
                        <>
                          <Copy size={11} />
                          <span>Chép</span>
                        </>
                      )}
                    </button>
                  </span>
                </div>

                <div className={styles.turnBody}>
                  {turn.segments.map((segment, index) => (
                    <span key={segment.sourceId}>
                      {index > 0 && " "}
                      <button
                        type="button"
                        className={`${styles.segmentBtn} ${activeSource === segment.sourceId ? styles.active : ""} ${segment.isLive && !segment.isFinal ? styles.partial : ""}`}
                        onClick={() => onSeekTo(segment.sourceId)}
                        title={`Nghe từ ${formatTime(segment.startTime)}`}
                      >
                        {segment.text.trim()}
                        {segment.isLive && !segment.isFinal && !segment.text.trim().endsWith("...") && (
                          <span className={styles.streamingDots} aria-label="Đang sinh chữ">
                            {" ..."}
                          </span>
                        )}
                      </button>
                      {onCorrectUtteranceSpeaker && !segment.isLive && (
                        <button
                          type="button"
                          className={styles.copyBtn}
                          style={{ marginLeft: 6 }}
                          title={`Sửa người nói cho đoạn lúc ${formatTime(segment.startTime)}`}
                          aria-label={`Sửa người nói cho đoạn lúc ${formatTime(segment.startTime)}`}
                          onClick={() => {
                            setEditingSource(segment.sourceId);
                            setEditingSpeaker(segment.speakerLabel.split(" · ")[0]);
                            setSpeakerEditError(null);
                          }}
                        ><Pencil size={11} /></button>
                      )}
                      {editingSource === segment.sourceId && (
                        <span className={styles.inlineFormRow} style={{ display: "inline-flex", marginLeft: 8 }}>
                          <select aria-label="Chọn người nói đúng" value={editingSpeaker}
                            disabled={savingSpeaker} onChange={(event) => setEditingSpeaker(event.target.value)}>
                            {speakers.filter((speaker) => speaker !== "Tất cả").map((speaker) => (
                              <option key={speaker} value={speaker}>{speaker}</option>
                            ))}
                          </select>
                          <button type="button" className="btn btn-secondary btn-sm" disabled={savingSpeaker}
                            onClick={() => void saveUtteranceSpeaker()}>Lưu</button>
                          <button type="button" className="btn btn-secondary btn-sm" disabled={savingSpeaker}
                            onClick={() => setEditingSource(null)}>Hủy</button>
                        </span>
                      )}
                    </span>
                  ))}
                </div>
                {speakerEditError && turn.segments.some((segment) => segment.sourceId === editingSource) && (
                  <p role="alert" style={{ color: "var(--status-err)" }}>{speakerEditError}</p>
                )}
              </div>
            </article>
          );
        })}

        {filteredTurns.length === 0 && (
          <div className={styles.emptyPane}>
            {speechProcessing ? (
              <Loader2 size={24} className="animate-spin" color="var(--accent-primary)" />
            ) : (
              <Search size={24} color="var(--ink-faint)" />
            )}
            <strong>
              {transcriptFailed
                ? "Chưa hoàn tất được bản ghi"
                : liveRecording
                  ? speechProcessing
                    ? "Đang nhận dạng lời nói..."
                    : "Đang ghi âm..."
                  : transcriptPending
                    ? "Hệ thống đang chuyển âm thanh thành chữ"
                    : "Không tìm thấy câu thoại phù hợp"}
            </strong>
            <span>
              {transcriptFailed
                ? "Kiểm tra lại trạng thái lỗi hoặc chất lượng tệp âm thanh đầu vào."
                : liveRecording
                  ? "Các câu nói mới sẽ tự động hiển thị tại đây."
                  : transcriptPending
                    ? "Bạn có thể nghe âm thanh hoặc theo dõi tiến trình ở tab Xử lý âm thanh."
                    : "Thử đổi từ khóa tìm kiếm hoặc chọn lại Tất cả người nói."}
            </span>
          </div>
        )}
      </div>
    </section>
  );
}

function transcriptViewPropsAreStable(
  previous: TranscriptViewProps,
  next: TranscriptViewProps,
): boolean {
  return (
    previous.transcript === next.transcript &&
    previous.activeSource === next.activeSource &&
    previous.onSeekTo === next.onSeekTo &&
    previous.progress === next.progress &&
    previous.pipelineStages === next.pipelineStages &&
    previous.diarizationCapabilities === next.diarizationCapabilities &&
    previous.retryingSpeakers === next.retryingSpeakers &&
    previous.speakerRetryError === next.speakerRetryError &&
    previous.onRetryDiarization === next.onRetryDiarization &&
    previous.onMergeSpeakers === next.onMergeSpeakers &&
    previous.onCorrectUtteranceSpeaker === next.onCorrectUtteranceSpeaker &&
    previous.autoMergeSpeakers === next.autoMergeSpeakers &&
    previous.liveRecording === next.liveRecording &&
    previous.speechProcessing === next.speechProcessing
  );
}

export const TranscriptView = memo(TranscriptViewComponent, transcriptViewPropsAreStable);
