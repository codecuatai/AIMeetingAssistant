import { MeetingDashboard } from "../../components/dashboard/meeting-dashboard";
import { meetingFixtures } from "../../mocks/fixtures/sprint14";

export default function MeetingsPage() {
  return <MeetingDashboard meetings={meetingFixtures} />;
}
