"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";
import { AppShell } from "../layout/app-shell";
import { AudioProcessingPanel } from "./audio-processing-panel";
import { MeetingHeader } from "./meeting-header";
import { TranscriptView } from "./transcript-view";
import { SummaryView } from "./summary-view";
import { ActionItemsView } from "./action-items-view";
import { DecisionsView } from "./decisions-view";
import { ChatView } from "./chat-view";
import { AudioPlayerBar } from "./audio-player-bar";
import {
  AudioLines,
  FileText,
  Sparkles,
  CheckSquare,
  Scale,
  MessageCircle,
} from "lucide-react";

const tabItems: Array<{ key: MeetingTab; label: string; icon: ReactNode }> = [
  { key: "audio", label: "Xử lý âm thanh", icon: <AudioLines size={16} /> },
  { key: "transcript", label: "Bản ghi", icon: <FileText size={16} /> },
  { key: "summary", label: "Tóm tắt", icon: <Sparkles size={16} /> },
  { key: "actions", label: "Việc cần làm", icon: <CheckSquare size={16} /> },
  { key: "decisions", label: "Quyết định", icon: <Scale size={16} /> },
  { key: "chat", label: "Hỏi đáp", icon: <MessageCircle size={16} /> },
];

export function MeetingWorkspace({ fixture }: { fixture: MeetingFixture }) {
  const [activeTab, setActiveTab] = useState<MeetingTab>("audio");
  const [activeSource, setActiveSource] = useState("s2");
  const [currentTime, setCurrentTime] = useState(16);
  const [isPlaying, setIsPlaying] = useState(false);

  const output = fixture.output.executiveSummary8Groups;
  const duration = fixture.transcript.at(-1)?.endTime ?? 174;
  const speakerCount = new Set(fixture.transcript.map((row) => row.speakerLabel.split(" · ")[0])).size;

  useEffect(() => {
    if (!isPlaying) return;
    const timer = window.setInterval(() => {
      setCurrentTime((value) => {
        if (value >= duration) {
          setIsPlaying(false);
          return 0;
        }
        return value + 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [duration, isPlaying]);

  function seekTo(sourceId: string) {
    const source = fixture.transcript.find((row) => row.sourceId === sourceId);
    if (!source) return;
    setActiveSource(sourceId);
    setCurrentTime(source.startTime);
    setIsPlaying(true);
  }

  const allDecisions = [
    ...output.finalDecisions,
    ...output.tentativeDecisions,
    ...output.unresolvedIssues,
  ];

  return (
    <AppShell>
      <div className="workspace-page">
        <MeetingHeader
          fixture={fixture}
          speakerCount={speakerCount}
          setActiveTab={setActiveTab}
        />

        <nav className="meeting-tabs" aria-label="Nội dung cuộc họp" role="tablist">
          {tabItems.map((tab) => (
            <button
              className={`meeting-tab ${activeTab === tab.key ? "active" : ""}`}
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              role="tab"
              aria-selected={activeTab === tab.key}
              type="button"
            >
              <span>{tab.icon}</span>
              {tab.label}
              {tab.key === "actions" && <em>{output.actionItems.length}</em>}
            </button>
          ))}
        </nav>

        <main className="meeting-content panel-surface">
          {activeTab === "audio" && <AudioProcessingPanel fixture={fixture} />}

          {activeTab === "transcript" && (
            <TranscriptView
              transcript={fixture.transcript}
              activeSource={activeSource}
              onSeekTo={seekTo}
            />
          )}

          {activeTab === "summary" && (
            <SummaryView output={output} onSeekTo={seekTo} />
          )}

          {activeTab === "actions" && (
            <ActionItemsView
              actionItems={output.actionItems}
              onSeekTo={seekTo}
            />
          )}

          {activeTab === "decisions" && (
            <DecisionsView decisions={allDecisions} onSeekTo={seekTo} />
          )}

          {activeTab === "chat" && <ChatView onSeekTo={seekTo} />}
        </main>

        <AudioPlayerBar
          isPlaying={isPlaying}
          onTogglePlay={() => setIsPlaying((v) => !v)}
          currentTime={currentTime}
          duration={duration}
          onSeek={(sec) => setCurrentTime(sec)}
        />
      </div>
    </AppShell>
  );
}
