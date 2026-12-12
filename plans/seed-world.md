---
status: in-progress
depends: []
specs:
  - specs/world/format.md
  - specs/world/base-map.md
  - specs/world/transit-network.md
  - specs/world/validation.md
---

# Plan: Seed world and its validator

## Scope

In:

- The seed world, converted from the chosen compact grid sketch into `world/map.geojson` and `world/transit.geojson` in canonical form, ids kept from the sketch.
- The sketch tooling in `tools/sketch/` that regenerates the seed and its images, and its interim check (`verify.py`).
- The sketch map images in `docs/images/` for the README and specs.
- The world validator: every rule in [validation.md](../specs/world/validation.md) except the service rules (S1 to S5), with stable rule codes, a report naming each failing feature, and a non-zero exit on failure.

Out:

- `world/service.yaml` and rules S1 to S5: [`gtfs-schedule`](gtfs-schedule.md).
- Buildings: [`map-viewer`](map-viewer.md).
- Running the validator in CI: [`continuous-integration`](continuous-integration.md).

## Implements

- `specs/world/format.md`: canonical form, ids, coordinates, the distance rule.
- `specs/world/base-map.md`: the seed base map and its tags.
- `specs/world/transit-network.md`: the seed stations, stops and lines.
- `specs/world/validation.md`: rules F1 to F7, M1 to M6, N1 to N9.

## Approach

1. Done in the first pull request: adapt the sketch generator to write the two world files through a small canonical writer (`tools/sketch/world_io.py`), split by kind (stations, stops and lines to transit; the rest to the map). Check that converting the original sketch file gives the same bytes as regenerating.
2. Done in the first pull request: trim the sketch tooling to the chosen layout and remove anything machine-specific.
3. Next: write the validator as a module of the build with one function per rule code, reading the world files through one shared reader. Reuse the geometry checks from `verify.py`, then retire `verify.py`.
4. Fix any seed data the full rule set rejects, keeping ids.

## Validation

- [x] `world/map.geojson` and `world/transit.geojson` are canonical: reading and rewriting them gives the same bytes.
- [x] Converting the original sketch gives the committed files byte for byte (202 features, same ids).
- [x] `tools/sketch/verify.py` passes: City Hall at 0, 0; 14 subway stations, 9 rail stations, 99 bus stops; every stop on land and on its line in order; lines on land except the bridge; unique ids.
- [x] Running `tools/sketch/generate.py` again leaves the world files unchanged.
- [ ] The validator implements every rule code F1 to F7, M1 to M6 and N1 to N9, each with a failing test fixture.
- [ ] The validator passes on the seed world.
- [ ] `verify.py` is retired or reduced to the image check.

## Risks / unknowns

- **Sliver gaps.** Rounding to 5 decimals leaves about 41 m² of gaps between districts on the main island. Rule M3 allows 100 m²; if a later edit grows the gaps, fix the data rather than the tolerance.
- **shapely versions.** District borders come from a Voronoi split; another shapely version may move them slightly when the seed is regenerated. The committed files are the source of truth, not the generator.
- **Grid street ids.** Grid streets have ids like `road/grid-x+3`. The `+` is allowed by the id rule but is unusual; see the open question on ids in [format.md](../specs/world/format.md#open-questions).

## Notes

## Follow-ups
