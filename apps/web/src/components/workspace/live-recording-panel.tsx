"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Mic, Monitor, Radio, Square } from "lucide-react";
import { api } from "../../features/meetings/api";

type RecordingPhase = "idle" | "recording" | "stopping" | "uploading" | "processing" | "complete";
type CaptureMode = "full" | "microphone";

function formatRecordingTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

function phaseFromMeetingStatus(status: string): RecordingPhase | null {
  if (["UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS", "EXTRACTING_LLM"].includes(status)) {
    return "processing";
  }
  if (["VERIFIED_READY", "EXPORTED"].includes(status)) return "complete";
  return null;
}

export function LiveRecordingPanel({
  meetingId,
  meetingStatus,
  onRefresh,
  onAudioReady,
}: {
  meetingId: string;
  meetingStatus: string;
  onRefresh?: () => Promise<void>;
  onAudioReady?: (file: File) => void;
}) {
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [error, setError] = useState("");
  const [captureMode, setCaptureMode] = useState<CaptureMode>("full");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const meetingAudioStreamRef = useRef<MediaStream | null>(null);
  const mixedStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const recordingChunksRef = useRef<Blob[]>([]);
  const recordingStartedAtRef = useRef<number | null>(null);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (phase === "recording" || phase === "stopping") return;
    const nextPhase = phaseFromMeetingStatus(meetingStatus);
    if (nextPhase && nextPhase !== phase) setPhase(nextPhase);
  }, [meetingStatus, phase]);

  useEffect(() => {
    return () => {
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      microphoneStreamRef.current?.getTracks().forEach((track) => track.stop());
      meetingAudioStreamRef.current?.getTracks().forEach((track) => track.stop());
      mixedStreamRef.current?.getTracks().forEach((track) => track.stop());
      void audioContextRef.current?.close();
    };
  }, []);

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
      };

      recorder.onerror = () => setError("Không thể ghi âm từ microphone.");
      recorder.onstop = () => {
        const type = recorder.mimeType || "audio/webm";
        const extension = type.includes("ogg") ? "ogg" : "webm";
        const file = new File(
          [new Blob(recordingChunksRef.current, { type })],
          `meeting-recording-${Date.now()}.${extension}`,
          { type },
        );
        // Make the just-recorded file playable immediately. Uploading it to
        // object storage and running the worker pipeline can continue in the
        // background without blocking local playback.
        onAudioReady?.(file);
        microphoneStream?.getTracks().forEach((track) => track.stop());
        meetingAudioStream?.getTracks().forEach((track) => track.stop());
        mixedStream?.getTracks().forEach((track) => track.stop());
        void audioContext?.close();
        microphoneStreamRef.current = null;
        meetingAudioStreamRef.current = null;
        mixedStreamRef.current = null;
        audioContextRef.current = null;
        recorderRef.current = null;
        if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
        recordingTimerRef.current = null;
        setPhase("stopping");

        void (async () => {
          try {
            setPhase("uploading");
            await api.uploadAsset(meetingId, file);
            setPhase("processing");
            await api.dispatchPipeline(meetingId);
            await onRefresh?.();
            setPhase("complete");
          } catch (reason) {
            setPhase("idle");
            setError(reason instanceof Error ? reason.message : "Không thể lưu bản ghi cuộc họp.");
          }
        })();
      };

      recorder.start(1500);
      recorderRef.current = recorder;
      setRecordingSeconds(0);
      setPhase("recording");
      recordingTimerRef.current = setInterval(() => {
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
      setError(reason instanceof Error ? reason.message : "Không thể bắt đầu ghi âm.");
    }
  }

  function stopRecording() {
    if (phase === "recording") recorderRef.current?.stop();
  }

  const isRecording = phase === "recording";
  const isBusy = phase === "stopping" || phase === "uploading" || phase === "processing";

  const busyLabel =
    phase === "stopping"
      ? "Đang hoàn thiện bản ghi..."
      : phase === "uploading"
        ? "Đang tải bản ghi lên..."
        : "Đã lưu · đang xử lý...";

  return (
    <section className={`live-recording-panel ${isRecording ? "is-recording" : ""}`}>
      <div className="live-recording-heading">
        <div className="live-recording-icon">
          {isRecording ? <Radio size={20} /> : <Mic size={20} />}
        </div>
        <div>
          <span className="eyebrow">Ghi âm trực tiếp</span>
          <h3>{isRecording ? "Đang ghi âm cuộc họp" : "Sẵn sàng ghi âm"}</h3>
          <p>
            {isRecording
              ? "Âm thanh được giữ trong trình duyệt. Sau khi dừng, bản ghi sẽ được tải lên để xử lý theo pipeline."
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
            <button type="button" className="button button-primary" onClick={() => void startRecording()} disabled={isBusy || phase === "complete"}>
              {isBusy ? <Loader2 size={14} className="animate-spin" /> : phase === "complete" ? <CheckCircle2 size={14} /> : <Mic size={14} />}
              {isBusy ? busyLabel : phase === "complete" ? "Đã lưu bản ghi" : "Bắt đầu ghi âm"}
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
          <span className="live-dot" /> Đang ghi âm · bản ghi đầy đủ sẽ được xử lý sau khi bạn dừng
        </div>
      )}

      {isRecording && (
        <p className="live-recording-hint">Bạn có thể chuyển sang các tab khác sau khi dừng ghi. Transcript, tóm tắt và việc cần làm sẽ xuất hiện sau khi pipeline hoàn tất.</p>
      )}

      {phase === "complete" && (
        <div className="live-recording-success">
          <CheckCircle2 size={16} /> Bản ghi đã được lưu và worker đang xử lý transcript đầy đủ.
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
