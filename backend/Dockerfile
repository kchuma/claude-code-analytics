# Backend image: FastAPI API + batch/stream ingestion + ML. Built from repo root
# (context: .) so it can copy backend/ while the dataset is bind-mounted at runtime.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

# Dependencies first (cached unless the lockfile changes).
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev

COPY backend/app ./app
COPY backend/entrypoint.sh ./entrypoint.sh
COPY data/sample ./data/sample
RUN chmod +x ./entrypoint.sh

EXPOSE 8000
# Default command serves the API; the compose `backend` service overrides this
# with entrypoint.sh (ingest + detect + serve). The replayer service overrides
# it with the replayer module.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
