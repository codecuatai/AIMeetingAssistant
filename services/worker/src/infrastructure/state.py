from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class StageState:
    meeting_id: str
    revision: int
    stage: str
    status: str
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class PipelineStateStore(Protocol):
    def initialize(self) -> None: ...

    def get(self, meeting_id: str, revision: int, stage: str) -> StageState | None: ...

    def start(self, meeting_id: str, revision: int, stage: str) -> bool: ...

    def complete(self, meeting_id: str, revision: int, stage: str, output: dict[str, Any]) -> StageState: ...

    def fail(self, meeting_id: str, revision: int, stage: str, error: str) -> None: ...

    def event(self, meeting_id: str, revision: int, event_type: str, payload: dict[str, Any]) -> None: ...


class MemoryPipelineStateStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, int, str], StageState] = {}
        self.events: list[dict[str, Any]] = []

    def initialize(self) -> None:
        return None

    def get(self, meeting_id: str, revision: int, stage: str) -> StageState | None:
        return self.rows.get((meeting_id, revision, stage))

    def start(self, meeting_id: str, revision: int, stage: str) -> bool:
        current = self.get(meeting_id, revision, stage)
        if current and current.status == "COMPLETED":
            return False
        self.rows[(meeting_id, revision, stage)] = StageState(meeting_id, revision, stage, "RUNNING")
        return True

    def complete(self, meeting_id: str, revision: int, stage: str, output: dict[str, Any]) -> StageState:
        state = StageState(meeting_id, revision, stage, "COMPLETED", output=output)
        self.rows[(meeting_id, revision, stage)] = state
        return state

    def fail(self, meeting_id: str, revision: int, stage: str, error: str) -> None:
        self.rows[(meeting_id, revision, stage)] = StageState(meeting_id, revision, stage, "FAILED", error=error)

    def event(self, meeting_id: str, revision: int, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append({"meetingId": meeting_id, "revision": revision, "type": event_type, "payload": payload})


class PostgresPipelineStateStore:
    """Synchronous state store used inside Celery tasks.

    The table is created defensively so existing local Compose volumes are upgraded
    without requiring a destructive database reset.
    """

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is required for the postgres worker state store")
        self.database_url = database_url
        self._connection = None

    def _connect(self):
        if self._connection is None or self._connection.closed:
            import psycopg

            self._connection = psycopg.connect(self.database_url, autocommit=True)
        return self._connection

    def initialize(self) -> None:
        connection = self._connect()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS pipeline_stage_runs (
                    meeting_id UUID NOT NULL,
                    pipeline_revision INTEGER NOT NULL,
                    stage TEXT NOT NULL,
                    status TEXT NOT NULL,
                    output_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                    error TEXT,
                    started_at TIMESTAMPTZ,
                    completed_at TIMESTAMPTZ,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (meeting_id, pipeline_revision, stage)
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS pipeline_events (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    meeting_id UUID NOT NULL,
                    pipeline_revision INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )

    def get(self, meeting_id: str, revision: int, stage: str) -> StageState | None:
        with self._connect().cursor() as cursor:
            cursor.execute(
                "SELECT status, output_json, error FROM pipeline_stage_runs WHERE meeting_id=%s AND pipeline_revision=%s AND stage=%s",
                (meeting_id, revision, stage),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return StageState(meeting_id, revision, stage, row[0], row[1] or {}, row[2])

    def start(self, meeting_id: str, revision: int, stage: str) -> bool:
        current = self.get(meeting_id, revision, stage)
        if current and current.status == "COMPLETED":
            return False
        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO pipeline_stage_runs (meeting_id, pipeline_revision, stage, status, started_at, updated_at)
                VALUES (%s, %s, %s, 'RUNNING', now(), now())
                ON CONFLICT (meeting_id, pipeline_revision, stage) DO UPDATE SET
                    status='RUNNING', error=NULL, started_at=now(), updated_at=now()
                """,
                (meeting_id, revision, stage),
            )
        return True

    def complete(self, meeting_id: str, revision: int, stage: str, output: dict[str, Any]) -> StageState:
        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                UPDATE pipeline_stage_runs SET status='COMPLETED', output_json=%s, error=NULL,
                completed_at=now(), updated_at=now()
                WHERE meeting_id=%s AND pipeline_revision=%s AND stage=%s
                """,
                (json.dumps(output), meeting_id, revision, stage),
            )
        return StageState(meeting_id, revision, stage, "COMPLETED", output)

    def fail(self, meeting_id: str, revision: int, stage: str, error: str) -> None:
        with self._connect().cursor() as cursor:
            cursor.execute(
                "UPDATE pipeline_stage_runs SET status='FAILED', error=%s, updated_at=now() WHERE meeting_id=%s AND pipeline_revision=%s AND stage=%s",
                (error[:4000], meeting_id, revision, stage),
            )

    def event(self, meeting_id: str, revision: int, event_type: str, payload: dict[str, Any]) -> None:
        with self._connect().cursor() as cursor:
            cursor.execute(
                "INSERT INTO pipeline_events (meeting_id, pipeline_revision, event_type, payload) VALUES (%s, %s, %s, %s)",
                (meeting_id, revision, event_type, json.dumps(payload)),
            )


def build_state_store(settings: object) -> PipelineStateStore:
    if getattr(settings, "state_backend", "postgres") == "memory":
        return MemoryPipelineStateStore()
    return PostgresPipelineStateStore(getattr(settings, "database_url"))
