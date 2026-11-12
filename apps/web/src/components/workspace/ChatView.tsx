/** Hỏi đáp trực tiếp trên nội dung bản ghi kèm trích dẫn đoạn âm thanh liên quan. */
"use client";

import { useState, type FormEvent } from "react";
import { Loader2, Play, Send } from "lucide-react";
import { api } from "../../features/meetings/api";
import styles from "./Workspace.module.css";

interface ChatMessage {
  id: string;
  sender: "assistant" | "user";
  text: string;
  citations?: string[];
}

interface ChatViewProps {
  onSeekTo: (sourceId: string) => void;
  meetingId: string;
  sourceTimeMap?: Map<string, number>;
}

function formatSec(seconds: number): string {
  const m = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const s = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${m}:${s}`;
}

const initialMessages: ChatMessage[] = [
  {
    id: "welcome",
    sender: "assistant",
    text: "Hãy đặt câu hỏi về bất kỳ chi tiết, quyết định hoặc việc cần làm nào trong cuộc họp này. Tôi sẽ trả lời dựa trên bản ghi và kèm liên kết nghe lại đoạn gốc.",
  },
];

const quickQuestions = [
  "Cuộc họp đã thống nhất những điều gì?",
  "Việc nào đang chưa có người phụ trách?",
  "Những rủi ro hoặc vấn đề còn bỏ ngỏ là gì?",
  "Tóm tắt các mốc thời gian đã cam kết?",
];

/** Hỏi đáp về cuộc họp với dẫn chứng từng câu thoại. */
export function ChatView({ onSeekTo, meetingId, sourceTimeMap }: ChatViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [inputQuestion, setInputQuestion] = useState("");
  const [isTyping, setIsTyping] = useState(false);

  const handleSend = async (textToSend?: string) => {
    const q = (textToSend ?? inputQuestion).trim();
    if (!q || isTyping) return;

    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, sender: "user", text: q }]);
    setInputQuestion("");
    setIsTyping(true);

    try {
      const response = await api.chat(meetingId, q);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          sender: "assistant",
          text: response.answer,
          citations: [...new Set(response.citations.flatMap((citation) => citation.sourceIds))],
        },
      ]);
    } catch (reason) {
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          sender: "assistant",
          text:
            reason instanceof Error
              ? reason.message
              : "Chưa thể trả lời lúc này. Vui lòng thử lại sau.",
        },
      ]);
    } finally {
      setIsTyping(false);
    }
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void handleSend();
  };

  return (
    <section className={styles.chatWrap} aria-label="Hỏi đáp về nội dung cuộc họp">
      <div className={styles.paneHeader} style={{ marginBottom: 0 }}>
        <div>
          <h2>Hỏi đáp theo bản ghi</h2>
          <p>Câu trả lời được đối chiếu từ lời thoại đã lưu kèm nút mở lại đúng đoạn âm thanh.</p>
        </div>
      </div>

      <div className={styles.chatLog} role="log" aria-live="polite">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`${styles.chatMsg} ${msg.sender === "assistant" ? styles.assistant : styles.user}`}
          >
            <p>{msg.text}</p>
            {msg.citations && msg.citations.length > 0 && (
              <div className={styles.citationRow}>
                {msg.citations.map((cid, index) => {
                  const time = sourceTimeMap?.get(cid);
                  return (
                    <button
                      key={cid}
                      type="button"
                      className="evidence-link"
                      onClick={() => onSeekTo(cid)}
                    >
                      <Play size={10} />
                      <span>
                        {time !== undefined
                          ? `Nghe dẫn chứng · ${formatSec(time)}`
                          : `Nghe dẫn chứng ${index + 1}`}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ))}

        {isTyping && (
          <div className={`${styles.chatMsg} ${styles.assistant}`}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                fontSize: "var(--text-xs)",
                color: "var(--ink-muted)",
              }}
            >
              <Loader2 size={13} className="animate-spin" />
              Đang tra cứu bản ghi...
            </span>
          </div>
        )}
      </div>

      <div className={styles.promptChips} aria-label="Câu hỏi gợi ý">
        {quickQuestions.map((q) => (
          <button
            key={q}
            type="button"
            className={styles.promptChip}
            onClick={() => void handleSend(q)}
            disabled={isTyping}
          >
            {q}
          </button>
        ))}
      </div>

      <form className={styles.chatForm} onSubmit={onSubmit}>
        <input
          value={inputQuestion}
          onChange={(event) => setInputQuestion(event.target.value)}
          placeholder="Đặt câu hỏi về cuộc họp này..."
          aria-label="Nhập câu hỏi về cuộc họp"
          className="input-control"
          disabled={isTyping}
        />
        <button
          className="btn btn-primary"
          type="submit"
          aria-label="Gửi câu hỏi"
          disabled={isTyping || !inputQuestion.trim()}
        >
          <Send size={15} />
          <span>Hỏi</span>
        </button>
      </form>
    </section>
  );
}
