---
status: done
depends: [realtime-service, continuous-integration]
specs:
  - specs/architecture.md
  - specs/api/endpoints.md
pr: 22
---

# Plan: Always-on deployment

## Scope

In:

- Publishing the service image to the GitHub Container Registry on every push to `main`, tagged with the commit SHA and `main`.
- Proving the image meets the container rules in [architecture.md](../specs/architecture.md#container-and-hosting): plain HTTP on `PORT`, no required configuration, non-root, read-only root filesystem, `/healthz`.
- A short run section in the README: how to pull and run the image, and the endpoint list.

Out:

- Cluster manifests, DNS, TLS and monitoring. The maintainer runs the always-on instance from the published image; that configuration lives outside this repo.

## Implements

- `specs/architecture.md`: container and hosting, and CI check 6.
- `specs/api/endpoints.md`: every endpoint answering from the published image.

## Approach

1. Add image publishing to the CI workflow, `.github/workflows/ci.yml`, as a job that runs only on push to `main` and grants itself `packages: write`. The workflow keeps `permissions: contents: read` at the top and pins every action to a commit SHA (deferred from [`continuous-integration`](continuous-integration.md)).
2. Add a CI smoke test that starts the image read-only and calls every endpoint with a fixed `at`.
3. Document `docker run` with only a port mapping.
4. Build the `Dockerfile` that [`realtime-service`](realtime-service.md) wrote but could not build: it was never run, so check it first.
5. The image build now runs `null-island viewer-assets`, which fetches the map viewer's pinned files over the network at build time. Check that it succeeds in the image build and that the running image serves `/`, `/p/baseline/` and every file under `/viewer/vendor/` with no network (deferred from [`map-viewer`](map-viewer.md)).

## Validation

- [ ] The image for a `main` commit is in the registry under its SHA.
- [x] `docker run --read-only -p 8080:8080 <image>` serves every endpoint with status 200 and no other flags.
- [x] The image runs as a non-root user.
- [x] The repo's `Dockerfile` builds, and the image runs with a read-only root filesystem and no environment variables, with `/healthz` answering 200 (deferred from [`realtime-service`](realtime-service.md)).
- [x] Nothing in the repo names a particular cluster, namespace or host.
- [x] The image serves the map viewer at `/` with every pinned file under `/viewer/vendor/` (the service logs no missing viewer files at start), read-only and with no network (deferred from [`map-viewer`](map-viewer.md)).
- [x] The publish job runs only on push to `main`, is the only job with `packages: write`, and uses only SHA-pinned actions (deferred from [`continuous-integration`](continuous-integration.md)).
- [ ] The maintainer's always-on instance answers `/healthz` and `/gtfs-rt/vehicle-positions` at a public URL, recorded in Notes.

## Risks / unknowns

- **Public hostname.** Not chosen yet; see the open question in [architecture.md](../specs/architecture.md#open-questions).

## Notes

- The image job (CI check 6) proves the boxes above on every pull request, in two runs of the image it just built. The documented run is `docker run --read-only -p 8080:8080`, with no environment, volume or tmpfs; [`tools/image/check.py`](../tools/image/check.py) fetches 44 paths from the runner (every endpoint for a fixed `at`, both named profiles under `/p/`, the viewer page and its files, and all ten files in the viewer's manifest under `/viewer/vendor/`), each 200 with its content type, and the `baseline` digest matches the pinned one. The process runs as uid 10001, and the log has a line per request and none about missing viewer files. The second run has `--network none` and `PORT=9000`; the same script runs in a second container that joins only its network namespace, which holds nothing but `lo`. Every path answers there too, so the service makes no outbound call at run time.
- Nothing is written at run time, so read-only needs no tmpfs: the service builds in memory, the viewer's files are fetched and the bytecode compiled when the image is built ([architecture](../specs/architecture.md#container-and-hosting)).
- The Dockerfile now builds in two stages from `python:3.12-slim-trixie` pinned by digest: a venv and `/app` (world, sheet configs, `dist/viewer/vendor/`) are built in the first and copied to the second. The build also runs `null-island validate`, so a bad world fails the build rather than the start. The image is about 245 MB uncompressed, most of it the Python base and shapely with numpy. `.dockerignore` now lets in only the package, the world and the sheet configs.
- Publishing pushes the image the image job tested, carried as a run artifact, not a rebuild: `shapely` is not pinned, so a rebuild could differ. The publish job needs every other job.
- Action pins: `docker/setup-buildx-action` v4.4.1, `docker/build-push-action` v7.4.0, `docker/metadata-action` v6.2.0, `docker/login-action` v4.8.0, `actions/download-artifact` v8.0.2, each resolved from its tag with `gh api repos/<owner>/<repo>/git/ref/tags/<tag>`.
- Not verified at merge: the first box. The image for a `main` commit can only reach the registry when this pull request merges. Check it after the first publish run with `gh api /orgs/JarvusInnovations/packages/container/null-island/versions`, or anonymously with the registry's token and manifest endpoints. A new package on the GitHub Container Registry is private by default, so an organization admin must make `null-island` public once, in the package's settings, before anonymous pulls and the README's `docker run` work.
- Not verified at merge: the last box. The always-on instance runs outside this repo and its public hostname is still an [open question](../specs/architecture.md#open-questions).

## Follow-ups

- Tracked as: after merge, confirm the first publish run pushed the image under the merge commit's SHA and `main`, and an organization admin makes the `null-island` package public.
- Tracked as: the maintainer's always-on instance, deployed outside this repo from the published image; its public URL answers `/healthz` and `/gtfs-rt/vehicle-positions` once the hostname open question in [architecture.md](../specs/architecture.md#open-questions) is settled.
