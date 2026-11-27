"""Pydantic schemas cho REST API & sự kiện WebSocket của tính năng Trò chuyện nội bộ."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field, field_validator

from modules.identity.schemas import ApiModel, UserRole


class ChatChannelType(str, Enum):
    """Loại kênh trò chuyện trong tổ chức."""

    ORG_GENERAL = "ORG_GENERAL"
    DEPARTMENT = "DEPARTMENT"
    CUSTOM_GROUP = "CUSTOM_GROUP"
    DIRECT = "DIRECT"


class ChatMessageType(str, Enum):
    """Loại nội dung tin nhắn."""

    TEXT = "TEXT"
    SYSTEM = "SYSTEM"
    MEETING_CARD = "MEETING_CARD"
    AI_ANSWER = "AI_ANSWER"
    UTTERANCE_QUOTE = "UTTERANCE_QUOTE"
    ACTION_ITEM_CARD = "ACTION_ITEM_CARD"


class ChatMessageResponse(ApiModel):
    """Dữ liệu một tin nhắn gửi về frontend."""

    id: str
    channel_id: str
    sender_user_id: str | None = None
    sender_display_name: str | None = None
    sender_role: str | None = None
    message_type: ChatMessageType = ChatMessageType.TEXT
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    reply_to_message_id: str | None = None
    deleted: bool = False
    created_at: datetime
    edited_at: datetime | None = None


class ChatChannelResponse(ApiModel):
    """Dữ liệu một kênh trò chuyện kèm trạng thái chưa đọc và tin gần nhất."""

    id: str
    organization_id: str
    channel_type: ChatChannelType
    department_id: str | None = None
    name: str
    description: str | None = None
    is_announcement_only: bool = False
    auto_post_meeting_summary: bool = True
    can_post: bool = True
    archived: bool = False
    member_count: int = 0
    unread_count: int = 0
    last_message: ChatMessageResponse | None = None
    created_at: datetime


class ChatChannelMemberResponse(ApiModel):
    """Thông tin thành viên đang thuộc kênh trò chuyện."""

    user_id: str
    display_name: str
    email: str
    role: UserRole
    department_id: str | None = None
    department_name: str | None = None
    voice_enrollment_completed: bool = False
    is_online: bool = False


class ChatMessagesPageResponse(ApiModel):
    """Trang tin nhắn phân trang theo con trỏ thời gian."""

    items: list[ChatMessageResponse] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool = False


class CreateChatMessageRequest(ApiModel):
    """Yêu cầu gửi tin nhắn mới vào kênh."""

    content: str = Field(min_length=1, max_length=4000)
    reply_to_message_id: str | None = None

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Nội dung tin nhắn không được để trống.")
        return cleaned


class UpdateChatChannelRequest(ApiModel):
    """Cấu hình kênh dành cho Quản trị viên doanh nghiệp."""

    description: str | None = Field(default=None, max_length=300)
    is_announcement_only: bool | None = None
    auto_post_meeting_summary: bool | None = None


class MarkChannelReadRequest(ApiModel):
    """Đánh dấu đã đọc đến tin nhắn cụ thể (hoặc tin mới nhất của kênh)."""

    last_read_message_id: str | None = None


class MarkChannelReadResponse(ApiModel):
    """Kết quả đánh dấu đã đọc kênh."""

    channel_id: str
    unread_count: int = 0
