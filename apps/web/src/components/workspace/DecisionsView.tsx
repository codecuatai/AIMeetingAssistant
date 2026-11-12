/** Hiển thị quyết định đã thống nhất, mục cần xem lại và vấn đề còn bỏ ngỏ. */
"use client";

import { useState } from "react";
import { AlertCircle, CheckCircle2, HelpCircle, Play } from "lucide-react";
import type { DecisionItem } from "@ai-meeting/contracts";
import styles from "./Workspace.module.css";

interface DecisionsViewProps {
  decisions: DecisionItem[];
  sourceTimeMap?: Map<string, number>;
  onSeekTo: (sourceId: string) => void;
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

function decisionBadge(status: DecisionItem["status"]) {
  if (status === "FINAL") {
    return (
      <span className="status-badge is-ok">
        <CheckCircle2 size={12} /> Đã thống nhất
      </span>
    );
  }
  if (status === "UNRESOLVED") {
    return (
      <span className="status-badge is-err">
        <AlertCircle size={12} /> Chưa thống nhất
      </span>
    );
  }
  return (
    <span className="status-badge is-warn">
      <HelpCircle size={12} /> Cần xem lại
    </span>
  );
}

/** Liệt kê và lọc các quyết định theo mức độ đồng thuận. */
export function DecisionsView({ decisions, sourceTimeMap, onSeekTo }: DecisionsViewProps) {
  const [filter, setFilter] = useState<"ALL" | DecisionItem["status"]>("ALL");

  const filtered =
    filter === "ALL" ? decisions : decisions.filter((item) => item.status === filter);

  return (
    <section aria-label="Quyết định và kết luận cuộc họp">
      <div className={styles.paneHeader}>
        <div>
          <h2>Quyết định & điểm bỏ ngỏ ({decisions.length})</h2>
          <p>Phân biệt rõ những nội dung đã chốt chính thức với phần còn cần thống nhất thêm.</p>
        </div>

        <div className={styles.speakerChips} role="tablist" aria-label="Lọc theo trạng thái quyết định">
          {(
            [
              ["ALL", "Tất cả"],
              ["FINAL", "Đã thống nhất"],
              ["TENTATIVE", "Cần xem lại"],
              ["UNRESOLVED", "Chưa thống nhất"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={filter === value}
              className={`${styles.speakerChip} ${filter === value ? styles.active : ""}`}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className={styles.stackList}>
        {filtered.map((decision) => {
          const time = decision.sourceIds?.[0]
            ? sourceTimeMap?.get(decision.sourceIds[0])
            : undefined;
          return (
            <article className={styles.ledgerItem} key={decision.decisionId}>
              <div className={styles.ledgerItemHead}>
                {decisionBadge(decision.status)}
                {decision.sourceIds?.[0] && (
                  <button
                    type="button"
                    className="evidence-link"
                    onClick={() => onSeekTo(decision.sourceIds[0])}
                  >
                    <Play size={11} />
                    <span>
                      {time !== undefined
                        ? `Nghe đoạn quyết định · ${formatSec(time)}`
                        : "Nghe đoạn quyết định"}
                    </span>
                  </button>
                )}
              </div>

              <strong className={styles.ledgerItemTitle}>{decision.statement}</strong>
              {decision.rationale && (
                <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
                  {decision.rationale}
                </p>
              )}

              {decision.exactQuote && (
                <blockquote className={styles.quoteBlock}>“{decision.exactQuote}”</blockquote>
              )}
            </article>
          );
        })}

        {filtered.length === 0 && (
          <div className={styles.emptyPane}>
            <strong>Không có mục nào trong nhóm này</strong>
            <span>
              {decisions.length === 0
                ? "Các quyết định sẽ được cập nhật tự động sau khi phân tích xong bản ghi."
                : "Chọn Tất cả để xem lại toàn bộ danh sách."}
            </span>
          </div>
        )}
      </div>
    </section>
  );
}
