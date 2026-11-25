"""Small async PostgreSQL adapter for the API vertical slice.

The schema is created by the compose migration.  This adapter deliberately uses
SQLAlchemy Core instead of an ORM so the database contract stays close to the
SQL migration and remains easy to replace in tests.
"""

from __future__ import annotations

import json
from typing import List
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from domain.models import OperationalMode
from modules.meetings.lifecycle import MeetingStatus
from modules.meetings.models import MeetingRecord


class PostgresMeetingRepository:
    """Triển khai postgres cuộc họp repository và quản lý các thao tác liên quan."""
    def __init__(
        self,
        database_url: str,
        *,
        organization_slug: str = "local",
        organization_name: str = "Local organization",
        user_email: str = "owner@local.invalid",
        user_name: str = "Local Owner",
    ) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)
        self.organization_slug = organization_slug
        self.organization_name = organization_name
        self.user_email = user_email
        self.user_name = user_name
        self.organization_id: UUID | None = None
        self.user_id: UUID | None = None

    async def close(self) -> None:
        """Đóng kết nối và giải phóng tài nguyên của adapter."""
        await self.engine.dispose()

    async def initialize(self) -> None:
        """Chuẩn bị kho checkpoint trước khi chạy các giai đoạn pipeline."""
        async with self.engine.begin() as connection:
            await connection.execute(text("ALTER TABLE meetings DROP CONSTRAINT IF EXISTS meetings_status_check"))
            await connection.execute(text("ALTER TABLE meetings ADD CONSTRAINT meetings_status_check CHECK (status IN ('CREATED', 'RECORDING', 'UPLOADING', 'PROCESSING_SPEECH', 'ALIGNING_SPEAKERS', 'TRANSCRIPT_READY', 'EXTRACTING_LLM', 'VERIFIED_READY', 'EXPORTED', 'FAILED'))"))
            # Ensure authentication schema exists even on existing pre-migration databases
            await connection.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;")
            )
            await connection.execute(
                text("CREATE INDEX IF NOT EXISTS users_email_active_idx ON users (email) WHERE deleted_at IS NULL;")
            )
            await connection.execute(
                text("ALTER TABLE speakers ADD COLUMN IF NOT EXISTS voice_profile_id UUID;")
            )
            await connection.execute(
                text("ALTER TABLE speakers ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'DIARIZER';")
            )
            await connection.execute(
                text("ALTER TABLE speakers ADD COLUMN IF NOT EXISTS match_confidence NUMERIC(5, 4);")
            )
            organization = (
                await connection.execute(
                    text("SELECT id FROM organizations WHERE slug = :slug LIMIT 1"),
                    {"slug": self.organization_slug},
                )
            ).scalar_one_or_none()
            if organization is None:
                organization = (
                    await connection.execute(
                        text("INSERT INTO organizations (name, slug) VALUES (:name, :slug) RETURNING id"),
                        {"name": self.organization_name, "slug": self.organization_slug},
                    )
                ).scalar_one()
            user = (
                await connection.execute(
                    text("SELECT id FROM users WHERE email = :email LIMIT 1"),
                    {"email": self.user_email},
                )
            ).scalar_one_or_none()
            if user is None:
                user = (
                    await connection.execute(
                        text("INSERT INTO users (email, display_name) VALUES (:email, :name) RETURNING id"),
                        {"email": self.user_email, "name": self.user_name},
                    )
                ).scalar_one()
            await connection.execute(
                text(
                    "INSERT INTO organization_memberships (organization_id, user_id, role) "
                    "VALUES (:organization_id, :user_id, 'OWNER') ON CONFLICT DO NOTHING"
                ),
                {"organization_id": organization, "user_id": user},
            )

            # Seed demo user for testing login out of the box
            from core.security import hash_password
            lead_id = (
                await connection.execute(
                    text("SELECT id FROM users WHERE LOWER(email) = 'duy.lead@local.dev' LIMIT 1")
                )
            ).scalar_one_or_none()
            if lead_id is None:
                lead_id = (
                    await connection.execute(
                        text(
                            "INSERT INTO users (email, display_name, password_hash) "
                            "VALUES ('duy.lead@local.dev', 'Duy Lead', :hash) RETURNING id"
                        ),
                        {"hash": hash_password("Password123@")},
                    )
                ).scalar_one()
                await connection.execute(
                    text(
                        "INSERT INTO organization_memberships (organization_id, user_id, role) "
                        "VALUES (:organization_id, :user_id, 'OWNER') ON CONFLICT DO NOTHING"
                    ),
                    {"organization_id": organization, "user_id": lead_id},
                )

            self.organization_id = organization
            self.user_id = user

    async def add(self, record: MeetingRecord) -> MeetingRecord:
        """Thêm bản ghi vào repository để các bước sau truy xuất được tại PostgreSQL."""
        await self._ensure_defaults()
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO meetings "
                    "(id, organization_id, title, anchor_datetime, operational_mode, status, "
                    "pipeline_revision, created_by) VALUES (:id, :organization_id, :title, :anchor_datetime, "
                    ":operational_mode, :status, :pipeline_revision, :created_by)"
                ),
                {
                    "id": UUID(record.meeting_id),
                    "organization_id": self.organization_id,
                    "title": record.title,
                    "anchor_datetime": record.anchor_datetime,
                    "operational_mode": record.operational_mode.value,
                    "status": record.status.value,
                    "pipeline_revision": record.pipeline_revision,
                    "created_by": self.user_id,
                },
            )
        return record

    async def get(self, meeting_id: str) -> MeetingRecord | None:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại PostgreSQL."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT id, title, anchor_datetime, operational_mode, status, pipeline_revision "
                        "FROM meetings WHERE id = :id"
                    ),
                    {"id": UUID(meeting_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            summary_row = (
                await connection.execute(
                    text("SELECT output_json, rejected_items, status FROM summary_documents WHERE meeting_id = :id"),
                    {"id": UUID(meeting_id)},
                )
            ).mappings().one_or_none()
            return MeetingRecord(
                meeting_id=str(row["id"]),
                title=row["title"],
                anchor_datetime=row["anchor_datetime"],
                operational_mode=OperationalMode(row["operational_mode"]),
                status=MeetingStatus(row["status"]),
                pipeline_revision=row["pipeline_revision"],
                summary=summary_row["output_json"] if summary_row else None,
                rejected_items=(summary_row["rejected_items"] if summary_row else []) or [],
                review_status=summary_row["status"] if summary_row else "DRAFT",
                utterances=await self.get_utterances(meeting_id),
            )

    async def list(self, *, limit: int = 50, offset: int = 0) -> List[MeetingRecord]:
        """Liệt kê bản ghi theo bộ lọc và giới hạn phân trang tại PostgreSQL."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT id FROM meetings ORDER BY created_at DESC LIMIT :limit OFFSET :offset"
                    ),
                    {"limit": limit, "offset": offset},
                )
            ).scalars().all()
        records = [await self.get(str(meeting_id)) for meeting_id in rows]
        return [record for record in records if record is not None]

    async def transcript_preview(self, meeting_id: str, revision: int) -> dict:
        async with self.engine.connect() as connection:
            result = (await connection.execute(text(
                "SELECT output_json FROM pipeline_stage_runs WHERE meeting_id=:id "
                "AND pipeline_revision=:revision AND stage='ASR_PREVIEW'"
            ), {"id": UUID(meeting_id), "revision": revision})).scalar_one_or_none()
        return result or {}

    async def save_recording_preview(self, meeting_id: str, revision: int, preview: dict) -> bool:
        async with self.engine.begin() as connection:
            # Serialize with pipeline dispatch; late live results cannot overwrite batch ASR.
            record = (await connection.execute(text(
                "SELECT status,pipeline_revision FROM meetings WHERE id=:id FOR UPDATE"
            ), {"id": UUID(meeting_id)})).mappings().one()
            if record["status"] != "RECORDING" or record["pipeline_revision"] != revision:
                return False
            result = await connection.execute(text(
                "INSERT INTO pipeline_stage_runs (meeting_id,pipeline_revision,stage,status,output_json,completed_at) "
                "VALUES (:id,:revision,'ASR_PREVIEW','COMPLETED',CAST(:output AS jsonb),now()) "
                "ON CONFLICT (meeting_id,pipeline_revision,stage) DO UPDATE SET "
                "output_json=EXCLUDED.output_json,updated_at=now() "
                "WHERE COALESCE(pipeline_stage_runs.output_json->>'protocolVersion','1') <> '2' "
                "OR (EXCLUDED.output_json->>'protocolVersion'='2' AND "
                "COALESCE((EXCLUDED.output_json->>'cursor')::bigint,-1) >= "
                "COALESCE((pipeline_stage_runs.output_json->>'cursor')::bigint,-1))"
            ), {"id": UUID(meeting_id), "revision": revision, "output": json.dumps(preview)})
        return result.rowcount == 1

    async def stage_runs(self, meeting_id: str, revision: int) -> List[dict[str, object]]:
        """Liệt kê trạng thái các giai đoạn pipeline của cuộc họp."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT stage, status, error FROM pipeline_stage_runs "
                        "WHERE meeting_id = :meeting_id AND pipeline_revision = :revision "
                        "ORDER BY started_at, stage"
                    ),
                    {"meeting_id": UUID(meeting_id), "revision": revision},
                )
            ).mappings().all()
        return [dict(row) for row in rows]

    async def save(self, record: MeetingRecord) -> MeetingRecord:
        """Ghi trạng thái mới của bản ghi vào repository tại PostgreSQL."""
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "UPDATE meetings SET status = :status, pipeline_revision = :revision, "
                    "updated_at = now(), completed_at = CASE WHEN :status IN ('TRANSCRIPT_READY', 'VERIFIED_READY') "
                    "THEN now() ELSE completed_at END WHERE id = :id"
                ),
                {"id": UUID(record.meeting_id), "status": record.status.value, "revision": record.pipeline_revision},
            )
            if record.summary is not None:
                await connection.execute(
                    text(
                        "INSERT INTO summary_documents "
                        "(meeting_id, schema_version, status, output_json, rejected_items, verified_at) "
                        "VALUES (:meeting_id, '1.0.0', :summary_status, CAST(:output_json AS jsonb), "
                        "CAST(:rejected_items AS jsonb), now()) "
                        "ON CONFLICT (meeting_id) DO UPDATE SET output_json = EXCLUDED.output_json, "
                        "rejected_items = EXCLUDED.rejected_items, status = EXCLUDED.status, "
                        "verified_at = EXCLUDED.verified_at, updated_at = now()"
                    ),
                    {
                        "meeting_id": UUID(record.meeting_id),
                        "summary_status": record.review_status,
                        "output_json": json.dumps(record.summary),
                        "rejected_items": json.dumps(record.rejected_items),
                    },
                )
                groups = record.summary.get("executiveSummary8Groups", {})
                await connection.execute(text("DELETE FROM decisions WHERE meeting_id = :meeting_id"), {"meeting_id": UUID(record.meeting_id)})
                await connection.execute(text("DELETE FROM action_items WHERE meeting_id = :meeting_id"), {"meeting_id": UUID(record.meeting_id)})
                for item in [*groups.get("finalDecisions", []), *groups.get("tentativeDecisions", []), *groups.get("unresolvedIssues", [])]:
                    await connection.execute(
                        text(
                            "INSERT INTO decisions (meeting_id, decision_key, status, statement, rationale) "
                            "VALUES (:meeting_id, :decision_key, :status, :statement, :rationale)"
                        ),
                        {
                            "meeting_id": UUID(record.meeting_id),
                            "decision_key": item["decisionId"],
                            "status": item["status"],
                            "statement": item["statement"],
                            "rationale": item.get("rationale"),
                        },
                    )
                action_rows = {item["taskId"]: item for item in [*groups.get("actionItems", []), *groups.get("unassignedAlerts", [])]}
                for item in action_rows.values():
                    await connection.execute(
                        text(
                            "INSERT INTO action_items (meeting_id, task_key, task_description, is_unassigned, priority, "
                            "category, deadline_at, status) VALUES (:meeting_id, :task_key, :task_description, "
                            ":is_unassigned, :priority, :category, CAST(:deadline_at AS timestamptz), :status)"
                        ),
                        {
                            "meeting_id": UUID(record.meeting_id),
                            "task_key": item["taskId"],
                            "task_description": item["taskDescription"],
                            "is_unassigned": item.get("isUnassigned", False),
                            "priority": item["priority"],
                            "category": item["category"],
                            "deadline_at": item.get("deadlineIso"),
                            "status": item["status"],
                        },
                    )
        return record

    async def delete(self, meeting_id: str) -> bool:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository tại PostgreSQL."""
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text("DELETE FROM meetings WHERE id = :id"),
                {"id": UUID(meeting_id)},
            )
        return result.rowcount > 0

    async def add_utterances(self, meeting_id: str, utterances: List[dict[str, object]]) -> None:
        """Lưu utterances trong kho dữ liệu của thành phần."""
        async with self.engine.begin() as connection:
            await connection.execute(text("DELETE FROM utterances WHERE meeting_id = :id"), {"id": UUID(meeting_id)})
            for row in utterances:
                speaker_id = None
                if row.get("speakerLabel"):
                    voice_profile_id = row.get("voiceProfileId")
                    speaker_id = (await connection.execute(text(
                        "INSERT INTO speakers (meeting_id, provider_label, display_name, voice_profile_id, identity_source, match_confidence) "
                        "VALUES (:id, :label, :display_name, :voice_profile_id, :identity_source, :match_confidence) "
                        "ON CONFLICT (meeting_id, provider_label) DO UPDATE SET "
                        "display_name = COALESCE(EXCLUDED.display_name, speakers.display_name), "
                        "voice_profile_id = COALESCE(EXCLUDED.voice_profile_id, speakers.voice_profile_id), "
                        "identity_source = COALESCE(EXCLUDED.identity_source, speakers.identity_source), "
                        "match_confidence = COALESCE(EXCLUDED.match_confidence, speakers.match_confidence) "
                        "RETURNING id"
                    ), {
                        "id": UUID(meeting_id),
                        "label": row["speakerLabel"],
                        "display_name": row.get("displayName"),
                        "voice_profile_id": UUID(str(voice_profile_id)) if voice_profile_id else None,
                        "identity_source": row.get("identitySource") or "DIARIZER",
                        "match_confidence": row.get("matchConfidence"),
                    })).scalar_one()
                await connection.execute(
                    text(
                        "INSERT INTO utterances (meeting_id, source_id, start_time_seconds, end_time_seconds, text, speaker_id) "
                        "VALUES (:meeting_id, :source_id, :start_time, :end_time, :text, :speaker_id)"
                    ),
                    {"meeting_id": UUID(meeting_id), "source_id": row["sourceId"], "start_time": row["startTime"], "end_time": row["endTime"], "text": row["text"], "speaker_id": speaker_id},
                )

    async def get_utterances(self, meeting_id: str) -> List[dict[str, object]]:
        """Trả về utterances từ postgres cuộc họp repository."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT u.source_id, u.start_time_seconds, u.end_time_seconds, u.text, "
                        "u.is_retracted, s.provider_label, s.display_name, s.voice_profile_id, "
                        "s.identity_source, s.match_confidence "
                        "FROM utterances u LEFT JOIN speakers s ON s.id = u.speaker_id "
                        "WHERE u.meeting_id = :id ORDER BY u.start_time_seconds"
                    ),
                    {"id": UUID(meeting_id)},
                )
            ).mappings().all()
        return [
            {
                "sourceId": row["source_id"],
                "startTime": float(row["start_time_seconds"]),
                "endTime": float(row["end_time_seconds"]),
                "speakerLabel": row["provider_label"] or "SPEAKER_00",
                "displayName": row["display_name"],
                "voiceProfileId": str(row["voice_profile_id"]) if row["voice_profile_id"] else None,
                "identitySource": row["identity_source"] or "DIARIZER",
                "matchConfidence": float(row["match_confidence"]) if row["match_confidence"] is not None else None,
                "text": row["text"],
                "isRetracted": row["is_retracted"],
            }
            for row in rows
        ]

    async def assign_speaker_identity(
        self,
        meeting_id: str,
        speaker_label: str,
        *,
        display_name: str,
        voice_profile_id: str | None = None,
        identity_source: str = "MANUAL",
        match_confidence: float | None = None,
    ) -> int:
        """Gán tên thật và liên kết hồ sơ giọng nói cho một nhãn speaker trong cuộc họp."""
        async with self.engine.begin() as connection:
            speaker_id = (
                await connection.execute(
                    text(
                        "UPDATE speakers SET display_name = :display_name, "
                        "voice_profile_id = :voice_profile_id, "
                        "identity_source = :identity_source, "
                        "match_confidence = :match_confidence "
                        "WHERE meeting_id = :meeting_id AND provider_label = :label "
                        "RETURNING id"
                    ),
                    {
                        "meeting_id": UUID(meeting_id),
                        "label": speaker_label,
                        "display_name": display_name,
                        "voice_profile_id": UUID(voice_profile_id) if voice_profile_id else None,
                        "identity_source": identity_source,
                        "match_confidence": match_confidence,
                    },
                )
            ).scalar_one_or_none()
            if speaker_id is None:
                return 0
            count = (
                await connection.execute(
                    text("SELECT COUNT(*) FROM utterances WHERE meeting_id = :meeting_id AND speaker_id = :speaker_id"),
                    {"meeting_id": UUID(meeting_id), "speaker_id": speaker_id},
                )
            ).scalar_one()
            return int(count or 0)

    async def merge_speakers(self, meeting_id: str, revision: int, source: str, target: str) -> int:
        """Gộp atomically và lưu ánh xạ theo revision cho các lần retry diarization."""
        params = {"id": UUID(meeting_id), "revision": revision, "source": source, "target": target}
        async with self.engine.begin() as connection:
            meeting = (await connection.execute(text(
                "SELECT status, pipeline_revision FROM meetings WHERE id=:id FOR UPDATE"
            ), params)).mappings().one()
            if meeting["pipeline_revision"] != revision or meeting["status"] not in {"TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"}:
                raise RuntimeError("Bản ghi đang thay đổi. Hãy đợi xử lý xong rồi thử lại.")
            labels = (await connection.execute(text(
                "SELECT DISTINCT s.provider_label FROM utterances u JOIN speakers s ON s.id=u.speaker_id "
                "WHERE u.meeting_id=:id"
            ), params)).scalars().all()
            if source not in labels or target not in labels:
                raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
            result = await connection.execute(text(
                "UPDATE utterances SET speaker_id=(SELECT id FROM speakers WHERE meeting_id=:id AND provider_label=:target) "
                "WHERE meeting_id=:id AND speaker_id=(SELECT id FROM speakers WHERE meeting_id=:id AND provider_label=:source)"
            ), params)
            saved = (await connection.execute(text(
                "SELECT output_json FROM pipeline_stage_runs WHERE meeting_id=:id AND pipeline_revision=:revision "
                "AND stage='SPEAKER_CORRECTIONS'"
            ), params)).scalar_one_or_none() or {}
            aliases = {key: target if value == source else value for key, value in saved.get("aliases", {}).items()}
            aliases[source] = target
            saved["aliases"] = aliases
            saved["utterances"] = {
                key: ({**value, "speakerLabel": target if value.get("speakerLabel") == source else value.get("speakerLabel")}
                      if isinstance(value, dict) else target if value == source else value)
                for key, value in saved.get("utterances", {}).items()
            }
            await connection.execute(text(
                "INSERT INTO pipeline_stage_runs (meeting_id,pipeline_revision,stage,status,output_json,completed_at) "
                "VALUES (:id,:revision,'SPEAKER_CORRECTIONS','COMPLETED',CAST(:output AS jsonb),now()) "
                "ON CONFLICT (meeting_id,pipeline_revision,stage) DO UPDATE SET output_json=EXCLUDED.output_json,updated_at=now()"
            ), {**params, "output": json.dumps(saved)})
            aligned = (await connection.execute(text(
                "SELECT output_json FROM pipeline_stage_runs WHERE meeting_id=:id AND pipeline_revision=:revision "
                "AND stage='SPEAKER_DIARIZATION'"
            ), params)).scalar_one_or_none()
            if aligned:
                for row in aligned.get("segments", []):
                    if row.get("speakerLabel") == source:
                        row["speakerLabel"] = target
                aligned["speakerCount"] = len({label for label in labels if label != source and label != "SPEAKER_UNKNOWN"})
                aligned.setdefault("_ai", {})["speakerCorrections"] = "manual"
                await connection.execute(text(
                    "UPDATE pipeline_stage_runs SET output_json=CAST(:output AS jsonb),updated_at=now() "
                    "WHERE meeting_id=:id AND pipeline_revision=:revision AND stage='SPEAKER_DIARIZATION'"
                ), {**params, "output": json.dumps(aligned)})
        return result.rowcount

    async def correct_utterance_speaker(self, meeting_id: str, revision: int, source_id: str, speaker: str) -> None:
        """Sửa một phát ngôn và checkpoint trong cùng transaction để retry giữ kết quả."""
        params = {"id": UUID(meeting_id), "revision": revision, "source": source_id, "speaker": speaker}
        async with self.engine.begin() as connection:
            meeting = (await connection.execute(text(
                "SELECT status,pipeline_revision FROM meetings WHERE id=:id FOR UPDATE"
            ), params)).mappings().one()
            if meeting["pipeline_revision"] != revision or meeting["status"] not in {"TRANSCRIPT_READY", "VERIFIED_READY", "EXPORTED"}:
                raise RuntimeError("Bản ghi đang thay đổi. Hãy đợi xử lý xong rồi thử lại.")
            speaker_id = (await connection.execute(text(
                "SELECT id FROM speakers WHERE meeting_id=:id AND provider_label=:speaker"
            ), params)).scalar_one_or_none()
            if speaker_id is None and speaker != "SPEAKER_UNKNOWN":
                raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
            if speaker_id is None:
                speaker_id = (await connection.execute(text(
                    "INSERT INTO speakers (meeting_id,provider_label) VALUES (:id,:speaker) "
                    "ON CONFLICT (meeting_id,provider_label) DO UPDATE SET provider_label=EXCLUDED.provider_label RETURNING id"
                ), params)).scalar_one()
            updated = (await connection.execute(text(
                "UPDATE utterances SET speaker_id=:speaker_id WHERE meeting_id=:id AND source_id=:source "
                "RETURNING text,start_time_seconds,end_time_seconds"
            ), {**params, "speaker_id": speaker_id})
            ).mappings().one_or_none()
            if updated is None:
                raise ValueError("Không tìm thấy câu thoại trong bản ghi hiện tại.")
            saved = (await connection.execute(text(
                "SELECT output_json FROM pipeline_stage_runs WHERE meeting_id=:id AND pipeline_revision=:revision "
                "AND stage='SPEAKER_CORRECTIONS'"
            ), params)).scalar_one_or_none() or {}
            saved.setdefault("utterances", {})[source_id] = {
                "speakerLabel": speaker, "text": updated["text"],
                "startTime": float(updated["start_time_seconds"]),
                "endTime": float(updated["end_time_seconds"]),
            }
            await connection.execute(text(
                "INSERT INTO pipeline_stage_runs (meeting_id,pipeline_revision,stage,status,output_json,completed_at) "
                "VALUES (:id,:revision,'SPEAKER_CORRECTIONS','COMPLETED',CAST(:output AS jsonb),now()) "
                "ON CONFLICT (meeting_id,pipeline_revision,stage) DO UPDATE SET output_json=EXCLUDED.output_json,updated_at=now()"
            ), {**params, "output": json.dumps(saved)})
            aligned = (await connection.execute(text(
                "SELECT output_json FROM pipeline_stage_runs WHERE meeting_id=:id AND pipeline_revision=:revision "
                "AND stage='SPEAKER_DIARIZATION'"
            ), params)).scalar_one_or_none()
            if aligned:
                for row in aligned.get("segments", []):
                    if row.get("sourceId") == source_id:
                        row["speakerLabel"] = speaker
                aligned["speakerCount"] = len({row["speakerLabel"] for row in aligned.get("segments", [])
                                               if row.get("speakerLabel") != "SPEAKER_UNKNOWN"})
                await connection.execute(text(
                    "UPDATE pipeline_stage_runs SET output_json=CAST(:output AS jsonb),updated_at=now() "
                    "WHERE meeting_id=:id AND pipeline_revision=:revision AND stage='SPEAKER_DIARIZATION'"
                ), {**params, "output": json.dumps(aligned)})

    async def assets(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT id, kind, object_key, content_type, byte_size, sha256 "
                        "FROM meeting_assets WHERE meeting_id = :id ORDER BY created_at"
                    ),
                    {"id": UUID(meeting_id)},
                )
            ).mappings().all()
        return [
            {
                "assetId": str(row["id"]),
                "meetingId": meeting_id,
                "kind": row["kind"],
                "objectKey": row["object_key"],
                "contentType": row["content_type"],
                "byteSize": row["byte_size"],
                "sha256": row["sha256"],
            }
            for row in rows
        ]

    async def add_asset(self, meeting_id: str, asset: dict[str, object]) -> dict[str, object]:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO meeting_assets (id, meeting_id, kind, object_key, content_type, byte_size, sha256) "
                    "VALUES (:id, :meeting_id, :kind, :object_key, :content_type, :byte_size, :sha256)"
                ),
                {
                    "id": UUID(str(asset["assetId"])),
                    "meeting_id": UUID(meeting_id),
                    "kind": asset["kind"],
                    "object_key": asset["objectKey"],
                    "content_type": asset["contentType"],
                    "byte_size": asset["byteSize"],
                    "sha256": asset["sha256"],
                },
            )
        return asset

    async def get_asset(self, meeting_id: str, asset_id: str) -> dict[str, object] | None:
        """Trả về tài sản từ postgres cuộc họp repository."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT id, kind, object_key, content_type, byte_size, sha256 "
                        "FROM meeting_assets WHERE meeting_id = :meeting_id AND id = :id"
                    ),
                    {"meeting_id": UUID(meeting_id), "id": UUID(asset_id)},
                )
            ).mappings().one_or_none()
        if row is None:
            return None
        return {
            "assetId": str(row["id"]),
            "meetingId": meeting_id,
            "kind": row["kind"],
            "objectKey": row["object_key"],
            "contentType": row["content_type"],
            "byteSize": row["byte_size"],
            "sha256": row["sha256"],
        }

    async def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> dict[str, object] | None:
        """Lưu tài sản sha256 trong kho dữ liệu của thành phần."""
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text("UPDATE meeting_assets SET sha256 = :sha256 WHERE meeting_id = :meeting_id AND id = :id"),
                {"meeting_id": UUID(meeting_id), "id": UUID(asset_id), "sha256": sha256},
            )
        if result.rowcount == 0:
            return None
        return await self.get_asset(meeting_id, asset_id)

    async def _ensure_defaults(self) -> None:
        """Bổ sung giá trị mặc định cho bản ghi cũ trong database."""
        if self.organization_id is None or self.user_id is None:
            await self.initialize()


class PostgresIdentityRepository:
    """Triển khai postgres danh tính repository và quản lý các thao tác liên quan."""
    def __init__(self, engine: AsyncEngine) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        self.engine = engine

    async def get_by_email(self, email: str):
        """Trả về by email từ postgres danh tính repository."""
        from modules.identity.models import UserRecord

        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT u.id, u.email, u.password_hash, u.display_name, "
                        "m.organization_id, o.name AS organization_name, m.role "
                        "FROM users u "
                        "JOIN organization_memberships m ON u.id = m.user_id "
                        "JOIN organizations o ON m.organization_id = o.id "
                        "WHERE LOWER(u.email) = LOWER(:email) AND u.deleted_at IS NULL "
                        "LIMIT 1"
                    ),
                    {"email": email},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            return UserRecord(
                id=str(row["id"]),
                email=str(row["email"]),
                password_hash=str(row["password_hash"]) if row["password_hash"] else None,
                display_name=str(row["display_name"]),
                organization_id=str(row["organization_id"]),
                organization_name=str(row["organization_name"]),
                role=str(row["role"]),
            )

    async def get_by_id(self, user_id: str):
        """Trả về by id từ postgres danh tính repository."""
        from modules.identity.models import UserRecord

        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT u.id, u.email, u.password_hash, u.display_name, "
                        "m.organization_id, o.name AS organization_name, m.role "
                        "FROM users u "
                        "JOIN organization_memberships m ON u.id = m.user_id "
                        "JOIN organizations o ON m.organization_id = o.id "
                        "WHERE u.id = :id AND u.deleted_at IS NULL "
                        "LIMIT 1"
                    ),
                    {"id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            return UserRecord(
                id=str(row["id"]),
                email=str(row["email"]),
                password_hash=str(row["password_hash"]) if row["password_hash"] else None,
                display_name=str(row["display_name"]),
                organization_id=str(row["organization_id"]),
                organization_name=str(row["organization_name"]),
                role=str(row["role"]),
            )

    async def create(
        self,
        email: str,
        password_hash: str,
        display_name: str,
        organization_name: str | None = None,
    ):
        """Tạo bản ghi mới sau khi kiểm tra dữ liệu đầu vào."""
        from uuid import uuid4
        from modules.identity.models import UserRecord

        org_name = organization_name or f"{display_name}'s Team"
        org_slug = f"org-{uuid4().hex[:8]}"
        async with self.engine.begin() as connection:
            org_id = (
                await connection.execute(
                    text("INSERT INTO organizations (name, slug) VALUES (:name, :slug) RETURNING id"),
                    {"name": org_name, "slug": org_slug},
                )
            ).scalar_one()
            user_id = (
                await connection.execute(
                    text("INSERT INTO users (email, display_name, password_hash) VALUES (:email, :name, :hash) RETURNING id"),
                    {"email": email.lower(), "name": display_name, "hash": password_hash},
                )
            ).scalar_one()
            await connection.execute(
                text("INSERT INTO organization_memberships (organization_id, user_id, role) VALUES (:org_id, :user_id, 'OWNER')"),
                {"org_id": org_id, "user_id": user_id},
            )
            return UserRecord(
                id=str(user_id),
                email=email.lower(),
                password_hash=password_hash,
                display_name=display_name,
                organization_id=str(org_id),
                organization_name=org_name,
                role="OWNER",
            )

