"""Bộ định tuyến HTTP của API; gộp các nhóm endpoint vào một router."""

from fastapi import APIRouter

from api.routes.auth import router as auth_router
from api.routes.chat import router as chat_router
from api.routes.health import router as health_router
from api.routes.meetings import router as meetings_router
from api.routes.org_admin import router as org_admin_router
from api.routes.organizations import router as organizations_router
from api.routes.projects import router as projects_router
from api.routes.system import router as system_router
from api.routes.voice_directory import router as voice_directory_router
from api.routes.voice_profiles import router as voice_profiles_router
from api.routes.recording_stream import router as recording_stream_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health", tags=["health"])
api_router.include_router(auth_router, prefix="/v1/auth", tags=["auth"])
api_router.include_router(chat_router, prefix="/v1/chat", tags=["chat"])
api_router.include_router(org_admin_router, prefix="/v1/org", tags=["organization-admin"])
api_router.include_router(organizations_router, prefix="/v1/organizations", tags=["organizations"])
api_router.include_router(voice_profiles_router, prefix="/v1/users", tags=["voice-profiles"])
api_router.include_router(voice_directory_router, prefix="/v1/voice-directory", tags=["voice-directory"])
api_router.include_router(projects_router, prefix="/v1/projects", tags=["projects"])
api_router.include_router(meetings_router, prefix="/v1/meetings", tags=["meetings"])
api_router.include_router(system_router, prefix="/v1/system", tags=["system"])
api_router.include_router(recording_stream_router, prefix="/v1/meetings", tags=["meetings"])
