# The oncecall web API. Build from the repository root: docker compose build api
FROM python:3.12.16-slim
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY audit/results ./audit/results
COPY audit/targets ./audit/targets
RUN uv sync --locked --no-dev --extra web
ENV ONCECALL_API_DB=/data/api.db
RUN mkdir /data && chown nobody /data
VOLUME /data
EXPOSE 8000
USER nobody
CMD [".venv/bin/uvicorn", "--factory", "oncecall.api.app:app_from_env", "--host", "0.0.0.0", "--port", "8000"]
