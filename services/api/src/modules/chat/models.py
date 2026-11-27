"""Mô hình miền nội bộ cho kênh trò chuyện và tin nhắn doanh nghiệp."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class ChatChannelRecord:
    """Biểu diễn một kênh trò chuyện thuộc doanh nghiệp/phòng ban."""

    id: str
    organization_id: str
    channel_type: str  # ORG_GENERAL | DEPARTMENT | CUSTOM_GROUP | DIRECT
    department_id: str | None
    name: str
    description: str | None
    is_announcement_only: bool
    auto_post_meeting_summary: bool
    created_by: str | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class ChatMessageRecord:
    """Biểu diễn một tin nhắn trong kênh trò chuyện."""

    id: str
    channel_id: str
    organization_id: str
    sender_user_id: str | None
    sender_display_name: str | None
    sender_role: str | None
    message_type: str  # TEXT | SYSTEM | MEETING_CARD | AI_ANSWER | UTTERANCE_QUOTE | ACTION_ITEM_CARD
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    reply_to_message_id: str | None = None
    edited_at: datetime | None = None
    deleted_at: datetime | None = None
    deleted_by: str | None = None
    created_at: datetime | None = None
