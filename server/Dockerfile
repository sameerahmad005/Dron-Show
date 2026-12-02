# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
#
# Render service image. Build from the repository root:
#   docker build -f server/Dockerfile -t droneshow-render .
#   docker run -p 8000:8000 -e DRONESHOW_CORS_ORIGINS=http://localhost:3000 droneshow-render
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy PYGAME_HIDE_SUPPORT_PROMPT=1 \
    DRONESHOW_DATA_DIR=/data

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./requirements.txt
COPY server/requirements.txt ./server/requirements.txt
RUN pip install -r requirements.txt -r server/requirements.txt boto3
COPY droneshow ./droneshow
COPY server ./server
COPY pyproject.toml README.md LICENSE COPYRIGHT NOTICE ./
RUN pip install --no-deps . && python -m droneshow --verify-integrity

RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app /data
USER app
VOLUME ["/data"]
EXPOSE 8000
WORKDIR /app/server
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["sh", "-c", "uvicorn droneshow_server.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
