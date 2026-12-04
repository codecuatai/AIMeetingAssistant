"""Quản lý tài khoản và xác thực; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class VoiceProfileRecord:
    """Hồ sơ vector giọng nói (voiceprint) của nhân viên trong một tổ chức."""

    user_id: str
    organization_id: str
    sample_object_key: str | None
    embedding: list[float]
    embedding_model: str
    sample_duration_seconds: float
    sample_rms: float
    updated_at: datetime


@dataclass(slots=True)
class OrgVoiceProfileRecord:
    """Hồ sơ giọng nói trong Danh bạ giọng nói tổ chức (không bắt buộc có tài khoản riêng)."""

    id: str
    organization_id: str
    display_name: str
    department_id: str | None
    department_name: str | None
    note: str | None
    linked_user_id: str | None
    created_by: str | None
    sample_object_key: str | None
    embedding: list[float]
    embedding_model: str
    sample_duration_seconds: float
    sample_rms: float
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class DepartmentRecord:
    """Biểu diễn phòng ban trong doanh nghiệp."""

    id: str
    organization_id: str
    name: str
    slug: str
    member_count: int = 0


@dataclass(slots=True)
class OrganizationRecord:
    """Biểu diễn không gian làm việc (Doanh nghiệp hoặc Team tự do)."""

    id: str
    name: str
    slug: str
    workspace_type: str
    company_code: str
    require_member_approval: bool
    require_voice_enrollment: bool
    departments: tuple[DepartmentRecord, ...] = ()
    member_count: int = 0
    pending_count: int = 0


@dataclass(slots=True)
class UserRecord:
    """Biểu diễn người dùng record và các trường dữ liệu liên quan."""

    id: str
    email: str
    password_hash: str | None
    display_name: str
    organization_id: str
    organization_name: str
    role: str
    workspace_type: str = "TEAM"
    company_code: str | None = None
    department_id: str | None = None
    department_name: str | None = None
    membership_status: str = "ACTIVE"
    voice_enrollment_required: bool = False
    voice_enrollment_completed: bool = False
    must_change_password: bool = False
