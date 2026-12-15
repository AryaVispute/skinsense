# SkinSense API image. Build from the REPO ROOT (the API imports a few ml/ modules):
#   docker build -f backend/Dockerfile -t skinsense-api .
#   docker run -p 8000:8000 -e FRONTEND_URL=https://your-frontend.vercel.app skinsense-api
# The runtime artifacts come from backend/artifacts/ (committed, ~1.2 MB, refreshed by
# python ml/build_all.py). The root .dockerignore keeps everything else out of the context.
# --- build stage: install the pinned runtime deps into a venv, then drop what the API never
# loads (package test suites, C headers, Cython sources) to keep the image small.
FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY backend/requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-compile -r /tmp/requirements.txt \
 && /opt/venv/bin/pip uninstall -y pip \
 && cd /opt/venv/lib/python3.12/site-packages \
 && find . -type d \( -name tests -o -name test \) -prune -exec rm -rf {} + \
 && find . \( -name '*.pxd' -o -name '*.pyx' -o -name '*.pyi' \) -delete \
 && rm -rf pyarrow/include pyarrow/src numpy/_core/include scipy/_lib/_uarray/*.h

# --- runtime stage
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    SKINSENSE_DATA_DIR=/app/artifacts \
    PORT=8000

WORKDIR /app
COPY --from=deps /opt/venv /opt/venv

# The ml modules the API imports (ingredient parser, similarity engine, highlight flags).
COPY ml/__init__.py ml/clean.py ml/similarity.py ml/clustering.py ./ml/
COPY backend/app ./app
COPY backend/artifacts ./artifacts

RUN useradd --create-home --uid 10001 appuser
USER appuser

# Render (and most hosts) set $PORT; 8000 locally.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=4)" || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
