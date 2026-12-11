FROM python:3.10-slim

WORKDIR /app

COPY hvs/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY hvs/ ./hvs/
COPY shared/ ./shared/

ENV PYTHONUNBUFFERED=1

# Prometheus metrics (METRICS_PORT).
EXPOSE 8000

# Healthy while the poll loop keeps touching its heartbeat file.
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-m", "hvs.health"]

# The worker handles SIGTERM: it flushes open buckets, then exits.
CMD ["python", "-m", "hvs.consumer.stream_worker"]
