"""Thành phần dự án; cung cấp dependency cho các route API."""

from typing import Any
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config import settings
from core.security import decode_access_token
from infrastructure.database.in_memory import InMemoryIdentityRepository, InMemoryMeetingRepository
from infrastructure.object_storage.storage import ObjectStorage, build_object_storage
from modules.identity.service import IdentityApplicationService
from modules.meetings.ports import MeetingRepository
from modules.meetings.service import MeetingApplicationService
from modules.rag.service import RagService
from modules.voice_profiles.repository import (
    InMemoryVoiceProfileRepository,
    PostgresVoiceProfileRepository,
    VoiceProfileRepository,
)
from modules.voice_profiles.service import VoiceProfileService

meeting_repository: MeetingRepository
identity_repository: Any
voice_profile_repository: VoiceProfileRepository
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
    voice_profile_repository = PostgresVoiceProfileRepository(
        meeting_repository.engine,
        organization_slug=settings.default_organization_slug,
        organization_name=settings.default_organization_name,
    )
else:
    meeting_repository = InMemoryMeetingRepository()
    identity_repository = InMemoryIdentityRepository()
    voice_profile_repository = InMemoryVoiceProfileRepository()

meeting_service = MeetingApplicationService(meeting_repository)
identity_service = IdentityApplicationService(identity_repository)
object_storage: ObjectStorage = build_object_storage(settings)
rag_service = RagService(settings, engine=getattr(meeting_repository, "engine", None))
voice_profile_service = VoiceProfileService(voice_profile_repository, object_storage, settings)

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Trả về hiện tại người dùng từ nguồn dữ liệu hiện hành."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Yêu cầu đăng nhập để tiếp tục."},
        )
    try:
        payload = decode_access_token(credentials.credentials)
        return payload
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Token không hợp lệ hoặc đã hết hạn."},
        )
