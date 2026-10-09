import os

from celery import Celery

broker_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery("ai-meeting-assistant", broker=broker_url, backend=broker_url, include=["worker.tasks"])
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "worker.tasks.process_meeting": {"queue": "meeting-processing"},
        "worker.tasks.run_full_pipeline": {"queue": "meeting-processing"},
        "worker.tasks.dispatch_pipeline": {"queue": "meeting-processing"},
        "worker.tasks.process_media": {"queue": "media-processing"},
        "worker.tasks.process_speech": {"queue": "speech-processing"},
        "worker.tasks.generate_summary": {"queue": "llm-extraction"},
        "worker.tasks.extract_meeting": {"queue": "llm-extraction"},
        "worker.tasks.index_rag": {"queue": "rag-indexing"},
        "worker.tasks.render_export": {"queue": "exports"},
    },
)
