FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ARG WITH_TRANSFORMER=0
COPY backend/requirements.txt backend/requirements-transformer.txt backend/
RUN if [ "$WITH_TRANSFORMER" = "1" ]; then \
      pip install --index-url https://download.pytorch.org/whl/cpu torch && pip install -r backend/requirements-transformer.txt; \
    else pip install -r backend/requirements.txt; fi

COPY backend/veritas backend/veritas
COPY frontend frontend
COPY samples samples
COPY reports/metrics.json reports/metrics.json
COPY model model

RUN useradd --create-home --uid 10001 veritas && chown -R veritas /app
USER veritas
WORKDIR /app/backend
ENV VERITAS_TRUST_PROXY=0
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD curl -fs http://localhost:8000/health || exit 1
CMD ["uvicorn", "veritas.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
