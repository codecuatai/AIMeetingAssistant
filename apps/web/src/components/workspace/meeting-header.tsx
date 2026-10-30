/** Hiển thị thông tin và thao tác chính của cuộc họp. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { useEffect, useState } from "react";
import { ArrowLeft, Sparkles, Check, Bookmark, CheckCircle2, Trash2 } from "lucide-react";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";

/** Định nghĩa dữ liệu meeting header props truyền giữa các thành phần. */
interface MeetingHeaderProps {
  fixture: MeetingFixture;
  speakerCount: number;
  setActiveTab: (tab: MeetingTab) => void;
  onApprove: () => Promise<void>;
  onExport: () => Promise<void>;
  onDelete: () => Promise<void>;
  isSaving: boolean;
}

/** Hiển thị metadata và nút duyệt, xuất, xóa cuộc họp. */
export function MeetingHeader({ fixture, speakerCount, setActiveTab, onApprove, onExport, onDelete, isSaving }: MeetingHeaderProps) {
  const [isApproved, setIsApproved] = useState(fixture.status === "EXPORTED");
  const [isBusy, setIsBusy] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const canReview = ["VERIFIED_READY", "EXPORTED"].includes(fixture.status);
  const isLiveMeeting = fixture.operationalMode === "REALTIME_STREAMING";

  useEffect(() => {
    setIsApproved(fixture.status === "EXPORTED");
  }, [fixture.status]);

  const formattedDate = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    dateStyle: "full",
    timeStyle: "short",
  }).format(new Date(fixture.anchorDatetime));

  /** Hiển thị thông báo ngắn về kết quả thao tác. */
  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 3000);
  };

  /** Yêu cầu xác nhận biên bản sau khi người dùng duyệt. */
  const handleApprove = async () => {
    setIsBusy(true);
    try {
      await onApprove();
      setIsApproved(true);
      showToast("Đã duyệt biên bản cuộc họp thành công!");
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể duyệt biên bản");
    } finally {
      setIsBusy(false);
    }
  };

  /** Lưu bản nháp chỉnh sửa biên bản. */
  const handleSaveDraft = async () => {
    setIsBusy(true);
    try {
      await onExport();
      showToast("Đã tải biên bản cuộc họp xuống máy!");
    } catch (reason) {
      showToast(reason instanceof Error ? reason.message : "Không thể xuất bản ghi");
    } finally {
      setIsBusy(false);
    }
  };

  /** Xóa cuộc họp sau thao tác người dùng. */
  const handleDelete = async () => {
    if (!window.confirm(`Bạn có chắc muốn xóa cuộc họp “${fixture.title}”? Dữ liệu audio, bản ghi và tóm tắt cũng sẽ bị xóa.`)) {
      return;
    }
    setIsDeleting(true);
    try {
      await onDelete();
    } catch (reason) {
      setIsDeleting(false);
      showToast(reason instanceof Error ? reason.message : "Không thể xóa cuộc họp");
    }
  };

  return (
    <>
      <header className="workspace-header">
        <div className="workspace-heading">
          <Link className="back-link" href={"/meetings" as Route}>
            <ArrowLeft size={14} /> Tất cả cuộc họp
          </Link>
          <div className="title-line">
            <h1>{fixture.title}</h1>
            {fixture.status === "TRANSCRIPT_READY" ? (
              <span className="badge badge-success"><CheckCircle2 size={13} /> Bản ghi đã sẵn sàng</span>
            ) : isApproved ? (
              <span className="badge badge-success" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                <CheckCircle2 size={13} /> Đã hoàn tất & duyệt
              </span>
            ) : isLiveMeeting && !canReview ? (
              <span className="status-pill status-review">
                <i /> {fixture.status === "RECORDING" ? "Đang ghi âm" : "Sẵn sàng ghi âm"}
              </span>
            ) : (
              <span className="status-pill status-review">
                <i /> {fixture.status === "ALIGNING_SPEAKERS" ? "Đang nhận diện người nói" : "Đang chờ bạn xem lại"}
              </span>
            )}
          </div>
          <p>
            {formattedDate} · {fixture.transcript.length} đoạn thoại · {speakerCount} người nói
          </p>
        </div>
        <div className="workspace-actions">
          {canReview && (
            <button
              className="button button-ghost"
              type="button"
              title="Tải biên bản Markdown xuống máy"
              onClick={() => void handleSaveDraft()}
              disabled={isSaving || isBusy}
            >
              <Bookmark size={14} /> Tải biên bản
            </button>
          )}
          <button
            className="button button-danger"
            type="button"
            title="Xóa cuộc họp"
            onClick={handleDelete}
            disabled={isSaving || isDeleting || isBusy}
          >
            <Trash2 size={14} /> {isDeleting ? "Đang xóa..." : "Xóa cuộc họp"}
          </button>
          {canReview && (
            <button
              className={`button ${isApproved ? "button-secondary" : "button-primary"}`}
              type="button"
              title="Xác nhận nội dung biên bản"
              onClick={() => void handleApprove()}
              disabled={isSaving || isApproved || isBusy}
            >
              <Check size={14} /> {isApproved ? "Đã duyệt" : "Duyệt biên bản"}
            </button>
          )}
        </div>
      </header>

      {toastMessage && (
        <div
          role="status"
          aria-live="polite"
          style={{
            position: "fixed",
            bottom: "80px",
            right: "24px",
            zIndex: 100,
            backgroundColor: "var(--surface)",
            color: "var(--text)",
            border: "1px solid var(--border)",
            borderRadius: "10px",
            padding: "12px 18px",
            boxShadow: "var(--shadow)",
            display: "flex",
            alignItems: "center",
            gap: "10px",
            animation: "fadeIn 0.2s ease-out",
          }}
        >
          <CheckCircle2 size={16} color="var(--success)" />
          <span style={{ fontSize: "13px", fontWeight: 600 }}>{toastMessage}</span>
        </div>
      )}

      {!isApproved && (
        <div className="review-banner">
          <span className="review-icon">
            <Sparkles size={18} />
          </span>
          <div>
            <strong>{isLiveMeeting && fixture.status === "RECORDING" ? "Đang ghi âm cuộc họp" : isLiveMeeting && !canReview ? "Cuộc họp trực tiếp đã sẵn sàng" : "Bản ghi và nội dung cuộc họp đã sẵn sàng"}</strong>
            <span>
              {isLiveMeeting && fixture.status === "RECORDING"
                ? "Chữ được cập nhật dần khi bạn nói; phần đang nhận dạng có thể thay đổi. Nhãn người nói được xác định sau khi dừng ghi."
                : isLiveMeeting && !canReview
                ? "Mở tab Ghi âm để thu âm cuộc họp. Bản ghi sẽ được cập nhật trực tiếp theo từng đoạn ASR."
                : "Hãy xem lại những điều đã thống nhất và giao người phụ trách cho các việc còn thiếu."}
            </span>
          </div>
          <button className="text-button" type="button" onClick={() => setActiveTab(isLiveMeeting && fixture.status === "RECORDING" ? "transcript" : isLiveMeeting && !canReview ? "recording" : "actions")}>
            {isLiveMeeting && fixture.status === "RECORDING" ? "Xem bản ghi →" : isLiveMeeting && !canReview ? "Mở ghi âm →" : "Xem việc cần làm →"}
          </button>
        </div>
      )}
    </>
  );
}
