/** Phòng ghi âm trực tiếp: thu âm trình duyệt, hiển thị mức âm lượng thật và lưu bản thu. */
"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Mic, Monitor, Radio, Square } from "lucide-react";
import { api } from "../../features/meetings/api";
import { startRecordingPreview } from "../../lib/recording-preview";
import { startRecordingStream, type RecordingStream } from "../../lib/recording-stream";
import type { ApiTranscriptPreview } from "../../lib/api-client";
import {
  archiveRecordingChunk,
  clearRecordingArchive,
  hasActiveRecording,
  recordingHeartbeat,
  recoverRecording,
} from "../../lib/recording-archive";
import styles from "./Workspace.module.css";

type RecordingPhase = "idle" | "requesting" | "recording" | "stopping" | "uploading" | "complete";
type CaptureMode = "full" | "microphone";

function formatRecordingTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const remaining = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Ghi âm microphone và âm thanh cuộc họp được chia sẻ trong trình duyệt. */
export function LiveRecordingPanel({
  meetingId,
  meetingStatus,
  onRefresh,
  onAudioReady,
  onRecordingChange,
  pipelineRevision,
  onTranscriptPreview,
  livePreview,
  finalTranscriptCount = 0,
  onOpenTranscript,
}: {
  meetingId: string;
  meetingStatus: string;
  onRefresh?: () => Promise<void>;
  onAudioReady?: (file: File, durationSeconds: number) => void;
  onRecordingChange?: (active: boolean) => void;
  pipelineRevision: number;
  onTranscriptPreview?: (preview: ApiTranscriptPreview) => void;
  livePreview?: ApiTranscriptPreview;
  finalTranscriptCount?: number;
  onOpenTranscript?: () => void;
}) {
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [recoveredAudio, setRecoveredAudio] = useState<File>();
  const [captureMode, setCaptureMode] = useState<CaptureMode>("full");
  const [streamReadyMs, setStreamReadyMs] = useState<number | null>(null);
  const [firstTextMs, setFirstTextMs] = useState<number | null>(null);
  const [finalizeMs, setFinalizeMs] = useState<number | null>(null);

  const previewRef = useRef<RecordingStream | null>(null);
  const capabilitiesPromiseRef = useRef<ReturnType<typeof api.getAiCapabilities> | null>(null);
  const streamConnectStartedPerfRef = useRef<number | null>(null);
  const recordingStartedPerfRef = useRef<number | null>(null);
  const stopClickedPerfRef = useRef<number | null>(null);
  const archiveWritesRef = useRef<Promise<void>>(Promise.resolve());
  const recorderRef = useRef<MediaRecorder | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const meetingAudioStreamRef = useRef<MediaStream | null>(null);
  const mixedStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const meterContextRef = useRef<AudioContext | null>(null);
  const meterFrameRef = useRef<number | null>(null);
  const meterCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const recordingChunksRef = useRef<Blob[]>([]);
  const recordingStartedAtRef = useRef<number | null>(null);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const ownerRef = useRef("");

  const stopMeter = () => {
    if (meterFrameRef.current !== null) {
      cancelAnimationFrame(meterFrameRef.current);
      meterFrameRef.current = null;
    }
    if (meterContextRef.current) {
      void meterContextRef.current.close().catch(() => undefined);
      meterContextRef.current = null;
    }
  };

  const startLiveMeter = (stream: MediaStream) => {
    stopMeter();
    try {
      const ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      const source = ctx.createMediaStreamSource(stream);
      source.connect(analyser);
      meterContextRef.current = ctx;

      const data = new Uint8Array(analyser.frequencyBinCount);
      const draw = () => {
        const canvas = meterCanvasRef.current;
        if (!canvas) {
          meterFrameRef.current = requestAnimationFrame(draw);
          return;
        }
        const g = canvas.getContext("2d");
        if (!g) return;
        analyser.getByteTimeDomainData(data);

        const width = canvas.width;
        const height = canvas.height;
        g.clearRect(0, 0, width, height);

        const barCount = 48;
        const step = Math.max(1, Math.floor(data.length / barCount));
        const barWidth = Math.max(2, Math.floor((width - (barCount - 1) * 3) / barCount));
        const accent = getComputedStyle(document.documentElement)
          .getPropertyValue("--accent-signal")
          .trim() || "#c84b31";

        g.fillStyle = accent;
        for (let i = 0; i < barCount; i++) {
          const sample = data[i * step] ?? 128;
          const amplitude = Math.abs(sample - 128) / 128;
          const barHeight = Math.max(3, Math.min(height - 4, amplitude * height * 2.2));
          const x = i * (barWidth + 3);
          const y = (height - barHeight) / 2;
          g.fillRect(x, y, barWidth, barHeight);
        }
        meterFrameRef.current = requestAnimationFrame(draw);
      };
      meterFrameRef.current = requestAnimationFrame(draw);
    } catch {
      // Bỏ qua nếu trình duyệt không hỗ trợ meter trực quan.
    }
  };

  useEffect(() => {
    if (meetingStatus !== "RECORDING" || phase !== "idle") return;
    let cancelled = false;
    const check = () => {
      if (hasActiveRecording(meetingId)) return;
      void recoverRecording(meetingId)
        .then((file) => {
          if (!cancelled) setRecoveredAudio(file);
        })
        .catch(() => {});
    };
    check();
    const timer = setInterval(check, 2000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [meetingId, meetingStatus, phase]);

  useEffect(() => {
    capabilitiesPromiseRef.current = api.getAiCapabilities().catch(() => null as never);
    return () => {
      stopMeter();
      previewRef.current?.cancel();
      recordingHeartbeat(meetingId, ownerRef.current, false);
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      microphoneStreamRef.current?.getTracks().forEach((track) => track.stop());
      meetingAudioStreamRef.current?.getTracks().forEach((track) => track.stop());
      mixedStreamRef.current?.getTracks().forEach((track) => track.stop());
      void audioContextRef.current?.close();
    };
  }, [meetingId]);

  const isTranscriptFinalized =
    finalTranscriptCount > 0 &&
    ["EXTRACTING_LLM", "TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(meetingStatus);

  useEffect(() => {
    if (
      isTranscriptFinalized &&
      stopClickedPerfRef.current !== null &&
      finalizeMs === null
    ) {
      setFinalizeMs(Math.max(1, Math.round(performance.now() - stopClickedPerfRef.current)));
    }
  }, [isTranscriptFinalized, finalizeMs]);

  async function startRecording() {
    if (phase !== "idle") return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Trình duyệt hiện tại chưa hỗ trợ ghi âm trực tiếp.");
      return;
    }

    let microphoneStream: MediaStream | undefined;
    let meetingAudioStream: MediaStream | undefined;
    let mixedStream: MediaStream | undefined;
    let audioContext: AudioContext | undefined;

    try {
      setError("");
      setPhase("requesting");
      if (captureMode === "full") {
        if (!navigator.mediaDevices.getDisplayMedia) {
          throw new Error("Trình duyệt này chưa hỗ trợ chia sẻ âm thanh từ tab hoặc cửa sổ.");
        }
        meetingAudioStream = await navigator.mediaDevices.getDisplayMedia({
          video: true,
          audio: true,
        });
        if (meetingAudioStream.getAudioTracks().length === 0) {
          meetingAudioStream.getTracks().forEach((track) => track.stop());
          throw new Error(
            "Không nhận được tín hiệu âm thanh. Hãy chọn đúng tab cuộc họp và bật “Chia sẻ âm thanh”.",
          );
        }
      }

      const isDualChannel = captureMode === "full";
      microphoneStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: isDualChannel,
          noiseSuppression: isDualChannel,
          autoGainControl: isDualChannel,
          channelCount: 1,
        },
      });

      let recorderStream = microphoneStream;
      if (meetingAudioStream) {
        audioContext = new AudioContext();
        await audioContext.resume();
        const destination = audioContext.createMediaStreamDestination();
        audioContext.createMediaStreamSource(microphoneStream).connect(destination);
        audioContext
          .createMediaStreamSource(new MediaStream(meetingAudioStream.getAudioTracks()))
          .connect(destination);
        mixedStream = destination.stream;
        recorderStream = mixedStream;
      }

      await api.startRecording(meetingId);
      const recorder = new MediaRecorder(recorderStream);

      microphoneStreamRef.current = microphoneStream;
      meetingAudioStreamRef.current = meetingAudioStream ?? null;
      mixedStreamRef.current = mixedStream ?? null;
      audioContextRef.current = audioContext ?? null;
      recordingChunksRef.current = [];
      recordingStartedAtRef.current = Date.now();
      recordingStartedPerfRef.current = performance.now();
      stopClickedPerfRef.current = null;
      setStreamReadyMs(null);
      setFirstTextMs(null);
      setFinalizeMs(null);

      recorder.ondataavailable = (event) => {
        if (event.data.size === 0) return;
        recordingChunksRef.current.push(event.data);
        const index = recordingChunksRef.current.length - 1;
        archiveWritesRef.current = archiveWritesRef.current
          .then(() => archiveRecordingChunk(meetingId, index, event.data))
          .catch(() =>
            setPreviewError(
              "Không lưu được bản dự phòng trong trình duyệt; phiên ghi âm hiện tại vẫn tiếp tục.",
            ),
          );
      };

      recorder.onerror = () => setError("Không thể tiếp tục thu âm từ microphone.");
      recorder.onstop = () => {
        stopMeter();
        const previewDrain = previewRef.current?.stop() ?? Promise.resolve();
        onRecordingChange?.(false);
        const type = recorder.mimeType || "audio/webm";
        const extension = type.includes("ogg") ? "ogg" : "webm";
        const file = new File(
          [new Blob(recordingChunksRef.current, { type })],
          `meeting-recording-${Date.now()}.${extension}`,
          { type },
        );
        const durationSeconds = recordingStartedAtRef.current
          ? Math.max(0, (Date.now() - recordingStartedAtRef.current) / 1000)
          : recordingSeconds;
        onAudioReady?.(file, durationSeconds);
        recorderRef.current = null;
        if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
        recordingTimerRef.current = null;
        setPhase("stopping");

        void (async () => {
          try {
            setPhase("uploading");
            await Promise.all([previewDrain, api.uploadAsset(meetingId, file)]);
            previewRef.current = null;
            microphoneStream?.getTracks().forEach((track) => track.stop());
            meetingAudioStream?.getTracks().forEach((track) => track.stop());
            mixedStream?.getTracks().forEach((track) => track.stop());
            void audioContext?.close();
            microphoneStreamRef.current = null;
            meetingAudioStreamRef.current = null;
            mixedStreamRef.current = null;
            audioContextRef.current = null;
            await archiveWritesRef.current;
            await api.dispatchPipeline(meetingId);
            await clearRecordingArchive(meetingId).catch(() => {});
            await onRefresh?.();
            setPhase("complete");
          } catch (reason) {
            await archiveWritesRef.current;
            setPhase("idle");
            setError(reason instanceof Error ? reason.message : "Không thể lưu bản ghi cuộc họp.");
          } finally {
            recordingHeartbeat(meetingId, ownerRef.current, false);
            microphoneStream?.getTracks().forEach((track) => track.stop());
            meetingAudioStream?.getTracks().forEach((track) => track.stop());
            mixedStream?.getTracks().forEach((track) => track.stop());
            void audioContext?.close();
          }
        })();
      };

      previewRef.current?.cancel();
      try {
        const capabilities =
          (await capabilitiesPromiseRef.current) ?? (await api.getAiCapabilities());
        if (capabilities.realtime?.available) {
          streamConnectStartedPerfRef.current = performance.now();
          previewRef.current = await startRecordingStream(
            recorderStream,
            meetingId,
            pipelineRevision,
            setPreviewError,
            (preview) => {
              if (streamConnectStartedPerfRef.current !== null) {
                const elapsed = Math.max(
                  1,
                  Math.round(performance.now() - streamConnectStartedPerfRef.current),
                );
                setStreamReadyMs((previous) => previous ?? elapsed);
              }
              const hasText = Boolean(
                preview.text?.trim() || preview.segments?.some((segment) => segment.text?.trim()),
              );
              if (hasText && recordingStartedPerfRef.current !== null) {
                const elapsed = Math.max(
                  1,
                  Math.round(performance.now() - recordingStartedPerfRef.current),
                );
                setFirstTextMs((previous) => previous ?? elapsed);
              }
              onTranscriptPreview?.(preview);
            },
            meetingAudioStream
              ? { micStream: microphoneStream, remoteStream: meetingAudioStream }
              : undefined,
          );
        } else {
          previewRef.current = startRecordingPreview(recorderStream, meetingId, setPreviewError);
          setPreviewError(
            "Hệ thống đang nhận dạng theo từng đoạn; kết quả đầy đủ sẽ hoàn thiện sau khi dừng ghi.",
          );
        }
      } catch {
        setPreviewError("Không kết nối được luồng xem trước; âm thanh gốc vẫn được lưu đầy đủ.");
      }

      recorder.start(1500);
      startLiveMeter(recorderStream);
      ownerRef.current = crypto.randomUUID();
      recordingHeartbeat(meetingId, ownerRef.current, true);
      recordingStartedAtRef.current = Date.now();
      recordingStartedPerfRef.current = performance.now();
      recorderRef.current = recorder;
      onRecordingChange?.(true);
      setRecordingSeconds(0);
      setPhase("recording");
      recordingTimerRef.current = setInterval(() => {
        recordingHeartbeat(meetingId, ownerRef.current, true);
        if (recordingStartedAtRef.current) {
          setRecordingSeconds(Math.floor((Date.now() - recordingStartedAtRef.current) / 1000));
        }
      }, 250);
    } catch (reason) {
      stopMeter();
      microphoneStream?.getTracks().forEach((track) => track.stop());
      meetingAudioStream?.getTracks().forEach((track) => track.stop());
      mixedStream?.getTracks().forEach((track) => track.stop());
      void audioContext?.close();
      microphoneStreamRef.current = null;
      meetingAudioStreamRef.current = null;
      mixedStreamRef.current = null;
      audioContextRef.current = null;
      setPhase("idle");
      setError(reason instanceof Error ? reason.message : "Không thể bắt đầu ghi âm.");
    }
  }

  function stopRecording() {
    if (phase === "recording" && recorderRef.current?.state === "recording") {
      stopClickedPerfRef.current = performance.now();
      setPhase("stopping");
      recorderRef.current.stop();
    }
  }

  async function saveRecoveredAudio() {
    if (!recoveredAudio) return;
    if (hasActiveRecording(meetingId)) {
      setError("Phiên ghi âm khác vẫn đang chạy. Hãy dừng ở phiên đó trước khi khôi phục.");
      return;
    }
    setPhase("uploading");
    try {
      onAudioReady?.(recoveredAudio, 0);
      await api.uploadAsset(meetingId, recoveredAudio);
      await api.dispatchPipeline(meetingId);
      await clearRecordingArchive(meetingId).catch(() => {});
      setRecoveredAudio(undefined);
      setPhase("complete");
      await onRefresh?.();
    } catch {
      setPhase("idle");
      setError("Chưa lưu được bản thu khôi phục. Bạn có thể thử lại.");
    }
  }

  const isRecording = phase === "recording";
  const isBusy = phase === "requesting" || phase === "stopping" || phase === "uploading";
  const serverRecording = meetingStatus === "RECORDING" && phase === "idle";

  const busyLabel =
    phase === "requesting"
      ? "Đang xin quyền..."
      : phase === "stopping"
        ? "Đang chốt bản thu..."
        : phase === "uploading"
          ? "Đang tải lên..."
          : "Đã lưu bản ghi";

  return (
    <section className={styles.liveStudio} aria-label="Phòng ghi âm trực tiếp">
      <div className={`${styles.liveTop} ${isRecording ? styles.isRecording : ""}`}>
        <div className={styles.liveInfo}>
          <span className={styles.liveBadgeIcon} aria-hidden="true">
            {isRecording ? <Radio size={18} /> : <Mic size={18} />}
          </span>
          <div>
            <h3>
              {isRecording
                ? "Đang thu âm cuộc họp"
                : phase === "requesting"
                  ? "Đang chờ cấp quyền thiết bị"
                  : serverRecording
                    ? "Cuộc họp đang thu ở phiên khác"
                    : phase === "complete"
                      ? "Đã lưu bản ghi cuộc họp"
                      : "Sẵn sàng ghi âm"}
            </h3>
            <p>
              {phase === "requesting"
                ? "Xác nhận quyền microphone và âm thanh tab họp trong hộp thoại của trình duyệt."
                : serverRecording
                  ? "Hãy quay lại tab trình duyệt đang thu để dừng trước khi bắt đầu phiên mới."
                  : isRecording
                    ? "Bạn có thể chuyển sang tab Bản ghi để theo dõi lời thoại xuất hiện dần trong lúc thu."
                    : captureMode === "full"
                      ? "Thu đồng thời microphone của bạn và âm thanh phát ra từ cửa sổ họp."
                      : "Chỉ thu tín hiệu từ microphone cá nhân."}
            </p>
          </div>
        </div>

        <div className={styles.liveControls}>
          {isRecording && (
            <span className={styles.liveClock}>{formatRecordingTime(recordingSeconds)}</span>
          )}
          {isRecording ? (
            <button type="button" className="btn btn-signal" onClick={stopRecording}>
              <Square size={14} />
              <span>Dừng & lưu</span>
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void startRecording()}
              disabled={isBusy || phase === "complete" || serverRecording}
            >
              {isBusy ? (
                <Loader2 size={15} className="animate-spin" />
              ) : phase === "complete" ? (
                <CheckCircle2 size={15} />
              ) : (
                <Mic size={15} />
              )}
              <span>
                {isBusy
                  ? busyLabel
                  : phase === "complete"
                    ? "Đã lưu bản ghi"
                    : serverRecording
                      ? "Đang thu ở phiên khác"
                      : "Bắt đầu ghi âm"}
              </span>
            </button>
          )}
        </div>
      </div>

      {isRecording && (
        <div className={styles.meterWrap}>
          <div className={styles.meterLabel}>
            <span>Tín hiệu âm thanh đầu vào</span>
            <span className="mono-num">Đang thu</span>
          </div>
          <canvas
            ref={meterCanvasRef}
            width={560}
            height={36}
            className={styles.meterCanvas}
            aria-label="Mức tín hiệu âm thanh thực tế"
          />
        </div>
      )}

      {(isRecording ||
        phase === "stopping" ||
        phase === "uploading" ||
        phase === "complete" ||
        streamReadyMs !== null ||
        firstTextMs !== null ||
        finalizeMs !== null) && (
        <div className={styles.liveFeedCard} aria-label="Theo dõi bản ghi trực tiếp và độ trễ">
          <div className={styles.liveFeedHead}>
            <div className={styles.liveLatencyRow}>
              <span className="status-badge is-neutral mono-num">
                Mở luồng live: {streamReadyMs !== null ? `${streamReadyMs} ms` : "đang kết nối..."}
              </span>
              <span className="status-badge is-neutral mono-num">
                Chữ đầu tiên:{" "}
                {firstTextMs !== null ? `${(firstTextMs / 1000).toFixed(2)}s` : "chờ lời nói..."}
              </span>
              {(phase === "stopping" ||
                phase === "uploading" ||
                phase === "complete" ||
                finalizeMs !== null) && (
                <span className="status-badge is-neutral mono-num">
                  Chốt bản ghi sau Dừng:{" "}
                  {finalizeMs !== null ? `${(finalizeMs / 1000).toFixed(2)}s` : "đang xử lý..."}
                </span>
              )}
            </div>
            {onOpenTranscript && (livePreview?.segments?.length || isTranscriptFinalized) && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={onOpenTranscript}
              >
                Mở tab Bản ghi
              </button>
            )}
          </div>
          <div className={styles.liveFeedBody}>
            {livePreview?.segments?.length ? (
              livePreview.segments.slice(-4).map((segment, index) => {
                const hasDisplayName = Boolean(segment.speakerDisplayName);
                const knownSpeaker =
                  segment.speakerDisplayName ||
                  (segment.speakerLabel && segment.speakerLabel !== "SPEAKER_UNKNOWN"
                    ? segment.speakerLabel
                    : null);
                const scoreText =
                  hasDisplayName && typeof segment.matchScore === "number"
                    ? ` · ${Math.round(segment.matchScore * 100)}%`
                    : "";
                return (
                  <p
                    key={segment.sourceId ?? `live-${index}`}
                    className={`${styles.liveFeedLine} ${segment.isFinal === false ? styles.isInterim : ""}`}
                  >
                    <span className="mono-num">{formatRecordingTime(segment.startTime ?? 0)}</span>
                    <span
                      className={`${styles.liveSpeakerTag} ${hasDisplayName ? "" : "mono-num"} ${
                        knownSpeaker ? styles.isKnown : ""
                      }`}
                      title={
                        hasDisplayName && segment.speakerLabel
                          ? `${segment.speakerDisplayName} (${segment.speakerLabel})`
                          : undefined
                      }
                    >
                      {knownSpeaker ? `${knownSpeaker}${scoreText}` : "Đang nhận dạng..."}
                    </span>
                    <span>
                      {segment.text}
                      {segment.isFinal === false && !segment.text.trim().endsWith("...") && (
                        <span className={styles.streamingDots} aria-label="Đang sinh chữ">
                          {" ..."}
                        </span>
                      )}
                    </span>
                  </p>
                );
              })
            ) : (
              <p className={styles.liveFeedEmpty}>
                {isRecording
                  ? "Đang lắng nghe — câu thoại sẽ hiện trực tiếp tại đây ngay khi mô hình nhận dạng."
                  : "Đang hoàn tất bản ghi..."}
              </p>
            )}
          </div>
        </div>
      )}

      <div className={styles.captureModes} role="radiogroup" aria-label="Chọn nguồn âm thanh thu">
        <button
          type="button"
          role="radio"
          aria-checked={captureMode === "full"}
          className={`${styles.captureOption} ${captureMode === "full" ? styles.selected : ""}`}
          onClick={() => setCaptureMode("full")}
          disabled={phase !== "idle"}
        >
          <Monitor size={17} color={captureMode === "full" ? "var(--accent-primary)" : "var(--ink-muted)"} />
          <span>
            <strong>Microphone + âm thanh cuộc họp</strong>
            <small>Chọn cửa sổ họp trực tuyến và bật “Chia sẻ âm thanh”.</small>
          </span>
        </button>

        <button
          type="button"
          role="radio"
          aria-checked={captureMode === "microphone"}
          className={`${styles.captureOption} ${captureMode === "microphone" ? styles.selected : ""}`}
          onClick={() => setCaptureMode("microphone")}
          disabled={phase !== "idle"}
        >
          <Mic size={17} color={captureMode === "microphone" ? "var(--accent-primary)" : "var(--ink-muted)"} />
          <span>
            <strong>Chỉ microphone</strong>
            <small>Phù hợp khi họp trực tiếp tại phòng hoặc chỉ thu giọng nói gần.</small>
          </span>
        </button>
      </div>

      {recoveredAudio && phase === "idle" && (
        <div className={styles.reviewStrip} role="status">
          <div className={styles.reviewText}>
            <strong>Tìm thấy phần ghi âm bị gián đoạn trước đó</strong>
            <span>Bạn có thể lưu ngay bản thu đã lưu tạm này để tiếp tục phân tích.</span>
          </div>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => void saveRecoveredAudio()}
          >
            Khôi phục & xử lý
          </button>
        </div>
      )}

      {previewError && (
        <div className={styles.stageHint} role="status">
          <span>{previewError}</span>
        </div>
      )}

      {phase === "complete" && (
        <div className={styles.reviewStrip} role="status">
          <div className={styles.reviewText}>
            <strong>Bản ghi đã lưu thành công</strong>
            <span>Bạn có thể nghe lại ở thanh phía dưới hoặc theo dõi tiến trình tách tiếng.</span>
          </div>
        </div>
      )}

      {error && (
        <div className={styles.stageHint + " " + styles.isFailed} role="alert">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <AlertTriangle size={14} />
            {error}
          </span>
        </div>
      )}
    </section>
  );
}
