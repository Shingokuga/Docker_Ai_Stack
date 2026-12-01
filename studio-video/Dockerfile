# Studio video (service studio-video) : HyperFrames + navigateur de rendu + ffmpeg + earshot + Openverse,
# pilotes par l'agent Video Director via l'outil Open WebUI « studio_video » (liste fermee de commandes).
# Base : dist/docker/Dockerfile.render de hyperframes@0.9.38 (meme Node, meme ffmpeg fige, meme navigateur).

FROM docker.io/node:22.23.4-bookworm-slim

ARG HYPERFRAMES_VERSION
ARG EARSHOT_REF
# Architecture : celle de BuildKit si fournie, sinon celle du conteneur (dpkg). Pas de valeur par defaut figee :
# « amd64 » par defaut faisait telecharger le ffmpeg x86 sur une machine ARM.
ARG TARGETARCH
ARG PLAYWRIGHT_VERSION=1.61.1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl unzip xz-utils chromium git \
    python3 python3-venv python3-pip libsndfile1 \
    libgbm1 libnss3 libatk-bridge2.0-0 libdrm2 libxcomposite1 \
    libxdamage1 libxrandr2 libcups2 libasound2 libpangocairo-1.0-0 \
    libxshmfence1 libgtk-3-0 \
    fonts-liberation fonts-noto-color-emoji fonts-noto-cjk fonts-noto-core \
    fonts-noto-extra fonts-noto-ui-core fonts-freefont-ttf fonts-dejavu-core \
    fontconfig \
    && rm -rf /var/lib/apt/lists/* && apt-get clean && fc-cache -fv

# ffmpeg statique fige (BtbN n8.0.1), comme l'image de rendu officielle de HyperFrames.
ARG FFMPEG_RELEASE=https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-02-28-12-59
ARG FFMPEG_BUILD=ffmpeg-n8.0.1-66-g27b8d1a017
ARG FFMPEG_SHA256_AMD64=26d2ecd0cefba99f9d1ea92252a3a4f743a58df4c1c3cf9f8bbaaa40b1fca5b0
ARG FFMPEG_SHA256_ARM64=d72cc324cb65dd92a9ffe699cc95ccbacfef4def8d3ad9fe2b5164a6a71b9595
RUN ARCH="${TARGETARCH:-$(dpkg --print-architecture)}" && case "$ARCH" in \
      amd64) FF_ARCH=linux64; FF_SHA256="$FFMPEG_SHA256_AMD64" ;; \
      arm64) FF_ARCH=linuxarm64; FF_SHA256="$FFMPEG_SHA256_ARM64" ;; \
      *) echo "architecture non geree '$ARCH'" >&2; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/ffmpeg.tar.xz "$FFMPEG_RELEASE/$FFMPEG_BUILD-$FF_ARCH-gpl-8.0.tar.xz" \
    && echo "$FF_SHA256  /tmp/ffmpeg.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/ffmpeg.tar.xz -C /usr/local/bin --strip-components=2 --wildcards '*/bin/ffmpeg' '*/bin/ffprobe' \
    && rm /tmp/ffmpeg.tar.xz \
    && ffmpeg -version | grep -F "ffmpeg version ${FFMPEG_BUILD#ffmpeg-}"

ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    CONTAINER=true \
    HYPERFRAMES_NO_TELEMETRY=1 \
    DO_NOT_TRACK=1 \
    HYPERFRAMES_SKIP_SKILLS=1

# chrome-headless-shell (capture BeginFrame deterministe), source figee selon l'architecture.
RUN ARCH="${TARGETARCH:-$(dpkg --print-architecture)}" && if [ "$ARCH" = "amd64" ]; then \
      npx --yes @puppeteer/browsers install chrome-headless-shell@stable --path /root/.cache/puppeteer; \
    else \
      npx --yes playwright-core@${PLAYWRIGHT_VERSION} install chromium-headless-shell; \
    fi \
    && SHELL_PATH=$(find /root/.cache/puppeteer /root/.cache/ms-playwright \
         \( -name "chrome-headless-shell" -o -name "headless_shell" \) -type f 2>/dev/null | head -1) \
    && test -n "$SHELL_PATH" && echo "$SHELL_PATH" > /opt/headless-shell-path

RUN test -n "${HYPERFRAMES_VERSION}" && npm install -g "hyperframes@${HYPERFRAMES_VERSION}" && hyperframes --version

# earshot (mesure et choix des sons, MIT) en CPU : torch CPU d'abord pour ne pas tirer CUDA.
RUN test -n "${EARSHOT_REF}" \
    && python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
       --extra-index-url https://pypi.org/simple "torch==2.15.0+cpu" \
    && /opt/venv/bin/pip install --no-cache-dir "earshot @ git+https://github.com/Leonxlnx/earshot@${EARSHOT_REF}" \
       "fastapi==0.115.12" "uvicorn==0.34.2" \
    && ln -s /opt/venv/bin/earshot /usr/local/bin/earshot

COPY serveur.py openverse_audio.py /app/

# Modeles earshot (CLAP, AST) et caches HyperFrames : dans le volume, telecharges au premier usage.
ENV EARSHOT_HOME=/cache/earshot \
    HF_HOME=/cache/huggingface \
    HYPERFRAMES_CACHE_DIR=/cache/hyperframes \
    HYPERFRAMES_CONFIG_DIR=/cache/hyperframes-config \
    STUDIO_PROJETS=/projets

WORKDIR /app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=5 CMD curl -fsS http://localhost:8000/sante || exit 1
CMD ["/opt/venv/bin/uvicorn", "serveur:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "/app"]
