from __future__ import annotations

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
    review_status: str = "DRAFT"
    utterances: list[dict[str, object]] = field(default_factory=list)
    assets: list[dict[str, object]] = field(default_factory=list)


class InMemoryMeetingRepository:
    """Local adapter for the vertical slice; replace with PostgreSQL repositories in production."""

    def __init__(self) -> None:
        self._records: dict[str, MeetingRecord] = {}

    def add(self, record: MeetingRecord) -> MeetingRecord:
        self._records[record.meeting_id] = record
        return record

    def get(self, meeting_id: str) -> MeetingRecord | None:
        return self._records.get(meeting_id)

    def list(self, *, limit: int = 50, offset: int = 0) -> list[MeetingRecord]:
        records = sorted(self._records.values(), key=lambda row: row.meeting_id, reverse=True)
        return records[offset : offset + limit]

    def save(self, record: MeetingRecord) -> MeetingRecord:
        self._records[record.meeting_id] = record
        return record

    def delete(self, meeting_id: str) -> MeetingRecord | None:
        return self._records.pop(meeting_id, None)

    def add_utterances(self, meeting_id: str, utterances: list[dict[str, object]]) -> None:
        record = self._records.get(meeting_id)
        if record is not None:
            record.utterances = utterances

    def get_utterances(self, meeting_id: str) -> list[dict[str, object]]:
        record = self._records.get(meeting_id)
        return list(record.utterances) if record else []

    def add_asset(self, meeting_id: str, asset: dict[str, object]) -> dict[str, object]:
        record = self._records.get(meeting_id)
        if record is not None:
            record.assets.append(asset)
        return asset

    def get_asset(self, meeting_id: str, asset_id: str) -> dict[str, object] | None:
        record = self._records.get(meeting_id)
        if not record:
            return None
        return next((asset for asset in record.assets if asset.get("assetId") == asset_id), None)

    def assets(self, meeting_id: str) -> list[dict[str, object]]:
        record = self._records.get(meeting_id)
        return list(record.assets) if record else []

    def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> dict[str, object] | None:
        asset = self.get_asset(meeting_id, asset_id)
        if asset is not None:
            asset["sha256"] = sha256
        return asset


class InMemoryIdentityRepository:
    def __init__(self) -> None:
        from app.core.security import hash_password
        from app.modules.identity.models import UserRecord

        self._users: dict[str, UserRecord] = {}
        # Seed default development user
        seed_user = UserRecord(
            id="01918a22-0000-7000-8000-000000000001",
            email="duy.lead@local.dev",
            password_hash=hash_password("Password123@"),
            display_name="Duy Lead",
            organization_id="01918a22-0000-7000-8000-000000000000",
            organization_name="Local organization",
            role="OWNER",
        )
        self._users[seed_user.email.lower()] = seed_user

    def get_by_email(self, email: str):
        return self._users.get(email.lower())

    def get_by_id(self, user_id: str):
        return next((u for u in self._users.values() if u.id == user_id), None)

    def create(
        self,
        email: str,
        password_hash: str,
        display_name: str,
        organization_name: str | None = None,
    ):
        from uuid import uuid4
        from app.modules.identity.models import UserRecord

        user_id = str(uuid4())
        org_id = str(uuid4())
        org_name = organization_name or f"{display_name}'s Team"
        record = UserRecord(
            id=user_id,
            email=email.lower(),
            password_hash=password_hash,
            display_name=display_name,
            organization_id=org_id,
            organization_name=org_name,
            role="OWNER",
        )
        self._users[email.lower()] = record
        return record
