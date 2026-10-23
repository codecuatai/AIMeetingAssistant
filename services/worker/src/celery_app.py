"""Thành phần dự án; khai báo ứng dụng Celery và định tuyến hàng đợi."""

import os

from celery import Celery

broker_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery("ai-meeting-assistant", broker=broker_url, backend=broker_url, include=["tasks"])
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "tasks.process_meeting": {"queue": "meeting-processing"},
        "tasks.run_full_pipeline": {"queue": "meeting-processing"},
        "tasks.dispatch_pipeline": {"queue": "meeting-processing"},
        "tasks.finalize_pipeline": {"queue": "meeting-processing"},
        "tasks.process_media": {"queue": "media-processing"},
        "tasks.process_speech": {"queue": "speech-processing"},
        "tasks.rerun_diarization": {"queue": "speech-processing"},
        "tasks.generate_summary": {"queue": "llm-extraction"},
        "tasks.extract_meeting": {"queue": "llm-extraction"},
        "tasks.index_rag": {"queue": "rag-indexing"},
        "tasks.render_export": {"queue": "exports"},
    },
)
