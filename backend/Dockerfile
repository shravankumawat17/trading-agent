FROM python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/src ./src
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./
RUN uv sync --frozen --no-dev

FROM python:3.11-slim AS runner

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/backend/.venv/bin:$PATH"

RUN useradd --create-home --shell /bin/sh appuser
WORKDIR /app/backend

COPY --from=builder --chown=appuser:appuser /app/backend /app/backend
RUN mkdir -p /app/.local/upstox && chown -R appuser:appuser /app/.local

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "research_app.api:app", "--host", "0.0.0.0", "--port", "8000"]
