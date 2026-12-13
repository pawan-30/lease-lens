# Stage 1: Build the React frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python 3.12 runtime with uv
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
RUN uv sync --frozen --no-dev

COPY evals/ ./evals/
COPY data/sample_leases/ ./data/sample_leases/
COPY data/real_leases/ ./data/real_leases/
COPY --from=frontend-builder /frontend/dist ./frontend/dist

RUN useradd -m -u 1000 appuser && mkdir -p /app/data && chown -R appuser:appuser /app && chmod -R a+rwX /app/data
USER appuser

ENV LLM_PROVIDER=mock
EXPOSE 8000

CMD ["sh", "-c", "/app/.venv/bin/uvicorn lease_lens.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
