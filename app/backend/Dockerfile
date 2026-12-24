FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
COPY --from=build /app/.venv ./.venv
COPY alembic.ini ./
COPY migrations ./migrations
EXPOSE 8000
USER nobody
# One process: the request limits (`limits.py`) are counted in its memory. No access log: it would keep every
# visitor's address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn cepi_api.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
