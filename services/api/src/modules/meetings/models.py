"""Meeting state shared by the application layer and persistence adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from domain.models import OperationalMode
from modules.meetings.lifecycle import MeetingStatus


@dataclass(slots=True)
class MeetingRecord:
    """Biểu diễn cuộc họp record và các trường dữ liệu liên quan."""
    meeting_id: str
    title: str
    anchor_datetime: datetime
    operational_mode: OperationalMode
    status: MeetingStatus = MeetingStatus.CREATED
    pipeline_revision: int = 1
    summary: dict[str, object] | None = None
    rejected_items: list[dict[str, str]] = field(default_factory=list)
    review_status: str = "DRAFT"
    utterances: list[dict[str, object]] = field(default_factory=list)
    assets: list[dict[str, object]] = field(default_factory=list)
    speaker_corrections: dict[str, str] = field(default_factory=dict)
