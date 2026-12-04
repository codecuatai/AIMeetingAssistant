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
  projectId?: string | null;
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

/** Chuẩn hóa nhãn và màu trạng thái cuộc họp thống nhất trên toàn ứng dụng. */
export function getMeetingStatusMeta(
  status: string,
  operationalMode?: string,
): {
  label: string;
  tone: "is-ok" | "is-warn" | "is-err" | "is-accent" | "is-neutral";
} {
  switch (status) {
    case "CREATED":
      return {
        label: operationalMode === "REALTIME_STREAMING" ? "Sẵn sàng ghi âm" : "Chờ tải tệp",
        tone: "is-neutral",
      };
    case "RECORDING":
      return { label: "Đang ghi âm", tone: "is-err" };
    case "UPLOADING":
      return {
        label: operationalMode === "REALTIME_STREAMING" ? "Sẵn sàng ghi âm" : "Đang tải tệp",
        tone: operationalMode === "REALTIME_STREAMING" ? "is-neutral" : "is-accent",
      };
    case "PROCESSING_SPEECH":
      return { label: "Đang xử lý tiếng", tone: "is-accent" };
    case "ALIGNING_SPEAKERS":
      return { label: "Đang tách người nói", tone: "is-accent" };
    case "TRANSCRIPT_READY":
      return { label: "Đã có bản ghi", tone: "is-ok" };
    case "EXTRACTING_LLM":
      return { label: "Đang lập biên bản", tone: "is-accent" };
    case "VERIFIED_READY":
      return { label: "Chờ duyệt", tone: "is-warn" };
    case "EXPORTED":
      return { label: "Đã duyệt", tone: "is-ok" };
    case "FAILED":
      return { label: "Gặp lỗi", tone: "is-err" };
    default:
      return { label: status, tone: "is-neutral" };
  }
}
