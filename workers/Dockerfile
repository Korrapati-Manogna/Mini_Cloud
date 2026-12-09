FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/workers:/app/api

WORKDIR /app/workers

ARG PIP_EXTRA_ARGS=""

COPY workers/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 ${PIP_EXTRA_ARGS} -r requirements.txt

# Share ORM models, config, and Redis cache helpers with the API without duplicating code.
COPY api/app /app/api/app
COPY workers/ /app/workers/

CMD ["celery", "-A", "worker.celery_app:celery_app", "worker", "--loglevel=info", "-Q", "minicloud_jobs"]
