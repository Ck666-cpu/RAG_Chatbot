FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# PyTorch first. The CPU-only index is an *extra* source: pip takes its smaller
# "+cpu" build when it has torch >= 2.6 for this platform, and otherwise falls back
# to the regular package. (Using only the CPU index installed a torch too old for
# transformers 5.x, which then failed at startup with "Could not import module
# 'PreTrainedModel'".)
RUN pip install --no-cache-dir "torch>=2.6" --extra-index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt \
 && python -c "import torch, transformers; from transformers import PreTrainedModel; from llama_index.embeddings.huggingface import HuggingFaceEmbedding; print('ML stack OK: torch', torch.__version__, '| transformers', transformers.__version__)"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]