from celery import Task, chain, chord

from celery_app import celery_app
from pipelines.runner import PipelineRunner
from agents.extractor.llm_agent import LlmExtractor


class MeetingPipelineTask(Task):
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
    return PipelineRunner().run(meeting_id, revision)


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="tasks.run_full_pipeline",
    queue="meeting-processing",
)
def run_full_pipeline(self: MeetingPipelineTask, meeting_id: str, revision: int = 1, export_format: str | None = None) -> dict[str, object]:
    return PipelineRunner().run(meeting_id, revision, export_format=export_format)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.process_media", queue="media-processing")
def process_media(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    return PipelineRunner().run_media(meeting_id, revision)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.process_speech", queue="speech-processing")
def process_speech(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    return PipelineRunner().run_speech(meeting_id, revision)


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
    if not transcript:
        return {"meeting_id": meeting_id, "revision": revision, "status": "awaiting-transcript"}
    proposal = LlmExtractor().extract(transcript, schema_version="1.0.0")
    return {"meeting_id": meeting_id, "revision": revision, "status": "proposal_ready", "proposal": proposal}


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.extract_meeting", queue="llm-extraction")
def extract_meeting(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    return PipelineRunner().run_intelligence(meeting_id, revision)


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.index_rag", queue="rag-indexing")
def index_rag(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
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
    runner.meetings.update_status(meeting_id, "VERIFIED_READY", revision)
    return {"meeting_id": meeting_id, "revision": revision, "status": "ready"}


@celery_app.task(bind=True, base=MeetingPipelineTask, name="tasks.render_export", queue="exports")
def render_export(self: MeetingPipelineTask, meeting_id: str, format_name: str = "markdown", revision: int = 1) -> dict[str, object]:
    runner = PipelineRunner()
    intelligence = runner.state.get(meeting_id, revision, "INTELLIGENCE")
    if intelligence is None or intelligence.status != "COMPLETED":
        intelligence = runner.run_intelligence(meeting_id, revision)
    summary = intelligence.output["summary"] if hasattr(intelligence, "output") else intelligence["summary"]
    asset = runner.render_export(meeting_id, revision, format_name, summary=summary)
    return {"meeting_id": meeting_id, "revision": revision, "status": "exported", "asset": asset}


def enqueue_pipeline(meeting_id: str, revision: int = 1):
    """Run capture, audio processing and transcript sequentially, then fan out."""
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
    result = enqueue_pipeline(meeting_id, revision)
    return {"meeting_id": meeting_id, "revision": revision, "status": "queued", "chain_id": result.id}
