/** Hiển thị quyết định đã thống nhất, mục cần xem lại và vấn đề còn bỏ ngỏ. */
"use client";

import { useState } from "react";
import { AlertCircle, CheckCircle2, HelpCircle, Play, Plus } from "lucide-react";
import type { DecisionItem } from "@ai-meeting/contracts";
import styles from "./Workspace.module.css";

interface DecisionsViewProps {
  decisions: DecisionItem[];
  sourceTimeMap?: Map<string, number>;
  onSeekTo: (sourceId: string) => void;
  isProcessed?: boolean;
  onCreate?: (payload: {
    title: string;
    status: "FINAL" | "TENTATIVE" | "UNRESOLVED";
    rationale?: string | null;
  }) => Promise<void>;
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
export function DecisionsView({
  decisions,
  sourceTimeMap,
  onSeekTo,
  isProcessed,
  onCreate,
}: DecisionsViewProps) {
  const [filter, setFilter] = useState<"ALL" | DecisionItem["status"]>("ALL");
  const [adding, setAdding] = useState(false);
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState<"FINAL" | "TENTATIVE" | "UNRESOLVED">("FINAL");
  const [rationale, setRationale] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filtered =
    filter === "ALL" ? decisions : decisions.filter((item) => item.status === filter);

  async function handleAdd(event: React.FormEvent) {
    event.preventDefault();
    if (!onCreate || !title.trim() || saving) return;
    setSaving(true);
    setError(null);
    try {
      await onCreate({
        title: title.trim(),
        status,
        rationale: rationale.trim() || null,
      });
      setTitle("");
      setRationale("");
      setStatus("FINAL");
      setAdding(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể thêm quyết định.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-label="Quyết định và kết luận cuộc họp">
      <div className={styles.paneHeader}>
        <div>
          <h2>Quyết định &amp; điểm bỏ ngỏ ({decisions.length})</h2>
          <p>Phân biệt rõ những nội dung đã chốt chính thức với phần còn cần thống nhất thêm.</p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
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

          {onCreate && isProcessed && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setAdding((v) => !v)}
            >
              <Plus size={14} />
              <span>Thêm quyết định</span>
            </button>
          )}
        </div>
      </div>

      {adding && onCreate && (
        <form
          onSubmit={(e) => void handleAdd(e)}
          className={styles.ledgerItem}
          style={{ marginBottom: 14, display: "grid", gap: 10 }}
        >
          <strong style={{ fontSize: "var(--text-sm)" }}>Thêm quyết định / điểm bỏ ngỏ thủ công</strong>
          <input
            type="text"
            className="input-control"
            placeholder="Nội dung quyết định hoặc vấn đề cần chốt..."
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <div style={{ display: "grid", gridTemplateColumns: "200px 1fr", gap: 10 }}>
            <select
              className="input-control"
              value={status}
              onChange={(e) => setStatus(e.target.value as "FINAL" | "TENTATIVE" | "UNRESOLVED")}
            >
              <option value="FINAL">Đã thống nhất</option>
              <option value="TENTATIVE">Cần xem lại</option>
              <option value="UNRESOLVED">Chưa thống nhất</option>
            </select>
            <input
              type="text"
              className="input-control"
              placeholder="Ghi chú / căn cứ bổ sung (tùy chọn)"
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
            />
          </div>
          {error && <p role="alert" style={{ margin: 0, color: "var(--status-err)", fontSize: "var(--text-xs)" }}>{error}</p>}
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAdding(false)}>
              Hủy
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={saving || !title.trim()}>
              {saving ? "Đang lưu..." : "Lưu quyết định"}
            </button>
          </div>
        </form>
      )}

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
                ? isProcessed
                  ? "Chưa ghi nhận quyết định nào từ cuộc họp này. Bạn có thể bấm «Thêm quyết định» để bổ sung thủ công."
                  : "Các quyết định sẽ được cập nhật tự động sau khi phân tích xong bản ghi."
                : "Chọn Tất cả để xem lại toàn bộ danh sách."}
            </span>
          </div>
        )}
      </div>
    </section>
  );
}
