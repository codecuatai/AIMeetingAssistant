/** Hiển thị các quyết định và trạng thái xác nhận. */
"use client";

import { Play, CheckCircle2, AlertCircle, HelpCircle } from "lucide-react";
import type { DecisionItem } from "@ai-meeting/contracts";

/** Định nghĩa dữ liệu decisions view props truyền giữa các thành phần. */
interface DecisionsViewProps {
  decisions: DecisionItem[];
  onSeekTo: (sourceId: string) => void;
}

/** Chọn nhãn trạng thái cho quyết định. */
function decisionBadge(status: DecisionItem["status"]) {
  if (status === "FINAL") {
    return (
      <span className="badge badge-success" style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
        <CheckCircle2 size={12} /> Đã thống nhất
      </span>
    );
  }
  if (status === "UNRESOLVED") {
    return (
      <span className="badge badge-danger" style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
        <AlertCircle size={12} /> Chưa thống nhất
      </span>
    );
  }
  return (
    <span className="badge badge-warning" style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
      <HelpCircle size={12} /> Cần xem lại
    </span>
  );
}

/** Liệt kê quyết định cùng mức độ đã chốt. */
export function DecisionsView({ decisions, onSeekTo }: DecisionsViewProps) {
  return (
    <section className="tab-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Những điều cả nhóm đã thảo luận</span>
          <h2>Quyết định & Kết luận ({decisions.length})</h2>
          <p>Phân biệt rõ ràng điều đã chốt chính thức và điều còn đang tranh luận.</p>
        </div>
      </div>

      <div className="stack">
        {decisions.map((decision) => (
          <article className="decision-card" key={decision.decisionId}>
            <div className="decision-card-header">
              {decisionBadge(decision.status)}
              {decision.sourceIds?.[0] && (
                <button
                  type="button"
                  className="listen-button"
                  onClick={() => onSeekTo(decision.sourceIds[0])}
                >
                  <Play size={11} /> Nghe đoạn quyết định
                </button>
              )}
            </div>

            <strong>{decision.statement}</strong>
            <p>{decision.rationale}</p>

            {decision.exactQuote && (
              <blockquote
                style={{
                  margin: "10px 0 0",
                  padding: "8px 12px",
                  borderLeft: "3px solid var(--border-strong)",
                  backgroundColor: "var(--surface-soft)",
                  fontSize: "12px",
                  color: "var(--text-secondary)",
                  borderRadius: "0 6px 6px 0",
                  fontStyle: "italic",
                }}
              >
                &ldquo;{decision.exactQuote}&rdquo;
              </blockquote>
            )}
          </article>
        ))}

        {decisions.length === 0 && (
          <div className="empty-state">
            <strong>Chưa có quyết định nào được ghi nhận</strong>
            <span>Hệ thống sẽ tự động cập nhật sau khi phân tích xong biên bản.</span>
          </div>
        )}
      </div>
    </section>
  );
}
