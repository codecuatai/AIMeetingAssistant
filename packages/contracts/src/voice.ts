/** Hợp đồng dữ liệu dùng chung cho hồ sơ giọng nói (voice enrollment) và nhận diện người nói. */

export type VoiceProfileStatus = "PENDING_REVIEW" | "ACTIVE" | "ARCHIVED";

export type SpeakerIdentitySource = "DIARIZER" | "AUTO_VOICE_MATCH" | "MANUAL";

export interface VoiceProfileSample {
  sampleId: string;
  voiceProfileId: string;
  contentType: string;
  byteSize: number;
  durationSeconds: number;
  rms: number;
  sourceMeetingId?: string | null;
  sourceSpeakerLabel?: string | null;
  audioUrl: string;
  createdAt: string;
}

export interface VoiceProfile {
  profileId: string;
  displayName: string | null;
  department: string | null;
  userId: string | null;
  status: VoiceProfileStatus;
  embeddingModel: string;
  embeddingDim: number;
  sampleCount: number;
  totalDurationSeconds: number;
  createdAt: string;
  updatedAt: string;
  reviewedAt: string | null;
}

export interface VoiceProfileDetail extends VoiceProfile {
  samples: VoiceProfileSample[];
}

export interface VoiceProfileListResponse {
  items: VoiceProfile[];
}
