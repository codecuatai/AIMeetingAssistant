"""Application-facing ports for meeting persistence.

The meeting service depends on this small protocol instead of a concrete
in-memory or PostgreSQL repository. Adapters may be synchronous or async;
the application service normalizes both styles at its boundary.
"""

from __future__ import annotations

from typing import Any, List, Protocol

from modules.meetings.models import MeetingRecord


class MeetingRepository(Protocol):
    """Định nghĩa giao diện cho cuộc họp repository để thay thế adapter mà không đổi nghiệp vụ."""
    # Xử lý add cho cuộc họp repository.
    def add(self, record: MeetingRecord) -> Any: ...

    # Xử lý get cho cuộc họp repository.
    def get(self, meeting_id: str) -> Any: ...

    # Xử lý list cho cuộc họp repository.
    def list(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        organization_id: str | None = None,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        actor_department_id: str | None = None,
    ) -> Any: ...

    # Xử lý save cho cuộc họp repository.
    def save(self, record: MeetingRecord) -> Any: ...

    # Xử lý delete cho cuộc họp repository.
    def delete(self, meeting_id: str) -> Any: ...

    # Lưu utterances trong kho dữ liệu của thành phần.
    def add_utterances(self, meeting_id: str, utterances: List[dict[str, object]]) -> Any: ...

    # Trả về utterances từ cuộc họp repository.
    def get_utterances(self, meeting_id: str) -> Any: ...

    def merge_speakers(self, meeting_id: str, revision: int, source: str, target: str) -> Any: ...

    def correct_utterance_speaker(self, meeting_id: str, revision: int, source_id: str, speaker: str) -> Any: ...

    def list_speakers(self, meeting_id: str) -> Any: ...

    def assign_speaker(
        self,
        meeting_id: str,
        provider_label: str,
        *,
        user_id: str | None,
        display_name: str | None,
        identity_source: str = "MANUAL",
    ) -> Any: ...

    # Lưu tài sản trong kho dữ liệu của thành phần.
    def add_asset(self, meeting_id: str, asset: dict[str, object]) -> Any: ...

    # Trả về tài sản từ cuộc họp repository.
    def get_asset(self, meeting_id: str, asset_id: str) -> Any: ...

    # Xử lý assets cho cuộc họp repository.
    def assets(self, meeting_id: str) -> Any: ...

    # Xử lý giai đoạn runs cho cuộc họp repository.
    def stage_runs(self, meeting_id: str, revision: int) -> Any: ...

    def transcript_preview(self, meeting_id: str, revision: int) -> Any: ...

    def save_recording_preview(self, meeting_id: str, revision: int, preview: dict) -> Any: ...

    # Lưu tài sản sha256 trong kho dữ liệu của thành phần.
    def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> Any: ...
