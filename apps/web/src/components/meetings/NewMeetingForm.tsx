/** Biểu mẫu tạo cuộc họp mới: tải tệp hoặc mở phòng ghi âm trực tiếp. */
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { Route } from "next";
import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  FileAudio,
  Loader2,
  Mic,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import type { DepartmentAdmin, MeetingVisibility, ProjectSummary } from "@ai-meeting/contracts";
import { useAuth } from "../../features/auth/auth-context";
import { api } from "../../features/meetings/api";
import styles from "./NewMeeting.module.css";

type MeetingSource = "upload" | "record";

const MAX_FILE_SIZE = 200 * 1024 * 1024;

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function toVietnamIso(value: string): string {
  const withSeconds = value.length === 16 ? `${value}:00` : value;
  return new Date(`${withSeconds}+07:00`).toISOString();
}

function defaultVietnamDateTime(): string {
  const now = new Date();
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  })
    .formatToParts(now)
    .reduce<Record<string, string>>((result, part) => {
      result[part.type] = part.value;
      return result;
    }, {});
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

/** Thu thập nguồn âm thanh và thông tin cơ bản để tạo cuộc họp. */
export function NewMeetingForm() {
  const router = useRouter();
  const { user } = useAuth();
  const [title, setTitle] = useState("");
  const [mode, setMode] = useState<MeetingSource>("upload");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [anchorDatetime, setAnchorDatetime] = useState(defaultVietnamDateTime);
  const [visibility, setVisibility] = useState<MeetingVisibility>("ORG_ALL");
  const [projectId, setProjectId] = useState<string>("");
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [departmentId, setDepartmentId] = useState<string>("");
  const [departments, setDepartments] = useState<DepartmentAdmin[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isOrgAdmin = user?.role === "ADMIN";
  const canCreateMeeting = user?.role === "ADMIN" || user?.role === "MANAGER";

  useEffect(() => {
    if (typeof window !== "undefined") {
      const fromUrl = new URLSearchParams(window.location.search).get("projectId");
      if (fromUrl) setProjectId(fromUrl);
    }
    let active = true;
    api
      .listProjects()
      .then((rows) => {
        if (active) setProjects(rows.filter((p) => p.status === "ACTIVE" && p.myRole !== "VIEWER"));
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (user?.departmentId && !departmentId) {
      setDepartmentId(user.departmentId);
    }
  }, [user?.departmentId, departmentId]);

  useEffect(() => {
    if (!isOrgAdmin) return;
    let active = true;
    api
      .listDepartments()
      .then((rows) => {
        if (active) setDepartments(rows);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [isOrgAdmin]);

  function acceptFile(file: File | undefined) {
    if (!file) return;
    if (!file.type.startsWith("audio/") && !file.type.startsWith("video/")) {
      setError("Vui lòng chọn tệp âm thanh hoặc video hợp lệ.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("Tệp vượt quá giới hạn 200 MB. Vui lòng chọn tệp nhỏ hơn.");
      return;
    }
    setError("");
    setSelectedFile(file);
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragActive(false);
    acceptFile(event.dataTransfer.files[0]);
  }

  async function openRealtimeMeeting() {
    if (isSubmitting) return;
    if (!title.trim()) {
      setError("Vui lòng nhập tên cuộc họp trước khi bắt đầu.");
      return;
    }
    setIsSubmitting(true);
    setError("");
    try {
      const meeting = await api.createMeeting({
        title: title.trim(),
        anchorDatetime: toVietnamIso(anchorDatetime),
        operationalMode: "REALTIME_STREAMING",
        projectId: projectId || null,
        visibility,
        departmentId: visibility === "DEPARTMENT" ? departmentId || user?.departmentId || null : null,
      });
      router.push(`/meetings/${meeting.meetingId}` as Route);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể mở phòng ghi âm.");
      setIsSubmitting(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) {
      setError("Vui lòng nhập tên cuộc họp.");
      return;
    }
    if (mode === "record") {
      await openRealtimeMeeting();
      return;
    }
    if (!selectedFile) {
      setError("Vui lòng chọn tệp video hoặc âm thanh của cuộc họp.");
      return;
    }

    setIsSubmitting(true);
    setError("");
    try {
      const meeting = await api.createMeeting({
        title: title.trim(),
        anchorDatetime: toVietnamIso(anchorDatetime),
        operationalMode: "HYBRID_AUDIT",
        projectId: projectId || null,
        visibility,
        departmentId: visibility === "DEPARTMENT" ? departmentId || user?.departmentId || null : null,
      });
      await api.uploadAsset(meeting.meetingId, selectedFile);
      await api.dispatchPipeline(meeting.meetingId);
      router.push(`/meetings/${meeting.meetingId}` as Route);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo cuộc họp.");
      setIsSubmitting(false);
    }
  }

  if (user && !canCreateMeeting) {
    return (
      <section
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--hairline)",
          borderRadius: "var(--radius-md)",
          padding: "var(--space-6)",
          display: "grid",
          gap: "var(--space-3)",
          maxWidth: 560,
        }}
        role="alert"
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <ShieldAlert size={20} color="var(--status-err)" />
          <strong>Bạn không có quyền tạo cuộc họp mới</strong>
        </div>
        <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
          Tài khoản vai trò <strong>Nhân viên</strong> chỉ có thể xem các cuộc họp được phân quyền,
          theo dõi đầu việc, hỏi đáp AI và trao đổi trong chat nội bộ. Vui lòng liên hệ{" "}
          <strong>Quản lý</strong> hoặc <strong>Admin doanh nghiệp</strong> nếu cần tạo cuộc họp mới.
        </p>
        <div>
          <Link href={"/meetings" as Route} className="btn btn-secondary btn-sm">
            <ArrowLeft size={14} />
            <span>Quay lại danh sách cuộc họp</span>
          </Link>
        </div>
      </section>
    );
  }

  return (
    <form className={styles.grid} onSubmit={handleSubmit} noValidate>
      <section className={styles.panel} aria-labelledby="step-source-heading">
        <div className={styles.panelHeading}>
          <h2 id="step-source-heading">Nguồn âm thanh cuộc họp</h2>
          <p>Chọn tải lên tệp sẵn có hoặc mở phiên ghi âm trực tiếp ngay trên trình duyệt.</p>
        </div>

        <div
          className={styles.sourceSwitch}
          role="radiogroup"
          aria-label="Phương thức đưa âm thanh vào cuộc họp"
        >
          <button
            type="button"
            role="radio"
            aria-checked={mode === "upload"}
            className={`${styles.sourceOption} ${mode === "upload" ? styles.selected : ""}`}
            onClick={() => {
              setMode("upload");
              setError("");
            }}
          >
            <span className={styles.sourceIcon} aria-hidden="true">
              <Upload size={16} />
            </span>
            <span>
              <strong>Tải video hoặc audio</strong>
              <small>Dành cho cuộc họp đã ghi hình hoặc ghi âm sẵn</small>
            </span>
          </button>

          <button
            type="button"
            role="radio"
            aria-checked={mode === "record"}
            className={`${styles.sourceOption} ${mode === "record" ? styles.selected : ""}`}
            onClick={() => {
              setMode("record");
              setError("");
            }}
          >
            <span className={styles.sourceIcon} aria-hidden="true">
              <Mic size={16} />
            </span>
            <span>
              <strong>Ghi âm trực tiếp</strong>
              <small>Thu âm ngay khi cuộc họp đang diễn ra</small>
            </span>
          </button>
        </div>

        {mode === "upload" ? (
          <>
            <label
              className={`${styles.dropzone} ${dragActive ? styles.dragActive : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
            >
              <input
                type="file"
                accept="audio/*,video/*"
                onChange={(event) => acceptFile(event.target.files?.[0])}
              />
              <span className={styles.dropIcon} aria-hidden="true">
                <Upload size={20} />
              </span>
              <strong>Kéo thả tệp vào đây hoặc bấm để chọn từ máy</strong>
              <span>Hệ thống sẽ tự tách tiếng, nhận diện người nói và lập biên bản</span>
              <small>Hỗ trợ MP4, MP3, WAV, M4A, WebM, OGG · Tối đa 200 MB</small>
            </label>

            {selectedFile && (
              <div className={styles.selectedFile}>
                <FileAudio size={18} color="var(--accent-primary)" />
                <div className={styles.selectedFileInfo}>
                  <strong>{selectedFile.name}</strong>
                  <small>{formatFileSize(selectedFile.size)} · Sẵn sàng tải lên</small>
                </div>
                <button
                  type="button"
                  className={styles.removeFileBtn}
                  onClick={() => setSelectedFile(null)}
                  aria-label="Bỏ tệp đã chọn"
                >
                  <X size={16} />
                </button>
              </div>
            )}
          </>
        ) : (
          <div className={styles.recordBox}>
            <div className={styles.recordHead}>
              <Mic size={16} color="var(--accent-signal)" />
              <span>Chuẩn bị phiên ghi âm trực tiếp</span>
            </div>
            <p>
              Sau khi mở phòng họp, bạn có thể thu microphone cá nhân hoặc kết hợp thêm âm thanh từ
              tab / cửa sổ họp trực tuyến. Toàn bộ bản ghi được lưu lại trước khi phân tích.
            </p>
            <div className={styles.recordChecklist}>
              <span>
                <Check size={13} color="var(--accent-primary)" /> Cấp quyền microphone khi trình
                duyệt yêu cầu
              </span>
              <span>
                <Check size={13} color="var(--accent-primary)" /> Bật “Chia sẻ âm thanh” nếu thu từ
                tab họp online
              </span>
            </div>
          </div>
        )}

        {error && (
          <div className={styles.errorBox} role="alert">
            <AlertTriangle size={15} style={{ flexShrink: 0 }} />
            <span>{error}</span>
          </div>
        )}
      </section>

      <aside className={styles.panel} aria-labelledby="step-info-heading">
        <div className={styles.panelHeading}>
          <h2 id="step-info-heading">Thông tin cuộc họp</h2>
          <p>Đặt tên rõ ràng để dễ tra cứu và lọc lại biên bản về sau.</p>
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="meeting-title">
            Tên cuộc họp
          </label>
          <input
            id="meeting-title"
            className="input-control"
            value={title}
            onChange={(event) => {
              setTitle(event.target.value);
              if (error) setError("");
            }}
            required
            placeholder="Ví dụ: Họp rà soát tiến độ tuần 12"
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="meeting-date">
            Thời gian bắt đầu (giờ Việt Nam)
          </label>
          <input
            id="meeting-date"
            type="datetime-local"
            className="input-control"
            value={anchorDatetime}
            onChange={(event) => setAnchorDatetime(event.target.value)}
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="meeting-project">
            Thuộc dự án (liên kết biên bản &amp; hỏi đáp toàn dự án)
          </label>
          {projects.length > 0 ? (
            <select
              id="meeting-project"
              className="input-control"
              value={projectId}
              onChange={(event) => setProjectId(event.target.value)}
            >
              <option value="">Cuộc họp lẻ (không gắn dự án)</option>
              {projects.map((proj) => (
                <option key={proj.id} value={proj.id}>
                  {proj.name}
                  {proj.code ? ` (${proj.code})` : ""}
                </option>
              ))}
            </select>
          ) : (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 8,
                padding: "8px 12px",
                borderRadius: 8,
                border: "1px dashed var(--hairline-strong)",
                fontSize: "var(--text-xs)",
                color: "var(--ink-secondary)",
              }}
            >
              <span>Chưa có dự án nào trong không gian làm việc.</span>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => router.push("/projects" as Route)}
              >
                Tạo dự án →
              </button>
            </div>
          )}
        </div>

        {projectId ? (
          <div className={styles.privacyBox}>
            <ShieldCheck size={17} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>Phạm vi truy cập theo Dự án</strong>
              <span>Cuộc họp này sẽ tự động chia sẻ với toàn bộ thành viên thuộc Dự án đã chọn.</span>
            </div>
          </div>
        ) : (
          <div className="field-group">
            <label className="field-label" htmlFor="meeting-visibility">
              Phạm vi truy cập cuộc họp
            </label>
            <select
              id="meeting-visibility"
              className="input-control"
              value={visibility}
              onChange={(event) => setVisibility(event.target.value as MeetingVisibility)}
            >
              <option value="ORG_ALL">Toàn nhóm / tổ chức (Mặc định)</option>
              {(departments.length > 0 || user?.departmentId) && (
                <option value="DEPARTMENT">Chỉ trong phòng ban</option>
              )}
              <option value="PRIVATE">Riêng tư (chỉ người tạo &amp; Quản trị viên)</option>
            </select>
          </div>
        )}

        {!projectId && visibility === "DEPARTMENT" && (
          <div className="field-group">
            <label className="field-label" htmlFor="meeting-dept">
              Phòng ban được phép xem
            </label>
            {departments.length > 0 ? (
              <select
                id="meeting-dept"
                className="input-control"
                value={departmentId}
                onChange={(event) => setDepartmentId(event.target.value)}
                required
              >
                <option value="">-- Chọn phòng ban --</option>
                {departments.map((dept) => (
                  <option key={dept.id} value={dept.id}>
                    {dept.name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                id="meeting-dept"
                className="input-control"
                value={user?.departmentName ?? "Phòng ban hiện tại"}
                readOnly
              />
            )}
          </div>
        )}

        <div className={styles.privacyBox}>
          <ShieldCheck size={17} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong>Lưu trữ nội bộ & đối chiếu nguyên bản</strong>
            <span>Tệp âm thanh gốc được giữ lại để kiểm chứng lại từng câu trong biên bản.</span>
          </div>
        </div>

        <div className={styles.actions}>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() =>
              router.push((projectId ? `/projects/${projectId}` : "/meetings") as Route)
            }
            disabled={isSubmitting}
          >
            Hủy
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={isSubmitting || !title.trim() || (mode === "upload" && !selectedFile)}
          >
            {isSubmitting ? (
              <>
                <Loader2 size={15} className="animate-spin" />
                <span>Đang khởi tạo...</span>
              </>
            ) : (
              <>
                <span>{mode === "record" ? "Mở phòng ghi âm" : "Tạo & bắt đầu xử lý"}</span>
                <ArrowRight size={15} />
              </>
            )}
          </button>
        </div>
      </aside>
    </form>
  );
}
