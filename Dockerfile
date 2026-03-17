FROM python:3.11-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app

# Copy dependency
COPY pyproject.toml .
COPY uv.lock* .

# Install dependencies
RUN uv sync --frozen --no-dev

# Copy application code
COPY alembic.ini .
COPY alembic/ alembic/
COPY app/ app/

# Run migrations then start the server
CMD uv run alembic upgrade head && \
  uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
