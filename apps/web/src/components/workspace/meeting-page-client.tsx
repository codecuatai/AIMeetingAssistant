"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, loadMeeting } from "../../features/meetings/api";
import type { MeetingFixture } from "../../features/meetings/model";
import { MeetingWorkspace } from "./meeting-workspace";
import { AppShell } from "../layout/app-shell";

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
    if (!meeting || ["VERIFIED_READY", "EXPORTED", "FAILED"].includes(meeting.status)) return;
    const timer = window.setInterval(() => { void refresh(); }, 2000);
    return () => window.clearInterval(timer);
  }, [meeting, refresh]);

  const deleteMeeting = useCallback(async () => {
    await api.deleteMeeting(meetingId);
    router.push("/meetings");
  }, [meetingId, router]);

  if (error) {
    return <AppShell><div className="empty-state"><strong>Không thể tải cuộc họp</strong><span>{error}</span></div></AppShell>;
  }
  if (!meeting) {
    return <AppShell><div className="empty-state"><strong>Đang tải cuộc họp...</strong></div></AppShell>;
  }
  return <MeetingWorkspace fixture={meeting} onRefresh={refresh} onDelete={deleteMeeting} />;
}
