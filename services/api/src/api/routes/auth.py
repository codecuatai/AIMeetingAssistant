"""Các endpoint HTTP của API; định nghĩa API đăng nhập, đổi mật khẩu và nhận diện người dùng."""

from fastapi import APIRouter, Depends, HTTPException, status

from core.config import settings
from dependencies import chat_service, get_current_user, identity_service
from modules.identity.schemas import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ChangePasswordResponse,
    LoginRequest,
    MembershipStatus,
    RegisterMemberRequest,
    RegisterOrganizationRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter()


def _ensure_public_registration_enabled() -> None:
    if not settings.public_registration_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "REGISTRATION_DISABLED",
                "message": "Tính năng tự đăng ký đã bị tắt. Vui lòng liên hệ Admin doanh nghiệp để được cấp tài khoản.",
            },
        )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản mới (tắt mặc định trong chế độ doanh nghiệp)",
)
async def register(request: RegisterRequest) -> AuthTokenResponse:
    """Kiểm tra và tạo tài khoản người dùng mới khi bật chế độ đăng ký công khai."""
    _ensure_public_registration_enabled()
    result = await identity_service.register(request)
    await chat_service.on_organization_created(
        result.user.organization_id, created_by=result.user.id
    )
    return result


@router.post(
    "/register-organization",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký Doanh nghiệp mới (tắt mặc định trong chế độ doanh nghiệp)",
)
async def register_organization(request: RegisterOrganizationRequest) -> AuthTokenResponse:
    """Tạo tổ chức và tài khoản quản trị nội bộ khi bật chế độ đăng ký công khai."""
    _ensure_public_registration_enabled()
    result = await identity_service.register_organization(request)
    await chat_service.on_organization_created(
        result.user.organization_id, created_by=result.user.id
    )
    return result


@router.post(
    "/register-member",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Nhân viên tự đăng ký bằng mã doanh nghiệp (tắt mặc định)",
)
async def register_member(request: RegisterMemberRequest) -> AuthTokenResponse:
    """Tạo tài khoản nhân viên theo mã mời khi bật chế độ đăng ký công khai."""
    _ensure_public_registration_enabled()
    result = await identity_service.register_member(request)
    if result.user.membership_status == MembershipStatus.ACTIVE:
        await chat_service.on_member_approved(
            result.user.organization_id,
            user_id=result.user.id,
            display_name=result.user.display_name,
            department_id=result.user.department_id,
            department_name=result.user.department_name,
        )
    return result


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Đăng nhập tài khoản",
)
async def login(request: LoginRequest) -> AuthTokenResponse:
    """Xác thực tài khoản và trả token cho phiên đăng nhập."""
    return await identity_service.login(request)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Lấy thông tin tài khoản đang đăng nhập",
)
async def get_me(current_user: UserResponse = Depends(get_current_user)) -> UserResponse:
    """Trả về hồ sơ người dùng từ nguồn dữ liệu hiện hành."""
    return current_user


@router.post(
    "/change-password",
    response_model=ChangePasswordResponse,
    summary="Đổi mật khẩu tài khoản đang đăng nhập",
)
async def change_password(
    request: ChangePasswordRequest,
    current_user: UserResponse = Depends(get_current_user),
) -> ChangePasswordResponse:
    """Cho phép nhân viên tự đổi mật khẩu (bao gồm lần đầu đổi mật khẩu tạm do Admin cấp)."""
    return await identity_service.change_password(current_user, request)
