---
status: in-progress
depends: [realtime-service, continuous-integration]
specs:
  - specs/architecture.md
  - specs/api/endpoints.md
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
- [ ] `docker run --read-only -p 8080:8080 <image>` serves every endpoint with status 200 and no other flags.
- [ ] The image runs as a non-root user.
- [ ] The repo's `Dockerfile` builds, and the image runs with a read-only root filesystem and no environment variables, with `/healthz` answering 200 (deferred from [`realtime-service`](realtime-service.md)).
- [ ] Nothing in the repo names a particular cluster, namespace or host.
- [ ] The image serves the map viewer at `/` with every pinned file under `/viewer/vendor/` (the service logs no missing viewer files at start), read-only and with no network (deferred from [`map-viewer`](map-viewer.md)).
- [ ] The publish job runs only on push to `main`, is the only job with `packages: write`, and uses only SHA-pinned actions (deferred from [`continuous-integration`](continuous-integration.md)).
- [ ] The maintainer's always-on instance answers `/healthz` and `/gtfs-rt/vehicle-positions` at a public URL, recorded in Notes.

## Risks / unknowns

- **Public hostname.** Not chosen yet; see the open question in [architecture.md](../specs/architecture.md#open-questions).

## Notes

## Follow-ups
