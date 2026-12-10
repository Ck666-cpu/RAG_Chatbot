# Single-container showcase for a Hugging Face Docker Space (CPU basic: 2 vCPU, 16 GB RAM).
# Ollama (local LLM) + embedded Qdrant + FastAPI, which also serves the Angular app, on port 7860.
# Build context: the repository root (push_to_space.sh copies this file there).

# ---------- 1. Angular frontend ----------
FROM node:22-slim AS web
WORKDIR /web
COPY frontend-angular/package.json frontend-angular/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend-angular/ ./
RUN npx ng build --configuration production

# ---------- 2. runtime ----------
FROM python:3.12-slim

ARG LLM_MODEL=phi3:3.8b-instruct
ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ARG RERANKER_MODEL=BAAI/bge-reranker-base

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    OLLAMA_MODELS=/opt/ollama/models \
    OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_KEEP_ALIVE=-1 \
    OLLAMA_NUM_PARALLEL=1

# Ollama needs zstd to unpack its release archive
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates zstd \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL https://ollama.com/install.sh | sh

# Spaces run the container as uid 1000
RUN useradd -m -u 1000 user \
 && mkdir -p /opt/hf /opt/ollama/models /app \
 && chown -R user:user /opt/hf /opt/ollama /app

WORKDIR /app/backend

# CPU-only torch keeps the image ~2 GB smaller; docling (OCR fallback) is left out of the demo image
COPY --chown=user:user backend/requirements.txt ./requirements.txt
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && grep -v -i '^docling' requirements.txt > requirements.space.txt \
 && pip install -r requirements.space.txt

USER user

# bake the models into the image so the Space starts without downloading them
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('${EMBEDDING_MODEL}'); CrossEncoder('${RERANKER_MODEL}')"
RUN ollama serve > /tmp/ollama-build.log 2>&1 & \
    for i in $(seq 1 60); do curl -sf http://127.0.0.1:11434/api/tags > /dev/null && break; sleep 1; done; \
    ollama pull "${LLM_MODEL}"

COPY --chown=user:user backend/ ./
COPY --chown=user:user --from=web /web/dist/frontend-angular/browser /app/static
COPY --chown=user:user deploy/huggingface/start.sh /app/start.sh

# Runtime settings. Set MASTER_PASSWORD and ADMIN_PASSWORD as Space secrets:
# with APP_ENV=production the backend refuses to start without them.
ENV APP_ENV=production \
    LLM_MODEL=${LLM_MODEL} \
    EMBEDDING_MODEL=${EMBEDDING_MODEL} \
    RERANKER_MODEL=${RERANKER_MODEL} \
    HF_HUB_OFFLINE=1 \
    OLLAMA_BASE_URL=http://127.0.0.1:11434 \
    QDRANT_PATH=/tmp/crag/qdrant \
    SQLITE_PATH=/tmp/crag/app.db \
    STATIC_DIR=/app/static \
    DEMO_MODE=true \
    DEMO_USERNAME=demo \
    DEMO_PASSWORD=kl-demo-2026 \
    DEMO_SHOW_CREDENTIALS=true \
    LLM_NUM_CTX=3072

EXPOSE 7860
CMD ["bash", "/app/start.sh"]
