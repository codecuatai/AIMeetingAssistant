"""Quản lý tài khoản và xác thực; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

import inspect
from typing import Any
from fastapi import HTTPException, status

from core.security import create_access_token, hash_password, verify_password
from modules.identity.schemas import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
    UserRole,
)


async def _resolve(val: Any) -> Any:
    """Tìm bản ghi người dùng theo định danh để xử lý xác thực."""
    if inspect.isawaitable(val):
        return await val
    return val


class IdentityApplicationService:
    """Triển khai danh tính application service và quản lý các thao tác liên quan."""
    def __init__(self, repository: Any) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.repository = repository

    async def register(self, request: RegisterRequest) -> AuthTokenResponse:
        """Kiểm tra và tạo tài khoản người dùng mới."""
        existing = await _resolve(self.repository.get_by_email(str(request.email)))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "EMAIL_ALREADY_EXISTS", "message": "Email này đã được sử dụng."},
            )

        hashed = hash_password(request.password)
        user = await _resolve(
            self.repository.create(
                email=str(request.email).lower(),
                password_hash=hashed,
                display_name=request.display_name,
                organization_name=request.organization_name,
            )
        )

        claims = {
            "sub": str(user.id),
            "email": user.email,
            "org_id": str(user.organization_id),
            "role": user.role,
        }
        token = create_access_token(claims)
        user_response = UserResponse(
            id=str(user.id),
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            organization_id=str(user.organization_id),
            organization_name=user.organization_name,
        )
        return AuthTokenResponse(
            access_token=token,
            token_type="Bearer",
            expires_in=86400,
            user=user_response,
        )

    async def login(self, request: LoginRequest) -> AuthTokenResponse:
        """Xác thực tài khoản và trả token cho phiên đăng nhập."""
        user = await _resolve(self.repository.get_by_email(str(request.email)))
        if user is None or not user.password_hash or not verify_password(request.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_CREDENTIALS", "message": "Email hoặc mật khẩu không chính xác."},
            )

        claims = {
            "sub": str(user.id),
            "email": user.email,
            "org_id": str(user.organization_id),
            "role": user.role,
        }
        token = create_access_token(claims)
        user_response = UserResponse(
            id=str(user.id),
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            organization_id=str(user.organization_id),
            organization_name=user.organization_name,
        )
        return AuthTokenResponse(
            access_token=token,
            token_type="Bearer",
            expires_in=86400,
            user=user_response,
        )

    async def get_user_profile(self, user_id: str) -> UserResponse:
        """Trả về người dùng hồ sơ từ danh tính application service."""
        user = await _resolve(self.repository.get_by_id(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "Không tìm thấy người dùng."},
            )
        return UserResponse(
            id=str(user.id),
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            organization_id=str(user.organization_id),
            organization_name=user.organization_name,
        )
