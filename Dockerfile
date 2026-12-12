# syntax=docker/dockerfile:1
# Image de production TrackDeck : build du frontend Vue puis API FastAPI (qui sert frontend/dist)

FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    XDG_CACHE_HOME=/tmp/cache \
    ENVIRONMENT=production
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /app trackdeck

WORKDIR /app/backend
COPY backend/requirements ./requirements
RUN pip install -r requirements/prod.txt

COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN mkdir -p uploads logs && chown -R trackdeck:trackdeck uploads logs

USER trackdeck
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

# Applique les migrations puis démarre (1 worker : rate-limiter et veille YouTube en mémoire)
CMD ["sh", "-c", "python -m src.cli migrer && exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-server-header --timeout-graceful-shutdown 20"]
