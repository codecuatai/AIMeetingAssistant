/** Phần đầu workspace cuộc họp: tiêu đề, trạng thái, xuất biên bản, duyệt và xóa. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { useEffect, useState } from "react";
import { ArrowLeft, Calendar, Check, CheckCircle2, Download, ListOrdered, Trash2, Users } from "lucide-react";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { Toast } from "../ui/Toast";
import styles from "./Workspace.module.css";

interface MeetingHeaderProps {
  fixture: MeetingFixture;
  speakerCount: number;
  setActiveTab: (tab: MeetingTab) => void;
  onApprove: () => Promise<void>;
  onExport: () => Promise<void>;
  onDelete: () => Promise<void>;
  isSaving: boolean;
}

/** Hiển thị metadata và các thao tác chính của cuộc họp. */
export function MeetingHeader({
  fixture,
  speakerCount,
  setActiveTab,
  onApprove,
  onExport,
  onDelete,
  isSaving,
}: MeetingHeaderProps) {
  const [isApproved, setIsApproved] = useState(fixture.status === "EXPORTED");
  const [isBusy, setIsBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [toast, setToast] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  const canReview = ["VERIFIED_READY", "EXPORTED"].includes(fixture.status);
  const isLiveMeeting = fixture.operationalMode === "REALTIME_STREAMING";
  const hasRecordedMedia = fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA") ?? false;
  const isReadyToRecord = isLiveMeeting && fixture.status === "UPLOADING" && !hasRecordedMedia;
  const isProcessingPipeline =
    !canReview &&
    !isReadyToRecord &&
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

  const handleExport = async () => {
    setIsBusy(true);
    try {
      await onExport();
      showToast("Đã tải tệp biên bản Markdown xuống máy.");
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể xuất biên bản.", "error");
    } finally {
      setIsBusy(false);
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
          <Link className={styles.backLink} href={"/meetings" as Route}>
            <ArrowLeft size={14} />
            <span>Tất cả cuộc họp</span>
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
          </div>
        </div>

        <div className={styles.headerActions}>
          {canReview && (
            <button
              className="btn btn-secondary btn-sm"
              type="button"
              onClick={() => void handleExport()}
              disabled={isSaving || isBusy}
            >
              <Download size={14} />
              <span>Tải biên bản</span>
            </button>
          )}
          <button
            className="btn btn-danger btn-sm"
            type="button"
            onClick={() => setConfirmOpen(true)}
            disabled={isSaving || isDeleting || isBusy}
          >
            <Trash2 size={14} />
            <span>Xóa</span>
          </button>
          {canReview && (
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
                      : "Kiểm tra các quyết định đã chốt và bổ sung người phụ trách cho việc còn thiếu."}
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
                        : "actions",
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
                    : "Kiểm tra việc cần làm"}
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
