/** Định nghĩa các kiểu dữ liệu cuộc họp phía giao diện. */
import type { MeetingOutput, MeetingStatus, OperationalMode } from "@ai-meeting/contracts";
import type { ApiAiCapabilities, ApiPipelineStage, ApiTranscriptPreview } from "../../lib/api-client";

/** Định nghĩa dữ liệu transcript utterance truyền giữa các thành phần. */
export interface TranscriptUtterance {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  isRetracted: boolean;
  speakerDisplayName?: string | null;
  speakerUserId?: string | null;
  identitySource?: string | null;
  matchScore?: number | null;
  isLive?: boolean;
  isFinal?: boolean;
  isSpeakerProvisional?: boolean;
  timestampSource?: "provider" | "capture_approximate";
}

/** Định nghĩa dữ liệu meeting fixture truyền giữa các thành phần. */
export interface MeetingFixture {
  id: string;
  title: string;
  anchorDatetime: string;
  operationalMode: OperationalMode;
  status: MeetingStatus;
  pipelineRevision: number;
  pipelineStages?: ApiPipelineStage[];
  aiCapabilities?: ApiAiCapabilities;
  transcriptPreview?: ApiTranscriptPreview;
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

/** Định nghĩa dữ liệu meeting tab truyền giữa các thành phần. */
export type MeetingTab = "recording" | "audio" | "transcript" | "summary" | "actions" | "decisions" | "chat";
