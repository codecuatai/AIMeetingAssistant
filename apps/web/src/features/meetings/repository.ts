/** Định nghĩa nguồn dữ liệu cuộc họp và bản giả lập phục vụ demo. */
import { meetingFixtures, sprint14Fixture } from "../../mocks/fixtures/sprint14";
import type { MeetingFixture } from "./model";

/** Định nghĩa dữ liệu meeting repository truyền giữa các thành phần. */
export interface MeetingRepository {
  list(): Promise<MeetingFixture[]>;
  get(meetingId: string): Promise<MeetingFixture | null>;
}

/** Cấp dữ liệu cuộc họp giả lập mà không gọi backend. */
export class MockMeetingRepository implements MeetingRepository {
  /** Trả danh sách cuộc họp từ repository. */
  async list(): Promise<MeetingFixture[]> {
    return meetingFixtures;
  }

  /** Tìm một cuộc họp theo ID trong repository. */
  async get(meetingId: string): Promise<MeetingFixture | null> {
    return meetingId === sprint14Fixture.id ? sprint14Fixture : null;
  }
}

export const meetingRepository = new MockMeetingRepository();
