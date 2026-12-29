FROM reader-ci-node:1e2a191da7ef AS web
WORKDIR /web
COPY npm/ /npm/
COPY frontend/ ./
RUN node -e "const fs=require('fs'),l=require('./package-lock.json'); for(const p of Object.values(l.packages)) if(p.resolved) p.resolved='file:/npm/'+Buffer.from(p.integrity.slice(7),'base64').toString('hex')+'.tgz'; fs.writeFileSync('package-lock.json',JSON.stringify(l))" && npm ci --offline --ignore-scripts --no-audit --no-fund
ARG REVISION
RUN echo "Web checks $REVISION" && npm run lint && npm run typecheck && npm run test:unit && npm run build -- --mode accounts

FROM reader-ci-python:139b4d7d7a59 AS base
FROM base AS deps
WORKDIR /deps
COPY wheels/ /wheels/
COPY backend/pyproject.toml ./
RUN python -c "import tomllib; p=tomllib.load(open('pyproject.toml','rb')); print(*p['project']['dependencies'],sep=chr(10))" > requirements.txt && pip install --no-index --find-links=/wheels --target /deps/packages -r requirements.txt
FROM deps AS checks
RUN pip install --no-index --find-links=/wheels /wheels/*.whl && pip check
WORKDIR /src/backend
COPY backend/ ./
COPY tests/fixtures/categories.json /src/tests/fixtures/categories.json
COPY deploy/ /src/deploy/
COPY --from=web /web/dist /src/frontend/dist
ARG REVISION
RUN echo "Backend checks $REVISION" && ruff check app tests && READER_SKIP_DOTENV=1 pytest -q tests ../deploy/tests && touch /passed

FROM base
ARG REVISION
ARG VERSION
LABEL org.opencontainers.image.revision=$REVISION org.opencontainers.image.version=$VERSION
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/packages READER_REVISION=$REVISION
WORKDIR /app/backend
COPY --from=checks /passed /ci-tested
COPY --from=deps /deps/packages /packages
COPY --from=web /web/dist /app/frontend/dist
COPY backend/app/*.py ./app/
COPY deploy/scripts/probe.py /app/probe.py
COPY deploy/migration/*.py /app/migration/
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=6s --start-period=25s --retries=3 CMD ["python","/app/probe.py"]
CMD ["python","-m","uvicorn","app.deployment:create","--factory","--host","0.0.0.0","--port","8080","--no-access-log","--no-proxy-headers"]
