/** Hiển thị thẻ cuộc họp và trạng thái trên dashboard. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { useState, useMemo } from "react";
import type { MeetingFixture } from "../../features/meetings/model";
import { AppShell } from "../layout/app-shell";
import { useAuth } from "../../features/auth/auth-context";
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

const llmFeaturesEnabled = process.env.NEXT_PUBLIC_ENABLE_LLM_FEATURES !== "false";

/** Đổi trạng thái nội bộ thành nhãn dễ hiểu trên giao diện. */
function statusLabel(status: MeetingFixture["status"]): string {
  const labels: Record<MeetingFixture["status"], string> = {
    CREATED: "Mới tạo",
    RECORDING: "Đang ghi âm",
    UPLOADING: "Đang tải lên",
    PROCESSING_SPEECH: "Đang xử lý",
    ALIGNING_SPEAKERS: "Đang nhận diện người nói",
    TRANSCRIPT_READY: "Bản ghi đã sẵn sàng",
    EXTRACTING_LLM: "Đang lập biên bản",
    VERIFIED_READY: "Đang chờ duyệt",
    EXPORTED: "Đã hoàn tất",
    FAILED: "Có lỗi",
  };
  return labels[status];
}

/** Định dạng ngày của cuộc họp theo giao diện. */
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

/** Hiển thị thống kê và danh sách cuộc họp trên dashboard. */
export function MeetingDashboard({
  meetings,
  loading = false,
  onDelete,
}: {
  meetings: MeetingFixture[];
  loading?: boolean;
  onDelete?: (meeting: MeetingFixture) => Promise<void>;
}) {
  const { user } = useAuth();
  const [filterMode, setFilterMode] = useState<"all" | "review" | "processing" | "completed" | "failed">("all");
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
        return ["TRANSCRIPT_READY", "EXPORTED"].includes(meeting.status);
      }
      if (filterMode === "processing") {
        return ["CREATED", "RECORDING", "UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS", "EXTRACTING_LLM"].includes(meeting.status);
      }
      if (filterMode === "failed") {
        return meeting.status === "FAILED";
      }
      return true;
    });
  }, [meetings, searchQuery, filterMode]);

  const latestMeeting = useMemo(
    () => [...meetings].sort((a, b) => Date.parse(b.anchorDatetime) - Date.parse(a.anchorDatetime))[0],
    [meetings],
  );
  const latestReady = latestMeeting && ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(latestMeeting.status);

  return (
    <AppShell meetings={meetings}>
      <div className="page-shell">
        <header className="page-header">
          <div>
            <span className="eyebrow">{currentDate}</span>
            <h1>Chào bạn{user ? `, ${user.displayName}` : ""}</h1>
            <p className="page-description">
              {llmFeaturesEnabled ? "Mọi điều quan trọng sau cuộc họp đều được gom lại ở đây." : "Đang tập trung vào ASR và nhận diện người nói; các tính năng LLM tạm tắt."}
            </p>
          </div>
          <Link className="button button-primary" href={"/meetings/new" as Route}>
            <Plus size={16} /> Tạo cuộc họp
          </Link>
        </header>

        <section className="welcome-card">
          <div>
            <span className="welcome-icon"><Sparkles size={20} /></span>
            <div>
              <strong>{latestMeeting ? "Cuộc họp gần nhất của bạn" : "Bắt đầu với cuộc họp đầu tiên"}</strong>
              <h2>{latestMeeting?.title ?? "Chưa có cuộc họp nào"}</h2>
              <p>
                {latestMeeting
                  ? latestReady
                    ? latestMeeting.status === "TRANSCRIPT_READY" ? "Bản ghi đã sẵn sàng để xem lại." : "Biên bản đã sẵn sàng để xem lại và chia sẻ."
                    : `Trạng thái hiện tại: ${statusLabel(latestMeeting.status)}.`
                  : llmFeaturesEnabled ? "Tải bản ghi hoặc bắt đầu ghi âm trực tiếp để tạo biên bản." : "Tải video hoặc ghi âm để tạo bản ghi và nhận diện người nói."}
              </p>
            </div>
          </div>
          <Link
            className="button button-light"
            href={(latestMeeting ? `/meetings/${latestMeeting.id}` : "/meetings/new") as Route}
          >
            {latestMeeting ? "Mở cuộc họp" : "Tạo cuộc họp"} <ArrowRight size={14} />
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
              <strong>{llmFeaturesEnabled ? actionCount : "—"}</strong>
              <span>{llmFeaturesEnabled ? "Việc cần làm" : "Việc cần làm · tạm tắt"}</span>
            </div>
          </article>
          <article className="metric-card">
            <span className="metric-icon amber">
              <AlertTriangle size={18} />
            </span>
            <div>
              <strong>{llmFeaturesEnabled ? unresolvedCount : "—"}</strong>
              <span>{llmFeaturesEnabled ? "Điều chưa thống nhất" : "Quyết định · tạm tắt"}</span>
            </div>
          </article>
          <article className="metric-card">
            <span className="metric-icon rose">
              <UserX size={18} />
            </span>
            <div>
              <strong>{llmFeaturesEnabled ? unassignedCount : "—"}</strong>
              <span>{llmFeaturesEnabled ? "Việc chưa có người nhận" : "Hỏi đáp · tạm tắt"}</span>
            </div>
          </article>
        </section>

        <section className="content-panel">
          <div className="panel-heading">
            <div>
              <h2>Cuộc họp đã lưu</h2>
              <p>{llmFeaturesEnabled ? "Mở lại bản ghi, biên bản hoặc danh sách việc cần làm bất cứ lúc nào." : "Mở lại bản ghi và nghe từng lượt nói bất cứ lúc nào."}</p>
            </div>

            <div className="panel-controls">
              <div className="dashboard-search">
                <Search size={14} color="var(--muted)" />
                <input
                  type="text"
                  placeholder="Tìm kiếm cuộc họp..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>

              <div className="filter-control">
                <button
                  type="button"
                  className="filter-button"
                  onClick={() => setShowFilterDropdown(!showFilterDropdown)}
                >
                  <Filter size={13} />
                  {filterMode === "all" ? "Tất cả cuộc họp" : filterMode === "review" ? "Chờ duyệt" : filterMode === "processing" ? "Đang xử lý" : filterMode === "failed" ? "Có lỗi" : "Đã hoàn tất"}
                  <ChevronDown size={14} />
                </button>

                {showFilterDropdown && (
                  <div className="filter-menu">
                    {([
                      ["all", "Tất cả cuộc họp"],
                      ["review", "Đang chờ duyệt"],
                      ["processing", "Đang xử lý"],
                      ["completed", "Đã hoàn tất"],
                      ["failed", "Có lỗi"],
                    ] as const).map(([value, label]) => (
                    <button
                      type="button"
                      className={filterMode === value ? "selected" : ""}
                      key={value}
                      onClick={() => {
                        setFilterMode(value);
                        setShowFilterDropdown(false);
                      }}
                    >
                      {label}
                    </button>
                    ))}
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
                    {llmFeaturesEnabled && <span className="meeting-card-summary">
                      <span>{output.actionItems.length} việc</span>
                      <span>
                        {output.finalDecisions.length + output.unresolvedIssues.length} điều cần nhớ
                      </span>
                    </span>}
                    <span className={`status-pill ${meeting.status === "FAILED" ? "status-failed" : meeting.status === "EXPORTED" ? "status-complete" : meeting.status === "VERIFIED_READY" ? "status-review" : "status-processing"}`}>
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
                  className="button button-ghost empty-reset-button"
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
