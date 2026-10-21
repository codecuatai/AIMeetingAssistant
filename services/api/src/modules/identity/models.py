"""Quản lý tài khoản và xác thực; định nghĩa kiểu dữ liệu và ràng buộc của miền."""

from __future__ import annotations

from dataclasses import dataclass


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
