/** Hợp đồng dữ liệu dùng chung cho Dự án (Projects), thành viên dự án, rollup và Project RAG. */

export type ProjectStatus = "ACTIVE" | "ARCHIVED";
export type ProjectRole = "MANAGER" | "MEMBER" | "VIEWER";

export interface ProjectMember {
  projectId: string;
  userId: string;
  displayName: string;
  email: string;
  role: ProjectRole;
  createdAt: string;
}

export interface ProjectSummary {
  id: string;
  organizationId: string;
  name: string;
  code?: string | null;
  description?: string | null;
  status: ProjectStatus;
  managerUserId?: string | null;
  managerDisplayName?: string | null;
  departmentId?: string | null;
  myRole?: ProjectRole | null;
  meetingCount: number;
  openActionCount: number;
  decisionCount: number;
  memberCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface ProjectDetail extends ProjectSummary {
  members: ProjectMember[];
}

export interface AssignableOrgMember {
  userId: string;
  displayName: string;
  email: string;
  role: string;
  departmentName?: string | null;
}

export interface ProjectActionRollupItem {
  taskId: string;
  meetingId: string;
  meetingTitle: string;
  meetingDate: string;
  description: string;
  assignee?: string | null;
  status: string;
  category: string;
  deadlineIso?: string | null;
  isUnassigned: boolean;
  evidenceSourceId?: string | null;
  evidenceStartTime?: number | null;
  evidenceQuote?: string | null;
}

export interface ProjectDecisionRollupItem {
  decisionId: string;
  meetingId: string;
  meetingTitle: string;
  meetingDate: string;
  statement: string;
  status: string;
  rationale?: string | null;
  evidenceSourceId?: string | null;
  evidenceStartTime?: number | null;
  evidenceQuote?: string | null;
}

export interface ProjectChatCitation {
  meetingId: string;
  meetingTitle: string;
  meetingDate: string;
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  quote: string;
  chunkType: string;
}

export interface ProjectChatResponse {
  projectId: string;
  answer: string;
  citations: ProjectChatCitation[];
}
