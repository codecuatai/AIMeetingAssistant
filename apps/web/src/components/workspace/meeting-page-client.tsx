/** Nạp cuộc họp và theo dõi tiến trình cập nhật trên trang chi tiết. */
"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { api, loadMeeting } from "../../features/meetings/api";
import type { MeetingFixture } from "../../features/meetings/model";
import { MeetingWorkspace } from "./MeetingWorkspace";
import { AppShell } from "../layout/app-shell";

/** Theo dõi tiến trình cuộc họp và đồng bộ trạng thái workspace. */
export function MeetingPageClient({ meetingId }: { meetingId: string }) {
  const router = useRouter();
  const [meeting, setMeeting] = useState<MeetingFixture | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setMeeting(await loadMeeting(meetingId));
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải cuộc họp");
    }
  }, [meetingId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!meeting || ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(meeting.status)) {
      return;
    }
    let cancelled = false;
    let inFlight = false;

    const pollStatus = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const latest = await api.getMeeting(meetingId);
        if (cancelled) return;

        if (
          ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED", "FAILED"].includes(latest.status) &&
          latest.status !== meeting.status
        ) {
          await refresh();
          return;
        }

        if (
          ["ALIGNING_SPEAKERS", "EXTRACTING_LLM"].includes(latest.status) &&
          latest.status !== meeting.status &&
          (latest.status === "EXTRACTING_LLM" || meeting.transcript.length === 0)
        ) {
          await refresh();
          return;
        }

        const shouldPollAssets =
          meeting.status === "UPLOADING" ||
          !meeting.assets?.some((asset) => asset.kind === "NORMALIZED_AUDIO");
        const [assets, pipelineStages, transcriptPreview] = await Promise.all([
          shouldPollAssets ? api.listAssets(meetingId).catch(() => null) : Promise.resolve(null),
          api.listPipelineStages(meetingId).catch(() => null),
          api.getTranscriptPreview(meetingId).catch(() => null),
        ]);
        if (cancelled) return;
        const freshDiarizationDone =
          pipelineStages?.some(
            (stage) => stage.stage === "SPEAKER_DIARIZATION" && stage.status === "COMPLETED",
          ) &&
          !meeting.pipelineStages?.some(
            (stage) => stage.stage === "SPEAKER_DIARIZATION" && stage.status === "COMPLETED",
          );
        const freshIntelligenceDone =
          pipelineStages?.some(
            (stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED",
          ) &&
          !meeting.pipelineStages?.some(
            (stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED",
          );
        if (freshDiarizationDone || freshIntelligenceDone) {
          await refresh();
          return;
        }
        setMeeting((previous) => {
          if (!previous) return previous;
          const oldAssets = previous.assets ?? [];
          const changedAssets =
            assets !== null &&
            (assets.length !== oldAssets.length ||
              assets.some(
                (asset, index) =>
                  asset.assetId !== oldAssets[index]?.assetId ||
                  asset.objectKey !== oldAssets[index]?.objectKey,
              ));
          const changedStages =
            pipelineStages !== null &&
            JSON.stringify(pipelineStages) !== JSON.stringify(previous.pipelineStages ?? []);
          const changedPreview =
            transcriptPreview !== null &&
            JSON.stringify(transcriptPreview) !== JSON.stringify(previous.transcriptPreview);
          if (
            !changedAssets &&
            !changedStages &&
            !changedPreview &&
            latest.status === previous.status &&
            latest.pipelineRevision === previous.pipelineRevision
          ) {
            return previous;
          }
          const nextAssets = changedAssets
            ? assets.map((asset) => ({
                assetId: asset.assetId,
                kind: asset.kind,
                objectKey: asset.objectKey,
                downloadUrl: asset.downloadUrl,
                contentType: asset.contentType,
                byteSize: asset.byteSize,
              }))
            : oldAssets;
          const previousOriginal = [...oldAssets]
            .reverse()
            .find((asset) => asset.kind === "ORIGINAL_MEDIA");
          const nextOriginal = [...nextAssets]
            .reverse()
            .find((asset) => asset.kind === "ORIGINAL_MEDIA");
          const sameOriginal = previousOriginal?.objectKey === nextOriginal?.objectKey;
          return {
            ...previous,
            status: latest.status as MeetingFixture["status"],
            pipelineRevision: latest.pipelineRevision,
            pipelineStages: changedStages ? pipelineStages : previous.pipelineStages,
            transcriptPreview: transcriptPreview ?? previous.transcriptPreview,
            assets: nextAssets,
            audioUrl: sameOriginal
              ? previous.audioUrl
              : (nextOriginal?.downloadUrl ?? previous.audioUrl),
          };
        });
      } catch {
        // Giữ dữ liệu hiện có khi mạng gián đoạn.
      } finally {
        inFlight = false;
      }
    };

    const pollIntervalMs =
      meeting.status === "FAILED"
        ? 5000
        : ["UPLOADING", "PROCESSING_SPEECH", "ALIGNING_SPEAKERS"].includes(meeting.status)
          ? 500
          : 1000;
    const timer = window.setInterval(
      () => {
        void pollStatus();
      },
      pollIntervalMs,
    );
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [meeting, meetingId, refresh]);

  const deleteMeeting = useCallback(async () => {
    await api.deleteMeeting(meetingId);
    router.push("/meetings");
  }, [meetingId, router]);

  if (error && !meeting) {
    return (
      <AppShell>
        <div
          style={{
            minHeight: "60vh",
            display: "grid",
            placeItems: "center",
            padding: "var(--space-6)",
          }}
        >
          <div
            style={{
              maxWidth: 440,
              width: "100%",
              padding: "var(--space-6)",
              border: "1px solid var(--hairline)",
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--bg-surface)",
              display: "grid",
              gap: "var(--space-3)",
            }}
          >
            <strong style={{ color: "var(--ink-primary)", fontSize: "var(--text-base)" }}>
              Không thể tải cuộc họp
            </strong>
            <span style={{ color: "var(--ink-secondary)", fontSize: "var(--text-sm)" }}>
              {error}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => void refresh()}>
                Thử tải lại
              </button>
              <Link href={"/meetings" as Route} className="btn btn-secondary btn-sm">
                Về danh sách
              </Link>
            </div>
          </div>
        </div>
      </AppShell>
    );
  }

  if (!meeting) {
    return (
      <AppShell>
        <div
          style={{
            minHeight: "60vh",
            display: "grid",
            placeItems: "center",
            padding: "var(--space-6)",
          }}
        >
          <div className="auth-guard-card">
            <Loader2 size={16} className="animate-spin" color="var(--accent-primary)" />
            <span>Đang tải dữ liệu cuộc họp...</span>
          </div>
        </div>
      </AppShell>
    );
  }

  return <MeetingWorkspace fixture={meeting} onRefresh={refresh} onDelete={deleteMeeting} />;
}
