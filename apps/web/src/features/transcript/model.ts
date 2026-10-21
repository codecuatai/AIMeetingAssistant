/** Định nghĩa kiểu đoạn transcript và mốc thời gian. */
/** Định nghĩa dữ liệu transcript row truyền giữa các thành phần. */
export interface TranscriptRow {
  sourceId: string;
  startTime: number;
  endTime: number;
  speakerLabel: string;
  text: string;
  isRetracted: boolean;
}
