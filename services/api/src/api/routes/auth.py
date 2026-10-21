"""Các endpoint HTTP của API; định nghĩa API đăng ký, đăng nhập và nhận diện người dùng."""

from typing import Any
from fastapi import APIRouter, Depends, status

from dependencies import get_current_user, identity_service
from modules.identity.schemas import (
    AuthTokenResponse,
    LoginRequest,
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
async def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    """Trả về me từ nguồn dữ liệu hiện hành."""
    return await identity_service.get_user_profile(str(current_user["sub"]))
