from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from domain.models import ActionItemStatus, DecisionStatus, OperationalMode, SourceId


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
    overview: str = ""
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


class PipelineStageResponse(ApiModel):
    stage: str
    status: str
    error: str | None = None


class ProcessMeetingResponse(ApiModel):
    meeting: MeetingResponse
    output: dict[str, object]
    rejected_items: list[dict[str, str]]


class PipelineDispatchResponse(ApiModel):
    meeting_id: str
    revision: int
    status: str
    task_id: str


class MeetingListResponse(ApiModel):
    items: list[MeetingResponse]
    limit: int
    offset: int


class TranscriptResponse(ApiModel):
    meeting_id: str
    utterances: list[UtteranceInput]


class AssetResponse(ApiModel):
    asset_id: str
    meeting_id: str
    kind: str
    object_key: str
    content_type: str
    byte_size: int
    sha256: str
    download_url: str | None = None


class UploadSessionRequest(ApiModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = "application/octet-stream"
    byte_size: int = Field(gt=0)


class UploadSessionResponse(ApiModel):
    asset_id: str
    object_key: str
    upload_url: str
    expires_at: datetime


class UploadCompleteRequest(ApiModel):
    asset_id: str
    sha256: str = Field(min_length=64, max_length=64)


class ReviewRequest(ApiModel):
    decision: str = Field(pattern=r"^(CONFIRM|REJECT)$")


class ActionUpdateRequest(ApiModel):
    status: ActionItemStatus | None = None
    assignee: str | None = None


class ActionCreateRequest(ApiModel):
    task_description: str = Field(min_length=1, max_length=500)
    assignee: str | None = Field(default=None, max_length=200)
    priority: str = Field(default="MEDIUM", pattern=r"^(HIGH|MEDIUM|LOW)$")
    category: str = Field(default="Thủ công", min_length=1, max_length=100)
    deadline_iso: datetime | None = None


class ChatRequest(ApiModel):
    question: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=6, ge=1, le=20)


class CitationResponse(ApiModel):
    source_ids: list[SourceId]
    quote: str
    start_time: float
    end_time: float
    score: float


class ChatResponse(ApiModel):
    answer: str
    citations: list[CitationResponse]


class ExportRequest(ApiModel):
    format: str = Field(default="markdown", pattern=r"^(markdown|json)$")


class ExportResponse(ApiModel):
    asset: AssetResponse
