import { meetingFixtures, sprint14Fixture } from "../../mocks/fixtures/sprint14";
import type { MeetingFixture } from "./model";

export interface MeetingRepository {
  list(): Promise<MeetingFixture[]>;
  get(meetingId: string): Promise<MeetingFixture | null>;
}

export class MockMeetingRepository implements MeetingRepository {
  async list(): Promise<MeetingFixture[]> {
    return meetingFixtures;
  }

  async get(meetingId: string): Promise<MeetingFixture | null> {
    return meetingId === sprint14Fixture.id ? sprint14Fixture : null;
  }
}

export const meetingRepository = new MockMeetingRepository();
