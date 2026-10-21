/** Hiển thị hỏi đáp dựa trên transcript cùng nguồn dẫn. */
"use client";

import { useState, type FormEvent } from "react";
import { Sparkles, Send, Play } from "lucide-react";

/** Định nghĩa dữ liệu chat message truyền giữa các thành phần. */
interface ChatMessage {
  id: string;
  sender: "assistant" | "user";
  text: string;
  citations?: string[];
}

/** Định nghĩa dữ liệu chat view props truyền giữa các thành phần. */
interface ChatViewProps {
  onSeekTo: (sourceId: string) => void;
  meetingId: string;
}

const initialMessages: ChatMessage[] = [
  {
    id: "m1",
    sender: "assistant",
    text: "Chào bạn! Hãy hỏi tôi về nội dung, quyết định hoặc việc cần làm trong cuộc họp này. Tôi sẽ trả lời dựa trên bản ghi hiện có.",
  },
];

const quickQuestions = [
  "Cuộc họp đã thống nhất những điều gì?",
  "Việc nào đang chưa có người nhận?",
  "Các rủi ro hoặc vấn đề còn bỏ ngỏ là gì?",
  "Ai phụ trách các việc cần làm?",
];

/** Gửi câu hỏi và hiển thị câu trả lời có nguồn dẫn. */
export function ChatView({ onSeekTo, meetingId }: ChatViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [inputQuestion, setInputQuestion] = useState("");
  const [isTyping, setIsTyping] = useState(false);

  /** Gửi câu hỏi và thêm kết quả vào hội thoại. */
  const handleSend = async (textToSend?: string) => {
    const q = (textToSend || inputQuestion).trim();
    if (!q) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: "user",
      text: q,
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputQuestion("");
    setIsTyping(true);

    try {
      const response = await import("../../features/meetings/api").then(({ api }) => api.chat(meetingId, q));
      setMessages((prev) => [...prev, {
        id: `a-${Date.now()}`,
        sender: "assistant",
        text: response.answer,
        citations: [...new Set(response.citations.flatMap((citation) => citation.sourceIds))],
      }]);
    } catch (reason) {
      setMessages((prev) => [...prev, { id: `a-${Date.now()}`, sender: "assistant", text: reason instanceof Error ? reason.message : "Không thể hỏi đáp lúc này." }]);
    } finally {
      setIsTyping(false);
    }
  };

  /** Chặn submit mặc định và gọi thao tác gửi câu hỏi. */
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    handleSend();
  };

  return (
    <section className="tab-view chat-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Hỏi đáp AI thông minh</span>
          <h2>Hỏi về cuộc họp</h2>
          <p>Mọi câu trả lời của AI đều được trích dẫn kèm mốc thời gian và câu thoại bằng chứng.</p>
        </div>
      </div>

      <div className="chat-messages" role="log" aria-live="polite">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-message ${msg.sender}`}>
            {msg.sender === "assistant" && (
              <span className="chat-avatar" aria-hidden="true">
                <Sparkles size={16} />
              </span>
            )}
            <div>
              <p>{msg.text}</p>
              {msg.citations && msg.citations.length > 0 && (
                <div className="citation-row">
                  {msg.citations.map((cid) => (
                    <button
                      key={cid}
                      type="button"
                      className="listen-button"
                      onClick={() => onSeekTo(cid)}
                      style={{ marginRight: "10px" }}
                    >
                      <Play size={10} /> Nghe đoạn bằng chứng [{cid}]
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}

        {isTyping && (
          <div className="chat-message assistant">
            <span className="chat-avatar" aria-hidden="true">
              <Sparkles size={16} />
            </span>
            <div style={{ color: "var(--muted)", fontStyle: "italic", fontSize: "12px" }}>
              Đang tra cứu bản ghi...
            </div>
          </div>
        )}
      </div>

      <div className="suggestion-list" aria-label="Câu hỏi gợi ý">
        {quickQuestions.map((q) => (
          <button type="button" key={q} onClick={() => handleSend(q)}>
            {q}
          </button>
        ))}
      </div>

      <form className="chat-input" onSubmit={onSubmit}>
        <input
          value={inputQuestion}
          onChange={(event) => setInputQuestion(event.target.value)}
          placeholder="Nhập câu hỏi về cuộc họp... (ví dụ: Ai phụ trách test OAuth2?)"
          aria-label="Câu hỏi về cuộc họp"
        />
        <button className="send-button" type="submit" aria-label="Gửi câu hỏi">
          <Send size={15} />
        </button>
      </form>
    </section>
  );
}
