export type ReviewDecision = "CONFIRM" | "REJECT" | "EDIT";

export interface ReviewState {
  meetingId: string;
  hasUnassignedItems: boolean;
  hasInvalidEvidence: boolean;
  canConfirm: boolean;
}
