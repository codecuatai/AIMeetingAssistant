/** Trung tâm Dự án (Project Hub): Cuộc họp, Việc cần làm xuyên suốt, Sổ Quyết định, Hỏi đáp Dự án & Thành viên. */
"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowUpRight,
  CheckSquare,
  Link2,
  Loader2,
  MessageCircle,
  Pencil,
  Plus,
  Scale,
  Search,
  Send,
  Trash2,
  Unlink,
  UserPlus,
  Users,
  Video,
} from "lucide-react";
import type {
  AssignableOrgMember,
  ProjectActionRollupItem,
  ProjectChatCitation,
  ProjectDecisionRollupItem,
  ProjectDetail,
  ProjectRole,
} from "@ai-meeting/contracts";
import { AppShell } from "../../../components/layout/app-shell";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { useAuth } from "../../../features/auth/auth-context";
import { api } from "../../../features/meetings/api";
import { getMeetingStatusMeta } from "../../../features/meetings/model";
import type { ApiMeeting } from "../../../lib/api-client";
import styles from "../Projects.module.css";

type ProjectTab = "meetings" | "actions" | "decisions" | "chat" | "members";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: ProjectChatCitation[];
}

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

function formatShortDate(iso: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
  }).format(new Date(iso));
}

function formatSec(seconds: number): string {
  const m = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const s = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${m}:${s}`;
}

export default function ProjectDetailPage() {
  const params = useParams<{ projectId: string }>();
  const router = useRouter();
  const projectId = params?.projectId ?? "";
  const { user } = useAuth();
  const [copiedInvite, setCopiedInvite] = useState(false);

  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [meetings, setMeetings] = useState<ApiMeeting[]>([]);
  const [allOrgMeetings, setAllOrgMeetings] = useState<ApiMeeting[]>([]);
  const [actions, setActions] = useState<ProjectActionRollupItem[]>([]);
  const [decisions, setDecisions] = useState<ProjectDecisionRollupItem[]>([]);
  const [assignableMembers, setAssignableMembers] = useState<AssignableOrgMember[]>([]);

  const [activeTab, setActiveTab] = useState<ProjectTab>("meetings");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Edit / Delete project state
  const [editingProject, setEditingProject] = useState(false);
  const [editName, setEditName] = useState("");
  const [editCode, setEditCode] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [savingProject, setSavingProject] = useState(false);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deletingProject, setDeletingProject] = useState(false);

  // Link existing meeting state
  const [showLinkMeeting, setShowLinkMeeting] = useState(false);
  const [linkMeetingId, setLinkMeetingId] = useState("");
  const [linkingMeeting, setLinkingMeeting] = useState(false);

  // Action filters
  const [actionStatusFilter, setActionStatusFilter] = useState("");
  // Decision filters
  const [decisionStatusFilter, setDecisionStatusFilter] = useState("");
  // Project Meeting Overview filters
  const [meetingStatusFilter, setMeetingStatusFilter] = useState<"all" | "review" | "processing" | "completed" | "failed">("all");
  const [meetingSearch, setMeetingSearch] = useState("");
  const [unlinkingMeetingId, setUnlinkingMeetingId] = useState<string | null>(null);

  // Project Chat state
  const [chatTurns, setChatTurns] = useState<ChatTurn[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);

  // Member management state
  const [addUserId, setAddUserId] = useState("");
  const [addRole, setAddRole] = useState<ProjectRole>("MEMBER");
  const [memberBusy, setMemberBusy] = useState(false);

  const loadAll = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const [detail, meetingList, actionList, decisionList, orgMembers, orgMeetingsRes] = await Promise.all([
        api.getProject(projectId),
        api.listProjectMeetings(projectId),
        api.listProjectActions(projectId),
        api.listProjectDecisions(projectId),
        api.listAssignableProjectMembers().catch(() => []),
        api.listMeetings().catch(() => ({ items: [] as ApiMeeting[] })),
      ]);
      setProject(detail);
      setEditName(detail.name);
      setEditCode(detail.code ?? "");
      setEditDescription(detail.description ?? "");
      setMeetings(meetingList);
      setAllOrgMeetings(orgMeetingsRes.items ?? []);
      setActions(actionList);
      setDecisions(decisionList);
      setAssignableMembers(orgMembers);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tải thông tin dự án.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const isOrgAdmin = user?.role === "ADMIN";
  const canManageMeetings = user?.role === "ADMIN" || user?.role === "MANAGER";
  const isManager = project?.myRole === "MANAGER";
  const canWrite = Boolean(
    canManageMeetings && (project?.myRole === "MANAGER" || project?.myRole === "MEMBER"),
  );

  const handleSaveProject = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectId || !editName.trim() || savingProject) return;
    setSavingProject(true);
    setError(null);
    try {
      await api.updateProject(projectId, {
        name: editName.trim(),
        code: editCode.trim() || null,
        description: editDescription.trim() || null,
      });
      setEditingProject(false);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật thông tin dự án.");
    } finally {
      setSavingProject(false);
    }
  };

  const handleDeleteProject = async () => {
    if (!projectId || deletingProject) return;
    setDeletingProject(true);
    setError(null);
    try {
      await api.deleteProject(projectId);
      router.push("/projects" as Route);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa dự án.");
      setDeletingProject(false);
      setConfirmDeleteOpen(false);
    }
  };

  const handleLinkExistingMeeting = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectId || !linkMeetingId || linkingMeeting) return;
    setLinkingMeeting(true);
    setError(null);
    try {
      await api.updateMeeting(linkMeetingId, { projectId });
      setLinkMeetingId("");
      setShowLinkMeeting(false);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể gắn cuộc họp vào dự án.");
    } finally {
      setLinkingMeeting(false);
    }
  };

  const handleUnlinkMeeting = async (meetingId: string) => {
    if (!projectId || unlinkingMeetingId) return;
    setUnlinkingMeetingId(meetingId);
    setError(null);
    try {
      await api.updateMeeting(meetingId, { projectId: null });
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể gỡ cuộc họp khỏi dự án.");
    } finally {
      setUnlinkingMeetingId(null);
    }
  };

  const linkedMeetingIds = new Set(meetings.map((m) => m.meetingId));
  const linkableMeetings = allOrgMeetings.filter((m) => !linkedMeetingIds.has(m.meetingId));

  const projectUnresolvedCount = decisions.filter((d) => d.status !== "FINAL").length;
  const projectUnassignedCount = actions.filter((a) => !a.assignee).length;

  const filteredProjectMeetings = meetings.filter((m) => {
    const q = meetingSearch.trim().toLowerCase();
    if (q && !m.title.toLowerCase().includes(q)) return false;
    if (meetingStatusFilter === "review") return m.status === "VERIFIED_READY";
    if (meetingStatusFilter === "completed") return ["TRANSCRIPT_READY", "EXPORTED"].includes(m.status);
    if (meetingStatusFilter === "processing") {
      return [
        "CREATED",
        "RECORDING",
        "UPLOADING",
        "PROCESSING_SPEECH",
        "ALIGNING_SPEAKERS",
        "EXTRACTING_LLM",
      ].includes(m.status);
    }
    if (meetingStatusFilter === "failed") return m.status === "FAILED";
    return true;
  });

  const handleSendChat = async (event: React.FormEvent) => {
    event.preventDefault();
    const q = chatInput.trim();
    if (!q || chatBusy || !projectId) return;
    const userTurn: ChatTurn = { id: `u-${Date.now()}`, role: "user", content: q };
    const nextHistory = [...chatTurns, userTurn];
    setChatTurns(nextHistory);
    setChatInput("");
    setChatBusy(true);
    setError(null);
    try {
      const res = await api.chatProject(
        projectId,
        q,
        nextHistory.slice(-6).map((t) => ({ role: t.role, content: t.content })),
      );
      setChatTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.answer,
          citations: res.citations,
        },
      ]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể hỏi đáp trên dự án.");
    } finally {
      setChatBusy(false);
    }
  };

  const handleAddMember = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!addUserId || !projectId) return;
    setMemberBusy(true);
    setError(null);
    try {
      await api.addProjectMember(projectId, { userId: addUserId, role: addRole });
      setAddUserId("");
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể thêm thành viên vào dự án.");
    } finally {
      setMemberBusy(false);
    }
  };

  const handleRemoveMember = async (userId: string) => {
    if (!projectId) return;
    setMemberBusy(true);
    setError(null);
    try {
      await api.removeProjectMember(projectId, userId);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể gỡ thành viên khỏi dự án.");
    } finally {
      setMemberBusy(false);
    }
  };

  const filteredActions = actions.filter(
    (item) => !actionStatusFilter || item.status === actionStatusFilter,
  );
  const filteredDecisions = decisions.filter(
    (item) => !decisionStatusFilter || item.status === decisionStatusFilter,
  );

  const memberIds = new Set(project?.members.map((m) => m.userId) ?? []);
  const availableToAdd = assignableMembers.filter((m) => !memberIds.has(m.userId));

  return (
    <AppShell>
      <main className={styles.page}>
        {loading ? (
          <div className={styles.emptyState}>
            <Loader2 size={20} className="animate-spin" style={{ margin: "0 auto" }} />
            <span>Đang tải không gian dự án...</span>
          </div>
        ) : !project ? (
          <div className={styles.emptyState}>
            <strong>{error ?? "Không tìm thấy dự án."}</strong>
            <Link href={"/projects" as Route} className="btn btn-secondary btn-sm">
              <ArrowLeft size={14} /> Quay lại danh sách dự án
            </Link>
          </div>
        ) : (
          <>
            <div className={styles.header}>
              <div>
                <Link href={"/projects" as Route} className={styles.breadcrumb}>
                  <ArrowLeft size={13} />
                  <span>Tất cả dự án</span>
                </Link>
                <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <h1>{project.name}</h1>
                  {project.code && <span className={styles.projectCode}>{project.code}</span>}
                </div>
                <p>
                  {project.description || "Không gian tổng hợp cuộc họp, quyết định, việc cần làm và hỏi đáp AI theo dự án."}
                  {project.managerDisplayName ? ` · Quản lý dự án: ${project.managerDisplayName}` : ""}
                </p>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                {isManager && (
                  <>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setEditingProject((v) => !v)}
                    >
                      <Pencil size={14} />
                      <span>Sửa dự án</span>
                    </button>
                    {isOrgAdmin && (
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => setConfirmDeleteOpen(true)}
                      >
                        <Trash2 size={14} />
                        <span>Xóa</span>
                      </button>
                    )}
                  </>
                )}
                {canWrite && (
                  <Link
                    href={`/meetings/new?projectId=${encodeURIComponent(project.id)}` as Route}
                    className="btn btn-primary"
                  >
                    <Plus size={16} />
                    <span>Tạo cuộc họp trong dự án</span>
                  </Link>
                )}
              </div>
            </div>

            {editingProject && isManager && (
              <form className={styles.card} onSubmit={(e) => void handleSaveProject(e)}>
                <strong style={{ fontSize: "var(--text-sm)" }}>Chỉnh sửa thông tin dự án</strong>
                <div className={styles.formGrid}>
                  <label className={styles.fieldGroup}>
                    <span>Tên dự án *</span>
                    <input
                      type="text"
                      className="input-control"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      required
                      disabled={savingProject}
                    />
                  </label>
                  <label className={styles.fieldGroup}>
                    <span>Mã dự án</span>
                    <input
                      type="text"
                      className="input-control"
                      value={editCode}
                      onChange={(e) => setEditCode(e.target.value)}
                      disabled={savingProject}
                    />
                  </label>
                </div>
                <label className={styles.fieldGroup}>
                  <span>Mô tả</span>
                  <input
                    type="text"
                    className="input-control"
                    value={editDescription}
                    onChange={(e) => setEditDescription(e.target.value)}
                    disabled={savingProject}
                  />
                </label>
                <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setEditingProject(false)}
                    disabled={savingProject}
                  >
                    Hủy
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={savingProject || !editName.trim()}
                  >
                    {savingProject ? "Đang lưu..." : "Lưu thay đổi"}
                  </button>
                </div>
              </form>
            )}

            {error && (
              <div className={styles.errorBox} role="alert">
                {error}
              </div>
            )}

            <div className={styles.tabBar} role="tablist" aria-label="Phân mục dự án">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "meetings"}
                className={`${styles.tabBtn} ${activeTab === "meetings" ? styles.tabBtnActive : ""}`}
                onClick={() => setActiveTab("meetings")}
              >
                <Video size={15} />
                <span>Tổng quan cuộc họp ({meetings.length})</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "actions"}
                className={`${styles.tabBtn} ${activeTab === "actions" ? styles.tabBtnActive : ""}`}
                onClick={() => setActiveTab("actions")}
              >
                <CheckSquare size={15} />
                <span>Việc cần làm ({actions.length})</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "decisions"}
                className={`${styles.tabBtn} ${activeTab === "decisions" ? styles.tabBtnActive : ""}`}
                onClick={() => setActiveTab("decisions")}
              >
                <Scale size={15} />
                <span>Quyết định ({decisions.length})</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "chat"}
                className={`${styles.tabBtn} ${activeTab === "chat" ? styles.tabBtnActive : ""}`}
                onClick={() => setActiveTab("chat")}
              >
                <MessageCircle size={15} />
                <span>Hỏi đáp Dự án</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "members"}
                className={`${styles.tabBtn} ${activeTab === "members" ? styles.tabBtnActive : ""}`}
                onClick={() => setActiveTab("members")}
              >
                <Users size={15} />
                <span>Thành viên ({project.members.length})</span>
              </button>
            </div>

            {activeTab === "meetings" && (
              <section className={styles.listStack}>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
                    gap: 10,
                  }}
                  aria-label="Thống kê cuộc họp của dự án"
                >
                  <div className={styles.card} style={{ padding: "12px 14px", gap: 4 }}>
                    <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                      Cuộc họp trong dự án
                    </span>
                    <strong style={{ fontSize: "1.4rem", lineHeight: 1.1 }}>{meetings.length}</strong>
                  </div>
                  <button
                    type="button"
                    className={styles.card}
                    onClick={() => setActiveTab("actions")}
                    style={{ padding: "12px 14px", gap: 4, textAlign: "left", cursor: "pointer" }}
                  >
                    <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                      Việc cần làm
                    </span>
                    <strong style={{ fontSize: "1.4rem", lineHeight: 1.1 }}>{actions.length}</strong>
                  </button>
                  <button
                    type="button"
                    className={styles.card}
                    onClick={() => setActiveTab("decisions")}
                    style={{ padding: "12px 14px", gap: 4, textAlign: "left", cursor: "pointer" }}
                  >
                    <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                      Vấn đề chưa chốt
                    </span>
                    <strong
                      style={{
                        fontSize: "1.4rem",
                        lineHeight: 1.1,
                        color: projectUnresolvedCount > 0 ? "var(--status-warn)" : undefined,
                      }}
                    >
                      {projectUnresolvedCount}
                    </strong>
                  </button>
                  <button
                    type="button"
                    className={styles.card}
                    onClick={() => setActiveTab("actions")}
                    style={{ padding: "12px 14px", gap: 4, textAlign: "left", cursor: "pointer" }}
                  >
                    <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                      Việc chưa giao
                    </span>
                    <strong
                      style={{
                        fontSize: "1.4rem",
                        lineHeight: 1.1,
                        color: projectUnassignedCount > 0 ? "var(--status-err)" : undefined,
                      }}
                    >
                      {projectUnassignedCount}
                    </strong>
                  </button>
                </div>

                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 10,
                  }}
                >
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }} role="tablist" aria-label="Lọc cuộc họp trong dự án">
                    {(
                      [
                        ["all", "Tất cả"],
                        ["review", "Chờ duyệt"],
                        ["processing", "Đang xử lý"],
                        ["completed", "Hoàn tất"],
                        ["failed", "Có lỗi"],
                      ] as const
                    ).map(([value, label]) => (
                      <button
                        key={value}
                        type="button"
                        role="tab"
                        aria-selected={meetingStatusFilter === value}
                        className={`btn btn-sm ${meetingStatusFilter === value ? "btn-primary" : "btn-secondary"}`}
                        onClick={() => setMeetingStatusFilter(value)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>

                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                    {meetings.length > 0 && (
                      <div style={{ position: "relative", minWidth: 220 }}>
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
                          style={{ paddingLeft: 30, minHeight: 34 }}
                          placeholder="Tìm cuộc họp trong dự án..."
                          value={meetingSearch}
                          onChange={(e) => setMeetingSearch(e.target.value)}
                          aria-label="Tìm kiếm cuộc họp trong dự án"
                        />
                      </div>
                    )}
                    {canWrite && linkableMeetings.length > 0 && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setShowLinkMeeting((v) => !v)}
                      >
                        <Link2 size={14} />
                        <span>{showLinkMeeting ? "Đóng chọn cuộc họp" : "Gắn cuộc họp có sẵn"}</span>
                      </button>
                    )}
                  </div>
                </div>

                {showLinkMeeting && canWrite && (
                  <form className={styles.card} onSubmit={(e) => void handleLinkExistingMeeting(e)}>
                    <strong style={{ fontSize: "var(--text-sm)" }}>Gắn cuộc họp có sẵn vào dự án này</strong>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                      <select
                        className="input-control"
                        style={{ flex: 1, minWidth: 240 }}
                        value={linkMeetingId}
                        onChange={(e) => setLinkMeetingId(e.target.value)}
                        disabled={linkingMeeting}
                        required
                      >
                        <option value="">Chọn cuộc họp để gắn vào dự án...</option>
                        {linkableMeetings.map((m) => (
                          <option key={m.meetingId} value={m.meetingId}>
                            {m.title} ({formatShortDate(m.anchorDatetime)})
                          </option>
                        ))}
                      </select>
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm"
                        disabled={linkingMeeting || !linkMeetingId}
                      >
                        {linkingMeeting ? "Đang gắn..." : "Gắn vào dự án"}
                      </button>
                    </div>
                  </form>
                )}

                {meetings.length === 0 ? (
                  <div className={styles.emptyState}>
                    <strong>Dự án này chưa có cuộc họp nào</strong>
                    <span>Tạo cuộc họp đầu tiên trong dự án để bắt đầu tổng hợp biên bản và hỏi đáp xuyên suốt.</span>
                  </div>
                ) : filteredProjectMeetings.length === 0 ? (
                  <div className={styles.emptyState}>
                    <strong>Không có cuộc họp nào khớp bộ lọc hiện tại</strong>
                    <span>Thử chuyển sang «Tất cả» hoặc xóa từ khóa tìm kiếm.</span>
                  </div>
                ) : (
                  filteredProjectMeetings.map((m) => {
                    const meta = getMeetingStatusMeta(m.status, m.operationalMode);
                    const mActions = actions.filter((a) => a.meetingId === m.meetingId).length;
                    const mDecisions = decisions.filter((d) => d.meetingId === m.meetingId).length;
                    return (
                      <div key={m.meetingId} className={styles.rowCard}>
                        <Link
                          href={`/meetings/${m.meetingId}` as Route}
                          className={styles.rowMain}
                          style={{ textDecoration: "none" }}
                        >
                          <strong style={{ color: "var(--ink-primary)", fontSize: "var(--text-sm)" }}>
                            {m.title}
                          </strong>
                          <div className={styles.rowMeta}>
                            <span>{formatDate(m.anchorDatetime)}</span>
                            <span>·</span>
                            <span>{mActions} việc</span>
                            <span>·</span>
                            <span>{mDecisions} quyết định</span>
                            <span>·</span>
                            <span className={`status-badge ${meta.tone}`}>{meta.label}</span>
                          </div>
                        </Link>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
                          {canWrite && (
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              title="Gỡ cuộc họp khỏi dự án này (không xóa cuộc họp)"
                              disabled={unlinkingMeetingId === m.meetingId}
                              onClick={() => void handleUnlinkMeeting(m.meetingId)}
                            >
                              <Unlink size={13} />
                              <span>Gỡ</span>
                            </button>
                          )}
                          <Link
                            href={`/meetings/${m.meetingId}` as Route}
                            className="btn btn-secondary btn-sm"
                          >
                            <span>Mở biên bản</span>
                            <ArrowUpRight size={14} />
                          </Link>
                        </div>
                      </div>
                    );
                  })
                )}
              </section>
            )}

            {activeTab === "actions" && (
              <section className={styles.listStack}>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {[
                    { value: "", label: "Tất cả" },
                    { value: "OPEN", label: "Chưa xong" },
                    { value: "IN_PROGRESS", label: "Đang làm" },
                    { value: "DONE", label: "Hoàn thành" },
                  ].map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      className={`btn btn-sm ${actionStatusFilter === opt.value ? "btn-primary" : "btn-secondary"}`}
                      onClick={() => setActionStatusFilter(opt.value)}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
                {filteredActions.length === 0 ? (
                  <div className={styles.emptyState}>
                    <strong>Chưa có việc cần làm nào phù hợp</strong>
                  </div>
                ) : (
                  filteredActions.map((item) => {
                    const href = (
                      item.evidenceSourceId
                        ? `/meetings/${item.meetingId}?source=${encodeURIComponent(item.evidenceSourceId)}#transcript`
                        : `/meetings/${item.meetingId}#actions`
                    ) as Route;
                    return (
                      <div key={`${item.meetingId}-${item.taskId}`} className={styles.rowCard}>
                        <div className={styles.rowMain}>
                          <strong style={{ fontSize: "var(--text-sm)", color: "var(--ink-primary)" }}>
                            {item.description}
                          </strong>
                          <div className={styles.rowMeta}>
                            <span className="status-badge is-neutral">{item.status}</span>
                            <span>Phụ trách: <strong>{item.assignee ?? "Chưa giao"}</strong></span>
                            {item.deadlineIso && <span>· Hạn: {item.deadlineIso}</span>}
                          </div>
                        </div>
                        <Link href={href} className={styles.citationChip}>
                          <span>
                            {item.meetingTitle} · {formatShortDate(item.meetingDate)}
                            {item.evidenceStartTime != null ? ` · ${formatSec(item.evidenceStartTime)}` : ""}
                          </span>
                          <ArrowUpRight size={13} />
                        </Link>
                      </div>
                    );
                  })
                )}
              </section>
            )}

            {activeTab === "decisions" && (
              <section className={styles.listStack}>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {[
                    { value: "", label: "Tất cả" },
                    { value: "FINAL", label: "Đã chốt" },
                    { value: "TENTATIVE", label: "Tạm thời" },
                    { value: "UNRESOLVED", label: "Chưa giải quyết" },
                  ].map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      className={`btn btn-sm ${decisionStatusFilter === opt.value ? "btn-primary" : "btn-secondary"}`}
                      onClick={() => setDecisionStatusFilter(opt.value)}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
                {filteredDecisions.length === 0 ? (
                  <div className={styles.emptyState}>
                    <strong>Chưa có quyết định nào phù hợp</strong>
                  </div>
                ) : (
                  filteredDecisions.map((item) => {
                    const href = (
                      item.evidenceSourceId
                        ? `/meetings/${item.meetingId}?source=${encodeURIComponent(item.evidenceSourceId)}#transcript`
                        : `/meetings/${item.meetingId}#decisions`
                    ) as Route;
                    return (
                      <div key={`${item.meetingId}-${item.decisionId}`} className={styles.rowCard}>
                        <div className={styles.rowMain}>
                          <strong style={{ fontSize: "var(--text-sm)", color: "var(--ink-primary)" }}>
                            {item.statement}
                          </strong>
                          {item.rationale && (
                            <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                              {item.rationale}
                            </span>
                          )}
                          <div className={styles.rowMeta}>
                            <span className="status-badge is-neutral">{item.status}</span>
                          </div>
                        </div>
                        <Link href={href} className={styles.citationChip}>
                          <span>
                            {item.meetingTitle} · {formatShortDate(item.meetingDate)}
                            {item.evidenceStartTime != null ? ` · ${formatSec(item.evidenceStartTime)}` : ""}
                          </span>
                          <ArrowUpRight size={13} />
                        </Link>
                      </div>
                    );
                  })
                )}
              </section>
            )}

            {activeTab === "chat" && (
              <section className={styles.chatBox}>
                <div className={styles.chatMessages}>
                  {chatTurns.length === 0 ? (
                    <div className={styles.emptyState} style={{ border: "none", padding: "var(--space-4)" }}>
                      <strong>Hỏi đáp xuyên suốt toàn bộ cuộc họp của dự án &ldquo;{project.name}&rdquo;</strong>
                      <span>
                        Thử hỏi: &ldquo;Tóm tắt các quyết định quan trọng nhất?&rdquo;, &ldquo;Những việc nào chưa
                        giao người phụ trách?&rdquo; — mỗi câu trả lời đều kèm trích dẫn bấm nhảy thẳng tới đúng
                        cuộc họp và mốc ghi âm gốc.
                      </span>
                    </div>
                  ) : (
                    chatTurns.map((turn) => (
                      <div
                        key={turn.id}
                        className={turn.role === "user" ? styles.chatBubbleUser : styles.chatBubbleAssistant}
                      >
                        <div>{turn.content}</div>
                        {turn.citations && turn.citations.length > 0 && (
                          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                            {turn.citations.map((cit) => (
                              <Link
                                key={`${cit.meetingId}-${cit.sourceId}`}
                                href={
                                  `/meetings/${cit.meetingId}?source=${encodeURIComponent(cit.sourceId)}#transcript` as Route
                                }
                                className={styles.citationChip}
                                title={cit.quote}
                              >
                                <span>
                                  {cit.meetingTitle} · {formatShortDate(cit.meetingDate)} · {formatSec(cit.startTime)}
                                </span>
                                <ArrowUpRight size={12} />
                              </Link>
                            ))}
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>

                <form className={styles.chatForm} onSubmit={handleSendChat}>
                  <input
                    type="text"
                    className="input-control"
                    placeholder="Đặt câu hỏi trên toàn bộ cuộc họp của dự án này..."
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    disabled={chatBusy}
                  />
                  <button type="submit" className="btn btn-primary" disabled={chatBusy || !chatInput.trim()}>
                    {chatBusy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
                    <span>Hỏi</span>
                  </button>
                </form>
              </section>
            )}

            {activeTab === "members" && (
              <section className={styles.listStack}>
                {isManager && availableToAdd.length > 0 ? (
                  <form className={styles.card} onSubmit={handleAddMember}>
                    <strong style={{ fontSize: "var(--text-sm)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <UserPlus size={15} color="var(--accent-primary)" /> Thêm thành viên vào dự án
                    </strong>
                    <div className={styles.formGrid}>
                      <select
                        className="input-control"
                        value={addUserId}
                        onChange={(e) => setAddUserId(e.target.value)}
                        disabled={memberBusy}
                        required
                      >
                        <option value="">Chọn nhân viên trong tổ chức...</option>
                        {availableToAdd.map((m) => (
                          <option key={m.userId} value={m.userId}>
                            {m.displayName} ({m.email})
                          </option>
                        ))}
                      </select>
                      <select
                        className="input-control"
                        value={addRole}
                        onChange={(e) => setAddRole(e.target.value as ProjectRole)}
                        disabled={memberBusy}
                      >
                        <option value="MANAGER">Quản lý dự án</option>
                        <option value="MEMBER">Thành viên (Tạo &amp; sửa họp)</option>
                        <option value="VIEWER">Người xem (Chỉ xem &amp; hỏi đáp)</option>
                      </select>
                      <button type="submit" className="btn btn-primary btn-sm" disabled={memberBusy || !addUserId}>
                        <Plus size={14} /> Thêm vào dự án
                      </button>
                    </div>
                  </form>
                ) : (
                  isManager && (
                    <div className={styles.card}>
                      <strong style={{ fontSize: "var(--text-sm)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                        <UserPlus size={15} color="var(--accent-primary)" /> Mời thêm đồng đội tham gia dự án
                      </strong>
                      <p style={{ margin: 0, fontSize: "var(--text-xs)", color: "var(--ink-secondary)", lineHeight: 1.55 }}>
                        Chưa có thành viên nào khác trong không gian làm việc để thêm vào dự án này.
                        {user?.companyCode
                          ? ` Hãy gửi mã mời ${user.companyCode} để đồng đội đăng ký tham gia, sau đó thêm họ vào dự án tại đây.`
                          : " Hãy mời thêm đồng đội trong mục Thành viên & Cài đặt."}
                      </p>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                        {user?.companyCode && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => {
                              void navigator.clipboard.writeText(user.companyCode ?? "");
                              setCopiedInvite(true);
                              window.setTimeout(() => setCopiedInvite(false), 2000);
                            }}
                          >
                            <span>{copiedInvite ? "Đã sao chép mã mời!" : `Sao chép mã mời (${user.companyCode})`}</span>
                          </button>
                        )}
                        <Link href={"/org/admin" as Route} className="btn btn-ghost btn-sm">
                          <span>Mở Thành viên &amp; Cài đặt</span>
                          <ArrowUpRight size={13} />
                        </Link>
                      </div>
                    </div>
                  )
                )}

                {project.members.map((m) => {
                  const managerCount = project.members.filter((row) => row.role === "MANAGER").length;
                  const canRemoveThisMember = isManager && !(m.role === "MANAGER" && managerCount <= 1);
                  return (
                    <div key={m.userId} className={styles.rowCard}>
                      <div className={styles.rowMain}>
                        <strong style={{ fontSize: "var(--text-sm)" }}>{m.displayName}</strong>
                        <div className={styles.rowMeta}>
                          <span>{m.email}</span>
                          <span>·</span>
                          <span className="status-badge is-neutral">
                            {m.role === "MANAGER"
                              ? "Quản lý dự án"
                              : m.role === "VIEWER"
                                ? "Người xem"
                                : "Thành viên"}
                          </span>
                        </div>
                      </div>
                      {canRemoveThisMember && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => void handleRemoveMember(m.userId)}
                          disabled={memberBusy}
                          aria-label={`Gỡ ${m.displayName}`}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  );
                })}
              </section>
            )}
          </>
        )}

        <ConfirmDialog
          open={confirmDeleteOpen}
          title="Xóa dự án này?"
          description={`Dự án “${project?.name ?? ""}” sẽ bị xóa. Các cuộc họp đã gắn với dự án sẽ không bị mất mà trở về danh sách cuộc họp chung.`}
          confirmLabel="Xóa dự án"
          busy={deletingProject}
          onCancel={() => setConfirmDeleteOpen(false)}
          onConfirm={() => void handleDeleteProject()}
        />
      </main>
    </AppShell>
  );
}
