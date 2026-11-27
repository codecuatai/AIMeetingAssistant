/** Hợp đồng dữ liệu dùng chung cho Trò chuyện nội bộ theo Doanh nghiệp & Phòng ban. */

import type { UserRole } from "./auth.js";

export type ChatChannelType = "ORG_GENERAL" | "DEPARTMENT" | "CUSTOM_GROUP" | "DIRECT";

export type ChatMessageType =
  | "TEXT"
  | "SYSTEM"
  | "MEETING_CARD"
  | "AI_ANSWER"
  | "UTTERANCE_QUOTE"
  | "ACTION_ITEM_CARD";

export interface ChatMessage {
  id: string;
  channelId: string;
  senderUserId?: string | null;
  senderDisplayName?: string | null;
  senderRole?: string | null;
  messageType: ChatMessageType;
  content: string;
  metadata?: Record<string, unknown>;
  replyToMessageId?: string | null;
  deleted: boolean;
  createdAt: string;
  editedAt?: string | null;
}

export interface ChatChannel {
  id: string;
  organizationId: string;
  channelType: ChatChannelType;
  departmentId?: string | null;
  name: string;
  description?: string | null;
  isAnnouncementOnly: boolean;
  autoPostMeetingSummary: boolean;
  canPost: boolean;
  archived: boolean;
  memberCount: number;
  unreadCount: number;
  lastMessage?: ChatMessage | null;
  createdAt: string;
}

export interface ChatChannelMember {
  userId: string;
  displayName: string;
  email: string;
  role: UserRole;
  departmentId?: string | null;
  departmentName?: string | null;
  voiceEnrollmentCompleted: boolean;
  isOnline: boolean;
}

export interface ChatMessagesPage {
  items: ChatMessage[];
  nextCursor?: string | null;
  hasMore: boolean;
}

export interface ChatRealtimeEvent {
  eventType:
    | "chat.ready"
    | "message.created"
    | "message.deleted"
    | "channel.updated"
    | "typing.started"
    | "membership.updated"
    | "membership.revoked"
    | "ping"
    | "pong";
  payload: Record<string, unknown>;
}
