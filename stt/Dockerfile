# Service STT (transcription) : Parakeet Ultra int8 (sherpa-onnx, CPU) + reprise par Whisper des passages douteux
# + correction du jargon par le LLM local. API OpenAI /v1/audio/transcriptions (Open WebUI, n8n...).
# Conception et mesures : docs/PIPELINE-STT.md. Modeles telecharges au premier demarrage dans /cache.
FROM docker.io/python:3.12-slim-bookworm

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm -f /tmp/requirements.txt

# Utilisateur 1000 : meme proprietaire que les autres caches de donnees (install.sh)
RUN useradd -u 1000 -m -s /bin/bash stt && mkdir -p /cache && chown stt /cache
USER stt
WORKDIR /app
COPY --chown=stt server.py glossaire-exemple.txt /app/

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=5 --start-period=120s CMD curl -fsS http://localhost:8000/health || exit 1
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
