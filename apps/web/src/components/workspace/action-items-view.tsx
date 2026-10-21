/** Hiển thị và cập nhật danh sách việc cần làm. */
"use client";

import { useState } from "react";
import { Plus, User, Clock, AlertTriangle, Play, CheckCircle2 } from "lucide-react";
import type { ActionItem } from "@ai-meeting/contracts";

/** Định nghĩa dữ liệu action items view props truyền giữa các thành phần. */
interface ActionItemsViewProps {
  actionItems: ActionItem[];
  onSeekTo: (sourceId: string) => void;
  onUpdate: (taskId: string, update: { status?: ActionItem["status"]; assignee?: string }) => Promise<void>;
  onCreate: (payload: {
    taskDescription: string;
    assignee?: string | null;
    priority: ActionItem["priority"];
    category: string;
    deadlineIso?: string | null;
  }) => Promise<void>;
}

/** Đổi mức ưu tiên thành nhãn tiếng Việt. */
function priorityLabel(priority: ActionItem["priority"]): string {
  return priority === "HIGH" ? "Ưu tiên cao" : priority === "MEDIUM" ? "Bình thường" : "Có thể làm sau";
}

/** Hiển thị việc cần làm và nhận thao tác cập nhật. */
export function ActionItemsView({ actionItems, onSeekTo, onUpdate, onCreate }: ActionItemsViewProps) {
  const [completedIds, setCompletedIds] = useState<Record<string, boolean>>({});
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [taskDescription, setTaskDescription] = useState("");
  const [assignee, setAssignee] = useState("");
  const [priority, setPriority] = useState<ActionItem["priority"]>("MEDIUM");
  const [category, setCategory] = useState("Thủ công");
  const [deadline, setDeadline] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState("");

  /** Đảo trạng thái hoàn tất của một việc cần làm. */
  const toggleComplete = async (taskId: string, checked: boolean) => {
    setCompletedIds((prev) => ({ ...prev, [taskId]: checked }));
    await onUpdate(taskId, { status: checked ? "DONE" : "IN_PROGRESS" });
  };

  const unassignedCount = actionItems.filter((item) => item.isUnassigned).length;

  return (
    <section className="tab-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Theo dõi sau cuộc họp</span>
          <h2>Việc cần làm ({actionItems.length})</h2>
          <p>Kiểm tra người phụ trách và thời hạn trước khi bàn giao cho team.</p>
        </div>
        <button className="button button-secondary" type="button" onClick={() => { setCreateError(""); setShowCreateForm(true); }}>
          <Plus size={14} /> Thêm việc
        </button>
      </div>

      {showCreateForm && (
        <form
          className="action-create-form"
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
            }).then(() => {
              setTaskDescription("");
              setAssignee("");
              setDeadline("");
              setShowCreateForm(false);
              setCreateError("");
            }).catch((reason: unknown) => {
              setCreateError(reason instanceof Error ? reason.message : "Không thể thêm việc.");
            }).finally(() => setIsCreating(false));
          }}
        >
          <div className="action-create-heading">
            <div>
              <strong>Thêm việc cần làm</strong>
              <span>Việc này được lưu như một cam kết thủ công của cuộc họp.</span>
            </div>
            <button type="button" className="icon-button" aria-label="Đóng biểu mẫu" onClick={() => setShowCreateForm(false)}>×</button>
          </div>
          <label className="field-label">Nội dung công việc<input value={taskDescription} onChange={(event) => setTaskDescription(event.target.value)} placeholder="Ví dụ: Gửi báo cáo kiểm thử OAuth2" required /></label>
          <div className="action-create-grid">
            <label className="field-label">Người phụ trách<input value={assignee} onChange={(event) => setAssignee(event.target.value)} placeholder="Chưa giao" /></label>
            <label className="field-label">Hạn chót<input type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} /></label>
            <label className="field-label">Mức ưu tiên<select value={priority} onChange={(event) => setPriority(event.target.value as ActionItem["priority"])}><option value="HIGH">Ưu tiên cao</option><option value="MEDIUM">Bình thường</option><option value="LOW">Có thể làm sau</option></select></label>
            <label className="field-label">Nhóm công việc<input value={category} onChange={(event) => setCategory(event.target.value)} /></label>
          </div>
          {createError && <p className="form-error" role="alert">{createError}</p>}
          <div className="action-create-actions"><button type="button" className="button button-ghost" onClick={() => setShowCreateForm(false)}>Hủy</button><button type="submit" className="button button-primary" disabled={isCreating}>{isCreating ? "Đang lưu..." : "Lưu việc"}</button></div>
        </form>
      )}

      <div className="action-summary">
        <div>
          <strong>{actionItems.length} việc cần làm đã trích xuất</strong>
          <span>Được AI tổng hợp từ các đoạn cam kết trong buổi họp</span>
        </div>
        {unassignedCount > 0 ? (
          <span className="badge badge-danger">
            <AlertTriangle size={12} style={{ marginRight: "4px" }} /> {unassignedCount} việc chưa giao
          </span>
        ) : (
          <span className="badge badge-success">
            <CheckCircle2 size={12} style={{ marginRight: "4px" }} /> Tất cả đã có người nhận
          </span>
        )}
      </div>

      <div className="stack">
        {actionItems.map((item) => {
          const isDone = item.status === "DONE" || !!completedIds[item.taskId];
          return (
            <article
              className={`action-card ${item.isUnassigned ? "needs-review" : ""}`}
              key={item.taskId}
              style={{
                opacity: isDone ? 0.65 : 1,
                textDecoration: isDone ? "line-through" : "none",
                transition: "opacity 0.2s ease, text-decoration 0.2s ease",
              }}
            >
              <div className="action-card-header">
                <input
                  type="checkbox"
                  checked={isDone}
                  onChange={(event) => { void toggleComplete(item.taskId, event.target.checked); }}
                  aria-label={`Đánh dấu hoàn thành: ${item.taskDescription}`}
                  style={{
                    width: "16px",
                    height: "16px",
                    cursor: "pointer",
                    accentColor: "var(--brand)",
                  }}
                />
                <span className={`priority-dot priority-${item.priority.toLowerCase()}`} />
                <span className="action-category">{item.category}</span>
                <span className="badge badge-neutral">{priorityLabel(item.priority)}</span>
              </div>

              <strong>{item.taskDescription}</strong>

              <div className="action-meta">
                <span style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                  <User size={13} color="var(--muted)" />
                  {item.assignee ? <strong>{item.assignee}</strong> : <span style={{ color: "var(--danger)" }}>Chưa giao người nhận</span>}
                </span>

                <span style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                  <Clock size={13} color="var(--muted)" />
                  {item.deadlineIso
                    ? new Intl.DateTimeFormat("vi-VN", {
                        day: "2-digit",
                        month: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                      }).format(new Date(item.deadlineIso))
                    : "Chưa có hạn chót"}
                </span>

                {item.sourceIds?.[0] && (
                  <button
                    type="button"
                    className="listen-button"
                    onClick={() => onSeekTo(item.sourceIds[0])}
                  >
                    <Play size={11} /> Nghe đoạn giao việc
                  </button>
                )}
              </div>

              {item.isUnassigned && !isDone && (
                <div className="warning-line">
                  <AlertTriangle size={13} /> Chưa có người nhận · Cần chỉ định người phụ trách
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => {
                      const assignee = window.prompt("Nhập người phụ trách", "");
                      if (assignee?.trim()) void onUpdate(item.taskId, { assignee: assignee.trim() });
                    }}
                  >
                    Chỉ định
                  </button>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
