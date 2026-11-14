/** Quản lý, hoàn thành, chỉ định người phụ trách và thêm việc cần làm sau cuộc họp. */
"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Play, Plus, User, X } from "lucide-react";
import type { ActionItem } from "@ai-meeting/contracts";
import styles from "./Workspace.module.css";

interface ActionItemsViewProps {
  actionItems: ActionItem[];
  sourceTimeMap?: Map<string, number>;
  onSeekTo: (sourceId: string) => void;
  onUpdate: (
    taskId: string,
    update: { status?: ActionItem["status"]; assignee?: string },
  ) => Promise<void>;
  onCreate: (payload: {
    taskDescription: string;
    assignee?: string | null;
    priority: ActionItem["priority"];
    category: string;
    deadlineIso?: string | null;
  }) => Promise<void>;
}

function priorityLabel(priority: ActionItem["priority"]): string {
  return priority === "HIGH" ? "Ưu tiên cao" : priority === "MEDIUM" ? "Bình thường" : "Thấp";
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

/** Danh sách việc cần làm gắn mốc nghe lại và chỉnh sửa người phụ trách trực tiếp. */
export function ActionItemsView({
  actionItems,
  sourceTimeMap,
  onSeekTo,
  onUpdate,
  onCreate,
}: ActionItemsViewProps) {
  const [completedIds, setCompletedIds] = useState<Record<string, boolean>>({});
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [taskDescription, setTaskDescription] = useState("");
  const [assignee, setAssignee] = useState("");
  const [priority, setPriority] = useState<ActionItem["priority"]>("MEDIUM");
  const [category, setCategory] = useState("Thủ công");
  const [deadline, setDeadline] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState("");

  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [assigneeDraft, setAssigneeDraft] = useState("");
  const [savingAssignee, setSavingAssignee] = useState(false);

  const toggleComplete = async (taskId: string, checked: boolean) => {
    setCompletedIds((prev) => ({ ...prev, [taskId]: checked }));
    await onUpdate(taskId, { status: checked ? "DONE" : "IN_PROGRESS" });
  };

  const saveInlineAssignee = async (taskId: string) => {
    const trimmed = assigneeDraft.trim();
    if (!trimmed || savingAssignee) return;
    setSavingAssignee(true);
    try {
      await onUpdate(taskId, { assignee: trimmed });
      setEditingTaskId(null);
      setAssigneeDraft("");
    } finally {
      setSavingAssignee(false);
    }
  };

  const unassignedCount = actionItems.filter((item) => item.isUnassigned).length;

  return (
    <section aria-label="Danh sách việc cần làm">
      <div className={styles.paneHeader}>
        <div>
          <h2>Việc cần làm ({actionItems.length})</h2>
          <p>Rà soát người phụ trách, hạn hoàn thành và nghe lại đoạn giao việc trong cuộc họp.</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {actionItems.length > 0 &&
            (unassignedCount > 0 ? (
              <span className="status-badge is-err">
                <AlertTriangle size={12} /> {unassignedCount} việc chưa giao
              </span>
            ) : (
              <span className="status-badge is-ok">
                <CheckCircle2 size={12} /> Đã giao đủ người nhận
              </span>
            ))}
          <button
            className="btn btn-primary btn-sm"
            type="button"
            onClick={() => {
              setCreateError("");
              setShowCreateForm(true);
            }}
          >
            <Plus size={14} />
            <span>Thêm việc</span>
          </button>
        </div>
      </div>

      {showCreateForm && (
        <form
          className={styles.createForm}
          onSubmit={(event) => {
            event.preventDefault();
            const description = taskDescription.trim();
            if (!description) return;
            setIsCreating(true);
            void onCreate({
              taskDescription: description,
              assignee: assignee.trim() || null,
              priority,
              category: category.trim() || "Thủ công",
              deadlineIso: deadline ? new Date(deadline).toISOString() : null,
            })
              .then(() => {
                setTaskDescription("");
                setAssignee("");
                setDeadline("");
                setShowCreateForm(false);
                setCreateError("");
              })
              .catch((reason: unknown) => {
                setCreateError(reason instanceof Error ? reason.message : "Không thể thêm việc.");
              })
              .finally(() => setIsCreating(false));
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <strong style={{ fontSize: "var(--text-sm)" }}>Thêm đầu việc mới</strong>
            <button
              type="button"
              className={styles.copyBtn}
              aria-label="Đóng biểu mẫu thêm việc"
              onClick={() => setShowCreateForm(false)}
            >
              <X size={14} />
            </button>
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="new-task-desc">
              Nội dung công việc
            </label>
            <input
              id="new-task-desc"
              className="input-control"
              value={taskDescription}
              onChange={(event) => setTaskDescription(event.target.value)}
              placeholder="Ví dụ: Gửi bản dự thảo cho nhóm thiết kế"
              required
            />
          </div>

          <div className={styles.createGrid}>
            <div className="field-group">
              <label className="field-label" htmlFor="new-task-assignee">
                Người phụ trách
              </label>
              <input
                id="new-task-assignee"
                className="input-control"
                value={assignee}
                onChange={(event) => setAssignee(event.target.value)}
                placeholder="Để trống nếu chưa giao"
              />
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="new-task-deadline">
                Hạn hoàn thành
              </label>
              <input
                id="new-task-deadline"
                type="datetime-local"
                className="input-control"
                value={deadline}
                onChange={(event) => setDeadline(event.target.value)}
              />
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="new-task-priority">
                Mức ưu tiên
              </label>
              <select
                id="new-task-priority"
                className="input-control"
                value={priority}
                onChange={(event) => setPriority(event.target.value as ActionItem["priority"])}
              >
                <option value="HIGH">Ưu tiên cao</option>
                <option value="MEDIUM">Bình thường</option>
                <option value="LOW">Thấp</option>
              </select>
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="new-task-cat">
                Nhóm công việc
              </label>
              <input
                id="new-task-cat"
                className="input-control"
                value={category}
                onChange={(event) => setCategory(event.target.value)}
              />
            </div>
          </div>

          {createError && (
            <p role="alert" style={{ margin: 0, fontSize: "var(--text-xs)", color: "var(--status-err)" }}>
              {createError}
            </p>
          )}

          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setShowCreateForm(false)}
            >
              Hủy
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={isCreating}>
              {isCreating ? "Đang lưu..." : "Lưu việc"}
            </button>
          </div>
        </form>
      )}

      <div className={styles.stackList}>
        {actionItems.map((item) => {
          const isDone = item.status === "DONE" || Boolean(completedIds[item.taskId]);
          const isEditingThis = editingTaskId === item.taskId;
          const time = item.sourceIds?.[0] ? sourceTimeMap?.get(item.sourceIds[0]) : undefined;

          return (
            <article
              key={item.taskId}
              className={`${styles.ledgerItem} ${item.isUnassigned && !isDone ? styles.isAlert : ""} ${isDone ? styles.isDone : ""}`}
            >
              <div className={styles.ledgerItemHead}>
                <label
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    cursor: "pointer",
                    minWidth: 0,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={isDone}
                    onChange={(event) => {
                      void toggleComplete(item.taskId, event.target.checked);
                    }}
                    aria-label={`Đánh dấu hoàn thành: ${item.taskDescription}`}
                    style={{ width: 16, height: 16, accentColor: "var(--accent-primary)" }}
                  />
                  <span
                    className={styles.ledgerItemTitle}
                    style={{ textDecoration: isDone ? "line-through" : "none" }}
                  >
                    {item.taskDescription}
                  </span>
                </label>

                <span
                  className={`status-badge ${
                    item.priority === "HIGH"
                      ? "is-err"
                      : item.priority === "MEDIUM"
                        ? "is-warn"
                        : "is-neutral"
                  }`}
                >
                  {priorityLabel(item.priority)}
                </span>
              </div>

              <div className={styles.ledgerItemMeta}>
                <span className={styles.metaItem}>
                  <User size={13} />
                  {item.assignee ? (
                    <strong>{item.assignee}</strong>
                  ) : (
                    <span style={{ color: "var(--status-err)", fontWeight: 600 }}>
                      Chưa có người nhận
                    </span>
                  )}
                </span>

                <span className={styles.metaItem}>
                  <Clock size={13} />
                  <span>
                    {item.deadlineIso
                      ? new Intl.DateTimeFormat("vi-VN", {
                          day: "2-digit",
                          month: "2-digit",
                          hour: "2-digit",
                          minute: "2-digit",
                        }).format(new Date(item.deadlineIso))
                      : "Chưa có hạn"}
                  </span>
                </span>

                <span>{item.category}</span>

                {item.sourceIds?.[0] && (
                  <button
                    type="button"
                    className="evidence-link"
                    onClick={() => onSeekTo(item.sourceIds[0])}
                  >
                    <Play size={11} />
                    <span>
                      {time !== undefined
                        ? `Nghe đoạn giao việc · ${formatSec(time)}`
                        : "Nghe đoạn giao việc"}
                    </span>
                  </button>
                )}
              </div>

              {item.isUnassigned && !isDone && (
                <div className={styles.inlineAssignRow}>
                  {isEditingThis ? (
                    <>
                      <input
                        type="text"
                        value={assigneeDraft}
                        onChange={(event) => setAssigneeDraft(event.target.value)}
                        placeholder="Nhập tên người phụ trách..."
                        className="input-control"
                        style={{ minHeight: 32, maxWidth: 240, padding: "4px 10px" }}
                        autoFocus
                        onKeyDown={(event) => {
                          if (event.key === "Enter") {
                            event.preventDefault();
                            void saveInlineAssignee(item.taskId);
                          } else if (event.key === "Escape") {
                            setEditingTaskId(null);
                          }
                        }}
                      />
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={!assigneeDraft.trim() || savingAssignee}
                        onClick={() => void saveInlineAssignee(item.taskId)}
                      >
                        {savingAssignee ? "Đang lưu..." : "Lưu"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => setEditingTaskId(null)}
                      >
                        Hủy
                      </button>
                    </>
                  ) : (
                    <>
                      <span style={{ fontSize: "var(--text-xs)", color: "var(--status-err)" }}>
                        Cần bổ sung người phụ trách trước khi chốt biên bản
                      </span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          setEditingTaskId(item.taskId);
                          setAssigneeDraft("");
                        }}
                      >
                        Chỉ định người nhận
                      </button>
                    </>
                  )}
                </div>
              )}
            </article>
          );
        })}

        {actionItems.length === 0 && (
          <div className={styles.emptyPane}>
            <strong>Chưa có việc cần làm nào</strong>
            <span>Bạn có thể thêm việc thủ công hoặc chờ hệ thống phân tích xong bản ghi.</span>
          </div>
        )}
      </div>
    </section>
  );
}
