"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Mic, Monitor, Radio, Square } from "lucide-react";
import { api } from "../../features/meetings/api";
import type { TranscriptUtterance } from "../../features/meetings/model";
import { connectMeetingStream, type MeetingStreamClient, type RealtimeEvent } from "../../lib/websocket-client";

type RecordingPhase = "idle" | "recording" | "stopping" | "processing" | "complete";
type CaptureMode = "full" | "microphone";

function formatRecordingTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

function realtimeStreamUrl(meetingId: string): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
  return `${apiBase.replace(/^http/, "ws")}/v1/meetings/${meetingId}/stream`;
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
  onTranscriptUpdate,
}: {
  meetingId: string;
  meetingStatus: string;
  onRefresh?: () => Promise<void>;
  onTranscriptUpdate?: (segments: TranscriptUtterance[], isFinal: boolean) => void;
}) {
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [liveSegmentCount, setLiveSegmentCount] = useState(0);
  const [error, setError] = useState("");
  const [captureMode, setCaptureMode] = useState<CaptureMode>("full");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const meetingAudioStreamRef = useRef<MediaStream | null>(null);
  const mixedStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const liveStreamRef = useRef<MeetingStreamClient | null>(null);
  const recordingChunksRef = useRef<Blob[]>([]);
  const recordingStartedAtRef = useRef<number | null>(null);
  const recordingSequenceRef = useRef(0);
  const recordingSendQueueRef = useRef<Promise<void>>(Promise.resolve());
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
      liveStreamRef.current?.close();
    };
  }, []);

  function handleLiveEvent(event: RealtimeEvent) {
    const eventType = String(event.eventType ?? event.type ?? "");
    const payload = event.payload as {
      text?: string;
      message?: string;
      durationSeconds?: number;
      isFinal?: boolean;
      segments?: Array<{
        sourceId?: string;
        startTime?: number;
        endTime?: number;
        speakerLabel?: string;
        text?: string;
      }>;
    } | undefined;
    if (eventType === "transcript.partial" || eventType === "transcript.finalized") {
      const isFinal = eventType === "transcript.finalized" || payload?.isFinal === true;
      const segments = (payload?.segments ?? [])
        .filter((segment) => segment.text?.trim())
        .map((segment, index) => ({
          sourceId: segment.sourceId ?? `live-${index + 1}`,
          startTime: Number(segment.startTime ?? 0),
          endTime: Number(segment.endTime ?? payload?.durationSeconds ?? 0),
          speakerLabel: segment.speakerLabel || "SPEAKER_01",
          text: segment.text?.trim() ?? "",
          isRetracted: false,
          isLive: true,
          isFinal,
        }));
      if (segments.length === 0 && payload?.text?.trim()) {
        segments.push({
          sourceId: "live-1",
          startTime: 0,
          endTime: Number(payload.durationSeconds ?? 0),
          speakerLabel: "SPEAKER_01",
          text: payload.text.trim(),
          isRetracted: false,
          isLive: true,
          isFinal,
        });
      }
      setLiveSegmentCount(segments.length);
      onTranscriptUpdate?.(segments, isFinal);
    }
    if (eventType === "realtime.error") {
      setError(payload?.message ?? "Không thể chuyển giọng nói thành chữ trực tiếp.");
    }
  }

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
      setLiveSegmentCount(0);
      onTranscriptUpdate?.([], false);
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
      const liveStream = connectMeetingStream(
        realtimeStreamUrl(meetingId),
        handleLiveEvent,
        () => setError("Kết nối realtime bị gián đoạn; bản ghi đầy đủ vẫn được lưu khi bạn dừng ghi."),
      );
      const recorder = new MediaRecorder(recorderStream);

      microphoneStreamRef.current = microphoneStream;
      meetingAudioStreamRef.current = meetingAudioStream ?? null;
      mixedStreamRef.current = mixedStream ?? null;
      audioContextRef.current = audioContext ?? null;
      liveStreamRef.current = liveStream;
      recordingChunksRef.current = [];
      recordingSequenceRef.current = 0;
      recordingSendQueueRef.current = Promise.resolve();
      recordingStartedAtRef.current = Date.now();

      recorder.ondataavailable = (event) => {
        if (event.data.size === 0) return;
        recordingChunksRef.current.push(event.data);
        const sequence = recordingSequenceRef.current++;
        const durationSeconds = recordingStartedAtRef.current
          ? (Date.now() - recordingStartedAtRef.current) / 1000
          : 0;
        recordingSendQueueRef.current = recordingSendQueueRef.current
          .then(async () => {
            liveStream.send(JSON.stringify({ type: "audio.chunk", sequence, durationSeconds }));
            liveStream.send(await event.data.arrayBuffer());
          })
          .catch(() => setError("Không thể gửi một đoạn âm thanh realtime."));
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

        void recordingSendQueueRef.current
          .then(async () => {
            liveStream.send(JSON.stringify({ type: "stream.stop" }));
            setPhase("processing");
            await api.uploadAsset(meetingId, file);
            await api.dispatchPipeline(meetingId);
            await onRefresh?.();
            setPhase("complete");
          })
          .catch((reason) => {
            setPhase("idle");
            setError(reason instanceof Error ? reason.message : "Không thể lưu bản ghi cuộc họp.");
          })
          .finally(() => {
            liveStream.close();
          });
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
      liveStreamRef.current?.close();
      microphoneStreamRef.current = null;
      meetingAudioStreamRef.current = null;
      mixedStreamRef.current = null;
      audioContextRef.current = null;
      liveStreamRef.current = null;
      setError(reason instanceof Error ? reason.message : "Không thể bắt đầu ghi âm.");
    }
  }

  function stopRecording() {
    if (phase === "recording") recorderRef.current?.stop();
  }

  const isRecording = phase === "recording";
  const isBusy = phase === "stopping" || phase === "processing";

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
              ? "Âm thanh đang được gửi liên tục. Văn bản sẽ xuất hiện ngay trong nội dung chính bên dưới."
              : captureMode === "full"
                ? "Thu cả microphone của bạn và âm thanh từ tab/cửa sổ cuộc họp đã chia sẻ."
                : "Chỉ thu microphone của bạn và xem bản ghi realtime ngay trong trang này."}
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
              {isBusy ? "Đang lưu bản ghi..." : phase === "complete" ? "Đã lưu bản ghi" : "Bắt đầu ghi âm"}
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
          <span className="live-dot" /> Đang streaming audio · cập nhật bản ghi khoảng mỗi 2–3 giây
          {liveSegmentCount > 0 && <strong>{liveSegmentCount} đoạn đang nhận diện</strong>}
        </div>
      )}

      {isRecording && (
        <p className="live-recording-hint">Mỗi câu sẽ được thêm vào bản ghi theo dạng <strong>SPEAKER_01: nội dung...</strong>. Nhãn người nói sẽ được worker hoàn thiện sau khi dừng ghi.</p>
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
