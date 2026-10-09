export type OperationalMode = "REALTIME_STREAMING" | "HYBRID_AUDIT";
export type MeetingStatus =
  | "CREATED"
  | "RECORDING"
  | "UPLOADING"
  | "PROCESSING_SPEECH"
  | "ALIGNING_SPEAKERS"
  | "EXTRACTING_LLM"
  | "VERIFIED_READY"
  | "EXPORTED"
  | "FAILED";
export type DecisionStatus = "FINAL" | "TENTATIVE" | "UNRESOLVED";
export type ActionItemStatus =
  | "PROPOSED_BY_AI"
  | "UNASSIGNED_ALERT"
  | "CONFIRMED_BY_HUMAN"
  | "IN_PROGRESS"
  | "DONE"
  | "REJECTED";

export interface EvidenceRef {
  sourceIds: string[];
  exactQuote: string;
  startTime: number;
  endTime: number;
  verificationScore: number;
}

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

export interface DecisionItem extends EvidenceRef {
  decisionId: string;
  status: DecisionStatus;
  statement: string;
  rationale?: string;
}

export interface MeetingOutput {
  schemaVersion: "1.0.0";
  meetingId: string;
  anchorDatetime: string;
  operationalMode: OperationalMode;
  executiveSummary8Groups: {
    overview: string;
    technicalTopics: string[];
    finalDecisions: DecisionItem[];
    tentativeDecisions: DecisionItem[];
    unresolvedIssues: DecisionItem[];
    actionItems: ActionItem[];
    unassignedAlerts: ActionItem[];
    lateJoinerBriefing: string;
  };
}
