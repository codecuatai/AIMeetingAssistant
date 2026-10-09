export type PipelineStage =
  | "MEDIA_INGESTION"
  | "AUDIO_PREPROCESSING"
  | "SPEECH_TO_TEXT"
  | "SPEAKER_DIARIZATION"
  | "INTELLIGENCE"
  | "RAG_INDEXING"
  | "EXPORT";

export interface EventEnvelope<TType extends string, TPayload> {
  eventId: string;
  eventType: TType;
  occurredAt: string;
  organizationId: string;
  meetingId: string;
  pipelineRevision: number;
  traceId: string;
  payload: TPayload;
}

export type PipelineProgressEvent = EventEnvelope<
  "pipeline.progress.updated",
  {
    stage: PipelineStage;
    percent: number;
    message?: string;
  }
>;

export type TranscriptFinalizedEvent = EventEnvelope<
  "transcript.segment.finalized",
  {
    sourceId: string;
    startTime: number;
    endTime: number;
    text: string;
  }
>;
