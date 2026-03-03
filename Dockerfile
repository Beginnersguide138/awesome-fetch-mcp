FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100

WORKDIR /app

# Install uv for fast package management
RUN pip install uv

# Copy project configuration
COPY pyproject.toml .
COPY uv.lock .
COPY README.md .

# Create the source directory and install dependencies using uv
COPY src /app/src

RUN uv sync --frozen

# Start command
ENTRYPOINT ["uv", "run", "awesome-fetch"]
