/** Trang đăng ký / cập nhật mẫu giọng nói (Voice Enrollment) qua micro hoặc tải file audio. */
"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  LogOut,
  Mic,
  RefreshCw,
  Square,
  Trash2,
  Upload,
} from "lucide-react";
import type { VoiceProfileResponse } from "@ai-meeting/contracts";
import { useAuth } from "../../../features/auth/auth-context";
import { api } from "../../../features/meetings/api";
import { AppShell } from "../../../components/layout/app-shell";
import { BrandMark } from "../../../components/ui/BrandMark";
import styles from "./VoiceOnboarding.module.css";

const SAMPLE_PROMPTS = [
  "Xin chào mọi người, tôi là thành viên tham gia cuộc họp hôm nay và đang kiểm tra chất lượng giọng nói.",
  "Chúng ta sẽ rà soát tiến độ công việc tuần này, thống nhất kế hoạch triển khai và phân công rõ người phụ trách.",
  "Mọi quyết định quan trọng cần được ghi nhận đầy đủ mốc thời gian để cả nhóm dễ dàng theo dõi và đối chiếu lại.",
];

export default function VoiceEnrollmentPage() {
  const router = useRouter();
  const { user, isAuthenticated, isLoading, refreshUser, logout } = useAuth();

  const [profile, setProfile] = useState<VoiceProfileResponse | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [recording, setRecording] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [checkingApproval, setCheckingApproval] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login?redirect=/onboarding/voice" as Route);
    }
  }, [isLoading, isAuthenticated, router]);

  useEffect(() => {
    if (!isAuthenticated) return;
    let active = true;
    api
      .getMyVoiceProfile()
      .then((res) => {
        if (active) setProfile(res);
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setLoadingProfile(false);
      });
    return () => {
      active = false;
    };
  }, [isAuthenticated]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
      audioCtxRef.current?.close().catch(() => undefined);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const stopRecordingResources = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    audioCtxRef.current?.close().catch(() => undefined);
    audioCtxRef.current = null;
    setLevel(0);
  };

  const handleStartRecording = async () => {
    setError(null);
    setSuccessMsg(null);
    setRecordedBlob(null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const audioCtx = new AudioContext();
      audioCtxRef.current = audioCtx;
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      const tickMeter = () => {
        analyser.getByteTimeDomainData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i += 1) {
          const norm = (dataArray[i] - 128) / 128;
          sum += norm * norm;
        }
        const rms = Math.sqrt(sum / dataArray.length);
        setLevel(Math.min(100, Math.round(rms * 320)));
        rafRef.current = requestAnimationFrame(tickMeter);
      };
      rafRef.current = requestAnimationFrame(tickMeter);

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        setRecordedBlob(blob);
        setPreviewUrl(URL.createObjectURL(blob));
        stopRecordingResources();
      };

      recorder.start(250);
      setRecording(true);
      setElapsedSeconds(0);
      timerRef.current = setInterval(() => {
        setElapsedSeconds((prev) => prev + 1);
      }, 1000);
    } catch {
      stopRecordingResources();
      setError("Không thể truy cập micro. Hãy cấp quyền micro cho trình duyệt hoặc tải file âm thanh có sẵn.");
    }
  };

  const handleStopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setRecording(false);
  };

  const handleSelectFile = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    setSuccessMsg(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setRecordedBlob(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleSubmitVoice = async () => {
    if (!recordedBlob) return;
    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const saved = await api.uploadMyVoiceProfile(recordedBlob, recordedBlob.type || "audio/webm");
      setProfile(saved);
      setRecordedBlob(null);
      await refreshUser();
      setSuccessMsg("Đã lưu hồ sơ giọng nói thành công!");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xử lý mẫu giọng nói.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteVoice = async () => {
    setDeleting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await api.deleteMyVoiceProfile();
      setProfile((prev) =>
        prev ? { ...prev, enrolled: false, sampleDurationSeconds: null, updatedAt: null } : null,
      );
      await refreshUser();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa hồ sơ giọng nói.");
    } finally {
      setDeleting(false);
    }
  };

  const handleRefreshApproval = async () => {
    setCheckingApproval(true);
    try {
      const updated = await refreshUser();
      if (updated && updated.membershipStatus === "ACTIVE" && (!updated.voiceEnrollmentRequired || updated.voiceEnrollmentCompleted)) {
        router.push("/meetings" as Route);
      }
    } finally {
      setCheckingApproval(false);
    }
  };

  if (isLoading || loadingProfile || !user) {
    return (
      <div className={styles.page}>
        <div className={styles.card}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
            <span>Đang tải trạng thái hồ sơ giọng nói...</span>
          </div>
        </div>
      </div>
    );
  }

  const isPending = user.membershipStatus === "PENDING";
  const canEnterMeetings =
    !isPending && (!user.voiceEnrollmentRequired || Boolean(profile?.enrolled));

  const content = (
    <main className={canEnterMeetings ? styles.pageInShell : styles.page}>
      <div className={styles.card}>
        <div className={styles.header}>
          <div>
            {!canEnterMeetings && (
              <Link
                href={"/meetings" as Route}
                style={{ display: "inline-flex", alignItems: "center", gap: 8, marginBottom: 12 }}
              >
                <BrandMark size={24} />
                <strong>Trợ lý họp</strong>
              </Link>
            )}
            <h1>{profile?.enrolled ? "Hồ sơ giọng nói của bạn" : "Đăng ký mẫu giọng nói"}</h1>
            <p>
              {user.voiceEnrollmentRequired
                ? "Thu một đoạn giọng nói (~10 giây) để hệ thống tự động nhận diện tên bạn trong cuộc họp."
                : "Thu một đoạn giọng nói (~10 giây) để hệ thống tự động gán tên bạn trong bản ghi."}
            </p>
            <p
              style={{
                marginTop: 4,
                fontSize: "var(--text-xs)",
                color: "var(--ink-muted)",
              }}
            >
              Mẫu chỉ dùng trong nội bộ tổ chức và sẽ bị xóa vĩnh viễn nếu bạn xóa hồ sơ hoặc rời tổ chức.
            </p>
          </div>
          {!canEnterMeetings && (
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              <LogOut size={14} /> Đăng xuất
            </button>
          )}
        </div>

        {isPending && (
          <div className={styles.pendingBanner} role="status">
            <span>
              Tài khoản của bạn tại <strong>{user.organizationName}</strong>
              {user.departmentName ? ` (${user.departmentName})` : ""} đang{" "}
              <strong>chờ Quản trị viên doanh nghiệp duyệt</strong>. Bạn có thể hoàn tất thu mẫu
              giọng nói ngay bây giờ.
            </span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={handleRefreshApproval}
              disabled={checkingApproval}
            >
              <RefreshCw size={13} className={checkingApproval ? "animate-spin" : ""} />
              <span>Kiểm tra duyệt</span>
            </button>
          </div>
        )}

        {profile?.enrolled && (
          <div className={styles.statusCard}>
            <div className={styles.statusMeta}>
              <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <CheckCircle2 size={16} color="var(--status-ok)" /> Đã đăng ký hồ sơ giọng nói
              </strong>
              <span>
                Thời lượng mẫu: {profile.sampleDurationSeconds ?? "—"} giây · Sẵn sàng nhận diện tự động
              </span>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleDeleteVoice}
              disabled={deleting}
            >
              {deleting ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
              <span>Xóa & thu lại</span>
            </button>
          </div>
        )}

        {error && (
          <div className={styles.errorBox} role="alert">
            <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className={styles.statusCard} role="status">
            <span style={{ color: "var(--status-ok)", fontWeight: 600, fontSize: "var(--text-sm)" }}>
              {successMsg}
            </span>
          </div>
        )}

        <section className={styles.scriptBox}>
          <span className={styles.scriptTitle}>Văn bản mẫu (đọc rõ ràng khoảng 10–15 giây)</span>
          <ol className={styles.scriptList}>
            {SAMPLE_PROMPTS.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ol>
        </section>

        <section className={styles.recorderBox}>
          <div className={styles.recorderControls}>
            {!recording ? (
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleStartRecording}
                disabled={submitting}
              >
                <Mic size={16} />
                <span>{recordedBlob ? "Thu âm lại" : "Bắt đầu ghi âm mẫu"}</span>
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={handleStopRecording}>
                <Square size={15} />
                <span>Dừng ghi âm</span>
              </button>
            )}
            <span className={styles.timer}>
              {String(Math.floor(elapsedSeconds / 60)).padStart(2, "0")}:
              {String(elapsedSeconds % 60).padStart(2, "0")}
            </span>
            <span className="field-hint">Tối thiểu 5 giây · Nên nói ở nơi yên tĩnh</span>
          </div>

          <div className={styles.meterTrack} aria-label="Mức âm lượng micro">
            <div className={styles.meterFill} style={{ width: `${level}%` }} />
          </div>

          {previewUrl && (
            <div style={{ display: "grid", gap: "var(--space-3)" }}>
              <audio controls src={previewUrl} style={{ width: "100%" }} />
              <div style={{ display: "flex", gap: "var(--space-2)" }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleSubmitVoice}
                  disabled={submitting}
                >
                  {submitting && <Loader2 size={15} className="animate-spin" />}
                  <span>{submitting ? "Đang trích xuất giọng nói..." : "Xác nhận & Lưu mẫu giọng nói"}</span>
                </button>
              </div>
            </div>
          )}

          <div className={styles.uploadRow}>
            <span>Không có micro trên máy? Bạn có thể tải file ghi âm sẵn (WAV, WebM, MP3, M4A).</span>
            <label className="btn btn-secondary btn-sm" style={{ cursor: "pointer" }}>
              <Upload size={14} />
              <span>Chọn file âm thanh</span>
              <input
                type="file"
                accept="audio/*"
                style={{ display: "none" }}
                onChange={handleSelectFile}
                disabled={recording || submitting}
              />
            </label>
          </div>
        </section>

        <div className={styles.footer}>
          <span className="field-hint">
            Tài khoản: <strong>{user.displayName}</strong> ({user.email})
          </span>
          {!canEnterMeetings && profile?.enrolled && !isPending && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => router.push("/meetings" as Route)}
            >
              <span>Vào không gian cuộc họp</span>
              <ArrowRight size={15} />
            </button>
          )}
        </div>
      </div>
    </main>
  );

  if (canEnterMeetings) {
    return <AppShell>{content}</AppShell>;
  }
  return content;
}
