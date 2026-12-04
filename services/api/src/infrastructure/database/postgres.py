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
            # Ensure authentication & enterprise/department/voice schema exists on pre-migration databases
            await connection.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;")
            )
            await connection.execute(
                text("CREATE INDEX IF NOT EXISTS users_email_active_idx ON users (email) WHERE deleted_at IS NULL;")
            )
            await connection.execute(
                text(
                    "ALTER TABLE organizations "
                    "ADD COLUMN IF NOT EXISTS workspace_type TEXT NOT NULL DEFAULT 'TEAM', "
                    "ADD COLUMN IF NOT EXISTS company_code TEXT, "
                    "ADD COLUMN IF NOT EXISTS require_member_approval BOOLEAN NOT NULL DEFAULT true, "
                    "ADD COLUMN IF NOT EXISTS require_voice_enrollment BOOLEAN NOT NULL DEFAULT true;"
                )
            )
            await connection.execute(
                text(
                    "UPDATE organizations "
                    "SET company_code = 'TEAM-' || UPPER(SUBSTRING(REPLACE(id::text, '-', ''), 1, 6)) "
                    "WHERE company_code IS NULL;"
                )
            )
            await connection.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS organizations_company_code_idx ON organizations (company_code);")
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS departments ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "name TEXT NOT NULL, "
                    "slug TEXT NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "UNIQUE (organization_id, slug), "
                    "UNIQUE (organization_id, name));"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE organization_memberships "
                    "ADD COLUMN IF NOT EXISTS department_id UUID REFERENCES departments(id) ON DELETE SET NULL, "
                    "ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'ACTIVE', "
                    "ADD COLUMN IF NOT EXISTS approved_by UUID REFERENCES users(id), "
                    "ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ, "
                    "ADD COLUMN IF NOT EXISTS removed_by UUID REFERENCES users(id), "
                    "ADD COLUMN IF NOT EXISTS removed_at TIMESTAMPTZ;"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE meetings "
                    "ADD COLUMN IF NOT EXISTS department_id UUID REFERENCES departments(id) ON DELETE SET NULL, "
                    "ADD COLUMN IF NOT EXISTS visibility TEXT NOT NULL DEFAULT 'ORG_ALL';"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE speakers "
                    "ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'UNASSIGNED', "
                    "ADD COLUMN IF NOT EXISTS match_score NUMERIC(5, 4);"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS user_voice_profiles ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "sample_object_key TEXT, "
                    "embedding vector(256) NOT NULL, "
                    "embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM', "
                    "sample_duration_seconds NUMERIC(6, 2) NOT NULL, "
                    "sample_rms NUMERIC(8, 6) NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "UNIQUE (user_id, organization_id));"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS org_voice_profiles ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "display_name TEXT NOT NULL, "
                    "department_id UUID REFERENCES departments(id) ON DELETE SET NULL, "
                    "note TEXT, "
                    "linked_user_id UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "created_by UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "sample_object_key TEXT, "
                    "embedding vector(256) NOT NULL, "
                    "embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM', "
                    "sample_duration_seconds NUMERIC(6, 2) NOT NULL, "
                    "sample_rms NUMERIC(8, 6) NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now());"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS projects ("
                    "id UUID PRIMARY KEY DEFAULT gen_random_uuid(), "
                    "organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE, "
                    "name TEXT NOT NULL, "
                    "code TEXT, "
                    "description TEXT, "
                    "status TEXT NOT NULL DEFAULT 'ACTIVE', "
                    "manager_user_id UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "department_id UUID REFERENCES departments(id) ON DELETE SET NULL, "
                    "created_by UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "updated_at TIMESTAMPTZ NOT NULL DEFAULT now());"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS project_members ("
                    "project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE, "
                    "user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                    "role TEXT NOT NULL DEFAULT 'MEMBER', "
                    "added_by UUID REFERENCES users(id) ON DELETE SET NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                    "PRIMARY KEY (project_id, user_id));"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE meetings "
                    "ADD COLUMN IF NOT EXISTS project_id UUID REFERENCES projects(id) ON DELETE SET NULL;"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE transcript_chunks "
                    "ADD COLUMN IF NOT EXISTS project_id UUID REFERENCES projects(id) ON DELETE SET NULL, "
                    "ADD COLUMN IF NOT EXISTS chunk_type TEXT NOT NULL DEFAULT 'TRANSCRIPT';"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE users "
                    "ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE, "
                    "ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ;"
                )
            )
            await connection.execute(
                text(
                    "DO $$ DECLARE con_name TEXT; BEGIN "
                    "FOR con_name IN "
                    "  SELECT conname FROM pg_constraint "
                    "  WHERE conrelid = 'organization_memberships'::regclass "
                    "    AND contype = 'c' AND pg_get_constraintdef(oid) ILIKE '%role%' "
                    "LOOP EXECUTE format('ALTER TABLE organization_memberships DROP CONSTRAINT IF EXISTS %I', con_name); "
                    "END LOOP; END $$;"
                )
            )
            await connection.execute(
                text(
                    "UPDATE organization_memberships "
                    "SET role = CASE "
                    "  WHEN role IN ('OWNER', 'ADMIN') THEN 'ADMIN' "
                    "  WHEN role = 'HOST' THEN 'MANAGER' "
                    "  ELSE 'MEMBER' END "
                    "WHERE role NOT IN ('ADMIN', 'MANAGER', 'MEMBER');"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE organization_memberships "
                    "ADD CONSTRAINT organization_memberships_role_check "
                    "CHECK (role IN ('ADMIN', 'MANAGER', 'MEMBER'));"
                )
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
                    "VALUES (:organization_id, :user_id, 'ADMIN') ON CONFLICT DO NOTHING"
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
                        "VALUES (:organization_id, :user_id, 'ADMIN') ON CONFLICT DO NOTHING"
                    ),
                    {"organization_id": organization, "user_id": lead_id},
                )

            self.organization_id = organization
            self.user_id = user

    async def add(self, record: MeetingRecord) -> MeetingRecord:
        """Thêm bản ghi vào repository để các bước sau truy xuất được tại PostgreSQL."""
        await self._ensure_defaults()
        org_uuid = UUID(record.organization_id) if record.organization_id else self.organization_id
        creator_uuid = UUID(record.created_by) if record.created_by else self.user_id
        dept_uuid = UUID(record.department_id) if record.department_id else None
        project_uuid = UUID(record.project_id) if record.project_id else None
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO meetings "
                    "(id, organization_id, project_id, department_id, visibility, title, anchor_datetime, "
                    "operational_mode, status, pipeline_revision, created_by) "
                    "VALUES (:id, :organization_id, :project_id, :department_id, :visibility, :title, :anchor_datetime, "
                    ":operational_mode, :status, :pipeline_revision, :created_by)"
                ),
                {
                    "id": UUID(record.meeting_id),
                    "organization_id": org_uuid,
                    "project_id": project_uuid,
                    "department_id": dept_uuid,
                    "visibility": record.visibility,
                    "title": record.title,
                    "anchor_datetime": record.anchor_datetime,
                    "operational_mode": record.operational_mode.value,
                    "status": record.status.value,
                    "pipeline_revision": record.pipeline_revision,
                    "created_by": creator_uuid,
                },
            )
        return record

    async def get(self, meeting_id: str) -> MeetingRecord | None:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại PostgreSQL."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT id, title, anchor_datetime, operational_mode, status, pipeline_revision, "
                        "organization_id, created_by, project_id, department_id, visibility "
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
                organization_id=str(row["organization_id"]),
                created_by=str(row["created_by"]),
                project_id=str(row["project_id"]) if row["project_id"] else None,
                department_id=str(row["department_id"]) if row["department_id"] else None,
                visibility=str(row["visibility"] or "ORG_ALL"),
                summary=summary_row["output_json"] if summary_row else None,
                rejected_items=(summary_row["rejected_items"] if summary_row else []) or [],
                review_status=summary_row["status"] if summary_row else "DRAFT",
                utterances=await self.get_utterances(meeting_id),
            )

    async def list(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        organization_id: str | None = None,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        actor_department_id: str | None = None,
        project_id: str | None = None,
        allowed_project_ids: set[str] | None = None,
    ) -> List[MeetingRecord]:
        """Liệt kê bản ghi theo bộ lọc tổ chức, dự án, phòng ban và giới hạn phân trang tại PostgreSQL."""
        conditions = []
        params: dict[str, object] = {"limit": limit, "offset": offset}
        if organization_id is not None:
            conditions.append("organization_id = :org_id")
            params["org_id"] = UUID(organization_id)
            if project_id is not None:
                conditions.append("project_id = :project_id")
                params["project_id"] = UUID(project_id)
            elif actor_role != "ADMIN":
                non_project_clauses = ["visibility = 'ORG_ALL'", "created_by = :actor_id"]
                if actor_department_id is not None:
                    non_project_clauses.append("(visibility = 'DEPARTMENT' AND department_id = :dept_id)")
                    params["dept_id"] = UUID(actor_department_id)
                params["actor_id"] = UUID(actor_user_id) if actor_user_id else None
                non_project_expr = f"(project_id IS NULL AND ({' OR '.join(non_project_clauses)}))"
                if allowed_project_ids:
                    proj_placeholders = ", ".join(f":pid_{idx}" for idx in range(len(allowed_project_ids)))
                    for idx, pid in enumerate(sorted(allowed_project_ids)):
                        params[f"pid_{idx}"] = UUID(pid)
                    conditions.append(f"({non_project_expr} OR project_id IN ({proj_placeholders}))")
                else:
                    conditions.append(non_project_expr)
        where_clause = f"WHERE {' AND '.join(conditions)} " if conditions else ""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        f"SELECT id FROM meetings {where_clause}"
                        "ORDER BY anchor_datetime DESC, created_at DESC LIMIT :limit OFFSET :offset"
                    ),
                    params,
                )
            ).scalars().all()
        records = [await self.get(str(meeting_id)) for meeting_id in rows]
        return [record for record in records if record is not None]

    async def update_meeting_metadata(
        self,
        meeting_id: str,
        *,
        title: str | None = None,
        project_id_provided: bool = False,
        project_id: str | None = None,
    ) -> MeetingRecord | None:
        """Cập nhật tiêu đề hoặc dự án của cuộc họp và đồng bộ project_id sang transcript_chunks."""
        updates = ["updated_at = now()"]
        params: dict[str, object] = {"id": UUID(meeting_id)}
        if title is not None:
            updates.append("title = :title")
            params["title"] = title
        if project_id_provided:
            updates.append("project_id = :project_id")
            params["project_id"] = UUID(project_id) if project_id else None
        async with self.engine.begin() as connection:
            updated = (
                await connection.execute(
                    text(f"UPDATE meetings SET {', '.join(updates)} WHERE id = :id RETURNING id"),
                    params,
                )
            ).scalar_one_or_none()
            if updated is None:
                return None
            if project_id_provided:
                await connection.execute(
                    text("UPDATE transcript_chunks SET project_id = :project_id WHERE meeting_id = :id"),
                    {"id": UUID(meeting_id), "project_id": UUID(project_id) if project_id else None},
                )
        return await self.get(meeting_id)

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
                    speaker_id = (await connection.execute(text(
                        "INSERT INTO speakers (meeting_id,provider_label) VALUES (:id,:label) "
                        "ON CONFLICT (meeting_id,provider_label) DO UPDATE SET provider_label=EXCLUDED.provider_label RETURNING id"
                    ), {"id": UUID(meeting_id), "label": row["speakerLabel"]})).scalar_one()
                await connection.execute(
                    text(
                        "INSERT INTO utterances (meeting_id, source_id, start_time_seconds, end_time_seconds, text, speaker_id) "
                        "VALUES (:meeting_id, :source_id, :start_time, :end_time, :text, :speaker_id)"
                    ),
                    {"meeting_id": UUID(meeting_id), "source_id": row["sourceId"], "start_time": row["startTime"], "end_time": row["endTime"], "text": row["text"], "speaker_id": speaker_id},
                )

    async def get_utterances(self, meeting_id: str) -> List[dict[str, object]]:
        """Trả về utterances từ postgres cuộc họp repository kèm danh tính người nói (nếu có)."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT u.source_id, u.start_time_seconds, u.end_time_seconds, u.text, "
                        "u.is_retracted, s.provider_label, s.display_name, s.user_id, "
                        "s.identity_source, s.match_score "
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
                "speakerDisplayName": row["display_name"],
                "speakerUserId": str(row["user_id"]) if row["user_id"] else None,
                "identitySource": row["identity_source"],
                "matchScore": float(row["match_score"]) if row["match_score"] is not None else None,
                "text": row["text"],
                "isRetracted": row["is_retracted"],
            }
            for row in rows
        ]

    async def list_speakers(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê các nhãn speaker và danh tính được gán trong cuộc họp."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT provider_label, display_name, user_id, identity_source, match_score "
                        "FROM speakers WHERE meeting_id = :id ORDER BY provider_label ASC"
                    ),
                    {"id": UUID(meeting_id)},
                )
            ).mappings().all()
        return [
            {
                "providerLabel": str(row["provider_label"]),
                "displayName": row["display_name"],
                "userId": str(row["user_id"]) if row["user_id"] else None,
                "identitySource": str(row["identity_source"] or "UNASSIGNED"),
                "matchScore": float(row["match_score"]) if row["match_score"] is not None else None,
            }
            for row in rows
        ]

    async def assign_speaker(
        self,
        meeting_id: str,
        provider_label: str,
        *,
        user_id: str | None,
        display_name: str | None,
        identity_source: str = "MANUAL",
    ) -> dict[str, object]:
        """Gán thủ công nhãn speaker trong cuộc họp tới nhân viên hoặc tên hiển thị."""
        user_uuid = UUID(user_id) if user_id else None
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO speakers (meeting_id, provider_label, display_name, user_id, identity_source, match_score) "
                    "VALUES (:id, :label, :name, :user_id, :source, NULL) "
                    "ON CONFLICT (meeting_id, provider_label) DO UPDATE "
                    "SET display_name = EXCLUDED.display_name, user_id = EXCLUDED.user_id, "
                    "identity_source = EXCLUDED.identity_source, match_score = NULL"
                ),
                {
                    "id": UUID(meeting_id),
                    "label": provider_label,
                    "name": display_name,
                    "user_id": user_uuid,
                    "source": identity_source,
                },
            )
        return {
            "providerLabel": provider_label,
            "displayName": display_name,
            "userId": user_id,
            "identitySource": identity_source,
            "matchScore": None,
        }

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

    _USER_SELECT = (
        "SELECT u.id, u.email, u.password_hash, u.display_name, u.deleted_at, "
        "COALESCE(u.must_change_password, FALSE) AS must_change_password, "
        "m.organization_id, o.name AS organization_name, m.role, "
        "o.workspace_type, o.company_code, o.require_voice_enrollment, "
        "m.department_id, d.name AS department_name, m.status AS membership_status, "
        "(vp.id IS NOT NULL) AS voice_enrollment_completed "
        "FROM users u "
        "JOIN organization_memberships m ON u.id = m.user_id "
        "JOIN organizations o ON m.organization_id = o.id "
        "LEFT JOIN departments d ON m.department_id = d.id "
        "LEFT JOIN user_voice_profiles vp ON vp.user_id = u.id AND vp.organization_id = o.id "
    )

    def __init__(self, engine: AsyncEngine) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        self.engine = engine

    @staticmethod
    def _row_to_user_record(row) -> object:
        from modules.identity.models import UserRecord

        raw_role = str(row["role"])
        role = "ADMIN" if raw_role in {"OWNER", "ADMIN"} else ("MANAGER" if raw_role in {"HOST", "MANAGER"} else "MEMBER")
        require_voice = bool(row["require_voice_enrollment"]) and role != "ADMIN"
        status_value = "REMOVED" if row["deleted_at"] is not None else str(row["membership_status"])
        return UserRecord(
            id=str(row["id"]),
            email=str(row["email"]),
            password_hash=str(row["password_hash"]) if row["password_hash"] else None,
            display_name=str(row["display_name"]),
            organization_id=str(row["organization_id"]),
            organization_name=str(row["organization_name"]),
            role=role,
            workspace_type=str(row["workspace_type"]),
            company_code=str(row["company_code"]) if row["company_code"] else None,
            department_id=str(row["department_id"]) if row["department_id"] else None,
            department_name=str(row["department_name"]) if row["department_name"] else None,
            membership_status=status_value,
            voice_enrollment_required=require_voice,
            voice_enrollment_completed=bool(row["voice_enrollment_completed"]),
            must_change_password=bool(row.get("must_change_password", False)),
        )

    async def get_by_email(self, email: str):
        """Trả về by email từ postgres danh tính repository."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(self._USER_SELECT + "WHERE LOWER(u.email) = LOWER(:email) LIMIT 1"),
                    {"email": email},
                )
            ).mappings().one_or_none()
            return self._row_to_user_record(row) if row is not None else None

    async def get_by_id(self, user_id: str):
        """Trả về by id từ postgres danh tính repository."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(self._USER_SELECT + "WHERE u.id = :id LIMIT 1"),
                    {"id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            return self._row_to_user_record(row) if row is not None else None

    async def _load_organization_details(self, connection, where_clause: str, params: dict[str, object]):
        from modules.identity.models import DepartmentRecord, OrganizationRecord

        org_row = (
            await connection.execute(
                text(
                    "SELECT id, name, slug, workspace_type, company_code, "
                    "require_member_approval, require_voice_enrollment "
                    f"FROM organizations WHERE {where_clause} LIMIT 1"
                ),
                params,
            )
        ).mappings().one_or_none()
        if org_row is None:
            return None

        dept_rows = (
            await connection.execute(
                text(
                    "SELECT d.id, d.organization_id, d.name, d.slug, "
                    "COUNT(m.user_id) FILTER (WHERE m.status = 'ACTIVE') AS member_count "
                    "FROM departments d "
                    "LEFT JOIN organization_memberships m ON m.department_id = d.id AND m.organization_id = d.organization_id "
                    "WHERE d.organization_id = :org_id "
                    "GROUP BY d.id ORDER BY d.created_at ASC, d.name ASC"
                ),
                {"org_id": org_row["id"]},
            )
        ).mappings().all()
        counts = (
            await connection.execute(
                text(
                    "SELECT "
                    "COUNT(*) FILTER (WHERE status = 'ACTIVE') AS active_count, "
                    "COUNT(*) FILTER (WHERE status = 'PENDING') AS pending_count "
                    "FROM organization_memberships WHERE organization_id = :org_id"
                ),
                {"org_id": org_row["id"]},
            )
        ).mappings().one()
        departments = tuple(
            DepartmentRecord(
                id=str(row["id"]),
                organization_id=str(row["organization_id"]),
                name=str(row["name"]),
                slug=str(row["slug"]),
                member_count=int(row["member_count"] or 0),
            )
            for row in dept_rows
        )
        return OrganizationRecord(
            id=str(org_row["id"]),
            name=str(org_row["name"]),
            slug=str(org_row["slug"]),
            workspace_type=str(org_row["workspace_type"]),
            company_code=str(org_row["company_code"]),
            require_member_approval=bool(org_row["require_member_approval"]),
            require_voice_enrollment=bool(org_row["require_voice_enrollment"]),
            departments=departments,
            member_count=int(counts["active_count"] or 0),
            pending_count=int(counts["pending_count"] or 0),
        )

    async def get_organization_by_code(self, company_code: str):
        """Tra cứu tổ chức và danh sách phòng ban theo mã doanh nghiệp."""
        from modules.identity.codes import normalize_company_code

        normalized = normalize_company_code(company_code)
        async with self.engine.connect() as connection:
            return await self._load_organization_details(
                connection, "UPPER(company_code) = :code", {"code": normalized}
            )

    async def get_organization_details(self, org_id: str):
        """Trả về thông tin chi tiết tổ chức kèm phòng ban và thống kê thành viên."""
        async with self.engine.connect() as connection:
            return await self._load_organization_details(connection, "id = :org_id", {"org_id": UUID(org_id)})

    async def update_organization(
        self,
        org_id: str,
        *,
        name: str | None = None,
        require_member_approval: bool | None = None,
        require_voice_enrollment: bool | None = None,
    ):
        """Cập nhật tên và chính sách phê duyệt/giọng nói của tổ chức."""
        updates = []
        params: dict[str, object] = {"org_id": UUID(org_id)}
        if name is not None:
            updates.append("name = :name")
            params["name"] = name
        if require_member_approval is not None:
            updates.append("require_member_approval = :approval")
            params["approval"] = require_member_approval
        if require_voice_enrollment is not None:
            updates.append("require_voice_enrollment = :voice")
            params["voice"] = require_voice_enrollment
        async with self.engine.begin() as connection:
            if updates:
                await connection.execute(
                    text(f"UPDATE organizations SET {', '.join(updates)} WHERE id = :org_id"),
                    params,
                )
            return await self._load_organization_details(connection, "id = :org_id", {"org_id": UUID(org_id)})

    async def rotate_company_code(self, org_id: str):
        """Tạo mã doanh nghiệp mới và thu hồi mã cũ."""
        from modules.identity.codes import generate_company_code

        async with self.engine.begin() as connection:
            workspace_type = (
                await connection.execute(
                    text("SELECT workspace_type FROM organizations WHERE id = :org_id LIMIT 1"),
                    {"org_id": UUID(org_id)},
                )
            ).scalar_one_or_none()
            if workspace_type is None:
                return None
            new_code = ""
            for _ in range(10):
                candidate = generate_company_code(str(workspace_type))
                exists = (
                    await connection.execute(
                        text("SELECT 1 FROM organizations WHERE company_code = :code LIMIT 1"),
                        {"code": candidate},
                    )
                ).scalar_one_or_none()
                if exists is None:
                    new_code = candidate
                    break
            if not new_code:
                raise RuntimeError("Could not generate unique company code")
            await connection.execute(
                text("UPDATE organizations SET company_code = :code WHERE id = :org_id"),
                {"code": new_code, "org_id": UUID(org_id)},
            )
            return await self._load_organization_details(connection, "id = :org_id", {"org_id": UUID(org_id)})

    async def list_departments(self, org_id: str):
        """Liệt kê phòng ban trong tổ chức."""
        org = await self.get_organization_details(org_id)
        return list(org.departments) if org else []

    async def create_department(self, org_id: str, name: str):
        """Thêm phòng ban mới vào tổ chức."""
        from modules.identity.codes import unique_department_slug
        from modules.identity.models import DepartmentRecord

        async with self.engine.begin() as connection:
            rows = (
                await connection.execute(
                    text("SELECT name, slug FROM departments WHERE organization_id = :org_id"),
                    {"org_id": UUID(org_id)},
                )
            ).mappings().all()
            if any(str(row["name"]).lower() == name.lower() for row in rows):
                raise ValueError("DEPARTMENT_ALREADY_EXISTS")
            used_slugs = {str(row["slug"]) for row in rows}
            dept_slug = unique_department_slug(name, used_slugs)
            dept_id = (
                await connection.execute(
                    text(
                        "INSERT INTO departments (organization_id, name, slug) "
                        "VALUES (:org_id, :name, :slug) RETURNING id"
                    ),
                    {"org_id": UUID(org_id), "name": name, "slug": dept_slug},
                )
            ).scalar_one()
            return DepartmentRecord(
                id=str(dept_id),
                organization_id=org_id,
                name=name,
                slug=dept_slug,
                member_count=0,
            )

    async def update_department(self, org_id: str, department_id: str, name: str):
        """Đổi tên phòng ban trong tổ chức."""
        from modules.identity.codes import unique_department_slug

        async with self.engine.begin() as connection:
            rows = (
                await connection.execute(
                    text("SELECT id, name, slug FROM departments WHERE organization_id = :org_id"),
                    {"org_id": UUID(org_id)},
                )
            ).mappings().all()
            target = next((row for row in rows if str(row["id"]) == department_id), None)
            if target is None:
                return None
            if any(str(row["id"]) != department_id and str(row["name"]).lower() == name.lower() for row in rows):
                raise ValueError("DEPARTMENT_ALREADY_EXISTS")
            used_slugs = {str(row["slug"]) for row in rows if str(row["id"]) != department_id}
            new_slug = unique_department_slug(name, used_slugs)
            await connection.execute(
                text(
                    "UPDATE departments SET name = :name, slug = :slug "
                    "WHERE id = :dept_id AND organization_id = :org_id"
                ),
                {"name": name, "slug": new_slug, "dept_id": UUID(department_id), "org_id": UUID(org_id)},
            )
        return next((d for d in await self.list_departments(org_id) if d.id == department_id), None)

    async def delete_department(self, org_id: str, department_id: str, *, unassign_members: bool = False) -> bool:
        """Xóa phòng ban trong tổ chức."""
        async with self.engine.begin() as connection:
            exists = (
                await connection.execute(
                    text("SELECT 1 FROM departments WHERE id = :dept_id AND organization_id = :org_id LIMIT 1"),
                    {"dept_id": UUID(department_id), "org_id": UUID(org_id)},
                )
            ).scalar_one_or_none()
            if exists is None:
                return False
            count = (
                await connection.execute(
                    text(
                        "SELECT COUNT(*) FROM organization_memberships "
                        "WHERE organization_id = :org_id AND department_id = :dept_id AND status != 'REMOVED'"
                    ),
                    {"org_id": UUID(org_id), "dept_id": UUID(department_id)},
                )
            ).scalar_one()
            if count and not unassign_members:
                raise ValueError("DEPARTMENT_HAS_MEMBERS")
            if count:
                await connection.execute(
                    text(
                        "UPDATE organization_memberships SET department_id = NULL "
                        "WHERE organization_id = :org_id AND department_id = :dept_id"
                    ),
                    {"org_id": UUID(org_id), "dept_id": UUID(department_id)},
                )
            await connection.execute(
                text("DELETE FROM departments WHERE id = :dept_id AND organization_id = :org_id"),
                {"dept_id": UUID(department_id), "org_id": UUID(org_id)},
            )
            return True

    async def list_members(self, org_id: str, *, status: str | None = None, department_id: str | None = None):
        """Liệt kê nhân viên trong doanh nghiệp theo trạng thái và phòng ban."""
        conditions = ["m.organization_id = :org_id"]
        params: dict[str, object] = {"org_id": UUID(org_id)}
        if status:
            conditions.append("m.status = :status")
            params["status"] = status
        if department_id:
            conditions.append("m.department_id = :dept_id")
            params["dept_id"] = UUID(department_id)
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(self._USER_SELECT + f"WHERE {' AND '.join(conditions)} ORDER BY u.created_at ASC"),
                    params,
                )
            ).mappings().all()
            return [self._row_to_user_record(row) for row in rows]

    async def get_member(self, org_id: str, user_id: str):
        """Tìm thành viên trong phạm vi doanh nghiệp."""
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(self._USER_SELECT + "WHERE m.organization_id = :org_id AND u.id = :user_id LIMIT 1"),
                    {"org_id": UUID(org_id), "user_id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            return self._row_to_user_record(row) if row is not None else None

    async def approve_member(self, org_id: str, user_id: str, *, actor_user_id: str):
        """Duyệt nhân viên từ PENDING sang ACTIVE."""
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT status FROM organization_memberships "
                        "WHERE organization_id = :org_id AND user_id = :user_id FOR UPDATE"
                    ),
                    {"org_id": UUID(org_id), "user_id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            if row["status"] == "REMOVED":
                raise ValueError("MEMBER_REMOVED")
            await connection.execute(
                text(
                    "UPDATE organization_memberships "
                    "SET status = 'ACTIVE', approved_by = :actor_id, approved_at = now() "
                    "WHERE organization_id = :org_id AND user_id = :user_id"
                ),
                {"org_id": UUID(org_id), "user_id": UUID(user_id), "actor_id": UUID(actor_user_id)},
            )
        return await self.get_member(org_id, user_id)

    async def update_member(
        self,
        org_id: str,
        user_id: str,
        *,
        department_id_provided: bool,
        department_id: str | None,
        role: str | None,
    ):
        """Cập nhật phòng ban hoặc vai trò thành viên trong cùng tổ chức."""
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT role, status FROM organization_memberships "
                        "WHERE organization_id = :org_id AND user_id = :user_id FOR UPDATE"
                    ),
                    {"org_id": UUID(org_id), "user_id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            if row["status"] == "REMOVED":
                raise ValueError("MEMBER_REMOVED")
            if role is not None and row["role"] == "ADMIN" and role != "ADMIN":
                admin_count = (
                    await connection.execute(
                        text(
                            "SELECT COUNT(*) FROM organization_memberships "
                            "WHERE organization_id = :org_id AND status = 'ACTIVE' AND role = 'ADMIN'"
                        ),
                        {"org_id": UUID(org_id)},
                    )
                ).scalar_one()
                if admin_count <= 1:
                    raise ValueError("LAST_ADMIN_CANNOT_BE_DEMOTED")
            updates = []
            params: dict[str, object] = {"org_id": UUID(org_id), "user_id": UUID(user_id)}
            if department_id_provided:
                if department_id is not None:
                    dept_exists = (
                        await connection.execute(
                            text(
                                "SELECT 1 FROM departments WHERE id = :dept_id AND organization_id = :org_id LIMIT 1"
                            ),
                            {"dept_id": UUID(department_id), "org_id": UUID(org_id)},
                        )
                    ).scalar_one_or_none()
                    if dept_exists is None:
                        raise ValueError("DEPARTMENT_NOT_FOUND")
                    params["dept_id"] = UUID(department_id)
                else:
                    params["dept_id"] = None
                updates.append("department_id = :dept_id")
            if role is not None:
                updates.append("role = :role")
                params["role"] = role
            if updates:
                await connection.execute(
                    text(
                        f"UPDATE organization_memberships SET {', '.join(updates)} "
                        "WHERE organization_id = :org_id AND user_id = :user_id"
                    ),
                    params,
                )
        return await self.get_member(org_id, user_id)

    async def remove_member(self, org_id: str, user_id: str, *, actor_user_id: str):
        """Xóa mềm nhân viên khỏi doanh nghiệp, xóa voiceprint và ghi audit event."""
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT role, status FROM organization_memberships "
                        "WHERE organization_id = :org_id AND user_id = :user_id FOR UPDATE"
                    ),
                    {"org_id": UUID(org_id), "user_id": UUID(user_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            if row["role"] == "ADMIN" and row["status"] == "ACTIVE":
                admin_count = (
                    await connection.execute(
                        text(
                            "SELECT COUNT(*) FROM organization_memberships "
                            "WHERE organization_id = :org_id AND status = 'ACTIVE' AND role = 'ADMIN'"
                        ),
                        {"org_id": UUID(org_id)},
                    )
                ).scalar_one()
                if admin_count <= 1:
                    raise ValueError("LAST_ADMIN_CANNOT_BE_REMOVED")
            await connection.execute(
                text(
                    "UPDATE organization_memberships "
                    "SET status = 'REMOVED', removed_by = :actor_id, removed_at = now() "
                    "WHERE organization_id = :org_id AND user_id = :user_id"
                ),
                {"org_id": UUID(org_id), "user_id": UUID(user_id), "actor_id": UUID(actor_user_id)},
            )
            remaining_active = (
                await connection.execute(
                    text(
                        "SELECT COUNT(*) FROM organization_memberships "
                        "WHERE user_id = :user_id AND status != 'REMOVED'"
                    ),
                    {"user_id": UUID(user_id)},
                )
            ).scalar_one()
            if remaining_active == 0:
                await connection.execute(
                    text("UPDATE users SET deleted_at = now() WHERE id = :user_id"),
                    {"user_id": UUID(user_id)},
                )
            await connection.execute(
                text("DELETE FROM user_voice_profiles WHERE user_id = :user_id AND organization_id = :org_id"),
                {"user_id": UUID(user_id), "org_id": UUID(org_id)},
            )
            await connection.execute(
                text(
                    "INSERT INTO audit_events (organization_id, actor_user_id, event_type, payload) "
                    "VALUES (:org_id, :actor_id, 'MEMBER_REMOVED', CAST(:payload AS jsonb))"
                ),
                {
                    "org_id": UUID(org_id),
                    "actor_id": UUID(actor_user_id),
                    "payload": json.dumps({"removedUserId": user_id}),
                },
            )
        return await self.get_member(org_id, user_id)

    async def create(
        self,
        email: str,
        password_hash: str,
        display_name: str,
        organization_name: str | None = None,
    ):
        """Tạo bản ghi mới theo flow đăng ký cơ bản (TEAM mặc định)."""
        org_name = organization_name or f"Nhóm của {display_name}"
        return await self.create_organization_account(
            workspace_type="TEAM",
            organization_name=org_name,
            departments=[],
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            require_member_approval=False,
            require_voice_enrollment=False,
            role="ADMIN",
        )

    async def create_organization_account(
        self,
        *,
        workspace_type: str,
        organization_name: str,
        departments: list[str],
        email: str,
        password_hash: str,
        display_name: str,
        require_member_approval: bool,
        require_voice_enrollment: bool,
        role: str,
    ):
        """Tạo mới doanh nghiệp/team, phòng ban khởi tạo và tài khoản quản trị."""
        from uuid import uuid4
        from modules.identity.codes import generate_company_code, slugify_name
        from modules.identity.models import UserRecord

        org_slug = f"org-{uuid4().hex[:8]}"
        async with self.engine.begin() as connection:
            company_code = ""
            for _ in range(10):
                candidate = generate_company_code(workspace_type)
                exists = (
                    await connection.execute(
                        text("SELECT 1 FROM organizations WHERE company_code = :code LIMIT 1"),
                        {"code": candidate},
                    )
                ).scalar_one_or_none()
                if exists is None:
                    company_code = candidate
                    break
            if not company_code:
                raise RuntimeError("Could not generate unique company code")

            org_id = (
                await connection.execute(
                    text(
                        "INSERT INTO organizations "
                        "(name, slug, workspace_type, company_code, require_member_approval, require_voice_enrollment) "
                        "VALUES (:name, :slug, :workspace_type, :company_code, :approval, :voice) RETURNING id"
                    ),
                    {
                        "name": organization_name,
                        "slug": org_slug,
                        "workspace_type": workspace_type,
                        "company_code": company_code,
                        "approval": require_member_approval,
                        "voice": require_voice_enrollment,
                    },
                )
            ).scalar_one()

            used_slugs: set[str] = set()
            for raw_name in departments:
                base_slug = slugify_name(raw_name)
                dept_slug = base_slug
                suffix = 2
                while dept_slug in used_slugs:
                    dept_slug = f"{base_slug}-{suffix}"
                    suffix += 1
                used_slugs.add(dept_slug)
                await connection.execute(
                    text(
                        "INSERT INTO departments (organization_id, name, slug) "
                        "VALUES (:org_id, :name, :slug)"
                    ),
                    {"org_id": org_id, "name": raw_name, "slug": dept_slug},
                )

            user_id = (
                await connection.execute(
                    text("INSERT INTO users (email, display_name, password_hash) VALUES (:email, :name, :hash) RETURNING id"),
                    {"email": email.lower(), "name": display_name, "hash": password_hash},
                )
            ).scalar_one()
            await connection.execute(
                text(
                    "INSERT INTO organization_memberships (organization_id, user_id, role, status) "
                    "VALUES (:org_id, :user_id, :role, 'ACTIVE')"
                ),
                {"org_id": org_id, "user_id": user_id, "role": role},
            )
            return UserRecord(
                id=str(user_id),
                email=email.lower(),
                password_hash=password_hash,
                display_name=display_name,
                organization_id=str(org_id),
                organization_name=organization_name,
                role=role,
                workspace_type=workspace_type,
                company_code=company_code,
                membership_status="ACTIVE",
                voice_enrollment_required=False,
                voice_enrollment_completed=False,
            )

    async def create_member_account(
        self,
        *,
        organization_id: str,
        department_id: str | None,
        email: str,
        password_hash: str,
        display_name: str,
        membership_status: str,
        role: str = "MEMBER",
        must_change_password: bool = False,
        actor_user_id: str | None = None,
    ):
        """Tạo tài khoản nhân viên/thành viên tham gia tổ chức hiện có."""
        from modules.identity.models import UserRecord

        async with self.engine.begin() as connection:
            org_row = (
                await connection.execute(
                    text(
                        "SELECT id, name, workspace_type, company_code, require_voice_enrollment "
                        "FROM organizations WHERE id = :org_id LIMIT 1"
                    ),
                    {"org_id": UUID(organization_id)},
                )
            ).mappings().one()
            dept_name: str | None = None
            dept_uuid: UUID | None = UUID(department_id) if department_id else None
            if dept_uuid is not None:
                dept_name = (
                    await connection.execute(
                        text(
                            "SELECT name FROM departments WHERE id = :dept_id AND organization_id = :org_id LIMIT 1"
                        ),
                        {"dept_id": dept_uuid, "org_id": UUID(organization_id)},
                    )
                ).scalar_one_or_none()
                if dept_name is None:
                    raise ValueError("DEPARTMENT_NOT_FOUND")

            user_id = (
                await connection.execute(
                    text(
                        "INSERT INTO users (email, display_name, password_hash, must_change_password) "
                        "VALUES (:email, :name, :hash, :must_change) RETURNING id"
                    ),
                    {
                        "email": email.lower(),
                        "name": display_name,
                        "hash": password_hash,
                        "must_change": must_change_password,
                    },
                )
            ).scalar_one()
            await connection.execute(
                text(
                    "INSERT INTO organization_memberships "
                    "(organization_id, user_id, department_id, role, status, approved_by, approved_at) "
                    "VALUES (:org_id, :user_id, :dept_id, :role, :status, :approved_by, "
                    "CASE WHEN :status = 'ACTIVE' THEN now() ELSE NULL END)"
                ),
                {
                    "org_id": UUID(organization_id),
                    "user_id": user_id,
                    "dept_id": dept_uuid,
                    "role": role,
                    "status": membership_status,
                    "approved_by": UUID(actor_user_id) if actor_user_id else None,
                },
            )
            if actor_user_id:
                await connection.execute(
                    text(
                        "INSERT INTO audit_events (organization_id, actor_user_id, event_type, payload) "
                        "VALUES (:org_id, :actor_id, 'MEMBER_CREATED', CAST(:payload AS jsonb))"
                    ),
                    {
                        "org_id": UUID(organization_id),
                        "actor_id": UUID(actor_user_id),
                        "payload": json.dumps(
                            {
                                "createdUserId": str(user_id),
                                "email": email.lower(),
                                "role": role,
                                "departmentId": str(dept_uuid) if dept_uuid else None,
                            }
                        ),
                    },
                )
            return UserRecord(
                id=str(user_id),
                email=email.lower(),
                password_hash=password_hash,
                display_name=display_name,
                organization_id=str(org_row["id"]),
                organization_name=str(org_row["name"]),
                role=role,
                workspace_type=str(org_row["workspace_type"]),
                company_code=str(org_row["company_code"]),
                department_id=str(dept_uuid) if dept_uuid else None,
                department_name=str(dept_name) if dept_name else None,
                membership_status=membership_status,
                voice_enrollment_required=bool(org_row["require_voice_enrollment"]) and role != "ADMIN",
                voice_enrollment_completed=False,
                must_change_password=must_change_password,
            )

    async def update_user_password(
        self,
        user_id: str,
        *,
        password_hash: str,
        must_change_password: bool,
    ) -> bool:
        """Cập nhật mật khẩu và cờ bắt buộc đổi mật khẩu của người dùng."""
        async with self.engine.begin() as connection:
            res = await connection.execute(
                text(
                    "UPDATE users SET password_hash = :hash, must_change_password = :must_change, "
                    "password_changed_at = now() WHERE id = :user_id AND deleted_at IS NULL"
                ),
                {
                    "hash": password_hash,
                    "must_change": must_change_password,
                    "user_id": UUID(user_id),
                },
            )
            return res.rowcount > 0

    async def ensure_bootstrap_admin(
        self,
        *,
        org_name: str,
        email: str,
        password_hash: str,
        display_name: str,
    ):
        """Khởi tạo doanh nghiệp & tài khoản ADMIN đầu tiên nếu email bootstrap chưa tồn tại."""
        existing = await self.get_by_email(email)
        if existing is not None:
            return existing
        return await self.create_organization_account(
            workspace_type="ENTERPRISE",
            organization_name=org_name,
            departments=["Ban Công nghệ thông tin", "Ban Hành chính - Nhân sự"],
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            require_member_approval=False,
            require_voice_enrollment=True,
            role="ADMIN",
        )

    async def get_voice_profile(self, user_id: str, organization_id: str):
        """Đọc hồ sơ giọng nói của nhân viên trong doanh nghiệp."""
        from modules.identity.models import VoiceProfileRecord

        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT user_id, organization_id, sample_object_key, embedding::text AS embedding_text, "
                        "embedding_model, sample_duration_seconds, sample_rms, updated_at "
                        "FROM user_voice_profiles "
                        "WHERE user_id = :user_id AND organization_id = :org_id LIMIT 1"
                    ),
                    {"user_id": UUID(user_id), "org_id": UUID(organization_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            raw_vec = str(row["embedding_text"]).strip("[]")
            embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
            return VoiceProfileRecord(
                user_id=str(row["user_id"]),
                organization_id=str(row["organization_id"]),
                sample_object_key=str(row["sample_object_key"]) if row["sample_object_key"] else None,
                embedding=embedding,
                embedding_model=str(row["embedding_model"]),
                sample_duration_seconds=float(row["sample_duration_seconds"]),
                sample_rms=float(row["sample_rms"]),
                updated_at=row["updated_at"],
            )

    async def upsert_voice_profile(self, profile):
        """Lưu hoặc cập nhật vector giọng nói (pgvector) cho nhân viên."""
        vector_literal = "[" + ",".join(str(float(x)) for x in profile.embedding) + "]"
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO user_voice_profiles "
                    "(user_id, organization_id, sample_object_key, embedding, embedding_model, "
                    "sample_duration_seconds, sample_rms, updated_at) "
                    "VALUES (:user_id, :org_id, :obj_key, CAST(:embedding AS vector), :model, :duration, :rms, now()) "
                    "ON CONFLICT (user_id, organization_id) DO UPDATE "
                    "SET sample_object_key = EXCLUDED.sample_object_key, "
                    "embedding = EXCLUDED.embedding, "
                    "embedding_model = EXCLUDED.embedding_model, "
                    "sample_duration_seconds = EXCLUDED.sample_duration_seconds, "
                    "sample_rms = EXCLUDED.sample_rms, "
                    "updated_at = now()"
                ),
                {
                    "user_id": UUID(profile.user_id),
                    "org_id": UUID(profile.organization_id),
                    "obj_key": profile.sample_object_key,
                    "embedding": vector_literal,
                    "model": profile.embedding_model,
                    "duration": profile.sample_duration_seconds,
                    "rms": profile.sample_rms,
                },
            )
        return await self.get_voice_profile(profile.user_id, profile.organization_id) or profile

    async def delete_voice_profile(self, user_id: str, organization_id: str) -> str | None:
        """Xóa hồ sơ giọng nói của nhân viên và trả về object_key mẫu audio (nếu có)."""
        async with self.engine.begin() as connection:
            object_key = (
                await connection.execute(
                    text(
                        "DELETE FROM user_voice_profiles "
                        "WHERE user_id = :user_id AND organization_id = :org_id "
                        "RETURNING sample_object_key"
                    ),
                    {"user_id": UUID(user_id), "org_id": UUID(organization_id)},
                )
            ).scalar_one_or_none()
        return str(object_key) if object_key else None

    async def list_organization_voice_profiles(
        self,
        organization_id: str,
        *,
        embedding_model: str = "pyannote/wespeaker-voxceleb-resnet34-LM",
    ) -> list[dict[str, object]]:
        """Lấy toàn bộ voiceprint của nhân viên ACTIVE và Danh bạ giọng nói trong đúng doanh nghiệp."""
        async with self.engine.connect() as connection:
            user_rows = (
                await connection.execute(
                    text(
                        "SELECT vp.user_id, u.display_name, m.department_id, vp.embedding::text AS embedding_text "
                        "FROM user_voice_profiles vp "
                        "JOIN organization_memberships m "
                        "  ON m.user_id = vp.user_id AND m.organization_id = vp.organization_id "
                        "JOIN users u ON u.id = vp.user_id "
                        "WHERE vp.organization_id = :org_id "
                        "  AND vp.embedding_model = :model "
                        "  AND m.status = 'ACTIVE' "
                        "  AND u.deleted_at IS NULL "
                        "ORDER BY u.display_name ASC"
                    ),
                    {"org_id": UUID(organization_id), "model": embedding_model},
                )
            ).mappings().all()
            dir_rows = (
                await connection.execute(
                    text(
                        "SELECT id, display_name, department_id, linked_user_id, embedding::text AS embedding_text "
                        "FROM org_voice_profiles "
                        "WHERE organization_id = :org_id "
                        "  AND embedding_model = :model "
                        "ORDER BY display_name ASC"
                    ),
                    {"org_id": UUID(organization_id), "model": embedding_model},
                )
            ).mappings().all()
        results: list[dict[str, object]] = []
        for row in user_rows:
            raw_vec = str(row["embedding_text"] or "").strip("[]")
            embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
            if not embedding:
                continue
            results.append(
                {
                    "userId": str(row["user_id"]),
                    "profileId": f"user:{row['user_id']}",
                    "displayName": str(row["display_name"]),
                    "departmentId": str(row["department_id"]) if row["department_id"] else None,
                    "embedding": embedding,
                }
            )
        for row in dir_rows:
            raw_vec = str(row["embedding_text"] or "").strip("[]")
            embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
            if not embedding:
                continue
            results.append(
                {
                    "userId": str(row["linked_user_id"]) if row["linked_user_id"] else None,
                    "profileId": str(row["id"]),
                    "displayName": str(row["display_name"]),
                    "departmentId": str(row["department_id"]) if row["department_id"] else None,
                    "embedding": embedding,
                }
            )
        return results

    @staticmethod
    def _row_to_org_voice_profile(row):
        from modules.identity.models import OrgVoiceProfileRecord

        raw_vec = str(row["embedding_text"] or "").strip("[]")
        embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
        return OrgVoiceProfileRecord(
            id=str(row["id"]),
            organization_id=str(row["organization_id"]),
            display_name=str(row["display_name"]),
            department_id=str(row["department_id"]) if row["department_id"] else None,
            department_name=str(row["department_name"]) if row["department_name"] else None,
            note=str(row["note"]) if row["note"] is not None else None,
            linked_user_id=str(row["linked_user_id"]) if row["linked_user_id"] else None,
            created_by=str(row["created_by"]) if row["created_by"] else None,
            sample_object_key=str(row["sample_object_key"]) if row["sample_object_key"] else None,
            embedding=embedding,
            embedding_model=str(row["embedding_model"]),
            sample_duration_seconds=float(row["sample_duration_seconds"]),
            sample_rms=float(row["sample_rms"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def create_org_voice_profile(self, profile):
        """Thêm một hồ sơ người nói mới vào Danh bạ giọng nói của tổ chức."""
        vector_literal = "[" + ",".join(str(float(x)) for x in profile.embedding) + "]"
        async with self.engine.begin() as connection:
            inserted_id = (
                await connection.execute(
                    text(
                        "INSERT INTO org_voice_profiles "
                        "(id, organization_id, display_name, department_id, note, linked_user_id, created_by, "
                        "sample_object_key, embedding, embedding_model, sample_duration_seconds, sample_rms, created_at, updated_at) "
                        "VALUES (:id, :org_id, :display_name, :dept_id, :note, :linked_user_id, :created_by, "
                        ":obj_key, CAST(:embedding AS vector), :model, :duration, :rms, now(), now()) "
                        "RETURNING id"
                    ),
                    {
                        "id": UUID(profile.id),
                        "org_id": UUID(profile.organization_id),
                        "display_name": profile.display_name,
                        "dept_id": UUID(profile.department_id) if profile.department_id else None,
                        "note": profile.note,
                        "linked_user_id": UUID(profile.linked_user_id) if profile.linked_user_id else None,
                        "created_by": UUID(profile.created_by) if profile.created_by else None,
                        "obj_key": profile.sample_object_key,
                        "embedding": vector_literal,
                        "model": profile.embedding_model,
                        "duration": profile.sample_duration_seconds,
                        "rms": profile.sample_rms,
                    },
                )
            ).scalar_one()
        return await self.get_org_voice_profile(profile.organization_id, str(inserted_id)) or profile

    async def list_org_voice_profiles(self, organization_id: str) -> list:
        """Liệt kê toàn bộ hồ sơ trong Danh bạ giọng nói của tổ chức."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT vp.id, vp.organization_id, vp.display_name, vp.department_id, d.name AS department_name, "
                        "vp.note, vp.linked_user_id, vp.created_by, vp.sample_object_key, "
                        "vp.embedding::text AS embedding_text, vp.embedding_model, "
                        "vp.sample_duration_seconds, vp.sample_rms, vp.created_at, vp.updated_at "
                        "FROM org_voice_profiles vp "
                        "LEFT JOIN departments d ON d.id = vp.department_id "
                        "WHERE vp.organization_id = :org_id "
                        "ORDER BY vp.updated_at DESC, vp.display_name ASC"
                    ),
                    {"org_id": UUID(organization_id)},
                )
            ).mappings().all()
        return [self._row_to_org_voice_profile(row) for row in rows]

    async def get_org_voice_profile(self, organization_id: str, profile_id: str):
        """Đọc chi tiết 1 hồ sơ trong Danh bạ giọng nói thuộc đúng tổ chức."""
        try:
            pid = UUID(profile_id)
        except ValueError:
            return None
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT vp.id, vp.organization_id, vp.display_name, vp.department_id, d.name AS department_name, "
                        "vp.note, vp.linked_user_id, vp.created_by, vp.sample_object_key, "
                        "vp.embedding::text AS embedding_text, vp.embedding_model, "
                        "vp.sample_duration_seconds, vp.sample_rms, vp.created_at, vp.updated_at "
                        "FROM org_voice_profiles vp "
                        "LEFT JOIN departments d ON d.id = vp.department_id "
                        "WHERE vp.organization_id = :org_id AND vp.id = :pid LIMIT 1"
                    ),
                    {"org_id": UUID(organization_id), "pid": pid},
                )
            ).mappings().one_or_none()
        return self._row_to_org_voice_profile(row) if row is not None else None

    async def update_org_voice_profile(
        self,
        organization_id: str,
        profile_id: str,
        *,
        display_name: str | None = None,
        department_id_provided: bool = False,
        department_id: str | None = None,
        note_provided: bool = False,
        note: str | None = None,
    ):
        """Cập nhật tên, phòng ban hoặc ghi chú của hồ sơ giọng nói trong Danh bạ."""
        try:
            pid = UUID(profile_id)
        except ValueError:
            return None
        updates = ["updated_at = now()"]
        params: dict[str, object] = {"org_id": UUID(organization_id), "pid": pid}
        if display_name is not None:
            updates.append("display_name = :display_name")
            params["display_name"] = display_name
        if department_id_provided:
            updates.append("department_id = :dept_id")
            params["dept_id"] = UUID(department_id) if department_id else None
        if note_provided:
            updates.append("note = :note")
            params["note"] = note
        async with self.engine.begin() as connection:
            updated = (
                await connection.execute(
                    text(
                        f"UPDATE org_voice_profiles SET {', '.join(updates)} "
                        "WHERE organization_id = :org_id AND id = :pid RETURNING id"
                    ),
                    params,
                )
            ).scalar_one_or_none()
        if updated is None:
            return None
        return await self.get_org_voice_profile(organization_id, profile_id)

    async def delete_org_voice_profile(self, organization_id: str, profile_id: str) -> str | None:
        """Xóa hồ sơ giọng nói khỏi Danh bạ và trả về sample_object_key (nếu có)."""
        try:
            pid = UUID(profile_id)
        except ValueError:
            return None
        async with self.engine.begin() as connection:
            row = (
                await connection.execute(
                    text(
                        "DELETE FROM org_voice_profiles "
                        "WHERE organization_id = :org_id AND id = :pid "
                        "RETURNING sample_object_key"
                    ),
                    {"org_id": UUID(organization_id), "pid": pid},
                )
            ).one_or_none()
        if row is None:
            return None
        return str(row[0]) if row[0] else ""

    async def list_organization_voice_profile_details(
        self,
        organization_id: str,
    ) -> list[dict[str, object]]:
        """Đọc metadata chất lượng mẫu giọng + vector nội bộ của toàn bộ nhân viên chưa bị xóa trong doanh nghiệp."""
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT vp.user_id, u.display_name, vp.sample_object_key, "
                        "vp.sample_duration_seconds, vp.sample_rms, vp.updated_at, "
                        "vp.embedding::text AS embedding_text "
                        "FROM user_voice_profiles vp "
                        "JOIN organization_memberships m "
                        "  ON m.user_id = vp.user_id AND m.organization_id = vp.organization_id "
                        "JOIN users u ON u.id = vp.user_id "
                        "WHERE vp.organization_id = :org_id "
                        "  AND m.status IN ('PENDING', 'ACTIVE') "
                        "  AND u.deleted_at IS NULL "
                        "ORDER BY u.display_name ASC"
                    ),
                    {"org_id": UUID(organization_id)},
                )
            ).mappings().all()
        results: list[dict[str, object]] = []
        for row in rows:
            raw_vec = str(row["embedding_text"] or "").strip("[]")
            embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
            results.append(
                {
                    "userId": str(row["user_id"]),
                    "displayName": str(row["display_name"]),
                    "sampleObjectKey": str(row["sample_object_key"]) if row["sample_object_key"] else None,
                    "sampleDurationSeconds": float(row["sample_duration_seconds"]),
                    "sampleRms": float(row["sample_rms"]),
                    "updatedAt": row["updated_at"],
                    "embedding": embedding,
                }
            )
        return results

    async def record_audit_event(
        self,
        organization_id: str,
        actor_user_id: str,
        event_type: str,
        payload: dict[str, object],
    ) -> None:
        """Ghi sự kiện kiểm toán nội bộ doanh nghiệp vào bảng audit_events."""
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO audit_events (organization_id, actor_user_id, event_type, payload) "
                    "VALUES (:org_id, :actor_id, :event_type, CAST(:payload AS jsonb))"
                ),
                {
                    "org_id": UUID(organization_id),
                    "actor_id": UUID(actor_user_id),
                    "event_type": event_type,
                    "payload": json.dumps(payload),
                },
            )

