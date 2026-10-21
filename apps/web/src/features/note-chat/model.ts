/** Định nghĩa kiểu câu hỏi, câu trả lời và trích dẫn của NoteChat. */
/** Định nghĩa dữ liệu citation truyền giữa các thành phần. */
export interface Citation {
  sourceIds: string[];
}

/** Định nghĩa dữ liệu note chat message truyền giữa các thành phần. */
export interface NoteChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  streaming: boolean;
}
