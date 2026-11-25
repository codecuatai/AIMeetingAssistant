/** Danh bạ giọng nói cho quản lý nghe mẫu, đặt tên nhân viên và kích hoạt nhận diện. */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { VoiceProfile, VoiceProfileDetail, VoiceProfileStatus } from "@ai-meeting/contracts";
import { CheckCircle2, Loader2, Plus, Search, Trash2, UserCheck } from "lucide-react";
import { voiceApi } from "../../features/voices/api";
import styles from "./Voices.module.css";

function formatDuration(seconds: number): string {
  return `${seconds.toFixed(1)}s`;
}

function ProfileCard({
  profile,
  onUpdated,
  onDeleted,
}: {
  profile: VoiceProfile;
  onUpdated: (detail: VoiceProfileDetail) => void;
  onDeleted: (profileId: string) => void;
}) {
  const [detail, setDetail] = useState<VoiceProfileDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [displayName, setDisplayName] = useState(profile.displayName ?? "");
  const [department, setDepartment] = useState(profile.department ?? "");
  const [saving, setSaving] = useState(false);
  const [uploadingSample, setUploadingSample] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const extraFileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    setDisplayName(profile.displayName ?? "");
    setDepartment(profile.department ?? "");
  }, [profile.displayName, profile.department]);

  useEffect(() => {
    let active = true;
    setLoadingDetail(true);
    voiceApi
      .getProfile(profile.profileId)
      .then((loaded) => {
        if (active) setDetail(loaded);
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setLoadingDetail(false);
      });
    return () => {
      active = false;
    };
  }, [profile.profileId, profile.sampleCount, profile.updatedAt]);

  async function saveAndMaybeActivate(targetStatus?: VoiceProfileStatus) {
    if (saving) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await voiceApi.updateProfile(profile.profileId, {
        displayName: displayName.trim() || null,
        department: department.trim() || null,
        status: targetStatus,
      });
      setDetail(updated);
      onUpdated(updated);
      setMessage(
        targetStatus === "ACTIVE"
          ? `Đã kích hoạt nhận diện tự động cho ${updated.displayName}.`
          : "Đã lưu thông tin hồ sơ.",
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không lưu được hồ sơ giọng nói.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddExtraSample(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || uploadingSample) return;
    setUploadingSample(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await voiceApi.addSample(profile.profileId, file, file.name);
      setDetail(updated);
      onUpdated(updated);
      setMessage("Đã bổ sung mẫu giọng và cập nhật vector trung tâm.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể thêm mẫu giọng.");
    } finally {
      setUploadingSample(false);
    }
  }

  async function handleDeleteSample(sampleId: string) {
    setError(null);
    setMessage(null);
    try {
      const updated = await voiceApi.deleteSample(profile.profileId, sampleId);
      setDetail(updated);
      onUpdated(updated);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể xóa đoạn mẫu này.");
    }
  }

  async function handleDeleteProfile() {
    if (deleting) return;
    if (!window.confirm(`Xóa hồ sơ giọng của "${profile.displayName || "mẫu chưa đặt tên"}"?`)) {
      return;
    }
    setDeleting(true);
    setError(null);
    try {
      await voiceApi.deleteProfile(profile.profileId);
      onDeleted(profile.profileId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể xóa hồ sơ.");
      setDeleting(false);
    }
  }

  const samples = detail?.samples ?? [];

  return (
    <article className={styles.profileCard}>
      <div className={styles.profileTop}>
        <div>
          <strong style={{ fontSize: "var(--text-base)", color: "var(--ink-primary)" }}>
            {profile.displayName || "Chưa đặt tên nhân viên"}
          </strong>
          <div className={styles.profileMeta}>
            {profile.department && <span>{profile.department}</span>}
            <span>{profile.sampleCount} mẫu thu</span>
            <span className="mono-num">Tổng {formatDuration(profile.totalDurationSeconds)}</span>
          </div>
        </div>

        <span
          className={`status-badge ${
            profile.status === "ACTIVE"
              ? "is-ok"
              : profile.status === "PENDING_REVIEW"
                ? "is-accent"
                : "is-neutral"
          }`}
        >
          {profile.status === "ACTIVE" ? (
            <>
              <CheckCircle2 size={12} />
              <span>Đang nhận diện</span>
            </>
          ) : profile.status === "PENDING_REVIEW" ? (
            <span>Chờ quản lý gán tên</span>
          ) : (
            <span>Đã lưu trữ</span>
          )}
        </span>
      </div>

      {loadingDetail && samples.length === 0 ? (
        <div className={styles.profileMeta}>
          <Loader2 size={13} className="animate-spin" />
          <span>Đang tải âm thanh mẫu...</span>
        </div>
      ) : (
        samples.map((sample, index) => (
          <div key={sample.sampleId} className={styles.sampleRow}>
            <span className="mono-num" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
              Mẫu #{samples.length - index} · {formatDuration(sample.durationSeconds)}
            </span>
            <audio controls preload="none" src={voiceApi.sampleAudioUrl(profile.profileId, sample.sampleId)} />
            {samples.length > 1 && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                title="Xóa mẫu này"
                onClick={() => void handleDeleteSample(sample.sampleId)}
              >
                <Trash2 size={12} />
              </button>
            )}
          </div>
        ))
      )}

      <div className={styles.editRow}>
        <div className={styles.field}>
          <label htmlFor={`name-${profile.profileId}`}>Tên nhân viên hiển thị trong cuộc họp</label>
          <input
            id={`name-${profile.profileId}`}
            type="text"
            className="input-control"
            placeholder="Nhập họ tên nhân viên..."
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor={`dept-${profile.profileId}`}>Phòng ban / Vai trò</label>
          <input
            id={`dept-${profile.profileId}`}
            type="text"
            className="input-control"
            placeholder="VD: Sản phẩm"
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
          />
        </div>
      </div>

      {error && (
        <p role="alert" className={`${styles.feedback} ${styles.err}`}>
          {error}
        </p>
      )}
      {message && (
        <p role="status" className={`${styles.feedback} ${styles.ok}`}>
          {message}
        </p>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)", justifyContent: "space-between" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
          {profile.status !== "ACTIVE" ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={saving || !displayName.trim()}
              onClick={() => void saveAndMaybeActivate("ACTIVE")}
            >
              <UserCheck size={14} />
              <span>{saving ? "Đang lưu..." : "Gán tên & Kích hoạt"}</span>
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={saving || !displayName.trim()}
              onClick={() => void saveAndMaybeActivate()}
            >
              <span>{saving ? "Đang lưu..." : "Lưu thay đổi"}</span>
            </button>
          )}

          <input
            ref={extraFileRef}
            type="file"
            accept="audio/*"
            hidden
            onChange={(event) => void handleAddExtraSample(event)}
          />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={uploadingSample}
            onClick={() => extraFileRef.current?.click()}
          >
            <Plus size={13} />
            <span>{uploadingSample ? "Đang xử lý..." : "Thêm mẫu"}</span>
          </button>
        </div>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={deleting}
          onClick={() => void handleDeleteProfile()}
          style={{ color: "var(--status-err)" }}
        >
          <Trash2 size={13} />
          <span>Xóa</span>
        </button>
      </div>
    </article>
  );
}

export function VoiceDirectoryPanel({
  refreshSignal,
}: {
  refreshSignal: number;
}) {
  const [activeTab, setActiveTab] = useState<VoiceProfileStatus>("PENDING_REVIEW");
  const [search, setSearch] = useState("");
  const [profiles, setProfiles] = useState<VoiceProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fetchProfiles = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const response = await voiceApi.listProfiles({ search });
      setProfiles(response.items);
    } catch (reason) {
      setLoadError(reason instanceof Error ? reason.message : "Không tải được danh bạ giọng nói.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    void fetchProfiles();
  }, [fetchProfiles, refreshSignal]);

  const pendingCount = profiles.filter((p) => p.status === "PENDING_REVIEW").length;
  const activeCount = profiles.filter((p) => p.status === "ACTIVE").length;
  const visible = profiles.filter((p) => p.status === activeTab);

  return (
    <section className={styles.card} aria-label="Quản lý danh bạ giọng nói nhân viên">
      <div className={styles.cardTitle}>
        <h2>2. Quản lý gán tên & Danh bạ giọng nói</h2>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void fetchProfiles()}>
          Làm mới
        </button>
      </div>

      <div className={styles.tabs}>
        <div className={styles.tabButtons} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "PENDING_REVIEW"}
            className={`${styles.tabBtn} ${activeTab === "PENDING_REVIEW" ? styles.active : ""}`}
            onClick={() => setActiveTab("PENDING_REVIEW")}
          >
            <span>Chờ gán tên</span>
            <span className="status-badge is-neutral mono-num">{pendingCount}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "ACTIVE"}
            className={`${styles.tabBtn} ${activeTab === "ACTIVE" ? styles.active : ""}`}
            onClick={() => setActiveTab("ACTIVE")}
          >
            <span>Đã kích hoạt</span>
            <span className="status-badge is-ok mono-num">{activeCount}</span>
          </button>
        </div>

        <div style={{ position: "relative", minWidth: 210 }}>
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
          />
          <input
            type="search"
            className="input-control"
            placeholder="Tìm theo tên, phòng ban..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            style={{ minHeight: 34, paddingLeft: 30 }}
          />
        </div>
      </div>

      {loadError && (
        <p role="alert" className={`${styles.feedback} ${styles.err}`}>
          {loadError}
        </p>
      )}

      {loading && profiles.length === 0 ? (
        <div className={styles.emptyState}>
          <Loader2 size={20} className="animate-spin" />
          <p style={{ margin: "8px 0 0" }}>Đang tải danh bạ giọng nói...</p>
        </div>
      ) : visible.length === 0 ? (
        <div className={styles.emptyState}>
          {activeTab === "PENDING_REVIEW"
            ? "Hiện chưa có mẫu giọng nào đang chờ duyệt. Nhân viên có thể thu âm ở cột bên trái."
            : "Chưa có nhân viên nào được kích hoạt nhận diện tự động."}
        </div>
      ) : (
        <div className={styles.profileList}>
          {visible.map((profile) => (
            <ProfileCard
              key={profile.profileId}
              profile={profile}
              onUpdated={(updated) => {
                setProfiles((prev) =>
                  prev.map((item) => (item.profileId === updated.profileId ? updated : item)),
                );
                if (updated.status === "ACTIVE" && activeTab === "PENDING_REVIEW") {
                  setActiveTab("ACTIVE");
                }
              }}
              onDeleted={(deletedId) => {
                setProfiles((prev) => prev.filter((item) => item.profileId !== deletedId));
              }}
            />
          ))}
        </div>
      )}
    </section>
  );
}
