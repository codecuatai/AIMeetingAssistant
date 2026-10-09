from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: datetime
    checks: dict[str, str] = Field(default_factory=dict)


@router.get("/live", response_model=HealthResponse)
async def live() -> HealthResponse:
    return HealthResponse(status="ok", service="api", timestamp=datetime.now(UTC), checks={"process": "ok"})


@router.get("/ready", response_model=HealthResponse)
async def ready() -> HealthResponse:
    # This remains explicit until real DB, Redis and object-storage probes are wired.
    return HealthResponse(
        status="degraded",
        service="api",
        timestamp=datetime.now(UTC),
        checks={"database": "not_configured", "redis": "not_configured", "object_storage": "not_configured"},
    )
