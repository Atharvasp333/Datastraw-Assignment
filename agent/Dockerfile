# syntax=docker/dockerfile:1
# Builds Aria for LiveKit Cloud (lk agent create / lk agent deploy). Based on LiveKit's pip template.
# Do not set LIVEKIT_URL, LIVEKIT_API_KEY or LIVEKIT_API_SECRET here: LiveKit Cloud injects them.
# The other keys come from `lk agent create --secrets-file .env`.

ARG PYTHON_VERSION=3.11
FROM python:${PYTHON_VERSION}-slim AS base

# Log immediately instead of buffering, so a crash still leaves a log line.
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

# --- Build stage: install the dependencies and the aura_agent package ---
FROM base AS build

RUN apt-get update && apt-get install -y gcc g++ python3-dev \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN python -m venv .venv
ENV PATH="/app/.venv/bin:$PATH"

# Third-party packages first, so a code change does not reinstall them.
# requirements.txt starts with "-e ." (the package itself), which is installed below.
COPY requirements.txt ./
RUN grep -v '^-e' requirements.txt > third-party.txt \
  && pip install --no-cache-dir -r third-party.txt

COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps -e .

# --- Final stage: no compilers, not root ---
FROM base

ARG UID=10001
RUN adduser \
    --disabled-password \
    --gecos "" \
    --home "/app" \
    --shell "/sbin/nologin" \
    --uid "${UID}" \
    appuser

WORKDIR /app
COPY --from=build --chown=appuser:appuser /app /app
ENV PATH="/app/.venv/bin:$PATH"
USER appuser

# "start" runs Aria as a worker: it connects to LiveKit and waits to be dispatched to a call.
CMD ["python", "-m", "aura_agent.main", "start"]
