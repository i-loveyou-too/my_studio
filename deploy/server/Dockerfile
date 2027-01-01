# 냥's 작업실 API + agent link. Build from the project root:
#   docker compose -f deploy/server/docker-compose.yml build
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin nyang
WORKDIR /app
COPY services/api/requirements-server.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt
COPY services/api/nyang_studio /app/nyang_studio
COPY apps/web /app/web
RUN mkdir -p /data /backups && chown nyang:nyang /data /backups
USER nyang
ENV PYTHONPATH=/app NYANG_UI_DIR=/app/web NYANG_HOME=/data NYANG_DATA_DIR=/data NYANG_IN_CONTAINER=1
EXPOSE 8787 8788
CMD ["python", "-s", "-m", "nyang_studio", "serve", "--host", "0.0.0.0", "--port", "8787"]
