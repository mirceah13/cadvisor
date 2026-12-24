# ============================================================
# API Service — Production Dockerfile
# Differences from dev:
#   - Uses requirements.prod.txt (no torch/transformers/opencv)
#   - Railway injects $PORT; uvicorn binds to it
#   - No --reload flag
#   - DWG: parsed by APS; LibreDWG's dwg2dxf adds the drawing view and sizes
# ============================================================
# DWG converter: LibreDWG's dwg2dxf, built from the official release and checked
# against its published SHA-256. Only the one program is copied into the image.
FROM python:3.11-slim AS libredwg
ARG LIBREDWG_VERSION=0.15
ARG LIBREDWG_SHA256=fa24ad4798fcb68ac3432bc6658f037a58d094bde764fa2ca32d86a25266b48d
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates curl pkg-config xz-utils \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL -o /tmp/libredwg.tar.xz \
      "https://github.com/LibreDWG/libredwg/releases/download/${LIBREDWG_VERSION}/libredwg-${LIBREDWG_VERSION}.tar.xz" \
    && echo "${LIBREDWG_SHA256}  /tmp/libredwg.tar.xz" | sha256sum -c - \
    && mkdir /tmp/libredwg && tar -xJf /tmp/libredwg.tar.xz -C /tmp/libredwg --strip-components=1 \
    && cd /tmp/libredwg \
    && ./configure --prefix=/opt/libredwg --disable-shared --disable-bindings --disable-write \
    && make -j"$(nproc)" \
    && make install \
    && strip /opt/libredwg/bin/dwg2dxf

FROM python:3.11-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq-dev \
    tesseract-ocr \
    tesseract-ocr-ron \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies (slim production set)
COPY services/api/requirements.prod.txt .
RUN pip install --no-cache-dir -r requirements.prod.txt

# DWG converter built above
COPY --from=libredwg /opt/libredwg/bin/dwg2dxf /usr/local/bin/dwg2dxf

# Application code, owned by an unprivileged user: nothing in the image runs as root
RUN useradd --system --uid 10001 --home-dir /app cadvisor
COPY --chown=cadvisor:cadvisor services/api/ .
RUN mkdir -p uploads temp logs && chown -R cadvisor:cadvisor /app
USER cadvisor

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# The API: migrate, then serve. A host that sets $PORT overrides 8000.
# --proxy-headers makes the audit trail record the visitor's address, not the proxy's;
# FORWARDED_ALLOW_IPS says which proxies to believe (the default trusts only localhost).
# The worker uses this same image with another command: see docs/PRODUCTION.md.
CMD sh -c "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${API_WORKERS:-2} --proxy-headers"
