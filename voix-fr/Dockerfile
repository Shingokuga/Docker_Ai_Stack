# Voix francaise locale (service voix-fr) : NeuTTS Nano French (GGUF Q8) sur CPU, API /v1/audio/speech.
# Versions figees dans versions.env : NEUTTS_VERSION (paquet PyPI), NEUTTS_REPO_REF (commit du depot, pour les
# voix de reference fournies). Le modele lui-meme est telecharge au premier demarrage (HF_TOKEN, depot soumis
# a acceptation) dans le volume /cache.
# Architecture : x86_64 uniquement (neutts 1.4.1 ne publie que des roues manylinux x86_64, sans source).

FROM docker.io/python:3.12-slim-bookworm

ARG NEUTTS_VERSION
ARG NEUTTS_REPO_REF

RUN apt-get update && apt-get install -y --no-install-recommends \
    espeak-ng libsndfile1 curl ca-certificates build-essential cmake git \
    && rm -rf /var/lib/apt/lists/*

# torch CPU d'abord (sinon pip tire les roues CUDA), puis NeuTTS avec llama-cpp-python (compile pour le CPU).
RUN test -n "${NEUTTS_VERSION}" \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
       --extra-index-url https://pypi.org/simple torch torchaudio \
    && pip install --no-cache-dir "neutts[llama]==${NEUTTS_VERSION}" "fastapi==0.115.12" "uvicorn==0.34.2"

# Voix de reference fournies par Neuphonic (extrait + texte exact), au commit fige.
RUN test -n "${NEUTTS_REPO_REF}" && mkdir -p /app/voix \
    && for v in juliette; do \
         curl -fsSL -o /app/voix/$v.wav "https://raw.githubusercontent.com/neuphonic/neutts/${NEUTTS_REPO_REF}/samples/$v.wav" \
         && curl -fsSL -o /app/voix/$v.txt "https://raw.githubusercontent.com/neuphonic/neutts/${NEUTTS_REPO_REF}/samples/$v.txt"; \
       done

COPY serveur.py /app/
ENV HF_HOME=/cache/huggingface
WORKDIR /app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=5 CMD curl -fsS http://localhost:8000/health || exit 1
CMD ["uvicorn", "serveur:app", "--host", "0.0.0.0", "--port", "8000"]
