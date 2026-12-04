/** Ghép dữ liệu API thành mô hình cuộc họp dùng trong giao diện. */
import type { MeetingOutput, MeetingStatus } from "@ai-meeting/contracts";
import { createConfiguredApiClient, type ApiAsset, type ApiMeeting, type ApiPipelineStage, type ApiUtterance } from "../../lib/api-client";
import type { MeetingFixture, TranscriptUtterance } from "./model";

export const api = createConfiguredApiClient();

/** Tạo đầu ra rỗng khi biên bản chưa sẵn sàng. */
export function emptyMeetingOutput(meeting: ApiMeeting): MeetingOutput {
  return {
    schemaVersion: "1.0.0",
    meetingId: meeting.meetingId,
    anchorDatetime: meeting.anchorDatetime,
    operationalMode: meeting.operationalMode,
    executiveSummary8Groups: {
      overview: "Đang chờ worker xử lý nội dung cuộc họp.",
      executiveSummary: [],
      discussionItems: [],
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

/** Chuyển phát ngôn API sang kiểu dữ liệu giao diện. */
function mapTranscript(rows: ApiUtterance[]): TranscriptUtterance[] {
  return rows.map((row) => ({ ...row, isRetracted: false }));
}

/** Ghép meeting, transcript, tài sản và biên bản thành một mô hình hiển thị. */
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
    projectId: meeting.projectId ?? null,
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

/** Tải song song các phần dữ liệu cần cho trang chi tiết cuộc họp. */
export async function loadMeeting(meetingId: string): Promise<MeetingFixture> {
  const meeting = await api.getMeeting(meetingId);
  const [transcriptResponse, assets, pipelineStages, aiCapabilities, transcriptPreview] = await Promise.all([
    api.getTranscript(meetingId).catch(() => ({ meetingId, utterances: [] })),
    api.listAssets(meetingId).catch(() => []),
    api.listPipelineStages(meetingId).catch(() => []),
    api.getAiCapabilities().catch(() => undefined),
    api.getTranscriptPreview(meetingId).catch(() => undefined),
  ]);
  // Extraction and RAG are independent after transcript completion. Expose
  // summary data as soon as extraction persists it, even while RAG indexes.
  const summary = (["EXTRACTING_LLM", "VERIFIED_READY", "EXPORTED"].includes(meeting.status) ||
    pipelineStages.some((stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED")
  )
    ? await api.getSummary(meetingId).catch(() => undefined)
    : undefined;
  const fixture = toMeetingFixture(meeting, transcriptResponse.utterances, summary, assets, pipelineStages);
  const timing = new Map(transcriptPreview?.protocolVersion === 2 && transcriptPreview.coverageComplete
    ? transcriptPreview.segments?.map((row) => [row.sourceId, row.timestampSource]) : []);
  return { ...fixture, transcript: fixture.transcript.map((row) => ({ ...row, timestampSource: timing.get(row.sourceId) })), aiCapabilities, transcriptPreview };
}
