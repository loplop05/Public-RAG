FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHON_DOTENV_DISABLED=1 \
    RAG_ENV=production \
    RAG_API_AUTH=true \
    RAG_API_HOST=0.0.0.0 \
    RAG_API_PORT=8000 \
    RAG_DOCS_DIR=/var/lib/public-rag/data/raw \
    RAG_PROCESSED_DIR=/var/lib/public-rag/data/processed \
    RAG_STORAGE_DIR=/var/lib/public-rag/storage \
    HF_HOME=/var/cache/huggingface

WORKDIR /app
COPY requirements-lock.txt /app/requirements-lock.txt
RUN python -m pip install --no-cache-dir -r requirements-lock.txt \
    && python -m pip check \
    && groupadd --gid 10001 rag \
    && useradd --uid 10001 --gid 10001 --create-home rag \
    && mkdir -p /var/lib/public-rag/data/raw /var/lib/public-rag/data/processed /var/lib/public-rag/data/failed /var/lib/public-rag/storage /var/cache/huggingface \
    && chown -R rag:rag /var/lib/public-rag /var/cache/huggingface

COPY api/ /app/api/
COPY rag/ /app/rag/
COPY web/ /app/web/
COPY web_server.py ingest.py evaluation.py /app/
COPY scripts/__init__.py scripts/migrate_index.py scripts/compare_indexes.py /app/scripts/

USER 10001:10001
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s --retries=3 CMD ["python", "-m", "api.healthcheck"]
CMD ["python", "-m", "api.server"]
