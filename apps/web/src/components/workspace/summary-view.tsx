/** Hiển thị biên bản, nguồn dẫn và trạng thái duyệt. */
"use client";

import { CheckCircle2, AlertTriangle, Play, Sparkles, RotateCcw, Loader2 } from "lucide-react";
import type { MeetingOutput } from "@ai-meeting/contracts";

/** Định nghĩa dữ liệu summary view props truyền giữa các thành phần. */
interface SummaryViewProps {
  output: MeetingOutput["executiveSummary8Groups"];
  onSeekTo: (sourceId: string) => void;
  failed?: boolean;
  processing?: boolean;
  readyToGenerate?: boolean;
  onRetry: () => void;
  retrying?: boolean;
  retryError?: string | null;
}

/** Trình bày biên bản và bằng chứng để người dùng rà soát. */
export function SummaryView({ output, onSeekTo, failed, processing, readyToGenerate, onRetry, retrying, retryError }: SummaryViewProps) {
  const agreedDecision = output.finalDecisions[0];
  const unresolvedIssue = output.unresolvedIssues[0];

  if (failed) {
    return <section className="tab-view" role="alert">
      <div className="content-heading"><div>
        <span className="eyebrow">Phân tích AI</span>
        <h2>Không thể tạo tóm tắt</h2>
        <p>Bản ghi đã được giữ lại. Bước AI gặp lỗi khi phân tích nội dung cuộc họp; việc cần làm và quyết định cũng đang chờ kết quả này.</p>
        <div className="summary-retry-actions">
          <button className="button button-primary" type="button" onClick={onRetry} disabled={retrying}>
            {retrying ? <Loader2 size={16} className="animate-spin" /> : <RotateCcw size={16} />}
            {retrying ? "Đang gửi yêu cầu..." : "Tóm tắt lại"}
          </button>
          <span>Dùng bản ghi hiện có để chạy lại bước phân tích AI.</span>
        </div>
        {retryError && <p className="summary-retry-error" role="status">{retryError}</p>}
      </div></div>
    </section>;
  }

  if (processing) {
    return <section className="tab-view" role="status">
      <div className="content-heading"><div>
        <span className="eyebrow">Phân tích AI</span>
        <h2>Đang tạo tóm tắt</h2>
        <p>AI đang phân tích bản ghi để tạo tóm tắt, việc cần làm và quyết định.</p>
        <div className="summary-processing-indicator"><Loader2 size={16} className="animate-spin" /> Đang xử lý bản ghi</div>
      </div></div>
    </section>;
  }

  // Hỗ trợ các cuộc họp cũ đã dừng sau ASR khi tính năng LLM còn bị tắt.
  if (readyToGenerate) {
    return <section className="tab-view" role="status">
      <div className="content-heading"><div>
        <span className="eyebrow">Phân tích AI</span>
        <h2>Bản ghi đã sẵn sàng để tạo biên bản</h2>
        <p>Dùng bản ghi hiện có để tạo tóm tắt, việc cần làm, quyết định và chỉ mục hỏi đáp.</p>
        <button className="button button-primary" type="button" onClick={onRetry} disabled={retrying}>
          {retrying ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
          {retrying ? "Đang gửi yêu cầu..." : "Tạo tóm tắt"}
        </button>
        {retryError && <p className="summary-retry-error" role="alert">{retryError}</p>}
      </div></div>
    </section>;
  }

  return (
    <section className="tab-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Nhìn nhanh toàn bộ cuộc họp</span>
          <h2>Tóm tắt cuộc họp</h2>
          <p>Những điều quan trọng được AI tổng hợp để bạn không phải nghe lại từ đầu.</p>
        </div>
      </div>

      <article className="summary-hero">
        <span className="eyebrow" style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
          <Sparkles size={12} color="var(--brand)" /> Tóm tắt điều hành
        </span>
        <h3>{output.overview || "Chưa có tóm tắt cho cuộc họp này."}</h3>
        {output.lateJoinerBriefing && <p>{output.lateJoinerBriefing}</p>}
      </article>

      <section className="insight-section">
        <div className="section-heading">
          <h3>Chủ đề chính được thảo luận</h3>
          <span>{output.technicalTopics.length} chủ đề</span>
        </div>
        {output.technicalTopics.length > 0 ? (
          <div className="topic-list">
            {output.technicalTopics.map((topic) => <span className="topic-chip" key={topic}>#{topic}</span>)}
          </div>
        ) : (
          <div className="inline-empty">Chưa trích xuất được chủ đề chính từ bản ghi.</div>
        )}
      </section>

      <section className="summary-columns">
        <div className="summary-note good">
          <span>
            <CheckCircle2 size={16} />
          </span>
          <div>
            <strong>Điều đã thống nhất</strong>
            <p>{agreedDecision?.statement ?? "Chưa có quyết định nào được chốt."}</p>
            {agreedDecision?.sourceIds?.[0] && (
              <button
                type="button"
                className="listen-button"
                onClick={() => onSeekTo(agreedDecision.sourceIds[0])}
              >
                <Play size={11} /> Nghe đoạn liên quan
              </button>
            )}
          </div>
        </div>

        <div className="summary-note caution">
          <span>
            <AlertTriangle size={16} />
          </span>
          <div>
            <strong>Điều còn bỏ ngỏ</strong>
            <p>{unresolvedIssue?.statement ?? "Không có vấn đề tồn đọng."}</p>
            {unresolvedIssue?.sourceIds?.[0] && (
              <button
                type="button"
                className="listen-button"
                onClick={() => onSeekTo(unresolvedIssue.sourceIds[0])}
              >
                <Play size={11} /> Nghe đoạn liên quan
              </button>
            )}
          </div>
        </div>
      </section>
    </section>
  );
}
