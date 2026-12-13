FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt constraints.txt ./
# PyTorch first, CPU-only (the default build bundles CUDA and adds several GB).
# torch and torchvision must come from the SAME build: docling pulls in torchvision,
# and a regular torchvision next to a "+cpu" torch fails with
# "operator torchvision::nms does not exist", which transformers then reports as
# "Could not import module 'PreTrainedModel'". So install both here from the CPU
# index, and keep that index available when the rest of the requirements resolve.
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
# constraints.txt pins every package to the versions of a known-good build.
RUN pip install --no-cache-dir torch torchvision -c constraints.txt --extra-index-url ${TORCH_INDEX} \
 && pip install --no-cache-dir -r requirements.txt -c constraints.txt --extra-index-url ${TORCH_INDEX} \
 && python -c "import torch, torchvision, transformers; from transformers import PreTrainedModel; from llama_index.embeddings.huggingface import HuggingFaceEmbedding; print('ML stack OK: torch', torch.__version__, '| torchvision', torchvision.__version__, '| transformers', transformers.__version__)"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]