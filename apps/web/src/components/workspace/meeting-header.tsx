"use client";

import Link from "next/link";
import type { Route } from "next";
import { useState } from "react";
import { ArrowLeft, Sparkles, Check, Bookmark, CheckCircle2 } from "lucide-react";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";

interface MeetingHeaderProps {
  fixture: MeetingFixture;
  speakerCount: number;
  setActiveTab: (tab: MeetingTab) => void;
}

export function MeetingHeader({ fixture, speakerCount, setActiveTab }: MeetingHeaderProps) {
  const [isApproved, setIsApproved] = useState(fixture.status === "EXPORTED");
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const formattedDate = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Bangkok",
    dateStyle: "full",
    timeStyle: "short",
  }).format(new Date(fixture.anchorDatetime));

  const showToast = (msg: string) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 3000);
  };

  const handleApprove = () => {
    setIsApproved(true);
    showToast("Đã duyệt biên bản cuộc họp thành công!");
  };

  const handleSaveDraft = () => {
    showToast("Đã lưu bản ghi cuộc họp vào thiết bị!");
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
            {isApproved ? (
              <span className="badge badge-success" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                <CheckCircle2 size={13} /> Đã hoàn tất & duyệt
              </span>
            ) : (
              <span className="status-pill status-review">
                <i /> Đang chờ bạn xem lại
              </span>
            )}
          </div>
          <p>
            {formattedDate} · {fixture.transcript.length} đoạn ghi âm · {speakerCount} người nói
          </p>
        </div>
        <div className="workspace-actions">
          <button
            className="button button-ghost"
            type="button"
            title="Lưu nháp vào máy"
            onClick={handleSaveDraft}
          >
            <Bookmark size={14} /> Lưu bản ghi
          </button>
          <button
            className={`button ${isApproved ? "button-secondary" : "button-primary"}`}
            type="button"
            title="Xác nhận nội dung biên bản"
            onClick={handleApprove}
          >
            <Check size={14} /> {isApproved ? "Đã duyệt" : "Duyệt biên bản"}
          </button>
        </div>
      </header>

      {toastMessage && (
        <div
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
            <strong>Bản ghi và nội dung cuộc họp đã sẵn sàng</strong>
            <span>Hãy xem lại những điều đã thống nhất và giao người phụ trách cho các việc còn thiếu.</span>
          </div>
          <button className="text-button" type="button" onClick={() => setActiveTab("actions")}>
            Xem việc cần làm →
          </button>
        </div>
      )}
    </>
  );
}
