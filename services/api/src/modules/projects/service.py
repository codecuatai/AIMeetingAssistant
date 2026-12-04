"""Dịch vụ ứng dụng cho Dự án: quản lý dự án, phân quyền Manager, tổng hợp cuộc họp/việc/quyết định."""

from __future__ import annotations

import inspect
from typing import Any

from fastapi import HTTPException, status

from modules.identity.schemas import UserResponse, UserRole
from modules.meetings.models import MeetingRecord
from modules.projects.models import ProjectMemberRecord, ProjectRecord
from modules.projects.schemas import (
    AddProjectMemberRequest,
    CreateProjectRequest,
    ProjectActionRollupItem,
    ProjectDecisionRollupItem,
    ProjectDetailResponse,
    ProjectMemberResponse,
    ProjectRole,
    ProjectStatus,
    ProjectSummaryResponse,
    UpdateProjectMemberRequest,
    UpdateProjectRequest,
)


async def _resolve(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class ProjectApplicationService:
    """Điều phối nghiệp vụ Dự án, phân quyền theo vai trò và tổng hợp dữ liệu xuyên cuộc họp."""

    def __init__(
        self,
        repository: Any,
        identity_service: Any,
        meeting_service: Any,
    ) -> None:
        self.repository = repository
        self.identity_service = identity_service
        self.meeting_service = meeting_service

    @staticmethod
    def _is_org_admin(user: UserResponse) -> bool:
        return user.role in {UserRole.OWNER, UserRole.ADMIN}

    async def get_user_project_roles(self, user: UserResponse) -> dict[str, str]:
        """Trả ánh xạ {project_id: project_role} của người dùng trong tổ chức."""
        return await _resolve(self.repository.list_user_project_ids(user.organization_id, user.id))

    async def get_user_project_role(self, user: UserResponse, project_id: str) -> ProjectRole | None:
        if self._is_org_admin(user):
            return ProjectRole.MANAGER
        member: ProjectMemberRecord | None = await _resolve(
            self.repository.get_member(project_id, user.id)
        )
        return ProjectRole(member.role) if member is not None else None

    async def require_project_access(
        self,
        user: UserResponse,
        project_id: str,
        *,
        require_manager: bool = False,
        require_write: bool = False,
    ) -> tuple[ProjectRecord, ProjectRole]:
        project: ProjectRecord | None = await _resolve(
            self.repository.get(user.organization_id, project_id)
        )
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PROJECT_NOT_FOUND", "message": "Không tìm thấy dự án."},
            )
        role = await self.get_user_project_role(user, project_id)
        if role is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "PROJECT_ACCESS_DENIED", "message": "Bạn không thuộc dự án này."},
            )
        if require_manager and role != ProjectRole.MANAGER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PROJECT_MANAGER_REQUIRED",
                    "message": "Chỉ Manager dự án hoặc Quản trị viên mới được thực hiện thao tác này.",
                },
            )
        if require_write and role == ProjectRole.VIEWER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PROJECT_WRITE_FORBIDDEN",
                    "message": "Vai trò Người xem không có quyền tạo hoặc chỉnh sửa trong dự án này.",
                },
            )
        return project, role

    @staticmethod
    def _extract_meeting_stats(meetings: list[MeetingRecord]) -> tuple[int, int]:
        open_actions = 0
        decisions = 0
        for m in meetings:
            groups = (m.summary or {}).get("executiveSummary8Groups") if isinstance(m.summary, dict) else None
            if not isinstance(groups, dict):
                continue
            for item in groups.get("actionItems") or []:
                if isinstance(item, dict) and str(item.get("status") or "OPEN").upper() != "DONE":
                    open_actions += 1
            for key in ("finalDecisions", "tentativeDecisions", "unresolvedIssues"):
                decisions += len(groups.get(key) or [])
        return open_actions, decisions

    async def _build_summary(
        self,
        project: ProjectRecord,
        *,
        my_role: ProjectRole | None,
    ) -> ProjectSummaryResponse:
        meetings: list[MeetingRecord] = await self.meeting_service.list_for_project(
            project.organization_id, project.id
        )
        members: list[ProjectMemberRecord] = await _resolve(self.repository.list_members(project.id))
        open_actions, decisions = self._extract_meeting_stats(meetings)
        return ProjectSummaryResponse(
            id=project.id,
            organization_id=project.organization_id,
            name=project.name,
            code=project.code,
            description=project.description,
            status=ProjectStatus(project.status),
            manager_user_id=project.manager_user_id,
            manager_display_name=project.manager_display_name,
            department_id=project.department_id,
            my_role=my_role,
            meeting_count=len(meetings),
            open_action_count=open_actions,
            decision_count=decisions,
            member_count=len(members),
            created_at=project.created_at,
            updated_at=project.updated_at,
        )

    async def list_projects(self, user: UserResponse) -> list[ProjectSummaryResponse]:
        all_projects: list[ProjectRecord] = await _resolve(
            self.repository.list_for_org(user.organization_id)
        )
        is_admin = self._is_org_admin(user)
        role_map = {} if is_admin else await self.get_user_project_roles(user)
        results: list[ProjectSummaryResponse] = []
        for proj in all_projects:
            if not is_admin and proj.id not in role_map:
                continue
            my_role = ProjectRole.MANAGER if is_admin else ProjectRole(role_map[proj.id])
            results.append(await self._build_summary(proj, my_role=my_role))
        return results

    async def create_project(
        self,
        user: UserResponse,
        request: CreateProjectRequest,
    ) -> ProjectDetailResponse:
        if user.role not in {UserRole.OWNER, UserRole.ADMIN, UserRole.HOST}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PROJECT_CREATE_FORBIDDEN",
                    "message": "Chỉ Quản trị viên hoặc Điều phối/Manager mới được tạo dự án mới.",
                },
            )
        manager_id = request.manager_user_id or user.id
        if manager_id:
            member = await self.identity_service.get_member_in_organization(user.organization_id, manager_id)
            if member is None or member.membership_status != "ACTIVE":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "MANAGER_NOT_FOUND", "message": "Manager được chọn không thuộc tổ chức hoặc chưa hoạt động."},
                )
        if request.department_id:
            depts = await self.identity_service.list_departments(user.organization_id)
            if not any(d.id == request.department_id for d in depts):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc tổ chức này."},
                )
        created: ProjectRecord = await _resolve(
            self.repository.create(
                organization_id=user.organization_id,
                name=request.name.strip(),
                code=request.code.strip().upper() if request.code and request.code.strip() else None,
                description=request.description.strip() if request.description and request.description.strip() else None,
                manager_user_id=manager_id,
                department_id=request.department_id or None,
                created_by=user.id,
            )
        )
        return await self.get_project_detail(user, created.id)

    async def get_project_detail(self, user: UserResponse, project_id: str) -> ProjectDetailResponse:
        project, my_role = await self.require_project_access(user, project_id)
        summary = await self._build_summary(project, my_role=my_role)
        members: list[ProjectMemberRecord] = await _resolve(self.repository.list_members(project.id))
        return ProjectDetailResponse(
            **summary.model_dump(),
            members=[
                ProjectMemberResponse(
                    project_id=m.project_id,
                    user_id=m.user_id,
                    display_name=m.display_name,
                    email=m.email,
                    role=ProjectRole(m.role),
                    created_at=m.created_at,
                )
                for m in members
            ],
        )

    async def update_project(
        self,
        user: UserResponse,
        project_id: str,
        request: UpdateProjectRequest,
    ) -> ProjectDetailResponse:
        await self.require_project_access(user, project_id, require_manager=True)
        fields = request.model_fields_set
        if "manager_user_id" in fields and request.manager_user_id:
            member = await self.identity_service.get_member_in_organization(
                user.organization_id, request.manager_user_id
            )
            if member is None or member.membership_status != "ACTIVE":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "MANAGER_NOT_FOUND", "message": "Manager được chọn không thuộc tổ chức hoặc chưa hoạt động."},
                )
        await _resolve(
            self.repository.update(
                user.organization_id,
                project_id,
                name=request.name.strip() if request.name is not None else None,
                code_provided="code" in fields,
                code=request.code.strip().upper() if request.code and request.code.strip() else None,
                description_provided="description" in fields,
                description=request.description.strip() if request.description and request.description.strip() else None,
                status=request.status.value if request.status is not None else None,
                manager_provided="manager_user_id" in fields,
                manager_user_id=request.manager_user_id or None,
                department_provided="department_id" in fields,
                department_id=request.department_id or None,
            )
        )
        return await self.get_project_detail(user, project_id)

    async def delete_project(self, user: UserResponse, project_id: str) -> None:
        if not self._is_org_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ORG_ADMIN_REQUIRED", "message": "Chỉ Quản trị viên doanh nghiệp mới được xóa dự án."},
            )
        deleted = await _resolve(self.repository.delete(user.organization_id, project_id))
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PROJECT_NOT_FOUND", "message": "Không tìm thấy dự án."},
            )

    async def add_member(
        self,
        user: UserResponse,
        project_id: str,
        request: AddProjectMemberRequest,
    ) -> ProjectMemberResponse:
        await self.require_project_access(user, project_id, require_manager=True)
        org_member = await self.identity_service.get_member_in_organization(
            user.organization_id, request.user_id
        )
        if org_member is None or org_member.membership_status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Nhân viên không thuộc doanh nghiệp hoặc chưa được duyệt."},
            )
        saved: ProjectMemberRecord = await _resolve(
            self.repository.upsert_member(
                project_id,
                request.user_id,
                role=request.role.value,
                added_by=user.id,
            )
        )
        return ProjectMemberResponse(
            project_id=saved.project_id,
            user_id=saved.user_id,
            display_name=saved.display_name,
            email=saved.email,
            role=ProjectRole(saved.role),
            created_at=saved.created_at,
        )

    async def update_member(
        self,
        user: UserResponse,
        project_id: str,
        target_user_id: str,
        request: UpdateProjectMemberRequest,
    ) -> ProjectMemberResponse:
        await self.require_project_access(user, project_id, require_manager=True)
        existing = await _resolve(self.repository.get_member(project_id, target_user_id))
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PROJECT_MEMBER_NOT_FOUND", "message": "Không tìm thấy thành viên trong dự án."},
            )
        saved: ProjectMemberRecord = await _resolve(
            self.repository.upsert_member(
                project_id,
                target_user_id,
                role=request.role.value,
                added_by=user.id,
            )
        )
        return ProjectMemberResponse(
            project_id=saved.project_id,
            user_id=saved.user_id,
            display_name=saved.display_name,
            email=saved.email,
            role=ProjectRole(saved.role),
            created_at=saved.created_at,
        )

    async def remove_member(self, user: UserResponse, project_id: str, target_user_id: str) -> None:
        await self.require_project_access(user, project_id, require_manager=True)
        members: list[ProjectMemberRecord] = await _resolve(self.repository.list_members(project_id))
        target = next((m for m in members if m.user_id == target_user_id), None)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PROJECT_MEMBER_NOT_FOUND", "message": "Không tìm thấy thành viên trong dự án."},
            )
        if target.role == ProjectRole.MANAGER.value:
            manager_count = sum(1 for m in members if m.role == ProjectRole.MANAGER.value)
            if manager_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "LAST_PROJECT_MANAGER",
                        "message": "Dự án phải giữ lại ít nhất 1 Manager phụ trách.",
                    },
                )
        await _resolve(self.repository.remove_member(project_id, target_user_id))

    async def list_project_meetings(self, user: UserResponse, project_id: str) -> list[MeetingRecord]:
        project, _ = await self.require_project_access(user, project_id)
        return await self.meeting_service.list_for_project(project.organization_id, project.id)

    async def list_project_actions(
        self,
        user: UserResponse,
        project_id: str,
        *,
        status_filter: str | None = None,
        assignee: str | None = None,
        unassigned_only: bool = False,
    ) -> list[ProjectActionRollupItem]:
        meetings = await self.list_project_meetings(user, project_id)
        items: list[ProjectActionRollupItem] = []
        norm_status = status_filter.strip().upper() if status_filter else None
        norm_assignee = assignee.strip().lower() if assignee else None
        for m in meetings:
            groups = (m.summary or {}).get("executiveSummary8Groups") if isinstance(m.summary, dict) else None
            if not isinstance(groups, dict):
                continue
            for raw in groups.get("actionItems") or []:
                if not isinstance(raw, dict):
                    continue
                item_status = str(raw.get("status") or "OPEN").upper()
                item_assignee = str(raw.get("assignee") or "").strip() or None
                is_unassigned = bool(raw.get("isUnassigned")) or not item_assignee
                if norm_status and item_status != norm_status:
                    continue
                if unassigned_only and not is_unassigned:
                    continue
                if norm_assignee and (not item_assignee or norm_assignee not in item_assignee.lower()):
                    continue
                ev = (raw.get("evidence") or [None])[0] if isinstance(raw.get("evidence"), list) else None
                items.append(
                    ProjectActionRollupItem(
                        task_id=str(raw.get("taskId") or ""),
                        meeting_id=m.meeting_id,
                        meeting_title=m.title,
                        meeting_date=m.anchor_datetime,
                        description=str(raw.get("taskDescription") or raw.get("description") or ""),
                        assignee=item_assignee,
                        status=item_status,
                        category=str(raw.get("category") or "GENERAL"),
                        deadline_iso=str(raw.get("deadlineIso")) if raw.get("deadlineIso") else None,
                        is_unassigned=is_unassigned,
                        evidence_source_id=str(ev.get("sourceId")) if isinstance(ev, dict) and ev.get("sourceId") else None,
                        evidence_start_time=float(ev["startTime"]) if isinstance(ev, dict) and ev.get("startTime") is not None else None,
                        evidence_quote=str(ev.get("quote")) if isinstance(ev, dict) and ev.get("quote") else None,
                    )
                )
        return items

    async def list_project_decisions(
        self,
        user: UserResponse,
        project_id: str,
        *,
        status_filter: str | None = None,
    ) -> list[ProjectDecisionRollupItem]:
        meetings = await self.list_project_meetings(user, project_id)
        items: list[ProjectDecisionRollupItem] = []
        norm_status = status_filter.strip().upper() if status_filter else None
        for m in meetings:
            groups = (m.summary or {}).get("executiveSummary8Groups") if isinstance(m.summary, dict) else None
            if not isinstance(groups, dict):
                continue
            for group_key, default_status in (
                ("finalDecisions", "FINAL"),
                ("tentativeDecisions", "TENTATIVE"),
                ("unresolvedIssues", "UNRESOLVED"),
            ):
                for raw in groups.get(group_key) or []:
                    if not isinstance(raw, dict):
                        continue
                    item_status = str(raw.get("status") or default_status).upper()
                    if norm_status and item_status != norm_status:
                        continue
                    ev = (raw.get("evidence") or [None])[0] if isinstance(raw.get("evidence"), list) else None
                    raw_sids = raw.get("sourceIds")
                    ev_source = (
                        str(ev.get("sourceId"))
                        if isinstance(ev, dict) and ev.get("sourceId")
                        else (str(raw_sids[0]) if isinstance(raw_sids, list) and raw_sids else None)
                    )
                    ev_start = (
                        float(ev["startTime"])
                        if isinstance(ev, dict) and ev.get("startTime") is not None
                        else (float(raw["startTime"]) if raw.get("startTime") is not None else None)
                    )
                    ev_quote = (
                        str(ev.get("quote"))
                        if isinstance(ev, dict) and ev.get("quote")
                        else (str(raw.get("exactQuote")) if raw.get("exactQuote") else None)
                    )
                    items.append(
                        ProjectDecisionRollupItem(
                            decision_id=str(raw.get("decisionId") or ""),
                            meeting_id=m.meeting_id,
                            meeting_title=m.title,
                            meeting_date=m.anchor_datetime,
                            statement=str(raw.get("statement") or ""),
                            status=item_status,
                            rationale=str(raw.get("rationale")) if raw.get("rationale") else None,
                            evidence_source_id=ev_source,
                            evidence_start_time=ev_start,
                            evidence_quote=ev_quote,
                        )
                    )
        return items
