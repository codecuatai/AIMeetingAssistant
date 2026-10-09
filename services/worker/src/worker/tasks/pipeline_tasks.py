from celery import Task

from worker.celery_app import celery_app
from worker.pipelines.meeting_pipeline import MeetingPipeline


class MeetingPipelineTask(Task):
    autoretry_for = (Exception,)
    retry_backoff = True
    max_retries = 2


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="worker.tasks.process_meeting",
    queue="meeting-processing",
)
def process_meeting(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    """Create an idempotent execution plan for a meeting pipeline.

    Stage implementations are injected as infrastructure adapters in the next slice.
    The task already exposes a stable retry/queue boundary and checkpoint shape.
    """

    checkpoint = MeetingPipeline().plan(meeting_id, revision)
    return {
        "meeting_id": checkpoint.meeting_id,
        "revision": checkpoint.revision,
        "status": "planned",
        "next_stage": checkpoint.next_stage(),
        "stages": list(MeetingPipeline.stages),
    }


@celery_app.task(
    bind=True,
    base=MeetingPipelineTask,
    name="worker.tasks.generate_summary",
    queue="llm-extraction",
)
def generate_summary(self: MeetingPipelineTask, meeting_id: str, revision: int = 1) -> dict[str, object]:
    return {"meeting_id": meeting_id, "revision": revision, "status": "awaiting-extractor-adapter"}
