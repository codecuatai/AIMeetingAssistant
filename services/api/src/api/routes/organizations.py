"""Các endpoint tra cứu thông tin công khai của tổ chức theo mã doanh nghiệp."""

from fastapi import APIRouter, HTTPException, Query, status

from core.config import settings
from dependencies import identity_service
from modules.identity.schemas import OrganizationLookupResponse

router = APIRouter()


@router.get(
    "/lookup",
    response_model=OrganizationLookupResponse,
    summary="Tra cứu doanh nghiệp/team và danh sách phòng ban theo mã (tắt mặc định)",
)
async def lookup_organization(
    code: str = Query(min_length=4, max_length=32, description="Mã doanh nghiệp hoặc mã mời team"),
) -> OrganizationLookupResponse:
    """Trả về thông tin tối thiểu khi bật đăng ký công khai; mặc định chặn để tránh lộ dữ liệu tổ chức."""
    if not settings.public_registration_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "REGISTRATION_DISABLED",
                "message": "Tính năng tự đăng ký đã bị tắt. Vui lòng liên hệ Admin doanh nghiệp để được cấp tài khoản.",
            },
        )
    return await identity_service.lookup_organization(code)
