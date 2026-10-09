import { MeetingPageClient } from "../../../components/workspace/meeting-page-client";

export default async function MeetingPage({ params }: { params: Promise<{ meetingId: string }> }) {
  const { meetingId } = await params;
  return <MeetingPageClient meetingId={meetingId} />;
}
