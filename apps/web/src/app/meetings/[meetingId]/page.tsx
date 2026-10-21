/** Nạp trang chi tiết của cuộc họp theo ID trên URL. */
import { MeetingPageClient } from "../../../components/workspace/meeting-page-client";

/** Truyền ID trên URL cho trang chi tiết cuộc họp. */
export default async function MeetingPage({ params }: { params: Promise<{ meetingId: string }> }) {
  const { meetingId } = await params;
  return <MeetingPageClient meetingId={meetingId} />;
}
