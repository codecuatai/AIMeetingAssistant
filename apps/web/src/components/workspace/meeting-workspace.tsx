"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ActionItem } from "@ai-meeting/contracts";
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
  Mic,
} from "lucide-react";

const tabItems: Array<{ key: MeetingTab; label: string; icon: ReactNode }> = [
  { key: "recording", label: "Ghi âm", icon: <Mic size={16} /> },
  { key: "audio", label: "Xử lý âm thanh", icon: <AudioLines size={16} /> },
  { key: "transcript", label: "Bản ghi", icon: <FileText size={16} /> },
  { key: "summary", label: "Tóm tắt", icon: <Sparkles size={16} /> },
  { key: "actions", label: "Việc cần làm", icon: <CheckSquare size={16} /> },
  { key: "decisions", label: "Quyết định", icon: <Scale size={16} /> },
  { key: "chat", label: "Hỏi đáp", icon: <MessageCircle size={16} /> },
];

const validTabs = new Set<MeetingTab>(tabItems.map((item) => item.key));

function tabFromHash(defaultTab: MeetingTab): MeetingTab {
  if (typeof window === "undefined") return defaultTab;
  const value = window.location.hash.replace(/^#/, "") as MeetingTab;
  return validTabs.has(value) ? value : defaultTab;
}

function keepStableAssetUrls(previous: MeetingFixture, next: MeetingFixture): MeetingFixture {
  if (previous.id !== next.id) return next;
  const identity = (asset: NonNullable<MeetingFixture["assets"]>[number]) =>
    `${asset.kind}:${asset.objectKey ?? asset.assetId ?? "unknown"}`;
  const previousAssets = new Map((previous.assets ?? []).map((asset) => [identity(asset), asset.downloadUrl]));
  const previousOriginal = [...(previous.assets ?? [])].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const nextOriginal = [...(next.assets ?? [])].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const sameOriginal = Boolean(
    previousOriginal &&
    nextOriginal &&
    (previousOriginal.objectKey ?? previousOriginal.assetId) === (nextOriginal.objectKey ?? nextOriginal.assetId),
  );
  return {
    ...next,
    audioUrl: sameOriginal ? previous.audioUrl ?? next.audioUrl : next.audioUrl,
    assets: next.assets?.map((asset) => ({
      ...asset,
      downloadUrl: previousAssets.get(identity(asset)) ?? asset.downloadUrl,
    })),
  };
}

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
  // New meetings start at the recording step. A valid URL hash remains an
  // explicit deep link to another tab.
  const [activeTab, setActiveTab] = useState<MeetingTab>(tabFromHash("recording"));
  const [activeSource, setActiveSource] = useState("s2");
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [mediaDuration, setMediaDuration] = useState(0);
  const [localAudioUrl, setLocalAudioUrl] = useState<string>();
  const meetingIdRef = useRef(fixture.id);

  useEffect(() => {
    return () => {
      if (localAudioUrl) URL.revokeObjectURL(localAudioUrl);
    };
  }, [localAudioUrl]);

  useEffect(() => {
    const isNewMeeting = meetingIdRef.current !== fixture.id;
    setCurrentFixture((previous) => keepStableAssetUrls(previous, fixture));
    if (isNewMeeting) {
      setCurrentTime(0);
      setActiveSource("s2");
      setIsPlaying(false);
      setMediaDuration(fixture.transcript.at(-1)?.endTime ?? 0);
      setActiveTab(tabFromHash("recording"));
    }
    if (fixture.audioUrl) setLocalAudioUrl(undefined);
    meetingIdRef.current = fixture.id;
  }, [fixture]);

  const output = currentFixture.output.executiveSummary8Groups;
  const transcript = currentFixture.transcript;
  const duration = mediaDuration || transcript.at(-1)?.endTime || 0;
  const audioUrl = localAudioUrl ?? currentFixture.audioUrl;
  const speakerCount = new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0])).size;

  useEffect(() => {
    const handleHashChange = () => setActiveTab(tabFromHash("recording"));
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  function seekTo(sourceId: string) {
    const source = transcript.find((row) => row.sourceId === sourceId);
    if (!source) return;
    setActiveSource(sourceId);
    setCurrentTime(source.startTime);
    if (audioUrl) {
      if (activeTab !== "recording") changeTab("recording");
      setIsPlaying(true);
    }
  }

  function changeTab(tab: MeetingTab) {
    setActiveTab(tab);
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${tab}`);
  }

  async function approveMeeting() {
    await api.review(currentFixture.id, "CONFIRM");
    await onRefresh?.();
  }

  async function exportMeeting() {
    const response = await api.exportMeeting(currentFixture.id, "markdown");
    const blobUrl = URL.createObjectURL(await api.downloadExport(currentFixture.id, response.asset.assetId));
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = `${currentFixture.title.replace(/[^\\w\\-\\sÀ-ỹ]/g, "").trim() || "bien-ban-cuoc-hop"}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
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

  async function createAction(payload: {
    taskDescription: string;
    assignee?: string | null;
    priority: ActionItem["priority"];
    category: string;
    deadlineIso?: string | null;
  }) {
    const created = await api.createAction(currentFixture.id, payload);
    const item = created as unknown as ActionItem;
    setCurrentFixture((previous) => {
      const groups = previous.output.executiveSummary8Groups;
      return {
        ...previous,
        output: {
          ...previous.output,
          executiveSummary8Groups: {
            ...groups,
            actionItems: [...groups.actionItems, item],
            unassignedAlerts: item.isUnassigned ? [...groups.unassignedAlerts, item] : groups.unassignedAlerts,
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
          setActiveTab={changeTab}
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
              onClick={() => changeTab(tab.key)}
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
          {activeTab === "recording" && (
            currentFixture.operationalMode === "REALTIME_STREAMING" ? (
              <LiveRecordingPanel
                meetingId={currentFixture.id}
                meetingStatus={currentFixture.status}
                onRefresh={onRefresh}
                onAudioReady={(file) => setLocalAudioUrl(URL.createObjectURL(file))}
              />
            ) : (
              <section className="tab-view recording-empty-state">
                <div className="content-heading">
                  <div>
                    <span className="eyebrow">Ghi âm cuộc họp</span>
                    <h2>Cuộc họp này dùng tệp đã tải lên</h2>
                    <p>Không có thao tác ghi âm trực tiếp cho cuộc họp được tạo từ tệp media.</p>
                  </div>
                </div>
              </section>
            )
          )}

          {activeTab === "audio" && <AudioProcessingPanel fixture={currentFixture} duration={duration} />}

          {activeTab === "transcript" && (
            <TranscriptView transcript={transcript} activeSource={activeSource} onSeekTo={seekTo} status={currentFixture.status} />
          )}

          {activeTab === "summary" && (
            <SummaryView output={output} onSeekTo={seekTo} />
          )}

          {activeTab === "actions" && (
            <ActionItemsView
              actionItems={output.actionItems}
              onSeekTo={seekTo}
              onUpdate={updateAction}
              onCreate={createAction}
            />
          )}

          {activeTab === "decisions" && (
            <DecisionsView decisions={allDecisions} onSeekTo={seekTo} />
          )}

          {activeTab === "chat" && <ChatView meetingId={currentFixture.id} onSeekTo={seekTo} />}
        </main>

        {activeTab === "recording" && (
          <AudioPlayerBar
            isPlaying={isPlaying}
            onTogglePlay={() => {
              if (audioUrl) setIsPlaying((v) => !v);
            }}
            currentTime={currentTime}
            duration={duration}
            onSeek={(sec) => setCurrentTime(sec)}
            audioUrl={audioUrl}
            disabled={!audioUrl}
            onDurationChange={(seconds) => {
              if (Number.isFinite(seconds) && seconds > 0) setMediaDuration(seconds);
            }}
          />
        )}
      </div>
    </AppShell>
  );
}
