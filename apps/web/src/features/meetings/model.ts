import type { MeetingOutput, MeetingStatus, OperationalMode } from "@ai-meeting/contracts";
import type { ApiPipelineStage } from "../../lib/api-client";

export interface TranscriptUtterance {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  isRetracted: boolean;
  isLive?: boolean;
  isFinal?: boolean;
}

export interface MeetingFixture {
  id: string;
  title: string;
  anchorDatetime: string;
  operationalMode: OperationalMode;
  status: MeetingStatus;
  pipelineRevision: number;
  pipelineStages?: ApiPipelineStage[];
  transcript: TranscriptUtterance[];
  output: MeetingOutput;
  mediaKind?: "AUDIO" | "VIDEO";
  audioUrl?: string;
  assets?: Array<{
    assetId?: string;
    kind: string;
    objectKey?: string;
    downloadUrl?: string | null;
    contentType: string;
    byteSize?: number;
  }>;
}

export type MeetingTab = "recording" | "audio" | "transcript" | "summary" | "actions" | "decisions" | "chat";
