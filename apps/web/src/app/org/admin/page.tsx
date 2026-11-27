/** Trang quản trị nội bộ cho Admin doanh nghiệp/team: mã mời, phòng ban và duyệt/xóa nhân viên. */
"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import {
  Building2,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  MessageSquare,
  Mic,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  UserCheck,
  Users,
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

type AdminTab = "members" | "departments";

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
  const [newDeptName, setNewDeptName] = useState("");
  const [busyAction, setBusyAction] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);

  const [memberToRemove, setMemberToRemove] = useState<OrganizationMember | null>(null);
  const [deptToDelete, setDeptToDelete] = useState<DepartmentAdmin | null>(null);

  const isOrgAdmin = user?.role === "OWNER" || user?.role === "ADMIN";

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login?redirect=/org/admin" as Route);
    }
  }, [isLoading, isAuthenticated, router]);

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

  const handleCopyCode = async () => {
    if (!org?.companyCode) return;
    await navigator.clipboard.writeText(org.companyCode).catch(() => undefined);
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 2000);
  };

  const handleRotateCode = async () => {
    setBusyAction(true);
    setError(null);
    try {
      const updated = await api.rotateCompanyCode();
      setOrg(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo lại mã doanh nghiệp.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleTogglePolicy = async (field: "requireMemberApproval" | "requireVoiceEnrollment") => {
    if (!org) return;
    setBusyAction(true);
    setError(null);
    try {
      const updated = await api.updateOrganization({ [field]: !org[field] });
      setOrg(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật chính sách.");
    } finally {
      setBusyAction(false);
    }
  };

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
            <h1>Quản trị {org?.workspaceType === "TEAM" ? "Nhóm Teamwork" : "Doanh nghiệp"}</h1>
            <p>
              Quản lý mã mời, phòng ban, phê duyệt nhân viên và chính sách giọng nói trong phạm vi{" "}
              <strong>{org?.organizationName ?? user.organizationName}</strong>.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => void loadData()}
            disabled={loading}
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            <span>Làm mới</span>
          </button>
        </header>

        {!isOrgAdmin ? (
          <div className={styles.card}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <ShieldAlert size={20} color="var(--status-err)" />
              <strong>Không đủ quyền truy cập</strong>
            </div>
            <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
              Chỉ tài khoản Quản trị viên nội bộ (`ADMIN` / `OWNER`) của doanh nghiệp mới có thể
              quản lý phòng ban và nhân sự.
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
                      <h2 className={styles.cardTitle}>Mã doanh nghiệp / Mã mời nhân viên</h2>
                      <div className={styles.codeBox}>
                        <span className={styles.codeText}>{org.companyCode}</span>
                        <div className={styles.cellActions}>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={handleCopyCode}
                          >
                            {copiedCode ? (
                              <Check size={14} color="var(--status-ok)" />
                            ) : (
                              <Copy size={14} />
                            )}
                            <span>{copiedCode ? "Đã chép" : "Sao chép"}</span>
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={handleRotateCode}
                            disabled={busyAction}
                          >
                            <RefreshCw size={14} />
                            <span>Đổi mã mới</span>
                          </button>
                        </div>
                      </div>
                      <div className={styles.statRow}>
                        <span>
                          Đang hoạt động: <strong>{org.memberCount}</strong>
                        </span>
                        <span>
                          Chờ duyệt: <strong>{org.pendingCount}</strong>
                        </span>
                        <span>
                          Phòng ban: <strong>{org.departments.length}</strong>
                        </span>
                      </div>
                    </section>

                    <section className={styles.card}>
                      <h2 className={styles.cardTitle}>Chính sách tham gia</h2>
                      <div className={styles.toggleRow}>
                        <div>
                          <strong>Yêu cầu Admin duyệt nhân viên mới</strong>
                          <small>Nhân viên nhập mã sẽ ở trạng thái PENDING cho tới khi được duyệt.</small>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-sm ${org.requireMemberApproval ? "btn-primary" : "btn-ghost"}`}
                          onClick={() => handleTogglePolicy("requireMemberApproval")}
                          disabled={busyAction}
                        >
                          {org.requireMemberApproval ? "Đang bật" : "Đang tắt"}
                        </button>
                      </div>
                      <div className={styles.toggleRow}>
                        <div>
                          <strong>Bắt buộc thu mẫu giọng nói</strong>
                          <small>Nhân viên cần đăng ký voiceprint trước khi vào trang cuộc họp.</small>
                        </div>
                        <button
                          type="button"
                          className={`btn btn-sm ${org.requireVoiceEnrollment ? "btn-primary" : "btn-ghost"}`}
                          onClick={() => handleTogglePolicy("requireVoiceEnrollment")}
                          disabled={busyAction}
                        >
                          {org.requireVoiceEnrollment ? "Bắt buộc" : "Tùy chọn"}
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
                  </div>

                  {activeTab === "members" ? (
                    <section className={styles.card}>
                      <div className={styles.inlineForm}>
                        <select
                          className="input-control"
                          value={statusFilter}
                          onChange={(e) => setStatusFilter(e.target.value as "" | MembershipStatus)}
                          aria-label="Lọc theo trạng thái thành viên"
                        >
                          <option value="">Tất cả trạng thái</option>
                          <option value="PENDING">Chờ duyệt (PENDING)</option>
                          <option value="ACTIVE">Đang hoạt động (ACTIVE)</option>
                          <option value="REMOVED">Đã xóa (REMOVED)</option>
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
                            {members.map((member) => (
                              <tr key={member.userId}>
                                <td>
                                  <strong>{member.displayName}</strong>
                                  <div className="field-hint">{member.email}</div>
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
                                      disabled={busyAction}
                                      aria-label={`Vai trò của ${member.displayName}`}
                                    >
                                      <option value="ADMIN">ADMIN</option>
                                      <option value="OWNER">OWNER</option>
                                      <option value="HOST">HOST</option>
                                      <option value="PARTICIPANT">PARTICIPANT</option>
                                      <option value="REVIEWER">REVIEWER</option>
                                    </select>
                                  )}
                                </td>
                                <td>
                                  {member.voiceEnrollmentCompleted ? (
                                    <span className="status-badge is-ok">
                                      <Mic size={11} /> Đã thu mẫu
                                    </span>
                                  ) : (
                                    <span className="status-badge">Chưa thu</span>
                                  )}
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
                                    {member.membershipStatus}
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
                                    {member.membershipStatus !== "REMOVED" &&
                                      member.userId !== user.id && (
                                        <button
                                          type="button"
                                          className="btn btn-ghost btn-sm"
                                          onClick={() => setMemberToRemove(member)}
                                          disabled={busyAction}
                                        >
                                          <Trash2 size={14} color="var(--status-err)" />
                                          <span>Xóa</span>
                                        </button>
                                      )}
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  ) : (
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

                      <div className={styles.tableWrap}>
                        <table className={styles.table}>
                          <thead>
                            <tr>
                              <th>Tên phòng ban</th>
                              <th>Slug</th>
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
                                  <code>{dept.slug}</code>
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
    </AppShell>
  );
}
