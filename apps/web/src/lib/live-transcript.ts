import type { ApiTranscriptPreview } from "./api-client";

export interface LiveTranscriptEvent {
  eventType: string;
  sessionId?: string;
  pipelineRevision?: number;
  cursor?: number;
  payload: Record<string, unknown>;
}

/** Replace a hypothesis in place; never append every partial as a new utterance. */
export function applyLiveTranscriptEvent(
  previous: ApiTranscriptPreview | undefined,
  event: LiveTranscriptEvent,
  revision: number,
): ApiTranscriptPreview | undefined {
  if (event.pipelineRevision !== revision) return previous;
  if (previous?.sessionId && event.sessionId !== previous.sessionId)
    return previous;
  const cursor = event.cursor ?? 0;
  if (previous && cursor < (previous.cursor ?? 0)) return previous;
  if (
    ["session.ready", "session.snapshot", "session.finalized"].includes(
      event.eventType,
    )
  ) {
    return {
      ...event.payload,
      revision,
      status: "RECORDING",
      source: "recording",
    } as ApiTranscriptPreview;
  }
  if (event.eventType === "transcript.speaker.updated") {
    const segment = event.payload.segment as
      NonNullable<ApiTranscriptPreview["segments"]>[number] | undefined;
    if (!segment?.sourceId) return previous;
    const rows = previous?.segments ?? [];
    const existing = rows.find((row) => row.sourceId === segment.sourceId);
    if (!existing) return previous;
    const incomingRev = segment.speakerRevision ?? 0;
    const currentRev = existing.speakerRevision ?? 0;
    const identityAdded = !existing.speakerDisplayName && Boolean(segment.speakerDisplayName);
    if (
      incomingRev <= currentRev &&
      !identityAdded &&
      !(existing.speakerLabel === "SPEAKER_UNKNOWN" && segment.speakerLabel !== "SPEAKER_UNKNOWN")
    ) {
      return previous;
    }
    const updated = rows.map((row) =>
      row.sourceId === segment.sourceId
        ? {
            ...row,
            speakerLabel: segment.speakerLabel,
            speakerDisplayName: segment.speakerDisplayName ?? null,
            speakerUserId: segment.speakerUserId ?? null,
            identitySource: segment.identitySource ?? null,
            matchScore: segment.matchScore ?? null,
            isSpeakerProvisional: segment.isSpeakerProvisional,
            speakerRevision: incomingRev,
          }
        : row,
    );
    return {
      ...previous,
      sessionId: event.sessionId,
      cursor,
      revision,
      status: "RECORDING",
      source: "recording",
      segments: updated,
    };
  }
  if (
    !["transcript.partial", "transcript.segment.final"].includes(
      event.eventType,
    )
  )
    return previous;
  const segment = event.payload.segment as
    NonNullable<ApiTranscriptPreview["segments"]>[number] | undefined;
  if (!segment?.sourceId) return previous;
  const rows = previous?.segments ?? [];
  const existing = rows.find((row) => row.sourceId === segment.sourceId);
  if (
    existing?.isFinal ||
    (existing?.segmentRevision ?? -1) >= (segment.segmentRevision ?? cursor)
  )
    return previous;
  const segments = rows.filter((row) => row.sourceId !== segment.sourceId);
  const keepExistingSpeaker =
    existing &&
    ((existing.speakerRevision ?? 0) > (segment.speakerRevision ?? 0) ||
      (Boolean(existing.speakerDisplayName) &&
        !segment.speakerDisplayName &&
        existing.speakerLabel === segment.speakerLabel));
  const mergedSegment = keepExistingSpeaker
    ? {
        ...segment,
        speakerLabel: existing.speakerLabel,
        speakerDisplayName: existing.speakerDisplayName,
        speakerUserId: existing.speakerUserId,
        identitySource: existing.identitySource,
        matchScore: existing.matchScore,
        isSpeakerProvisional: existing.isSpeakerProvisional,
        speakerRevision: existing.speakerRevision,
      }
    : segment;
  if (mergedSegment.text) segments.push(mergedSegment);
  segments.sort((left, right) => left.startTime - right.startTime);
  return {
    ...previous,
    sessionId: event.sessionId,
    cursor,
    revision,
    status: "RECORDING",
    source: "recording",
    segments,
    text: segments.map((row) => row.text).join(" "),
    processingStatus: "RUNNING",
    isFinal: false,
  };
}

/** Polls and socket events race. A stale poll must not roll back live text. */
export function newestRecordingPreview(
  saved: ApiTranscriptPreview | undefined,
  live: ApiTranscriptPreview | undefined,
  revision: number,
): ApiTranscriptPreview | undefined {
  if (!live || live.revision !== revision) return saved;
  if (!saved || saved.revision !== revision) return live;
  return (saved.cursor ?? -1) > (live.cursor ?? -1) ? saved : live;
}
