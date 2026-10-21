/** Định nghĩa hợp đồng dữ liệu cho tính năng ghi âm. */
/** Định nghĩa dữ liệu recording source truyền giữa các thành phần. */
export type RecordingSource = "MICROPHONE" | "SYSTEM_AUDIO";

/** Định nghĩa dữ liệu recording session truyền giữa các thành phần. */
export interface RecordingSession {
  meetingId: string;
  sources: RecordingSource[];
  sampleRate: 16000;
  channels: 1;
  state: "IDLE" | "REQUESTING_PERMISSION" | "RECORDING" | "STOPPING" | "FAILED";
}
