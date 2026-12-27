FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    BMO_HOME=/data/BMO \
    BMO_HOST=0.0.0.0

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY shared /app/shared
COPY launchers/start-railway.sh /app/launchers/start-railway.sh

RUN chmod +x /app/launchers/start-railway.sh \
    && mkdir -p /data/BMO

EXPOSE 8788

CMD ["/app/launchers/start-railway.sh"]
