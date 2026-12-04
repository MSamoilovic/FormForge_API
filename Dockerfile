# Multi-stage build to keep the image small
FROM python:3.12-slim as base

# Keep Python from writing .pyc files
ENV PYTHONDONTWRITEBYTECODE=1
# Force stdout and stderr to be unbuffered
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy the uv configuration
COPY pyproject.toml uv.lock* ./

# Install dependencies (uv sync installs everything from uv.lock)
RUN uv sync --frozen --no-dev --no-install-project

# Copy the application
COPY . .

# Install the project
RUN uv sync --frozen --no-dev

# Create a non-root user for security
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose the port
EXPOSE 8000

# The entrypoint script runs migrations before starting the app
ENTRYPOINT ["/app/entrypoint.sh"]

# Default command to start the app
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
