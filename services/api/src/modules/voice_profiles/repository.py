"""Tầng lưu trữ hồ sơ giọng nói nhân viên cho InMemory và PostgreSQL."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from modules.voice_profiles.models import (
    EnrolledVoiceProfile,
    VoiceProfileRecord,
    VoiceProfileStatus,
    VoiceSampleRecord,
)


class VoiceProfileRepository(Protocol):
    """Giao diện lưu trữ hồ sơ giọng nói cấp tổ chức."""

    async def initialize(self) -> None: ...

    async def create_profile(
        self, profile: VoiceProfileRecord, sample: VoiceSampleRecord
    ) -> VoiceProfileRecord: ...

    async def get_profile(self, profile_id: str) -> VoiceProfileRecord | None: ...

    async def list_profiles(
        self,
        *,
        status: VoiceProfileStatus | None = None,
        search: str | None = None,
        organization_id: str | None = None,
    ) -> list[VoiceProfileRecord]: ...

    async def list_active_enrolled(
        self, *, organization_id: str | None = None
    ) -> list[EnrolledVoiceProfile]: ...

    async def update_profile(
        self,
        profile_id: str,
        *,
        display_name: str | None = None,
        department: str | None = None,
        user_id: str | None = None,
        status: VoiceProfileStatus | None = None,
        reviewed_by: str | None = None,
        reviewed_at: datetime | None = None,
    ) -> VoiceProfileRecord | None: ...

    async def add_sample(
        self,
        profile_id: str,
        sample: VoiceSampleRecord,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None: ...

    async def delete_sample(
        self,
        profile_id: str,
        sample_id: str,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None: ...

    async def delete_profile(self, profile_id: str) -> list[str] | None: ...


class InMemoryVoiceProfileRepository:
    """Kho lưu trữ hồ sơ giọng nói trong bộ nhớ cho local/test."""

    def __init__(self, *, default_organization_id: str = "01918a22-0000-7000-8000-000000000000") -> None:
        self.default_organization_id = default_organization_id
        self._profiles: dict[str, VoiceProfileRecord] = {}

    async def initialize(self) -> None:
        return None

    async def create_profile(
        self, profile: VoiceProfileRecord, sample: VoiceSampleRecord
    ) -> VoiceProfileRecord:
        stored = deepcopy(profile)
        if not stored.organization_id:
            stored.organization_id = self.default_organization_id
        stored.samples = [deepcopy(sample)]
        self._profiles[stored.profile_id] = stored
        return deepcopy(stored)

    async def get_profile(self, profile_id: str) -> VoiceProfileRecord | None:
        record = self._profiles.get(profile_id)
        return deepcopy(record) if record else None

    async def list_profiles(
        self,
        *,
        status: VoiceProfileStatus | None = None,
        search: str | None = None,
        organization_id: str | None = None,
    ) -> list[VoiceProfileRecord]:
        items = list(self._profiles.values())
        if organization_id:
            items = [row for row in items if row.organization_id == organization_id]
        if status:
            items = [row for row in items if row.status == status]
        if search and search.strip():
            needle = search.strip().casefold()
            items = [
                row
                for row in items
                if needle in (row.display_name or "").casefold()
                or needle in (row.department or "").casefold()
            ]
        items.sort(key=lambda row: row.updated_at, reverse=True)
        return [deepcopy(row) for row in items]

    async def list_active_enrolled(
        self, *, organization_id: str | None = None
    ) -> list[EnrolledVoiceProfile]:
        result: list[EnrolledVoiceProfile] = []
        for row in self._profiles.values():
            if organization_id and row.organization_id != organization_id:
                continue
            if row.status == "ACTIVE" and row.display_name and row.centroid_embedding:
                result.append(
                    EnrolledVoiceProfile(
                        profile_id=row.profile_id,
                        display_name=row.display_name,
                        centroid=list(row.centroid_embedding),
                        department=row.department,
                    )
                )
        return result

    async def update_profile(
        self,
        profile_id: str,
        *,
        display_name: str | None = None,
        department: str | None = None,
        user_id: str | None = None,
        status: VoiceProfileStatus | None = None,
        reviewed_by: str | None = None,
        reviewed_at: datetime | None = None,
    ) -> VoiceProfileRecord | None:
        record = self._profiles.get(profile_id)
        if record is None:
            return None
        if display_name is not None:
            record.display_name = display_name.strip() or None
        if department is not None:
            record.department = department.strip() or None
        if user_id is not None:
            record.user_id = user_id.strip() or None
        if status is not None:
            record.status = status
        if reviewed_by is not None:
            record.reviewed_by = reviewed_by
        if reviewed_at is not None:
            record.reviewed_at = reviewed_at
        record.updated_at = datetime.now(UTC)
        return deepcopy(record)

    async def add_sample(
        self,
        profile_id: str,
        sample: VoiceSampleRecord,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None:
        record = self._profiles.get(profile_id)
        if record is None:
            return None
        record.samples.insert(0, deepcopy(sample))
        record.centroid_embedding = list(new_centroid)
        record.sample_count = len(record.samples)
        record.total_duration_seconds = total_duration_seconds
        record.updated_at = datetime.now(UTC)
        return deepcopy(record)

    async def delete_sample(
        self,
        profile_id: str,
        sample_id: str,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None:
        record = self._profiles.get(profile_id)
        if record is None:
            return None
        record.samples = [row for row in record.samples if row.sample_id != sample_id]
        record.centroid_embedding = list(new_centroid)
        record.sample_count = len(record.samples)
        record.total_duration_seconds = total_duration_seconds
        record.updated_at = datetime.now(UTC)
        return deepcopy(record)

    async def delete_profile(self, profile_id: str) -> list[str] | None:
        record = self._profiles.pop(profile_id, None)
        if record is None:
            return None
        return [sample.object_key for sample in record.samples]


class PostgresVoiceProfileRepository:
    """Kho lưu trữ hồ sơ giọng nói trên PostgreSQL."""

    def __init__(
        self,
        engine: AsyncEngine,
        *,
        organization_slug: str = "local",
        organization_name: str = "Local organization",
    ) -> None:
        self.engine = engine
        self.organization_slug = organization_slug
        self.organization_name = organization_name
        self.default_organization_id: UUID | None = None

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS voice_profiles (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                        user_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        display_name TEXT,
                        department TEXT,
                        status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
                            CHECK (status IN ('PENDING_REVIEW', 'ACTIVE', 'ARCHIVED')),
                        embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM',
                        embedding_dim INTEGER NOT NULL DEFAULT 256 CHECK (embedding_dim > 0),
                        centroid_embedding JSONB NOT NULL,
                        sample_count INTEGER NOT NULL DEFAULT 1 CHECK (sample_count >= 1),
                        total_duration_seconds NUMERIC(10, 3) NOT NULL CHECK (total_duration_seconds > 0),
                        created_by UUID REFERENCES users(id) ON DELETE SET NULL,
                        reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
                        reviewed_at TIMESTAMPTZ,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        CHECK (status <> 'ACTIVE' OR (display_name IS NOT NULL AND length(btrim(display_name)) > 0))
                    );
                    """
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS voice_profiles_org_status_idx "
                    "ON voice_profiles (organization_id, status, updated_at DESC);"
                )
            )
            await connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS voice_profile_samples (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        voice_profile_id UUID NOT NULL REFERENCES voice_profiles(id) ON DELETE CASCADE,
                        object_key TEXT NOT NULL UNIQUE,
                        content_type TEXT NOT NULL DEFAULT 'audio/wav',
                        byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
                        sha256 TEXT NOT NULL,
                        duration_seconds NUMERIC(10, 3) NOT NULL CHECK (duration_seconds > 0),
                        rms NUMERIC(8, 6) NOT NULL CHECK (rms >= 0),
                        embedding JSONB NOT NULL,
                        source_meeting_id UUID REFERENCES meetings(id) ON DELETE SET NULL,
                        source_speaker_label TEXT,
                        created_by UUID REFERENCES users(id) ON DELETE SET NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    );
                    """
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS voice_profile_samples_profile_idx "
                    "ON voice_profile_samples (voice_profile_id, created_at DESC);"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE speakers "
                    "ADD COLUMN IF NOT EXISTS voice_profile_id UUID REFERENCES voice_profiles(id) ON DELETE SET NULL;"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE speakers "
                    "ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'DIARIZER';"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE speakers "
                    "ADD COLUMN IF NOT EXISTS match_confidence NUMERIC(5, 4);"
                )
            )
            await connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS speakers_voice_profile_idx "
                    "ON speakers (voice_profile_id) WHERE voice_profile_id IS NOT NULL;"
                )
            )

            org_id = (
                await connection.execute(
                    text("SELECT id FROM organizations WHERE slug = :slug LIMIT 1"),
                    {"slug": self.organization_slug},
                )
            ).scalar_one_or_none()
            if org_id is None:
                org_id = (
                    await connection.execute(
                        text("INSERT INTO organizations (name, slug) VALUES (:name, :slug) RETURNING id"),
                        {"name": self.organization_name, "slug": self.organization_slug},
                    )
                ).scalar_one()
            self.default_organization_id = org_id

    async def _ensure_org_id(self, organization_id: str | None) -> UUID:
        if organization_id:
            return UUID(organization_id)
        if self.default_organization_id is None:
            await self.initialize()
        assert self.default_organization_id is not None
        return self.default_organization_id

    @staticmethod
    def _to_sample(row) -> VoiceSampleRecord:
        raw_embedding = row["embedding"]
        embedding = json.loads(raw_embedding) if isinstance(raw_embedding, str) else list(raw_embedding)
        return VoiceSampleRecord(
            sample_id=str(row["id"]),
            voice_profile_id=str(row["voice_profile_id"]),
            object_key=str(row["object_key"]),
            content_type=str(row["content_type"]),
            byte_size=int(row["byte_size"]),
            sha256=str(row["sha256"]),
            duration_seconds=float(row["duration_seconds"]),
            rms=float(row["rms"]),
            embedding=[float(x) for x in embedding],
            source_meeting_id=str(row["source_meeting_id"]) if row["source_meeting_id"] else None,
            source_speaker_label=row["source_speaker_label"],
            created_by=str(row["created_by"]) if row["created_by"] else None,
            created_at=row["created_at"],
        )

    @staticmethod
    def _to_profile(row, samples: list[VoiceSampleRecord] | None = None) -> VoiceProfileRecord:
        raw_centroid = row["centroid_embedding"]
        centroid = json.loads(raw_centroid) if isinstance(raw_centroid, str) else list(raw_centroid)
        return VoiceProfileRecord(
            profile_id=str(row["id"]),
            organization_id=str(row["organization_id"]),
            user_id=str(row["user_id"]) if row["user_id"] else None,
            display_name=row["display_name"],
            department=row["department"],
            status=row["status"],
            embedding_model=str(row["embedding_model"]),
            embedding_dim=int(row["embedding_dim"]),
            centroid_embedding=[float(x) for x in centroid],
            sample_count=int(row["sample_count"]),
            total_duration_seconds=float(row["total_duration_seconds"]),
            created_by=str(row["created_by"]) if row["created_by"] else None,
            reviewed_by=str(row["reviewed_by"]) if row["reviewed_by"] else None,
            reviewed_at=row["reviewed_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            samples=samples or [],
        )

    async def create_profile(
        self, profile: VoiceProfileRecord, sample: VoiceSampleRecord
    ) -> VoiceProfileRecord:
        org_uuid = await self._ensure_org_id(profile.organization_id or None)
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO voice_profiles "
                    "(id, organization_id, user_id, display_name, department, status, embedding_model, "
                    "embedding_dim, centroid_embedding, sample_count, total_duration_seconds, "
                    "created_by, reviewed_by, reviewed_at, created_at, updated_at) "
                    "VALUES (:id, :organization_id, :user_id, :display_name, :department, :status, "
                    ":embedding_model, :embedding_dim, CAST(:centroid_embedding AS jsonb), :sample_count, "
                    ":total_duration_seconds, :created_by, :reviewed_by, :reviewed_at, :created_at, :updated_at)"
                ),
                {
                    "id": UUID(profile.profile_id),
                    "organization_id": org_uuid,
                    "user_id": UUID(profile.user_id) if profile.user_id else None,
                    "display_name": profile.display_name,
                    "department": profile.department,
                    "status": profile.status,
                    "embedding_model": profile.embedding_model,
                    "embedding_dim": profile.embedding_dim,
                    "centroid_embedding": json.dumps(profile.centroid_embedding),
                    "sample_count": profile.sample_count,
                    "total_duration_seconds": profile.total_duration_seconds,
                    "created_by": UUID(profile.created_by) if profile.created_by else None,
                    "reviewed_by": UUID(profile.reviewed_by) if profile.reviewed_by else None,
                    "reviewed_at": profile.reviewed_at,
                    "created_at": profile.created_at,
                    "updated_at": profile.updated_at,
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO voice_profile_samples "
                    "(id, voice_profile_id, object_key, content_type, byte_size, sha256, "
                    "duration_seconds, rms, embedding, source_meeting_id, source_speaker_label, created_by, created_at) "
                    "VALUES (:id, :voice_profile_id, :object_key, :content_type, :byte_size, :sha256, "
                    ":duration_seconds, :rms, CAST(:embedding AS jsonb), :source_meeting_id, :source_speaker_label, :created_by, :created_at)"
                ),
                {
                    "id": UUID(sample.sample_id),
                    "voice_profile_id": UUID(profile.profile_id),
                    "object_key": sample.object_key,
                    "content_type": sample.content_type,
                    "byte_size": sample.byte_size,
                    "sha256": sample.sha256,
                    "duration_seconds": sample.duration_seconds,
                    "rms": sample.rms,
                    "embedding": json.dumps(sample.embedding),
                    "source_meeting_id": UUID(sample.source_meeting_id) if sample.source_meeting_id else None,
                    "source_speaker_label": sample.source_speaker_label,
                    "created_by": UUID(sample.created_by) if sample.created_by else None,
                    "created_at": sample.created_at,
                },
            )
        loaded = await self.get_profile(profile.profile_id)
        assert loaded is not None
        return loaded

    async def get_profile(self, profile_id: str) -> VoiceProfileRecord | None:
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    text("SELECT * FROM voice_profiles WHERE id = :id"),
                    {"id": UUID(profile_id)},
                )
            ).mappings().one_or_none()
            if row is None:
                return None
            sample_rows = (
                await connection.execute(
                    text(
                        "SELECT * FROM voice_profile_samples "
                        "WHERE voice_profile_id = :id ORDER BY created_at DESC"
                    ),
                    {"id": UUID(profile_id)},
                )
            ).mappings().all()
        return self._to_profile(row, [self._to_sample(sample) for sample in sample_rows])

    async def list_profiles(
        self,
        *,
        status: VoiceProfileStatus | None = None,
        search: str | None = None,
        organization_id: str | None = None,
    ) -> list[VoiceProfileRecord]:
        org_uuid = await self._ensure_org_id(organization_id)
        clauses = ["organization_id = :organization_id"]
        params: dict[str, object] = {"organization_id": org_uuid}
        if status:
            clauses.append("status = :status")
            params["status"] = status
        if search and search.strip():
            clauses.append(
                "(LOWER(COALESCE(display_name, '')) LIKE :needle OR LOWER(COALESCE(department, '')) LIKE :needle)"
            )
            params["needle"] = f"%{search.strip().casefold()}%"
        where_sql = " AND ".join(clauses)
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(f"SELECT * FROM voice_profiles WHERE {where_sql} ORDER BY updated_at DESC"),
                    params,
                )
            ).mappings().all()
        return [self._to_profile(row) for row in rows]

    async def list_active_enrolled(
        self, *, organization_id: str | None = None
    ) -> list[EnrolledVoiceProfile]:
        org_uuid = await self._ensure_org_id(organization_id)
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(
                    text(
                        "SELECT id, display_name, department, centroid_embedding "
                        "FROM voice_profiles "
                        "WHERE organization_id = :organization_id AND status = 'ACTIVE' "
                        "AND display_name IS NOT NULL"
                    ),
                    {"organization_id": org_uuid},
                )
            ).mappings().all()
        items: list[EnrolledVoiceProfile] = []
        for row in rows:
            raw = row["centroid_embedding"]
            centroid = json.loads(raw) if isinstance(raw, str) else list(raw)
            if row["display_name"] and centroid:
                items.append(
                    EnrolledVoiceProfile(
                        profile_id=str(row["id"]),
                        display_name=str(row["display_name"]),
                        centroid=[float(x) for x in centroid],
                        department=row["department"],
                    )
                )
        return items

    async def update_profile(
        self,
        profile_id: str,
        *,
        display_name: str | None = None,
        department: str | None = None,
        user_id: str | None = None,
        status: VoiceProfileStatus | None = None,
        reviewed_by: str | None = None,
        reviewed_at: datetime | None = None,
    ) -> VoiceProfileRecord | None:
        updates: list[str] = ["updated_at = now()"]
        params: dict[str, object] = {"id": UUID(profile_id)}
        if display_name is not None:
            updates.append("display_name = :display_name")
            params["display_name"] = display_name.strip() or None
        if department is not None:
            updates.append("department = :department")
            params["department"] = department.strip() or None
        if user_id is not None:
            updates.append("user_id = :user_id")
            params["user_id"] = UUID(user_id.strip()) if user_id.strip() else None
        if status is not None:
            updates.append("status = :status")
            params["status"] = status
        if reviewed_by is not None:
            updates.append("reviewed_by = :reviewed_by")
            params["reviewed_by"] = UUID(reviewed_by)
        if reviewed_at is not None:
            updates.append("reviewed_at = :reviewed_at")
            params["reviewed_at"] = reviewed_at

        async with self.engine.begin() as connection:
            result = await connection.execute(
                text(f"UPDATE voice_profiles SET {', '.join(updates)} WHERE id = :id"),
                params,
            )
            if result.rowcount == 0:
                return None
        return await self.get_profile(profile_id)

    async def add_sample(
        self,
        profile_id: str,
        sample: VoiceSampleRecord,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None:
        async with self.engine.begin() as connection:
            exists = (
                await connection.execute(
                    text("SELECT id FROM voice_profiles WHERE id = :id FOR UPDATE"),
                    {"id": UUID(profile_id)},
                )
            ).scalar_one_or_none()
            if exists is None:
                return None
            await connection.execute(
                text(
                    "INSERT INTO voice_profile_samples "
                    "(id, voice_profile_id, object_key, content_type, byte_size, sha256, "
                    "duration_seconds, rms, embedding, source_meeting_id, source_speaker_label, created_by, created_at) "
                    "VALUES (:id, :voice_profile_id, :object_key, :content_type, :byte_size, :sha256, "
                    ":duration_seconds, :rms, CAST(:embedding AS jsonb), :source_meeting_id, :source_speaker_label, :created_by, :created_at)"
                ),
                {
                    "id": UUID(sample.sample_id),
                    "voice_profile_id": UUID(profile_id),
                    "object_key": sample.object_key,
                    "content_type": sample.content_type,
                    "byte_size": sample.byte_size,
                    "sha256": sample.sha256,
                    "duration_seconds": sample.duration_seconds,
                    "rms": sample.rms,
                    "embedding": json.dumps(sample.embedding),
                    "source_meeting_id": UUID(sample.source_meeting_id) if sample.source_meeting_id else None,
                    "source_speaker_label": sample.source_speaker_label,
                    "created_by": UUID(sample.created_by) if sample.created_by else None,
                    "created_at": sample.created_at,
                },
            )
            await connection.execute(
                text(
                    "UPDATE voice_profiles "
                    "SET centroid_embedding = CAST(:centroid AS jsonb), "
                    "sample_count = (SELECT COUNT(*) FROM voice_profile_samples WHERE voice_profile_id = :id), "
                    "total_duration_seconds = :total_duration, "
                    "updated_at = now() "
                    "WHERE id = :id"
                ),
                {
                    "id": UUID(profile_id),
                    "centroid": json.dumps(new_centroid),
                    "total_duration": total_duration_seconds,
                },
            )
        return await self.get_profile(profile_id)

    async def delete_sample(
        self,
        profile_id: str,
        sample_id: str,
        *,
        new_centroid: list[float],
        total_duration_seconds: float,
    ) -> VoiceProfileRecord | None:
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text(
                    "DELETE FROM voice_profile_samples "
                    "WHERE voice_profile_id = :profile_id AND id = :sample_id"
                ),
                {"profile_id": UUID(profile_id), "sample_id": UUID(sample_id)},
            )
            if result.rowcount == 0:
                return None
            await connection.execute(
                text(
                    "UPDATE voice_profiles "
                    "SET centroid_embedding = CAST(:centroid AS jsonb), "
                    "sample_count = (SELECT COUNT(*) FROM voice_profile_samples WHERE voice_profile_id = :profile_id), "
                    "total_duration_seconds = :total_duration, "
                    "updated_at = now() "
                    "WHERE id = :profile_id"
                ),
                {
                    "profile_id": UUID(profile_id),
                    "centroid": json.dumps(new_centroid),
                    "total_duration": total_duration_seconds,
                },
            )
        return await self.get_profile(profile_id)

    async def delete_profile(self, profile_id: str) -> list[str] | None:
        async with self.engine.begin() as connection:
            keys = (
                await connection.execute(
                    text("SELECT object_key FROM voice_profile_samples WHERE voice_profile_id = :id"),
                    {"id": UUID(profile_id)},
                )
            ).scalars().all()
            result = await connection.execute(
                text("DELETE FROM voice_profiles WHERE id = :id"),
                {"id": UUID(profile_id)},
            )
            if result.rowcount == 0:
                return None
        return [str(key) for key in keys]
