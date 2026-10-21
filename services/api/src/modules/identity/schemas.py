"""Quản lý tài khoản và xác thực; định nghĩa dữ liệu yêu cầu và phản hồi."""

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    """Đổi tên trường snake_case thành camelCase cho hợp đồng JSON."""
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    """Định nghĩa API mô hình cho thành phần này."""
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class UserRole(str, Enum):
    """Định nghĩa người dùng role cho thành phần này."""
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    HOST = "HOST"
    PARTICIPANT = "PARTICIPANT"
    REVIEWER = "REVIEWER"


class LoginRequest(ApiModel):
    """Biểu diễn đăng nhập yêu cầu và các trường dữ liệu liên quan."""
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(ApiModel):
    """Biểu diễn đăng ký yêu cầu và các trường dữ liệu liên quan."""
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    organization_name: str | None = Field(default=None, max_length=150)


class UserResponse(ApiModel):
    """Biểu diễn người dùng phản hồi và các trường dữ liệu liên quan."""
    id: str
    email: str
    display_name: str
    role: UserRole
    organization_id: str
    organization_name: str | None = None


class AuthTokenResponse(ApiModel):
    """Biểu diễn xác thực token phản hồi và các trường dữ liệu liên quan."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserResponse
