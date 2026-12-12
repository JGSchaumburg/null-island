# syntax=docker/dockerfile:1
# The Null Island service image (specs/architecture.md#container-and-hosting): one process, plain HTTP
# on $PORT (default 8080), non-root, nothing written at run time, so a read-only root filesystem works
# with no tmpfs and no volume. The service builds the schedule and the GTFS zip in memory at start.
#
#   docker build -t null-island .
#   docker run --rm --read-only -p 8080:8080 null-island
#
# The base is python:3.12-slim-trixie, pinned by digest.
ARG PYTHON_IMAGE=python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PATH=/opt/null-island/bin:$PATH
RUN python -m venv /opt/null-island
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
# Install the package and compile all its bytecode now, so nothing is compiled or written at run time.
RUN pip install . && python -m compileall -q /opt/null-island
# The map viewer's pinned third-party files, fetched and hash-checked now so the service makes no
# network call at run time (specs/screens/map-viewer.md#assets). viewer-assets needs a repo root, a
# directory holding world/ and .gitsheets/; the files go to /app/dist/viewer/vendor/.
RUN mkdir -p /app/world /app/.gitsheets && null-island viewer-assets --root /app
COPY .gitsheets /app/.gitsheets
COPY world /app/world
# Fail the build, not the start, if the world has a problem.
RUN null-island validate --root /app

FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/null-island/bin:$PATH
RUN groupadd --system --gid 10001 null-island \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent \
      --shell /usr/sbin/nologin null-island
COPY --from=build /opt/null-island /opt/null-island
COPY --from=build /app /app
WORKDIR /app
USER 10001:10001
EXPOSE 8080
CMD ["null-island", "serve", "--root", "/app", "--host", "0.0.0.0"]

ARG REVISION=unknown
LABEL org.opencontainers.image.title="null-island" \
      org.opencontainers.image.description="Null Island: GTFS Schedule and GTFS Realtime feeds of a made-up transit system, and a map viewer" \
      org.opencontainers.image.source="https://github.com/JarvusInnovations/null-island" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.revision="${REVISION}"
