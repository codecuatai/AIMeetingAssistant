"""Repository lưu trữ Dự án (In-Memory cho test/local và PostgreSQL cho production)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from modules.projects.models import ProjectMemberRecord, ProjectRecord


class InMemoryProjectRepository:
    """Lưu trữ Dự án và thành viên dự án trong bộ nhớ."""

    def __init__(self, identity_repository: Any | None = None) -> None:
        self._projects: dict[str, ProjectRecord] = {}
        self._members: dict[tuple[str, str], ProjectMemberRecord] = {}
        self._identity = identity_repository

    def _lookup_user(self, user_id: str | None) -> tuple[str, str]:
        if not user_id or self._identity is None:
            return ("", "")
        user = self._identity.get_by_id(user_id)
        if user is None:
            return ("", "")
        return (user.display_name, user.email)

    def _enrich_project(self, record: ProjectRecord) -> ProjectRecord:
        if record.manager_user_id:
            name, _ = self._lookup_user(record.manager_user_id)
            if name:
                record.manager_display_name = name
        return record

    def create(
        self,
        *,
        organization_id: str,
        name: str,
        code: str | None,
        description: str | None,
        manager_user_id: str | None,
        department_id: str | None,
        created_by: str,
    ) -> ProjectRecord:
        now = datetime.now(UTC)
        pid = str(uuid4())
        mgr_name, _ = self._lookup_user(manager_user_id)
        record = ProjectRecord(
            id=pid,
            organization_id=organization_id,
            name=name,
            code=code,
            description=description,
            status="ACTIVE",
            manager_user_id=manager_user_id,
            manager_display_name=mgr_name or None,
            department_id=department_id,
            created_by=created_by,
            created_at=now,
            updated_at=now,
        )
        self._projects[pid] = record
        if manager_user_id:
            self.upsert_member(pid, manager_user_id, role="MANAGER", added_by=created_by)
        return record

    def get(self, organization_id: str, project_id: str) -> ProjectRecord | None:
        found = self._projects.get(project_id)
        if found is None or found.organization_id != organization_id:
            return None
        return self._enrich_project(found)

    def list_for_org(self, organization_id: str) -> list[ProjectRecord]:
        items = [
            self._enrich_project(p)
            for p in self._projects.values()
            if p.organization_id == organization_id
        ]
        items.sort(key=lambda p: (0 if p.status == "ACTIVE" else 1, -p.updated_at.timestamp()))
        return items

    def update(
        self,
        organization_id: str,
        project_id: str,
        *,
        name: str | None = None,
        code_provided: bool = False,
        code: str | None = None,
        description_provided: bool = False,
        description: str | None = None,
        status: str | None = None,
        manager_provided: bool = False,
        manager_user_id: str | None = None,
        department_provided: bool = False,
        department_id: str | None = None,
    ) -> ProjectRecord | None:
        found = self.get(organization_id, project_id)
        if found is None:
            return None
        if name is not None:
            found.name = name
        if code_provided:
            found.code = code
        if description_provided:
            found.description = description
        if status is not None:
            found.status = status
        if manager_provided:
            found.manager_user_id = manager_user_id
            mgr_name, _ = self._lookup_user(manager_user_id)
            found.manager_display_name = mgr_name or None
            if manager_user_id:
                self.upsert_member(project_id, manager_user_id, role="MANAGER", added_by=None)
        if department_provided:
            found.department_id = department_id
        found.updated_at = datetime.now(UTC)
        return self._enrich_project(found)

    def delete(self, organization_id: str, project_id: str) -> bool:
        found = self.get(organization_id, project_id)
        if found is None:
            return False
        del self._projects[project_id]
        for key in [k for k in self._members if k[0] == project_id]:
            del self._members[key]
        return True

    def list_members(self, project_id: str) -> list[ProjectMemberRecord]:
        items = [m for (pid, _uid), m in self._members.items() if pid == project_id]
        for item in items:
            name, email = self._lookup_user(item.user_id)
            if name:
                item.display_name = name
            if email:
                item.email = email
        items.sort(key=lambda m: (0 if m.role == "MANAGER" else 1, m.display_name.lower()))
        return items

    def get_member(self, project_id: str, user_id: str) -> ProjectMemberRecord | None:
        return self._members.get((project_id, user_id))

    def list_user_project_ids(self, organization_id: str, user_id: str) -> dict[str, str]:
        result: dict[str, str] = {}
        for (pid, uid), mem in self._members.items():
            if uid == user_id:
                proj = self._projects.get(pid)
                if proj and proj.organization_id == organization_id:
                    result[pid] = mem.role
        return result

    def upsert_member(
        self,
        project_id: str,
        user_id: str,
        *,
        role: str,
        added_by: str | None,
    ) -> ProjectMemberRecord:
        existing = self._members.get((project_id, user_id))
        name, email = self._lookup_user(user_id)
        if existing is not None:
            existing.role = role
            if name:
                existing.display_name = name
            if email:
                existing.email = email
            return existing
        record = ProjectMemberRecord(
            project_id=project_id,
            user_id=user_id,
            display_name=name or user_id,
            email=email,
            role=role,
            added_by=added_by,
            created_at=datetime.now(UTC),
        )
        self._members[(project_id, user_id)] = record
        return record

    def remove_member(self, project_id: str, user_id: str) -> bool:
        return self._members.pop((project_id, user_id), None) is not None


class PostgresProjectRepository:
    """Lưu trữ Dự án và thành viên dự án tại PostgreSQL."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    @staticmethod
    def _row_to_project(row: Any) -> ProjectRecord:
        return ProjectRecord(
            id=str(row["id"]),
            organization_id=str(row["organization_id"]),
            name=str(row["name"]),
            code=str(row["code"]) if row["code"] else None,
            description=str(row["description"]) if row["description"] else None,
            status=str(row["status"] or "ACTIVE"),
            manager_user_id=str(row["manager_user_id"]) if row["manager_user_id"] else None,
            manager_display_name=str(row["manager_display_name"]) if row["manager_display_name"] else None,
            department_id=str(row["department_id"]) if row["department_id"] else None,
            created_by=str(row["created_by"]) if row["created_by"] else None,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def create(
        self,
        *,
        organization_id: str,
        name: str,
        code: str | None,
        description: str | None,
        manager_user_id: str | None,
        department_id: str | None,
        created_by: str,
    ) -> ProjectRecord:
        pid = uuid4()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO projects "
                    "(id, organization_id, name, code, description, status, manager_user_id, department_id, created_by, created_at, updated_at) "
                    "VALUES (:id, :org_id, :name, :code, :description, 'ACTIVE', :mgr_id, :dept_id, :created_by, now(), now())"
                ),
                {
                    "id": pid,
                    "org_id": UUID(organization_id),
                    "name": name,
                    "code": code,
                    "description": description,
                    "mgr_id": UUID(manager_user_id) if manager_user_id else None,
                    "dept_id": UUID(department_id) if department_id else None,
                    "created_by": UUID(created_by) if created_by else None,
                },
            )
            if manager_user_id:
                await conn.execute(
                    text(
                        "INSERT INTO project_members (project_id, user_id, role, added_by, created_at) "
                        "VALUES (:pid, :uid, 'MANAGER', :added_by, now()) "
                        "ON CONFLICT (project_id, user_id) DO UPDATE SET role = 'MANAGER'"
                    ),
                    {
                        "pid": pid,
                        "uid": UUID(manager_user_id),
                        "added_by": UUID(created_by) if created_by else None,
                    },
                )
        found = await self.get(organization_id, str(pid))
        assert found is not None
        return found

    async def get(self, organization_id: str, project_id: str) -> ProjectRecord | None:
        try:
            pid = UUID(project_id)
        except ValueError:
            return None
        async with self.engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        "SELECT p.id, p.organization_id, p.name, p.code, p.description, p.status, "
                        "p.manager_user_id, u.display_name AS manager_display_name, "
                        "p.department_id, p.created_by, p.created_at, p.updated_at "
                        "FROM projects p "
                        "LEFT JOIN users u ON u.id = p.manager_user_id "
                        "WHERE p.organization_id = :org_id AND p.id = :pid LIMIT 1"
                    ),
                    {"org_id": UUID(organization_id), "pid": pid},
                )
            ).mappings().one_or_none()
        return self._row_to_project(row) if row is not None else None

    async def list_for_org(self, organization_id: str) -> list[ProjectRecord]:
        async with self.engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT p.id, p.organization_id, p.name, p.code, p.description, p.status, "
                        "p.manager_user_id, u.display_name AS manager_display_name, "
                        "p.department_id, p.created_by, p.created_at, p.updated_at "
                        "FROM projects p "
                        "LEFT JOIN users u ON u.id = p.manager_user_id "
                        "WHERE p.organization_id = :org_id "
                        "ORDER BY (CASE WHEN p.status = 'ACTIVE' THEN 0 ELSE 1 END), p.updated_at DESC"
                    ),
                    {"org_id": UUID(organization_id)},
                )
            ).mappings().all()
        return [self._row_to_project(r) for r in rows]

    async def update(
        self,
        organization_id: str,
        project_id: str,
        *,
        name: str | None = None,
        code_provided: bool = False,
        code: str | None = None,
        description_provided: bool = False,
        description: str | None = None,
        status: str | None = None,
        manager_provided: bool = False,
        manager_user_id: str | None = None,
        department_provided: bool = False,
        department_id: str | None = None,
    ) -> ProjectRecord | None:
        try:
            pid = UUID(project_id)
        except ValueError:
            return None
        updates = ["updated_at = now()"]
        params: dict[str, object] = {"org_id": UUID(organization_id), "pid": pid}
        if name is not None:
            updates.append("name = :name")
            params["name"] = name
        if code_provided:
            updates.append("code = :code")
            params["code"] = code
        if description_provided:
            updates.append("description = :description")
            params["description"] = description
        if status is not None:
            updates.append("status = :status")
            params["status"] = status
        if manager_provided:
            updates.append("manager_user_id = :mgr_id")
            params["mgr_id"] = UUID(manager_user_id) if manager_user_id else None
        if department_provided:
            updates.append("department_id = :dept_id")
            params["dept_id"] = UUID(department_id) if department_id else None

        async with self.engine.begin() as conn:
            updated = (
                await conn.execute(
                    text(
                        f"UPDATE projects SET {', '.join(updates)} "
                        "WHERE organization_id = :org_id AND id = :pid RETURNING id"
                    ),
                    params,
                )
            ).scalar_one_or_none()
            if updated is None:
                return None
            if manager_provided and manager_user_id:
                await conn.execute(
                    text(
                        "INSERT INTO project_members (project_id, user_id, role, created_at) "
                        "VALUES (:pid, :uid, 'MANAGER', now()) "
                        "ON CONFLICT (project_id, user_id) DO UPDATE SET role = 'MANAGER'"
                    ),
                    {"pid": pid, "uid": UUID(manager_user_id)},
                )
        return await self.get(organization_id, project_id)

    async def delete(self, organization_id: str, project_id: str) -> bool:
        try:
            pid = UUID(project_id)
        except ValueError:
            return False
        async with self.engine.begin() as conn:
            deleted = (
                await conn.execute(
                    text("DELETE FROM projects WHERE organization_id = :org_id AND id = :pid RETURNING id"),
                    {"org_id": UUID(organization_id), "pid": pid},
                )
            ).scalar_one_or_none()
        return deleted is not None

    async def list_members(self, project_id: str) -> list[ProjectMemberRecord]:
        try:
            pid = UUID(project_id)
        except ValueError:
            return []
        async with self.engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT pm.project_id, pm.user_id, u.display_name, u.email, pm.role, pm.added_by, pm.created_at "
                        "FROM project_members pm "
                        "JOIN users u ON u.id = pm.user_id "
                        "WHERE pm.project_id = :pid AND u.deleted_at IS NULL "
                        "ORDER BY (CASE WHEN pm.role = 'MANAGER' THEN 0 ELSE 1 END), u.display_name ASC"
                    ),
                    {"pid": pid},
                )
            ).mappings().all()
        return [
            ProjectMemberRecord(
                project_id=str(r["project_id"]),
                user_id=str(r["user_id"]),
                display_name=str(r["display_name"]),
                email=str(r["email"]),
                role=str(r["role"]),
                added_by=str(r["added_by"]) if r["added_by"] else None,
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def get_member(self, project_id: str, user_id: str) -> ProjectMemberRecord | None:
        try:
            pid = UUID(project_id)
            uid = UUID(user_id)
        except ValueError:
            return None
        async with self.engine.connect() as conn:
            r = (
                await conn.execute(
                    text(
                        "SELECT pm.project_id, pm.user_id, u.display_name, u.email, pm.role, pm.added_by, pm.created_at "
                        "FROM project_members pm "
                        "JOIN users u ON u.id = pm.user_id "
                        "WHERE pm.project_id = :pid AND pm.user_id = :uid LIMIT 1"
                    ),
                    {"pid": pid, "uid": uid},
                )
            ).mappings().one_or_none()
        if r is None:
            return None
        return ProjectMemberRecord(
            project_id=str(r["project_id"]),
            user_id=str(r["user_id"]),
            display_name=str(r["display_name"]),
            email=str(r["email"]),
            role=str(r["role"]),
            added_by=str(r["added_by"]) if r["added_by"] else None,
            created_at=r["created_at"],
        )

    async def list_user_project_ids(self, organization_id: str, user_id: str) -> dict[str, str]:
        async with self.engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT pm.project_id, pm.role "
                        "FROM project_members pm "
                        "JOIN projects p ON p.id = pm.project_id "
                        "WHERE p.organization_id = :org_id AND pm.user_id = :uid"
                    ),
                    {"org_id": UUID(organization_id), "uid": UUID(user_id)},
                )
            ).mappings().all()
        return {str(r["project_id"]): str(r["role"]) for r in rows}

    async def upsert_member(
        self,
        project_id: str,
        user_id: str,
        *,
        role: str,
        added_by: str | None,
    ) -> ProjectMemberRecord:
        pid = UUID(project_id)
        uid = UUID(user_id)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO project_members (project_id, user_id, role, added_by, created_at) "
                    "VALUES (:pid, :uid, :role, :added_by, now()) "
                    "ON CONFLICT (project_id, user_id) DO UPDATE SET role = EXCLUDED.role"
                ),
                {
                    "pid": pid,
                    "uid": uid,
                    "role": role,
                    "added_by": UUID(added_by) if added_by else None,
                },
            )
        found = await self.get_member(project_id, user_id)
        assert found is not None
        return found

    async def remove_member(self, project_id: str, user_id: str) -> bool:
        try:
            pid = UUID(project_id)
            uid = UUID(user_id)
        except ValueError:
            return False
        async with self.engine.begin() as conn:
            deleted = (
                await conn.execute(
                    text("DELETE FROM project_members WHERE project_id = :pid AND user_id = :uid RETURNING user_id"),
                    {"pid": pid, "uid": uid},
                )
            ).scalar_one_or_none()
        return deleted is not None
