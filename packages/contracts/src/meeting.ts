/** Định nghĩa hợp đồng meeting dùng chung giữa frontend và backend. */
/** Định nghĩa dữ liệu operational mode truyền giữa các thành phần. */
export type OperationalMode = "REALTIME_STREAMING" | "HYBRID_AUDIT";
/** Định nghĩa dữ liệu meeting status truyền giữa các thành phần. */
export type MeetingStatus =
  | "CREATED"
  | "RECORDING"
  | "UPLOADING"
  | "PROCESSING_SPEECH"
  | "ALIGNING_SPEAKERS"
  | "TRANSCRIPT_READY"
  | "EXTRACTING_LLM"
  | "VERIFIED_READY"
  | "EXPORTED"
  | "FAILED";
/** Định nghĩa dữ liệu decision status truyền giữa các thành phần. */
export type DecisionStatus = "FINAL" | "TENTATIVE" | "UNRESOLVED";
/** Định nghĩa dữ liệu action item status truyền giữa các thành phần. */
export type ActionItemStatus =
  | "PROPOSED_BY_AI"
  | "UNASSIGNED_ALERT"
  | "CONFIRMED_BY_HUMAN"
  | "IN_PROGRESS"
  | "DONE"
  | "REJECTED";

/** Định nghĩa dữ liệu evidence ref truyền giữa các thành phần. */
export interface EvidenceRef {
  sourceIds: string[];
  exactQuote: string;
  startTime: number;
  endTime: number;
  verificationScore: number;
}

/** Định nghĩa dữ liệu action item truyền giữa các thành phần. */
export interface ActionItem extends EvidenceRef {
  taskId: string;
  taskDescription: string;
  assignee: string | null;
  isUnassigned: boolean;
  alertBadge?: "[⚠️ CHƯA GIAO]";
  priority: "HIGH" | "MEDIUM" | "LOW";
  category: string;
  deadlineIso: string | null;
  status: ActionItemStatus;
}

/** Định nghĩa dữ liệu decision item truyền giữa các thành phần. */
export interface DecisionItem extends EvidenceRef {
  decisionId: string;
  status: DecisionStatus;
  statement: string;
  rationale?: string;
}

/** Một ý trong phần tóm tắt điều hành, có nguồn dẫn để kiểm chứng. */
export interface ExecutiveSummaryPoint extends EvidenceRef {
  pointId: string;
  category: "PURPOSE" | "OUTCOME" | "DECISION" | "ACTION" | "RISK" | "NEXT_STEP";
  text: string;
}

/** Một vấn đề đã được thảo luận, với nguồn dẫn cho từng lượt nói liên quan. */
export interface DiscussionItem {
  topicId: string;
  title: string;
  discussion: string;
  outcome: string | null;
  status: "DECIDED" | "OPEN" | "DEFERRED" | "INFORMATIONAL";
  evidence: Array<{
    sourceId: string;
    exactQuote: string;
    startTime: number;
    endTime: number;
    verificationScore: number;
  }>;
}

/** Định nghĩa dữ liệu meeting output truyền giữa các thành phần. */
export interface MeetingOutput {
  schemaVersion: "1.0.0";
  meetingId: string;
  anchorDatetime: string;
  operationalMode: OperationalMode;
  executiveSummary8Groups: {
    overview: string;
    /** Optional to keep older saved reports and API clients compatible. */
    executiveSummary?: ExecutiveSummaryPoint[];
    /** Optional so reports saved before topic extraction remain readable. */
    discussionItems?: DiscussionItem[];
    technicalTopics: string[];
    finalDecisions: DecisionItem[];
    tentativeDecisions: DecisionItem[];
    unresolvedIssues: DecisionItem[];
    actionItems: ActionItem[];
    unassignedAlerts: ActionItem[];
    lateJoinerBriefing: string;
    /** Evidence-bearing version of the briefing; optional for older reports. */
    lateJoinerBriefingEvidence?: ExecutiveSummaryPoint[];
  };
}
