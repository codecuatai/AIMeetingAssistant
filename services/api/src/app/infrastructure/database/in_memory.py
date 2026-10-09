from dataclasses import dataclass, field
from datetime import datetime

from app.domain.models import OperationalMode
from app.modules.meetings.lifecycle import MeetingStatus


@dataclass(slots=True)
class MeetingRecord:
    meeting_id: str
    title: str
    anchor_datetime: datetime
    operational_mode: OperationalMode
    status: MeetingStatus = MeetingStatus.CREATED
    pipeline_revision: int = 1
    summary: dict[str, object] | None = None
    rejected_items: list[dict[str, str]] = field(default_factory=list)


class InMemoryMeetingRepository:
    """Local adapter for the vertical slice; replace with PostgreSQL repositories in production."""

    def __init__(self) -> None:
        self._records: dict[str, MeetingRecord] = {}

    def add(self, record: MeetingRecord) -> MeetingRecord:
        self._records[record.meeting_id] = record
        return record

    def get(self, meeting_id: str) -> MeetingRecord | None:
        return self._records.get(meeting_id)
