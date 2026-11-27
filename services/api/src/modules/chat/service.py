"""Dịch vụ ứng dụng cho Trò chuyện nội bộ Doanh nghiệp & Phòng ban (Phase 1)."""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime
import inspect
import time
from typing import Any

from fastapi import HTTPException, status

from modules.chat.broker import ChatRealtimeBroker
from modules.chat.models import ChatChannelRecord, ChatMessageRecord
from modules.chat.schemas import (
    ChatChannelMemberResponse,
    ChatChannelResponse,
    ChatChannelType,
    ChatMessageResponse,
    ChatMessagesPageResponse,
    ChatMessageType,
    CreateChatMessageRequest,
    MarkChannelReadResponse,
    UpdateChatChannelRequest,
)
from modules.identity.schemas import UserResponse, UserRole

MAX_MESSAGES_PER_MINUTE = 30
DELETED_MESSAGE_PLACEHOLDER = "Tin nhắn đã được thu hồi."


async def _resolve(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class ChatApplicationService:
    """Điều phối nghiệp vụ chat, kiểm tra quyền theo doanh nghiệp/phòng ban và phát sự kiện realtime."""

    def __init__(
        self,
        repository: Any,
        identity_service: Any,
        broker: ChatRealtimeBroker,
    ) -> None:
        self.repository = repository
        self.identity_service = identity_service
        self.broker = broker
        self._rate_windows: dict[str, deque[float]] = {}

    @staticmethod
    def _is_org_admin(role: str | UserRole) -> bool:
        value = role.value if isinstance(role, UserRole) else str(role)
        return value in {"OWNER", "ADMIN"}

    def _can_access_channel(self, user: UserResponse, channel: ChatChannelRecord) -> bool:
        if channel.organization_id != user.organization_id:
            return False
        if channel.archived_at is not None and not self._is_org_admin(user.role):
            return False
        if channel.channel_type == "ORG_GENERAL":
            return True
        if channel.channel_type == "DEPARTMENT":
            if self._is_org_admin(user.role):
                return True
            return bool(user.department_id and channel.department_id == user.department_id)
        return False

    def _can_post_to_channel(self, user: UserResponse, channel: ChatChannelRecord) -> bool:
        if channel.archived_at is not None:
            return False
        if not self._can_access_channel(user, channel):
            return False
        if channel.is_announcement_only and not self._is_org_admin(user.role):
            return False
        return True

    def _serialize_message(self, record: ChatMessageRecord) -> ChatMessageResponse:
        is_deleted = record.deleted_at is not None
        return ChatMessageResponse(
            id=record.id,
            channel_id=record.channel_id,
            sender_user_id=record.sender_user_id,
            sender_display_name=record.sender_display_name,
            sender_role=record.sender_role,
            message_type=ChatMessageType(record.message_type),
            content=DELETED_MESSAGE_PLACEHOLDER if is_deleted else record.content,
            metadata={} if is_deleted else dict(record.metadata),
            reply_to_message_id=record.reply_to_message_id,
            deleted=is_deleted,
            created_at=record.created_at or datetime.now(UTC),
            edited_at=record.edited_at,
        )

    def _check_rate_limit(self, user_id: str) -> None:
        now = time.monotonic()
        window = self._rate_windows.setdefault(user_id, deque())
        while window and now - window[0] > 60.0:
            window.popleft()
        if len(window) >= MAX_MESSAGES_PER_MINUTE:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "CHAT_RATE_LIMITED",
                    "message": "Bạn đang gửi tin nhắn quá nhanh. Vui lòng thử lại sau ít giây.",
                },
            )
        window.append(now)

    async def _ensure_org_channels_exist(self, org_id: str) -> None:
        """Tự động bù kênh # Chung và kênh phòng ban cho các tổ chức cũ hoặc mới tạo trong bộ nhớ."""
        await _resolve(self.repository.ensure_org_general_channel(org_id))
        try:
            org = await self.identity_service.get_organization_detail(org_id)
        except Exception:
            return
        for dept in org.departments:
            await _resolve(self.repository.ensure_department_channel(org_id, dept.id, dept.name))

    async def _active_org_members(self, org_id: str) -> list[Any]:
        return await _resolve(self.identity_service.repository.list_members(org_id, status="ACTIVE"))

    def _channel_member_count(self, channel: ChatChannelRecord, active_members: list[Any]) -> int:
        if channel.channel_type == "ORG_GENERAL":
            return len(active_members)
        if channel.channel_type == "DEPARTMENT":
            return sum(
                1
                for m in active_members
                if m.department_id == channel.department_id or m.role in {"OWNER", "ADMIN"}
            )
        return 0

    async def get_allowed_channel_ids(self, user: UserResponse) -> set[str]:
        await self._ensure_org_channels_exist(user.organization_id)
        channels = await _resolve(
            self.repository.list_channels_for_org(
                user.organization_id, include_archived=self._is_org_admin(user.role)
            )
        )
        return {ch.id for ch in channels if self._can_access_channel(user, ch)}

    async def list_channels(self, user: UserResponse) -> list[ChatChannelResponse]:
        """Liệt kê tất cả kênh trò chuyện người dùng được quyền truy cập kèm unreadCount."""
        await self._ensure_org_channels_exist(user.organization_id)
        all_channels: list[ChatChannelRecord] = await _resolve(
            self.repository.list_channels_for_org(
                user.organization_id, include_archived=False
            )
        )
        allowed = [ch for ch in all_channels if self._can_access_channel(user, ch)]
        active_members = await self._active_org_members(user.organization_id)
        summaries = await _resolve(
            self.repository.get_channel_summaries(
                user.organization_id, user.id, [ch.id for ch in allowed]
            )
        )
        responses: list[ChatChannelResponse] = []
        for ch in allowed:
            unread_count, last_msg = summaries.get(ch.id, (0, None))
            responses.append(
                ChatChannelResponse(
                    id=ch.id,
                    organization_id=ch.organization_id,
                    channel_type=ChatChannelType(ch.channel_type),
                    department_id=ch.department_id,
                    name=ch.name,
                    description=ch.description,
                    is_announcement_only=ch.is_announcement_only,
                    auto_post_meeting_summary=ch.auto_post_meeting_summary,
                    can_post=self._can_post_to_channel(user, ch),
                    archived=ch.archived_at is not None,
                    member_count=self._channel_member_count(ch, active_members),
                    unread_count=unread_count,
                    last_message=self._serialize_message(last_msg) if last_msg is not None else None,
                    created_at=ch.created_at,
                )
            )
        return responses

    async def _require_channel_access(self, user: UserResponse, channel_id: str) -> ChatChannelRecord:
        channel = await _resolve(self.repository.get_channel(user.organization_id, channel_id))
        if channel is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "CHANNEL_NOT_FOUND", "message": "Không tìm thấy kênh trò chuyện."},
            )
        if not self._can_access_channel(user, channel):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "CHANNEL_ACCESS_DENIED",
                    "message": "Bạn không có quyền truy cập kênh phòng ban này.",
                },
            )
        return channel

    async def list_channel_members(
        self, user: UserResponse, channel_id: str
    ) -> list[ChatChannelMemberResponse]:
        channel = await self._require_channel_access(user, channel_id)
        active_members = await self._active_org_members(user.organization_id)
        matched = [
            m
            for m in active_members
            if channel.channel_type == "ORG_GENERAL"
            or (
                channel.channel_type == "DEPARTMENT"
                and (m.department_id == channel.department_id or m.role in {"OWNER", "ADMIN"})
            )
        ]
        matched.sort(
            key=lambda m: (
                0 if self.broker.is_user_online(m.id) else 1,
                0 if m.role in {"OWNER", "ADMIN"} else 1,
                m.display_name.lower(),
            )
        )
        return [
            ChatChannelMemberResponse(
                user_id=m.id,
                display_name=m.display_name,
                email=m.email,
                role=UserRole(m.role),
                department_id=m.department_id,
                department_name=m.department_name,
                voice_enrollment_completed=m.voice_enrollment_completed,
                is_online=self.broker.is_user_online(m.id),
            )
            for m in matched
        ]

    async def list_messages(
        self,
        user: UserResponse,
        channel_id: str,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int = 50,
        query: str | None = None,
    ) -> ChatMessagesPageResponse:
        await self._require_channel_access(user, channel_id)
        bounded_limit = max(1, min(100, limit))
        items, next_cursor, has_more = await _resolve(
            self.repository.list_messages(
                user.organization_id,
                channel_id,
                before=before,
                after=after,
                limit=bounded_limit,
                query=query,
            )
        )
        return ChatMessagesPageResponse(
            items=[self._serialize_message(item) for item in items],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def send_message(
        self,
        user: UserResponse,
        channel_id: str,
        request: CreateChatMessageRequest,
    ) -> ChatMessageResponse:
        channel = await self._require_channel_access(user, channel_id)
        if channel.archived_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CHANNEL_ARCHIVED",
                    "message": "Kênh phòng ban này đã được lưu trữ (chỉ đọc).",
                },
            )
        if channel.is_announcement_only and not self._is_org_admin(user.role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "CHANNEL_ANNOUNCEMENT_ONLY",
                    "message": "Chỉ quản trị viên doanh nghiệp mới được gửi tin nhắn trong kênh này.",
                },
            )
        self._check_rate_limit(user.id)
        if request.reply_to_message_id:
            parent = await _resolve(
                self.repository.get_message(user.organization_id, channel_id, request.reply_to_message_id)
            )
            if parent is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"code": "REPLY_TARGET_NOT_FOUND", "message": "Không tìm thấy tin nhắn được trả lời."},
                )
        record: ChatMessageRecord = await _resolve(
            self.repository.create_message(
                user.organization_id,
                channel_id,
                sender_user_id=user.id,
                sender_display_name=user.display_name,
                sender_role=user.role.value,
                message_type=ChatMessageType.TEXT.value,
                content=request.content,
                reply_to_message_id=request.reply_to_message_id,
            )
        )
        await _resolve(self.repository.mark_read(channel_id, user.id, last_read_message_id=record.id))
        serialized = self._serialize_message(record)
        await self.broker.publish_channel_event(
            channel_id,
            "message.created",
            {"channelId": channel_id, "message": serialized.model_dump(by_alias=True, mode="json")},
        )
        return serialized

    async def delete_message(
        self, user: UserResponse, channel_id: str, message_id: str
    ) -> ChatMessageResponse:
        await self._require_channel_access(user, channel_id)
        existing = await _resolve(self.repository.get_message(user.organization_id, channel_id, message_id))
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MESSAGE_NOT_FOUND", "message": "Không tìm thấy tin nhắn."},
            )
        if existing.sender_user_id != user.id and not self._is_org_admin(user.role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "MESSAGE_DELETE_FORBIDDEN",
                    "message": "Bạn chỉ có thể thu hồi tin nhắn của chính mình.",
                },
            )
        updated = await _resolve(
            self.repository.soft_delete_message(
                user.organization_id, channel_id, message_id, actor_user_id=user.id
            )
        )
        assert updated is not None
        serialized = self._serialize_message(updated)
        await self.broker.publish_channel_event(
            channel_id,
            "message.deleted",
            {
                "channelId": channel_id,
                "messageId": message_id,
                "message": serialized.model_dump(by_alias=True, mode="json"),
            },
        )
        return serialized

    async def update_channel(
        self,
        admin: UserResponse,
        channel_id: str,
        request: UpdateChatChannelRequest,
    ) -> ChatChannelResponse:
        if not self._is_org_admin(admin.role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ORG_ADMIN_REQUIRED", "message": "Chỉ quản trị viên mới được cấu hình kênh."},
            )
        fields_set = request.model_fields_set
        updated = await _resolve(
            self.repository.update_channel(
                admin.organization_id,
                channel_id,
                description_provided="description" in fields_set,
                description=request.description,
                is_announcement_only=request.is_announcement_only,
                auto_post_meeting_summary=request.auto_post_meeting_summary,
                actor_user_id=admin.id,
            )
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "CHANNEL_NOT_FOUND", "message": "Không tìm thấy kênh trò chuyện."},
            )
        active_members = await self._active_org_members(admin.organization_id)
        summaries = await _resolve(
            self.repository.get_channel_summaries(admin.organization_id, admin.id, [updated.id])
        )
        unread_count, last_msg = summaries.get(updated.id, (0, None))
        response = ChatChannelResponse(
            id=updated.id,
            organization_id=updated.organization_id,
            channel_type=ChatChannelType(updated.channel_type),
            department_id=updated.department_id,
            name=updated.name,
            description=updated.description,
            is_announcement_only=updated.is_announcement_only,
            auto_post_meeting_summary=updated.auto_post_meeting_summary,
            can_post=self._can_post_to_channel(admin, updated),
            archived=updated.archived_at is not None,
            member_count=self._channel_member_count(updated, active_members),
            unread_count=unread_count,
            last_message=self._serialize_message(last_msg) if last_msg is not None else None,
            created_at=updated.created_at,
        )
        await self.broker.publish_channel_event(
            updated.id,
            "channel.updated",
            {"channel": response.model_dump(by_alias=True, mode="json")},
        )
        return response

    async def mark_read(
        self,
        user: UserResponse,
        channel_id: str,
        *,
        last_read_message_id: str | None = None,
    ) -> MarkChannelReadResponse:
        await self._require_channel_access(user, channel_id)
        await _resolve(
            self.repository.mark_read(channel_id, user.id, last_read_message_id=last_read_message_id)
        )
        return MarkChannelReadResponse(channel_id=channel_id, unread_count=0)

    # ── Lifecycle hooks đồng bộ tự động với Tổ chức / Phòng ban / Nhân sự ─────────

    async def _post_system_message(self, org_id: str, channel_id: str, content: str) -> None:
        record = await _resolve(
            self.repository.create_message(
                org_id,
                channel_id,
                sender_user_id=None,
                sender_display_name="Hệ thống",
                sender_role=None,
                message_type=ChatMessageType.SYSTEM.value,
                content=content,
            )
        )
        serialized = self._serialize_message(record)
        await self.broker.publish_channel_event(
            channel_id,
            "message.created",
            {"channelId": channel_id, "message": serialized.model_dump(by_alias=True, mode="json")},
        )

    async def on_organization_created(
        self, org_id: str, *, created_by: str | None = None
    ) -> None:
        await _resolve(self.repository.ensure_org_general_channel(org_id, created_by=created_by))
        org = await self.identity_service.get_organization_detail(org_id)
        for dept in org.departments:
            await _resolve(
                self.repository.ensure_department_channel(
                    org_id, dept.id, dept.name, created_by=created_by
                )
            )

    async def on_department_created(
        self, org_id: str, department_id: str, name: str, *, created_by: str | None = None
    ) -> None:
        ch = await _resolve(
            self.repository.ensure_department_channel(
                org_id, department_id, name, created_by=created_by
            )
        )
        # Cập nhật subscription WS cho các Admin đang online để thấy ngay kênh phòng ban mới
        active_members = await self._active_org_members(org_id)
        for member in active_members:
            if member.role in {"OWNER", "ADMIN"} and self.broker.is_user_online(member.id):
                profile = await self.identity_service.get_user_profile(member.id)
                ids = await self.get_allowed_channel_ids(profile)
                await self.broker.update_user_channels(member.id, ids)
        await self._post_system_message(org_id, ch.id, f"Nhóm trò chuyện phòng {name} đã được khởi tạo.")

    async def on_department_updated(self, org_id: str, department_id: str, name: str) -> None:
        ch = await _resolve(self.repository.rename_department_channel(org_id, department_id, name))
        if ch is not None:
            await self.broker.publish_channel_event(
                ch.id,
                "channel.updated",
                {"channelId": ch.id, "name": ch.name},
            )

    async def on_department_deleted(self, org_id: str, department_id: str) -> None:
        ch = await _resolve(self.repository.archive_department_channel(org_id, department_id))
        if ch is not None:
            await self.broker.publish_channel_event(
                ch.id,
                "channel.updated",
                {"channelId": ch.id, "archived": True},
            )

    async def on_member_approved(
        self,
        org_id: str,
        *,
        user_id: str,
        display_name: str,
        department_id: str | None,
        department_name: str | None,
    ) -> None:
        general = await _resolve(self.repository.ensure_org_general_channel(org_id))
        if department_id and department_name:
            dept_ch = await _resolve(
                self.repository.ensure_department_channel(org_id, department_id, department_name)
            )
            await self._post_system_message(
                org_id, dept_ch.id, f"{display_name} đã tham gia phòng {department_name}."
            )
        await self._post_system_message(
            org_id, general.id, f"{display_name} đã tham gia doanh nghiệp."
        )

    async def on_member_updated(
        self,
        org_id: str,
        *,
        user_id: str,
        display_name: str,
        previous_department_id: str | None,
        new_department_id: str | None,
        new_department_name: str | None,
    ) -> None:
        if new_department_id and new_department_name and new_department_id != previous_department_id:
            dept_ch = await _resolve(
                self.repository.ensure_department_channel(org_id, new_department_id, new_department_name)
            )
            await self._post_system_message(
                org_id, dept_ch.id, f"{display_name} đã chuyển sang phòng {new_department_name}."
            )
        if self.broker.is_user_online(user_id):
            profile = await self.identity_service.get_user_profile(user_id)
            allowed_ids = await self.get_allowed_channel_ids(profile)
            await self.broker.update_user_channels(user_id, allowed_ids)

    async def on_member_removed(self, user_id: str) -> None:
        await self.broker.revoke_user(user_id, reason="ACCOUNT_REMOVED")
