# syntax=docker/dockerfile:1
FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.ts frontend/tsconfig.json frontend/eslint.config.js ./
COPY frontend/src/ ./src/
ARG REVISION
RUN npm run lint && npm run typecheck && npm run test:unit && npm run build -- --mode accounts

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS base
FROM base AS deps
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /deps
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project -o requirements.txt && \
    uv pip install --no-deps --only-binary :all: --require-hashes --target /deps/packages -r requirements.txt

FROM base
ARG REVISION
ARG VERSION
LABEL org.opencontainers.image.revision=$REVISION org.opencontainers.image.version=$VERSION
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/packages READER_REVISION=$REVISION
WORKDIR /app/backend
COPY --from=deps /deps/packages /packages
COPY --from=web /web/dist /app/frontend/dist
COPY backend/app/*.py ./app/
COPY deploy/scripts/probe.py /app/probe.py
COPY deploy/migration/*.py /app/migration/
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=6s --start-period=25s --retries=3 CMD ["python","/app/probe.py"]
CMD ["python","-m","uvicorn","app.deployment:create","--factory","--host","0.0.0.0","--port","8080","--no-access-log","--no-proxy-headers"]
