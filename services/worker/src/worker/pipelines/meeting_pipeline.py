from dataclasses import dataclass
from enum import StrEnum


class PipelineStage(StrEnum):
    MEDIA_INGESTION = "MEDIA_INGESTION"
    AUDIO_PREPROCESSING = "AUDIO_PREPROCESSING"
    SPEECH_TO_TEXT = "SPEECH_TO_TEXT"
    SPEAKER_DIARIZATION = "SPEAKER_DIARIZATION"
    INTELLIGENCE = "INTELLIGENCE"
    RAG_INDEXING = "RAG_INDEXING"
    EXPORT = "EXPORT"


@dataclass(frozen=True, slots=True)
class PipelineCheckpoint:
    meeting_id: str
    revision: int
    completed_stages: tuple[PipelineStage, ...] = ()

    def next_stage(self) -> PipelineStage | None:
        for stage in PipelineStage:
            if stage not in self.completed_stages:
                return stage
        return None


class MeetingPipeline:
    """Orchestration plan; concrete stage execution is injected by workers."""

    stages = tuple(PipelineStage)

    def plan(self, meeting_id: str, revision: int = 1) -> PipelineCheckpoint:
        return PipelineCheckpoint(meeting_id=meeting_id, revision=revision)
