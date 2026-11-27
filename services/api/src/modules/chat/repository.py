"""Bộ lưu trữ kênh trò chuyện và tin nhắn (InMemory cho unit test và PostgreSQL cho runtime)."""

from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from modules.chat.models import ChatChannelRecord, ChatMessageRecord


def _parse_cursor(cursor: str | None) -> tuple[datetime, str] | None:
    if not cursor or "|" not in cursor:
        return None
    raw_ts, raw_id = cursor.split("|", 1)
    try:
        return datetime.fromisoformat(raw_ts), raw_id
    except ValueError:
        return None


def _format_cursor(created_at: datetime, message_id: str) -> str:
    return f"{created_at.isoformat()}|{message_id}"


class InMemoryChatRepository:
    """Kho lưu trữ chat trong bộ nhớ cho môi trường phát triển/kiểm thử không dùng PostgreSQL."""

    def __init__(self) -> None:
        self._channels: dict[str, ChatChannelRecord] = {}
        self._messages: dict[str, list[ChatMessageRecord]] = {}
        self._read_states: dict[tuple[str, str], tuple[str | None, datetime]] = {}

    async def initialize(self) -> None:
        return None

    def ensure_org_general_channel(self, org_id: str, *, created_by: str | None = None) -> ChatChannelRecord:
        existing = next(
            (
                ch
                for ch in self._channels.values()
                if ch.organization_id == org_id
                and ch.channel_type == "ORG_GENERAL"
                and ch.archived_at is None
            ),
            None,
        )
        if existing is not None:
            return existing
        now = datetime.now(UTC)
        channel = ChatChannelRecord(
            id=str(uuid4()),
            organization_id=org_id,
            channel_type="ORG_GENERAL",
            department_id=None,
            name="Chung",
            description="Kênh thông báo chung của toàn doanh nghiệp",
            is_announcement_only=True,
            auto_post_meeting_summary=True,
            created_by=created_by,
            archived_at=None,
            created_at=now,
            updated_at=now,
        )
        self._channels[channel.id] = channel
        self._messages.setdefault(channel.id, [])
        return channel

    def ensure_department_channel(
        self,
        org_id: str,
        department_id: str,
        name: str,
        *,
        created_by: str | None = None,
    ) -> ChatChannelRecord:
        existing = next(
            (
                ch
                for ch in self._channels.values()
                if ch.organization_id == org_id
                and ch.channel_type == "DEPARTMENT"
                and ch.department_id == department_id
                and ch.archived_at is None
            ),
            None,
        )
        if existing is not None:
            return existing
        now = datetime.now(UTC)
        channel = ChatChannelRecord(
            id=str(uuid4()),
            organization_id=org_id,
            channel_type="DEPARTMENT",
            department_id=department_id,
            name=name,
            description=f"Kênh trao đổi nội bộ phòng {name}",
            is_announcement_only=False,
            auto_post_meeting_summary=True,
            created_by=created_by,
            archived_at=None,
            created_at=now,
            updated_at=now,
        )
        self._channels[channel.id] = channel
        self._messages.setdefault(channel.id, [])
        return channel

    def rename_department_channel(
        self, org_id: str, department_id: str, name: str
    ) -> ChatChannelRecord | None:
        channel = next(
            (
                ch
                for ch in self._channels.values()
                if ch.organization_id == org_id
                and ch.channel_type == "DEPARTMENT"
                and ch.department_id == department_id
                and ch.archived_at is None
            ),
            None,
        )
        if channel is None:
            return None
        channel.name = name
        channel.updated_at = datetime.now(UTC)
        return channel

    def archive_department_channel(self, org_id: str, department_id: str) -> ChatChannelRecord | None:
        channel = next(
            (
                ch
                for ch in self._channels.values()
                if ch.organization_id == org_id
                and ch.channel_type == "DEPARTMENT"
                and ch.department_id == department_id
                and ch.archived_at is None
            ),
            None,
        )
        if channel is None:
            return None
        now = datetime.now(UTC)
        channel.archived_at = now
        channel.updated_at = now
        return channel

    def list_channels_for_org(
        self, org_id: str, *, include_archived: bool = False
    ) -> list[ChatChannelRecord]:
        items = [
            ch
            for ch in self._channels.values()
            if ch.organization_id == org_id and (include_archived or ch.archived_at is None)
        ]
        items.sort(
            key=lambda ch: (
                0 if ch.channel_type == "ORG_GENERAL" else 1,
                ch.name.lower(),
                ch.created_at,
            )
        )
        return items

    def get_channel(self, org_id: str, channel_id: str) -> ChatChannelRecord | None:
        ch = self._channels.get(channel_id)
        if ch is None or ch.organization_id != org_id:
            return None
        return ch

    def update_channel(
        self,
        org_id: str,
        channel_id: str,
        *,
        description_provided: bool,
        description: str | None,
        is_announcement_only: bool | None,
        auto_post_meeting_summary: bool | None,
        actor_user_id: str,
    ) -> ChatChannelRecord | None:
        ch = self.get_channel(org_id, channel_id)
        if ch is None:
            return None
        if description_provided:
            ch.description = description
        if is_announcement_only is not None:
            ch.is_announcement_only = is_announcement_only
        if auto_post_meeting_summary is not None:
            ch.auto_post_meeting_summary = auto_post_meeting_summary
        ch.updated_at = datetime.now(UTC)
        return ch

    def create_message(
        self,
        org_id: str,
        channel_id: str,
        *,
        sender_user_id: str | None,
        sender_display_name: str | None,
        sender_role: str | None,
        message_type: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        reply_to_message_id: str | None = None,
    ) -> ChatMessageRecord:
        now = datetime.now(UTC)
        msg = ChatMessageRecord(
            id=str(uuid4()),
            channel_id=channel_id,
            organization_id=org_id,
            sender_user_id=sender_user_id,
            sender_display_name=sender_display_name,
            sender_role=sender_role,
            message_type=message_type,
            content=content,
            metadata=dict(metadata or {}),
            reply_to_message_id=reply_to_message_id,
            created_at=now,
        )
        self._messages.setdefault(channel_id, []).append(msg)
        return msg

    def get_message(self, org_id: str, channel_id: str, message_id: str) -> ChatMessageRecord | None:
        for msg in self._messages.get(channel_id, []):
            if msg.id == message_id and msg.organization_id == org_id:
                return msg
        return None

    def soft_delete_message(
        self,
        org_id: str,
        channel_id: str,
        message_id: str,
        *,
        actor_user_id: str,
    ) -> ChatMessageRecord | None:
        msg = self.get_message(org_id, channel_id, message_id)
        if msg is None:
            return None
        msg.deleted_at = datetime.now(UTC)
        msg.deleted_by = actor_user_id
        return msg

    def list_messages(
        self,
        org_id: str,
        channel_id: str,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int = 50,
        query: str | None = None,
    ) -> tuple[list[ChatMessageRecord], str | None, bool]:
        rows = [
            msg
            for msg in self._messages.get(channel_id, [])
            if msg.organization_id == org_id
        ]
        if query:
            needle = query.strip().lower()
            rows = [
                msg
                for msg in rows
                if msg.deleted_at is None and needle in msg.content.lower()
            ]
        # Sắp xếp mới nhất -> cũ nhất để cắt cursor, sau đó đảo lại thành cũ -> mới cho UI
        rows.sort(key=lambda m: (m.created_at or datetime.min.replace(tzinfo=UTC), m.id), reverse=True)
        parsed_before = _parse_cursor(before)
        if parsed_before is not None:
            b_ts, b_id = parsed_before
            rows = [
                m
                for m in rows
                if ((m.created_at or datetime.min.replace(tzinfo=UTC)), m.id) < (b_ts, b_id)
            ]
        parsed_after = _parse_cursor(after)
        if parsed_after is not None:
            a_ts, a_id = parsed_after
            rows = [
                m
                for m in rows
                if ((m.created_at or datetime.min.replace(tzinfo=UTC)), m.id) > (a_ts, a_id)
            ]
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _format_cursor(page[-1].created_at or datetime.now(UTC), page[-1].id)
            if has_more and page
            else None
        )
        page.reverse()
        return page, next_cursor, has_more

    def mark_read(self, channel_id: str, user_id: str, *, last_read_message_id: str | None) -> None:
        now = datetime.now(UTC)
        msgs = self._messages.get(channel_id, [])
        if last_read_message_id:
            target = next((m for m in msgs if m.id == last_read_message_id), None)
            ts = (target.created_at if target and target.created_at else now)
            self._read_states[(channel_id, user_id)] = (last_read_message_id, ts)
        elif msgs:
            latest = msgs[-1]
            self._read_states[(channel_id, user_id)] = (latest.id, latest.created_at or now)
        else:
            self._read_states[(channel_id, user_id)] = (None, now)

    def get_channel_summaries(
        self, org_id: str, user_id: str, channel_ids: list[str]
    ) -> dict[str, tuple[int, ChatMessageRecord | None]]:
        summaries: dict[str, tuple[int, ChatMessageRecord | None]] = {}
        for cid in channel_ids:
            msgs = [m for m in self._messages.get(cid, []) if m.organization_id == org_id]
            last_msg = msgs[-1] if msgs else None
            read_state = self._read_states.get((cid, user_id))
            if read_state is None:
                unread = sum(
                    1
                    for m in msgs
                    if m.deleted_at is None
                    and m.sender_user_id != user_id
                    and m.message_type != "SYSTEM"
                )
            else:
                last_read_id, last_read_at = read_state
                unread = sum(
                    1
                    for m in msgs
                    if m.deleted_at is None
                    and m.sender_user_id != user_id
                    and m.message_type != "SYSTEM"
                    and m.id != last_read_id
                    and (m.created_at or datetime.min.replace(tzinfo=UTC)) > last_read_at
                )
            summaries[cid] = (unread, last_msg)
        return summaries


class PostgresChatRepository:
    """Adapter PostgreSQL bất đồng bộ cho kênh trò chuyện và tin nhắn doanh nghiệp."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def initialize(self) -> None:
        """Đảm bảo bảng chat và kênh mặc định cho các doanh nghiệp/phòng ban hiện có luôn sẵn sàng."""
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS chat_channels ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "channel_type TEXT NOT NULL CHECK (channel_type IN ('ORG_GENERAL', 'DEPARTMENT', 'CUSTOM_GROUP', 'DIRECT')), "
                    "department_id UUID REFERENCES departments(id) ON DELETE SET NULL, "
                    "name TEXT NOT NULL, "
                    "description TEXT, "
                    "is_announcement_only BOOLEAN NOT NULL DEFAULT FALSE, "
                    "auto_post_meeting_summary BOOLEAN NOT NULL DEFAULT TRUE, "
                    "created_by UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "archived_at TIMESTAMPTZ, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now());"
                )
            )
            await connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_org_general "
                    "ON chat_channels (organization_id) "
                    "WHERE channel_type = 'ORG_GENERAL' AND archived_at IS NULL;"
                )
            )
            await connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_department "
                    "ON chat_channels (department_id) "
                    "WHERE channel_type = 'DEPARTMENT' AND department_id IS NOT NULL AND archived_at IS NULL;"
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chat_channels_org_active "
                    "ON chat_channels (organization_id, channel_type) "
                    "WHERE archived_at IS NULL;"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS chat_messages ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE, "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "sender_user_id UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "message_type TEXT NOT NULL DEFAULT 'TEXT' "
                    "CHECK (message_type IN ('TEXT', 'SYSTEM', 'MEETING_CARD', 'AI_ANSWER', 'UTTERANCE_QUOTE', 'ACTION_ITEM_CARD')), "
                    "content TEXT NOT NULL, "
                    "metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb, "
                    "reply_to_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL, "
                    "edited_at TIMESTAMPTZ, "
                    "deleted_at TIMESTAMPTZ, "
                    "deleted_by UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now());"
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chat_messages_channel_timeline "
                    "ON chat_messages (channel_id, created_at DESC, id DESC);"
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chat_messages_org_created "
                    "ON chat_messages (organization_id, created_at DESC);"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS chat_read_states ("
                    "channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE, "
                    "user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                    "last_read_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL, "
                    "last_read_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "PRIMARY KEY (channel_id, user_id));"
                )
            )
            # Backfill idempotent cho doanh nghiệp & phòng ban cũ
            await connection.execute(
                text(
                    "INSERT INTO chat_channels (organization_id, channel_type, name, description, is_announcement_only) "
                    "SELECT o.id, 'ORG_GENERAL', 'Chung', 'Kênh thông báo chung của toàn doanh nghiệp', TRUE "
                    "FROM organizations o "
                    "WHERE NOT EXISTS ("
                    "  SELECT 1 FROM chat_channels c "
                    "  WHERE c.organization_id = o.id AND c.channel_type = 'ORG_GENERAL' AND c.archived_at IS NULL"
                    ");"
                )
            )
            await connection.execute(
                text(
                    "INSERT INTO chat_channels (organization_id, channel_type, department_id, name, description, is_announcement_only) "
                    "SELECT d.organization_id, 'DEPARTMENT', d.id, d.name, 'Kênh trao đổi nội bộ phòng ' || d.name, FALSE "
                    "FROM departments d "
                    "WHERE NOT EXISTS ("
                    "  SELECT 1 FROM chat_channels c "
                    "  WHERE c.department_id = d.id AND c.channel_type = 'DEPARTMENT' AND c.archived_at IS NULL"
                    ");"
                )
            )

    @staticmethod
    def _row_to_channel(row: Any) -> ChatChannelRecord:
        return ChatChannelRecord(
            id=str(row["id"]),
            organization_id=str(row["organization_id"]),
            channel_type=str(row["channel_type"]),
            department_id=str(row["department_id"]) if row["department_id"] else None,
            name=str(row["name"]),
            description=str(row["description"]) if row["description"] is not None else None,
            is_announcement_only=bool(row["is_announcement_only"]),
            auto_post_meeting_summary=bool(row["auto_post_meeting_summary"]),
            created_by=str(row["created_by"]) if row["created_by"] else None,
            archived_at=row["archived_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_message(row: Any) -> ChatMessageRecord:
        raw_meta = row["metadata_json"]
        if isinstance(raw_meta, str):
            meta = json.loads(raw_meta)
        elif isinstance(raw_meta, dict):
            meta = dict(raw_meta)
        else:
            meta = {}
        return ChatMessageRecord(
            id=str(row["id"]),
            channel_id=str(row["channel_id"]),
            organization_id=str(row["organization_id"]),
            sender_user_id=str(row["sender_user_id"]) if row["sender_user_id"] else None,
            sender_display_name=str(row["sender_display_name"]) if row.get("sender_display_name") else None,
            sender_role=str(row["sender_role"]) if row.get("sender_role") else None,
            message_type=str(row["message_type"]),
            content=str(row["content"]),
            metadata=meta,
            reply_to_message_id=str(row["reply_to_message_id"]) if row["reply_to_message_id"] else None,
            edited_at=row["edited_at"],
            deleted_at=row["deleted_at"],
            deleted_by=str(row["deleted_by"]) if row["deleted_by"] else None,
            created_at=row["created_at"],
        )

    async def ensure_org_general_channel(
        self, org_id: str, *, created_by: str | None = None
    ) -> ChatChannelRecord:
        async with self.engine.begin() as connection:
            existing = (
                await connection.execute(
                    text(
                        "SELECT * FROM chat_channels "
                        "WHERE organization_id = :org_id AND channel_type = 'ORG_GENERAL' AND archived_at IS NULL "
                        "LIMIT 1"
                    ),
                    {"org_id": UUID(org_id)},
                )
            ).mappings().one_or_none()
            if existing is not None:
                return self._row_to_channel(existing)
            row = (
                await connection.execute(
                    text(
                        "INSERT INTO chat_channels "
                        "(organization_id, channel_type, name, description, is_announcement_only, created_by) "
                        "VALUES (:org_id, 'ORG_GENERAL', 'Chung', 'Kênh thông báo chung của toàn doanh nghiệp', TRUE, :created_by) "
                        "RETURNING *"
                    ),
                    {"org_id": UUID(org_id), "created_by": UUID(created_by) if created_by else None},
                )
            ).mappings().one()
            return self._row_to_channel(row)

    async def ensure_department_channel(
        self,
        org_id: str,
        department_id: str,
        name: str,
        *,
        created_by: str | None = None,
    ) -> ChatChannelRecord:
        async with self.engine.begin() as connection:
            existing = (
                await connection.execute(
                    text(
                        "SELECT * FROM chat_channels "
                        "WHERE organization_id = :org_id AND channel_type = 'DEPARTMENT' "
                        "AND department_id = :dept_id AND archived_at IS NULL LIMIT 1"
                    ),
                    {"org_id": UUID(org_id), "dept_id": UUID(department_id)},
                )
            ).mappings().one_or_none()
            if existing is not None:
                return self._row_to_channel(existing)
            row = (
                await connection.execute(
                    text(
                        "INSERT INTO chat_channels "
                        "(organization_id, channel_type, department_id, name, description, is_announcement_only, created_by) "
                        "VALUES (:org_id, 'DEPARTMENT', :dept_id, :name, :desc, FALSE, :created_by) "
                        "RETURNING *"
                    ),
                    {
                        "org_id": UUID(org_id),
                        "dept_id": UUID(department_id),
                        "name": name,
                        "desc": f"Kênh trao đổi nội bộ phòng {name}",
                        "created_by": UUID(created_by) if created_by else None,
                    },
                )
            ).mappings().one()
            return self._row_to_channel(row)

    async def rename_department_channel(
        self, org_id: str, department_id: str, name: str
    ) -> ChatChannelRecord | None:
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "UPDATE chat_channels SET name = :name, updated_at = now() "
                        "WHERE organization_id = :org_id AND channel_type = 'DEPARTMENT' "
                        "AND department_id = :dept_id AND archived_at IS NULL "
                        "RETURNING *"
                    ),
                    {"org_id": UUID(org_id), "dept_id": UUID(department_id), "name": name},
                )
            ).mappings().one_or_none()
            return self._row_to_channel(row) if row is not None else None

    async def archive_department_channel(
        self, org_id: str, department_id: str
    ) -> ChatChannelRecord | None:
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "UPDATE chat_channels SET archived_at = now(), updated_at = now() "
                        "WHERE organization_id = :org_id AND channel_type = 'DEPARTMENT' "
                        "AND department_id = :dept_id AND archived_at IS NULL "
                        "RETURNING *"
                    ),
                    {"org_id": UUID(org_id), "dept_id": UUID(department_id)},
                )
            ).mappings().one_or_none()
            return self._row_to_channel(row) if row is not None else None

    async def list_channels_for_org(
        self, org_id: str, *, include_archived: bool = False
    ) -> list[ChatChannelRecord]:
        clause = "" if include_archived else "AND archived_at IS NULL "
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT * FROM chat_channels "
                        f"WHERE organization_id = :org_id {clause}"
                        "ORDER BY CASE WHEN channel_type = 'ORG_GENERAL' THEN 0 ELSE 1 END, lower(name) ASC, created_at ASC"
                    ),
                    {"org_id": UUID(org_id)},
                )
            ).mappings().all()
            return [self._row_to_channel(row) for row in rows]

    async def get_channel(self, org_id: str, channel_id: str) -> ChatChannelRecord | None:
        try:
            cid = UUID(channel_id)
        except ValueError:
            return None
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT * FROM chat_channels "
                        "WHERE id = :cid AND organization_id = :org_id LIMIT 1"
                    ),
                    {"cid": cid, "org_id": UUID(org_id)},
                )
            ).mappings().one_or_none()
            return self._row_to_channel(row) if row is not None else None

    async def update_channel(
        self,
        org_id: str,
        channel_id: str,
        *,
        description_provided: bool,
        description: str | None,
        is_announcement_only: bool | None,
        auto_post_meeting_summary: bool | None,
        actor_user_id: str,
    ) -> ChatChannelRecord | None:
        try:
            cid = UUID(channel_id)
        except ValueError:
            return None
        updates = ["updated_at = now()"]
        params: dict[str, object] = {"cid": cid, "org_id": UUID(org_id)}
        if description_provided:
            updates.append("description = :desc")
            params["desc"] = description
        if is_announcement_only is not None:
            updates.append("is_announcement_only = :ann")
            params["ann"] = is_announcement_only
        if auto_post_meeting_summary is not None:
            updates.append("auto_post_meeting_summary = :auto_post")
            params["auto_post"] = auto_post_meeting_summary
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        f"UPDATE chat_channels SET {', '.join(updates)} "
                        "WHERE id = :cid AND organization_id = :org_id RETURNING *"
                    ),
                    params,
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            await connection.execute(
                text(
                    "INSERT INTO audit_events (organization_id, actor_user_id, event_type, payload) "
                    "VALUES (:org_id, :actor_id, 'CHAT_CHANNEL_UPDATED', CAST(:payload AS jsonb))"
                ),
                {
                    "org_id": UUID(org_id),
                    "actor_id": UUID(actor_user_id),
                    "payload": json.dumps(
                        {
                            "channelId": channel_id,
                            "isAnnouncementOnly": bool(row["is_announcement_only"]),
                            "autoPostMeetingSummary": bool(row["auto_post_meeting_summary"]),
                        }
                    ),
                },
            )
            return self._row_to_channel(row)

    _MSG_SELECT = (
        "SELECT m.*, u.display_name AS sender_display_name, om.role AS sender_role "
        "FROM chat_messages m "
        "LEFT JOIN users u ON u.id = m.sender_user_id "
        "LEFT JOIN organization_memberships om "
        "  ON om.user_id = m.sender_user_id AND om.organization_id = m.organization_id "
    )

    async def create_message(
        self,
        org_id: str,
        channel_id: str,
        *,
        sender_user_id: str | None,
        sender_display_name: str | None,
        sender_role: str | None,
        message_type: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        reply_to_message_id: str | None = None,
    ) -> ChatMessageRecord:
        async with self.engine.begin() as connection:
            inserted_id = (
                await connection.execute(
                    text(
                        "INSERT INTO chat_messages "
                        "(channel_id, organization_id, sender_user_id, message_type, content, metadata_json, reply_to_message_id) "
                        "VALUES (:cid, :org_id, :uid, :mtype, :content, CAST(:meta AS jsonb), :reply_id) "
                        "RETURNING id"
                    ),
                    {
                        "cid": UUID(channel_id),
                        "org_id": UUID(org_id),
                        "uid": UUID(sender_user_id) if sender_user_id else None,
                        "mtype": message_type,
                        "content": content,
                        "meta": json.dumps(metadata or {}),
                        "reply_id": UUID(reply_to_message_id) if reply_to_message_id else None,
                    },
                )
            ).scalar_one()
            row = (
                await connection.execute(
                    text(self._MSG_SELECT + "WHERE m.id = :mid LIMIT 1"),
                    {"mid": inserted_id},
                )
            ).mappings().one()
            record = self._row_to_message(row)
            if not record.sender_display_name and sender_display_name:
                record.sender_display_name = sender_display_name
            if not record.sender_role and sender_role:
                record.sender_role = sender_role
            return record

    async def get_message(
        self, org_id: str, channel_id: str, message_id: str
    ) -> ChatMessageRecord | None:
        try:
            mid = UUID(message_id)
            cid = UUID(channel_id)
        except ValueError:
            return None
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        self._MSG_SELECT
                        + "WHERE m.id = :mid AND m.channel_id = :cid AND m.organization_id = :org_id LIMIT 1"
                    ),
                    {"mid": mid, "cid": cid, "org_id": UUID(org_id)},
                )
            ).mappings().one_or_none()
            return self._row_to_message(row) if row is not None else None

    async def soft_delete_message(
        self,
        org_id: str,
        channel_id: str,
        message_id: str,
        *,
        actor_user_id: str,
    ) -> ChatMessageRecord | None:
        try:
            mid = UUID(message_id)
            cid = UUID(channel_id)
        except ValueError:
            return None
        async with self.engine.begin() as connection:
            updated = (
                await connection.execute(
                    text(
                        "UPDATE chat_messages SET deleted_at = now(), deleted_by = :actor_id "
                        "WHERE id = :mid AND channel_id = :cid AND organization_id = :org_id "
                        "RETURNING id"
                    ),
                    {
                        "mid": mid,
                        "cid": cid,
                        "org_id": UUID(org_id),
                        "actor_id": UUID(actor_user_id),
                    },
                )
            ).scalar_one_or_none()
            if updated is None:
                return None
            await connection.execute(
                text(
                    "INSERT INTO audit_events (organization_id, actor_user_id, event_type, payload) "
                    "VALUES (:org_id, :actor_id, 'CHAT_MESSAGE_DELETED', CAST(:payload AS jsonb))"
                ),
                {
                    "org_id": UUID(org_id),
                    "actor_id": UUID(actor_user_id),
                    "payload": json.dumps({"channelId": channel_id, "messageId": message_id}),
                },
            )
            row = (
                await connection.execute(
                    text(self._MSG_SELECT + "WHERE m.id = :mid LIMIT 1"),
                    {"mid": mid},
                )
            ).mappings().one()
            return self._row_to_message(row)

    async def list_messages(
        self,
        org_id: str,
        channel_id: str,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int = 50,
        query: str | None = None,
    ) -> tuple[list[ChatMessageRecord], str | None, bool]:
        conditions = ["m.channel_id = :cid", "m.organization_id = :org_id"]
        params: dict[str, object] = {
            "cid": UUID(channel_id),
            "org_id": UUID(org_id),
            "fetch_limit": limit + 1,
        }
        if query and query.strip():
            conditions.append("m.deleted_at IS NULL AND m.content ILIKE :q")
            params["q"] = f"%{query.strip()}%"
        parsed_before = _parse_cursor(before)
        if parsed_before is not None:
            b_ts, b_id = parsed_before
            conditions.append("(m.created_at, m.id) < (:b_ts, :b_id)")
            params["b_ts"] = b_ts
            params["b_id"] = UUID(b_id)
        parsed_after = _parse_cursor(after)
        if parsed_after is not None:
            a_ts, a_id = parsed_after
            conditions.append("(m.created_at, m.id) > (:a_ts, :a_id)")
            params["a_ts"] = a_ts
            params["a_id"] = UUID(a_id)

        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        self._MSG_SELECT
                        + f"WHERE {' AND '.join(conditions)} "
                        "ORDER BY m.created_at DESC, m.id DESC "
                        "LIMIT :fetch_limit"
                    ),
                    params,
                )
            ).mappings().all()
        has_more = len(rows) > limit
        page = [self._row_to_message(row) for row in rows[:limit]]
        next_cursor = (
            _format_cursor(page[-1].created_at or datetime.now(UTC), page[-1].id)
            if has_more and page
            else None
        )
        page.reverse()
        return page, next_cursor, has_more

    async def mark_read(
        self, channel_id: str, user_id: str, *, last_read_message_id: str | None
    ) -> None:
        async with self.engine.begin() as connection:
            msg_uuid: UUID | None = None
            read_at: datetime | None = None
            if last_read_message_id:
                try:
                    msg_uuid = UUID(last_read_message_id)
                except ValueError:
                    msg_uuid = None
            if msg_uuid is not None:
                read_at = (
                    await connection.execute(
                        text(
                            "SELECT created_at FROM chat_messages "
                            "WHERE id = :mid AND channel_id = :cid LIMIT 1"
                        ),
                        {"mid": msg_uuid, "cid": UUID(channel_id)},
                    )
                ).scalar_one_or_none()
            if read_at is None:
                latest = (
                    await connection.execute(
                        text(
                            "SELECT id, created_at FROM chat_messages "
                            "WHERE channel_id = :cid ORDER BY created_at DESC, id DESC LIMIT 1"
                        ),
                        {"cid": UUID(channel_id)},
                    )
                ).mappings().one_or_none()
                if latest is not None:
                    msg_uuid = latest["id"]
                    read_at = latest["created_at"]
            await connection.execute(
                text(
                    "INSERT INTO chat_read_states (channel_id, user_id, last_read_message_id, last_read_at) "
                    "VALUES (:cid, :uid, :mid, COALESCE(:read_at, now())) "
                    "ON CONFLICT (channel_id, user_id) DO UPDATE "
                    "SET last_read_message_id = EXCLUDED.last_read_message_id, "
                    "    last_read_at = GREATEST(chat_read_states.last_read_at, EXCLUDED.last_read_at)"
                ),
                {
                    "cid": UUID(channel_id),
                    "uid": UUID(user_id),
                    "mid": msg_uuid,
                    "read_at": read_at,
                },
            )

    async def get_channel_summaries(
        self, org_id: str, user_id: str, channel_ids: list[str]
    ) -> dict[str, tuple[int, ChatMessageRecord | None]]:
        if not channel_ids:
            return {}
        cid_uuids = [UUID(cid) for cid in channel_ids]
        async with self.engine.connect() as connection:
            unread_rows = (
                await connection.execute(
                    text(
                        "SELECT m.channel_id, COUNT(*) AS unread_count "
                        "FROM chat_messages m "
                        "LEFT JOIN chat_read_states rs "
                        "  ON rs.channel_id = m.channel_id AND rs.user_id = :uid "
                        "WHERE m.organization_id = :org_id "
                        "  AND m.channel_id = ANY(:cids) "
                        "  AND m.deleted_at IS NULL "
                        "  AND m.message_type != 'SYSTEM' "
                        "  AND (m.sender_user_id IS NULL OR m.sender_user_id != :uid) "
                        "  AND (rs.last_read_at IS NULL OR m.created_at > rs.last_read_at) "
                        "GROUP BY m.channel_id"
                    ),
                    {"org_id": UUID(org_id), "uid": UUID(user_id), "cids": cid_uuids},
                )
            ).mappings().all()
            last_rows = (
                await connection.execute(
                    text(
                        "SELECT DISTINCT ON (m.channel_id) "
                        "  m.*, u.display_name AS sender_display_name, om.role AS sender_role "
                        "FROM chat_messages m "
                        "LEFT JOIN users u ON u.id = m.sender_user_id "
                        "LEFT JOIN organization_memberships om "
                        "  ON om.user_id = m.sender_user_id AND om.organization_id = m.organization_id "
                        "WHERE m.organization_id = :org_id AND m.channel_id = ANY(:cids) "
                        "ORDER BY m.channel_id, m.created_at DESC, m.id DESC"
                    ),
                    {"org_id": UUID(org_id), "cids": cid_uuids},
                )
            ).mappings().all()

        unread_map = {str(r["channel_id"]): int(r["unread_count"]) for r in unread_rows}
        last_map = {str(r["channel_id"]): self._row_to_message(r) for r in last_rows}
        return {cid: (unread_map.get(cid, 0), last_map.get(cid)) for cid in channel_ids}
