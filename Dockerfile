FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config

RUN pip install --no-cache-dir -e ".[api,prediction]"

EXPOSE 8000
VOLUME ["/app/data"]

CMD ["uvicorn", "sigforge.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
