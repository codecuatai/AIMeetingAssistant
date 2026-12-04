/** Trang quản trị nội bộ cho Admin doanh nghiệp/team: mã mời, phòng ban và duyệt/xóa nhân viên. */
"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  Loader2,
  MessageSquare,
  Mic,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  ShieldAlert,
  Square,
  Trash2,
  UserCheck,
  UserPlus,
  Users,
  Volume2,
  X,
} from "lucide-react";
import type {
  DepartmentAdmin,
  MembershipStatus,
  OrganizationDetail,
  OrganizationMember,
  UserRole,
} from "@ai-meeting/contracts";
import { AppShell } from "../../../components/layout/app-shell";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { useAuth } from "../../../features/auth/auth-context";
import { api } from "../../../features/meetings/api";
import styles from "./OrgAdmin.module.css";

type AdminTab = "members" | "departments" | "settings";

export default function OrgAdminPage() {
  const router = useRouter();
  const { user, isAuthenticated, isLoading } = useAuth();

  const [activeTab, setActiveTab] = useState<AdminTab>("members");
  const [org, setOrg] = useState<OrganizationDetail | null>(null);
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<"" | MembershipStatus>("");
  const [deptFilter, setDeptFilter] = useState("");
  const [memberSearch, setMemberSearch] = useState("");
  const [newDeptName, setNewDeptName] = useState("");
  const [orgNameDraft, setOrgNameDraft] = useState("");
  const [orgSaveNotice, setOrgSaveNotice] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [newMemberName, setNewMemberName] = useState("");
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberDeptId, setNewMemberDeptId] = useState("");
  const [newMemberRole, setNewMemberRole] = useState<UserRole>("MEMBER");
  const [newMemberTempPassword, setNewMemberTempPassword] = useState("");
  const [newMemberMustChange, setNewMemberMustChange] = useState(true);

  const [issuedCredential, setIssuedCredential] = useState<{
    title: string;
    displayName: string;
    email: string;
    temporaryPassword: string;
    mustChangePassword: boolean;
  } | null>(null);
  const [copiedCredential, setCopiedCredential] = useState(false);
  const [memberToResetPassword, setMemberToResetPassword] = useState<OrganizationMember | null>(null);

  const [memberToRemove, setMemberToRemove] = useState<OrganizationMember | null>(null);
  const [deptToDelete, setDeptToDelete] = useState<DepartmentAdmin | null>(null);
  const [playingMember, setPlayingMember] = useState<OrganizationMember | null>(null);
  const [voiceAudioUrl, setVoiceAudioUrl] = useState<string | null>(null);
  const [loadingVoiceUserId, setLoadingVoiceUserId] = useState<string | null>(null);
  const [memberToResetVoice, setMemberToResetVoice] = useState<OrganizationMember | null>(null);
  const [resetReason, setResetReason] = useState("");

  useEffect(() => {
    return () => {
      if (voiceAudioUrl) {
        URL.revokeObjectURL(voiceAudioUrl);
      }
    };
  }, [voiceAudioUrl]);

  const closeVoicePlayer = () => {
    if (voiceAudioUrl) {
      URL.revokeObjectURL(voiceAudioUrl);
    }
    setVoiceAudioUrl(null);
    setPlayingMember(null);
  };

  const handleTogglePlayVoice = async (member: OrganizationMember) => {
    if (playingMember?.userId === member.userId) {
      closeVoicePlayer();
      return;
    }
    setLoadingVoiceUserId(member.userId);
    setError(null);
    try {
      const blob = await api.fetchMemberVoiceSample(member.userId);
      const nextUrl = URL.createObjectURL(blob);
      if (voiceAudioUrl) {
        URL.revokeObjectURL(voiceAudioUrl);
      }
      setVoiceAudioUrl(nextUrl);
      setPlayingMember(member);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể phát mẫu giọng nói.");
    } finally {
      setLoadingVoiceUserId(null);
    }
  };

  const handleConfirmResetVoice = async () => {
    if (!memberToResetVoice) return;
    setBusyAction(true);
    setError(null);
    try {
      await api.resetMemberVoiceProfile(memberToResetVoice.userId, resetReason);
      if (playingMember?.userId === memberToResetVoice.userId) {
        closeVoicePlayer();
      }
      setMemberToResetVoice(null);
      setResetReason("");
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đặt lại mẫu giọng nói.");
    } finally {
      setBusyAction(false);
    }
  };

  const isOrgAdmin = user?.role === "ADMIN";

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login?redirect=/org/admin" as Route);
      return;
    }
    if (!isLoading && isAuthenticated && user?.mustChangePassword) {
      router.replace("/account/password" as Route);
    }
  }, [isLoading, isAuthenticated, user, router]);

  const loadData = useCallback(async () => {
    if (!isAuthenticated || !isOrgAdmin) return;
    setLoading(true);
    setError(null);
    try {
      const [orgDetail, memberRows] = await Promise.all([
        api.getOrganization(),
        api.listMembers({
          status: statusFilter || undefined,
          departmentId: deptFilter || undefined,
        }),
      ]);
      setOrg(orgDetail);
      setOrgNameDraft(orgDetail.organizationName);
      setMembers(memberRows);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tải dữ liệu quản trị doanh nghiệp.");
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, isOrgAdmin, statusFilter, deptFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleToggleVoicePolicy = async () => {
    if (!org) return;
    setBusyAction(true);
    setError(null);
    try {
      const updated = await api.updateOrganization({
        requireVoiceEnrollment: !org.requireVoiceEnrollment,
      });
      setOrg(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật chính sách.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleCreateMemberSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!newMemberName.trim() || !newMemberEmail.trim()) return;
    setBusyAction(true);
    setError(null);
    try {
      const created = await api.createMember({
        displayName: newMemberName.trim(),
        email: newMemberEmail.trim(),
        departmentId: newMemberDeptId || null,
        role: newMemberRole,
        temporaryPassword: newMemberTempPassword.trim() || null,
        mustChangePassword: newMemberMustChange,
      });
      setCreateModalOpen(false);
      setNewMemberName("");
      setNewMemberEmail("");
      setNewMemberDeptId("");
      setNewMemberRole("MEMBER");
      setNewMemberTempPassword("");
      setNewMemberMustChange(true);
      setIssuedCredential({
        title: "Đã tạo tài khoản nhân viên thành công",
        displayName: created.member.displayName,
        email: created.member.email,
        temporaryPassword: created.temporaryPassword,
        mustChangePassword: Boolean(created.member.mustChangePassword),
      });
      setCopiedCredential(false);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo tài khoản nhân viên.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleConfirmResetPassword = async () => {
    if (!memberToResetPassword) return;
    setBusyAction(true);
    setError(null);
    try {
      const result = await api.resetMemberPassword(memberToResetPassword.userId, {
        mustChangePassword: true,
      });
      const targetName = memberToResetPassword.displayName;
      setMemberToResetPassword(null);
      setIssuedCredential({
        title: "Đã đặt lại mật khẩu tạm",
        displayName: targetName,
        email: result.email,
        temporaryPassword: result.temporaryPassword,
        mustChangePassword: result.mustChangePassword,
      });
      setCopiedCredential(false);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đặt lại mật khẩu cho nhân viên.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleCopyIssuedCredential = async () => {
    if (!issuedCredential) return;
    const text = `Email: ${issuedCredential.email}\nMật khẩu tạm: ${issuedCredential.temporaryPassword}`;
    await navigator.clipboard.writeText(text).catch(() => undefined);
    setCopiedCredential(true);
    setTimeout(() => setCopiedCredential(false), 2500);
  };

  const handleSaveOrgName = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!org || !orgNameDraft.trim() || busyAction) return;
    setBusyAction(true);
    setError(null);
    setOrgSaveNotice(null);
    try {
      const updated = await api.updateOrganization({ organizationName: orgNameDraft.trim() });
      setOrg(updated);
      setOrgNameDraft(updated.organizationName);
      setOrgSaveNotice("Đã lưu tên tổ chức mới.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đổi tên tổ chức.");
    } finally {
      setBusyAction(false);
    }
  };

  const adminCount = members.filter(
    (m) => m.role === "ADMIN" && m.membershipStatus === "ACTIVE",
  ).length;

  const filteredMembers = members.filter((m) => {
    const q = memberSearch.trim().toLowerCase();
    if (!q) return true;
    return `${m.displayName} ${m.email} ${m.departmentName ?? ""}`.toLowerCase().includes(q);
  });

  const handleCreateDepartment = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!newDeptName.trim()) return;
    setBusyAction(true);
    setError(null);
    try {
      await api.createDepartment(newDeptName.trim());
      setNewDeptName("");
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo phòng ban.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleDeleteDepartment = async () => {
    if (!deptToDelete) return;
    setBusyAction(true);
    setError(null);
    try {
      await api.deleteDepartment(deptToDelete.id, deptToDelete.memberCount > 0);
      setDeptToDelete(null);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa phòng ban.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleApproveMember = async (member: OrganizationMember) => {
    setBusyAction(true);
    setError(null);
    try {
      await api.approveMember(member.userId);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể duyệt nhân viên.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleChangeMemberDept = async (member: OrganizationMember, departmentId: string) => {
    setBusyAction(true);
    setError(null);
    try {
      await api.updateMember(member.userId, { departmentId: departmentId || null });
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đổi phòng ban.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleChangeMemberRole = async (member: OrganizationMember, role: UserRole) => {
    setBusyAction(true);
    setError(null);
    try {
      await api.updateMember(member.userId, { role });
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đổi vai trò.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleConfirmRemoveMember = async () => {
    if (!memberToRemove) return;
    setBusyAction(true);
    setError(null);
    try {
      await api.removeMember(memberToRemove.userId);
      setMemberToRemove(null);
      await loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể xóa nhân viên.");
    } finally {
      setBusyAction(false);
    }
  };

  if (isLoading || !isAuthenticated || !user) {
    return null;
  }

  return (
    <AppShell>
      <div className={styles.page}>
        <header className={styles.header}>
          <div>
            <h1>Quản trị doanh nghiệp &amp; Nhân sự</h1>
            <p>
              Cấp tài khoản nội bộ, phân quyền 3 vai trò, quản lý phòng ban và cấu hình không gian làm việc{" "}
              <strong>{org?.organizationName ?? user.organizationName}</strong>.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {isOrgAdmin && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  setError(null);
                  setCreateModalOpen(true);
                }}
              >
                <UserPlus size={14} />
                <span>Tạo tài khoản nhân viên</span>
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => void loadData()}
              disabled={loading}
            >
              <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
              <span>Làm mới</span>
            </button>
          </div>
        </header>

        {!isOrgAdmin ? (
          <div className={styles.card}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <ShieldAlert size={20} color="var(--status-err)" />
              <strong>Không đủ quyền truy cập</strong>
            </div>
            <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
              Chỉ tài khoản <strong>Admin doanh nghiệp</strong> (`ADMIN`) mới có thể cấp tài khoản,
              quản lý phòng ban và phân quyền nhân sự.
            </p>
          </div>
        ) : (
          <>
            {error && (
              <div className={styles.errorBanner} role="alert">
                {error}
              </div>
            )}

            {loading && !org ? (
              <div className={styles.card}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <Loader2 size={16} className="animate-spin" />
                  <span>Đang tải thông tin tổ chức...</span>
                </div>
              </div>
            ) : (
              org && (
                <>
                  <div className={styles.topGrid}>
                    <section className={styles.card}>
                      <h2 className={styles.cardTitle}>Tổng quan doanh nghiệp</h2>
                      <p style={{ margin: 0, fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                        Đăng ký công khai đã được tắt. Mọi tài khoản nhân viên đều do Admin doanh nghiệp
                        trực tiếp khởi tạo và cấp mật khẩu tạm.
                      </p>
                      <div className={styles.statRow}>
                        <span>
                          Đang hoạt động: <strong>{org.memberCount}</strong>
                        </span>
                        <span>
                          Phòng ban: <strong>{org.departments.length}</strong>
                        </span>
                        {org.pendingCount > 0 && (
                          <span>
                            Chờ duyệt: <strong>{org.pendingCount}</strong>
                          </span>
                        )}
                      </div>
                      <div>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => {
                            setError(null);
                            setCreateModalOpen(true);
                          }}
                        >
                          <UserPlus size={14} />
                          <span>Cấp tài khoản nhân viên mới</span>
                        </button>
                      </div>
                    </section>

                    <section className={styles.card}>
                      <h2 className={styles.cardTitle}>Chính sách giọng nói</h2>
                      <div className={styles.toggleRow}>
                        <div>
                          <strong>Bắt buộc nhân viên tự thu mẫu giọng nói</strong>
                          <small>
                            Áp dụng cho Quản lý &amp; Nhân viên khi đăng nhập (Admin doanh nghiệp được miễn).
                            Hoặc bạn có thể thêm giọng bất kỳ ai trong{" "}
                            <button
                              type="button"
                              style={{
                                background: "none",
                                border: "none",
                                padding: 0,
                                color: "var(--accent-primary)",
                                fontWeight: 600,
                                cursor: "pointer",
                                textDecoration: "underline",
                              }}
                              onClick={() => router.push("/onboarding/voice" as Route)}
                            >
                              Danh bạ giọng nói
                            </button>
                            .
                          </small>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-sm ${org.requireVoiceEnrollment ? "btn-primary" : "btn-secondary"}`}
                          onClick={() => void handleToggleVoicePolicy()}
                          disabled={busyAction}
                        >
                          {org.requireVoiceEnrollment ? "Đang bật" : "Đang tắt"}
                        </button>
                      </div>
                    </section>
                  </div>

                  <div className={styles.tabBar} role="tablist">
                    <button
                      type="button"
                      role="tab"
                      aria-selected={activeTab === "members"}
                      className={`${styles.tabBtn} ${activeTab === "members" ? styles.tabBtnActive : ""}`}
                      onClick={() => setActiveTab("members")}
                    >
                      <Users size={15} style={{ verticalAlign: "-2px", marginRight: 6 }} />
                      Nhân viên ({members.length})
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={activeTab === "departments"}
                      className={`${styles.tabBtn} ${activeTab === "departments" ? styles.tabBtnActive : ""}`}
                      onClick={() => setActiveTab("departments")}
                    >
                      <Building2 size={15} style={{ verticalAlign: "-2px", marginRight: 6 }} />
                      Phòng ban ({org.departments.length})
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={activeTab === "settings"}
                      className={`${styles.tabBtn} ${activeTab === "settings" ? styles.tabBtnActive : ""}`}
                      onClick={() => setActiveTab("settings")}
                    >
                      <Settings size={15} style={{ verticalAlign: "-2px", marginRight: 6 }} />
                      Cài đặt tổ chức
                    </button>
                  </div>

                  {activeTab === "members" ? (
                    <section className={styles.card}>
                      <div className={styles.inlineForm}>
                        <div style={{ position: "relative", flex: 1, minWidth: 200 }}>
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
                            style={{ paddingLeft: 30 }}
                            placeholder="Tìm nhân viên theo tên hoặc email..."
                            value={memberSearch}
                            onChange={(e) => setMemberSearch(e.target.value)}
                            aria-label="Tìm kiếm nhân viên"
                          />
                        </div>
                        <select
                          className="input-control"
                          value={statusFilter}
                          onChange={(e) => setStatusFilter(e.target.value as "" | MembershipStatus)}
                          aria-label="Lọc theo trạng thái thành viên"
                        >
                          <option value="">Tất cả trạng thái</option>
                          <option value="PENDING">Chờ duyệt</option>
                          <option value="ACTIVE">Đang hoạt động</option>
                          <option value="REMOVED">Đã xóa</option>
                        </select>
                        <select
                          className="input-control"
                          value={deptFilter}
                          onChange={(e) => setDeptFilter(e.target.value)}
                          aria-label="Lọc theo phòng ban"
                        >
                          <option value="">Tất cả phòng ban</option>
                          {org.departments.map((dept) => (
                            <option key={dept.id} value={dept.id}>
                              {dept.name}
                            </option>
                          ))}
                        </select>
                      </div>

                      {playingMember && voiceAudioUrl && (
                        <div className={styles.voicePlayerBar} role="region" aria-label="Trình phát mẫu giọng nói">
                          <Volume2 size={18} color="var(--accent-primary)" />
                          <div className={styles.voicePlayerMeta}>
                            <strong>Mẫu giọng: {playingMember.displayName}</strong>
                            <small>
                              {playingMember.email}
                              {typeof playingMember.voiceSampleDurationSeconds === "number"
                                ? ` · ${playingMember.voiceSampleDurationSeconds.toFixed(1)}s`
                                : ""}
                            </small>
                          </div>
                          <audio
                            key={voiceAudioUrl}
                            src={voiceAudioUrl}
                            controls
                            controlsList="nodownload noplaybackrate"
                            onContextMenu={(event) => event.preventDefault()}
                            autoPlay
                            style={{ height: 34, flex: 1, minWidth: 220 }}
                          />
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={closeVoicePlayer}
                            aria-label="Đóng trình phát mẫu giọng nói"
                          >
                            <X size={15} />
                          </button>
                        </div>
                      )}

                      <div className={styles.tableWrap}>
                        <table className={styles.table}>
                          <thead>
                            <tr>
                              <th>Nhân viên</th>
                              <th>Phòng ban</th>
                              <th>Vai trò</th>
                              <th>Giọng nói</th>
                              <th>Trạng thái</th>
                              <th>Thao tác</th>
                            </tr>
                          </thead>
                          <tbody>
                            {filteredMembers.map((member) => {
                              const isSelfSoleAdmin =
                                member.userId === user.id && member.role === "ADMIN" && adminCount <= 1;
                              return (
                              <tr key={member.userId}>
                                <td>
                                  <strong>{member.displayName}</strong>
                                  <div className="field-hint">{member.email}</div>
                                  {member.mustChangePassword && member.membershipStatus === "ACTIVE" && (
                                    <span
                                      className="status-badge is-accent"
                                      style={{ marginTop: 4 }}
                                      title="Nhân viên sẽ được yêu cầu đổi mật khẩu tạm ở lần đăng nhập kế tiếp"
                                    >
                                      Chờ đổi mật khẩu
                                    </span>
                                  )}
                                </td>
                                <td>
                                  {member.membershipStatus === "REMOVED" ? (
                                    <span>{member.departmentName || "—"}</span>
                                  ) : (
                                    <select
                                      className="input-control"
                                      value={member.departmentId ?? ""}
                                      onChange={(e) => void handleChangeMemberDept(member, e.target.value)}
                                      disabled={busyAction}
                                      aria-label={`Phòng ban của ${member.displayName}`}
                                    >
                                      <option value="">Chưa gắn phòng ban</option>
                                      {org.departments.map((dept) => (
                                        <option key={dept.id} value={dept.id}>
                                          {dept.name}
                                        </option>
                                      ))}
                                    </select>
                                  )}
                                </td>
                                <td>
                                  {member.membershipStatus === "REMOVED" ? (
                                    <span>{member.role}</span>
                                  ) : (
                                    <select
                                      className="input-control"
                                      value={member.role}
                                      onChange={(e) =>
                                        void handleChangeMemberRole(member, e.target.value as UserRole)
                                      }
                                      disabled={busyAction || isSelfSoleAdmin}
                                      title={
                                        isSelfSoleAdmin
                                          ? "Cần ít nhất 1 Admin doanh nghiệp hoạt động trong tổ chức"
                                          : "Phân quyền vai trò cho thành viên"
                                      }
                                      aria-label={`Vai trò của ${member.displayName}`}
                                    >
                                      <option value="ADMIN">Admin doanh nghiệp</option>
                                      <option value="MANAGER">Quản lý</option>
                                      <option value="MEMBER">Nhân viên</option>
                                    </select>
                                  )}
                                </td>
                                <td>
                                  <div className={styles.voiceCell}>
                                    {member.voiceEnrollmentCompleted ? (
                                      <span
                                        className={`status-badge ${
                                          member.voiceSampleQuality === "GOOD" ? "is-ok" : "is-accent"
                                        }`}
                                      >
                                        <Mic size={11} />
                                        {member.voiceSampleQuality === "LOW_VOLUME"
                                          ? "Âm lượng nhỏ"
                                          : member.voiceSampleQuality === "SHORT"
                                            ? "Mẫu ngắn"
                                            : "Đạt chuẩn"}
                                        {typeof member.voiceSampleDurationSeconds === "number"
                                          ? ` · ${member.voiceSampleDurationSeconds.toFixed(1)}s`
                                          : ""}
                                      </span>
                                    ) : (
                                      <span className="status-badge">Chưa thu</span>
                                    )}

                                    {member.voiceCollisionWarnings &&
                                      member.voiceCollisionWarnings.length > 0 && (
                                        <span
                                          className={styles.collisionBadge}
                                          title="Độ tương đồng vector giọng nói cao bất thường trong doanh nghiệp — nên nghe đối chiếu."
                                        >
                                          <AlertTriangle size={11} />
                                          Giống giọng {member.voiceCollisionWarnings[0].displayName} (
                                          {Math.round(member.voiceCollisionWarnings[0].similarity * 100)}%)
                                        </span>
                                      )}

                                    {member.membershipStatus !== "REMOVED" &&
                                      member.voiceEnrollmentCompleted && (
                                        <div className={styles.voiceActionsRow}>
                                          {member.voiceSampleAvailable && (
                                            <button
                                              type="button"
                                              className="btn btn-secondary btn-sm"
                                              onClick={() => void handleTogglePlayVoice(member)}
                                              disabled={loadingVoiceUserId === member.userId}
                                              title="Nghe lại mẫu giọng nói đã lưu (có ghi nhật ký kiểm toán)"
                                            >
                                              {loadingVoiceUserId === member.userId ? (
                                                <Loader2 size={12} className="animate-spin" />
                                              ) : playingMember?.userId === member.userId ? (
                                                <Square size={12} />
                                              ) : (
                                                <Play size={12} />
                                              )}
                                              <span>
                                                {playingMember?.userId === member.userId
                                                  ? "Dừng"
                                                  : "Nghe mẫu"}
                                              </span>
                                            </button>
                                          )}
                                          <button
                                            type="button"
                                            className="btn btn-ghost btn-sm"
                                            onClick={() => {
                                              setMemberToResetVoice(member);
                                              setResetReason("");
                                            }}
                                            disabled={busyAction}
                                            title="Xóa mẫu giọng cũ và yêu cầu nhân viên thu lại"
                                          >
                                            <RotateCcw size={12} />
                                            <span>Thu lại</span>
                                          </button>
                                        </div>
                                      )}
                                  </div>
                                </td>
                                <td>
                                  <span
                                    className={`status-badge ${
                                      member.membershipStatus === "ACTIVE"
                                        ? "is-ok"
                                        : member.membershipStatus === "PENDING"
                                          ? "is-accent"
                                          : ""
                                    }`}
                                  >
                                    {member.membershipStatus === "ACTIVE"
                                      ? "Đang hoạt động"
                                      : member.membershipStatus === "PENDING"
                                        ? "Chờ duyệt"
                                        : "Đã xóa"}
                                  </span>
                                </td>
                                <td>
                                  <div className={styles.cellActions}>
                                    {member.membershipStatus === "PENDING" && (
                                      <button
                                        type="button"
                                        className="btn btn-primary btn-sm"
                                        onClick={() => void handleApproveMember(member)}
                                        disabled={busyAction}
                                      >
                                        <UserCheck size={14} /> Duyệt
                                      </button>
                                    )}
                                    {member.userId === user.id ? (
                                      <span className="field-hint">(Bạn)</span>
                                    ) : (
                                      member.membershipStatus !== "REMOVED" && (
                                        <>
                                          <button
                                            type="button"
                                            className="btn btn-secondary btn-sm"
                                            onClick={() => setMemberToResetPassword(member)}
                                            disabled={busyAction}
                                            title="Cấp mật khẩu tạm mới cho nhân viên này"
                                          >
                                            <KeyRound size={13} />
                                            <span>Đặt lại MK</span>
                                          </button>
                                          <button
                                            type="button"
                                            className="btn btn-ghost btn-sm"
                                            onClick={() => setMemberToRemove(member)}
                                            disabled={busyAction}
                                          >
                                            <Trash2 size={14} color="var(--status-err)" />
                                            <span>Xóa</span>
                                          </button>
                                        </>
                                      )
                                    )}
                                  </div>
                                </td>
                              </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                      <p className="field-hint" style={{ margin: "10px 0 0", fontSize: "var(--text-xs)" }}>
                        <strong>Giải thích 3 vai trò:</strong> Admin doanh nghiệp (toàn quyền tổ chức, phòng ban, cấp tài khoản) · Quản lý (tạo &amp; chủ trì cuộc họp, tạo dự án, duyệt biên bản) · Nhân viên (xem cuộc họp được phân quyền, cập nhật đầu việc, hỏi đáp AI &amp; chat nội bộ).
                      </p>
                    </section>
                  ) : activeTab === "departments" ? (
                    <section className={styles.card}>
                      <form className={styles.inlineForm} onSubmit={handleCreateDepartment}>
                        <input
                          type="text"
                          className="input-control"
                          placeholder="Tên phòng ban mới (vd: Ban Marketing)"
                          value={newDeptName}
                          onChange={(e) => setNewDeptName(e.target.value)}
                          disabled={busyAction}
                        />
                        <button
                          type="submit"
                          className="btn btn-primary btn-sm"
                          disabled={busyAction || !newDeptName.trim()}
                        >
                          <Plus size={14} /> Thêm phòng ban
                        </button>
                      </form>

                      {org.departments.length === 0 ? (
                        <div
                          style={{
                            padding: "28px 16px",
                            textAlign: "center",
                            borderRadius: "var(--radius-sm)",
                            border: "1px dashed var(--hairline-strong)",
                            color: "var(--ink-secondary)",
                            fontSize: "var(--text-sm)",
                          }}
                        >
                          Chưa có phòng ban nào. Nhập tên phòng ban ở ô bên trên nếu bạn muốn chia
                          nhóm theo phòng ban.
                        </div>
                      ) : (
                        <div className={styles.tableWrap}>
                          <table className={styles.table}>
                            <thead>
                              <tr>
                                <th>Tên phòng ban</th>
                                <th>Nhân viên hoạt động</th>
                                <th>Thao tác</th>
                              </tr>
                            </thead>
                            <tbody>
                              {org.departments.map((dept) => (
                                <tr key={dept.id}>
                                  <td>
                                    <strong>{dept.name}</strong>
                                  </td>
                                  <td>
                                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                                      <CheckCircle2 size={13} color="var(--accent-primary)" />
                                      {dept.memberCount}
                                    </span>
                                  </td>
                                  <td>
                                    <div className={styles.cellActions}>
                                      <button
                                        type="button"
                                        className="btn btn-secondary btn-sm"
                                        onClick={() =>
                                          router.push(`/chat?departmentId=${dept.id}` as Route)
                                        }
                                      >
                                        <MessageSquare size={14} />
                                        <span>Nhóm chat</span>
                                      </button>
                                      <button
                                        type="button"
                                        className="btn btn-ghost btn-sm"
                                        onClick={() => setDeptToDelete(dept)}
                                        disabled={busyAction}
                                      >
                                        <Trash2 size={14} color="var(--status-err)" />
                                        <span>Xóa</span>
                                      </button>
                                    </div>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </section>
                  ) : (
                    <section className={styles.card}>
                      <h2 className={styles.cardTitle}>Cài đặt không gian làm việc</h2>
                      <form
                        onSubmit={(e) => void handleSaveOrgName(e)}
                        style={{ display: "grid", gap: 12, maxWidth: 480 }}
                      >
                        <div className="field-group">
                          <label className="field-label" htmlFor="org-name-input">
                            Tên tổ chức / Không gian làm việc
                          </label>
                          <input
                            id="org-name-input"
                            type="text"
                            className="input-control"
                            value={orgNameDraft}
                            onChange={(e) => {
                              setOrgNameDraft(e.target.value);
                              setOrgSaveNotice(null);
                            }}
                            disabled={busyAction}
                            required
                          />
                        </div>
                        {orgSaveNotice && (
                          <p role="status" style={{ margin: 0, color: "var(--status-ok)", fontSize: "var(--text-xs)" }}>
                            {orgSaveNotice}
                          </p>
                        )}
                        <div>
                          <button
                            type="submit"
                            className="btn btn-primary btn-sm"
                            disabled={
                              busyAction ||
                              !orgNameDraft.trim() ||
                              orgNameDraft.trim() === org.organizationName
                            }
                          >
                            {busyAction ? "Đang lưu..." : "Lưu tên tổ chức"}
                          </button>
                        </div>
                      </form>
                    </section>
                  )}
                </>
              )
            )}
          </>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(memberToRemove)}
        title="Xóa tài khoản nhân viên khỏi doanh nghiệp?"
        description={
          memberToRemove
            ? `Nhân viên ${memberToRemove.displayName} (${memberToRemove.email}) sẽ bị thu hồi quyền truy cập ngay lập tức và xóa dữ liệu sinh trắc học giọng nói. Lịch sử biên bản cuộc họp cũ vẫn được giữ nguyên.`
            : ""
        }
        confirmLabel="Xóa nhân viên"
        busy={busyAction}
        onConfirm={() => void handleConfirmRemoveMember()}
        onCancel={() => setMemberToRemove(null)}
      />

      <ConfirmDialog
        open={Boolean(deptToDelete)}
        title="Xóa phòng ban?"
        description={
          deptToDelete
            ? deptToDelete.memberCount > 0
              ? `Phòng ban "${deptToDelete.name}" hiện có ${deptToDelete.memberCount} nhân viên. Xác nhận xóa sẽ gỡ liên kết phòng ban của các nhân viên này.`
              : `Xác nhận xóa phòng ban "${deptToDelete.name}" khỏi doanh nghiệp.`
            : ""
        }
        confirmLabel="Xóa phòng ban"
        busy={busyAction}
        onConfirm={() => void handleDeleteDepartment()}
        onCancel={() => setDeptToDelete(null)}
      />

      <ConfirmDialog
        open={Boolean(memberToResetPassword)}
        title="Đặt lại mật khẩu tạm cho nhân viên?"
        description={
          memberToResetPassword
            ? `Hệ thống sẽ sinh mật khẩu tạm mới cho ${memberToResetPassword.displayName} (${memberToResetPassword.email}) và yêu cầu đổi mật khẩu ở lần đăng nhập kế tiếp.`
            : ""
        }
        confirmLabel="Tạo mật khẩu tạm mới"
        busy={busyAction}
        onConfirm={() => void handleConfirmResetPassword()}
        onCancel={() => setMemberToResetPassword(null)}
      />

      {createModalOpen && (
        <div
          className={styles.modalBackdrop}
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-member-title"
          onClick={(event) => {
            if (event.target === event.currentTarget && !busyAction) {
              setCreateModalOpen(false);
            }
          }}
        >
          <div className={styles.modalCard}>
            <h3 id="create-member-title">Tạo tài khoản nhân viên mới</h3>
            <p>
              Tài khoản được kích hoạt ngay ở trạng thái <strong>Đang hoạt động</strong> và tự động
              tham gia nhóm chat doanh nghiệp / phòng ban.
            </p>
            <form
              onSubmit={(e) => void handleCreateMemberSubmit(e)}
              style={{ display: "grid", gap: 12 }}
            >
              <label style={{ display: "grid", gap: 4, fontSize: "var(--text-xs)" }}>
                <span>Họ và tên *</span>
                <input
                  type="text"
                  className="input-control"
                  required
                  placeholder="Ví dụ: Nguyễn Văn An"
                  value={newMemberName}
                  onChange={(e) => setNewMemberName(e.target.value)}
                  disabled={busyAction}
                />
              </label>
              <label style={{ display: "grid", gap: 4, fontSize: "var(--text-xs)" }}>
                <span>Email đăng nhập *</span>
                <input
                  type="email"
                  className="input-control"
                  required
                  placeholder="an.nguyen@congty.vn"
                  value={newMemberEmail}
                  onChange={(e) => setNewMemberEmail(e.target.value)}
                  disabled={busyAction}
                />
              </label>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <label style={{ display: "grid", gap: 4, fontSize: "var(--text-xs)" }}>
                  <span>Vai trò</span>
                  <select
                    className="input-control"
                    value={newMemberRole}
                    onChange={(e) => setNewMemberRole(e.target.value as UserRole)}
                    disabled={busyAction}
                  >
                    <option value="MEMBER">Nhân viên</option>
                    <option value="MANAGER">Quản lý</option>
                    <option value="ADMIN">Admin doanh nghiệp</option>
                  </select>
                </label>
                <label style={{ display: "grid", gap: 4, fontSize: "var(--text-xs)" }}>
                  <span>Phòng ban</span>
                  <select
                    className="input-control"
                    value={newMemberDeptId}
                    onChange={(e) => setNewMemberDeptId(e.target.value)}
                    disabled={busyAction}
                  >
                    <option value="">Chưa gắn phòng ban</option>
                    {org?.departments.map((dept) => (
                      <option key={dept.id} value={dept.id}>
                        {dept.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label style={{ display: "grid", gap: 4, fontSize: "var(--text-xs)" }}>
                <span>Mật khẩu tạm (để trống để hệ thống tự sinh ngẫu nhiên)</span>
                <input
                  type="text"
                  className="input-control"
                  minLength={8}
                  placeholder="Tự động sinh mật khẩu mạnh 12 ký tự"
                  value={newMemberTempPassword}
                  onChange={(e) => setNewMemberTempPassword(e.target.value)}
                  disabled={busyAction}
                />
              </label>
              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  fontSize: "var(--text-xs)",
                  color: "var(--ink-secondary)",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={newMemberMustChange}
                  onChange={(e) => setNewMemberMustChange(e.target.checked)}
                  disabled={busyAction}
                />
                <span>Bắt buộc nhân viên đổi mật khẩu ở lần đăng nhập đầu tiên</span>
              </label>
              <div className={styles.modalActions}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setCreateModalOpen(false)}
                  disabled={busyAction}
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={busyAction || !newMemberName.trim() || !newMemberEmail.trim()}
                >
                  {busyAction ? "Đang tạo..." : "Tạo tài khoản"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {issuedCredential && (
        <div
          className={styles.modalBackdrop}
          role="dialog"
          aria-modal="true"
          aria-labelledby="issued-credential-title"
        >
          <div className={styles.modalCard}>
            <h3 id="issued-credential-title">{issuedCredential.title}</h3>
            <p>
              Gửi thông tin đăng nhập bên dưới cho <strong>{issuedCredential.displayName}</strong>.
              Mật khẩu tạm này chỉ hiển thị <strong>duy nhất 1 lần</strong>.
            </p>
            <div className={styles.codeBox} style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
              <div style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                Email: <strong style={{ color: "var(--ink-primary)" }}>{issuedCredential.email}</strong>
              </div>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span className={styles.codeText} style={{ fontSize: "var(--text-md)" }}>
                  {issuedCredential.temporaryPassword}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => void handleCopyIssuedCredential()}
                >
                  {copiedCredential ? <Check size={14} color="var(--status-ok)" /> : <Copy size={14} />}
                  <span>{copiedCredential ? "Đã sao chép" : "Sao chép"}</span>
                </button>
              </div>
            </div>
            {issuedCredential.mustChangePassword && (
              <p style={{ margin: 0, fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
                Nhân viên sẽ được chuyển tới màn hình đổi mật khẩu ngay khi đăng nhập lần đầu.
              </p>
            )}
            <div className={styles.modalActions}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => setIssuedCredential(null)}
              >
                Tôi đã lưu lại
              </button>
            </div>
          </div>
        </div>
      )}

      {memberToResetVoice && (
        <div
          className={styles.modalBackdrop}
          role="dialog"
          aria-modal="true"
          aria-labelledby="reset-voice-title"
          onClick={(event) => {
            if (event.target === event.currentTarget && !busyAction) {
              setMemberToResetVoice(null);
            }
          }}
        >
          <div className={styles.modalCard}>
            <h3 id="reset-voice-title">Yêu cầu thu lại mẫu giọng nói?</h3>
            <p>
              Mẫu giọng nói hiện tại của <strong>{memberToResetVoice.displayName}</strong> (
              {memberToResetVoice.email}) sẽ bị xóa khỏi hệ thống và kho lưu trữ. Nhân viên sẽ cần
              thu lại mẫu giọng mới để tiếp tục nhận diện chính xác trong cuộc họp.
            </p>
            <label style={{ display: "grid", gap: 6, fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
              <span>Lý do (tùy chọn, lưu vào nhật ký kiểm toán)</span>
              <input
                type="text"
                className="input-control"
                maxLength={300}
                placeholder="Ví dụ: Âm thanh bị rè quạt, vui lòng thu lại ở nơi yên tĩnh"
                value={resetReason}
                onChange={(e) => setResetReason(e.target.value)}
                disabled={busyAction}
              />
            </label>
            <div className={styles.modalActions}>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setMemberToResetVoice(null)}
                disabled={busyAction}
              >
                Hủy
              </button>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => void handleConfirmResetVoice()}
                disabled={busyAction}
              >
                {busyAction ? "Đang xử lý..." : "Xác nhận yêu cầu thu lại"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
