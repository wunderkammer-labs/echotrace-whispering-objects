# EchoTrace Hub — Dockerfile (multi-stage)

# ---------------------------------------------------------------------------
# Stage 1: builder — install Python packages into /install prefix
# ---------------------------------------------------------------------------
FROM python:3.10-slim AS builder

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc \
        libgpiod-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

# ---------------------------------------------------------------------------
# Stage 2: runtime — slim image with only what's needed to run the hub
# ---------------------------------------------------------------------------
FROM python:3.10-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN groupadd --gid 1000 echotrace && \
    useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash echotrace

COPY --from=builder /install /usr/local

WORKDIR /app

COPY hub/ ./hub/

RUN chown -R echotrace:echotrace /app && \
    mkdir -p /app/hub/logs && \
    chown -R echotrace:echotrace /app/hub/logs

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

USER echotrace

ENTRYPOINT ["python", "-m", "hub.run_hub"]
