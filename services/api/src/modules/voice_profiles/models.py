"""Các mô hình dữ liệu nội bộ cho hồ sơ giọng nói nhân viên."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

VoiceProfileStatus = Literal["PENDING_REVIEW", "ACTIVE", "ARCHIVED"]


@dataclass(slots=True)
class VoiceSampleRecord:
    """Một đoạn âm thanh mẫu thuộc hồ sơ giọng nói."""

    sample_id: str
    voice_profile_id: str
    object_key: str
    content_type: str
    byte_size: int
    sha256: str
    duration_seconds: float
    rms: float
    embedding: list[float]
    created_at: datetime
    source_meeting_id: str | None = None
    source_speaker_label: str | None = None
    created_by: str | None = None


@dataclass(slots=True)
class VoiceProfileRecord:
    """Hồ sơ giọng nói cấp tổ chức dùng để nhận diện nhân viên xuyên cuộc họp."""

    profile_id: str
    organization_id: str
    display_name: str | None
    department: str | None
    user_id: str | None
    status: VoiceProfileStatus
    embedding_model: str
    embedding_dim: int
    centroid_embedding: list[float]
    sample_count: int
    total_duration_seconds: float
    created_at: datetime
    updated_at: datetime
    created_by: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    samples: list[VoiceSampleRecord] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class EnrolledVoiceProfile:
    """Bản rút gọn đang kích hoạt dùng cho đối sánh nhanh trong cuộc họp."""

    profile_id: str
    display_name: str
    centroid: list[float]
    department: str | None = None
