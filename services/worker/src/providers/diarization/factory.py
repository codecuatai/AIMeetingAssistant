"""Adapter xác định người nói; chọn adapter theo cấu hình runtime."""

from core.config import WorkerSettings
from infrastructure.storage import ObjectStore

from .energy import EnergyDiarizationProvider


def build_diarization_provider(settings: WorkerSettings, store: ObjectStore):
    """Tạo diarization nhà cung cấp từ dữ liệu đầu vào."""
    return EnergyDiarizationProvider(store)
