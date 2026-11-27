"""Thành phần dự án; khởi tạo FastAPI, middleware và vòng đời ứng dụng."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.router import api_router
from core.config import settings
from dependencies import chat_broker, chat_repository, meeting_repository, object_storage


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Khởi tạo và đóng tài nguyên dùng chung trong vòng đời FastAPI."""
    initialize = getattr(meeting_repository, "initialize", None)
    if initialize is not None:
        await initialize()
    chat_init = getattr(chat_repository, "initialize", None)
    if chat_init is not None:
        await chat_init()
    await chat_broker.start()
    storage_initialize = getattr(object_storage, "initialize", None)
    if storage_initialize is not None:
        storage_initialize()
    yield
    from modules.realtime.session import recording_sessions
    await recording_sessions.close()
    await chat_broker.close()
    close = getattr(meeting_repository, "close", None)
    if close is not None:
        await close()


app = FastAPI(
    title="AI Meeting Assistant API",
    version="0.1.0",
    description="Evidence-grounded meeting intelligence API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.web_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Contract-Version", "X-Filename"],
)
app.include_router(api_router, prefix="/api")
