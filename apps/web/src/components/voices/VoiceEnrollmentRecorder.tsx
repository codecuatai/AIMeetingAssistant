/** Khối thu âm hoặc tải lên mẫu giọng nói của nhân viên. */
"use client";

import { useEffect, useRef, useState } from "react";
import type { VoiceProfileDetail } from "@ai-meeting/contracts";
import { Loader2, Mic, Square, Upload, Volume2 } from "lucide-react";
import { encodeWavPcm16Mono, voiceApi } from "../../features/voices/api";
import styles from "./Voices.module.css";

const SAMPLE_SCRIPT =
  "Xin chào mọi người, tôi đang thu âm mẫu giọng nói của mình để hệ thống Trợ lý họp tự động nhận diện tên tôi trong các cuộc họp sắp tới. Hôm nay nhóm sẽ rà soát tiến độ và chốt các đầu việc ưu tiên.";

export function VoiceEnrollmentRecorder({
  onEnrolled,
}: {
  onEnrolled: (profile: VoiceProfileDetail) => void;
}) {
  const [recording, setRecording] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioName, setAudioName] = useState("voice-sample.wav");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [suggestedName, setSuggestedName] = useState("");
  const [department, setDepartment] = useState("");
  const [activateImmediately, setActivateImmediately] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const chunksRef = useRef<Float32Array[]>([]);
  const sampleRateRef = useRef<number>(16000);
  const timerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    return () => {
      stopMediaResources();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function stopMediaResources() {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (processorRef.current) {
      processorRef.current.disconnect();
      processorRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) track.stop();
      streamRef.current = null;
    }
  }

  async function startRecording() {
    setError(null);
    setSuccess(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      sampleRateRef.current = ctx.sampleRate;
      chunksRef.current = [];

      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      processorRef.current = processor;
      processor.onaudioprocess = (event) => {
        const data = event.inputBuffer.getChannelData(0);
        chunksRef.current.push(new Float32Array(data));
        let sum = 0;
        for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
        const rms = Math.sqrt(sum / data.length);
        setLevel(Math.min(100, Math.round(rms * 420)));
      };

      source.connect(processor);
      processor.connect(ctx.destination);

      setRecording(true);
      setElapsedSeconds(0);
      const started = Date.now();
      timerRef.current = window.setInterval(() => {
        setElapsedSeconds(Math.floor((Date.now() - started) / 1000));
      }, 250);
    } catch {
      setError("Không thể truy cập micro. Hãy cấp quyền micro hoặc chọn tải tệp âm thanh lên.");
      stopMediaResources();
    }
  }

  function stopRecording() {
    setRecording(false);
    setLevel(0);
    const totalLength = chunksRef.current.reduce((acc, item) => acc + item.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of chunksRef.current) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }
    const rate = sampleRateRef.current;
    stopMediaResources();
    if (totalLength === 0) return;

    const wavBlob = encodeWavPcm16Mono(merged, rate);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(wavBlob));
    setAudioBlob(wavBlob);
    setAudioName(`voice-sample-${Date.now()}.wav`);
  }

  function onFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    setSuccess(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
    setAudioBlob(file);
    setAudioName(file.name);
  }

  async function submitSample() {
    if (!audioBlob || submitting) return;
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      const profile = await voiceApi.enrollAudio(audioBlob, {
        suggestedName,
        department,
        activateImmediately: Boolean(activateImmediately && suggestedName.trim()),
        filename: audioName,
      });
      onEnrolled(profile);
      setSuccess(
        profile.status === "ACTIVE"
          ? `Đã tạo và kích hoạt hồ sơ giọng cho ${profile.displayName}.`
          : "Đã gửi mẫu giọng nói! Quản lý có thể nghe lại và đặt tên trong danh sách chờ duyệt.",
      );
      setAudioBlob(null);
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        setPreviewUrl(null);
      }
      setSuggestedName("");
      setDepartment("");
      setElapsedSeconds(0);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Gửi mẫu giọng nói thất bại.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className={styles.card} aria-label="Thu âm giọng mẫu mới">
      <div className={styles.cardTitle}>
        <h2>1. Thu âm giọng mẫu</h2>
        <span className="status-badge is-neutral mono-num">Khuyến nghị 8–15s</span>
      </div>

      <div className={styles.scriptBox}>
        <span className={styles.scriptLabel}>Đọc to đoạn văn bản mẫu bên dưới trong phòng yên tĩnh:</span>
        {SAMPLE_SCRIPT}
      </div>

      <div className={styles.recorderControls}>
        {!recording ? (
          <button type="button" className="btn btn-primary btn-sm" onClick={() => void startRecording()}>
            <Mic size={15} />
            <span>{audioBlob ? "Thu lại" : "Bắt đầu thu âm"}</span>
          </button>
        ) : (
          <button type="button" className="btn btn-danger btn-sm" onClick={stopRecording}>
            <Square size={14} />
            <span>Dừng thu ({elapsedSeconds}s)</span>
          </button>
        )}

        <input
          ref={fileInputRef}
          type="file"
          accept="audio/*"
          hidden
          onChange={onFileSelected}
        />
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={recording}
          onClick={() => fileInputRef.current?.click()}
        >
          <Upload size={14} />
          <span>Tải tệp âm thanh</span>
        </button>
      </div>

      <div className={styles.meterWrap}>
        <Volume2 size={15} color="var(--ink-muted)" />
        <div className={styles.meterTrack} aria-label="Mức âm lượng micro">
          <div
            className={`${styles.meterFill} ${recording ? styles.isRecording : ""}`}
            style={{ width: `${level}%` }}
          />
        </div>
        <span className="mono-num" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
          {elapsedSeconds}s
        </span>
      </div>

      {previewUrl && (
        <div className={styles.sampleRow} style={{ marginBottom: "var(--space-4)" }}>
          <audio controls src={previewUrl} />
        </div>
      )}

      <div className={styles.fieldGrid}>
        <div className={styles.field}>
          <label htmlFor="voice-suggested-name">Tên gợi ý (có thể để trống để quản lý đặt)</label>
          <input
            id="voice-suggested-name"
            type="text"
            className="input-control"
            placeholder="VD: Nguyễn Văn An"
            value={suggestedName}
            onChange={(event) => setSuggestedName(event.target.value)}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor="voice-department">Phòng ban / Chức danh (tùy chọn)</label>
          <input
            id="voice-department"
            type="text"
            className="input-control"
            placeholder="VD: Kỹ thuật · Backend"
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
          />
        </div>
        {suggestedName.trim() && (
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
            <input
              type="checkbox"
              checked={activateImmediately}
              onChange={(event) => setActivateImmediately(event.target.checked)}
            />
            <span>Kích hoạt nhận diện ngay (dành cho quản lý)</span>
          </label>
        )}
      </div>

      {error && (
        <p role="alert" className={`${styles.feedback} ${styles.err}`}>
          {error}
        </p>
      )}
      {success && (
        <p role="status" className={`${styles.feedback} ${styles.ok}`}>
          {success}
        </p>
      )}

      <button
        type="button"
        className="btn btn-primary"
        style={{ width: "100%" }}
        disabled={!audioBlob || recording || submitting}
        onClick={() => void submitSample()}
      >
        {submitting && <Loader2 size={15} className="animate-spin" />}
        <span>{submitting ? "Đang trích xuất giọng nói..." : "Gửi mẫu giọng nói"}</span>
      </button>
    </section>
  );
}
