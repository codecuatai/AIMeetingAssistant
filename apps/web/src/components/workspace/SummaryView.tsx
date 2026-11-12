/** Bản tóm tắt ngắn theo từng chủ đề thảo luận. */
"use client";

import {
  CalendarDays,
  Clock3,
  Loader2,
  Play,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import type { MeetingOutput } from "@ai-meeting/contracts";
import styles from "./Workspace.module.css";

interface SummaryViewProps {
  output: MeetingOutput["executiveSummary8Groups"];
  meetingTitle: string;
  anchorDatetime: string;
  durationSeconds: number;
  speakerCount: number;
  transcriptCount: number;
  sourceTimeMap?: Map<string, number>;
  onSeekTo: (sourceId: string) => void;
  failed?: boolean;
  failureReason?: string | null;
  processing?: boolean;
  readyToGenerate?: boolean;
  onRetry: () => void;
  retrying?: boolean;
  retryError?: string | null;
}

function formatSec(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const remainder = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${remainder}`;
}

function briefDiscussion(value: string): string {
  const text = value.replace(/\s+/g, " ").trim();
  if (text.length <= 280) return text;
  const sentences = text.match(/[^.!?]+[.!?]?/g) ?? [text];
  const firstTwo = sentences.slice(0, 2).join(" ").trim();
  const preview = firstTwo.length >= 80 ? firstTwo : text;
  if (preview.length <= 280) return `${preview}…`;
  const cut = preview.slice(0, 281).lastIndexOf(" ");
  return `${preview.slice(0, cut > 160 ? cut : 280).trimEnd()}…`;
}

export function SummaryView({
  output,
  meetingTitle,
  anchorDatetime,
  durationSeconds,
  sourceTimeMap,
  onSeekTo,
  failed,
  failureReason,
  processing,
  readyToGenerate,
  onRetry,
  retrying,
  retryError,
}: SummaryViewProps) {
  const discussionItems = output.discussionItems ?? [];

  if (failed || processing || readyToGenerate) {
    const title = failed
      ? "Không thể tạo biên bản tóm tắt"
      : processing
        ? "Đang tổng hợp nội dung thảo luận"
        : "Bản ghi đã sẵn sàng để lập biên bản";
    const description = failed
      ? failureReason?.includes("503")
        ? "Dịch vụ phân tích đang tạm thời quá tải. Bản ghi đã được giữ nguyên; bạn có thể thử lại sau ít phút."
        : failureReason?.includes("429")
          ? "Dịch vụ phân tích đã chạm giới hạn lượt gọi. Bản ghi vẫn được giữ lại; hãy thử lại sau."
          : "Bản ghi vẫn được giữ nguyên, nhưng bước tổng hợp gặp lỗi khi phân tích nội dung."
      : processing
        ? "Hệ thống đang rút ra các chủ đề, nội dung đã bàn và kết quả của từng chủ đề."
        : "Tạo bản tóm tắt theo chủ đề từ lời thoại cuộc họp.";
    return (
      <section role={failed ? "alert" : "status"}>
        <div className={styles.paneHeader}>
          <div>
            <h2>{title}</h2>
            <p>{description}</p>
          </div>
          {processing ? (
            <span className="status-badge is-accent">
              <Loader2 size={13} className="animate-spin" /> Đang xử lý
            </span>
          ) : (
            <button
              className="btn btn-primary"
              type="button"
              onClick={onRetry}
              disabled={retrying}
            >
              {retrying ? (
                <Loader2 size={15} className="animate-spin" />
              ) : failed ? (
                <RotateCcw size={15} />
              ) : (
                <Sparkles size={15} />
              )}
              <span>
                {retrying
                  ? "Đang gửi yêu cầu..."
                  : failed
                    ? "Tóm tắt lại"
                    : "Tạo biên bản"}
              </span>
            </button>
          )}
        </div>
        {retryError && (
          <p
            role="alert"
            style={{ color: "var(--status-err)", fontSize: "var(--text-xs)" }}
          >
            {retryError}
          </p>
        )}
      </section>
    );
  }

  const listenButton = (sourceId: string) => {
    const time = sourceTimeMap?.get(sourceId);
    return (
      <button
        type="button"
        className="evidence-link"
        onClick={() => onSeekTo(sourceId)}
      >
        <Play size={11} />
        <span>
          Nghe từ đoạn thảo luận
          {time !== undefined ? ` · ${formatSec(time)}` : ""}
        </span>
      </button>
    );
  };

  return (
    <section
      className={styles.reportLayout}
      aria-label="Biên bản tóm tắt cuộc họp"
    >
      <header className={styles.reportCover}>
        <h2>{meetingTitle || "Biên bản cuộc họp"}</h2>
        <div className={styles.reportMeta}>
          <span className={styles.metaItem}>
            <CalendarDays size={13} />{" "}
            {new Intl.DateTimeFormat("vi-VN", {
              timeZone: "Asia/Ho_Chi_Minh",
              dateStyle: "long",
              timeStyle: "short",
            }).format(new Date(anchorDatetime))}
          </span>
          {durationSeconds > 0 && (
            <span className={styles.metaItem}>
              <Clock3 size={13} /> {Math.ceil(durationSeconds / 60)} phút
            </span>
          )}
        </div>
      </header>

      <div className={styles.reportSectionHead}>
        <h3>Các chủ đề đã thảo luận</h3>
        <span className={styles.reportCount}>
          {discussionItems.length} chủ đề
        </span>
      </div>

      {discussionItems.length > 0 ? (
        <ol className={styles.discussionList}>
          {discussionItems.map((item) => {
            const openingSourceId = item.evidence[0]?.sourceId;
            const isRawTranscript =
              item.discussion.length > 280 &&
              item.evidence.some(
                (ref) => ref.exactQuote.trim() === item.discussion.trim(),
              );
            const sourceIds = new Set(item.evidence.map((ref) => ref.sourceId));
            const matchingPoint = isRawTranscript
              ? output.executiveSummary?.find(
                  (point) =>
                    ["PURPOSE", "OUTCOME", "RISK"].includes(point.category) &&
                    point.sourceIds.some((sourceId) => sourceIds.has(sourceId)),
                )
              : undefined;
            return (
              <li className={styles.discussionItem} key={item.topicId}>
                <div className={styles.discussionHead}>
                  <h4>{item.title}</h4>
                  <span
                    className={`status-badge ${item.status === "DECIDED" ? "is-ok" : "is-neutral"}`}
                  >
                    {item.status === "DECIDED"
                      ? "Đã chốt"
                      : item.status === "DEFERRED"
                        ? "Tạm hoãn"
                        : item.status === "INFORMATIONAL"
                          ? "Đã ghi nhận"
                          : "Chưa chốt"}
                  </span>
                </div>
                <p className={styles.discussionText}>
                  <strong>Đã thảo luận:</strong>{" "}
                  {briefDiscussion(matchingPoint?.text ?? item.discussion)}
                </p>
                <p className={styles.discussionText}>
                  <strong>
                    {item.status === "DECIDED" ? "Đã chốt:" : "Kết quả:"}
                  </strong>{" "}
                  {item.outcome ||
                    (item.status === "DEFERRED"
                      ? "Tạm hoãn, chưa có kết luận."
                      : item.status === "INFORMATIONAL"
                        ? "Không có điểm chốt."
                        : "Chưa có kết luận.")}
                </p>
                {openingSourceId && (
                  <div className={styles.discussionAudio}>
                    {listenButton(openingSourceId)}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      ) : (
        <p className={styles.discussionEmpty}>
          Chưa có nội dung thảo luận theo chủ đề trong biên bản này.
        </p>
      )}
    </section>
  );
}
