"""Thành phần dự án; cung cấp dependency cho các route API."""

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config import settings
from core.security import decode_access_token
from infrastructure.database.in_memory import InMemoryIdentityRepository, InMemoryMeetingRepository
from infrastructure.object_storage.storage import ObjectStorage, build_object_storage
from modules.chat.broker import ChatRealtimeBroker
from modules.chat.repository import InMemoryChatRepository, PostgresChatRepository
from modules.chat.service import ChatApplicationService
from modules.identity.schemas import MembershipStatus, UserResponse, UserRole
from modules.identity.service import IdentityApplicationService
from modules.meetings.ports import MeetingRepository
from modules.meetings.service import MeetingApplicationService
from modules.projects.repository import InMemoryProjectRepository, PostgresProjectRepository
from modules.projects.service import ProjectApplicationService
from modules.rag.service import RagService

meeting_repository: MeetingRepository
identity_repository: InMemoryIdentityRepository | object
chat_repository: InMemoryChatRepository | PostgresChatRepository
project_repository: InMemoryProjectRepository | PostgresProjectRepository
if settings.persistence_backend == "postgres":
    from infrastructure.database.postgres import PostgresIdentityRepository, PostgresMeetingRepository

    meeting_repository = PostgresMeetingRepository(
        settings.database_url,
        organization_slug=settings.default_organization_slug,
        organization_name=settings.default_organization_name,
        user_email=settings.default_user_email,
        user_name=settings.default_user_name,
    )
    identity_repository = PostgresIdentityRepository(meeting_repository.engine)
    chat_repository = PostgresChatRepository(meeting_repository.engine)
    project_repository = PostgresProjectRepository(meeting_repository.engine)
else:
    meeting_repository = InMemoryMeetingRepository()
    identity_repository = InMemoryIdentityRepository()
    chat_repository = InMemoryChatRepository()
    project_repository = InMemoryProjectRepository(identity_repository)

meeting_service = MeetingApplicationService(meeting_repository)
identity_service = IdentityApplicationService(identity_repository)
project_service = ProjectApplicationService(project_repository, identity_service, meeting_service)
chat_broker = ChatRealtimeBroker(
    settings.redis_url,
    enable_redis=settings.persistence_backend == "postgres",
)
chat_service = ChatApplicationService(chat_repository, identity_service, chat_broker)
object_storage: ObjectStorage = build_object_storage(settings)
rag_service = RagService(settings, engine=getattr(meeting_repository, "engine", None))

bearer_scheme = HTTPBearer(auto_error=False)


async def _authenticate_token(raw_token: str | None) -> UserResponse:
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Yêu cầu đăng nhập để tiếp tục."},
        )
    try:
        payload = decode_access_token(raw_token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Token không hợp lệ hoặc đã hết hạn."},
        ) from None
    return await identity_service.get_user_profile(str(payload["sub"]))


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserResponse:
    """Giải mã JWT và kiểm tra hồ sơ người dùng hiện hành."""
    return await _authenticate_token(credentials.credentials if credentials else None)


async def get_active_user(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """Yêu cầu tài khoản đang ở trạng thái ACTIVE trong doanh nghiệp/team."""
    if current_user.membership_status == MembershipStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MEMBERSHIP_PENDING",
                "message": "Tài khoản đang chờ quản trị viên doanh nghiệp phê duyệt.",
            },
        )
    if current_user.membership_status == MembershipStatus.REMOVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_REMOVED",
                "message": "Tài khoản đã bị quản trị viên doanh nghiệp vô hiệu hóa.",
            },
        )
    if current_user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PASSWORD_CHANGE_REQUIRED",
                "message": "Vui lòng đổi mật khẩu tạm trước khi sử dụng hệ thống.",
            },
        )
    if current_user.voice_enrollment_required and not current_user.voice_enrollment_completed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "VOICE_ENROLLMENT_REQUIRED",
                "message": "Vui lòng hoàn tất bước cung cấp mẫu giọng nói trước khi truy cập cuộc họp.",
            },
        )
    return current_user


async def get_active_user_sse(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token: str | None = Query(default=None),
) -> UserResponse:
    """Hỗ trợ xác thực Bearer header hoặc ?token= cho luồng EventSource SSE."""
    raw_token = credentials.credentials if credentials else token
    user = await _authenticate_token(raw_token)
    return await get_active_user(user)


async def require_org_admin(
    current_user: UserResponse = Depends(get_active_user),
) -> UserResponse:
    """Chỉ cho phép ADMIN doanh nghiệp thực hiện thao tác quản trị tổ chức và nhân sự."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Chỉ Admin doanh nghiệp mới có quyền thực hiện thao tác này.",
            },
        )
    return current_user


async def require_meeting_manager(
    current_user: UserResponse = Depends(get_active_user),
) -> UserResponse:
    """Chỉ cho phép ADMIN hoặc MANAGER tạo/ghi âm/tải lên/xử lý/duyệt cuộc họp và tạo dự án."""
    if current_user.role not in {UserRole.ADMIN, UserRole.MANAGER}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MANAGER_OR_ADMIN_REQUIRED",
                "message": "Chỉ Quản lý hoặc Admin doanh nghiệp mới có quyền thực hiện thao tác này.",
            },
        )
    return current_user
