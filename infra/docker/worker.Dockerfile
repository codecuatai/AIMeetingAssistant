# Đóng gói Celery worker cùng FFmpeg để xử lý media và pipeline AI.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/services/worker/src

WORKDIR /app

COPY services/worker/pyproject.toml /app/services/worker/pyproject.toml
COPY services/worker/src /app/services/worker/src

RUN pip install --upgrade pip \
    && pip install /app/services/worker \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

CMD ["celery", "-A", "celery_app:celery_app", "worker", "--loglevel=INFO", "--queues=meeting-processing,media-processing,speech-processing,llm-extraction,rag-indexing,exports"]
