# Production image for the API. Build from the repository root:
#   docker build -f backend/Dockerfile -t careerflow-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes do not invalidate this layer.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/ backend/
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000
CMD ["sh", "backend/docker-entrypoint.sh"]
