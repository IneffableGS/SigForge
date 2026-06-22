FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config

RUN pip install --no-cache-dir -e ".[api]" \
    && mkdir -p /app/data/audit

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

VOLUME ["/app/data", "/app/config"]

EXPOSE 8000
CMD ["uvicorn", "sigforge.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
