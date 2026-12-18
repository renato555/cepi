FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY server.py konzum_client.py ./
RUN .venv/bin/python -m compileall -q server.py konzum_client.py

FROM python:3.13-slim-bookworm
WORKDIR /app
COPY --from=build /app /app
# The base image has no compiled standard library; without this every start is seconds slower.
RUN python -m compileall -q /usr/local/lib/python3.13 || true
ENV HOST=0.0.0.0 PORT=8080
EXPOSE 8080
USER nobody
CMD [".venv/bin/python", "server.py", "--http"]
