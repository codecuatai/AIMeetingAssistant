"""Schema Pydantic request/response cho API quản lý hồ sơ giọng nói."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from modules.meetings.schemas import ApiModel


class VoiceSampleResponse(ApiModel):
    """Thông tin một mẫu âm thanh trong hồ sơ giọng nói."""

    sample_id: str
    voice_profile_id: str
    content_type: str
    byte_size: int
    duration_seconds: float
    rms: float
    source_meeting_id: str | None = None
    source_speaker_label: str | None = None
    audio_url: str
    created_at: datetime


class VoiceProfileResponse(ApiModel):
    """Thông tin tóm tắt hồ sơ giọng nói nhân viên."""

    profile_id: str
    display_name: str | None = None
    department: str | None = None
    user_id: str | None = None
    status: Literal["PENDING_REVIEW", "ACTIVE", "ARCHIVED"]
    embedding_model: str
    embedding_dim: int
    sample_count: int
    total_duration_seconds: float
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None


class VoiceProfileDetailResponse(VoiceProfileResponse):
    """Thông tin chi tiết hồ sơ kèm danh sách các mẫu âm thanh đã thu."""

    samples: list[VoiceSampleResponse] = Field(default_factory=list)


class VoiceProfileListResponse(ApiModel):
    """Danh sách hồ sơ giọng nói của tổ chức."""

    items: list[VoiceProfileResponse]


class VoiceProfileUpdateRequest(ApiModel):
    """Yêu cầu cập nhật tên, phòng ban hoặc trạng thái duyệt của hồ sơ giọng nói."""

    display_name: str | None = Field(default=None, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    user_id: str | None = Field(default=None, max_length=100)
    status: Literal["PENDING_REVIEW", "ACTIVE", "ARCHIVED"] | None = None


class EnrollFromMeetingRequest(ApiModel):
    """Lưu giọng của một nhãn người nói trong cuộc họp thành hồ sơ hoặc bổ sung vào hồ sơ sẵn có."""

    voice_profile_id: str | None = None
    display_name: str | None = Field(default=None, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    activate_immediately: bool = True
    source_ids: list[str] | None = None


class EnrollFromMeetingResponse(ApiModel):
    """Kết quả tạo/cập nhật hồ sơ giọng nói từ một cuộc họp."""

    profile: VoiceProfileDetailResponse
    meeting_id: str
    speaker_label: str
    updated_utterances: int
