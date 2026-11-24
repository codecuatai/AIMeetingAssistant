"""Các endpoint HTTP của API; định nghĩa API đăng ký, đăng nhập và nhận diện người dùng."""

from fastapi import APIRouter, Depends, status

from dependencies import get_current_user, identity_service
from modules.identity.schemas import (
    AuthTokenResponse,
    LoginRequest,
    RegisterMemberRequest,
    RegisterOrganizationRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter()


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản mới",
)
async def register(request: RegisterRequest) -> AuthTokenResponse:
    """Kiểm tra và tạo tài khoản người dùng mới."""
    return await identity_service.register(request)


@router.post(
    "/register-organization",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký Doanh nghiệp hoặc Teamwork tự do mới",
)
async def register_organization(request: RegisterOrganizationRequest) -> AuthTokenResponse:
    """Tạo tổ chức, cấp mã doanh nghiệp/team và tài khoản quản trị nội bộ."""
    return await identity_service.register_organization(request)


@router.post(
    "/register-member",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Nhân viên/thành viên tự đăng ký bằng mã doanh nghiệp",
)
async def register_member(request: RegisterMemberRequest) -> AuthTokenResponse:
    """Tạo tài khoản nhân viên và gắn vào doanh nghiệp/phòng ban theo mã mời."""
    return await identity_service.register_member(request)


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
