/** Định nghĩa kiểu trạng thái và thao tác duyệt biên bản. */
/** Định nghĩa dữ liệu review decision truyền giữa các thành phần. */
export type ReviewDecision = "CONFIRM" | "REJECT" | "EDIT";

/** Định nghĩa dữ liệu review state truyền giữa các thành phần. */
export interface ReviewState {
  meetingId: string;
  hasUnassignedItems: boolean;
  hasInvalidEvidence: boolean;
  canConfirm: boolean;
}
