# =============================================================
# awesome-fetch-mcp  --  Multi-stage container build
# =============================================================
# Stage 1: builder  -- install dependencies with uv
# Stage 2: runtime  -- slim image with Playwright Chromium
# =============================================================

# ---- builder ------------------------------------------------
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Dependency cache layer (only re-runs when lock/toml change)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Install the project itself
COPY src/ src/
COPY README.md ./
RUN uv sync --frozen --no-dev

# ---- runtime ------------------------------------------------
FROM python:3.12-slim

# System libraries required by Playwright Chromium (Debian bookworm)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
    libcups2 libdrm2 libdbus-1-3 libxkbcommon0 \
    libatspi2.0-0 libxcomposite1 libxdamage1 libxfixes3 \
    libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 \
    libwayland-client0 \
    && rm -rf /var/lib/apt/lists/*

# Non-root user
RUN useradd --create-home --shell /bin/bash appuser

WORKDIR /app

# Copy virtualenv from builder
COPY --from=builder /app/.venv /app/.venv

# Install Playwright Chromium browser binary
RUN /app/.venv/bin/python -m playwright install chromium

# Copy application source & metadata
COPY src/ src/
COPY pyproject.toml ./

# Fix ownership
RUN chown -R appuser:appuser /app

USER appuser

# Default environment (matches config.py defaults)
ENV MCP_TRANSPORT=streamable-http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8000 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["awesome-fetch"]
