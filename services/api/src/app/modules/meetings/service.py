from uuid import uuid4

from app.domain.models import ActionItem, DecisionItem, UtteranceEvidence
from app.infrastructure.database.in_memory import InMemoryMeetingRepository, MeetingRecord
from app.modules.intelligence.evidence import validate_summary_with
from app.modules.meetings.lifecycle import MeetingStatus, transition
from app.modules.meetings.schemas import (
    CandidateActionItem,
    CandidateDecision,
    CreateMeetingRequest,
    ProcessMeetingRequest,
)


class MeetingNotFound(KeyError):
    pass


class MeetingApplicationService:
    def __init__(self, repository: InMemoryMeetingRepository) -> None:
        self.repository = repository

    def create(self, request: CreateMeetingRequest) -> MeetingRecord:
        return self.repository.add(
            MeetingRecord(
                meeting_id=f"mtg_{uuid4().hex}",
                title=request.title,
                anchor_datetime=request.anchor_datetime,
                operational_mode=request.operational_mode,
            )
        )

    def get(self, meeting_id: str) -> MeetingRecord:
        record = self.repository.get(meeting_id)
        if record is None:
            raise MeetingNotFound(meeting_id)
        return record

    def process(self, meeting_id: str, request: ProcessMeetingRequest) -> MeetingRecord:
        record = self.get(meeting_id)
        record.status = transition(record.status, MeetingStatus.UPLOADING)
        record.status = transition(record.status, MeetingStatus.PROCESSING_SPEECH)

        evidence = [
            UtteranceEvidence(
                source_id=row.source_id,
                start_time=row.start_time,
                end_time=row.end_time,
                speaker_label=row.speaker_label,
                text=row.text,
            )
            for row in request.utterances
        ]
        record.status = transition(record.status, MeetingStatus.ALIGNING_SPEAKERS)
        record.status = transition(record.status, MeetingStatus.EXTRACTING_LLM)

        evidence_by_id = {row.source_id: row for row in evidence}
        decisions = [self._decision(candidate, evidence_by_id) for candidate in self._all_decisions(request)]
        actions = [self._action(candidate, evidence_by_id) for candidate in request.action_items]
        validation = validate_summary_with(decisions + actions, evidence)

        accepted_decisions = [item for item in validation.accepted if isinstance(item, DecisionItem)]
        accepted_actions = [item for item in validation.accepted if isinstance(item, ActionItem)]
        unassigned = [item for item in accepted_actions if item.is_unassigned]
        record.summary = {
            "schemaVersion": "1.0.0",
            "meetingId": record.meeting_id,
            "anchorDatetime": record.anchor_datetime.isoformat(),
            "operationalMode": record.operational_mode.value,
            "executiveSummary8Groups": {
                "overview": request.overview,
                "technicalTopics": request.technical_topics,
                "finalDecisions": [self._contract_item(item) for item in accepted_decisions if item.status.value == "FINAL"],
                "tentativeDecisions": [self._contract_item(item) for item in accepted_decisions if item.status.value == "TENTATIVE"],
                "unresolvedIssues": [self._contract_item(item) for item in accepted_decisions if item.status.value == "UNRESOLVED"],
                "actionItems": [self._contract_item(item) for item in accepted_actions],
                "unassignedAlerts": [self._contract_item(item) for item in unassigned],
                "lateJoinerBriefing": request.late_joiner_briefing,
            },
        }
        record.rejected_items = [{"itemId": row.item_id, "reason": row.reason} for row in validation.rejected]
        record.status = transition(record.status, MeetingStatus.VERIFIED_READY)
        return record

    @staticmethod
    def _all_decisions(request: ProcessMeetingRequest) -> list[CandidateDecision]:
        return [*request.final_decisions, *request.tentative_decisions, *request.unresolved_issues]

    @staticmethod
    def _source_range(source_ids: list[str], evidence_by_id: dict[str, UtteranceEvidence]) -> tuple[float, float]:
        rows = [evidence_by_id[source_id] for source_id in source_ids if source_id in evidence_by_id]
        if not rows:
            return 0.0, 1.0
        return min(row.start_time for row in rows), max(row.end_time for row in rows)

    def _decision(self, candidate: CandidateDecision, evidence_by_id: dict[str, UtteranceEvidence]) -> DecisionItem:
        start_time, end_time = self._source_range(candidate.source_ids, evidence_by_id)
        return DecisionItem(
            decision_id=candidate.decision_id,
            status=candidate.status,
            statement=candidate.statement,
            rationale=candidate.rationale,
            source_ids=candidate.source_ids,
            exact_quote=candidate.exact_quote,
            start_time=start_time,
            end_time=end_time,
            verification_score=0,
        )

    def _action(self, candidate: CandidateActionItem, evidence_by_id: dict[str, UtteranceEvidence]) -> ActionItem:
        start_time, end_time = self._source_range(candidate.source_ids, evidence_by_id)
        return ActionItem(
            task_id=candidate.task_id,
            task_description=candidate.task_description,
            assignee=candidate.assignee,
            priority=candidate.priority,
            category=candidate.category,
            deadline_iso=candidate.deadline_iso,
            status=candidate.status,
            source_ids=candidate.source_ids,
            exact_quote=candidate.exact_quote,
            start_time=start_time,
            end_time=end_time,
            verification_score=0,
        )

    @staticmethod
    def _contract_item(item: DecisionItem | ActionItem) -> dict[str, object]:
        """Serialize domain items without emitting null optional contract fields."""

        data = item.model_dump(mode="json", by_alias=True, exclude_none=True)
        if isinstance(item, ActionItem):
            # These fields are required by meeting-output.schema.json even when null.
            data["assignee"] = item.assignee
            data["deadlineIso"] = item.deadline_iso.isoformat() if item.deadline_iso else None
        return data
