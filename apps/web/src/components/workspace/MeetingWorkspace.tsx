/** Điều phối các tab, bản ghi đối chiếu, phát âm thanh và thao tác trong workspace cuộc họp. */
"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ActionItem, DecisionItem, OrgVoiceProfile, ProjectSummary } from "@ai-meeting/contracts";
import type { MeetingFixture, MeetingTab } from "../../features/meetings/model";
import { api } from "../../features/meetings/api";
import { useAuth } from "../../features/auth/auth-context";
import { AppShell } from "../layout/app-shell";
import { AudioProcessingPanel } from "./AudioProcessingPanel";
import { MeetingHeader, type ExportActionKind } from "./MeetingHeader";
import { TranscriptView } from "./TranscriptView";
import { SummaryView } from "./SummaryView";
import { ActionItemsView } from "./ActionItemsView";
import { DecisionsView } from "./DecisionsView";
import { ChatView } from "./ChatView";
import { AudioPlayerBar } from "./AudioPlayerBar";
import { LiveRecordingPanel } from "./LiveRecordingPanel";
import type { ApiTranscriptPreview } from "../../lib/api-client";
import { newestRecordingPreview } from "../../lib/live-transcript";
import styles from "./Workspace.module.css";
import {
  AlertCircle,
  ArrowRight,
  AudioLines,
  CheckCircle2,
  CheckSquare,
  Clock3,
  FileAudio,
  FileText,
  FileVideo,
  Loader2,
  MessageCircle,
  Mic,
  Scale,
  Sparkles,
} from "lucide-react";

const tabItems: Array<{ key: MeetingTab; label: string; description: string; icon: ReactNode }> = [
  {
    key: "recording",
    label: "Ghi âm",
    description: "Lưu âm thanh hoặc video gốc làm căn cứ nghe lại.",
    icon: <Mic size={15} />,
  },
  {
    key: "audio",
    label: "Xử lý",
    description: "Tách tiếng, giảm vọng, khử nhiễu và chuẩn hóa âm lượng.",
    icon: <AudioLines size={15} />,
  },
  {
    key: "transcript",
    label: "Bản ghi",
    description: "Chuyển giọng nói thành văn bản và tách từng người phát biểu.",
    icon: <FileText size={15} />,
  },
  {
    key: "summary",
    label: "Tóm tắt",
    description: "Mỗi chủ đề đã bàn gì, chốt gì và đoạn ghi âm để nghe lại.",
    icon: <Sparkles size={15} />,
  },
  {
    key: "actions",
    label: "Việc cần làm",
    description: "Danh sách công việc, người phụ trách và đoạn ghi âm giao việc.",
    icon: <CheckSquare size={15} />,
  },
  {
    key: "decisions",
    label: "Quyết định",
    description: "Theo dõi các điểm đã chốt, cần xem lại hoặc còn bỏ ngỏ.",
    icon: <Scale size={15} />,
  },
  {
    key: "chat",
    label: "Hỏi đáp",
    description: "Đặt câu hỏi dựa trên toàn bộ bản ghi đã lập chỉ mục.",
    icon: <MessageCircle size={15} />,
  },
];

const validTabs = new Set<MeetingTab>(tabItems.map((item) => item.key));

type TabProgress = "complete" | "processing" | "failed" | "pending";

function getTabProgress(fixture: MeetingFixture): Record<MeetingTab, TabProgress> {
  const status = fixture.status;
  const isLive = fixture.operationalMode === "REALTIME_STREAMING";
  const liveRecording = status === "RECORDING";
  const liveSpeechRunning =
    liveRecording && fixture.transcriptPreview?.processingStatus === "RUNNING";
  const stage = (name: string) =>
    fixture.pipelineStages?.find((item) => item.stage === name)?.status;
  const hasOriginal = fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA") ?? false;
  const audioRun = stage("AUDIO_PREPROCESSING_ARTIFACTS") ?? stage("AUDIO_PREPROCESSING");
  const speechRun = stage("SPEECH_TO_TEXT");
  const speakerRun = stage("SPEAKER_DIARIZATION");
  const speakerRetryRun = stage("SPEAKER_DIARIZATION_RETRY");
  const intelligenceRun = stage("INTELLIGENCE");
  const ragRun = stage("RAG_INDEXING");
  const transcriptFinished = ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(status);
  const llmFinished = ["VERIFIED_READY", "EXPORTED"].includes(status);
  const hasNormalized =
    fixture.assets?.some((asset) => asset.kind === "NORMALIZED_AUDIO") ?? false;

  const recording: TabProgress =
    status === "RECORDING"
      ? "processing"
      : hasOriginal
        ? "complete"
        : status === "FAILED"
          ? "failed"
          : status === "UPLOADING"
            ? "processing"
            : "pending";

  const audio: TabProgress =
    stage("MEDIA_INGESTION") === "FAILED" || audioRun === "FAILED"
      ? "failed"
      : audioRun === "COMPLETED" || hasNormalized || transcriptFinished || speakerRun === "COMPLETED"
        ? "complete"
        : liveRecording || audioRun === "RUNNING" || (hasOriginal && status === "UPLOADING") || (isLive && status === "PROCESSING_SPEECH")
          ? "processing"
          : "pending";

  const transcript: TabProgress =
    speechRun === "FAILED" || speakerRun === "FAILED" || speakerRetryRun === "FAILED"
      ? "failed"
      : speakerRun === "COMPLETED" || (transcriptFinished && !speechRun)
        ? "complete"
        : isLive
          ? status !== "FAILED" && !llmFinished && (liveRecording || liveSpeechRunning || ["UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(status) || speakerRetryRun === "RUNNING" || speechRun === "RUNNING" || speakerRun === "RUNNING")
            ? "processing"
            : "pending"
          : speakerRetryRun === "RUNNING" ||
              status === "ALIGNING_SPEAKERS" ||
              speechRun === "RUNNING" ||
              speakerRun === "RUNNING" ||
              ["PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(status)
            ? "processing"
            : "pending";

  const summary: TabProgress =
    intelligenceRun === "FAILED"
      ? "failed"
      : intelligenceRun === "COMPLETED" || (llmFinished && !intelligenceRun)
        ? "complete"
        : status === "EXTRACTING_LLM" || intelligenceRun === "RUNNING" || (isLive && transcript === "complete" && !llmFinished && status !== "FAILED")
          ? "processing"
          : "pending";

  const extracted: TabProgress = summary === "complete" ? "complete" : summary === "processing" ? "processing" : "pending";

  const chat: TabProgress =
    ragRun === "FAILED"
      ? "failed"
      : ragRun === "COMPLETED" || (llmFinished && !ragRun)
        ? "complete"
        : ragRun === "RUNNING" || (isLive && summary === "complete" && !llmFinished && status !== "FAILED")
          ? "processing"
          : "pending";

  return { recording, audio, transcript, summary, actions: extracted, decisions: extracted, chat };
}

const progressLabels: Record<TabProgress, string> = {
  complete: "Đã xong",
  processing: "Đang xử lý",
  failed: "Gặp lỗi",
  pending: "Chờ xử lý",
};

function stageDetail(tab: MeetingTab, fixture: MeetingFixture): string | null {
  const failed = (stage: string) =>
    fixture.pipelineStages?.some((item) => item.stage === stage && item.status === "FAILED");
  if (
    tab === "recording" &&
    fixture.status === "FAILED" &&
    !fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA")
  ) {
    return "Chưa lưu được tệp nguồn để bắt đầu xử lý.";
  }
  if (tab === "audio" && failed("MEDIA_INGESTION")) {
    return "Đã lưu tệp gốc nhưng không đọc được định dạng âm thanh để xử lý.";
  }
  if (tab === "audio" && (failed("AUDIO_PREPROCESSING") || failed("AUDIO_PREPROCESSING_ARTIFACTS"))) {
    return "Không thể hoàn tất bước làm sạch âm thanh. Kiểm tra các bước bên dưới.";
  }
  if (tab === "transcript" && failed("SPEECH_TO_TEXT")) {
    return "Chưa chuyển được âm thanh thành văn bản.";
  }
  if (tab === "transcript" && failed("SPEAKER_DIARIZATION")) {
    return "Đã có lời thoại nhưng chưa hoàn tất bước phân tách người nói.";
  }
  if (tab === "summary" && fixture.status !== "EXTRACTING_LLM" && failed("INTELLIGENCE")) {
    return "Chưa tạo được biên bản tóm tắt; việc cần làm và quyết định đang chờ cùng lượt phân tích này.";
  }
  if ((tab === "actions" || tab === "decisions") && failed("INTELLIGENCE")) {
    return "Đang chờ hoàn tất lượt tổng hợp nội dung để trích xuất mục này.";
  }
  if (tab === "chat" && failed("RAG_INDEXING")) {
    return "Không lập được chỉ mục bản ghi cho tính năng hỏi đáp.";
  }
  return null;
}

function tabFromHash(defaultTab: MeetingTab): MeetingTab {
  if (typeof window === "undefined") return defaultTab;
  const value = window.location.hash.replace(/^#/, "") as MeetingTab;
  return validTabs.has(value) ? value : defaultTab;
}

function formatMediaSize(bytes?: number): string | null {
  if (bytes === undefined || !Number.isFinite(bytes)) return null;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatMediaDuration(seconds: number): string | null {
  if (!Number.isFinite(seconds) || seconds <= 0) return null;
  const minutes = Math.floor(seconds / 60);
  const remaining = Math.floor(seconds % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${remaining}`;
}

function keepStableAssetUrls(previous: MeetingFixture, next: MeetingFixture): MeetingFixture {
  if (previous.id !== next.id) return next;
  const identity = (asset: NonNullable<MeetingFixture["assets"]>[number]) =>
    `${asset.kind}:${asset.objectKey ?? asset.assetId ?? "unknown"}`;
  const previousAssets = new Map(
    (previous.assets ?? []).map((asset) => [identity(asset), asset.downloadUrl]),
  );
  const previousOriginal = [...(previous.assets ?? [])]
    .reverse()
    .find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const nextOriginal = [...(next.assets ?? [])]
    .reverse()
    .find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const sameOriginal = Boolean(
    previousOriginal &&
      nextOriginal &&
      (previousOriginal.objectKey ?? previousOriginal.assetId) ===
        (nextOriginal.objectKey ?? nextOriginal.assetId),
  );
  return {
    ...next,
    audioUrl: sameOriginal ? (previous.audioUrl ?? next.audioUrl) : next.audioUrl,
    assets: next.assets?.map((asset) => ({
      ...asset,
      downloadUrl: previousAssets.get(identity(asset)) ?? asset.downloadUrl,
    })),
  };
}

function defaultTabForFixture(fixture: MeetingFixture): MeetingTab {
  if (["VERIFIED_READY", "EXPORTED"].includes(fixture.status)) {
    return "summary";
  }
  if (fixture.status === "TRANSCRIPT_READY") {
    return "transcript";
  }
  return "recording";
}

/** Workspace chính cho một cuộc họp: biên bản, bản ghi, bằng chứng âm thanh và điều khiển thu âm. */
export function MeetingWorkspace({
  fixture,
  onRefresh,
  onDelete,
}: {
  fixture: MeetingFixture;
  onRefresh?: () => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const { user } = useAuth();
  const canManageMeeting = user?.role === "ADMIN" || user?.role === "MANAGER";
  const [currentFixture, setCurrentFixture] = useState(fixture);
  const [activeTab, setActiveTab] = useState<MeetingTab>(() =>
    tabFromHash(defaultTabForFixture(fixture)),
  );
  const [activeSource, setActiveSource] = useState("");
  const [mediaDuration, setMediaDuration] = useState(
    () => fixture.transcript.at(-1)?.endTime ?? 0,
  );
  const [localAudioUrl, setLocalAudioUrl] = useState<string>();
  const [recordingActive, setRecordingActive] = useState(false);
  const [streamPreview, setStreamPreview] = useState<ApiTranscriptPreview>();
  const [isRetryingSummary, setIsRetryingSummary] = useState(false);
  const [summaryRetryError, setSummaryRetryError] = useState<string | null>(null);
  const [speakerRetryError, setSpeakerRetryError] = useState<string | null>(null);
  const [isRetryingSpeakers, setIsRetryingSpeakers] = useState(false);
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
      setStreamPreview(undefined);
      setActiveSource("");
      setLocalAudioUrl(undefined);
      setMediaDuration(fixture.transcript.at(-1)?.endTime ?? 0);
      setActiveTab(tabFromHash(defaultTabForFixture(fixture)));
    }
    meetingIdRef.current = fixture.id;
  }, [fixture]);

  const output = currentFixture.output.executiveSummary8Groups;
  const recordingPreview = newestRecordingPreview(
    currentFixture.transcriptPreview,
    streamPreview,
    currentFixture.pipelineRevision,
  );
  const transcript = useMemo(() => {
    const previewVisibleDuringFinalize =
      ["RECORDING", "UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(
        currentFixture.status,
      ) && currentFixture.transcript.length === 0;
    const livePreviewSegments =
      previewVisibleDuringFinalize && recordingPreview?.source === "recording"
        ? (recordingPreview.segments ?? []).map((segment) => ({
            ...segment,
            isRetracted: false,
            isLive: true,
            isFinal: segment.isFinal ?? false,
          }))
        : [];
    return [...currentFixture.transcript, ...livePreviewSegments].sort(
      (left, right) => left.startTime - right.startTime,
    );
  }, [currentFixture.status, currentFixture.transcript, recordingPreview]);

  const sourceTimeMap = useMemo(() => {
    const map = new Map<string, number>();
    for (const row of transcript) {
      map.set(row.sourceId, row.startTime);
    }
    return map;
  }, [transcript]);

  const duration = mediaDuration || transcript.at(-1)?.endTime || 0;
  const originalAudioUrl = localAudioUrl ?? currentFixture.audioUrl;
  const speakerCount = new Set(
    transcript
      .map((row) => row.speakerLabel.split(" · ")[0])
      .filter((label) => label !== "SPEAKER_UNKNOWN"),
  ).size;
  const uploadedMedia = [...(currentFixture.assets ?? [])]
    .reverse()
    .find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const isUploadedMeeting = currentFixture.operationalMode !== "REALTIME_STREAMING";
  const mediaTypeLabel = currentFixture.mediaKind === "VIDEO" ? "Video" : "Âm thanh";
  const mediaDetails = [
    mediaTypeLabel,
    formatMediaSize(uploadedMedia?.byteSize),
    formatMediaDuration(duration),
  ].filter(Boolean);
  const displayFixture = { ...currentFixture, transcript, transcriptPreview: recordingPreview };
  const tabProgress = getTabProgress(displayFixture);
  const activeTabItem = tabItems.find((tab) => tab.key === activeTab)!;
  const activeTabDetail = stageDetail(activeTab, displayFixture);

  useEffect(() => {
    const handleHashChange = () => setActiveTab(tabFromHash("recording"));
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  const seekTo = useCallback(
    (sourceId: string) => {
      const source = transcript.find((row) => row.sourceId === sourceId);
      if (!source) return;
      setActiveSource(sourceId);
      const audio = document.getElementById("original-meeting-audio") as HTMLAudioElement | null;
      if (audio && originalAudioUrl) {
        audio.currentTime = source.startTime;
        void audio.play().catch(() => undefined);
      }
    },
    [originalAudioUrl, transcript],
  );

  function changeTab(tab: MeetingTab) {
    setActiveTab(tab);
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${window.location.search}#${tab}`,
    );
  }

  async function approveMeeting() {
    await api.review(currentFixture.id, "CONFIRM");
    await onRefresh?.();
  }

  async function retrySummary() {
    if (isRetryingSummary) return;
    setIsRetryingSummary(true);
    setSummaryRetryError(null);
    try {
      await api.retrySummary(currentFixture.id);
      setCurrentFixture((previous) => ({ ...previous, status: "EXTRACTING_LLM" }));
      await onRefresh?.();
    } catch (reason) {
      setSummaryRetryError(
        reason instanceof Error
          ? reason.message
          : "Không thể gửi yêu cầu tóm tắt lại. Vui lòng thử lại.",
      );
    } finally {
      setIsRetryingSummary(false);
    }
  }

  async function retryDiarization(minSpeakers?: number, maxSpeakers?: number) {
    if (isRetryingSpeakers) return;
    setIsRetryingSpeakers(true);
    setSpeakerRetryError(null);
    try {
      await api.retryDiarization(currentFixture.id, minSpeakers, maxSpeakers);
      setCurrentFixture((previous) => ({ ...previous, status: "ALIGNING_SPEAKERS" }));
      await onRefresh?.();
    } catch (reason) {
      setSpeakerRetryError(
        reason instanceof Error ? reason.message : "Không thể gửi yêu cầu phân tách lại người nói.",
      );
    } finally {
      setIsRetryingSpeakers(false);
    }
  }

  async function mergeSpeakers(source: string, target: string) {
    await api.mergeSpeakers(currentFixture.id, source, target);
    setCurrentFixture((previous) => ({
      ...previous,
      transcript: previous.transcript.map((row) =>
        row.speakerLabel === source ? { ...row, speakerLabel: target } : row,
      ),
    }));
    await onRefresh?.();
  }

  async function correctUtteranceSpeaker(sourceId: string, speakerLabel: string) {
    await api.correctUtteranceSpeaker(currentFixture.id, sourceId, speakerLabel);
    setCurrentFixture((previous) => ({
      ...previous,
      transcript: previous.transcript.map((row) =>
        row.sourceId === sourceId ? { ...row, speakerLabel } : row,
      ),
    }));
    await onRefresh?.();
  }

  const [voiceDirectory, setVoiceDirectory] = useState<OrgVoiceProfile[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);

  useEffect(() => {
    let active = true;
    if (canManageMeeting) {
      api
        .listVoiceDirectory()
        .then((items) => {
          if (active) setVoiceDirectory(items);
        })
        .catch(() => undefined);
    } else {
      setVoiceDirectory([]);
    }
    api
      .listProjects()
      .then((items) => {
        if (active) setProjects(Array.isArray(items) ? items : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [currentFixture.id, canManageMeeting]);

  async function changeProject(projectId: string | null) {
    await api.updateMeeting(currentFixture.id, { projectId });
    setCurrentFixture((previous) => ({ ...previous, projectId }));
    await onRefresh?.();
  }

  async function assignSpeaker(
    speakerLabel: string,
    payload: { voiceProfileId?: string | null; displayName?: string | null },
  ) {
    const assigned = await api.assignSpeaker(currentFixture.id, speakerLabel, payload);
    setCurrentFixture((previous) => ({
      ...previous,
      transcript: previous.transcript.map((row) =>
        row.speakerLabel.split(" · ")[0] === speakerLabel
          ? {
              ...row,
              speakerDisplayName: assigned.displayName ?? payload.displayName ?? row.speakerDisplayName,
              identitySource: assigned.identitySource,
            }
          : row,
      ),
    }));
    await onRefresh?.();
  }

  async function enrollSpeakerVoice(
    speakerLabel: string,
    payload: { displayName: string; note?: string | null },
  ) {
    const created = await api.enrollMeetingSpeakerVoice(currentFixture.id, speakerLabel, payload);
    setVoiceDirectory((previous) => [created, ...previous]);
    setCurrentFixture((previous) => ({
      ...previous,
      transcript: previous.transcript.map((row) =>
        row.speakerLabel.split(" · ")[0] === speakerLabel
          ? {
              ...row,
              speakerDisplayName: created.displayName,
              identitySource: "MANUAL",
            }
          : row,
      ),
    }));
    await onRefresh?.();
  }

  async function exportMeeting(format: ExportActionKind) {
    if (format === "print") {
      window.print();
      return;
    }
    const apiFormat = format === "json" ? "json" : "markdown";
    const response = await api.exportMeeting(currentFixture.id, apiFormat);
    const blob = await api.downloadExport(currentFixture.id, response.asset.assetId);
    if (format === "copy") {
      const text = await blob.text();
      await navigator.clipboard.writeText(text);
      return;
    }
    const blobUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = blobUrl;
    const ext = apiFormat === "json" ? "json" : "md";
    link.download = `${currentFixture.title.replace(/[^\w\-\sÀ-ỹ]/g, "").trim() || "bien-ban-cuoc-hop"}.${ext}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
  }

  async function createDecision(payload: {
    title: string;
    status: "FINAL" | "TENTATIVE" | "UNRESOLVED";
    rationale?: string | null;
  }) {
    const created = await api.createDecision(currentFixture.id, payload);
    const item = created as unknown as DecisionItem;
    setCurrentFixture((previous) => {
      const groups = previous.output.executiveSummary8Groups;
      return {
        ...previous,
        output: {
          ...previous.output,
          executiveSummary8Groups: {
            ...groups,
            finalDecisions:
              payload.status === "FINAL" ? [...groups.finalDecisions, item] : groups.finalDecisions,
            tentativeDecisions:
              payload.status === "TENTATIVE"
                ? [...groups.tentativeDecisions, item]
                : groups.tentativeDecisions,
            unresolvedIssues:
              payload.status === "UNRESOLVED"
                ? [...groups.unresolvedIssues, item]
                : groups.unresolvedIssues,
          },
        },
      };
    });
  }

  async function updateAction(
    taskId: string,
    update: { status?: ActionItem["status"]; assignee?: string },
  ) {
    await api.updateAction(currentFixture.id, taskId, update);
    setCurrentFixture((previous) => {
      const groups = previous.output.executiveSummary8Groups;
      const actionItems = groups.actionItems.map((item) =>
        item.taskId === taskId
          ? {
              ...item,
              ...update,
              ...(update.assignee ? { isUnassigned: false, alertBadge: undefined } : {}),
            }
          : item,
      );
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
            unassignedAlerts: item.isUnassigned
              ? [...groups.unassignedAlerts, item]
              : groups.unassignedAlerts,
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

  const deepLinkAppliedRef = useRef(false);

  useEffect(() => {
    if (deepLinkAppliedRef.current || typeof window === "undefined") return;
    const sourceParam = new URLSearchParams(window.location.search).get("source");
    if (!sourceParam) return;
    if (sourceTimeMap.has(sourceParam)) {
      deepLinkAppliedRef.current = true;
      setActiveTab("transcript");
      setActiveSource(sourceParam);
      const t = sourceTimeMap.get(sourceParam);
      const audio = document.getElementById("original-meeting-audio") as HTMLAudioElement | null;
      if (t !== undefined && audio) {
        audio.currentTime = t;
      }
    }
  }, [sourceTimeMap]);

  return (
    <AppShell>
      <div className={styles.workspace}>
        <div
          className={styles.workspaceInner}
          style={originalAudioUrl && !recordingActive ? { paddingBottom: 104 } : undefined}
        >
          <MeetingHeader
            fixture={displayFixture}
            speakerCount={speakerCount}
            actionCount={output.actionItems.length}
            unassignedCount={output.unassignedAlerts.length}
            projects={projects}
            onChangeProject={changeProject}
            setActiveTab={changeTab}
            onApprove={approveMeeting}
            onExport={exportMeeting}
            onDelete={onDelete}
            isSaving={false}
            canManageMeeting={canManageMeeting}
          />

          <div className={styles.tabRailWrap}>
            <nav className={styles.tabRail} aria-label="Nội dung cuộc họp" role="tablist">
              {tabItems.map((tab) => {
                const label =
                  tab.key === "recording" && isUploadedMeeting ? "Tệp tải lên" : tab.label;
                const progress = tabProgress[tab.key];
                return (
                  <button
                    key={tab.key}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === tab.key}
                    aria-label={label}
                    title={`${tab.description} (${progressLabels[progress]})`}
                    className={`${styles.tabButton} ${activeTab === tab.key ? styles.active : ""} ${progress === "failed" ? styles.failed : ""}`}
                    onClick={() => changeTab(tab.key)}
                  >
                    <span>
                      {tab.key === "recording" && isUploadedMeeting ? (
                        currentFixture.mediaKind === "VIDEO" ? (
                          <FileVideo size={15} />
                        ) : (
                          <FileAudio size={15} />
                        )
                      ) : (
                        tab.icon
                      )}
                    </span>
                    <span>{label}</span>
                    {tab.key === "actions" && output.actionItems.length > 0 && (
                      <span className={styles.tabCount}>{output.actionItems.length}</span>
                    )}
                    {tab.key === "decisions" && allDecisions.length > 0 && (
                      <span className={styles.tabCount}>{allDecisions.length}</span>
                    )}
                    {(progress === "processing" || progress === "failed") && (
                      <span aria-hidden="true" style={{ display: "inline-flex", alignItems: "center" }}>
                        {progress === "processing" ? (
                          <Loader2 size={13} className="animate-spin" color="var(--accent-primary)" />
                        ) : (
                          <AlertCircle size={13} color="var(--status-err)" />
                        )}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

          </div>

          <div
            className={`${styles.stageHint} ${tabProgress[activeTab] === "failed" ? styles.isFailed : ""}`}
            role="status"
          >
            <strong>
              {activeTab === "recording" && isUploadedMeeting
                ? "Tệp tải lên"
                : activeTabItem.label}{" "}
              · {progressLabels[tabProgress[activeTab]]}
            </strong>
            <span>{activeTabDetail ?? activeTabItem.description}</span>
          </div>

          {recordingActive && activeTab !== "recording" && (
            <div className={`${styles.reviewStrip} ${styles.isLive}`} role="status">
              <div className={styles.reviewText}>
                <strong>Đang ghi âm · bản ghi đang cập nhật</strong>
                <span>Bạn vẫn có thể theo dõi lời thoại trong lúc cuộc họp tiếp tục thu.</span>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => changeTab("recording")}
              >
                Về điều khiển ghi âm
              </button>
            </div>
          )}

          <div className={styles.bodySplit}>
            <main className={styles.mainPane}>
              {currentFixture.operationalMode === "REALTIME_STREAMING" && (
                <div hidden={activeTab !== "recording"}>
                  <LiveRecordingPanel
                    key={currentFixture.id}
                    meetingId={currentFixture.id}
                    meetingStatus={currentFixture.status}
                    pipelineRevision={currentFixture.pipelineRevision}
                    livePreview={recordingPreview}
                    finalTranscriptCount={currentFixture.transcript.length}
                    onOpenTranscript={() => changeTab("transcript")}
                    onTranscriptPreview={setStreamPreview}
                    onRefresh={onRefresh}
                    onRecordingChange={setRecordingActive}
                    onAudioReady={(file, recordedDuration) => {
                      setLocalAudioUrl(URL.createObjectURL(file));
                      if (recordedDuration > 0) setMediaDuration(recordedDuration);
                    }}
                  />
                </div>
              )}

              {activeTab === "recording" && currentFixture.operationalMode !== "REALTIME_STREAMING" && (
                <section aria-label="Tệp cuộc họp đã tải lên">
                  <div className={styles.uploadHero}>
                    <div className={styles.uploadIcon} aria-hidden="true">
                      {currentFixture.mediaKind === "VIDEO" ? (
                        <FileVideo size={26} />
                      ) : (
                        <FileAudio size={26} />
                      )}
                    </div>

                    <div className={styles.uploadMeta}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <span className={`status-badge ${uploadedMedia ? "is-ok" : "is-neutral"}`}>
                          {uploadedMedia ? <CheckCircle2 size={12} /> : <Clock3 size={12} />}
                          {uploadedMedia ? "Đã lưu tệp nguồn" : "Đang chờ tệp"}
                        </span>
                      </div>
                      <h2>
                        {uploadedMedia ? "Tệp cuộc họp đã sẵn sàng" : "Chưa có tệp cuộc họp"}
                      </h2>
                      <p>
                        {uploadedMedia
                          ? "Nghe lại bản ghi gốc ở thanh phía dưới hoặc chuyển sang xem lời thoại và biên bản."
                          : "Tệp cuộc họp chưa xuất hiện trong kho lưu trữ. Hãy tải lại sau khi quá trình tải lên hoàn tất."}
                      </p>

                      {uploadedMedia && mediaDetails.length > 0 && (
                        <div className={styles.uploadPills} aria-label="Thông tin tệp">
                          {mediaDetails.map((detail) => (
                            <span key={detail}>{detail}</span>
                          ))}
                        </div>
                      )}

                      <div style={{ marginTop: 6 }}>
                        <button
                          className="btn btn-secondary btn-sm"
                          type="button"
                          onClick={() => changeTab(transcript.length > 0 ? "transcript" : "audio")}
                        >
                          <span>
                            {transcript.length > 0 ? "Xem bản ghi lời nói" : "Xem tiến trình xử lý"}
                          </span>
                          <ArrowRight size={14} />
                        </button>
                      </div>
                    </div>
                  </div>
                </section>
              )}

              <div hidden={activeTab !== "audio"}>
                <AudioProcessingPanel fixture={currentFixture} duration={duration} />
              </div>

              {activeTab === "transcript" && (
                <TranscriptView
                  transcript={transcript}
                  activeSource={activeSource}
                  onSeekTo={seekTo}
                  progress={tabProgress.transcript}
                  pipelineStages={currentFixture.pipelineStages}
                  diarizationCapabilities={currentFixture.aiCapabilities?.diarization}
                  onRetryDiarization={canManageMeeting ? retryDiarization : undefined}
                  retryingSpeakers={
                    isRetryingSpeakers || currentFixture.status === "ALIGNING_SPEAKERS"
                  }
                  speakerRetryError={speakerRetryError}
                  onMergeSpeakers={
                    canManageMeeting &&
                    ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(
                      currentFixture.status,
                    )
                      ? mergeSpeakers
                      : undefined
                  }
                  onCorrectUtteranceSpeaker={
                    canManageMeeting &&
                    ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(currentFixture.status)
                      ? correctUtteranceSpeaker
                      : undefined
                  }
                  voiceDirectory={canManageMeeting ? voiceDirectory : []}
                  onAssignSpeaker={
                    canManageMeeting &&
                    ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(currentFixture.status)
                      ? assignSpeaker
                      : undefined
                  }
                  onEnrollSpeakerVoice={
                    canManageMeeting &&
                    ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(currentFixture.status)
                      ? enrollSpeakerVoice
                      : undefined
                  }
                  autoMergeSpeakers={currentFixture.aiCapabilities?.speakerAutoMerge}
                  liveRecording={currentFixture.status === "RECORDING"}
                  speechProcessing={
                    currentFixture.status === "RECORDING" &&
                    recordingPreview?.processingStatus === "RUNNING"
                  }
                />
              )}

              {activeTab === "summary" && (
                <SummaryView
                  output={output}
                  meetingTitle={currentFixture.title}
                  anchorDatetime={currentFixture.anchorDatetime}
                  durationSeconds={duration}
                  speakerCount={speakerCount}
                  transcriptCount={transcript.length}
                  sourceTimeMap={sourceTimeMap}
                  onSeekTo={seekTo}
                  failed={tabProgress.summary === "failed"}
                  failureReason={
                    currentFixture.pipelineStages?.find((stage) => stage.stage === "INTELLIGENCE")
                      ?.error
                  }
                  processing={tabProgress.summary === "processing"}
                  readyToGenerate={
                    currentFixture.status === "TRANSCRIPT_READY" &&
                    tabProgress.summary !== "complete"
                  }
                  onRetry={() => {
                    void retrySummary();
                  }}
                  retrying={isRetryingSummary}
                  retryError={summaryRetryError}
                />
              )}

              {activeTab === "actions" && (
                <ActionItemsView
                  actionItems={output.actionItems}
                  sourceTimeMap={sourceTimeMap}
                  onSeekTo={seekTo}
                  onUpdate={updateAction}
                  onCreate={createAction}
                />
              )}

              {activeTab === "decisions" && (
                <DecisionsView
                  decisions={allDecisions}
                  sourceTimeMap={sourceTimeMap}
                  onSeekTo={seekTo}
                  isProcessed={["VERIFIED_READY", "EXPORTED"].includes(currentFixture.status)}
                  onCreate={createDecision}
                />
              )}

              {activeTab === "chat" && (
                <ChatView
                  meetingId={currentFixture.id}
                  sourceTimeMap={sourceTimeMap}
                  onSeekTo={seekTo}
                />
              )}
            </main>

          </div>
        </div>

        {originalAudioUrl && !recordingActive && (
          <AudioPlayerBar
            playerId="original-meeting-audio"
            label="Âm thanh gốc"
            audioUrl={originalAudioUrl}
            initialDuration={duration}
            onRetryAudio={async () => {
              if (!uploadedMedia?.objectKey) return undefined;
              const refreshed = await api.listAssets(currentFixture.id);
              return (
                refreshed.find((item) => item.objectKey === uploadedMedia.objectKey)?.downloadUrl ??
                undefined
              );
            }}
            disabled={!originalAudioUrl || recordingActive}
            onDurationChange={(seconds) => {
              if (Number.isFinite(seconds) && seconds > 0) setMediaDuration(seconds);
            }}
          />
        )}
      </div>
    </AppShell>
  );
}
