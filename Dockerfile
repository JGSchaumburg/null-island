# The Null Island service: one process, plain HTTP on $PORT (default 8080), non-root, read-only friendly.
# It builds the schedule and the GTFS zip from the world in memory at startup (specs/architecture.md).
#
#   docker build -t null-island .
#   docker run --read-only -p 8080:8080 null-island
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

COPY .gitsheets ./.gitsheets
COPY world ./world
# The map viewer's pinned third-party files, fetched and hash-checked now so the service makes no
# network call at run time (specs/screens/map-viewer.md#assets).
RUN null-island viewer-assets --root /app

RUN useradd --system --uid 10001 --no-create-home null-island
USER 10001
EXPOSE 8080
CMD ["null-island", "serve", "--root", "/app", "--host", "0.0.0.0"]
