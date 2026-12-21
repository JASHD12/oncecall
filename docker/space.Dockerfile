# The whole application in one container: the static site and the API in one process.
# For a Hugging Face Docker Space (docs/OPERATIONS.md, "Hugging Face Space"): the Space
# runs the container as user id 1000 and sends traffic to port 7860. The disk is not
# persistent, so the SQLite file lives in /tmp and a restart forgets runs and counters.
# Build from the repository root: docker build -f docker/space.Dockerfile .

FROM node:22.24.0-alpine AS site
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
# Empty: the site calls the API on its own origin.
ENV NEXT_PUBLIC_API_URL=""
RUN npm run build

FROM python:3.12.16-slim
RUN pip install --no-cache-dir uv==0.11.32 && useradd -m -u 1000 user
WORKDIR /app
COPY --chown=user pyproject.toml uv.lock README.md LICENSE ./
COPY --chown=user src ./src
COPY --chown=user audit/results ./audit/results
COPY --chown=user audit/targets ./audit/targets
COPY --chown=user bench/results ./bench/results
RUN uv sync --locked --no-dev --extra web
COPY --chown=user --from=site /web/out ./site
USER user
# The same site on GitHub Pages of the public repository calls this API too (T185).
ENV ONCECALL_STATIC_DIR=/app/site \
    ONCECALL_API_DB=/tmp/oncecall/api.db \
    ONCECALL_CLIENT_HEADER=x-forwarded-for \
    ONCECALL_API_ORIGINS=https://jashd12.github.io
EXPOSE 7860
CMD [".venv/bin/uvicorn", "--factory", "oncecall.api.app:app_from_env", "--host", "0.0.0.0", "--port", "7860", "--timeout-keep-alive", "60"]
