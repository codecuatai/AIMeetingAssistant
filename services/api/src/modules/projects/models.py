"""Mô hình miền cho Dự án (Project) và Thành viên Dự án."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class ProjectRecord:
    """Biểu diễn một dự án trong doanh nghiệp/team."""

    id: str
    organization_id: str
    name: str
    code: str | None
    description: str | None
    status: str
    manager_user_id: str | None
    manager_display_name: str | None
    department_id: str | None
    created_by: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class ProjectMemberRecord:
    """Biểu diễn thành viên tham gia một dự án kèm vai trò nội bộ dự án."""

    project_id: str
    user_id: str
    display_name: str
    email: str
    role: str
    added_by: str | None
    created_at: datetime
