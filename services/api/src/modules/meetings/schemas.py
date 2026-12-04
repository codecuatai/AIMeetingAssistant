"""Nghiệp vụ và hợp đồng cuộc họp; định nghĩa dữ liệu yêu cầu và phản hồi."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from domain.models import ActionItemStatus, DecisionStatus, OperationalMode, SourceId


def to_camel(value: str) -> str:
    """Đổi tên trường snake_case thành camelCase cho hợp đồng JSON."""
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    """Định nghĩa API mô hình cho thành phần này."""
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class MeetingVisibility(str, Enum):
    """Phạm vi truy cập cuộc họp trong doanh nghiệp/team."""

    ORG_ALL = "ORG_ALL"
    DEPARTMENT = "DEPARTMENT"
    PRIVATE = "PRIVATE"


class CreateMeetingRequest(ApiModel):
    """Biểu diễn create cuộc họp yêu cầu và các trường dữ liệu liên quan."""
    title: str = Field(min_length=1, max_length=200)
    anchor_datetime: datetime
    operational_mode: OperationalMode = OperationalMode.HYBRID_AUDIT
    project_id: str | None = None
    department_id: str | None = None
    visibility: MeetingVisibility = MeetingVisibility.ORG_ALL


class UtteranceInput(ApiModel):
    """Biểu diễn phát ngôn input và các trường dữ liệu liên quan."""
    source_id: SourceId
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    speaker_label: str = Field(min_length=1)
    text: str = Field(min_length=1)
    speaker_display_name: str | None = None
    speaker_user_id: str | None = None
    identity_source: str | None = None
    match_score: float | None = None


class SpeakerIdentityResponse(ApiModel):
    """Thông tin ánh xạ nhãn người nói (SPEAKER_XX) sang nhân viên thật trong cuộc họp."""

    provider_label: str
    display_name: str | None = None
    user_id: str | None = None
    identity_source: str = "UNASSIGNED"
    match_score: float | None = None


class AssignSpeakerRequest(ApiModel):
    """Gán thủ công nhãn người nói trong cuộc họp sang nhân viên, hồ sơ Danh bạ giọng nói hoặc tên hiển thị."""

    user_id: str | None = None
    voice_profile_id: str | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=100)


class EnrollMeetingSpeakerRequest(ApiModel):
    """Lưu giọng nói của một nhãn người nói trong cuộc họp vào Danh bạ giọng nói để tự nhận diện về sau."""

    display_name: str = Field(min_length=1, max_length=100)
    department_id: str | None = None
    note: str | None = Field(default=None, max_length=200)


class CandidateDecision(ApiModel):
    """Định nghĩa đề xuất quyết định cho thành phần này."""
    decision_id: str = Field(min_length=1)
    status: DecisionStatus
    statement: str = Field(min_length=1)
    rationale: str | None = None
    source_ids: list[SourceId] = Field(min_length=1)
    exact_quote: str = Field(min_length=1)


class CandidateActionItem(ApiModel):
    """Biểu diễn đề xuất action mục và các trường dữ liệu liên quan."""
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
    """Biểu diễn process cuộc họp yêu cầu và các trường dữ liệu liên quan."""
    utterances: list[UtteranceInput] = Field(min_length=1)
    overview: str = ""
    technical_topics: list[str] = Field(default_factory=list)
    final_decisions: list[CandidateDecision] = Field(default_factory=list)
    tentative_decisions: list[CandidateDecision] = Field(default_factory=list)
    unresolved_issues: list[CandidateDecision] = Field(default_factory=list)
    action_items: list[CandidateActionItem] = Field(default_factory=list)
    late_joiner_briefing: str = ""


class MeetingResponse(ApiModel):
    """Biểu diễn cuộc họp phản hồi và các trường dữ liệu liên quan."""
    meeting_id: str
    title: str
    anchor_datetime: datetime
    operational_mode: OperationalMode
    status: str
    pipeline_revision: int
    organization_id: str
    project_id: str | None = None
    department_id: str | None = None
    visibility: MeetingVisibility = MeetingVisibility.ORG_ALL
    created_by: str


class UpdateMeetingRequest(ApiModel):
    """Cập nhật thông tin cơ bản hoặc gắn cuộc họp vào một Dự án."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    project_id: str | None = None


class PipelineStageResponse(ApiModel):
    """Biểu diễn pipeline giai đoạn phản hồi và các trường dữ liệu liên quan."""
    stage: str
    status: str
    error: str | None = None


class ProcessMeetingResponse(ApiModel):
    """Biểu diễn process cuộc họp phản hồi và các trường dữ liệu liên quan."""
    meeting: MeetingResponse
    output: dict[str, object]
    rejected_items: list[dict[str, str]]


class PipelineDispatchResponse(ApiModel):
    """Biểu diễn pipeline dispatch phản hồi và các trường dữ liệu liên quan."""
    meeting_id: str
    revision: int
    status: str
    task_id: str


class DiarizationRetryRequest(ApiModel):
    """Optional bounds for pyannote; Nemotron always estimates automatically."""
    min_speakers: int | None = Field(default=None, ge=1, le=12)
    max_speakers: int | None = Field(default=None, ge=1, le=12)


class SpeakerMergeRequest(ApiModel):
    """Hai nhãn đã được người dùng nghe và xác nhận thuộc cùng một giọng."""
    source_speaker: str = Field(min_length=1, max_length=100)
    target_speaker: str = Field(min_length=1, max_length=100)


class SpeakerMergeResponse(ApiModel):
    meeting_id: str
    source_speaker: str
    target_speaker: str
    updated_utterances: int


class SpeakerUtteranceCorrectionRequest(ApiModel):
    source_id: SourceId
    speaker_label: str = Field(min_length=1, max_length=100)


class SpeakerUtteranceCorrectionResponse(ApiModel):
    meeting_id: str
    source_id: SourceId
    speaker_label: str


class MeetingListResponse(ApiModel):
    """Biểu diễn cuộc họp list phản hồi và các trường dữ liệu liên quan."""
    items: list[MeetingResponse]
    limit: int
    offset: int


class TranscriptResponse(ApiModel):
    """Biểu diễn bản chép lời phản hồi và các trường dữ liệu liên quan."""
    meeting_id: str
    utterances: list[UtteranceInput]


class AssetResponse(ApiModel):
    """Biểu diễn tài sản phản hồi và các trường dữ liệu liên quan."""
    asset_id: str
    meeting_id: str
    kind: str
    object_key: str
    content_type: str
    byte_size: int
    sha256: str
    download_url: str | None = None


class UploadSessionRequest(ApiModel):
    """Biểu diễn tệp tải lên session yêu cầu và các trường dữ liệu liên quan."""
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = "application/octet-stream"
    byte_size: int = Field(gt=0)


class UploadSessionResponse(ApiModel):
    """Biểu diễn tệp tải lên session phản hồi và các trường dữ liệu liên quan."""
    asset_id: str
    object_key: str
    upload_url: str
    expires_at: datetime


class UploadCompleteRequest(ApiModel):
    """Biểu diễn tệp tải lên hoàn tất yêu cầu và các trường dữ liệu liên quan."""
    asset_id: str
    sha256: str = Field(min_length=64, max_length=64)


class ReviewRequest(ApiModel):
    """Biểu diễn duyệt nội dung yêu cầu và các trường dữ liệu liên quan."""
    decision: str = Field(pattern=r"^(CONFIRM|REJECT)$")


class ActionUpdateRequest(ApiModel):
    """Biểu diễn action update yêu cầu và các trường dữ liệu liên quan."""
    status: ActionItemStatus | None = None
    assignee: str | None = None


class ActionCreateRequest(ApiModel):
    """Biểu diễn action create yêu cầu và các trường dữ liệu liên quan."""
    task_description: str = Field(min_length=1, max_length=500)
    assignee: str | None = Field(default=None, max_length=200)
    priority: str = Field(default="MEDIUM", pattern=r"^(HIGH|MEDIUM|LOW)$")
    category: str = Field(default="Thủ công", min_length=1, max_length=100)
    deadline_iso: datetime | None = None


class DecisionCreateRequest(ApiModel):
    """Tạo quyết định hoặc điểm bỏ ngỏ thủ công trong biên bản cuộc họp."""
    title: str = Field(min_length=1, max_length=500)
    status: str = Field(default="FINAL", pattern=r"^(FINAL|TENTATIVE|UNRESOLVED)$")
    rationale: str | None = Field(default=None, max_length=1000)


class ChatRequest(ApiModel):
    """Biểu diễn hỏi đáp yêu cầu và các trường dữ liệu liên quan."""
    question: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=6, ge=1, le=20)


class CitationResponse(ApiModel):
    """Biểu diễn trích dẫn nguồn phản hồi và các trường dữ liệu liên quan."""
    source_ids: list[SourceId]
    quote: str
    start_time: float
    end_time: float
    score: float


class ChatResponse(ApiModel):
    """Biểu diễn hỏi đáp phản hồi và các trường dữ liệu liên quan."""
    answer: str
    citations: list[CitationResponse]


class ExportRequest(ApiModel):
    """Biểu diễn bản xuất yêu cầu và các trường dữ liệu liên quan."""
    format: str = Field(default="markdown", pattern=r"^(markdown|json)$")


class ExportResponse(ApiModel):
    """Biểu diễn bản xuất phản hồi và các trường dữ liệu liên quan."""
    asset: AssetResponse
