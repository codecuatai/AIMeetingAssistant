"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";
import { api } from "../../features/meetings/api";
import { AppShell } from "../layout/app-shell";
import { AudioProcessingPanel } from "./audio-processing-panel";
import { MeetingHeader } from "./meeting-header";
import { TranscriptView } from "./transcript-view";
import { SummaryView } from "./summary-view";
import { ActionItemsView } from "./action-items-view";
import { DecisionsView } from "./decisions-view";
import { ChatView } from "./chat-view";
import { AudioPlayerBar } from "./audio-player-bar";
import { LiveRecordingPanel } from "./live-recording-panel";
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

export function MeetingWorkspace({
  fixture,
  onRefresh,
  onDelete,
}: {
  fixture: MeetingFixture;
  onRefresh?: () => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const [currentFixture, setCurrentFixture] = useState(fixture);
  const [activeTab, setActiveTab] = useState<MeetingTab>(
    fixture.operationalMode === "REALTIME_STREAMING" ? "transcript" : "audio",
  );
  const [activeSource, setActiveSource] = useState("s2");
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [mediaDuration, setMediaDuration] = useState(0);

  useEffect(() => {
    setCurrentFixture(fixture);
    setCurrentTime(0);
    setActiveSource("s2");
    setIsPlaying(false);
    setMediaDuration(fixture.transcript.at(-1)?.endTime ?? 0);
  }, [fixture]);

  const output = currentFixture.output.executiveSummary8Groups;
  const duration = mediaDuration || currentFixture.transcript.at(-1)?.endTime || 0;
  const speakerCount = new Set(currentFixture.transcript.map((row) => row.speakerLabel.split(" · ")[0])).size;

  useEffect(() => {
    if (!isPlaying || currentFixture.audioUrl) return;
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
  }, [currentFixture.audioUrl, duration, isPlaying]);

  function seekTo(sourceId: string) {
    const source = currentFixture.transcript.find((row) => row.sourceId === sourceId);
    if (!source) return;
    setActiveSource(sourceId);
    setCurrentTime(source.startTime);
    setIsPlaying(true);
  }

  async function approveMeeting() {
    await api.review(currentFixture.id, "CONFIRM");
    await onRefresh?.();
  }

  async function exportMeeting() {
    const response = await api.exportMeeting(currentFixture.id, "markdown");
    if (response.asset.downloadUrl) window.open(response.asset.downloadUrl, "_blank", "noopener,noreferrer");
    await onRefresh?.();
  }

  async function updateAction(taskId: string, update: { status?: (typeof output.actionItems)[number]["status"]; assignee?: string }) {
    await api.updateAction(currentFixture.id, taskId, update);
    setCurrentFixture((previous) => {
      const groups = previous.output.executiveSummary8Groups;
      const actionItems = groups.actionItems.map((item) => item.taskId === taskId
        ? { ...item, ...update, ...(update.assignee ? { isUnassigned: false, alertBadge: undefined } : {}) }
        : item);
      return {
        ...previous,
        output: {
          ...previous.output,
          executiveSummary8Groups: {
            ...groups,
            actionItems,
            unassignedAlerts: actionItems.filter((item) => item.isUnassigned),
          },
        },
      };
    });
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
          fixture={currentFixture}
          speakerCount={speakerCount}
          setActiveTab={setActiveTab}
          onApprove={approveMeeting}
          onExport={exportMeeting}
          onDelete={onDelete}
          isSaving={false}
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
          {activeTab === "audio" && <AudioProcessingPanel fixture={currentFixture} duration={duration} />}

          {activeTab === "transcript" && (
            <>
              {currentFixture.operationalMode === "REALTIME_STREAMING" && (
                <LiveRecordingPanel
                  meetingId={currentFixture.id}
                  meetingStatus={currentFixture.status}
                  onRefresh={onRefresh}
                />
              )}
              <TranscriptView
                transcript={currentFixture.transcript}
                activeSource={activeSource}
                onSeekTo={seekTo}
              />
            </>
          )}

          {activeTab === "summary" && (
            <SummaryView output={output} onSeekTo={seekTo} />
          )}

          {activeTab === "actions" && (
            <ActionItemsView
              actionItems={output.actionItems}
              onSeekTo={seekTo}
              onUpdate={updateAction}
            />
          )}

          {activeTab === "decisions" && (
            <DecisionsView decisions={allDecisions} onSeekTo={seekTo} />
          )}

          {activeTab === "chat" && <ChatView meetingId={currentFixture.id} onSeekTo={seekTo} />}
        </main>

        <AudioPlayerBar
          isPlaying={isPlaying}
          onTogglePlay={() => setIsPlaying((v) => !v)}
          currentTime={currentTime}
          duration={duration}
          onSeek={(sec) => setCurrentTime(sec)}
          audioUrl={currentFixture.audioUrl}
          onDurationChange={(seconds) => {
            if (Number.isFinite(seconds) && seconds > 0) setMediaDuration(seconds);
          }}
        />
      </div>
    </AppShell>
  );
}
