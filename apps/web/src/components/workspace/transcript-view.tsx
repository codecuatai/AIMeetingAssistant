"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Search, Play, Check, Copy } from "lucide-react";
import type { TranscriptUtterance } from "../../features/meetings/model";

interface TranscriptViewProps {
  transcript: TranscriptUtterance[];
  activeSource: string;
  onSeekTo: (sourceId: string) => void;
}

function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, "0");
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

export function TranscriptView({ transcript, activeSource, onSeekTo }: TranscriptViewProps) {
  const [search, setSearch] = useState("");
  const [activeSpeaker, setActiveSpeaker] = useState("Tất cả");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const transcriptListRef = useRef<HTMLDivElement>(null);
  const hasLiveTranscript = transcript.some((row) => row.isLive);
  const lastTranscriptText = transcript.at(-1)?.text;

  useEffect(() => {
    if (!hasLiveTranscript || !transcriptListRef.current) return;
    transcriptListRef.current.scrollTop = transcriptListRef.current.scrollHeight;
  }, [hasLiveTranscript, lastTranscriptText, transcript.length]);

  const speakers = useMemo(() => {
    return ["Tất cả", ...Array.from(new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0])))];
  }, [transcript]);

  const filteredTranscript = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return transcript.filter((row) => {
      const speakerMatches = activeSpeaker === "Tất cả" || row.speakerLabel.startsWith(activeSpeaker);
      const searchMatches = !normalized || `${row.speakerLabel} ${row.text}`.toLowerCase().includes(normalized);
      return speakerMatches && searchMatches;
    });
  }, [activeSpeaker, transcript, search]);

  const handleCopy = (e: React.MouseEvent, id: string, text: string) => {
    e.stopPropagation();
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <section className="transcript-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Nội dung chính</span>
          <h2>Bản ghi cuộc họp</h2>
          <p>Nhấn vào một câu để nghe lại đúng đoạn audio đó.</p>
        </div>
        <span className={`ready-label ${hasLiveTranscript ? "live-ready-label" : ""}`}>
          <i /> {hasLiveTranscript ? `Đang nhận diện · ${transcript.filter((row) => row.isLive).length} đoạn realtime` : `Đã ghi âm đầy đủ (${transcript.length} đoạn)`}
        </span>
      </div>

      <div className="transcript-tools">
        <label className="search-field">
          <Search size={16} color="var(--muted)" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Tìm kiếm trong bản ghi..."
            aria-label="Tìm trong bản ghi"
          />
        </label>

        <div className="speaker-filter" aria-label="Lọc theo người nói">
          {speakers.map((speaker) => (
            <button
              type="button"
              className={`filter-chip ${activeSpeaker === speaker ? "active" : ""}`}
              key={speaker}
              onClick={() => setActiveSpeaker(speaker)}
            >
              {speaker}
            </button>
          ))}
        </div>
      </div>

      <div className="transcript-list" aria-label="Danh sách bản ghi" role="feed" aria-live="polite" ref={transcriptListRef}>
        {filteredTranscript.map((utterance) => {
          const isSelected = activeSource === utterance.sourceId;
          return (
            <div
              key={utterance.sourceId}
              className={`transcript-row ${isSelected ? "selected" : ""}`}
              onClick={() => onSeekTo(utterance.sourceId)}
              style={{ cursor: "pointer" }}
            >
              <span className="transcript-time">{formatTime(utterance.startTime)}</span>
              <span className="transcript-content">
                <span className="transcript-meta">
                  <strong>{utterance.speakerLabel}:</strong>
                  <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <button
                      type="button"
                      onClick={(e) => handleCopy(e, utterance.sourceId, utterance.text)}
                      title="Sao chép đoạn thoại"
                      style={{
                        padding: "2px 6px",
                        borderRadius: "4px",
                        fontSize: "10px",
                        color: "var(--muted)",
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "4px",
                      }}
                    >
                      {copiedId === utterance.sourceId ? <Check size={11} color="var(--success)" /> : <Copy size={11} />}
                      {copiedId === utterance.sourceId ? "Đã chép" : "Chép"}
                    </button>
                    <span className="listen-label">
                      <Play size={10} /> Nghe đoạn này
                    </span>
                    {utterance.isLive && <span className={`transcript-live-badge ${utterance.isFinal ? "final" : ""}`}>{utterance.isFinal ? "Đã chốt" : "Realtime"}</span>}
                  </span>
                </span>
                <span className="transcript-text">{utterance.text}</span>
              </span>
            </div>
          );
        })}

        {filteredTranscript.length === 0 && (
          <div className="empty-state">
            <Search size={28} color="var(--faint)" />
            <strong>Không tìm thấy nội dung phù hợp</strong>
            <span>Thử tìm kiếm bằng từ khóa hoặc tên người nói khác.</span>
          </div>
        )}
      </div>
    </section>
  );
}
