# Multi-stage production Dockerfile for DocuGuard AI (Hardened non-root runtime)
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    OMP_THREAD_LIMIT=1 \
    OPENBLAS_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    PDF_RENDER_DPI=180 \
    MAX_IMAGE_DIM=1600 \
    PORT=8000

WORKDIR /app

# Install system dependencies required for OpenCV, PyMuPDF, and Tesseract OCR
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    tesseract-ocr \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged application user
RUN groupadd -r appgroup && useradd -r -g appgroup -d /app -s /sbin/nologin appuser

# Install Python dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy project source directories (never copies .env secrets; .dockerignore enforces this)
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY dataset/ /app/dataset/
COPY docs/ /app/docs/
COPY pyproject.toml /app/pyproject.toml

# Create writable data cache directories owned by non-root user
RUN mkdir -p /app/data/uploads /app/data/preprocessed /app/data/heatmaps /app/data/annotated \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD sh -c 'curl -fsS "http://127.0.0.1:${PORT:-8000}/health" || exit 1'

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
