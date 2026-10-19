from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class UserRole(str, Enum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    HOST = "HOST"
    PARTICIPANT = "PARTICIPANT"
    REVIEWER = "REVIEWER"


class LoginRequest(ApiModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(ApiModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    organization_name: str | None = Field(default=None, max_length=150)


class UserResponse(ApiModel):
    id: str
    email: str
    display_name: str
    role: UserRole
    organization_id: str
    organization_name: str | None = None


class AuthTokenResponse(ApiModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserResponse
