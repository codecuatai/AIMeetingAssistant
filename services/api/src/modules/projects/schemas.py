"""Pydantic schemas cho API Quản lý Dự án, Rollup và Hỏi đáp cấp Dự án."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ProjectStatus(str, Enum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ProjectRole(str, Enum):
    MANAGER = "MANAGER"
    MEMBER = "MEMBER"
    VIEWER = "VIEWER"


class CreateProjectRequest(ApiModel):
    name: str = Field(min_length=1, max_length=150)
    code: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    manager_user_id: str | None = None
    department_id: str | None = None


class UpdateProjectRequest(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    status: ProjectStatus | None = None
    manager_user_id: str | None = None
    department_id: str | None = None


class AddProjectMemberRequest(ApiModel):
    user_id: str
    role: ProjectRole = ProjectRole.MEMBER


class UpdateProjectMemberRequest(ApiModel):
    role: ProjectRole


class ProjectMemberResponse(ApiModel):
    project_id: str
    user_id: str
    display_name: str
    email: str
    role: ProjectRole
    created_at: datetime


class ProjectSummaryResponse(ApiModel):
    id: str
    organization_id: str
    name: str
    code: str | None = None
    description: str | None = None
    status: ProjectStatus = ProjectStatus.ACTIVE
    manager_user_id: str | None = None
    manager_display_name: str | None = None
    department_id: str | None = None
    my_role: ProjectRole | None = None
    meeting_count: int = 0
    open_action_count: int = 0
    decision_count: int = 0
    member_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectDetailResponse(ProjectSummaryResponse):
    members: list[ProjectMemberResponse] = Field(default_factory=list)


class ProjectActionRollupItem(ApiModel):
    task_id: str
    meeting_id: str
    meeting_title: str
    meeting_date: datetime
    description: str
    assignee: str | None = None
    status: str = "OPEN"
    category: str = "GENERAL"
    deadline_iso: str | None = None
    is_unassigned: bool = False
    evidence_source_id: str | None = None
    evidence_start_time: float | None = None
    evidence_quote: str | None = None


class ProjectDecisionRollupItem(ApiModel):
    decision_id: str
    meeting_id: str
    meeting_title: str
    meeting_date: datetime
    statement: str
    status: str = "FINAL"
    rationale: str | None = None
    evidence_source_id: str | None = None
    evidence_start_time: float | None = None
    evidence_quote: str | None = None


class ProjectChatHistoryTurn(ApiModel):
    role: str
    content: str


class ProjectChatRequest(ApiModel):
    question: str = Field(min_length=1, max_length=1000)
    chat_history: list[ProjectChatHistoryTurn] = Field(default_factory=list)
    limit: int = Field(default=6, ge=1, le=12)


class ProjectChatCitation(ApiModel):
    meeting_id: str
    meeting_title: str
    meeting_date: datetime
    source_id: str
    start_time: float
    end_time: float
    speaker_label: str
    quote: str
    chunk_type: str = "TRANSCRIPT"


class ProjectChatResponse(ApiModel):
    project_id: str
    answer: str
    citations: list[ProjectChatCitation] = Field(default_factory=list)
