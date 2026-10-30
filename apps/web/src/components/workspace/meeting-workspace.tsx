/** Điều phối các tab, dữ liệu và thao tác của workspace cuộc họp. */
"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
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
import type { ApiTranscriptPreview } from "../../lib/api-client";
import { newestRecordingPreview } from "../../lib/live-transcript";
import {
  AudioLines,
  FileText,
  Sparkles,
  CheckSquare,
  Scale,
  MessageCircle,
  Mic,
  FileAudio,
  FileVideo,
  CheckCircle2,
  Loader2,
  AlertCircle,
  Clock3,
  ArrowRight,
} from "lucide-react";

const tabItems: Array<{ key: MeetingTab; label: string; description: string; icon: ReactNode }> = [
  { key: "recording", label: "Ghi âm", description: "Lưu tệp ghi âm hoặc video gốc để nghe lại và xử lý.", icon: <Mic size={16} /> },
  { key: "audio", label: "Xử lý âm thanh", description: "Tách tiếng từ video, giảm vọng, khử nhiễu và chuẩn hóa âm thanh.", icon: <AudioLines size={16} /> },
  { key: "transcript", label: "ASR / Bản ghi", description: "ASR chuyển giọng nói thành chữ, sau đó xác định người nói.", icon: <FileText size={16} /> },
  { key: "summary", label: "AI tóm tắt", description: "AI đọc bản ghi và tạo phần tóm tắt cuộc họp.", icon: <Sparkles size={16} /> },
  { key: "actions", label: "Việc cần làm", description: "Lấy các công việc và người phụ trách từ cùng lượt phân tích AI với tóm tắt.", icon: <CheckSquare size={16} /> },
  { key: "decisions", label: "Quyết định", description: "Lấy các quyết định từ cùng lượt phân tích AI với tóm tắt.", icon: <Scale size={16} /> },
  { key: "chat", label: "Hỏi đáp", description: "Lập chỉ mục bản ghi để tìm đoạn liên quan khi đặt câu hỏi.", icon: <MessageCircle size={16} /> },
];

const validTabs = new Set<MeetingTab>(tabItems.map((item) => item.key));

/** Định nghĩa dữ liệu tab progress truyền giữa các thành phần. */
type TabProgress = "complete" | "processing" | "failed" | "pending";

/** Suy ra tiến trình từng tab từ trạng thái các giai đoạn pipeline. */
function getTabProgress(fixture: MeetingFixture): Record<MeetingTab, TabProgress> {
  const status = fixture.status;
  const liveRecording = status === "RECORDING";
  const liveAsrRunning = liveRecording && fixture.transcriptPreview?.processingStatus === "RUNNING";
  /** Tìm trạng thái của một giai đoạn pipeline. */
  const stage = (name: string) => fixture.pipelineStages?.find((item) => item.stage === name)?.status;
  const hasOriginal = fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA") ?? false;
  const audioRun = stage("AUDIO_PREPROCESSING_ARTIFACTS") ?? stage("AUDIO_PREPROCESSING");
  const speechRun = stage("SPEECH_TO_TEXT");
  const speakerRun = stage("SPEAKER_DIARIZATION");
  const speakerRetryRun = stage("SPEAKER_DIARIZATION_RETRY");
  const intelligenceRun = stage("INTELLIGENCE");
  const ragRun = stage("RAG_INDEXING");
  const transcriptFinished = ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(status);
  const llmFinished = ["VERIFIED_READY", "EXPORTED"].includes(status);
  const hasNormalized = fixture.assets?.some((asset) => asset.kind === "NORMALIZED_AUDIO") ?? false;
  const recording: TabProgress = status === "RECORDING" ? "processing" :
    hasOriginal ? "complete" : status === "FAILED" ? "failed" :
    status === "UPLOADING" ? "processing" : "pending";
  const audio: TabProgress = stage("MEDIA_INGESTION") === "FAILED" || audioRun === "FAILED" ? "failed" :
    liveRecording ? "processing" :
    audioRun === "RUNNING" ? "processing" :
    audioRun === "COMPLETED" || hasNormalized ? "complete" :
    hasOriginal && status === "UPLOADING" ? "processing" : "pending";
  const transcript: TabProgress = speakerRetryRun === "RUNNING" || status === "ALIGNING_SPEAKERS" || liveAsrRunning ? "processing" :
    speechRun === "FAILED" || speakerRun === "FAILED" || speakerRetryRun === "FAILED" ? "failed" :
    speakerRun === "COMPLETED" || (transcriptFinished && !speechRun) ? "complete" :
    speechRun === "RUNNING" || speakerRun === "RUNNING" ||
    ["PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(status) ? "processing" : "pending";
  const summary: TabProgress = intelligenceRun === "COMPLETED" || (llmFinished && !intelligenceRun) ? "complete" :
    status === "EXTRACTING_LLM" || intelligenceRun === "RUNNING" ? "processing" :
    intelligenceRun === "FAILED" ? "failed" :
    "pending";
  const extracted: TabProgress = summary === "complete" ? "complete" : "pending";
  const chat: TabProgress = ragRun === "FAILED" ? "failed" :
    ragRun === "COMPLETED" || (llmFinished && !ragRun) ? "complete" :
    ragRun === "RUNNING" ? "processing" : "pending";
  return { recording, audio, transcript, summary, actions: extracted, decisions: extracted, chat };
}

const progressLabels: Record<TabProgress, string> = {
  complete: "Đã xong", processing: "Đang xử lý", failed: "Gặp lỗi", pending: "Chờ xử lý",
};

/** Tìm thông tin chi tiết của giai đoạn pipeline. */
function stageDetail(tab: MeetingTab, fixture: MeetingFixture): string | null {
  /** Xác định giai đoạn pipeline đã gặp lỗi hay chưa. */
  const failed = (stage: string) => fixture.pipelineStages?.some((item) => item.stage === stage && item.status === "FAILED");
  if (tab === "recording" && fixture.status === "FAILED" && !fixture.assets?.some((asset) => asset.kind === "ORIGINAL_MEDIA")) return "Chưa lưu được tệp nguồn để bắt đầu xử lý.";
  if (tab === "audio" && failed("MEDIA_INGESTION")) return "Đã lưu tệp gốc nhưng không đọc được định dạng âm thanh để xử lý.";
  if (tab === "audio" && (failed("AUDIO_PREPROCESSING") || failed("AUDIO_PREPROCESSING_ARTIFACTS"))) return "Không thể hoàn tất bước làm sạch âm thanh. Mở tab để xem bước audio còn thiếu.";
  if (tab === "transcript" && failed("SPEECH_TO_TEXT")) return "ASR không chuyển được âm thanh thành văn bản.";
  if (tab === "transcript" && failed("SPEAKER_DIARIZATION")) return "Đã nhận dạng lời nói nhưng không hoàn tất bước xác định người nói.";
  if (tab === "summary" && fixture.status !== "EXTRACTING_LLM" && failed("INTELLIGENCE")) return "AI chưa tạo được tóm tắt; việc cần làm và quyết định đang chờ cùng lượt phân tích này.";
  if ((tab === "actions" || tab === "decisions") && failed("INTELLIGENCE")) return "Đang chờ lượt phân tích AI tạo tóm tắt, việc cần làm và quyết định.";
  if (tab === "chat" && failed("RAG_INDEXING")) return "Không lập được chỉ mục bản ghi cho tính năng hỏi đáp.";
  return null;
}

/** Đọc tab đang mở từ URL hash. */
function tabFromHash(defaultTab: MeetingTab): MeetingTab {
  if (typeof window === "undefined") return defaultTab;
  const value = window.location.hash.replace(/^#/, "") as MeetingTab;
  return validTabs.has(value) ? value : defaultTab;
}

/** Định dạng kích thước media theo đơn vị dễ đọc. */
function formatMediaSize(bytes?: number): string | null {
  if (bytes === undefined || !Number.isFinite(bytes)) return null;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Định dạng thời lượng media để hiển thị. */
function formatMediaDuration(seconds: number): string | null {
  if (!Number.isFinite(seconds) || seconds <= 0) return null;
  const minutes = Math.floor(seconds / 60);
  const remaining = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remaining}`;
}

/** Giữ URL tài sản cũ khi lần tải mới chưa có URL thay thế. */
function keepStableAssetUrls(previous: MeetingFixture, next: MeetingFixture): MeetingFixture {
  if (previous.id !== next.id) return next;
  /** Trả nguyên giá trị khi không cần chuyển đổi dữ liệu. */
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

/** Kết nối các tab cuộc họp với dữ liệu và API hành động. */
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
  const [mediaDuration, setMediaDuration] = useState(0);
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
      setActiveSource("s2");
      setLocalAudioUrl(undefined);
      setMediaDuration(fixture.transcript.at(-1)?.endTime ?? 0);
      setActiveTab(tabFromHash("recording"));
    }
    meetingIdRef.current = fixture.id;
  }, [fixture]);

  const output = currentFixture.output.executiveSummary8Groups;
  const recordingPreview = newestRecordingPreview(currentFixture.transcriptPreview, streamPreview, currentFixture.pipelineRevision);
  const previewVisibleDuringFinalize = ["RECORDING", "UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(currentFixture.status)
    && currentFixture.transcript.length === 0;
  const livePreviewSegments = previewVisibleDuringFinalize && recordingPreview?.source === "recording"
    ? (recordingPreview.segments ?? []).map((segment) => ({
        ...segment,
        isRetracted: false,
        isLive: true,
        isFinal: segment.isFinal ?? false,
      }))
    : [];
  const transcript = [...currentFixture.transcript, ...livePreviewSegments]
    .sort((left, right) => left.startTime - right.startTime);
  const duration = mediaDuration || transcript.at(-1)?.endTime || 0;
  const originalAudioUrl = localAudioUrl ?? currentFixture.audioUrl;
  const speakerCount = new Set(transcript.map((row) => row.speakerLabel.split(" · ")[0]).filter((label) => label !== "SPEAKER_UNKNOWN")).size;
  const uploadedMedia = [...(currentFixture.assets ?? [])].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
  const isUploadedMeeting = currentFixture.operationalMode !== "REALTIME_STREAMING";
  const mediaTypeLabel = currentFixture.mediaKind === "VIDEO" ? "Video" : "Âm thanh";
  const mediaDetails = [mediaTypeLabel, formatMediaSize(uploadedMedia?.byteSize), formatMediaDuration(duration)].filter(Boolean);
  const displayFixture = { ...currentFixture, transcript, transcriptPreview: recordingPreview };
  const tabProgress = getTabProgress(displayFixture);
  const activeTabItem = tabItems.find((tab) => tab.key === activeTab)!;
  const activeTabDetail = stageDetail(activeTab, displayFixture);

  useEffect(() => {
    /** Đồng bộ tab đang mở với URL hash. */
    const handleHashChange = () => setActiveTab(tabFromHash("recording"));
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  const seekTo = useCallback((sourceId: string) => {
    const source = transcript.find((row) => row.sourceId === sourceId);
    if (!source) return;
    setActiveSource(sourceId);
    const audio = document.getElementById("original-meeting-audio") as HTMLAudioElement | null;
    if (audio && originalAudioUrl) {
      audio.currentTime = source.startTime;
      void audio.play().catch(() => undefined);
    }
  }, [originalAudioUrl, transcript]);

  /** Chuyển tab và cập nhật URL hash. */
  function changeTab(tab: MeetingTab) {
    setActiveTab(tab);
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${tab}`);
  }

  /** Gửi yêu cầu xác nhận biên bản và tải lại dữ liệu. */
  async function approveMeeting() {
    await api.review(currentFixture.id, "CONFIRM");
    await onRefresh?.();
  }

  /** Yêu cầu chạy lại pipeline tạo biên bản. */
  async function retrySummary() {
    if (isRetryingSummary) return;
    setIsRetryingSummary(true);
    setSummaryRetryError(null);
    try {
      await api.retrySummary(currentFixture.id);
      setCurrentFixture((previous) => ({ ...previous, status: "EXTRACTING_LLM" }));
      await onRefresh?.();
    } catch (reason) {
      setSummaryRetryError(reason instanceof Error ? reason.message : "Không thể gửi yêu cầu tóm tắt lại. Vui lòng thử lại.");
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
      setSpeakerRetryError(reason instanceof Error ? reason.message : "Không thể gửi yêu cầu nhận diện lại người nói.");
    } finally {
      setIsRetryingSpeakers(false);
    }
  }

  async function mergeSpeakers(source: string, target: string) {
    await api.mergeSpeakers(currentFixture.id, source, target);
    setCurrentFixture((previous) => ({
      ...previous,
      transcript: previous.transcript.map((row) => row.speakerLabel === source ? { ...row, speakerLabel: target } : row),
    }));
    await onRefresh?.();
  }

  /** Tạo và tải xuống bản xuất cuộc họp. */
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

  /** Gửi cập nhật việc cần làm và làm mới cuộc họp. */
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

  /** Tạo việc cần làm mới và làm mới cuộc họp. */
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
          fixture={displayFixture}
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
              className={`meeting-tab ${activeTab === tab.key ? "active" : ""} ${tabProgress[tab.key] === "failed" ? "is-failed" : ""}`}
              key={tab.key}
              onClick={() => changeTab(tab.key)}
              role="tab"
              aria-selected={activeTab === tab.key}
              aria-label={`${tab.key === "recording" && isUploadedMeeting ? "Tệp tải lên" : tab.label}: ${progressLabels[tabProgress[tab.key]]}`}
              title={`${tab.description} ${progressLabels[tabProgress[tab.key]]}.`}
              type="button"
            >
              <span>{tab.key === "recording" && isUploadedMeeting ? (currentFixture.mediaKind === "VIDEO" ? <FileVideo size={16} /> : <FileAudio size={16} />) : tab.icon}</span>
              {tab.key === "recording" && isUploadedMeeting ? "Tệp tải lên" : tab.label}
              {tab.key === "actions" && <em>{output.actionItems.length}</em>}
              {tabProgress[tab.key] !== "pending" && (
                <span className={`meeting-tab-progress is-${tabProgress[tab.key]}`} aria-hidden="true">
                  {tabProgress[tab.key] === "complete" ? <CheckCircle2 size={15} /> :
                    tabProgress[tab.key] === "processing" ? <Loader2 size={15} className="animate-spin" /> :
                    <AlertCircle size={15} />}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className={`meeting-stage-detail ${tabProgress[activeTab] === "failed" ? "is-failed" : ""}`} role="status">
          <strong>{activeTab === "recording" && isUploadedMeeting ? "Tệp tải lên" : activeTabItem.label} · {progressLabels[tabProgress[activeTab]]}</strong>
          <span>{activeTabDetail ?? activeTabItem.description}</span>
        </div>

        <main className="meeting-content panel-surface">
          {recordingActive && activeTab !== "recording" && <div className="processing-banner" role="status"><Loader2 size={16} className="animate-spin" /><strong>Đang ghi âm · bản ghi đang cập nhật</strong><button type="button" className="button button-ghost" onClick={() => changeTab("recording")}>Về điều khiển ghi âm</button></div>}
          {currentFixture.operationalMode === "REALTIME_STREAMING" && <div hidden={activeTab !== "recording"}>
              <LiveRecordingPanel
                key={currentFixture.id}
                meetingId={currentFixture.id}
                meetingStatus={currentFixture.status}
                pipelineRevision={currentFixture.pipelineRevision}
                onTranscriptPreview={setStreamPreview}
                onRefresh={onRefresh}
                onRecordingChange={setRecordingActive}
                onAudioReady={(file, recordedDuration) => {
                  setLocalAudioUrl(URL.createObjectURL(file));
                  if (recordedDuration > 0) setMediaDuration(recordedDuration);
                }}
              />
            </div>}
          {activeTab === "recording" && currentFixture.operationalMode !== "REALTIME_STREAMING" && (
              <section className="tab-view recording-upload-view" aria-label="Tệp cuộc họp đã tải lên">
                <div className="uploaded-media-card">
                  <div className="uploaded-media-icon" aria-hidden="true">
                    {currentFixture.mediaKind === "VIDEO" ? <FileVideo size={30} /> : <FileAudio size={30} />}
                  </div>
                  <div className="uploaded-media-content">
                    <div className="uploaded-media-topline">
                      <span className="eyebrow">Nguồn cuộc họp</span>
                      <span className={`uploaded-media-status ${uploadedMedia ? "is-ready" : ""}`}>
                        {uploadedMedia ? <CheckCircle2 size={14} /> : <Clock3 size={14} />}
                        {uploadedMedia ? "Đã tải lên" : "Đang chờ tệp"}
                      </span>
                    </div>
                    <h2>{uploadedMedia ? "Tệp cuộc họp đã sẵn sàng" : "Chưa có tệp cuộc họp"}</h2>
                    <p>{uploadedMedia
                      ? "Nghe lại tệp gốc hoặc theo dõi quá trình tạo bản ghi."
                      : "Tệp cuộc họp chưa xuất hiện trong kho lưu trữ. Hãy tải lại trang sau khi quá trình tải lên hoàn tất."}</p>
                    {uploadedMedia && <div className="uploaded-media-details" aria-label="Thông tin tệp">
                      {mediaDetails.map((detail) => <span key={detail}>{detail}</span>)}
                    </div>}
                    <div className="uploaded-media-actions">
                      <button className="button button-ghost" type="button" onClick={() => changeTab(transcript.length > 0 ? "transcript" : "audio")}>
                        {transcript.length > 0 ? "Xem bản ghi" : "Xem tiến trình xử lý"} <ArrowRight size={15} />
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
            <TranscriptView transcript={transcript} activeSource={activeSource} onSeekTo={seekTo} progress={tabProgress.transcript} pipelineStages={currentFixture.pipelineStages} diarizationCapabilities={currentFixture.aiCapabilities?.diarization} onRetryDiarization={retryDiarization} retryingSpeakers={isRetryingSpeakers || currentFixture.status === "ALIGNING_SPEAKERS"} speakerRetryError={speakerRetryError} onMergeSpeakers={ ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(currentFixture.status) ? mergeSpeakers : undefined} autoMergeSpeakers={currentFixture.aiCapabilities?.speakerAutoMerge} liveRecording={currentFixture.status === "RECORDING"} asrProcessing={currentFixture.status === "RECORDING" && recordingPreview?.processingStatus === "RUNNING"} />
          )}

          {activeTab === "summary" && (
            <SummaryView
              output={output}
              meetingTitle={currentFixture.title}
              anchorDatetime={currentFixture.anchorDatetime}
              durationSeconds={duration}
              speakerCount={speakerCount}
              transcriptCount={transcript.length}
              onSeekTo={seekTo}
              failed={tabProgress.summary === "failed"}
              processing={tabProgress.summary === "processing"}
              readyToGenerate={currentFixture.status === "TRANSCRIPT_READY" && tabProgress.summary !== "complete"}
              onRetry={() => { void retrySummary(); }}
              retrying={isRetryingSummary}
              retryError={summaryRetryError}
            />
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

          <AudioPlayerBar
            playerId="original-meeting-audio"
            label="Audio gốc"
            audioUrl={originalAudioUrl}
            onRetryAudio={async () => {
              if (!uploadedMedia?.objectKey) return undefined;
              const refreshed = await api.listAssets(currentFixture.id);
              return refreshed.find((item) => item.objectKey === uploadedMedia.objectKey)?.downloadUrl ?? undefined;
            }}
            disabled={!originalAudioUrl || recordingActive}
            onDurationChange={(seconds) => {
              if (Number.isFinite(seconds) && seconds > 0) setMediaDuration(seconds);
            }}
          />
      </div>
    </AppShell>
  );
}
