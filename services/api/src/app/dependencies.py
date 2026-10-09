from app.core.config import settings
from app.infrastructure.database.in_memory import InMemoryMeetingRepository
from app.infrastructure.object_storage.storage import ObjectStorage, build_object_storage
from app.modules.meetings.service import MeetingApplicationService

if settings.persistence_backend == "postgres":
    from app.infrastructure.database.postgres import PostgresMeetingRepository

    meeting_repository = PostgresMeetingRepository(
        settings.database_url,
        organization_slug=settings.default_organization_slug,
        organization_name=settings.default_organization_name,
        user_email=settings.default_user_email,
        user_name=settings.default_user_name,
    )
else:
    meeting_repository = InMemoryMeetingRepository()

meeting_service = MeetingApplicationService(meeting_repository)
object_storage: ObjectStorage = build_object_storage(settings)
