"""Endpoint quản trị nội bộ doanh nghiệp/team: cấu hình, phòng ban và nhân sự."""

from fastapi import APIRouter, Depends, Query, status

from dependencies import identity_service, require_org_admin
from modules.identity.schemas import (
    CreateDepartmentRequest,
    DepartmentAdminResponse,
    MembershipStatus,
    OrganizationDetailResponse,
    OrganizationMemberResponse,
    RemoveMemberResponse,
    UpdateDepartmentRequest,
    UpdateMemberRequest,
    UpdateOrganizationRequest,
    UserResponse,
)

router = APIRouter()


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
    """Thêm phòng ban mới vào doanh nghiệp hiện tại."""
    return await identity_service.create_department(current_admin.organization_id, request)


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
    """Đổi tên phòng ban trong phạm vi doanh nghiệp."""
    return await identity_service.update_department(current_admin.organization_id, department_id, request)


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
    """Xóa phòng ban (chặn nếu còn nhân viên trừ khi bật unassignMembers=true)."""
    await identity_service.delete_department(
        current_admin.organization_id,
        department_id,
        unassign_members=unassign_members,
    )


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
    "/members/{user_id}/approve",
    response_model=OrganizationMemberResponse,
    summary="Phê duyệt nhân viên mới vào doanh nghiệp",
)
async def approve_member(
    user_id: str,
    current_admin: UserResponse = Depends(require_org_admin),
) -> OrganizationMemberResponse:
    """Chuyển trạng thái nhân viên từ PENDING sang ACTIVE."""
    return await identity_service.approve_member(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
    )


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
    """Cập nhật phòng ban hoặc vai trò thành viên cùng doanh nghiệp."""
    return await identity_service.update_member(current_admin.organization_id, user_id, request)


@router.delete(
    "/members/{user_id}",
    response_model=RemoveMemberResponse,
    summary="Xóa nhân viên khỏi doanh nghiệp",
)
async def remove_member(
    user_id: str,
    current_admin: UserResponse = Depends(require_org_admin),
) -> RemoveMemberResponse:
    """Vô hiệu hóa tài khoản nhân viên trong doanh nghiệp và xóa dữ liệu giọng nói."""
    return await identity_service.remove_member(
        current_admin.organization_id,
        user_id,
        actor_user_id=current_admin.id,
    )
