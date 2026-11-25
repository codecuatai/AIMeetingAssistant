"""Bộ lưu trữ cuộc họp và người dùng; lưu dữ liệu trong bộ nhớ để chạy local và test."""

from __future__ import annotations

from copy import deepcopy
from typing import List

from modules.meetings.models import MeetingRecord


class InMemoryMeetingRepository:
    """Local adapter for the vertical slice; replace with PostgreSQL repositories in production."""

    def __init__(self) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        self._records: dict[str, MeetingRecord] = {}
        self._previews: dict[tuple[str, int], dict] = {}

    def transcript_preview(self, meeting_id, revision):
        return deepcopy(self._previews.get((meeting_id, revision), {}))

    def save_recording_preview(self, meeting_id, revision, preview):
        record = self.get(meeting_id)
        if record and record.status.value == "RECORDING" and record.pipeline_revision == revision:
            previous = self._previews.get((meeting_id, revision), {})
            if previous.get("protocolVersion") == 2 and (
                preview.get("protocolVersion") != 2 or preview.get("cursor", -1) < previous.get("cursor", -1)
            ):
                return False
            self._previews[(meeting_id, revision)] = deepcopy(preview)
            return True
        return False

    def add(self, record: MeetingRecord) -> MeetingRecord:
        """Thêm bản ghi vào repository để các bước sau truy xuất được tại bộ nhớ."""
        self._records[record.meeting_id] = record
        return record

    def get(self, meeting_id: str) -> MeetingRecord | None:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại bộ nhớ."""
        return self._records.get(meeting_id)

    def list(self, *, limit: int = 50, offset: int = 0) -> List[MeetingRecord]:
        """Liệt kê bản ghi theo bộ lọc và giới hạn phân trang tại bộ nhớ."""
        records = sorted(self._records.values(), key=lambda row: row.meeting_id, reverse=True)
        return records[offset : offset + limit]

    def save(self, record: MeetingRecord) -> MeetingRecord:
        """Ghi trạng thái mới của bản ghi vào repository tại bộ nhớ."""
        self._records[record.meeting_id] = record
        return record

    def delete(self, meeting_id: str) -> MeetingRecord | None:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository tại bộ nhớ."""
        for key in list(self._previews):
            if key[0] == meeting_id:
                del self._previews[key]
        return self._records.pop(meeting_id, None)

    def add_utterances(self, meeting_id: str, utterances: List[dict[str, object]]) -> None:
        """Lưu utterances trong kho dữ liệu của thành phần."""
        record = self._records.get(meeting_id)
        if record is not None:
            record.utterances = utterances

    def get_utterances(self, meeting_id: str) -> List[dict[str, object]]:
        """Trả về utterances từ in memory cuộc họp repository."""
        record = self._records.get(meeting_id)
        return list(record.utterances) if record else []

    def merge_speakers(self, meeting_id: str, revision: int, source: str, target: str) -> int:
        record = self._records[meeting_id]
        labels = {row.get("speakerLabel") for row in record.utterances}
        if source not in labels or target not in labels:
            raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
        count = 0
        for row in record.utterances:
            if row.get("speakerLabel") == source:
                row["speakerLabel"] = target
                count += 1
        record.speaker_corrections = {
            key: target if value == source else value for key, value in record.speaker_corrections.items()
        }
        record.speaker_corrections[source] = target
        return count

    def correct_utterance_speaker(self, meeting_id: str, revision: int, source_id: str, speaker: str) -> None:
        record = self._records[meeting_id]
        labels = {row.get("speakerLabel") for row in record.utterances}
        if speaker not in labels and speaker != "SPEAKER_UNKNOWN":
            raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
        for row in record.utterances:
            if row.get("sourceId") == source_id:
                row["speakerLabel"] = speaker
                return
        raise ValueError("Không tìm thấy câu thoại trong bản ghi hiện tại.")

    def assign_speaker_identity(
        self,
        meeting_id: str,
        speaker_label: str,
        *,
        display_name: str,
        voice_profile_id: str | None = None,
        identity_source: str = "MANUAL",
        match_confidence: float | None = None,
    ) -> int:
        record = self._records[meeting_id]
        updated = 0
        for row in record.utterances:
            if row.get("speakerLabel") == speaker_label:
                row["displayName"] = display_name
                row["voiceProfileId"] = voice_profile_id
                row["identitySource"] = identity_source
                row["matchConfidence"] = match_confidence
                updated += 1
        return updated

    def add_asset(self, meeting_id: str, asset: dict[str, object]) -> dict[str, object]:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        record = self._records.get(meeting_id)
        if record is not None:
            record.assets.append(asset)
        return asset

    def get_asset(self, meeting_id: str, asset_id: str) -> dict[str, object] | None:
        """Trả về tài sản từ in memory cuộc họp repository."""
        record = self._records.get(meeting_id)
        if not record:
            return None
        return next((asset for asset in record.assets if asset.get("assetId") == asset_id), None)

    def assets(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        record = self._records.get(meeting_id)
        return list(record.assets) if record else []

    def stage_runs(self, meeting_id: str, revision: int) -> List[dict[str, object]]:
        """Liệt kê trạng thái các giai đoạn pipeline của cuộc họp."""
        return []

    def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> dict[str, object] | None:
        """Lưu tài sản sha256 trong kho dữ liệu của thành phần."""
        asset = self.get_asset(meeting_id, asset_id)
        if asset is not None:
            asset["sha256"] = sha256
        return asset


class InMemoryIdentityRepository:
    """Triển khai in memory danh tính repository và quản lý các thao tác liên quan."""
    def __init__(self) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        from core.security import hash_password
        from modules.identity.models import UserRecord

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
        """Trả về by email từ in memory danh tính repository."""
        return self._users.get(email.lower())

    def get_by_id(self, user_id: str):
        """Trả về by id từ in memory danh tính repository."""
        return next((u for u in self._users.values() if u.id == user_id), None)

    def create(
        self,
        email: str,
        password_hash: str,
        display_name: str,
        organization_name: str | None = None,
    ):
        """Tạo bản ghi mới sau khi kiểm tra dữ liệu đầu vào."""
        from uuid import uuid4
        from modules.identity.models import UserRecord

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
