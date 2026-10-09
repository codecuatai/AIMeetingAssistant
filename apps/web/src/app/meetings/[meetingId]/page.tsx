import { notFound } from "next/navigation";
import { MeetingWorkspace } from "../../../components/workspace/meeting-workspace";
import { meetingRepository } from "../../../features/meetings/repository";

export default async function MeetingPage({ params }: { params: Promise<{ meetingId: string }> }) {
  const { meetingId } = await params;
  const meeting = await meetingRepository.get(meetingId);
  if (!meeting) notFound();
  return <MeetingWorkspace fixture={meeting} />;
}
