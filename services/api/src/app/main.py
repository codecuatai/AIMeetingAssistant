from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Database, Redis and object-storage clients will be initialized here once adapters are enabled.
    yield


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
    allow_headers=["Authorization", "Content-Type", "X-Contract-Version"],
)
app.include_router(api_router, prefix="/api")
