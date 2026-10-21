/** Định nghĩa hợp đồng events dùng chung giữa frontend và backend. */
/** Định nghĩa dữ liệu pipeline stage truyền giữa các thành phần. */
export type PipelineStage =
  | "MEDIA_INGESTION"
  | "AUDIO_PREPROCESSING"
  | "SPEECH_TO_TEXT"
  | "SPEAKER_DIARIZATION"
  | "INTELLIGENCE"
  | "RAG_INDEXING"
  | "EXPORT";

/** Định nghĩa dữ liệu event envelope truyền giữa các thành phần. */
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

/** Định nghĩa dữ liệu pipeline progress event truyền giữa các thành phần. */
export type PipelineProgressEvent = EventEnvelope<
  "pipeline.progress.updated",
  {
    stage: PipelineStage;
    percent: number;
    message?: string;
  }
>;

/** Định nghĩa dữ liệu transcript finalized event truyền giữa các thành phần. */
export type TranscriptFinalizedEvent = EventEnvelope<
  "transcript.segment.finalized",
  {
    sourceId: string;
    startTime: number;
    endTime: number;
    text: string;
  }
>;
