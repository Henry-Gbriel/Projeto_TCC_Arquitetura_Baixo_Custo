# Imagem de produção: build do front (Node) + API FastAPI (Python), servindo o front em /.
FROM node:22-alpine AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BRONZE_DIR=/app/data/bronze
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY api/ ./api/
COPY --from=front /front/dist ./frontend/dist
RUN useradd --uid 1000 --create-home tcc && mkdir -p /app/data/bronze && chown -R tcc /app/data
USER tcc
EXPOSE 8010
# Um único worker: o orquestrador MQTT vive no processo da API.
CMD ["uvicorn", "app.main:app", "--app-dir", "api", "--host", "0.0.0.0", "--port", "8010", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
