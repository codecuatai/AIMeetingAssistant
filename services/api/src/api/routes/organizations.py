"""Các endpoint tra cứu thông tin công khai của tổ chức theo mã doanh nghiệp."""

from fastapi import APIRouter, Query

from dependencies import identity_service
from modules.identity.schemas import OrganizationLookupResponse

router = APIRouter()


@router.get(
    "/lookup",
    response_model=OrganizationLookupResponse,
    summary="Tra cứu doanh nghiệp/team và danh sách phòng ban theo mã",
)
async def lookup_organization(
    code: str = Query(min_length=4, max_length=32, description="Mã doanh nghiệp hoặc mã mời team"),
) -> OrganizationLookupResponse:
    """Trả về thông tin tối thiểu để nhân viên chọn phòng ban khi đăng ký."""
    return await identity_service.lookup_organization(code)
