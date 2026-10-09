export interface TranscriptRow {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  isRetracted: boolean;
}
