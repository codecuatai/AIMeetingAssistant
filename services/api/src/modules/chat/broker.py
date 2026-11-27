"""Bộ phát sự kiện WebSocket realtime cho chat nội bộ (hỗ trợ Redis Pub/Sub và fallback cục bộ)."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "chat:channel:"
USER_PREFIX = "chat:user:"


@dataclass(eq=False)
class ChatConnection:
    """Một kết nối WebSocket đang hoạt động của thành viên."""

    user_id: str
    organization_id: str
    websocket: WebSocket
    channel_ids: set[str] = field(default_factory=set)
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=128))
    closed: bool = False


class ChatRealtimeBroker:
    """Quản lý kết nối WebSocket theo user/kênh và phát tán qua Redis Pub/Sub khi khả dụng."""

    def __init__(self, redis_url: str = "", *, enable_redis: bool = False) -> None:
        self._redis_url = redis_url
        self._enable_redis = enable_redis and bool(redis_url)
        self._by_user: dict[str, set[ChatConnection]] = {}
        self._by_channel: dict[str, set[ChatConnection]] = {}
        self._redis: Any = None
        self._pubsub: Any = None
        self._listener_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Khởi động listener Redis Pub/Sub nếu cấu hình bật Redis."""
        if not self._enable_redis or self._listener_task is not None:
            return
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
            await self._redis.ping()
            self._pubsub = self._redis.pubsub()
            await self._pubsub.psubscribe(f"{CHANNEL_PREFIX}*", f"{USER_PREFIX}*")
            self._listener_task = asyncio.create_task(self._redis_loop())
            logger.info("ChatRealtimeBroker connected to Redis Pub/Sub")
        except Exception:
            logger.warning("ChatRealtimeBroker falling back to local in-process fanout", exc_info=True)
            await self._teardown_redis()

    async def _teardown_redis(self) -> None:
        if self._listener_task is not None:
            self._listener_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self._listener_task
            self._listener_task = None
        if self._pubsub is not None:
            with suppress(Exception):
                await self._pubsub.close()
            self._pubsub = None
        if self._redis is not None:
            with suppress(Exception):
                await self._redis.aclose()
            self._redis = None

    async def close(self) -> None:
        """Đóng toàn bộ kết nối WebSocket và tài nguyên Redis khi API tắt."""
        await self._teardown_redis()
        async with self._lock:
            all_conns = [conn for conns in self._by_user.values() for conn in conns]
            self._by_user.clear()
            self._by_channel.clear()
        for conn in all_conns:
            conn.closed = True
            with suppress(Exception):
                await conn.websocket.close(code=1001)

    async def _redis_loop(self) -> None:
        assert self._pubsub is not None
        try:
            async for raw in self._pubsub.listen():
                if raw.get("type") != "pmessage":
                    continue
                topic = str(raw.get("channel") or "")
                data = raw.get("data")
                if not isinstance(data, str):
                    continue
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if topic.startswith(CHANNEL_PREFIX):
                    channel_id = topic[len(CHANNEL_PREFIX) :]
                    await self._deliver_channel(channel_id, event)
                elif topic.startswith(USER_PREFIX):
                    user_id = topic[len(USER_PREFIX) :]
                    await self._handle_user_event(user_id, event)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("ChatRealtimeBroker Redis loop stopped", exc_info=True)

    async def connect(
        self,
        user_id: str,
        organization_id: str,
        channel_ids: set[str],
        websocket: WebSocket,
    ) -> ChatConnection:
        conn = ChatConnection(
            user_id=user_id,
            organization_id=organization_id,
            websocket=websocket,
            channel_ids=set(channel_ids),
        )
        async with self._lock:
            self._by_user.setdefault(user_id, set()).add(conn)
            for cid in conn.channel_ids:
                self._by_channel.setdefault(cid, set()).add(conn)
        return conn

    async def disconnect(self, conn: ChatConnection) -> None:
        conn.closed = True
        async with self._lock:
            user_set = self._by_user.get(conn.user_id)
            if user_set is not None:
                user_set.discard(conn)
                if not user_set:
                    self._by_user.pop(conn.user_id, None)
            for cid in list(conn.channel_ids):
                ch_set = self._by_channel.get(cid)
                if ch_set is not None:
                    ch_set.discard(conn)
                    if not ch_set:
                        self._by_channel.pop(cid, None)

    def is_user_online(self, user_id: str) -> bool:
        return bool(self._by_user.get(user_id))

    async def publish_channel_event(
        self, channel_id: str, event_type: str, payload: dict[str, Any]
    ) -> None:
        event = {"eventType": event_type, "payload": payload}
        if self._redis is not None and self._listener_task is not None and not self._listener_task.done():
            try:
                await self._redis.publish(f"{CHANNEL_PREFIX}{channel_id}", json.dumps(event))
                return
            except Exception:
                logger.debug("Redis publish failed; delivering locally", exc_info=True)
        await self._deliver_channel(channel_id, event)

    async def publish_user_event(
        self, user_id: str, event_type: str, payload: dict[str, Any]
    ) -> None:
        event = {"eventType": event_type, "payload": payload}
        if self._redis is not None and self._listener_task is not None and not self._listener_task.done():
            try:
                await self._redis.publish(f"{USER_PREFIX}{user_id}", json.dumps(event))
                return
            except Exception:
                logger.debug("Redis user publish failed; delivering locally", exc_info=True)
        await self._handle_user_event(user_id, event)

    async def update_user_channels(self, user_id: str, new_channel_ids: set[str]) -> None:
        await self.publish_user_event(
            user_id,
            "membership.updated",
            {"channelIds": sorted(new_channel_ids)},
        )

    async def revoke_user(self, user_id: str, reason: str = "ACCOUNT_REMOVED") -> None:
        await self.publish_user_event(
            user_id,
            "membership.revoked",
            {"reason": reason},
        )

    async def _deliver_channel(self, channel_id: str, event: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._by_channel.get(channel_id, ()))
        for conn in targets:
            self._enqueue(conn, event)

    async def _handle_user_event(self, user_id: str, event: dict[str, Any]) -> None:
        event_type = event.get("eventType")
        payload = event.get("payload") or {}
        if event_type == "membership.updated":
            new_ids = set(payload.get("channelIds") or ())
            async with self._lock:
                conns = list(self._by_user.get(user_id, ()))
                for conn in conns:
                    for old_cid in list(conn.channel_ids - new_ids):
                        ch_set = self._by_channel.get(old_cid)
                        if ch_set is not None:
                            ch_set.discard(conn)
                            if not ch_set:
                                self._by_channel.pop(old_cid, None)
                    for add_cid in list(new_ids - conn.channel_ids):
                        self._by_channel.setdefault(add_cid, set()).add(conn)
                    conn.channel_ids = set(new_ids)
            for conn in conns:
                self._enqueue(conn, event)
            return

        async with self._lock:
            conns = list(self._by_user.get(user_id, ()))
        for conn in conns:
            self._enqueue(conn, event)

    @staticmethod
    def _enqueue(conn: ChatConnection, event: dict[str, Any]) -> None:
        if conn.closed:
            return
        if conn.queue.full():
            with suppress(asyncio.QueueEmpty):
                conn.queue.get_nowait()
        with suppress(asyncio.QueueFull):
            conn.queue.put_nowait(event)
