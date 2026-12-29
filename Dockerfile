FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-docker.lock .
RUN --mount=type=cache,target=/root/.cache/pip pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-docker.lock
COPY pyproject.toml .
COPY src src
RUN pip install --no-cache-dir --no-deps -e .
COPY prompts prompts
COPY ui ui
COPY web/dist web/dist
COPY corpus/*.csv corpus/
RUN useradd --uid 1000 app && mkdir -p data && chown app data
USER app
