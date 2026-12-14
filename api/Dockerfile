# syntax=docker/dockerfile:1

# docker buildx imagetools inspect <image:tag> --format '{{.Manifest.Digest}}'
ARG PYTHON_IMAGE=python:3.14-slim-bookworm@sha256:b295aff0442bf828c71e01c8e6f4eab2076635fd84acc31099132efda6baffb7

ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.10.8@sha256:88234bc9e09c2b2f6d176a3daf411419eb0370d450a08129257410de9cfafd2a

FROM ${UV_IMAGE} AS uv  

FROM ${PYTHON_IMAGE} AS base 
RUN groupadd --system --gid 10001 app \
  && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app 
WORKDIR /app
# PYTHONUNBUFFERED : stream des logs Python en temps réel (désactive le buffer stdout/stderr)
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

FROM base AS builder
COPY --from=uv /uv /usr/local/bin/uv

# Pre-compile bytecode at build time / copy from cache instead of linking (required with --mount=type=cache) / forbid downloading Python
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never 

# Install third-party dependencies into /app/.venv, and nothing else.
# - bind mounts: pyproject.toml and uv.lock are read without being copied, so this layer
#   is rebuilt only when one of them changes. Editing src/ never triggers a reinstall.
# - cache mount: uv's download cache survives between builds but stays out of the image.
# - --locked: fail if uv.lock is out of sync with pyproject.toml (reproducible builds).
# - --no-dev: skip dev tools (ruff).
# - --no-install-project: the app itself is not installed as a package; the prod stage
#   copies src/ on its own, in a small separate layer.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --no-install-project 

FROM base AS prod 
COPY --from=builder /app/.venv /app/.venv 
COPY src/ src/
USER app 
EXPOSE 8000
LABEL org.opencontainers.image.description="Kube multipods pulse_api"
CMD ["fastapi","run", "src/pulse_api/main.py", "--host", "0.0.0.0", "--port", "8000"]
