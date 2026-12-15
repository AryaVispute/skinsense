# SkinSense API image. Build from the REPO ROOT (the context needs ml/ and data/):
#   docker build -f backend/Dockerfile -t skinsense-api .
#   docker run -p 8000:8000 -e SKINSENSE_FRONTEND_URL=https://your-frontend.app skinsense-api
# Only the runtime artifacts listed in data/processed/manifest.json are copied (~1.2 MB);
# the root .dockerignore keeps the ~300 MB of build-only data out of the context.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SKINSENSE_DATA_DIR=/app/data \
    PORT=8000

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# The ml modules the API imports (parser, similarity engine, highlight flags).
COPY ml/__init__.py ml/clean.py ml/similarity.py ml/clustering.py ./ml/
COPY backend/app ./app

# Runtime artifacts (keep in sync with RUNTIME_ARTIFACTS in ml/build_all.py).
COPY data/processed/manifest.json data/processed/products_api.parquet \
     data/processed/clusters.json data/processed/insights.json ./data/
COPY data/processed/similarity/tfidf_matrix.npz data/processed/similarity/product_index.parquet \
     data/processed/similarity/config.json data/processed/similarity/vectorizer.joblib ./data/similarity/

RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
