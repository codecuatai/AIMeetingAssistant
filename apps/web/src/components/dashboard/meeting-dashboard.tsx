"use client";

import Link from "next/link";
import type { Route } from "next";
import { useState, useMemo } from "react";
import type { MeetingFixture } from "../../features/meetings/model";
import { AppShell } from "../layout/app-shell";
import {
  Plus,
  Sparkles,
  Clock,
  CheckCircle2,
  AlertTriangle,
  UserX,
  FileText,
  ChevronRight,
  ChevronDown,
  ArrowRight,
  Search,
  Filter,
  Trash2,
} from "lucide-react";

function statusLabel(status: MeetingFixture["status"]): string {
  const labels: Record<MeetingFixture["status"], string> = {
    CREATED: "Mới tạo",
    RECORDING: "Đang ghi âm",
    UPLOADING: "Đang tải lên",
    PROCESSING_SPEECH: "Đang xử lý",
    ALIGNING_SPEAKERS: "Đang nhận diện người nói",
    EXTRACTING_LLM: "Đang lập biên bản",
    VERIFIED_READY: "Đang chờ duyệt",
    EXPORTED: "Đã hoàn tất",
    FAILED: "Có lỗi",
  };
  return labels[status];
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function MeetingDashboard({
  meetings,
  loading = false,
  onDelete,
}: {
  meetings: MeetingFixture[];
  loading?: boolean;
  onDelete?: (meeting: MeetingFixture) => Promise<void>;
}) {
  const [filterMode, setFilterMode] = useState<"all" | "review" | "completed">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [showFilterDropdown, setShowFilterDropdown] = useState(false);

  const actionCount = meetings.reduce(
    (total, meeting) => total + meeting.output.executiveSummary8Groups.actionItems.length,
    0
  );
  const unresolvedCount = meetings.reduce(
    (total, meeting) => total + meeting.output.executiveSummary8Groups.unresolvedIssues.length,
    0
  );
  const unassignedCount = meetings.reduce(
    (total, meeting) =>
      total + meeting.output.executiveSummary8Groups.actionItems.filter((item) => item.isUnassigned).length,
    0
  );

  const rawDate = new Intl.DateTimeFormat("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
    timeZone: "Asia/Ho_Chi_Minh",
  }).format(new Date());
  const currentDate = rawDate.charAt(0).toUpperCase() + rawDate.slice(1);

  const filteredMeetings = useMemo(() => {
    return meetings.filter((meeting) => {
      const matchQuery =
        !searchQuery.trim() ||
        meeting.title.toLowerCase().includes(searchQuery.toLowerCase().trim());

      if (!matchQuery) return false;

      if (filterMode === "review") {
        return meeting.status === "VERIFIED_READY";
      }
      if (filterMode === "completed") {
        return meeting.status === "EXPORTED";
      }
      return true;
    });
  }, [meetings, searchQuery, filterMode]);

  return (
    <AppShell meetings={meetings}>
      <div className="page-shell">
        <header className="page-header">
          <div>
            <span className="eyebrow">{currentDate}</span>
            <h1>Chào bạn, Duy</h1>
            <p className="page-description">
              Mọi điều quan trọng sau cuộc họp đều được gom lại ở đây.
            </p>
          </div>
          <Link className="button button-primary" href={"/meetings/new" as Route}>
            <Plus size={16} /> Tạo cuộc họp
          </Link>
        </header>

        <section className="welcome-card">
          <div>
            <span className="welcome-icon">
              <Sparkles size={20} />
            </span>
            <div>
              <strong>Cuộc họp gần nhất của bạn</strong>
              <h2>{meetings[0]?.title}</h2>
              <p>Biên bản đã sẵn sàng. Bạn còn 1 việc cần giao người phụ trách.</p>
            </div>
          </div>
          <Link
            className="button button-light"
            href={`/meetings/${meetings[0]?.id ?? "mtg_sprint14_auth_hotfix"}` as Route}
          >
            Mở cuộc họp <ArrowRight size={14} />
          </Link>
        </section>

        <section className="metric-grid" aria-label="Tổng quan công việc">
          <article className="metric-card">
            <span className="metric-icon blue">
              <Clock size={18} />
            </span>
            <div>
              <strong>{meetings.length}</strong>
              <span>Cuộc họp đã lưu</span>
            </div>
          </article>
          <article className="metric-card">
            <span className="metric-icon green">
              <CheckCircle2 size={18} />
            </span>
            <div>
              <strong>{actionCount}</strong>
              <span>Việc cần làm</span>
            </div>
          </article>
          <article className="metric-card">
            <span className="metric-icon amber">
              <AlertTriangle size={18} />
            </span>
            <div>
              <strong>{unresolvedCount}</strong>
              <span>Điều chưa thống nhất</span>
            </div>
          </article>
          <article className="metric-card">
            <span className="metric-icon rose">
              <UserX size={18} />
            </span>
            <div>
              <strong>{unassignedCount}</strong>
              <span>Việc chưa có người nhận</span>
            </div>
          </article>
        </section>

        <section className="content-panel">
          <div className="panel-heading">
            <div>
              <h2>Cuộc họp đã lưu</h2>
              <p>Mở lại bản ghi, biên bản hoặc danh sách việc cần làm bất cứ lúc nào.</p>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  padding: "6px 12px",
                  borderRadius: "8px",
                  border: "1px solid var(--border)",
                  backgroundColor: "var(--surface-soft)",
                }}
              >
                <Search size={14} color="var(--muted)" />
                <input
                  type="text"
                  placeholder="Tìm kiếm cuộc họp..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  style={{
                    border: "none",
                    outline: "none",
                    background: "transparent",
                    fontSize: "12px",
                    color: "var(--text)",
                    width: "160px",
                  }}
                />
              </div>

              <div style={{ position: "relative" }}>
                <button
                  type="button"
                  className="filter-button"
                  onClick={() => setShowFilterDropdown(!showFilterDropdown)}
                >
                  <Filter size={13} />
                  {filterMode === "all"
                    ? "Tất cả cuộc họp"
                    : filterMode === "review"
                    ? "Chờ duyệt"
                    : "Đã hoàn tất"}
                  <ChevronDown size={14} />
                </button>

                {showFilterDropdown && (
                  <div
                    style={{
                      position: "absolute",
                      top: "calc(100% + 4px)",
                      right: 0,
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "10px",
                      boxShadow: "var(--shadow)",
                      zIndex: 30,
                      minWidth: "160px",
                      overflow: "hidden",
                    }}
                  >
                    <button
                      type="button"
                      style={{
                        display: "block",
                        width: "100%",
                        padding: "8px 12px",
                        textAlign: "left",
                        fontSize: "12px",
                        color: filterMode === "all" ? "var(--brand)" : "var(--text)",
                        fontWeight: filterMode === "all" ? 700 : 500,
                        backgroundColor: filterMode === "all" ? "var(--brand-soft)" : "transparent",
                      }}
                      onClick={() => {
                        setFilterMode("all");
                        setShowFilterDropdown(false);
                      }}
                    >
                      Tất cả cuộc họp
                    </button>
                    <button
                      type="button"
                      style={{
                        display: "block",
                        width: "100%",
                        padding: "8px 12px",
                        textAlign: "left",
                        fontSize: "12px",
                        color: filterMode === "review" ? "var(--brand)" : "var(--text)",
                        fontWeight: filterMode === "review" ? 700 : 500,
                        backgroundColor: filterMode === "review" ? "var(--brand-soft)" : "transparent",
                      }}
                      onClick={() => {
                        setFilterMode("review");
                        setShowFilterDropdown(false);
                      }}
                    >
                      Đang chờ duyệt
                    </button>
                    <button
                      type="button"
                      style={{
                        display: "block",
                        width: "100%",
                        padding: "8px 12px",
                        textAlign: "left",
                        fontSize: "12px",
                        color: filterMode === "completed" ? "var(--brand)" : "var(--text)",
                        fontWeight: filterMode === "completed" ? 700 : 500,
                        backgroundColor: filterMode === "completed" ? "var(--brand-soft)" : "transparent",
                      }}
                      onClick={() => {
                        setFilterMode("completed");
                        setShowFilterDropdown(false);
                      }}
                    >
                      Đã hoàn tất
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {loading && <div className="empty-state"><strong>Đang tải danh sách cuộc họp...</strong></div>}
          {!loading && <div className="meeting-list" aria-label="Danh sách cuộc họp">
            {filteredMeetings.map((meeting) => {
              const output = meeting.output.executiveSummary8Groups;
              return (
                <div className="meeting-card" key={meeting.id}>
                  <Link className="meeting-card-link" href={`/meetings/${meeting.id}` as Route}>
                    <span className="meeting-card-mark">
                      <FileText size={16} />
                    </span>
                    <span className="meeting-card-main">
                      <strong>{meeting.title}</strong>
                      <small>
                        {formatDate(meeting.anchorDatetime)} ·{" "}
                        {meeting.operationalMode === "HYBRID_AUDIT"
                          ? "Ghi âm và xem lại"
                          : "Ghi âm trực tiếp"}
                      </small>
                    </span>
                    <span className="meeting-card-summary">
                      <span>{output.actionItems.length} việc</span>
                      <span>
                        {output.finalDecisions.length + output.unresolvedIssues.length} điều cần nhớ
                      </span>
                    </span>
                    <span className="status-pill status-review">
                      <i />
                      {statusLabel(meeting.status)}
                    </span>
                    <span className="row-arrow">
                      <ChevronRight size={18} />
                    </span>
                  </Link>
                  {onDelete && (
                    <button
                      type="button"
                      className="meeting-delete-button"
                      aria-label={`Xóa cuộc họp ${meeting.title}`}
                      title="Xóa cuộc họp"
                      onClick={() => void onDelete(meeting)}
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              );
            })}

            {filteredMeetings.length === 0 && (
              <div className="empty-state">
                <FileText size={32} color="var(--faint)" />
                <strong>Không tìm thấy cuộc họp phù hợp</strong>
                <span>Thử thay đổi từ khóa tìm kiếm hoặc bỏ bộ lọc.</span>
                <button
                  type="button"
                  className="button button-ghost"
                  style={{ marginTop: "8px" }}
                  onClick={() => {
                    setSearchQuery("");
                    setFilterMode("all");
                  }}
                >
                  Xóa bộ lọc
                </button>
              </div>
            )}
          </div>}
        </section>
      </div>
    </AppShell>
  );
}
