"use client";

import { useState, type FormEvent } from "react";
import { Sparkles, Send, Play } from "lucide-react";

interface ChatMessage {
  id: string;
  sender: "assistant" | "user";
  text: string;
  citations?: string[];
}

interface ChatViewProps {
  onSeekTo: (sourceId: string) => void;
}

const initialMessages: ChatMessage[] = [
  {
    id: "m1",
    sender: "assistant",
    text: "Chào bạn! Tôi là trợ lý AI của cuộc họp này. Bạn có thể hỏi tôi bất kỳ thông tin nào về nội dung, cam kết công việc, hoặc lý do đằng sau các quyết định.",
    citations: ["s4", "s5"],
  },
];

const quickQuestions = [
  "Hôm nay cả nhóm đã thống nhất điều gì?",
  "Việc nào đang chưa có người nhận?",
  "Tại sao chưa chốt chuyển sang Kafka?",
  "Hạn chót của task Auth rate limiting là khi nào?",
];

export function ChatView({ onSeekTo }: ChatViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [inputQuestion, setInputQuestion] = useState("");
  const [isTyping, setIsTyping] = useState(false);

  const handleSend = (textToSend?: string) => {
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

    // Provide contextual mock AI reply based on sprint 14 context
    setTimeout(() => {
      let reply = "Dựa trên bản ghi cuộc họp, vấn đề này đã được thảo luận.";
      let citations = ["s2"];

      const lower = q.toLowerCase();
      if (lower.includes("thống nhất") || lower.includes("chốt")) {
        reply = "Cả nhóm đã thống nhất giữ nguyên PostgreSQL schema cho phiên bản Release v1.4 (Duy Tech Lead chốt).";
        citations = ["s6"];
      } else if (lower.includes("chưa có người nhận") || lower.includes("chưa giao")) {
        reply = "Task 'Chạy k6 stress test 5.000 CCU trên Staging trước cuối tháng' hiện vẫn chưa có ai nhận phụ trách.";
        citations = ["s7"];
      } else if (lower.includes("kafka")) {
        reply = "Việc chuyển sang Kafka chưa được chốt vì Minh (Platform) đề xuất cần benchmark chi phí hạ tầng và độ trễ trước.";
        citations = ["s4", "s5"];
      } else if (lower.includes("hạn chót") || lower.includes("rate limit") || lower.includes("auth")) {
        reply = "Hải (Backend) cam kết refactor API refresh token và bổ sung Rate Limiting trước 17h thứ Năm (08/10).";
        citations = ["s2", "s3"];
      }

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          sender: "assistant",
          text: reply,
          citations,
        },
      ]);
      setIsTyping(false);
    }, 600);
  };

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
