import type { MeetingOutput, MeetingStatus } from "@ai-meeting/contracts";
import { createConfiguredApiClient, type ApiAsset, type ApiMeeting, type ApiPipelineStage, type ApiUtterance } from "../../lib/api-client";
import type { MeetingFixture, TranscriptUtterance } from "./model";

export const api = createConfiguredApiClient();

export function emptyMeetingOutput(meeting: ApiMeeting): MeetingOutput {
  return {
    schemaVersion: "1.0.0",
    meetingId: meeting.meetingId,
    anchorDatetime: meeting.anchorDatetime,
    operationalMode: meeting.operationalMode,
    executiveSummary8Groups: {
      overview: "Đang chờ worker xử lý nội dung cuộc họp.",
      technicalTopics: [],
      finalDecisions: [],
      tentativeDecisions: [],
      unresolvedIssues: [],
      actionItems: [],
      unassignedAlerts: [],
      lateJoinerBriefing: "",
    },
  };
}

function mapTranscript(rows: ApiUtterance[]): TranscriptUtterance[] {
  return rows.map((row) => ({ ...row, isRetracted: false }));
}

export function toMeetingFixture(
  meeting: ApiMeeting,
  transcript: ApiUtterance[] = [],
  summary?: Record<string, unknown>,
  assets: ApiAsset[] = [],
  pipelineStages: ApiPipelineStage[] = [],
): MeetingFixture {
  const output = (summary ?? emptyMeetingOutput(meeting)) as MeetingOutput;
  // The API returns assets in creation order. A meeting can be re-recorded,
  // so the current source is the latest ORIGINAL_MEDIA asset.
  const original = [...assets].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const mediaKind = original?.contentType.startsWith("video/") || original?.objectKey.toLowerCase().endsWith(".mp4")
    ? "VIDEO"
    : "AUDIO";
  return {
    id: meeting.meetingId,
    title: meeting.title,
    anchorDatetime: meeting.anchorDatetime,
    operationalMode: meeting.operationalMode,
    status: meeting.status as MeetingStatus,
    pipelineRevision: meeting.pipelineRevision,
    pipelineStages,
    transcript: mapTranscript(transcript),
    output,
    mediaKind,
    audioUrl: original?.downloadUrl ?? undefined,
    assets: assets.map((asset) => ({
      assetId: asset.assetId,
      kind: asset.kind,
      objectKey: asset.objectKey,
      downloadUrl: asset.downloadUrl,
      contentType: asset.contentType,
      byteSize: asset.byteSize,
    })),
  };
}

export async function loadMeeting(meetingId: string): Promise<MeetingFixture> {
  const meeting = await api.getMeeting(meetingId);
  const [transcriptResponse, assets, pipelineStages] = await Promise.all([
    api.getTranscript(meetingId).catch(() => ({ meetingId, utterances: [] })),
    api.listAssets(meetingId).catch(() => []),
    api.listPipelineStages(meetingId).catch(() => []),
  ]);
  // Extraction and RAG are independent after transcript completion. Expose
  // summary data as soon as extraction persists it, even while RAG indexes.
  const summary = ["EXTRACTING_LLM", "VERIFIED_READY", "EXPORTED"].includes(meeting.status) ||
    pipelineStages.some((stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED")
    ? await api.getSummary(meetingId).catch(() => undefined)
    : undefined;
  return toMeetingFixture(meeting, transcriptResponse.utterances, summary, assets, pipelineStages);
}
