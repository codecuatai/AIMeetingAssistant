/** Thu âm trình duyệt và gửi bản ghi để xử lý. */
"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Mic, Monitor, Radio, Square } from "lucide-react";
import { api } from "../../features/meetings/api";
import { startRecordingPreview } from "../../lib/recording-preview";
import { startRecordingStream, type RecordingStream } from "../../lib/recording-stream";
import type { ApiTranscriptPreview } from "../../lib/api-client";
import { archiveRecordingChunk, clearRecordingArchive, hasActiveRecording, recordingHeartbeat, recoverRecording } from "../../lib/recording-archive";

/** Định nghĩa dữ liệu recording phase truyền giữa các thành phần. */
type RecordingPhase = "idle" | "requesting" | "recording" | "stopping" | "uploading" | "complete";
/** Định nghĩa dữ liệu capture mode truyền giữa các thành phần. */
type CaptureMode = "full" | "microphone";

/** Định dạng thời lượng ghi âm đang chạy. */
function formatRecordingTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Ghi âm microphone và âm thanh được chia sẻ trong trình duyệt. */
export function LiveRecordingPanel({
  meetingId,
  meetingStatus,
  onRefresh,
  onAudioReady,
  onRecordingChange,
  pipelineRevision,
  onTranscriptPreview,
}: {
  meetingId: string;
  meetingStatus: string;
  onRefresh?: () => Promise<void>;
  onAudioReady?: (file: File, durationSeconds: number) => void;
  onRecordingChange?: (active: boolean) => void;
  pipelineRevision: number;
  onTranscriptPreview?: (preview: ApiTranscriptPreview) => void;
}) {
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const previewRef = useRef<RecordingStream | null>(null);
  const [recoveredAudio, setRecoveredAudio] = useState<File>();
  const archiveWritesRef = useRef<Promise<void>>(Promise.resolve());
  const [captureMode, setCaptureMode] = useState<CaptureMode>("full");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const meetingAudioStreamRef = useRef<MediaStream | null>(null);
  const mixedStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const recordingChunksRef = useRef<Blob[]>([]);
  const recordingStartedAtRef = useRef<number | null>(null);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const ownerRef = useRef("");

  useEffect(() => {
    if (meetingStatus !== "RECORDING" || phase !== "idle") return;
    let cancelled = false;
    const check = () => {
      if (hasActiveRecording(meetingId)) return;
      void recoverRecording(meetingId).then((file) => { if (!cancelled) setRecoveredAudio(file); }).catch(() => {});
    };
    check();
    const timer = setInterval(check, 2000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [meetingId, meetingStatus, phase]);

  useEffect(() => {
    return () => {
      previewRef.current?.cancel();
      recordingHeartbeat(meetingId, ownerRef.current, false);
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      microphoneStreamRef.current?.getTracks().forEach((track) => track.stop());
      meetingAudioStreamRef.current?.getTracks().forEach((track) => track.stop());
      mixedStreamRef.current?.getTracks().forEach((track) => track.stop());
      void audioContextRef.current?.close();
    };
  }, [meetingId]);

  /** Xin quyền thiết bị, tạo MediaRecorder và bắt đầu thu âm. */
  async function startRecording() {
    if (phase !== "idle") return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Trình duyệt này chưa hỗ trợ ghi âm trực tiếp.");
      return;
    }

    let microphoneStream: MediaStream | undefined;
    let meetingAudioStream: MediaStream | undefined;
    let mixedStream: MediaStream | undefined;
    let audioContext: AudioContext | undefined;
    try {
      setError("");
      // Permission prompts can take an arbitrary amount of time. Show a
      // visible intermediate state so the user does not click Start again or
      // assume that the recording action was ignored.
      setPhase("requesting");
      if (captureMode === "full") {
        if (!navigator.mediaDevices.getDisplayMedia) {
          throw new Error("Trình duyệt này chưa hỗ trợ chia sẻ âm thanh từ tab hoặc cửa sổ.");
        }
        meetingAudioStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
        if (meetingAudioStream.getAudioTracks().length === 0) {
          meetingAudioStream.getTracks().forEach((track) => track.stop());
          throw new Error("Không nhận được âm thanh. Hãy chọn đúng tab cuộc họp và bật “Chia sẻ âm thanh”.");
        }
      }
      microphoneStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          // Let the browser clean the microphone signal before it is mixed with
          // the shared meeting/tab audio. This is the only point where the
          // browser still has access to the microphone input independently.
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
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

      recorder.ondataavailable = (event) => {
        if (event.data.size === 0) return;
        recordingChunksRef.current.push(event.data);
        const index = recordingChunksRef.current.length - 1;
        archiveWritesRef.current = archiveWritesRef.current
          .then(() => archiveRecordingChunk(meetingId, index, event.data))
          .catch(() => setPreviewError("Không lưu được bản khôi phục trên trình duyệt; bản thu hiện tại vẫn tiếp tục."));
      };

      recorder.onerror = () => setError("Không thể ghi âm từ microphone.");
      recorder.onstop = () => {
        // Drain the final realtime window before dispatching the post-stop
        // pipeline. Otherwise the worker can start while the last live ASR
        // segment is still in flight and the final transcript misses it.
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
        // Make the just-recorded file playable immediately. Uploading it to
        // object storage and running the worker pipeline can continue in the
        // background without blocking local playback.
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
            // The recording tab ends when the source audio is saved and the
            // pipeline is queued. Audio preprocessing and ASR belong to the
            // separate processing tab and must not change this tab's state.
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
        const capabilities = await api.getAiCapabilities();
        if (capabilities.realtime?.available) {
          previewRef.current = await startRecordingStream(recorderStream, meetingId, pipelineRevision, setPreviewError, (preview) => {
            onTranscriptPreview?.(preview);
          });
        } else {
          previewRef.current = startRecordingPreview(recorderStream, meetingId, setPreviewError);
          setPreviewError("Đang dùng nhận dạng theo đoạn; chế độ streaming nhanh chưa khả dụng với cấu hình hiện tại.");
        }
      }
      catch { setPreviewError("Không kết nối được luồng nhận dạng trực tiếp; audio gốc vẫn được lưu."); }
      recorder.start(1500);
      ownerRef.current = crypto.randomUUID();
      recordingHeartbeat(meetingId, ownerRef.current, true);
      recordingStartedAtRef.current = Date.now();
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

  /** Dừng thu âm, tải bản ghi lên và khởi chạy xử lý. */
  function stopRecording() {
    if (phase === "recording" && recorderRef.current?.state === "recording") {
      setPhase("stopping");
      recorderRef.current.stop();
    }
  }

  async function saveRecoveredAudio() {
    if (!recoveredAudio) return;
    if (hasActiveRecording(meetingId)) {
      setError("Bản thu vẫn đang được ghi ở phiên khác. Hãy dừng ghi ở phiên đó trước khi khôi phục.");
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
      ? "Đang xin quyền ghi âm..."
      : phase === "stopping"
      ? "Đang hoàn thiện bản ghi..."
      : phase === "uploading"
        ? "Đang lưu bản ghi..."
        : "Đã lưu bản ghi";

  return (
    <section className={`live-recording-panel ${isRecording ? "is-recording" : ""}`}>
      <div className="live-recording-heading">
        <div className="live-recording-icon">
          {isRecording ? <Radio size={20} /> : <Mic size={20} />}
        </div>
        <div>
          <span className="eyebrow">Ghi âm trực tiếp</span>
          <h3>
            {isRecording
              ? "Đang ghi âm cuộc họp"
              : phase === "requesting"
                ? "Đang chuẩn bị ghi âm"
                : serverRecording
                  ? "Phiên ghi âm đang hoạt động"
                  : "Sẵn sàng ghi âm"}
          </h3>
          <p>
            {phase === "requesting"
              ? "Hãy cấp quyền microphone và âm thanh cuộc họp trong hộp thoại của trình duyệt."
              : serverRecording
                ? "Cuộc họp đang được ghi âm ở một phiên khác. Hãy quay lại phiên đó để dừng ghi âm trước khi bắt đầu lại."
              : isRecording
              ? "Nội dung xuất hiện dần khi bạn nói. Phần đang nhận dạng có thể được chỉnh lại trước khi chốt."
              : captureMode === "full"
                ? "Thu cả microphone của bạn và âm thanh từ tab/cửa sổ cuộc họp đã chia sẻ."
                : "Chỉ thu microphone của bạn."}
          </p>
        </div>
        <div className="live-recording-actions">
          {isRecording && <span className="live-recording-clock">{formatRecordingTime(recordingSeconds)}</span>}
          {isRecording ? (
            <button type="button" className="button button-danger" onClick={stopRecording}>
              <Square size={14} /> Dừng ghi âm
            </button>
          ) : (
            <button
              type="button"
              className="button button-primary"
              onClick={() => void startRecording()}
              disabled={isBusy || phase === "complete" || serverRecording}
            >
              {isBusy ? <Loader2 size={14} className="animate-spin" /> : phase === "complete" ? <CheckCircle2 size={14} /> : <Mic size={14} />}
              {isBusy
                ? busyLabel
                : phase === "complete"
                  ? "Đã lưu bản ghi"
                  : serverRecording
                    ? "Đang ghi âm ở phiên khác"
                    : "Bắt đầu ghi âm"}
            </button>
          )}
        </div>
      </div>

      <div className="capture-mode-picker" aria-label="Nguồn âm thanh cần thu">
        <button
          type="button"
          className={`capture-mode-option ${captureMode === "full" ? "selected" : ""}`}
          onClick={() => setCaptureMode("full")}
          disabled={phase !== "idle"}
        >
          <Monitor size={16} />
          <span>
            <strong>Microphone + âm thanh cuộc họp</strong>
            <small>Chọn tab/cửa sổ họp và bật “Chia sẻ âm thanh”.</small>
          </span>
        </button>
        <button
          type="button"
          className={`capture-mode-option ${captureMode === "microphone" ? "selected" : ""}`}
          onClick={() => setCaptureMode("microphone")}
          disabled={phase !== "idle"}
        >
          <Mic size={16} />
          <span>
            <strong>Chỉ microphone</strong>
            <small>Dùng khi chỉ cần thu giọng nói của bạn.</small>
          </span>
        </button>
      </div>

      {isRecording && (
        <div className="live-recording-progress" aria-live="polite">
          <Loader2 size={15} className="animate-spin" /> Đang ghi âm · bản ghi đang cập nhật
        </div>
      )}

      {isRecording && (
        <p className="live-recording-hint">Bạn có thể chuyển sang tab ASR / Bản ghi trong lúc thu. Chữ hiện ngay khi nhận dạng được; người nói được xác định sau.</p>
      )}
      {recoveredAudio && phase === "idle" && <div className="live-recording-hint">
        <p>Tìm thấy phần âm thanh đã lưu trước khi phiên ghi bị gián đoạn. Phần chưa kịp lưu có thể bị thiếu.</p>
        <button type="button" className="button button-primary" onClick={() => void saveRecoveredAudio()}>Lưu và xử lý bản thu khôi phục</button>
      </div>}
      {previewError && <p role="status" className="live-recording-hint">{previewError}</p>}

      {phase === "complete" && (
        <div className="live-recording-success">
          <CheckCircle2 size={16} /> Bản ghi đã được lưu. Bạn có thể nghe lại hoặc chuyển sang tab Xử lý âm thanh.
        </div>
      )}

      {error && (
        <p className="form-error" role="alert">
          <AlertTriangle size={14} /> {error}
        </p>
      )}
    </section>
  );
}
