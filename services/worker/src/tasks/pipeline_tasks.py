"""Các tác vụ Celery của pipeline; đưa từng giai đoạn pipeline vào hàng đợi Celery."""

from celery import Task, chain, chord

from celery_app import celery_app
from pipelines.runner import PipelineRunner
from agents.extractor.llm_agent import LlmExtractor
from core.config import settings


class MeetingPipelineTask(Task):
    """Định nghĩa cuộc họp pipeline tác vụ cho thành phần này."""
    autoretry_for = (Exception,)
    retry_backoff = True
    max_retries = 2


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="tasks.process_meeting",
    queue="meeting-processing",
)
def process_meeting(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Kiểm tra và lưu đầu ra cuộc họp từ dữ liệu đầu vào có bằng chứng."""
    return PipelineRunner().run(meeting_id, revision)


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="tasks.run_full_pipeline",
    queue="meeting-processing",
)
def run_full_pipeline(self: MeetingPipelineTask, meeting_id: str, revision: int = 1, export_format: str | None = None) -> dict[str, object]:
    """Chạy toàn bộ các giai đoạn pipeline theo thứ tự cho một cuộc họp."""
    return PipelineRunner().run(meeting_id, revision, export_format=export_format)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.process_media", queue="media-processing")
def process_media(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Chạy giai đoạn tiếp nhận và chuẩn hóa media trong worker."""
    return PipelineRunner().run_media(meeting_id, revision)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.process_speech", queue="speech-processing")
def process_speech(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Chạy ASR và gán nhãn speaker sau khi media đã sẵn sàng."""
    runner = PipelineRunner()
    result = runner.run_speech(meeting_id, revision)
    if not settings.enable_llm_features:
        runner.meetings.update_status(meeting_id, "TRANSCRIPT_READY", revision)
    return result


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.rerun_diarization", queue="speech-processing")
def rerun_diarization(self: MeetingPipelineTask, meeting_id: str, revision: int, min_speakers: int | None = None, max_speakers: int | None = None) -> dict[str, object]:
    """Re-evaluate speaker identities using the existing ASR checkpoint."""
    return PipelineRunner().rerun_diarization(meeting_id, revision, min_speakers=min_speakers, max_speakers=max_speakers)


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="tasks.generate_summary",
    queue="llm-extraction",
)
def generate_summary(
    self: MeetingPipelineTask,
    meeting_id: str,
    revision: int = 1,
    transcript: list[tuple[str, str, float, float]] | None = None,
) -> dict[str, object]:
    """Tạo biên bản từ dữ liệu đầu vào."""
    if not settings.enable_llm_features:
        raise RuntimeError("LLM features are temporarily disabled")
    if not transcript:
        return {"meeting_id": meeting_id, "revision": revision, "status": "awaiting-transcript"}
    proposal = LlmExtractor().extract(transcript, schema_version="1.0.0")
    return {"meeting_id": meeting_id, "revision": revision, "status": "proposal_ready", "proposal": proposal}


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.extract_meeting", queue="llm-extraction")
def extract_meeting(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Tạo biên bản có nguồn dẫn từ transcript đã được gán speaker."""
    return PipelineRunner().run_intelligence(meeting_id, revision)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.index_rag", queue="rag-indexing")
def index_rag(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Lập chỉ mục transcript để phục vụ hỏi đáp có trích dẫn."""
    runner = PipelineRunner()
    result = runner.run_rag(meeting_id, revision)
    return {"meeting_id": meeting_id, "revision": revision, "status": "indexed", **result}


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="tasks.finalize_pipeline",
    queue="meeting-processing",
)
def finalize_pipeline(
    self: MeetingPipelineTask,
    _results: list[dict[str, object]],
    meeting_id: str,
    revision: int = 1,
) -> dict[str, object]:
    """Mark the post-transcript fan-out complete after every branch succeeds."""
    runner = PipelineRunner()
    if not settings.enable_llm_features:
        runner.meetings.update_status(meeting_id, "TRANSCRIPT_READY", revision)
        return {"meeting_id": meeting_id, "revision": revision, "status": "transcript_ready"}
    runner.meetings.update_status(meeting_id, "VERIFIED_READY", revision)
    return {"meeting_id": meeting_id, "revision": revision, "status": "ready"}


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.render_export", queue="exports")
def render_export(self: MeetingPipelineTask, meeting_id: str, format_name: str = "markdown", revision: int = 1) -> dict[str, object]:
    """Dựng và lưu bản xuất cuộc họp theo định dạng chỉ định."""
    if not settings.enable_llm_features:
        raise RuntimeError("LLM features are temporarily disabled")
    runner = PipelineRunner()
    intelligence = runner.state.get(meeting_id, revision, "INTELLIGENCE")
    if intelligence is None or intelligence.status != "COMPLETED":
        intelligence = runner.run_intelligence(meeting_id, revision)
    summary = intelligence.output["summary"] if hasattr(intelligence, "output") else intelligence["summary"]
    asset = runner.render_export(meeting_id, revision, format_name, summary=summary)
    return {"meeting_id": meeting_id, "revision": revision, "status": "exported", "asset": asset}


def enqueue_pipeline(meeting_id: str, revision: int = 1):
    """Run capture, audio processing and transcript sequentially, then fan out."""
    if not settings.enable_llm_features:
        return chain(process_media.si(meeting_id, revision), process_speech.si(meeting_id, revision)).apply_async()
    return chain(
        process_media.si(meeting_id, revision),
        process_speech.si(meeting_id, revision),
        chord(
            [
                extract_meeting.si(meeting_id, revision),
                index_rag.si(meeting_id, revision),
            ],
            finalize_pipeline.s(meeting_id, revision),
        ),
    ).apply_async()


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.dispatch_pipeline", queue="meeting-processing")
def dispatch_pipeline(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Đưa cuộc họp vào hàng đợi xử lý batch và trả trạng thái dispatch."""
    result = enqueue_pipeline(meeting_id, revision)
    return {"meeting_id": meeting_id, "revision": revision, "status": "queued", "chain_id": result.id}
