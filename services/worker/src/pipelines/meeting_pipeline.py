"""Điều phối các giai đoạn xử lý cuộc họp; định nghĩa thứ tự và trạng thái pipeline."""

from dataclasses import dataclass
from enum import StrEnum


class PipelineStage(StrEnum):
    """Định nghĩa pipeline giai đoạn cho thành phần này."""
    MEDIA_INGESTION = "MEDIA_INGESTION"
    AUDIO_PREPROCESSING = "AUDIO_PREPROCESSING"
    SPEECH_TO_TEXT = "SPEECH_TO_TEXT"
    SPEAKER_DIARIZATION = "SPEAKER_DIARIZATION"
    INTELLIGENCE = "INTELLIGENCE"
    RAG_INDEXING = "RAG_INDEXING"
    EXPORT = "EXPORT"


@dataclass(frozen=True, slots=True)
class PipelineCheckpoint:
    """Định nghĩa pipeline checkpoint cho thành phần này."""
    meeting_id: str
    revision: int
    completed_stages: tuple[PipelineStage, ...] = ()

    def next_stage(self) -> PipelineStage | None:
        """Xác định giai đoạn tiếp theo dựa trên checkpoint hiện tại."""
        for stage in PipelineStage:
            if stage not in self.completed_stages:
                return stage
        return None


class MeetingPipeline:
    """Orchestration plan; concrete stage execution is injected by workers."""

    stages = tuple(PipelineStage)

    def plan(self, meeting_id: str, revision: int = 1) -> PipelineCheckpoint:
        """Tạo kết quả plan từ dữ liệu đầu vào của cuộc họp pipeline."""
        return PipelineCheckpoint(meeting_id=meeting_id, revision=revision)
