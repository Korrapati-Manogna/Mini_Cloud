FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/api

ARG PIP_EXTRA_ARGS=""

# Install Python dependencies first to leverage Docker layer caching.
# Generous timeout/retries prevent transient PyPI read timeouts on slower links.
COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 ${PIP_EXTRA_ARGS} -r requirements.txt

COPY api/ /app/api/
COPY dashboard/ /app/dashboard/

ENV DASHBOARD_DIR=/app/dashboard

EXPOSE 8000

# Run Alembic schema migrations automatically before starting FastAPI so a single
# `docker compose up` command produces a working database and API.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
