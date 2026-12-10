FROM node:22-alpine AS frontend-builder

WORKDIR /frontend
COPY dashboard/package*.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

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
COPY --from=frontend-builder /frontend/dist /app/dashboard/dist

ENV DASHBOARD_DIR=/app/dashboard

EXPOSE 8000

# Run optional advisory-locked startup migrations (when RUN_MIGRATIONS_ON_STARTUP=true)
# before replacing the process with uvicorn via os.execvp.
CMD ["python", "-m", "app.entrypoint"]
