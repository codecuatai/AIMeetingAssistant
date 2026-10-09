export interface Citation {
  sourceIds: string[];
}

export interface NoteChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  streaming: boolean;
}
