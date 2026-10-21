"""Phát và nhận sự kiện cuộc họp; phân phối và phát lại sự kiện cuộc họp."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


class MeetingEventHub:
    """Định nghĩa cuộc họp sự kiện hub cho thành phần này."""
    def __init__(self) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._history: dict[str, list[dict[str, Any]]] = defaultdict(list)

    async def publish(self, meeting_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Phát sự kiện tiến trình tới người theo dõi cuộc họp."""
        event = {
            "eventId": str(uuid4()),
            "eventType": event_type,
            "occurredAt": datetime.now(UTC).isoformat(),
            "meetingId": meeting_id,
            "pipelineRevision": 1,
            "traceId": str(uuid4()),
            "payload": payload,
        }
        self._history[meeting_id].append(event)
        self._history[meeting_id] = self._history[meeting_id][-100:]
        for queue in tuple(self._subscribers.get(meeting_id, ())):
            await queue.put(event)
        return event

    def replay(self, meeting_id: str, *, after_event_id: str | None = None) -> list[dict[str, Any]]:
        """Trả về replay từ cuộc họp sự kiện hub."""
        events = self._history.get(meeting_id, [])
        if not after_event_id:
            return list(events)
        for index, event in enumerate(events):
            if event["eventId"] == after_event_id:
                return events[index + 1 :]
        return list(events)

    async def subscribe(self, meeting_id: str) -> AsyncIterator[dict[str, Any]]:
        """Đăng ký luồng nhận sự kiện của cuộc họp."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers[meeting_id].add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers[meeting_id].discard(queue)
            if not self._subscribers[meeting_id]:
                self._subscribers.pop(meeting_id, None)


event_hub = MeetingEventHub()
