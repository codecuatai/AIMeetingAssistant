/** Trang Danh bạ giọng nói & Hồ sơ giọng nói cá nhân: Manager tự thêm tên + mẫu giọng không cần tạo tài khoản. */
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  Check,
  CheckCircle2,
  Loader2,
  LogOut,
  Mic,
  Pencil,
  Play,
  RefreshCw,
  Square,
  Trash2,
  Upload,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import type { OrgVoiceProfile, VoiceProfileResponse } from "@ai-meeting/contracts";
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

type VoiceTab = "directory" | "self";

function qualityLabel(quality: OrgVoiceProfile["sampleQuality"]): { text: string; tone: string } {
  switch (quality) {
    case "GOOD":
      return { text: "Đạt chuẩn", tone: "is-ok" };
    case "SHORT":
      return { text: "Hơi ngắn", tone: "is-warn" };
    case "LOW_VOLUME":
      return { text: "Âm lượng nhỏ", tone: "is-warn" };
    default:
      return { text: "Chưa có mẫu", tone: "is-neutral" };
  }
}

export default function VoiceEnrollmentPage() {
  const router = useRouter();
  const { user, isAuthenticated, isLoading, refreshUser, logout } = useAuth();

  const isPending = user?.membershipStatus === "PENDING";
  const canAccessDirectory = Boolean(
    user && (user.role === "ADMIN" || user.role === "MANAGER"),
  );
  const canEnterMeetings = Boolean(
    user &&
      !isPending &&
      (!user.voiceEnrollmentRequired || user.voiceEnrollmentCompleted),
  );

  const [activeTab, setActiveTab] = useState<VoiceTab>("self");
  const tabInitializedRef = useRef(false);

  // Personal voice profile state
  const [profile, setProfile] = useState<VoiceProfileResponse | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [deletingSelf, setDeletingSelf] = useState(false);
  const [checkingApproval, setCheckingApproval] = useState(false);

  // Shared recorder state (used for whichever tab is active)
  const [recording, setRecording] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [recordedFilename, setRecordedFilename] = useState<string>("voice-sample.webm");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Voice Directory state
  const [directory, setDirectory] = useState<OrgVoiceProfile[]>([]);
  const [loadingDirectory, setLoadingDirectory] = useState(false);
  const [speakerName, setSpeakerName] = useState("");
  const [speakerNote, setSpeakerNote] = useState("");
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [playingUrl, setPlayingUrl] = useState<string | null>(null);
  const [loadingPlayId, setLoadingPlayId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const [editingNote, setEditingNote] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login?redirect=/onboarding/voice" as Route);
      return;
    }
    if (!isLoading && isAuthenticated && user?.mustChangePassword) {
      router.replace("/account/password" as Route);
    }
  }, [isLoading, isAuthenticated, user, router]);

  useEffect(() => {
    if (!user || tabInitializedRef.current) return;
    tabInitializedRef.current = true;
    setActiveTab(canEnterMeetings && canAccessDirectory ? "directory" : "self");
  }, [user, canEnterMeetings, canAccessDirectory]);

  const loadDirectory = useCallback(async () => {
    if (!canEnterMeetings || !canAccessDirectory) return;
    setLoadingDirectory(true);
    try {
      const items = await api.listVoiceDirectory();
      setDirectory(items);
    } catch {
      // ignore initial load error if user is not active yet
    } finally {
      setLoadingDirectory(false);
    }
  }, [canEnterMeetings, canAccessDirectory]);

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
    if (isAuthenticated && canEnterMeetings && canAccessDirectory) {
      void loadDirectory();
    }
  }, [isAuthenticated, canEnterMeetings, canAccessDirectory, loadDirectory]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
      audioCtxRef.current?.close().catch(() => undefined);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      if (playingUrl) URL.revokeObjectURL(playingUrl);
    };
  }, [previewUrl, playingUrl]);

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

  const resetRecordedAudio = () => {
    setRecordedBlob(null);
    setElapsedSeconds(0);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
  };

  const switchTab = (next: VoiceTab) => {
    if (recording) return;
    setActiveTab(next);
    setError(null);
    setSuccessMsg(null);
    resetRecordedAudio();
  };

  const handleStartRecording = async () => {
    setError(null);
    setSuccessMsg(null);
    resetRecordedAudio();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const audioCtx = new AudioContext();
      audioCtxRef.current = audioCtx;
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      const buffer = new Uint8Array(analyser.frequencyBinCount);
      const updateMeter = () => {
        analyser.getByteTimeDomainData(buffer);
        let sum = 0;
        for (let i = 0; i < buffer.length; i += 1) {
          const v = (buffer[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / buffer.length);
        setLevel(Math.min(100, Math.round(rms * 350)));
        rafRef.current = requestAnimationFrame(updateMeter);
      };
      updateMeter();

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType });
        setRecordedBlob(blob);
        setRecordedFilename("voice-sample.webm");
        setPreviewUrl(URL.createObjectURL(blob));
        stopRecordingResources();
      };
      recorder.start(250);
      setRecording(true);
      setElapsedSeconds(0);
      timerRef.current = setInterval(() => {
        setElapsedSeconds((prev) => {
          const next = prev + 1;
          if (next >= 30) {
            mediaRecorderRef.current?.stop();
            setRecording(false);
          }
          return next;
        });
      }, 1000);
    } catch {
      stopRecordingResources();
      setError("Không thể truy cập micro. Hãy cấp quyền micro hoặc chọn file ghi âm có sẵn bên dưới.");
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
    setRecordedFilename(file.name || "voice-sample.wav");
    setPreviewUrl(URL.createObjectURL(file));
    event.target.value = "";
  };

  const handleSubmitSelfVoice = async () => {
    if (!recordedBlob) return;
    setError(null);
    setSuccessMsg(null);
    setSubmitting(true);
    try {
      const saved = await api.uploadMyVoiceProfile(recordedBlob, recordedBlob.type || "audio/webm");
      setProfile(saved);
      await refreshUser();
      setSuccessMsg("Đã lưu mẫu giọng nói cá nhân thành công!");
      resetRecordedAudio();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đăng ký mẫu giọng nói.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteSelfVoice = async () => {
    setError(null);
    setSuccessMsg(null);
    setDeletingSelf(true);
    try {
      await api.deleteMyVoiceProfile();
      setProfile((prev) => (prev ? { ...prev, enrolled: false } : null));
      await refreshUser();
      setSuccessMsg("Đã xóa mẫu giọng nói cá nhân. Bạn có thể thu lại bất cứ lúc nào.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa mẫu giọng nói.");
    } finally {
      setDeletingSelf(false);
    }
  };

  const handleCreateDirectoryEntry = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!speakerName.trim()) {
      setError("Vui lòng nhập tên người nói (vd: Anh Minh, Chị Lan...).");
      return;
    }
    if (!recordedBlob) {
      setError("Vui lòng thu âm trực tiếp hoặc chọn file ghi âm mẫu cho người nói này.");
      return;
    }
    setError(null);
    setSuccessMsg(null);
    setSubmitting(true);
    try {
      const created = await api.createVoiceDirectoryEntry({
        displayName: speakerName.trim(),
        note: speakerNote.trim() || null,
        audio: recordedBlob,
        filename: recordedFilename,
      });
      setDirectory((prev) => [created, ...prev]);
      setSpeakerName("");
      setSpeakerNote("");
      resetRecordedAudio();
      setSuccessMsg(`Đã thêm "${created.displayName}" vào Danh bạ giọng nói. Các cuộc họp sau sẽ tự động nhận diện.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể lưu mẫu giọng nói vào danh bạ.");
    } finally {
      setSubmitting(false);
    }
  };

  const handlePlayDirectorySample = async (item: OrgVoiceProfile) => {
    if (playingId === item.id) {
      if (playingUrl) URL.revokeObjectURL(playingUrl);
      setPlayingUrl(null);
      setPlayingId(null);
      return;
    }
    setLoadingPlayId(item.id);
    setError(null);
    try {
      const blob = await api.fetchVoiceDirectorySample(item.id);
      if (playingUrl) URL.revokeObjectURL(playingUrl);
      setPlayingUrl(URL.createObjectURL(blob));
      setPlayingId(item.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể phát mẫu giọng nói.");
    } finally {
      setLoadingPlayId(null);
    }
  };

  const handleSaveDirectoryEdit = async (profileId: string) => {
    if (!editingName.trim()) return;
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await api.updateVoiceDirectoryEntry(profileId, {
        displayName: editingName.trim(),
        note: editingNote.trim() || null,
      });
      setDirectory((prev) => prev.map((item) => (item.id === profileId ? updated : item)));
      setEditingId(null);
      setSuccessMsg(`Đã cập nhật tên thành "${updated.displayName}".`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật hồ sơ giọng nói.");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteDirectoryEntry = async (item: OrgVoiceProfile) => {
    setDeletingId(item.id);
    setError(null);
    try {
      await api.deleteVoiceDirectoryEntry(item.id);
      setDirectory((prev) => prev.filter((row) => row.id !== item.id));
      if (playingId === item.id) {
        if (playingUrl) URL.revokeObjectURL(playingUrl);
        setPlayingUrl(null);
        setPlayingId(null);
      }
      setSuccessMsg(`Đã xóa "${item.displayName}" khỏi Danh bạ giọng nói.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa hồ sơ giọng nói.");
    } finally {
      setDeletingId(null);
    }
  };

  const handleRefreshApproval = async () => {
    setCheckingApproval(true);
    setError(null);
    try {
      const refreshed = await refreshUser();
      if (
        refreshed &&
        refreshed.membershipStatus === "ACTIVE" &&
        (!refreshed.voiceEnrollmentRequired || refreshed.voiceEnrollmentCompleted)
      ) {
        router.push("/meetings" as Route);
      }
    } finally {
      setCheckingApproval(false);
    }
  };

  if (isLoading || loadingProfile) {
    return (
      <div className="auth-guard-screen">
        <div className="auth-guard-card" role="status">
          <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
          <span>{canAccessDirectory ? "Đang tải danh bạ giọng nói..." : "Đang tải hồ sơ giọng nói..."}</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return null;
  }

  const effectiveTab: VoiceTab = canEnterMeetings && canAccessDirectory ? activeTab : "self";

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
            <h1>
              {!canEnterMeetings
                ? "Đăng ký mẫu giọng nói"
                : effectiveTab === "directory"
                  ? "Danh bạ giọng nói"
                  : "Giọng nói của tôi"}
            </h1>
            <p>
              {!canEnterMeetings
                ? "Thu một đoạn giọng nói (~10 giây) để hệ thống tự động nhận diện tên bạn trong cuộc họp."
                : effectiveTab === "directory"
                  ? "Lưu mẫu giọng cho đồng nghiệp, khách hàng hoặc người tham gia họp (không cần tạo tài khoản riêng) để hệ thống tự gán tên trong mọi cuộc họp."
                  : "Thu hoặc cập nhật mẫu giọng cá nhân để hệ thống tự động nhận diện tên bạn trong các cuộc họp."}
            </p>
          </div>
          {!canEnterMeetings && (
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              <LogOut size={14} /> Đăng xuất
            </button>
          )}
        </div>

        {canEnterMeetings && canAccessDirectory && (
          <div className={styles.tabBar} role="tablist" aria-label="Chế độ quản lý giọng nói">
            <button
              type="button"
              role="tab"
              aria-selected={effectiveTab === "directory"}
              className={`${styles.tabBtn} ${effectiveTab === "directory" ? styles.tabBtnActive : ""}`}
              onClick={() => switchTab("directory")}
            >
              <Users size={15} />
              <span>Danh bạ người nói ({directory.length})</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={effectiveTab === "self"}
              className={`${styles.tabBtn} ${effectiveTab === "self" ? styles.tabBtnActive : ""}`}
              onClick={() => switchTab("self")}
            >
              <Mic size={15} />
              <span>Giọng nói của tôi</span>
            </button>
          </div>
        )}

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

        {effectiveTab === "directory" ? (
          <>
            <form className={styles.recorderBox} onSubmit={handleCreateDirectoryEntry}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <UserPlus size={16} color="var(--accent-primary)" />
                <strong style={{ fontSize: "var(--text-sm)" }}>Thêm người nói mới (không cần tạo tài khoản)</strong>
              </div>

              <div className={styles.formGrid}>
                <label className={styles.fieldGroup}>
                  <span>Tên người nói *</span>
                  <input
                    type="text"
                    className="input-control"
                    placeholder="Vd: Anh Minh - Giám đốc"
                    value={speakerName}
                    onChange={(e) => setSpeakerName(e.target.value)}
                    disabled={submitting}
                    required
                  />
                </label>
                <label className={styles.fieldGroup}>
                  <span>Ghi chú / Chức danh (tùy chọn)</span>
                  <input
                    type="text"
                    className="input-control"
                    placeholder="Vd: Phòng Kinh doanh, Khách hàng..."
                    value={speakerNote}
                    onChange={(e) => setSpeakerNote(e.target.value)}
                    disabled={submitting}
                  />
                </label>
              </div>

              <div className={styles.recorderControls}>
                {!recording ? (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={handleStartRecording}
                    disabled={submitting}
                  >
                    <Mic size={15} />
                    <span>{recordedBlob ? "Thu âm lại" : "Thu âm mẫu giọng"}</span>
                  </button>
                ) : (
                  <button type="button" className="btn btn-primary btn-sm" onClick={handleStopRecording}>
                    <Square size={14} />
                    <span>Dừng ghi âm</span>
                  </button>
                )}

                <label className="btn btn-secondary btn-sm" style={{ cursor: "pointer" }}>
                  <Upload size={14} />
                  <span>Tải file ghi âm mẫu</span>
                  <input
                    type="file"
                    accept="audio/*"
                    style={{ display: "none" }}
                    onChange={handleSelectFile}
                    disabled={recording || submitting}
                  />
                </label>

                <span className={styles.timer}>
                  {String(Math.floor(elapsedSeconds / 60)).padStart(2, "0")}:
                  {String(elapsedSeconds % 60).padStart(2, "0")}
                </span>
                <span className="field-hint">Tối thiểu 5 giây · WAV, WebM, MP3, M4A</span>
              </div>

              {recording && (
                <div className={styles.meterTrack} aria-label="Mức âm lượng micro">
                  <div className={styles.meterFill} style={{ width: `${level}%` }} />
                </div>
              )}

              {previewUrl && (
                <div style={{ display: "grid", gap: "var(--space-3)" }}>
                  <audio controls src={previewUrl} style={{ width: "100%" }} />
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={submitting || recording || !speakerName.trim() || !recordedBlob}
                >
                  {submitting && <Loader2 size={15} className="animate-spin" />}
                  <span>{submitting ? "Đang trích xuất giọng nói..." : "Lưu vào Danh bạ giọng nói"}</span>
                </button>
              </div>
            </form>

            <section className={styles.directoryList} aria-label="Danh sách người nói đã lưu">
              {loadingDirectory ? (
                <div className={styles.emptyDirectory}>
                  <Loader2 size={18} className="animate-spin" style={{ margin: "0 auto" }} />
                  <span>Đang tải danh bạ...</span>
                </div>
              ) : directory.length === 0 ? (
                <div className={styles.emptyDirectory}>
                  <strong>Chưa có người nói nào trong danh bạ</strong>
                  <span>
                    Thêm tên + file ghi âm mẫu ở trên, hoặc mở bất kỳ cuộc họp nào để gán tên và bấm
                    &nbsp;&ldquo;Lưu giọng cho cuộc họp sau&rdquo;.
                  </span>
                </div>
              ) : (
                directory.map((item) => {
                  const quality = qualityLabel(item.sampleQuality);
                  const isEditing = editingId === item.id;
                  const isPlaying = playingId === item.id;
                  return (
                    <div key={item.id} className={styles.directoryItem}>
                      <div className={styles.directoryMeta}>
                        {isEditing ? (
                          <div className={styles.formGrid}>
                            <input
                              type="text"
                              className="input-control"
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              placeholder="Tên người nói"
                              disabled={savingEdit}
                            />
                            <input
                              type="text"
                              className="input-control"
                              value={editingNote}
                              onChange={(e) => setEditingNote(e.target.value)}
                              placeholder="Ghi chú (tùy chọn)"
                              disabled={savingEdit}
                            />
                          </div>
                        ) : (
                          <>
                            <strong>{item.displayName}</strong>
                            <div className={styles.directorySub}>
                              <span className={`status-badge ${quality.tone}`}>{quality.text}</span>
                              {item.sampleDurationSeconds != null && (
                                <span>{item.sampleDurationSeconds}s</span>
                              )}
                              {item.note && <span>· {item.note}</span>}
                              {item.departmentName && <span>· {item.departmentName}</span>}
                            </div>
                          </>
                        )}
                      </div>

                      <div className={styles.directoryActions}>
                        {isEditing ? (
                          <>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => void handleSaveDirectoryEdit(item.id)}
                              disabled={savingEdit || !editingName.trim()}
                            >
                              {savingEdit ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                              <span>Lưu</span>
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => setEditingId(null)}
                              disabled={savingEdit}
                              aria-label="Hủy sửa tên"
                            >
                              <X size={13} />
                            </button>
                          </>
                        ) : (
                          <>
                            {item.sampleAvailable && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => void handlePlayDirectorySample(item)}
                                disabled={loadingPlayId === item.id}
                              >
                                {loadingPlayId === item.id ? (
                                  <Loader2 size={13} className="animate-spin" />
                                ) : isPlaying ? (
                                  <Square size={13} />
                                ) : (
                                  <Play size={13} />
                                )}
                                <span>{isPlaying ? "Dừng" : "Nghe mẫu"}</span>
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => {
                                setEditingId(item.id);
                                setEditingName(item.displayName);
                                setEditingNote(item.note ?? "");
                              }}
                              aria-label={`Đổi tên ${item.displayName}`}
                            >
                              <Pencil size={13} />
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => void handleDeleteDirectoryEntry(item)}
                              disabled={deletingId === item.id}
                              aria-label={`Xóa ${item.displayName}`}
                            >
                              {deletingId === item.id ? (
                                <Loader2 size={13} className="animate-spin" />
                              ) : (
                                <Trash2 size={13} />
                              )}
                            </button>
                          </>
                        )}
                      </div>

                      {isPlaying && playingUrl && (
                        <div style={{ width: "100%", marginTop: 4 }}>
                          <audio controls autoPlay src={playingUrl} style={{ width: "100%" }} />
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </section>
          </>
        ) : (
          <>
            <div className={styles.statusCard}>
              <div className={styles.statusMeta}>
                <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  {profile?.enrolled ? (
                    <>
                      <CheckCircle2 size={16} color="var(--status-ok)" /> Đã đăng ký giọng nói của bạn
                    </>
                  ) : (
                    <>
                      <Mic size={16} color="var(--accent-primary)" />{" "}
                      {user.voiceEnrollmentRequired
                        ? "Bắt buộc thu mẫu giọng nói theo chính sách tổ chức"
                        : "Thu giọng nói cá nhân (Tùy chọn)"}
                    </>
                  )}
                </strong>
                <span>
                  {profile?.enrolled
                    ? `Thời lượng mẫu: ${profile.sampleDurationSeconds ?? "—"} giây · Sẵn sàng nhận diện tự động`
                    : "Mẫu chỉ dùng trong nội bộ tổ chức và sẽ bị xóa vĩnh viễn khi bạn xóa hồ sơ."}
                </span>
              </div>
              {profile?.enrolled && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleDeleteSelfVoice}
                  disabled={deletingSelf}
                >
                  {deletingSelf ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                  <span>Xóa & thu lại</span>
                </button>
              )}
            </div>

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
                      onClick={handleSubmitSelfVoice}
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
          </>
        )}

        {!canEnterMeetings && (
          <div className={styles.footer}>
            <span className="field-hint">
              Tài khoản: <strong>{user.displayName}</strong> ({user.email})
            </span>
            {profile?.enrolled && !isPending && (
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
        )}
      </div>
    </main>
  );

  if (canEnterMeetings) {
    return <AppShell>{content}</AppShell>;
  }
  return content;
}
