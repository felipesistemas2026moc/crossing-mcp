# Linux amd64, CPython 3.12. Use the public repository root as context.
FROM python:3.12.16-slim-bookworm@sha256:139b4d7d7a59d354cc889099e972f4b3e1652b71ee03209024e74c76660d8ac7

WORKDIR /opt/crossing
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libstdc++6 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 crossing \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /tmp --shell /usr/sbin/nologin crossing \
    && install -d -m 0700 -o 10001 -g 10001 /data

COPY instalacao/docker-linux-py312.txt /opt/crossing/
RUN python -IB -m pip --isolated --disable-pip-version-check install \
        --no-cache-dir --timeout 120 --only-binary=:all: --require-hashes -r docker-linux-py312.txt \
    && python -IB -m pip --disable-pip-version-check check

COPY LICENSE TERCEIROS.md ./
COPY ponte/*.py ponte/anime.json ponte/orbita.json ponte/trajetoria_base.json ponte/diretor-linux.json ./ponte/
COPY desktop/*.py ./desktop/
COPY fontes/*.ttf fontes/OFL-*.txt ./fontes/
COPY exemplos/benchmark.py ./exemplos/
RUN chmod -R a+rX,go-w /opt/crossing

ENV HOME=/tmp \
    TRAVESSIA_MCP_HOME=/data/media \
    TRAVESSIA_HOME=/data/studio \
    TRAVESSIA_DIRECAO=cliente \
    TRAVESSIA_VOZ=cliente \
    CROSSING_PERFIL=rapido

USER 10001:10001
RUN --network=none python -IB -c "import cv2, onnxruntime, tokenizers, piper_tts, pywhispercpp" \
    && python -IB exemplos/benchmark.py --case cpu --check
ENTRYPOINT ["python", "-IB", "ponte/servidor.py"]
