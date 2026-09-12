# Multi-stage Dockerfile for Okeanos Inference API
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY requirements.txt pyproject.toml README.md ./
COPY src/ ./src/
# /validation serves reports/argo_validation.csv and its .json sidecar off disk -
# it never computes them - and resolves them relative to the package root, so
# without this the endpoint 404s in the image while working locally.
COPY reports/ ./reports/

# Install dependencies and okeanos package
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    pip install -e .

# Expose port for FastAPI
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    # /ready, not /health: /health is liveness and answers 200 even when no
    # model is loaded. /ready is what says the service can actually serve.
    CMD curl -f http://localhost:8000/ready || exit 1

# Launch FastAPI app with uvicorn
CMD ["uvicorn", "okeanos.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
