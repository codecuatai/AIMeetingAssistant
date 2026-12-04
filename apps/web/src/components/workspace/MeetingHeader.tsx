/** Phần đầu workspace cuộc họp: tiêu đề, trạng thái, xuất biên bản, duyệt và xóa. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { useEffect, useState } from "react";
import { ArrowLeft, Calendar, Check, CheckCircle2, ChevronDown, Copy, Download, FileCode, FileText, FolderKanban, ListOrdered, Printer, Trash2, Users } from "lucide-react";
import type { ProjectSummary } from "@ai-meeting/contracts";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { Toast } from "../ui/Toast";
import styles from "./Workspace.module.css";

export type ExportActionKind = "markdown" | "json" | "copy" | "print";

interface MeetingHeaderProps {
  fixture: MeetingFixture;
  speakerCount: number;
  actionCount?: number;
  unassignedCount?: number;
  projects?: ProjectSummary[];
  onChangeProject?: (projectId: string | null) => Promise<void>;
  setActiveTab: (tab: MeetingTab) => void;
  onApprove: () => Promise<void>;
  onExport: (format: ExportActionKind) => Promise<void>;
  onDelete: () => Promise<void>;
  isSaving: boolean;
  canManageMeeting?: boolean;
}

/** Hiển thị metadata và các thao tác chính của cuộc họp. */
export function MeetingHeader({
  fixture,
  speakerCount,
  actionCount = 0,
  unassignedCount = 0,
  projects = [],
  onChangeProject,
  setActiveTab,
  onApprove,
  onExport,
  onDelete,
  isSaving,
  canManageMeeting = true,
}: MeetingHeaderProps) {
  const [isApproved, setIsApproved] = useState(fixture.status === "EXPORTED");
  const [isBusy, setIsBusy] = useState(false);
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [updatingProject, setUpdatingProject] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [toast, setToast] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  const canReview = ["VERIFIED_READY", "EXPORTED"].includes(fixture.status);
  const isLiveMeeting = fixture.operationalMode === "REALTIME_STREAMING";
  const hasRecordedMedia = fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA") ?? false;
  const isReadyToRecord =
    isLiveMeeting && (fixture.status === "CREATED" || fixture.status === "UPLOADING") && !hasRecordedMedia;
  const isWaitingUpload = !isLiveMeeting && fixture.status === "CREATED" && !hasRecordedMedia;
  const isProcessingPipeline =
    !canReview &&
    !isReadyToRecord &&
    !isWaitingUpload &&
    fixture.status !== "RECORDING" &&
    fixture.status !== "TRANSCRIPT_READY" &&
    fixture.status !== "FAILED";

  useEffect(() => {
    setIsApproved(fixture.status === "EXPORTED");
  }, [fixture.status]);

  const formattedDate = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    dateStyle: "long",
    timeStyle: "short",
  }).format(new Date(fixture.anchorDatetime));

  const showToast = (message: string, tone: "success" | "error" = "success") => {
    setToast({ message, tone });
    window.setTimeout(() => setToast(null), 3500);
  };

  const handleApprove = async () => {
    setIsBusy(true);
    try {
      await onApprove();
      setIsApproved(true);
      showToast("Đã duyệt biên bản cuộc họp.");
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể duyệt biên bản.", "error");
    } finally {
      setIsBusy(false);
    }
  };

  const handleExport = async (format: ExportActionKind) => {
    setExportMenuOpen(false);
    setIsBusy(true);
    try {
      await onExport(format);
      const msg =
        format === "copy"
          ? "Đã sao chép nội dung biên bản vào bộ nhớ tạm."
          : format === "json"
            ? "Đã tải tệp biên bản JSON xuống máy."
            : format === "print"
              ? "Đã mở hộp thoại in / lưu PDF."
              : "Đã tải tệp biên bản Markdown xuống máy.";
      showToast(msg);
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể xuất biên bản.", "error");
    } finally {
      setIsBusy(false);
    }
  };

  const handleProjectSelect = async (nextProjectId: string) => {
    if (!onChangeProject || updatingProject) return;
    setUpdatingProject(true);
    try {
      await onChangeProject(nextProjectId || null);
      const chosen = projects.find((p) => p.id === nextProjectId);
      showToast(chosen ? `Đã gắn cuộc họp vào dự án “${chosen.name}”.` : "Đã gỡ cuộc họp khỏi dự án.");
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể cập nhật dự án.", "error");
    } finally {
      setUpdatingProject(false);
    }
  };

  const handleConfirmDelete = async () => {
    setIsDeleting(true);
    try {
      await onDelete();
    } catch (reason) {
      setIsDeleting(false);
      setConfirmOpen(false);
      showToast(reason instanceof Error ? reason.message : "Không thể xóa cuộc họp.", "error");
    }
  };

  const statusBadge = () => {
    if (fixture.status === "TRANSCRIPT_READY") {
      return (
        <span className="status-badge is-ok">
          <CheckCircle2 size={13} /> Đã có bản ghi
        </span>
      );
    }
    if (isApproved) {
      return (
        <span className="status-badge is-ok">
          <CheckCircle2 size={13} /> Đã duyệt biên bản
        </span>
      );
    }
    if (fixture.status === "FAILED") {
      return <span className="status-badge is-err">Xử lý gặp lỗi</span>;
    }
    if (fixture.status === "RECORDING") {
      return <span className="status-badge is-err">Đang ghi âm</span>;
    }
    if (isReadyToRecord) {
      return <span className="status-badge is-neutral">Sẵn sàng ghi âm</span>;
    }
    if (isWaitingUpload) {
      return <span className="status-badge is-neutral">Chờ tải tệp</span>;
    }
    if (fixture.status === "ALIGNING_SPEAKERS") {
      return <span className="status-badge is-accent">Đang tách người nói</span>;
    }
    if (fixture.status === "EXTRACTING_LLM") {
      return <span className="status-badge is-accent">Đang tổng hợp biên bản</span>;
    }
    if (isProcessingPipeline) {
      return <span className="status-badge is-accent">Đang xử lý bản ghi</span>;
    }
    return <span className="status-badge is-warn">Chờ kiểm tra & duyệt</span>;
  };

  return (
    <>
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <Link
            className={styles.backLink}
            href={(fixture.projectId ? `/projects/${fixture.projectId}` : "/meetings") as Route}
          >
            <ArrowLeft size={14} />
            <span>{fixture.projectId ? "Quay lại không gian Dự án" : "Tất cả cuộc họp"}</span>
          </Link>

          <div className={styles.titleRow}>
            <h1 className={styles.title}>{fixture.title}</h1>
            {statusBadge()}
          </div>

          <div className={styles.metaLine}>
            <span className={styles.metaItem}>
              <Calendar size={13} />
              <span>{formattedDate}</span>
            </span>
            <span className={styles.metaItem}>
              <ListOrdered size={13} />
              <span className="mono-num">{fixture.transcript.length} đoạn thoại</span>
            </span>
            <span className={styles.metaItem}>
              <Users size={13} />
              <span className="mono-num">{speakerCount} người nói</span>
            </span>
            {canManageMeeting && onChangeProject && projects.length > 0 && (
              <label
                className={styles.metaItem}
                style={{ gap: 6, cursor: "pointer" }}
                title="Gắn hoặc chuyển cuộc họp sang một dự án"
              >
                <FolderKanban size={13} />
                <select
                  aria-label="Dự án của cuộc họp"
                  value={fixture.projectId ?? ""}
                  disabled={updatingProject}
                  onChange={(e) => void handleProjectSelect(e.target.value)}
                  style={{
                    fontSize: "var(--text-xs)",
                    padding: "2px 8px",
                    borderRadius: 6,
                    border: "1px solid var(--hairline-strong)",
                    background: "var(--surface-raised)",
                    color: "var(--ink-primary)",
                  }}
                >
                  <option value="">Chưa gắn dự án</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code ? `[${p.code}] ` : ""}{p.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        </div>

        <div className={styles.headerActions}>
          {canReview && (
            <div style={{ position: "relative" }}>
              <button
                className="btn btn-secondary btn-sm"
                type="button"
                onClick={() => setExportMenuOpen((v) => !v)}
                disabled={isSaving || isBusy}
                aria-expanded={exportMenuOpen}
                aria-haspopup="menu"
              >
                <Download size={14} />
                <span>Tải biên bản</span>
                <ChevronDown size={13} />
              </button>
              {exportMenuOpen && (
                <div
                  role="menu"
                  style={{
                    position: "absolute",
                    right: 0,
                    top: "calc(100% + 6px)",
                    minWidth: 210,
                    background: "var(--surface-raised)",
                    border: "1px solid var(--hairline-strong)",
                    borderRadius: 10,
                    boxShadow: "0 10px 28px rgba(15, 23, 42, 0.14)",
                    padding: 6,
                    zIndex: 40,
                    display: "grid",
                    gap: 2,
                  }}
                >
                  <button
                    type="button"
                    role="menuitem"
                    className="btn btn-ghost btn-sm"
                    style={{ justifyContent: "flex-start" }}
                    onClick={() => void handleExport("markdown")}
                  >
                    <FileText size={14} /> <span>Tải Markdown (.md)</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className="btn btn-ghost btn-sm"
                    style={{ justifyContent: "flex-start" }}
                    onClick={() => void handleExport("json")}
                  >
                    <FileCode size={14} /> <span>Tải dữ liệu (.json)</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className="btn btn-ghost btn-sm"
                    style={{ justifyContent: "flex-start" }}
                    onClick={() => void handleExport("copy")}
                  >
                    <Copy size={14} /> <span>Sao chép nội dung</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className="btn btn-ghost btn-sm"
                    style={{ justifyContent: "flex-start" }}
                    onClick={() => void handleExport("print")}
                  >
                    <Printer size={14} /> <span>In / Lưu PDF</span>
                  </button>
                </div>
              )}
            </div>
          )}
          {canManageMeeting && (
            <button
              className="btn btn-danger btn-sm"
              type="button"
              onClick={() => setConfirmOpen(true)}
              disabled={isSaving || isDeleting || isBusy}
            >
              <Trash2 size={14} />
              <span>Xóa</span>
            </button>
          )}
          {canManageMeeting && canReview && (
            <button
              className={`btn btn-sm ${isApproved ? "btn-secondary" : "btn-primary"}`}
              type="button"
              onClick={() => void handleApprove()}
              disabled={isSaving || isApproved || isBusy}
            >
              <Check size={14} />
              <span>{isApproved ? "Đã duyệt" : "Duyệt biên bản"}</span>
            </button>
          )}
        </div>
      </header>

      {!isApproved && fixture.status !== "FAILED" && (
        <div
          className={`${styles.reviewStrip} ${isLiveMeeting && fixture.status === "RECORDING" ? styles.isLive : ""}`}
        >
          <div className={styles.reviewText}>
            <strong>
              {fixture.status === "RECORDING"
                ? "Phiên ghi âm trực tiếp đang diễn ra"
                : isReadyToRecord
                  ? "Phòng ghi âm đã sẵn sàng"
                  : isProcessingPipeline
                    ? "Đang xử lý bản ghi cuộc họp"
                    : fixture.status === "TRANSCRIPT_READY"
                      ? "Bản ghi lời nói đã sẵn sàng"
                      : "Biên bản gợi ý đã sẵn sàng rà soát"}
            </strong>
            <span>
              {fixture.status === "RECORDING"
                ? "Lời thoại xuất hiện dần khi nói; nhãn người nói được hoàn thiện sau khi dừng ghi."
                : isReadyToRecord
                  ? "Mở mục Ghi âm để bắt đầu thu âm và theo dõi văn bản trực tiếp."
                  : isProcessingPipeline
                    ? "Hệ thống đang làm sạch âm thanh, phân tách người nói và tổng hợp biên bản đối chiếu."
                    : fixture.status === "TRANSCRIPT_READY"
                      ? "Bạn có thể rà soát bản ghi hoặc mở mục Biên bản tóm tắt để tạo nội dung tổng hợp."
                      : unassignedCount > 0
                        ? `Có ${unassignedCount} việc cần làm chưa có người phụ trách. Hãy bổ sung trước khi duyệt biên bản.`
                        : "Rà soát tóm tắt và các quyết định chính trước khi bấm Duyệt biên bản."}
            </span>
          </div>

          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() =>
              setActiveTab(
                fixture.status === "RECORDING"
                  ? "transcript"
                  : isReadyToRecord
                    ? "recording"
                    : isProcessingPipeline
                      ? fixture.status === "EXTRACTING_LLM"
                        ? "summary"
                        : "transcript"
                      : fixture.status === "TRANSCRIPT_READY"
                        ? "summary"
                        : actionCount > 0
                          ? "actions"
                          : "summary",
              )
            }
          >
            {fixture.status === "RECORDING"
              ? "Xem bản ghi"
              : isReadyToRecord
                ? "Mở ghi âm"
                : isProcessingPipeline
                  ? fixture.status === "EXTRACTING_LLM"
                    ? "Xem biên bản"
                    : "Xem tiến trình"
                  : fixture.status === "TRANSCRIPT_READY"
                    ? "Mở biên bản tóm tắt"
                    : actionCount > 0
                      ? "Kiểm tra việc cần làm"
                      : "Xem tóm tắt"}
          </button>
        </div>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="Xóa cuộc họp này?"
        description={`Cuộc họp “${fixture.title}” cùng toàn bộ âm thanh gốc, bản ghi, các nhãn người nói đã sửa và tóm tắt sẽ bị xóa vĩnh viễn.`}
        confirmLabel="Xóa vĩnh viễn"
        busy={isDeleting}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => void handleConfirmDelete()}
      />

      <Toast
        message={toast?.message ?? null}
        tone={toast?.tone ?? "success"}
        onDismiss={() => setToast(null)}
      />
    </>
  );
}
