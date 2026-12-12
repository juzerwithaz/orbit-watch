# One image for both the API and the worker (compose.yaml starts it twice, with different
# commands). Built in two stages, so the final image has no Node.js in it:
#   1. "web":  Node builds the React app into plain files (web/dist)
#   2. final:  Python + our code + those files; the API serves them at /

# ---- stage 1: build the web page -------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
# Install packages first, from the lock file only: Docker reuses this layer until
# package-lock.json changes, so editing a .jsx file doesn't reinstall everything.
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- stage 2: the app ------------------------------------------------------------------
FROM python:3.11-slim
# The map libraries (rasterio's built-in GDAL) need one system library the slim image leaves
# out: libexpat (reads XML). Clean the package lists afterwards to keep the image small.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
# uv, copied in as one ready-made program from its official image.
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

ENV UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib
# (UV_PYTHON*: use this image's Python 3.11; .python-version (3.11.18) is left out on purpose.
#  PYTHONUNBUFFERED: show the worker's progress lines in `docker compose logs` at once.)

WORKDIR /app
# Libraries first, same layer trick as above. --frozen: exactly the versions in uv.lock.
# --no-default-groups: skip the dev tools and torch (only the U-Net training uses it).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-default-groups

# Our code, then the built web page from stage 1.
COPY config/ config/
COPY pipeline/ pipeline/
COPY labeling/ labeling/
COPY server/ server/
COPY examples/ examples/
COPY --from=web /web/dist web/dist

# Don't run as root: a bug in the app can then do less damage. data/ is created here and
# owned by that user, so the volume mounted on it starts out writable.
RUN useradd --create-home app && mkdir -p data && chown app data
USER app

EXPOSE 8000
# The API by default; the worker service overrides this command.
CMD ["uvicorn", "server.api:app", "--host", "0.0.0.0", "--port", "8000"]
