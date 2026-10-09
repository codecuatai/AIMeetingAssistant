import type { MeetingOutput, MeetingStatus, OperationalMode } from "@ai-meeting/contracts";

export interface TranscriptUtterance {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  isRetracted: boolean;
}

export interface MeetingFixture {
  id: string;
  title: string;
  anchorDatetime: string;
  operationalMode: OperationalMode;
  status: MeetingStatus;
  pipelineRevision: number;
  transcript: TranscriptUtterance[];
  output: MeetingOutput;
}

export type MeetingTab = "audio" | "transcript" | "summary" | "actions" | "decisions" | "chat";
