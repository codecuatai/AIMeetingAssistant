/** Nạp danh sách cuộc họp, xử lý xóa và thông báo lỗi trên trang tổng quan. */
"use client";

import { useEffect, useState } from "react";
import { api, loadMeeting, toMeetingFixture } from "../../features/meetings/api";
import type { MeetingFixture } from "../../features/meetings/model";
import { AppShell } from "../layout/app-shell";
import { Toast } from "../ui/Toast";
import { MeetingDashboard } from "./meeting-dashboard";

/** Nạp danh sách và xử lý thao tác xóa cuộc họp ở client. */
export function MeetingsPageClient() {
  const [meetings, setMeetings] = useState<MeetingFixture[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; tone: "success" | "error" } | null>(null);
  const [loading, setLoading] = useState(true);

  async function deleteMeeting(meeting: MeetingFixture) {
    try {
      await api.deleteMeeting(meeting.id);
      setMeetings((current) => current.filter((item) => item.id !== meeting.id));
      setToast({ message: `Đã xóa cuộc họp “${meeting.title}”.`, tone: "success" });
    } catch (reason) {
      setToast({
        message: reason instanceof Error ? reason.message : "Không thể xóa cuộc họp.",
        tone: "error",
      });
      throw reason;
    }
  }

  useEffect(() => {
    let active = true;
    api
      .listMeetings()
      .then(async (response) => {
        const loaded = await Promise.all(
          response.items.map(async (meeting) => {
            try {
              return await loadMeeting(meeting.meetingId);
            } catch {
              return toMeetingFixture(meeting);
            }
          }),
        );
        if (active) setMeetings(loaded);
      })
      .catch((reason: Error) => {
        if (active) setError(reason.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (error) {
    return (
      <AppShell>
        <div
          style={{
            maxWidth: 640,
            margin: "64px auto",
            padding: "24px",
            border: "1px solid var(--accent-signal-border)",
            borderRadius: "var(--radius-md)",
            background: "var(--accent-signal-soft)",
            color: "var(--status-err)",
          }}
          role="alert"
        >
          <strong style={{ display: "block", marginBottom: 6 }}>
            Không thể tải danh sách cuộc họp
          </strong>
          <span style={{ fontSize: "var(--text-sm)" }}>{error}</span>
        </div>
      </AppShell>
    );
  }

  return (
    <>
      <MeetingDashboard meetings={meetings} loading={loading} onDelete={deleteMeeting} />
      <Toast
        message={toast?.message ?? null}
        tone={toast?.tone ?? "success"}
        onDismiss={() => setToast(null)}
      />
    </>
  );
}
