/** Cung cấp dữ liệu cuộc họp Sprint 14 cố định cho demo và test. */
import type { MeetingFixture } from "../../features/meetings/model";

export const sprint14Fixture: MeetingFixture = {
  id: "mtg_sprint14_auth_hotfix",
  title: "Sprint 14 Review & Auth Hotfix",
  anchorDatetime: "2026-10-06T14:00:00+07:00",
  operationalMode: "HYBRID_AUDIT",
  status: "VERIFIED_READY",
  pipelineRevision: 1,
  transcript: [
    { sourceId: "s1", startTime: 0, endTime: 16, speakerLabel: "Duy · Tech Lead", text: "Mình bắt đầu buổi họp khẩn Sprint 14. Auth trên Staging đang bị timeout khi tải cao.", isRetracted: false },
    { sourceId: "s2", startTime: 16, endTime: 43, speakerLabel: "Duy · Tech Lead", text: "Hải nhận task refactor API refresh token và bổ sung Rate Limiting ở API Gateway trước 17h thứ Năm.", isRetracted: false },
    { sourceId: "s3", startTime: 43, endTime: 59, speakerLabel: "Hải · Backend Dev", text: "Em sẽ chỉnh Redis connection pool và cấu hình Rate Limit, cam kết hoàn thành trước 17h thứ Năm.", isRetracted: false },
    { sourceId: "s4", startTime: 59, endTime: 79, speakerLabel: "Linh · QA Lead", text: "Team mình chốt chuyển RabbitMQ sang Kafka cho module Notification trong Sprint này chứ?", isRetracted: false },
    { sourceId: "s5", startTime: 79, endTime: 103, speakerLabel: "Minh · Platform", text: "Chưa chốt Kafka. Cần benchmark chi phí hạ tầng và độ trễ trước khi quyết định.", isRetracted: false },
    { sourceId: "s6", startTime: 103, endTime: 124, speakerLabel: "Duy · Tech Lead", text: "PostgreSQL schema hiện tại giữ nguyên cho Release v1.4. Đây là quyết định FINAL.", isRetracted: false },
    { sourceId: "s7", startTime: 124, endTime: 149, speakerLabel: "Linh · QA Lead", text: "Cần chạy k6 stress test 5.000 CCU trên Staging trước cuối tháng, nhưng hiện chưa có người nhận.", isRetracted: false },
    { sourceId: "s8", startTime: 149, endTime: 174, speakerLabel: "Linh · QA Lead", text: "Linh sẽ phụ trách OAuth2 regression test và cập nhật kết quả vào checklist Release.", isRetracted: false },
  ],
  output: {
    schemaVersion: "1.0.0",
    meetingId: "mtg_sprint14_auth_hotfix",
    anchorDatetime: "2026-10-06T14:00:00+07:00",
    operationalMode: "HYBRID_AUDIT",
    executiveSummary8Groups: {
      overview: "Cuộc họp xử lý timeout của Auth trên Staging và chuẩn bị Release v1.4.",
      technicalTopics: ["Auth timeout", "Redis connection pool", "Rate Limiting", "Kafka migration", "Release v1.4"],
      finalDecisions: [
        { decisionId: "DEC-01", status: "FINAL", statement: "Giữ nguyên PostgreSQL schema cho Release v1.4.", rationale: "Không thay đổi schema trong release đang chốt.", sourceIds: ["s6"], exactQuote: "PostgreSQL schema hiện tại giữ nguyên cho Release v1.4.", startTime: 103, endTime: 124, verificationScore: 0.98 },
      ],
      tentativeDecisions: [],
      unresolvedIssues: [
        { decisionId: "DEC-02", status: "UNRESOLVED", statement: "Chưa quyết định chuyển RabbitMQ sang Kafka.", rationale: "Cần benchmark chi phí và độ trễ hạ tầng.", sourceIds: ["s4", "s5"], exactQuote: "Chưa chốt Kafka. Cần benchmark chi phí hạ tầng và độ trễ trước khi quyết định.", startTime: 59, endTime: 103, verificationScore: 0.94 },
      ],
      actionItems: [
        { taskId: "ACT-01", taskDescription: "Refactor refresh token API và bổ sung Rate Limiting.", assignee: "Hải", isUnassigned: false, priority: "HIGH", category: "Backend", deadlineIso: "2026-10-08T17:00:00+07:00", status: "PROPOSED_BY_AI", sourceIds: ["s2", "s3"], exactQuote: "Hải nhận task refactor API refresh token và bổ sung Rate Limiting.", startTime: 16, endTime: 59, verificationScore: 0.96 },
        { taskId: "ACT-02", taskDescription: "Chạy k6 stress test 5.000 CCU trên Staging.", assignee: null, isUnassigned: true, alertBadge: "[⚠️ CHƯA GIAO]", priority: "MEDIUM", category: "QA", deadlineIso: "2026-10-31T17:00:00+07:00", status: "UNASSIGNED_ALERT", sourceIds: ["s7"], exactQuote: "Cần chạy k6 stress test 5.000 CCU trên Staging trước cuối tháng, nhưng hiện chưa có người nhận.", startTime: 124, endTime: 149, verificationScore: 0.91 },
        { taskId: "ACT-03", taskDescription: "Thực hiện OAuth2 regression test và cập nhật checklist Release.", assignee: "Linh", isUnassigned: false, priority: "HIGH", category: "QA", deadlineIso: "2026-10-09T17:00:00+07:00", status: "PROPOSED_BY_AI", sourceIds: ["s8"], exactQuote: "Linh sẽ phụ trách OAuth2 regression test.", startTime: 149, endTime: 174, verificationScore: 0.97 },
      ],
      unassignedAlerts: [],
      lateJoinerBriefing: "Auth trên Staging đang timeout khi tải cao. Hải xử lý refresh token và Rate Limiting; PostgreSQL schema đã chốt giữ nguyên. Việc chuyển RabbitMQ sang Kafka chưa được quyết định và cần benchmark. Task k6 5.000 CCU hiện chưa có người nhận.",
    },
  },
};

sprint14Fixture.output.executiveSummary8Groups.unassignedAlerts = sprint14Fixture.output.executiveSummary8Groups.actionItems.filter((item) => item.isUnassigned);

export const meetingFixtures = [sprint14Fixture];
