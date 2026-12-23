# Where the base image comes from; override when docker.io is not reachable.
ARG REGISTRY=docker.io/library
FROM ${REGISTRY}/python:3.12-slim-trixie

# Mesa draws the 3D scenes on the CPU, much faster than the renderer inside Chromium.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium mesa-vulkan-drivers ffmpeg fontconfig fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
RUN useradd --uid 1000 studio && mkdir /data && chown studio /data
USER studio
VOLUME /data

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# One process only: the scheduler lives inside it.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
