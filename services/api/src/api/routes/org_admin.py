"""Endpoint quản trị nội bộ doanh nghiệp/team: cấu hình, phòng ban và nhân sự."""

from collections import deque
from contextlib import suppress
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from dependencies import chat_service, identity_service, object_storage, require_org_admin
from modules.identity.schemas import (
    AdminCreateMemberRequest,
    AdminCreateMemberResponse,
    AdminResetPasswordRequest,
    AdminResetPasswordResponse,
    CreateDepartmentRequest,
    DepartmentAdminResponse,
    MembershipStatus,
    OrganizationDetailResponse,
    OrganizationMemberResponse,
    RemoveMemberResponse,
    ResetMemberVoiceProfileRequest,
    UpdateDepartmentRequest,
    UpdateMemberRequest,
    UpdateOrganizationRequest,
    UserResponse,
)

router = APIRouter()

_VOICE_SAMPLE_RATE_LIMIT = 30
_voice_sample_access_windows: dict[str, deque[float]] = {}


def _check_voice_sample_rate_limit(admin_user_id: str) -> None:
    now = time.monotonic()
    window = _voice_sample_access_windows.setdefault(admin_user_id, deque())
    while window and now - window[0] > 60.0:
        window.popleft()
    if len(window) >= _VOICE_SAMPLE_RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "VOICE_SAMPLE_RATE_LIMITED",
                "message": "Bạn đang phát quá nhiều mẫu giọng nói trong 1 phút. Vui lòng thử lại sau.",
            },
        )
    window.append(now)


@router.get("", response_model=OrganizationDetailResponse, summary="Xem thông tin doanh nghiệp/team")
async def get_organization(
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationDetailResponse:
    """Trả thông tin tổ chức, mã mời và danh sách phòng ban thuộc quyền quản trị viên."""
    return await identity_service.get_organization_detail(current_admin.organization_id)


@router.patch("", response_model=OrganizationDetailResponse, summary="Cập nhật cấu hình doanh nghiệp/team")
async def update_organization(
    request: UpdateOrganizationRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationDetailResponse:
    """Cập nhật tên và chính sách phê duyệt thành viên/giọng nói."""
    return await identity_service.update_organization(current_admin.organization_id, request)


@router.post(
    "/company-code/rotate",
    response_model=OrganizationDetailResponse,
    summary="Tạo lại mã doanh nghiệp/team mới",
)
async def rotate_company_code(
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationDetailResponse:
    """Vô hiệu hóa mã mời cũ và sinh mã mời mới cho tổ chức."""
    return await identity_service.rotate_company_code(current_admin.organization_id)


@router.get(
    "/departments",
    response_model=list[DepartmentAdminResponse],
    summary="Liệt kê phòng ban trong doanh nghiệp",
)
async def list_departments(
    current_admin: UserResponse = Depends(require_org_admin),
) -> list[DepartmentAdminResponse]:
    """Liệt kê tất cả phòng ban và số lượng nhân viên đang hoạt động."""
    return await identity_service.list_departments(current_admin.organization_id)


@router.post(
    "/departments",
    response_model=DepartmentAdminResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo phòng ban mới",
)
async def create_department(
    request: CreateDepartmentRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> DepartmentAdminResponse:
    """Thêm phòng ban mới vào doanh nghiệp hiện tại và tự tạo kênh chat phòng ban."""
    dept = await identity_service.create_department(current_admin.organization_id, request)
    await chat_service.on_department_created(
        current_admin.organization_id, dept.id, dept.name, created_by=current_admin.id
    )
    return dept


@router.patch(
    "/departments/{department_id}",
    response_model=DepartmentAdminResponse,
    summary="Đổi tên phòng ban",
)
async def update_department(
    department_id: str,
    request: UpdateDepartmentRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> DepartmentAdminResponse:
    """Đổi tên phòng ban trong phạm vi doanh nghiệp và đồng bộ tên kênh chat."""
    dept = await identity_service.update_department(current_admin.organization_id, department_id, request)
    await chat_service.on_department_updated(current_admin.organization_id, dept.id, dept.name)
    return dept


@router.delete(
    "/departments/{department_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa phòng ban",
)
async def delete_department(
    department_id: str,
    unassign_members: bool = Query(default=False, alias="unassignMembers"),
    current_admin: UserResponse = Depends(require_org_admin),
) -> None:
    """Xóa phòng ban (chặn nếu còn nhân viên trừ khi bật unassignMembers=true) và lưu trữ kênh chat."""
    await identity_service.delete_department(
        current_admin.organization_id,
        department_id,
        unassign_members=unassign_members,
    )
    await chat_service.on_department_deleted(current_admin.organization_id, department_id)


@router.get(
    "/members",
    response_model=list[OrganizationMemberResponse],
    summary="Liệt kê nhân viên trong doanh nghiệp",
)
async def list_members(
    member_status: MembershipStatus | None = Query(default=None, alias="status"),
    department_id: str | None = Query(default=None, alias="departmentId"),
    current_admin: UserResponse = Depends(require_org_admin),
) -> list[OrganizationMemberResponse]:
    """Liệt kê nhân viên theo trạng thái (PENDING/ACTIVE/REMOVED) và phòng ban."""
    return await identity_service.list_members(
        current_admin.organization_id,
        member_status=member_status,
        department_id=department_id,
    )


@router.post(
    "/members",
    response_model=AdminCreateMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin doanh nghiệp chủ động cấp tài khoản cho nhân viên mới",
)
async def create_member(
    request: AdminCreateMemberRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> AdminCreateMemberResponse:
    """Tạo tài khoản nhân viên ở trạng thái ACTIVE, trả mật khẩu tạm 1 lần và đồng bộ nhóm chat."""
    created = await identity_service.create_member_by_admin(
        current_admin.organization_id,
        request,
        actor_user_id=current_admin.id,
    )
    await chat_service.on_member_approved(
        current_admin.organization_id,
        user_id=created.member.user_id,
        display_name=created.member.display_name,
        department_id=created.member.department_id,
        department_name=created.member.department_name,
    )
    return created


@router.post(
    "/members/{user_id}/reset-password",
    response_model=AdminResetPasswordResponse,
    summary="Admin đặt lại mật khẩu tạm cho nhân viên",
)
async def reset_member_password(
    user_id: str,
    request: AdminResetPasswordRequest | None = None,
    current_admin: UserResponse = Depends(require_org_admin),
) -> AdminResetPasswordResponse:
    """Sinh mật khẩu tạm mới (hiển thị 1 lần) và yêu cầu nhân viên đổi lại khi đăng nhập."""
    return await identity_service.reset_member_password(
        current_admin.organization_id,
        user_id,
        request,
    )


@router.post(
    "/members/{user_id}/approve",
    response_model=OrganizationMemberResponse,
    summary="Phê duyệt nhân viên mới vào doanh nghiệp",
)
async def approve_member(
    user_id: str,
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationMemberResponse:
    """Chuyển trạng thái nhân viên từ PENDING sang ACTIVE và tự đưa vào nhóm chat."""
    member = await identity_service.approve_member(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
    )
    await chat_service.on_member_approved(
        current_admin.organization_id,
        user_id=member.user_id,
        display_name=member.display_name,
        department_id=member.department_id,
        department_name=member.department_name,
    )
    return member


@router.patch(
    "/members/{user_id}",
    response_model=OrganizationMemberResponse,
    summary="Cập nhật phòng ban hoặc vai trò nhân viên",
)
async def update_member(
    user_id: str,
    request: UpdateMemberRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationMemberResponse:
    """Cập nhật phòng ban hoặc vai trò thành viên cùng doanh nghiệp và đồng bộ kênh chat."""
    before = await identity_service.get_member_in_organization(current_admin.organization_id, user_id)
    prev_dept_id = before.department_id if before else None
    updated = await identity_service.update_member(current_admin.organization_id, user_id, request)
    await chat_service.on_member_updated(
        current_admin.organization_id,
        user_id=updated.user_id,
        display_name=updated.display_name,
        previous_department_id=prev_dept_id,
        new_department_id=updated.department_id,
        new_department_name=updated.department_name,
    )
    return updated


@router.delete(
    "/members/{user_id}",
    response_model=RemoveMemberResponse,
    summary="Xóa nhân viên khỏi doanh nghiệp",
)
async def remove_member(
    user_id: str,
    current_admin: UserResponse = Depends(require_org_admin),
) -> RemoveMemberResponse:
    """Vô hiệu hóa tài khoản nhân viên, xóa dữ liệu giọng nói và thu hồi phiên chat realtime."""
    result = await identity_service.remove_member(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
    )
    await chat_service.on_member_removed(user_id)
    return result


@router.get(
    "/members/{user_id}/voice-sample",
    summary="Nghe mẫu giọng nói đã lưu của nhân viên trong doanh nghiệp",
)
async def stream_member_voice_sample(
    user_id: str,
    current_admin: UserResponse = Depends(require_org_admin),
) -> Response:
    """Phát luồng audio/wav mẫu giọng nói của nhân viên thuộc cùng doanh nghiệp, có audit và no-store."""
    _check_voice_sample_rate_limit(current_admin.id)
    object_key = await identity_service.get_member_voice_sample_key(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
    )
    try:
        audio_bytes = object_storage.get(object_key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "VOICE_SAMPLE_NOT_FOUND",
                "message": "Không tìm thấy tệp âm thanh mẫu trên kho lưu trữ.",
            },
        ) from None
    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={
            "Content-Disposition": 'inline; filename="voice-sample.wav"',
            "Cache-Control": "private, no-store, max-age=0",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/members/{user_id}/voice-profile/reset",
    response_model=OrganizationMemberResponse,
    summary="Xóa mẫu giọng cũ và yêu cầu nhân viên thu lại mẫu giọng nói",
)
async def reset_member_voice_profile(
    user_id: str,
    request: ResetMemberVoiceProfileRequest | None = None,
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationMemberResponse:
    """Xóa hồ sơ giọng nói trên DB + S3 để nhân viên thực hiện thu mẫu lại."""
    member, object_key = await identity_service.reset_member_voice_profile(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
        reason=request.reason if request else None,
    )
    if object_key:
        with suppress(Exception):
            object_storage.delete(object_key)
    return member
