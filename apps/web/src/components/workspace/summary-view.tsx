/** Hiển thị biên bản, nguồn dẫn và trạng thái duyệt. */
"use client";

import { AlertTriangle, CalendarDays, CheckCircle2, CircleDashed, Clock3, FileText, Flag, ListChecks, Loader2, Play, RotateCcw, Sparkles, Target, Users } from "lucide-react";
import type { MeetingOutput } from "@ai-meeting/contracts";

/** Định nghĩa dữ liệu summary view props truyền giữa các thành phần. */
interface SummaryViewProps {
  output: MeetingOutput["executiveSummary8Groups"];
  meetingTitle: string;
  anchorDatetime: string;
  durationSeconds: number;
  speakerCount: number;
  transcriptCount: number;
  onSeekTo: (sourceId: string) => void;
  failed?: boolean;
  processing?: boolean;
  readyToGenerate?: boolean;
  onRetry: () => void;
  retrying?: boolean;
  retryError?: string | null;
}

/** Trình bày biên bản và bằng chứng để người dùng rà soát. */
export function SummaryView({ output, meetingTitle, anchorDatetime, durationSeconds, speakerCount, transcriptCount, onSeekTo, failed, processing, readyToGenerate, onRetry, retrying, retryError }: SummaryViewProps) {
  const formatDuration = (seconds: number) => {
    if (!seconds) return "—";
    const minutes = Math.floor(seconds / 60);
    return `${minutes} phút`;
  };
  const formatDate = (value: string) => new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "long", timeStyle: "short",
  }).format(new Date(value));
  const decisionRows = [
    ...output.finalDecisions.map((item) => ({ ...item, reportStatus: "Đã chốt", tone: "good" })),
    ...output.tentativeDecisions.map((item) => ({ ...item, reportStatus: "Tạm thời", tone: "pending" })),
    ...output.unresolvedIssues.map((item) => ({ ...item, reportStatus: "Bỏ ngỏ", tone: "caution" })),
  ];
  const summaryCategoryLabels: Record<string, string> = {
    PURPOSE: "MỤC ĐÍCH", OUTCOME: "KẾT QUẢ", DECISION: "QUYẾT ĐỊNH",
    ACTION: "HÀNH ĐỘNG", RISK: "RỦI RO / VƯỚNG MẮC", NEXT_STEP: "BƯỚC TIẾP THEO",
  };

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
    <section className="tab-view report-view">
      <header className="report-cover">
        <div className="report-kicker"><FileText size={15} /> BIÊN BẢN PHÂN TÍCH CUỘC HỌP</div>
        <h2>{meetingTitle || "Báo cáo cuộc họp"}</h2>
        <p className="report-subtitle">Báo cáo được tổng hợp từ bản ghi âm, nhận diện người nói và các phát biểu có bằng chứng.</p>
        <div className="report-meta" aria-label="Thông tin cuộc họp">
          <span><CalendarDays size={14} /> {formatDate(anchorDatetime)}</span>
          <span><Clock3 size={14} /> {formatDuration(durationSeconds)}</span>
          <span><Users size={14} /> {speakerCount || "—"} người nói</span>
          <span><ListChecks size={14} /> {transcriptCount} đoạn ghi nhận</span>
        </div>
      </header>

      <div className="report-layout">
        <div className="report-main">
          <article className="report-section report-executive">
            <div className="report-section-heading"><span className="report-section-number">01</span><div><span className="eyebrow"><Sparkles size={12} /> Tóm tắt điều hành</span><h3>Kết luận nhanh</h3></div></div>
            {output.executiveSummary?.length ? <ol className="report-summary-points">{output.executiveSummary.map((point) => <li key={point.pointId}>
              <div><span className="report-summary-category">{summaryCategoryLabels[point.category] || point.category}</span><p>{point.text}</p>
                <blockquote className="report-summary-evidence">“{point.exactQuote}”</blockquote>
                {point.sourceIds?.[0] && <button type="button" className="listen-button" onClick={() => onSeekTo(point.sourceIds[0])}><Play size={11} /> Nghe bằng chứng</button>}
              </div>
            </li>)}</ol> : <p className="report-lead">{output.overview || "Chưa có tóm tắt cho cuộc họp này."}</p>}
            {output.lateJoinerBriefing && <div className="report-briefing"><Target size={17} /><div><strong>Bối cảnh và điểm cần nắm</strong>
              {output.lateJoinerBriefingEvidence?.length ? output.lateJoinerBriefingEvidence.map((point) => <div className="report-briefing-point" key={point.pointId}><p>{point.text}</p><blockquote className="report-summary-evidence">“{point.exactQuote}”</blockquote>{point.sourceIds?.[0] && <button type="button" className="listen-button" onClick={() => onSeekTo(point.sourceIds[0])}><Play size={11} /> Nghe bằng chứng</button>}</div>) : <p>{output.lateJoinerBriefing}</p>}
            </div></div>}
          </article>

          <article className="report-section">
            <div className="report-section-heading"><span className="report-section-number">02</span><div><span className="eyebrow">Phạm vi cuộc họp</span><h3>Chủ đề chính được thảo luận</h3></div><span className="report-count">{output.technicalTopics.length} chủ đề</span></div>
            {output.technicalTopics.length > 0 ? <div className="report-topic-grid">{output.technicalTopics.map((topic) => <div className="report-topic" key={topic}><span>#</span>{topic}</div>)}</div> : <div className="inline-empty">Chưa trích xuất được chủ đề chính từ bản ghi.</div>}
          </article>

          <article className="report-section">
            <div className="report-section-heading"><span className="report-section-number">03</span><div><span className="eyebrow">Kết quả thảo luận</span><h3>Quyết định và điểm cần theo dõi</h3></div><span className="report-count">{decisionRows.length} mục</span></div>
            {decisionRows.length > 0 ? <div className="report-decision-list">{decisionRows.map((item) => <div className={`report-decision ${item.tone}`} key={item.decisionId}>
              <div className="report-item-icon">{item.tone === "good" ? <CheckCircle2 size={17} /> : item.tone === "caution" ? <AlertTriangle size={17} /> : <CircleDashed size={17} />}</div>
              <div className="report-item-body"><div className="report-item-topline"><strong>{item.statement}</strong><span className={`report-status ${item.tone}`}>{item.reportStatus}</span></div>{item.rationale && <p>{item.rationale}</p>}{item.sourceIds?.[0] && <button type="button" className="listen-button" onClick={() => onSeekTo(item.sourceIds[0])}><Play size={11} /> Nghe bằng chứng</button>}</div>
            </div>)}</div> : <div className="inline-empty">Chưa có quyết định hoặc vấn đề cần theo dõi.</div>}
          </article>

          <article className="report-section">
            <div className="report-section-heading"><span className="report-section-number">04</span><div><span className="eyebrow">Triển khai sau cuộc họp</span><h3>Kế hoạch hành động</h3></div><span className="report-count">{output.actionItems.length} việc</span></div>
            {output.actionItems.length > 0 ? <div className="report-action-list">{output.actionItems.map((item) => <div className="report-action" key={item.taskId}><div className={`priority-dot ${item.priority.toLowerCase()}`} aria-label={`Ưu tiên ${item.priority}`} /><div className="report-item-body"><div className="report-item-topline"><strong>{item.taskDescription}</strong><span className="report-status neutral">{item.priority}</span></div><div className="report-action-meta"><span><Users size={13} /> {item.assignee || "Chưa giao"}</span><span><Flag size={13} /> {item.deadlineIso ? new Intl.DateTimeFormat("vi-VN", { dateStyle: "medium" }).format(new Date(item.deadlineIso)) : "Chưa có hạn"}</span><span>{item.category}</span></div>{item.sourceIds?.[0] && <button type="button" className="listen-button" onClick={() => onSeekTo(item.sourceIds[0])}><Play size={11} /> Nghe bằng chứng</button>}</div></div>)}</div> : <div className="inline-empty">Không có việc cần làm được trích xuất.</div>}
          </article>
        </div>

        <aside className="report-sidebar" aria-label="Tổng quan báo cáo">
          <div className="report-scorecard"><span className="eyebrow">TỔNG QUAN</span><div className="report-stat"><strong>{output.finalDecisions.length}</strong><span>quyết định đã chốt</span></div><div className="report-stat"><strong>{output.actionItems.length}</strong><span>việc cần làm</span></div><div className="report-stat"><strong>{output.unresolvedIssues.length}</strong><span>vấn đề bỏ ngỏ</span></div></div>
          <div className="report-sidebar-note"><AlertTriangle size={16} /><div><strong>Điểm cần lưu ý</strong><p>{output.unassignedAlerts.length > 0 ? `${output.unassignedAlerts.length} việc chưa được giao người phụ trách.` : "Không phát hiện việc chưa giao người phụ trách."}</p></div></div>
          <p className="report-footnote">Các quyết định và việc cần làm đều liên kết với đoạn transcript tương ứng. Bấm “Nghe bằng chứng” để kiểm tra lại ngữ cảnh.</p>
        </aside>
      </div>
    </section>
  );
}
