# Đóng gói API FastAPI với dependency Python và tài khoản chạy không có quyền root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY packages/ai-runtime /app/packages/ai-runtime
RUN pip install /app/packages/ai-runtime

COPY services/api/pyproject.toml /app/services/api/pyproject.toml
COPY services/api/src /app/services/api/src

RUN pip install --upgrade pip \
    && pip install /app/services/api \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "main:app", "--app-dir", "/app/services/api/src", "--host", "0.0.0.0", "--port", "8000"]
