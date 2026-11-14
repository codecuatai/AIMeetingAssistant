/** PCM streaming v2: sample positions are relative to one recording session. */
export interface RecordingStart {
  type: "session.start";
  protocolVersion: 2;
  sessionId: string;
  revision: number;
  encoding: "pcm_s16le";
  sampleRate: 16000;
  channels: 1;
}

export interface LiveTranscriptSegment {
  sourceId: string;
  startTime: number;
  endTime: number;
  text: string;
  speakerLabel: string;
  isFinal: boolean;
  isSpeakerProvisional?: boolean;
  speakerRevision?: number;
  segmentRevision?: number;
  timestampSource?: "provider" | "capture_approximate";
}
