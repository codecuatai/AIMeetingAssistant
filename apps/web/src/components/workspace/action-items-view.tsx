"use client";

import { useState } from "react";
import { Plus, User, Clock, AlertTriangle, Play, CheckCircle2 } from "lucide-react";
import type { ActionItem } from "@ai-meeting/contracts";

interface ActionItemsViewProps {
  actionItems: ActionItem[];
  onSeekTo: (sourceId: string) => void;
  onUpdate: (taskId: string, update: { status?: ActionItem["status"]; assignee?: string }) => Promise<void>;
}

function priorityLabel(priority: ActionItem["priority"]): string {
  return priority === "HIGH" ? "Ưu tiên cao" : priority === "MEDIUM" ? "Bình thường" : "Có thể làm sau";
}

export function ActionItemsView({ actionItems, onSeekTo, onUpdate }: ActionItemsViewProps) {
  const [completedIds, setCompletedIds] = useState<Record<string, boolean>>({});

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
        <button className="button button-secondary" type="button">
          <Plus size={14} /> Thêm việc
        </button>
      </div>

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
