# vLLM serves LightOnOCR; /opt/paddle holds PP-OCRv6 on the GPU; /app/.venv holds the pipeline.
FROM vllm/vllm-openai:v0.34.0

ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1

# The base image's uv settings pin a CUDA 13 NCCL, which the cu126 paddle wheel must not get.
RUN unset UV_OVERRIDE UV_INDEX_STRATEGY \
    && uv venv --seed /opt/paddle \
    && uv pip install --python /opt/paddle/bin/python paddlepaddle-gpu==3.2.2 \
       --index-url https://www.paddlepaddle.org.cn/packages/stable/cu126/ \
    && uv pip install --python /opt/paddle/bin/python paddleocr==3.7.0 \
       pymupdf==1.27.2.3 httpx==0.29.0 pillow==13.0.0 numpy==2.3.5

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY utils utils
COPY src src
RUN uv sync --frozen --no-dev

# Weights and compile caches go to the /models volume, so they download and build once.
ENV PATH=/app/.venv/bin:$PATH \
    HF_HOME=/models/huggingface \
    PADDLE_PDX_CACHE_HOME=/models/paddlex \
    VLLM_CACHE_ROOT=/models/vllm \
    HOME=/models/home \
    VLLM_NO_USAGE_STATS=1 \
    DO_NOT_TRACK=1
ENTRYPOINT ["bash", "/app/src/invoice_pipeline/docker_predict.sh"]
