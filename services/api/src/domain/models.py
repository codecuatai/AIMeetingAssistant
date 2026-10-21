"""Quy tắc và dữ liệu miền cuộc họp; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SourceId = Annotated[str, Field(pattern=r"^s[1-9][0-9]*$")]


def to_camel(value: str) -> str:
    """Đổi tên trường snake_case thành camelCase cho hợp đồng JSON."""
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class DomainModel(BaseModel):
    """Shared domain serialization policy for the public meeting contract."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class OperationalMode(StrEnum):
    """Định nghĩa operational mode cho thành phần này."""
    REALTIME_STREAMING = "REALTIME_STREAMING"
    HYBRID_AUDIT = "HYBRID_AUDIT"


class DecisionStatus(StrEnum):
    """Định nghĩa quyết định trạng thái cho thành phần này."""
    FINAL = "FINAL"
    TENTATIVE = "TENTATIVE"
    UNRESOLVED = "UNRESOLVED"


class ActionItemStatus(StrEnum):
    """Định nghĩa action mục trạng thái cho thành phần này."""
    PROPOSED_BY_AI = "PROPOSED_BY_AI"
    UNASSIGNED_ALERT = "UNASSIGNED_ALERT"
    CONFIRMED_BY_HUMAN = "CONFIRMED_BY_HUMAN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    REJECTED = "REJECTED"


class UtteranceEvidence(DomainModel):
    """Định nghĩa phát ngôn bằng chứng cho thành phần này."""
    source_id: SourceId
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    speaker_label: str
    text: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_time_range(self) -> "UtteranceEvidence":
        """Kiểm tra ràng buộc thời gian range và báo lỗi khi không hợp lệ."""
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class EvidenceRef(DomainModel):
    """Biểu diễn bằng chứng ref và các trường dữ liệu liên quan."""
    source_ids: list[SourceId] = Field(min_length=1)
    exact_quote: str = Field(min_length=1)
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)
    verification_score: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_time_range(self) -> "EvidenceRef":
        """Kiểm tra ràng buộc thời gian range và báo lỗi khi không hợp lệ."""
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class DecisionItem(EvidenceRef):
    """Biểu diễn quyết định mục và các trường dữ liệu liên quan."""
    decision_id: str = Field(min_length=1)
    status: DecisionStatus
    statement: str = Field(min_length=1)
    rationale: str | None = None


class ActionItem(EvidenceRef):
    """Biểu diễn action mục và các trường dữ liệu liên quan."""
    task_id: str = Field(min_length=1)
    task_description: str = Field(min_length=1)
    assignee: str | None = None
    is_unassigned: bool = False
    alert_badge: str | None = None
    priority: str = Field(pattern=r"^(HIGH|MEDIUM|LOW)$")
    category: str = Field(min_length=1)
    deadline_iso: datetime | None = None
    status: ActionItemStatus = ActionItemStatus.PROPOSED_BY_AI

    @model_validator(mode="after")
    def enforce_unassigned_state(self) -> "ActionItem":
        """Kiểm tra ràng buộc unassigned trạng thái và báo lỗi khi không hợp lệ."""
        if self.assignee is None:
            self.is_unassigned = True
            self.alert_badge = "[⚠️ CHƯA GIAO]"
            if self.status != ActionItemStatus.REJECTED:
                self.status = ActionItemStatus.UNASSIGNED_ALERT
        elif self.is_unassigned:
            raise ValueError("an assigned action item cannot be marked unassigned")
        return self

    @field_validator("deadline_iso")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        """Kiểm tra ràng buộc timezone và báo lỗi khi không hợp lệ."""
        if value is not None and value.tzinfo is None:
            raise ValueError("deadline_iso must include a timezone")
        return value
