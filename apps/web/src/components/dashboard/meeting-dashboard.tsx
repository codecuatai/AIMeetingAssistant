/** Trang tổng quan cuộc họp: thống kê nhanh, lọc trạng thái và danh sách biên bản. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { useEffect, useMemo, useState } from "react";
import { Briefcase, ChevronRight, FileText, Plus, Search, Trash2 } from "lucide-react";
import type { ProjectSummary } from "@ai-meeting/contracts";
import { getMeetingStatusMeta, type MeetingFixture } from "../../features/meetings/model";
import { api } from "../../features/meetings/api";
import { useAuth } from "../../features/auth/auth-context";
import { AppShell } from "../layout/app-shell";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import styles from "./Dashboard.module.css";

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

type FilterMode = "all" | "review" | "processing" | "completed" | "failed";

const filterOptions: Array<{ value: FilterMode; label: string }> = [
  { value: "all", label: "Tất cả" },
  { value: "review", label: "Chờ duyệt" },
  { value: "processing", label: "Đang xử lý" },
  { value: "completed", label: "Hoàn tất" },
  { value: "failed", label: "Có lỗi" },
];

/** Bảng tổng quan các cuộc họp và hành động nhanh. */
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
  const canManageMeetings = user?.role === "ADMIN" || user?.role === "MANAGER";
  const [filterMode, setFilterMode] = useState<FilterMode>("all");
  const [projectFilter, setProjectFilter] = useState<string>("");
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [pendingDelete, setPendingDelete] = useState<MeetingFixture | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .listProjects()
      .then((rows) => {
        if (active) setProjects(rows);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const projectMap = useMemo(
    () => new Map(projects.map((p) => [p.id, p])),
    [projects],
  );

  const actionCount = meetings.reduce(
    (sum, item) => sum + item.output.executiveSummary8Groups.actionItems.length,
    0,
  );
  const unresolvedCount = meetings.reduce(
    (sum, item) => sum + item.output.executiveSummary8Groups.unresolvedIssues.length,
    0,
  );
  const unassignedCount = meetings.reduce(
    (sum, item) =>
      sum + item.output.executiveSummary8Groups.actionItems.filter((task) => task.isUnassigned).length,
    0,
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
    const q = searchQuery.trim().toLowerCase();
    return meetings.filter((meeting) => {
      if (q && !meeting.title.toLowerCase().includes(q)) return false;
      if (projectFilter === "__none__" && meeting.projectId) return false;
      if (projectFilter && projectFilter !== "__none__" && meeting.projectId !== projectFilter) {
        return false;
      }
      if (filterMode === "review") return meeting.status === "VERIFIED_READY";
      if (filterMode === "completed") {
        return ["TRANSCRIPT_READY", "EXPORTED"].includes(meeting.status);
      }
      if (filterMode === "processing") {
        return [
          "CREATED",
          "RECORDING",
          "UPLOADING",
          "PROCESSING_SPEECH",
          "ALIGNING_SPEAKERS",
          "EXTRACTING_LLM",
        ].includes(meeting.status);
      }
      if (filterMode === "failed") return meeting.status === "FAILED";
      return true;
    });
  }, [meetings, searchQuery, filterMode, projectFilter]);

  const confirmDelete = async () => {
    if (!pendingDelete || !onDelete || deleting) return;
    setDeleting(true);
    try {
      await onDelete(pendingDelete);
      setPendingDelete(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <AppShell meetings={meetings}>
      <div className={styles.container}>
        <header className={styles.header}>
          <div>
            <span className={styles.dateLine}>{currentDate}</span>
            <h1 className={styles.title}>Tất cả cuộc họp</h1>
            <p className={styles.subtitle}>
              Tổng hợp toàn bộ cuộc họp xuyên suốt các dự án và các cuộc họp lẻ chưa gắn dự án.
            </p>
          </div>
          {canManageMeetings && (
            <Link className="btn btn-primary" href={"/meetings/new" as Route}>
              <Plus size={16} />
              <span>Tạo cuộc họp</span>
            </Link>
          )}
        </header>

        <section className={styles.statStrip} aria-label="Tổng hợp số liệu">
          <div className={styles.statCell}>
            <span className={styles.statLabel}>Cuộc họp đã lưu</span>
            <strong className={styles.statValue}>{loading ? "—" : meetings.length}</strong>
          </div>
          <div className={styles.statCell}>
            <span className={styles.statLabel}>Việc cần làm</span>
            <strong className={styles.statValue}>{loading ? "—" : actionCount}</strong>
          </div>
          <div className={styles.statCell}>
            <span className={styles.statLabel}>Vấn đề chưa chốt</span>
            <strong className={`${styles.statValue} ${!loading && unresolvedCount > 0 ? styles.isWarn : ""}`}>
              {loading ? "—" : unresolvedCount}
            </strong>
          </div>
          <div className={styles.statCell}>
            <span className={styles.statLabel}>Việc chưa giao người nhận</span>
            <strong className={`${styles.statValue} ${!loading && unassignedCount > 0 ? styles.isSignal : ""}`}>
              {loading ? "—" : unassignedCount}
            </strong>
          </div>
        </section>

        <section aria-label="Danh sách cuộc họp">
          <div className={styles.toolbar} style={{ marginBottom: "14px" }}>
            <div className={styles.filterTabs} role="tablist" aria-label="Lọc theo trạng thái">
              {filterOptions.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="tab"
                  aria-selected={filterMode === option.value}
                  className={`${styles.filterTab} ${filterMode === option.value ? styles.active : ""}`}
                  onClick={() => setFilterMode(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              {projects.length > 0 && (
                <select
                  className="input-control"
                  style={{ minHeight: 36, maxWidth: 210 }}
                  value={projectFilter}
                  onChange={(event) => setProjectFilter(event.target.value)}
                  aria-label="Lọc theo dự án"
                >
                  <option value="">Tất cả dự án</option>
                  <option value="__none__">Cuộc họp lẻ</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code ? `${p.code} · ${p.name}` : p.name}
                    </option>
                  ))}
                </select>
              )}
              <div className={styles.searchBox}>
                <Search size={14} className={styles.searchIcon} aria-hidden="true" />
                <input
                  type="search"
                  className={styles.searchInput}
                  placeholder="Tìm theo tên cuộc họp..."
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  aria-label="Tìm kiếm cuộc họp"
                />
              </div>
            </div>
          </div>

          <div className={styles.ledger}>
            <div className={styles.ledgerHead} aria-hidden="true">
              <span>Cuộc họp</span>
              <span>Thời gian</span>
              <span>Tóm tắt nhanh</span>
              <span>Trạng thái</span>
              <span style={{ textAlign: "right" }}>Thao tác</span>
            </div>

            {loading && (
              <>
                {[1, 2, 3].map((item) => (
                  <div key={item} className={styles.skeletonRow} aria-hidden="true">
                    <div className={styles.skeletonBar} style={{ width: "42%" }} />
                    <div className={styles.skeletonBar} style={{ width: "18%" }} />
                    <div className={styles.skeletonBar} style={{ width: "16%" }} />
                  </div>
                ))}
              </>
            )}

            {!loading &&
              filteredMeetings.map((meeting) => {
                const groups = meeting.output.executiveSummary8Groups;
                const badge = getMeetingStatusMeta(meeting.status, meeting.operationalMode);
                const decisionCount = groups.finalDecisions.length + groups.unresolvedIssues.length;
                const linkedProject = meeting.projectId ? projectMap.get(meeting.projectId) : undefined;

                return (
                  <div className={styles.row} key={meeting.id}>
                    <div className={styles.rowMain}>
                      <Link
                        href={`/meetings/${meeting.id}` as Route}
                        className={styles.rowTitleLink}
                      >
                        {meeting.title}
                      </Link>
                      <span className={styles.rowSub} style={{ display: "inline-flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                        {linkedProject && (
                          <Link
                            href={`/projects/${linkedProject.id}` as Route}
                            className="status-badge is-accent"
                            style={{ textDecoration: "none", fontSize: 11, padding: "1px 7px" }}
                          >
                            <Briefcase size={11} />
                            <span>{linkedProject.code || linkedProject.name}</span>
                          </Link>
                        )}
                        <span>
                          {meeting.operationalMode === "HYBRID_AUDIT"
                            ? "Tải tệp & rà soát"
                            : "Ghi âm trực tiếp"}
                        </span>
                      </span>
                    </div>

                    <div className={styles.rowDate}>{formatDate(meeting.anchorDatetime)}</div>

                    <div className={styles.rowStats}>
                      {groups.actionItems.length} việc · {decisionCount} điểm chốt
                    </div>

                    <div>
                      <span className={`status-badge ${badge.tone}`}>{badge.label}</span>
                    </div>

                    <div className={styles.rowActions}>
                      <Link
                        href={`/meetings/${meeting.id}` as Route}
                        className={styles.rowIconBtn}
                        aria-label={`Mở cuộc họp ${meeting.title}`}
                        title="Mở cuộc họp"
                      >
                        <ChevronRight size={16} />
                      </Link>
                      {onDelete && canManageMeetings && (
                        <button
                          type="button"
                          className={`${styles.rowIconBtn} ${styles.isDelete}`}
                          aria-label={`Xóa cuộc họp ${meeting.title}`}
                          title="Xóa cuộc họp"
                          onClick={() => setPendingDelete(meeting)}
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}

            {!loading && filteredMeetings.length === 0 && (
              <div className={styles.emptyState}>
                <FileText size={28} color="var(--ink-faint)" aria-hidden="true" />
                <strong>
                  {meetings.length === 0
                    ? "Chưa có cuộc họp nào được lưu"
                    : "Không có cuộc họp khớp bộ lọc"}
                </strong>
                <p>
                  {meetings.length === 0
                    ? "Tải lên một bản ghi sẵn có hoặc mở phiên ghi âm mới để bắt đầu."
                    : "Thử xóa từ khóa tìm kiếm hoặc chuyển sang nhóm trạng thái khác."}
                </p>
                {meetings.length === 0 ? (
                  canManageMeetings ? (
                    <Link href={"/meetings/new" as Route} className="btn btn-primary btn-sm">
                      <Plus size={14} />
                      <span>Tạo cuộc họp đầu tiên</span>
                    </Link>
                  ) : null
                ) : (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      setSearchQuery("");
                      setFilterMode("all");
                    }}
                  >
                    Đặt lại bộ lọc
                  </button>
                )}
              </div>
            )}
          </div>
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Xóa cuộc họp này?"
        description={
          pendingDelete
            ? `Cuộc họp “${pendingDelete.title}” cùng toàn bộ file âm thanh, bản ghi, các nhãn người nói đã sửa và tóm tắt sẽ bị xóa vĩnh viễn.`
            : ""
        }
        confirmLabel="Xóa cuộc họp"
        busy={deleting}
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => void confirmDelete()}
      />
    </AppShell>
  );
}
