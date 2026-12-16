FROM ghcr.io/astral-sh/uv:0.12.7 AS uv

FROM python:3.12-slim AS app
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY data ./data
RUN uv sync --frozen --no-dev \
    && useradd --system --uid 10001 --home-dir /app atlas \
    && mkdir -p /app/exports /app/.cache \
    && chown -R atlas /app/exports /app/.cache /app/data

USER atlas
EXPOSE 8000
# Forwarded headers are only trusted from FORWARDED_ALLOW_IPS (uvicorn default: 127.0.0.1).
CMD ["uvicorn", "compute_atlas.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
