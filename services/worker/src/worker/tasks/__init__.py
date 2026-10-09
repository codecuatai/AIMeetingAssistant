"""Celery task entrypoints grouped by queue and workload."""

from .meeting_tasks import generate_summary, process_meeting

__all__ = ["generate_summary", "process_meeting"]
