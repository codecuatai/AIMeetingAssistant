/** Nạp cuộc họp và theo dõi pipeline trên trang chi tiết. */
"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, loadMeeting } from "../../features/meetings/api";
import type { MeetingFixture } from "../../features/meetings/model";
import { MeetingWorkspace } from "./meeting-workspace";
import { AppShell } from "../layout/app-shell";

/** Theo dõi trạng thái pipeline và cập nhật chi tiết cuộc họp. */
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

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!meeting || ["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"].includes(meeting.status)) return;
    let cancelled = false;
    let inFlight = false;

    // Each audio stage persists its asset before the next one starts. Poll
    // assets during processing, but only update the fixture when a stage has
    // appeared so existing audio players keep their current source.
    /** Tải lại trạng thái cuộc họp khi pipeline còn hoạt động. */
    const pollStatus = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const latest = await api.getMeeting(meetingId);
        if (cancelled) return;

        if (["TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED", "FAILED"].includes(latest.status) && latest.status !== meeting.status) {
          await refresh();
          return;
        }

        if (["ALIGNING_SPEAKERS", "EXTRACTING_LLM"].includes(latest.status) && latest.status !== meeting.status && meeting.transcript.length === 0) {
          // Speech has been saved; fetch it once without waiting for the LLM.
          await refresh();
          return;
        }

        const shouldPollAssets = meeting.status === "UPLOADING" || !meeting.assets?.some((asset) => asset.kind === "NORMALIZED_AUDIO");
        const [assets, pipelineStages, transcriptPreview] = await Promise.all([
          shouldPollAssets ? api.listAssets(meetingId).catch(() => null) : Promise.resolve(null),
          api.listPipelineStages(meetingId).catch(() => null),
          api.getTranscriptPreview(meetingId).catch(() => null),
        ]);
        if (cancelled) return;
        if (pipelineStages?.some((stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED") &&
          !meeting.pipelineStages?.some((stage) => stage.stage === "INTELLIGENCE" && stage.status === "COMPLETED")) {
          await refresh();
          return;
        }
        setMeeting((previous) => {
          if (!previous) return previous;
          const oldAssets = previous.assets ?? [];
          const changedAssets = assets !== null && (
            assets.length !== oldAssets.length ||
            assets.some((asset, index) => asset.assetId !== oldAssets[index]?.assetId || asset.objectKey !== oldAssets[index]?.objectKey)
          );
          const changedStages = pipelineStages !== null && JSON.stringify(pipelineStages) !== JSON.stringify(previous.pipelineStages ?? []);
          const changedPreview = transcriptPreview !== null && JSON.stringify(transcriptPreview) !== JSON.stringify(previous.transcriptPreview);
          if (!changedAssets && !changedStages && !changedPreview && latest.status === previous.status && latest.pipelineRevision === previous.pipelineRevision) {
            return previous;
          }
          const nextAssets = changedAssets ? assets.map((asset) => ({
            assetId: asset.assetId,
            kind: asset.kind,
            objectKey: asset.objectKey,
            downloadUrl: asset.downloadUrl,
            contentType: asset.contentType,
            byteSize: asset.byteSize,
          })) : oldAssets;
          const previousOriginal = [...oldAssets].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
          const nextOriginal = [...nextAssets].reverse().find((asset) => asset.kind === "ORIGINAL_MEDIA");
          const sameOriginal = previousOriginal?.objectKey === nextOriginal?.objectKey;
          return {
            ...previous,
            status: latest.status as MeetingFixture["status"],
            pipelineRevision: latest.pipelineRevision,
            pipelineStages: changedStages ? pipelineStages : previous.pipelineStages,
            transcriptPreview: transcriptPreview ?? previous.transcriptPreview,
            assets: nextAssets,
            audioUrl: sameOriginal ? previous.audioUrl : nextOriginal?.downloadUrl ?? previous.audioUrl,
          };
        });
      } catch {
        // Keep the last fixture visible while a poll retries.
      } finally {
        inFlight = false;
      }
    };

    const timer = window.setInterval(() => { void pollStatus(); }, meeting.status === "FAILED" ? 5000 : 1000);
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
    return <AppShell><div className="empty-state"><strong>Không thể tải cuộc họp</strong><span>{error}</span></div></AppShell>;
  }
  if (!meeting) {
    return <AppShell><div className="empty-state"><strong>Đang tải cuộc họp...</strong></div></AppShell>;
  }
  return <MeetingWorkspace fixture={meeting} onRefresh={refresh} onDelete={deleteMeeting} />;
}
