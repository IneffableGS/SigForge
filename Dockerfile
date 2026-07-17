FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
RUN pip install --no-cache-dir -e ".[api,news,prediction]" \
    && useradd --create-home --no-log-init --uid 1000 sigforge \
    && chown -R sigforge:sigforge /app
USER sigforge
EXPOSE 8000
CMD ["sig-forge", "serve", "--host", "0.0.0.0", "--port", "8000"]
