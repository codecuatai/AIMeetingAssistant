from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import ActionItemStatus, DecisionStatus, OperationalMode, SourceId


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class CreateMeetingRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    anchor_datetime: datetime
    operational_mode: OperationalMode = OperationalMode.HYBRID_AUDIT


class UtteranceInput(ApiModel):
    source_id: SourceId
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    speaker_label: str = Field(min_length=1)
    text: str = Field(min_length=1)


class CandidateDecision(ApiModel):
    decision_id: str = Field(min_length=1)
    status: DecisionStatus
    statement: str = Field(min_length=1)
    rationale: str | None = None
    source_ids: list[SourceId] = Field(min_length=1)
    exact_quote: str = Field(min_length=1)


class CandidateActionItem(ApiModel):
    task_id: str = Field(min_length=1)
    task_description: str = Field(min_length=1)
    assignee: str | None = None
    priority: str = Field(pattern=r"^(HIGH|MEDIUM|LOW)$")
    category: str = Field(min_length=1)
    deadline_iso: datetime | None = None
    status: ActionItemStatus = ActionItemStatus.PROPOSED_BY_AI
    source_ids: list[SourceId] = Field(min_length=1)
    exact_quote: str = Field(min_length=1)


class ProcessMeetingRequest(ApiModel):
    utterances: list[UtteranceInput] = Field(min_length=1)
    overview: str = Field(min_length=1)
    technical_topics: list[str] = Field(default_factory=list)
    final_decisions: list[CandidateDecision] = Field(default_factory=list)
    tentative_decisions: list[CandidateDecision] = Field(default_factory=list)
    unresolved_issues: list[CandidateDecision] = Field(default_factory=list)
    action_items: list[CandidateActionItem] = Field(default_factory=list)
    late_joiner_briefing: str = ""


class MeetingResponse(ApiModel):
    meeting_id: str
    title: str
    anchor_datetime: datetime
    operational_mode: OperationalMode
    status: str
    pipeline_revision: int


class ProcessMeetingResponse(ApiModel):
    meeting: MeetingResponse
    output: dict[str, object]
    rejected_items: list[dict[str, str]]
