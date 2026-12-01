# llama.cpp de XHToken pour Spark-X2.6-4B + son draft DSpark (service llama-spark, profil petite-carte).
# Reprend .devops/cuda.Dockerfile du fork (cible « server »), avec deux differences :
#  - le source est clone au commit fige LLAMA_REF (versions.env : SPARK_LLAMA_REF) ;
#  - les en-tetes standard sont forces a la compilation C++ : le fork appelle std::all_of dans
#    src/llama-context.cpp sans #include <algorithm>, ce que GCC 14 refuse (« 'all_of' is not a member of 'std' »).
# A supprimer des que le llama.cpp officiel charge le draft DSpark de Spark (revenir a ${IMG_LLAMA}).

ARG UBUNTU_VERSION=24.04
ARG CUDA_VERSION=12.8.1
ARG GCC_VERSION=14
ARG NODE_VERSION=24

# ---- Source + interface web du serveur (embarquee dans llama-server) ----
FROM docker.io/node:${NODE_VERSION} AS web
ARG LLAMA_REF
RUN test -n "${LLAMA_REF}" \
    && git clone --filter=blob:none https://github.com/XHToken/llama.cpp.git /app \
    && git -C /app checkout --detach "${LLAMA_REF}"
WORKDIR /app/tools/ui
RUN npm ci && npm run build

# ---- Compilation CUDA ----
FROM docker.io/nvidia/cuda:${CUDA_VERSION}-devel-ubuntu${UBUNTU_VERSION} AS build
ARG GCC_VERSION
# Architecture CUDA (120 = Blackwell RTX 5090 / PRO 6000 ; « default » = toutes, bien plus long)
ARG CUDA_DOCKER_ARCH=default
RUN apt-get update \
    && apt-get install -y gcc-${GCC_VERSION} g++-${GCC_VERSION} build-essential cmake python3 git libssl-dev libgomp1 \
    && rm -rf /var/lib/apt/lists/*
ENV CC=gcc-${GCC_VERSION} CXX=g++-${GCC_VERSION} CUDAHOSTCXX=g++-${GCC_VERSION}
WORKDIR /app
COPY --from=web /app /app
RUN if [ "${CUDA_DOCKER_ARCH}" != "default" ]; then \
        export CMAKE_ARGS="-DCMAKE_CUDA_ARCHITECTURES=${CUDA_DOCKER_ARCH}"; \
    fi \
    && cmake -B build -DGGML_NATIVE=OFF -DGGML_CUDA=ON -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON \
        -DLLAMA_BUILD_TESTS=OFF ${CMAKE_ARGS} \
        "-DCMAKE_CXX_FLAGS=-include algorithm -include numeric -include functional" \
        -DCMAKE_EXE_LINKER_FLAGS=-Wl,--allow-shlib-undefined . \
    && cmake --build build --config Release -j"$(nproc)"
RUN mkdir -p /app/lib && find build -name "*.so*" -exec cp -P {} /app/lib \;

# ---- Image finale : llama-server seul ----
FROM docker.io/nvidia/cuda:${CUDA_VERSION}-runtime-ubuntu${UBUNTU_VERSION}
RUN apt-get update \
    && apt-get install -y libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /app/lib/ /app
COPY --from=build /app/build/bin/llama-server /app/
WORKDIR /app
ENV LLAMA_ARG_HOST=0.0.0.0 LLAMA_ARG_PORT=8080
HEALTHCHECK CMD [ "curl", "-f", "http://localhost:8080/health" ]
ENTRYPOINT [ "/app/llama-server" ]
