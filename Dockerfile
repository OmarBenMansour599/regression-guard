# RegressionGuard: CLI + read-only dashboard/API in one image (Phase 10a, ADR 0009).
#   docker build -t regressionguard .
#   docker run --rm -p 127.0.0.1:8000:8000 -v regguard-data:/data regressionguard
# Base images are pinned by digest (tag kept for humans); Dependabot proposes updates.

# --- stage 1: build the dashboard (Node is not in the final image) -------------------
FROM node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
# vite.config.ts writes the build to ../backend/src/regguard/web
RUN npx vite build

# --- stage 2: the Python runtime -------------------------------------------------------
FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

FROM python:3.14-slim@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b AS runtime
# uv and its download cache are mounted only while installing (never copied): a file deleted
# in a later layer would still weigh in the image (42 MB for uv; the cache was left inside
# until Trivy listed it).

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
# Dependencies first (cached layer), then the project itself.
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project --extra server --extra postgres
COPY backend/src ./src
COPY --from=web /src/backend/src/regguard/web ./src/regguard/web
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --extra server --extra postgres \
    && rm -rf /app/src

# Smaller attack surface (Trivy, Phase 10c):
# - Debian security updates (e.g. libzstd1); new builds pick up new security fixes.
# - No pip: uv installed everything, and pip's vendored copies of urllib3, msgpack and
#   setuptools were the image's only fixable Python findings.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.14/ensurepip

# The example app (prompts, golden dataset, baselines) the dashboard describes.
COPY examples /app/examples

# Unprivileged user; all writable state lives in /data (mount a volume there).
RUN useradd --system --uid 10001 --home-dir /data --create-home regguard
USER regguard
WORKDIR /data

ENV PATH="/opt/venv/bin:$PATH" \
    REGGUARD_RUNS_DIR=/data/runs \
    REGGUARD_CACHE_DIR=/data/cache \
    REGGUARD_REPORTS_DIR=/data/reports \
    REGGUARD_DATABASE_URL=sqlite:////data/regguard.db \
    REGGUARD_LOG_FORMAT=json \
    REGGUARD_SERVE_BIND_ALL=true

EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"]

# Listens on all interfaces *inside* the container; publish it on 127.0.0.1 only.
CMD ["regguard", "serve", "--host", "0.0.0.0", "--port", "8000", "-c", "/app/examples/support-email-classifier/regguard.yaml"]
