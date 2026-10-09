from worker.core.config import WorkerSettings
from worker.infrastructure.storage import ObjectStore

from .energy import EnergyDiarizationProvider


def build_diarization_provider(settings: WorkerSettings, store: ObjectStore):
    return EnergyDiarizationProvider(store)
