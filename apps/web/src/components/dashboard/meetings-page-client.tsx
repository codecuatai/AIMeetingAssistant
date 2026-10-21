/** Nạp, hiển thị và xóa cuộc họp trong danh sách. */
"use client";

import { useEffect, useState } from "react";
import { api, loadMeeting, toMeetingFixture } from "../../features/meetings/api";
import type { MeetingFixture } from "../../features/meetings/model";
import { MeetingDashboard } from "./meeting-dashboard";

/** Nạp danh sách và xử lý thao tác xóa cuộc họp ở client. */
export function MeetingsPageClient() {
  const [meetings, setMeetings] = useState<MeetingFixture[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  /** Yêu cầu xóa cuộc họp và cập nhật danh sách sau khi thành công. */
  async function deleteMeeting(meeting: MeetingFixture) {
    if (!window.confirm(`Bạn có chắc muốn xóa cuộc họp “${meeting.title}”? Dữ liệu audio, bản ghi và tóm tắt cũng sẽ bị xóa.`)) {
      return;
    }
    try {
      await api.deleteMeeting(meeting.id);
      setMeetings((current) => current.filter((item) => item.id !== meeting.id));
    } catch (reason) {
      window.alert(reason instanceof Error ? reason.message : "Không thể xóa cuộc họp");
    }
  }

  useEffect(() => {
    let active = true;
    api.listMeetings()
      .then(async (response) => {
        const loaded = await Promise.all(response.items.map(async (meeting) => {
          try {
            return await loadMeeting(meeting.meetingId);
          } catch {
            return toMeetingFixture(meeting);
          }
        }));
        if (active) setMeetings(loaded);
      })
      .catch((reason: Error) => {
        if (active) setError(reason.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  if (error) {
    return <div className="empty-state"><strong>Không thể tải danh sách cuộc họp</strong><span>{error}</span></div>;
  }
  return <MeetingDashboard meetings={meetings} loading={loading} onDelete={deleteMeeting} />;
}
