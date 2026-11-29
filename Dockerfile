# lang: Dockerfile, file: Dockerfile
# target: Back4App Containers — Python 3.11 slim + Gunicorn

FROM python:3.11-slim

# evita pyc spam y buffering que rompe logs en contenedores
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# deps primero para aprovechar cache de layers de Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# código después de deps — un cambio de código no invalida el layer de pip
COPY . .

EXPOSE 8080

# ${PORT:-8080}: Back4App puede inyectar PORT via env vars del dashboard.
# 2 workers × 4 threads = 8 slots concurrentes.
# timeout 60: da margen para scans lentos sin que gunicorn mate el worker.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 2 --threads 4 --timeout 60 app:app"]
