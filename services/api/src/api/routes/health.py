"""Các endpoint HTTP của API; định nghĩa API kiểm tra liveness và readiness."""

from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from core.config import settings
from dependencies import meeting_repository, object_storage

router = APIRouter()


class HealthResponse(BaseModel):
    """Biểu diễn trạng thái dịch vụ phản hồi và các trường dữ liệu liên quan."""
    status: str
    service: str
    timestamp: datetime
    checks: dict[str, str] = Field(default_factory=dict)


@router.get("/live", response_model=HealthResponse)
async def live() -> HealthResponse:
    """Trả liveness khi tiến trình API vẫn phản hồi."""
    return HealthResponse(status="ok", service="api", timestamp=datetime.now(UTC), checks={"process": "ok"})


@router.get("/ready", response_model=HealthResponse)
async def ready() -> HealthResponse:
    """Kiểm tra khả năng kết nối các dependency bắt buộc trước khi báo sẵn sàng."""
    checks: dict[str, str] = {"database": "memory", "redis": "unknown", "object_storage": "configured"}
    if settings.persistence_backend == "postgres":
        try:
            engine = getattr(meeting_repository, "engine", None)
            if engine is None:
                raise RuntimeError("postgres repository engine is unavailable")
            async with engine.connect() as connection:
                await connection.exec_driver_sql("SELECT 1")
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
    try:
        from redis.asyncio import Redis

        client = Redis.from_url(settings.redis_url)
        await client.ping()
        await client.aclose()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"
    checks["object_storage"] = "ok" if object_storage is not None else "unavailable"
    ready_status = "ok" if all(value in {"ok", "memory", "configured"} for value in checks.values()) else "degraded"
    return HealthResponse(
        status=ready_status,
        service="api",
        timestamp=datetime.now(UTC),
        checks=checks,
    )
