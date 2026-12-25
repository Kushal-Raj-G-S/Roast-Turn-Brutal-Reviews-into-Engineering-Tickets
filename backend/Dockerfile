# Multi-stage build for the Roast backend.
#
# Why multi-stage matters here specifically: torch + onnxruntime +
# sentence-transformers pull in build toolchains and multi-GB wheels. A
# single-stage image lands around 5-6GB, which means slow GKE pulls, slow
# HPA scale-up (the thing we added the autoscaler for), and real registry
# cost. Compiling into a venv in the builder and copying only that venv
# into a clean runtime cuts the shipped image substantially.
#
# The ONNX-quantized embedding stage (SentenceTransformerProvider) is the
# CPU-bound part of the pipeline, so this image is what
# k8s/embedding-deployment.yaml scales horizontally under load.

# ---------- builder ----------
FROM python:3.13-slim AS builder

# uv, not pip: on a slow connection pip's resolver fails after many minutes with
# a misleading "conflicting dependencies" error.
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_NO_CACHE=1 \
    UV_HTTP_TIMEOUT=120 \
    VIRTUAL_ENV=/opt/venv

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        g++ \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# CPU-ONLY torch, installed first and deliberately from PyTorch's CPU
# wheel index.
#
# This is not a micro-optimization. On Linux, plain `pip install torch`
# resolves to the CUDA build and drags in the whole NVIDIA GPU runtime as
# transitive deps — nvidia-cublas alone is 423 MB, plus cuda-cupti,
# cuda-nvrtc, cudnn, nccl and friends: several GB of GPU libraries in an
# image that never sees a GPU. Roast's inference is CPU-only by design
# (faiss-cpu, ONNX int8 quantization on CPU — see requirements.txt).
#
# The bloat isn't just disk: a multi-GB image makes GKE node pulls slow,
# which directly undermines the HorizontalPodAutoscaler in
# k8s/embedding-deployment.yaml — pods that take minutes to pull can't
# absorb a burst. Verified by watching the build actually download them.
#
# Installed as its own layer before requirements.txt so the (large, rarely
# changing) torch layer stays cached across application code changes, and
# so the requirements install below sees torch already satisfied and does
# not pull the CUDA variant.
# LITE=1 builds WITHOUT torch / sentence-transformers / optimum. That drops
# ~400MB of resident RAM (verified: 487MB -> 219MB app import), which is what
# lets the whole app run on a 512MB dyno. Embeddings then run via the NVIDIA
# hosted API (set EMBEDDING_PROVIDER=nvidia), falling back to the small model
# below, which needs only onnxruntime.
# LITE=0 (default) keeps the local-model stack for a bigger box.
ARG LITE=0
COPY requirements.txt constraints.txt ./
RUN pip install uv \
    && if [ "$LITE" = "1" ]; then \
        grep -viE '^(torch|sentence-transformers|optimum)([><=~!\[]|$)' requirements.txt > requirements-runtime.txt \
        && uv pip install -r requirements-runtime.txt -c constraints.txt ; \
    else \
        uv pip install "torch>=2.9.0" --index-url https://download.pytorch.org/whl/cpu \
        && uv pip install -r requirements.txt -c constraints.txt ; \
    fi

# The local embedding model (17 MB), used when the hosted one is unavailable.
# Pinned and checksummed: https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2
RUN mkdir /opt/minilm && cd /opt/minilm \
    && url=https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc \
    && python -c "import sys, urllib.request as u; [u.urlretrieve(a, b) for a, b in zip(sys.argv[1::2], sys.argv[2::2])]" \
        "$url/onnx/model_quint8_avx2.onnx" model.onnx "$url/tokenizer.json" tokenizer.json \
    && echo "7b411e18f5974428b388be5667cf76d57c2a52968e1d6b0153a30a8ccfb34204  model.onnx" | sha256sum -c -

# ---------- runtime ----------
FROM python:3.13-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    # Keep HF/sentence-transformers model cache on a writable, predictable
    # path so it can be backed by a volume instead of re-downloading the
    # model on every pod start.
    HF_HOME=/home/roast/.cache/huggingface \
    LOCAL_EMBEDDING_DIR=/opt/minilm \
    MALLOC_ARENA_MAX=2 \
    TRANSFORMERS_CACHE=/home/roast/.cache/huggingface

# libgomp1 is required at runtime by torch/onnxruntime; curl is for the
# container healthcheck. No compilers in the runtime image.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
        curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash --uid 10001 roast

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/minilm /opt/minilm

WORKDIR /app
COPY --chown=roast:roast . .

RUN mkdir -p /home/roast/.cache/huggingface /app/uploads \
    && chown -R roast:roast /home/roast /app

USER roast

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fsS "http://localhost:${PORT:-8000}/health" || exit 1

# Single uvicorn worker per container: replica count is Kubernetes' job
# (see the HPA), and multiple workers each loading the embedding model
# would multiply memory per pod for no throughput gain on a CPU-bound
# workload.
#
# Bind $PORT, not a fixed 8000: Heroku (and most PaaS) assign the port
# dynamically at runtime and kill the dyno at boot if the process doesn't
# listen on it (Heroku R10). Locally $PORT is unset, so we fall back to
# 8000. Shell form is required so ${PORT} actually expands — exec form
# would pass the literal string "$PORT" to uvicorn.
# `exec` replaces that shell, so uvicorn itself gets SIGTERM and can shut down
# cleanly instead of being killed when the grace period runs out.
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
