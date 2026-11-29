# Service de diarisation : pyannote/speaker-diarization-3.1 sur CPU (aucun GPU requis).
# Base multi-architecture épinglée par empreinte (python:3.11-slim, amd64 + arm64).
FROM python@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/cache/hf \
    HF_HUB_DISABLE_TELEMETRY=1

# PyTorch CPU selon l'architecture : l'index CPU n'a pas la même version sur amd64 et arm64.
# torchaudio vient de PyPI à la même version (pas de roue CPU aarch64 sur l'index).
RUN set -eux; \
    case "$(uname -m)" in \
        aarch64) tv=2.10.0 ;; \
        x86_64)  tv=2.6.0 ;; \
        *) echo "architecture non prise en charge : $(uname -m)" >&2; exit 1 ;; \
    esac; \
    pip install --extra-index-url https://download.pytorch.org/whl/cpu "torch==${tv}+cpu"; \
    pip install "torchaudio==${tv}"

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm -f /tmp/requirements.txt

WORKDIR /app
COPY server.py compat.py /app/

EXPOSE 8010
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8010"]
