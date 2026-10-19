from __future__ import annotations

import json
from typing import Any, Protocol


class ProgressPublisherPort(Protocol):
    def publish(self, meeting_id: str, event_type: str, payload: dict[str, Any]) -> None: ...


class ProgressPublisher:
    """Publishes progress after durable state is written.

    Redis is best-effort here: a database checkpoint is the source of truth and
    losing a transient notification must never lose the stage result.
    """

    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._client = None

    def _redis(self):
        if self._client is None:
            import redis

            # Progress notifications are best-effort. Keep an unavailable Redis
            # instance from blocking an offline/local pipeline stage for the
            # client's default socket timeout.
            self._client = redis.Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.2,
                socket_timeout=0.2,
                retry_on_timeout=False,
            )
        return self._client

    def publish(self, meeting_id: str, event_type: str, payload: dict[str, Any]) -> None:
        try:
            self._redis().publish(
                f"meeting:{meeting_id}:pipeline",
                json.dumps({"type": event_type, "meetingId": meeting_id, **payload}, ensure_ascii=False),
            )
        except Exception:
            return None
