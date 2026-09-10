FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_DATABASE_PATH=/data/housing.db \
    MARKET_DATA_PATH=/app/datasets.json

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app
COPY pyproject.toml requirements.txt ./
COPY app ./app
COPY index.html calculadora.html sagrera.html datasets.json barris.geojson sagrera_history.json ./
RUN pip install --no-cache-dir .

RUN mkdir -p /data && chown app:app /data
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1"]
