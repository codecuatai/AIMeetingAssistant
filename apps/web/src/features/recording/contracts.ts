export type RecordingSource = "MICROPHONE" | "SYSTEM_AUDIO";

export interface RecordingSession {
  meetingId: string;
  sources: RecordingSource[];
  sampleRate: 16000;
  channels: 1;
  state: "IDLE" | "REQUESTING_PERMISSION" | "RECORDING" | "STOPPING" | "FAILED";
}
