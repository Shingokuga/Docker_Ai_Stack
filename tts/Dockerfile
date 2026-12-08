# Service TTS (voix) : Pocket TTS de Kyutai, francais, CPU, poids NON gated et SANS clonage de voix.
# API OpenAI /v1/audio/speech (Open WebUI, n8n, outils). Conception : docs/PIPELINE-CONVERSATION-VOCALE.md.
# Poids telecharges au premier demarrage dans /cache (depot kyutai/pocket-tts-without-voice-cloning, aucun token).
FROM docker.io/python:3.12-slim-bookworm

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 HF_HOME=/cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# torch CPU d'abord (sinon pip tire les roues CUDA)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple torch \
    && pip install -r /tmp/requirements.txt && rm -f /tmp/requirements.txt

RUN useradd -u 1000 -m -s /bin/bash tts && mkdir -p /cache && chown tts /cache
USER tts
WORKDIR /app
COPY --chown=tts server.py normaliser.py worker.py /app/

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=5 --start-period=120s CMD curl -fsS http://localhost:8000/health || exit 1
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
