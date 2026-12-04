/** Trang Danh sách Dự án: xem các dự án được phân công và tạo dự án mới giao cho Manager. */
"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { Briefcase, Loader2, Plus, Search, UserCheck, X } from "lucide-react";
import type { AssignableOrgMember, ProjectSummary } from "@ai-meeting/contracts";
import { AppShell } from "../../components/layout/app-shell";
import { useAuth } from "../../features/auth/auth-context";
import { api } from "../../features/meetings/api";
import styles from "./Projects.module.css";

export default function ProjectsPage() {
  const { user } = useAuth();
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [members, setMembers] = useState<AssignableOrgMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [createdNotice, setCreatedNotice] = useState<{ id: string; name: string } | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [managerUserId, setManagerUserId] = useState("");
  const [creating, setCreating] = useState(false);

  const canCreate = Boolean(
    user && (user.role === "OWNER" || user.role === "ADMIN" || user.role === "HOST"),
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [projectList, assignable] = await Promise.all([
        api.listProjects(),
        api.listAssignableProjectMembers().catch(() => []),
      ]);
      setProjects(projectList);
      setMembers(assignable);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách dự án.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim() || creating) return;
    setCreating(true);
    setError(null);
    try {
      const created = await api.createProject({
        name: name.trim(),
        code: code.trim() || null,
        description: description.trim() || null,
        managerUserId: managerUserId || user?.id || null,
      });
      setProjects((prev) => [created, ...prev]);
      setCreatedNotice({ id: created.id, name: created.name });
      setName("");
      setCode("");
      setDescription("");
      setManagerUserId("");
      setShowCreate(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tạo dự án mới.");
    } finally {
      setCreating(false);
    }
  };

  const filteredProjects = projects.filter((proj) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return `${proj.name} ${proj.code ?? ""} ${proj.description ?? ""} ${proj.managerDisplayName ?? ""}`
      .toLowerCase()
      .includes(q);
  });

  return (
    <AppShell>
      <main className={styles.page}>
        <div className={styles.header}>
          <div>
            <h1>Dự án</h1>
            <p>
              Mỗi dự án gom toàn bộ cuộc họp, quyết định, việc cần làm và hỏi đáp AI xuyên suốt cho
              Quản lý dự án và nhóm phụ trách.
            </p>
          </div>
          {canCreate && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setShowCreate((prev) => !prev)}
            >
              {showCreate ? <X size={16} /> : <Plus size={16} />}
              <span>{showCreate ? "Đóng biểu mẫu" : "Tạo dự án mới"}</span>
            </button>
          )}
        </div>

        {createdNotice && (
          <div
            role="status"
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              padding: "10px 14px",
              borderRadius: 10,
              border: "1px solid var(--status-ok)",
              background: "var(--status-ok-bg, rgba(16, 185, 129, 0.08))",
              fontSize: "var(--text-sm)",
            }}
          >
            <span>
              Đã tạo dự án <strong>{createdNotice.name}</strong> thành công.
            </span>
            <Link
              href={`/projects/${createdNotice.id}` as Route}
              className="btn btn-primary btn-sm"
            >
              Mở dự án ngay →
            </Link>
          </div>
        )}

        {error && (
          <div className={styles.errorBox} role="alert">
            {error}
          </div>
        )}

        {showCreate && canCreate && (
          <form className={styles.card} onSubmit={handleCreate}>
            <strong style={{ fontSize: "var(--text-md)" }}>Tạo dự án mới &amp; giao Quản lý dự án phụ trách</strong>
            <div className={styles.formGrid}>
              <label className={styles.fieldGroup}>
                <span>Tên dự án *</span>
                <input
                  type="text"
                  className="input-control"
                  placeholder="Vd: Triển khai Mobile App Q4"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  disabled={creating}
                  required
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Mã dự án (tùy chọn)</span>
                <input
                  type="text"
                  className="input-control"
                  placeholder="Vd: APP-Q4"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  disabled={creating}
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Quản lý dự án phụ trách</span>
                <select
                  className="input-control"
                  value={managerUserId || user?.id || ""}
                  onChange={(e) => setManagerUserId(e.target.value)}
                  disabled={creating}
                >
                  {members.length === 0 && user && (
                    <option value={user.id}>{user.displayName} (Bạn)</option>
                  )}
                  {members.map((m) => (
                    <option key={m.userId} value={m.userId}>
                      {m.displayName}
                      {m.userId === user?.id ? " (Bạn)" : ""}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label className={styles.fieldGroup}>
              <span>Mô tả ngắn (tùy chọn)</span>
              <input
                type="text"
                className="input-control"
                placeholder="Mục tiêu, phạm vi hoặc khách hàng của dự án..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                disabled={creating}
              />
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowCreate(false)}
                disabled={creating}
              >
                Hủy
              </button>
              <button type="submit" className="btn btn-primary" disabled={creating || !name.trim()}>
                {creating && <Loader2 size={14} className="animate-spin" />}
                <span>{creating ? "Đang tạo..." : "Tạo dự án"}</span>
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <div className={styles.emptyState}>
            <Loader2 size={20} className="animate-spin" />
            <span>Đang tải danh sách dự án...</span>
          </div>
        ) : projects.length === 0 ? (
          <div className={styles.emptyState}>
            <Briefcase size={24} color="var(--accent-primary)" />
            <strong>Chưa có dự án nào</strong>
            <span>
              Tạo dự án đầu tiên để gom các cuộc họp liên quan, theo dõi việc cần làm &amp; quyết định
              xuyên suốt và hỏi đáp AI trên toàn dự án.
            </span>
            {canCreate && !showCreate && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => setShowCreate(true)}
              >
                <Plus size={14} /> Tạo dự án đầu tiên
              </button>
            )}
          </div>
        ) : (
          <>
            <div style={{ position: "relative", maxWidth: 360 }}>
              <Search
                size={14}
                style={{
                  position: "absolute",
                  left: 11,
                  top: "50%",
                  transform: "translateY(-50%)",
                  color: "var(--ink-faint)",
                  pointerEvents: "none",
                }}
              />
              <input
                type="search"
                className="input-control"
                style={{ paddingLeft: 32, minHeight: 38 }}
                placeholder="Tìm dự án theo tên, mã hoặc quản lý..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <section className={styles.grid} aria-label="Danh sách dự án">
              {filteredProjects.map((proj) => (
                <Link
                  key={proj.id}
                  href={`/projects/${proj.id}` as Route}
                  className={styles.projectCard}
                >
                  <div className={styles.projectCardTitle}>
                    <strong>{proj.name}</strong>
                    {proj.code && <span className={styles.projectCode}>{proj.code}</span>}
                  </div>
                  {proj.description && <p className={styles.projectCardDesc}>{proj.description}</p>}
                  <div className={styles.rowMeta}>
                    <UserCheck size={13} color="var(--accent-primary)" />
                    <span>Quản lý dự án: {proj.managerDisplayName ?? "Chưa gán"}</span>
                  </div>
                  <div className={styles.statStrip}>
                    <span>
                      <strong>{proj.meetingCount}</strong> cuộc họp
                    </span>
                    <span>
                      <strong>{proj.openActionCount}</strong> việc mở
                    </span>
                    <span>
                      <strong>{proj.decisionCount}</strong> quyết định
                    </span>
                    <span>
                      <strong>{proj.memberCount}</strong> thành viên
                    </span>
                  </div>
                </Link>
              ))}
              {filteredProjects.length === 0 && (
                <div className={styles.emptyState}>
                  <strong>Không tìm thấy dự án phù hợp với “{search}”</strong>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </AppShell>
  );
}
