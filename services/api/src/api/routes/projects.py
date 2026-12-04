"""REST API cho Quản lý Dự án (Projects), thành viên dự án, tổng hợp việc/quyết định và Hỏi đáp toàn Dự án."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from core.config import settings
from dependencies import (
    get_active_user,
    identity_service,
    project_service,
    rag_service,
    require_meeting_manager,
)
from modules.identity.schemas import UserResponse
from modules.meetings.schemas import MeetingResponse, MeetingVisibility
from modules.intelligence.chat import ChatLlmError
from modules.projects.schemas import (
    AddProjectMemberRequest,
    CreateProjectRequest,
    ProjectActionRollupItem,
    ProjectChatCitation,
    ProjectChatRequest,
    ProjectChatResponse,
    ProjectDecisionRollupItem,
    ProjectDetailResponse,
    ProjectMemberResponse,
    ProjectSummaryResponse,
    UpdateProjectMemberRequest,
    UpdateProjectRequest,
)

router = APIRouter()


@router.get(
    "",
    response_model=list[ProjectSummaryResponse],
    summary="Liệt kê các dự án người dùng có quyền truy cập",
)
async def list_projects(
    current_user: UserResponse = Depends(get_active_user),
) -> list[ProjectSummaryResponse]:
    return await project_service.list_projects(current_user)


@router.post(
    "",
    response_model=ProjectDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo dự án mới và chỉ định Manager phụ trách",
)
async def create_project(
    request: CreateProjectRequest,
    current_user: UserResponse = Depends(require_meeting_manager),
) -> ProjectDetailResponse:
    return await project_service.create_project(current_user, request)


@router.get(
    "/assignable-members",
    summary="Liệt kê nhân viên ACTIVE trong tổ chức để gán làm Manager hoặc thành viên dự án",
)
async def list_assignable_members(
    current_user: UserResponse = Depends(get_active_user),
) -> list[dict[str, object]]:
    from modules.identity.schemas import MembershipStatus

    members = await identity_service.list_members(
        current_user.organization_id,
        member_status=MembershipStatus.ACTIVE,
    )
    return [
        {
            "userId": m.user_id,
            "displayName": m.display_name,
            "email": m.email,
            "role": m.role.value,
            "departmentName": m.department_name,
        }
        for m in members
    ]


@router.get(
    "/{project_id}",
    response_model=ProjectDetailResponse,
    summary="Xem chi tiết dự án và danh sách thành viên",
)
async def get_project(
    project_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> ProjectDetailResponse:
    return await project_service.get_project_detail(current_user, project_id)


@router.patch(
    "/{project_id}",
    response_model=ProjectDetailResponse,
    summary="Cập nhật thông tin dự án hoặc đổi Manager",
)
async def update_project(
    project_id: str,
    request: UpdateProjectRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProjectDetailResponse:
    return await project_service.update_project(current_user, project_id, request)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa dự án (Quản trị viên doanh nghiệp)",
)
async def delete_project(
    project_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> None:
    await project_service.delete_project(current_user, project_id)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm thành viên vào dự án",
)
async def add_project_member(
    project_id: str,
    request: AddProjectMemberRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProjectMemberResponse:
    return await project_service.add_member(current_user, project_id, request)


@router.patch(
    "/{project_id}/members/{user_id}",
    response_model=ProjectMemberResponse,
    summary="Đổi vai trò thành viên trong dự án",
)
async def update_project_member(
    project_id: str,
    user_id: str,
    request: UpdateProjectMemberRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProjectMemberResponse:
    return await project_service.update_member(current_user, project_id, user_id, request)


@router.delete(
    "/{project_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Gỡ thành viên khỏi dự án",
)
async def remove_project_member(
    project_id: str,
    user_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> None:
    await project_service.remove_member(current_user, project_id, user_id)


@router.get(
    "/{project_id}/meetings",
    response_model=list[MeetingResponse],
    summary="Liệt kê các cuộc họp thuộc dự án theo dòng thời gian",
)
async def list_project_meetings(
    project_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> list[MeetingResponse]:
    records = await project_service.list_project_meetings(current_user, project_id)
    return [
        MeetingResponse(
            meeting_id=r.meeting_id,
            title=r.title,
            anchor_datetime=r.anchor_datetime,
            operational_mode=r.operational_mode,
            status=r.status,
            pipeline_revision=r.pipeline_revision,
            organization_id=r.organization_id,
            project_id=r.project_id,
            department_id=r.department_id,
            visibility=MeetingVisibility(r.visibility),
            created_by=r.created_by,
        )
        for r in records
    ]


@router.get(
    "/{project_id}/actions",
    response_model=list[ProjectActionRollupItem],
    summary="Tổng hợp toàn bộ Việc cần làm xuyên suốt các cuộc họp trong dự án",
)
async def list_project_actions(
    project_id: str,
    status_filter: str | None = Query(default=None, alias="status"),
    assignee: str | None = Query(default=None),
    unassigned_only: bool = Query(default=False, alias="unassignedOnly"),
    current_user: UserResponse = Depends(get_active_user),
) -> list[ProjectActionRollupItem]:
    return await project_service.list_project_actions(
        current_user,
        project_id,
        status_filter=status_filter,
        assignee=assignee,
        unassigned_only=unassigned_only,
    )


@router.get(
    "/{project_id}/decisions",
    response_model=list[ProjectDecisionRollupItem],
    summary="Tổng hợp Sổ Quyết định xuyên suốt các cuộc họp trong dự án",
)
async def list_project_decisions(
    project_id: str,
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: UserResponse = Depends(get_active_user),
) -> list[ProjectDecisionRollupItem]:
    return await project_service.list_project_decisions(
        current_user,
        project_id,
        status_filter=status_filter,
    )


@router.post(
    "/{project_id}/chat",
    response_model=ProjectChatResponse,
    summary="Hỏi đáp AI xuyên suốt toàn bộ cuộc họp, quyết định và việc cần làm của dự án",
)
async def project_chat(
    project_id: str,
    request: ProjectChatRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProjectChatResponse:
    meetings = await project_service.list_project_meetings(current_user, project_id)
    history = [{"role": t.role, "content": t.content} for t in request.chat_history]
    try:
        answer, citations = await rag_service.answer_project(
            project_id=project_id,
            question=request.question,
            meetings=meetings,
            chat_history=history,
            limit=request.limit,
            settings=settings,
        )
    except ChatLlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ProjectChatResponse(
        project_id=project_id,
        answer=answer,
        citations=[
            ProjectChatCitation(
                meeting_id=str(c["meetingId"]),
                meeting_title=str(c["meetingTitle"]),
                meeting_date=c["meetingDate"],
                source_id=str(c["sourceId"]),
                start_time=float(c.get("startTime", 0.0)),
                end_time=float(c.get("endTime", 0.0)),
                speaker_label=str(c.get("speakerLabel") or "SPEAKER_00"),
                quote=str(c.get("quote") or ""),
                chunk_type=str(c.get("chunkType") or "TRANSCRIPT"),
            )
            for c in citations
        ],
    )
