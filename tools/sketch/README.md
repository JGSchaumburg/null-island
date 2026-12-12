# Sketch tooling

These scripts made the seed world in `world/` and the sketch map images in `docs/images/`. They are sketch tooling. The world build and validator described in [`specs/`](../../specs/README.md) replace them.

| File | What it does |
|---|---|
| `simta_options.py` | The seed layout as a config in local kilometres (x east, y north), City Hall at (0, 0). |
| `simta_build.py` | Turns the config into GeoJSON features (1 degree = 111.32 km, 5 decimals). Bus stops are placed along each route's roads and shared where routes share a road. |
| `world_io.py` | Reads and writes the one-feature-per-line form of [`specs/world/format.md`](../../specs/world/format.md). |
| `generate.py` | Writes `world/map.geojson`, `world/transit.geojson` and the two sketch images. |
| `simta_render.py` | Draws the sketch images with matplotlib. |
| `verify.py` | Checks the world files: canonical form, unique ids, City Hall at 0, 0, counts, every stop on land and on its line in order, lines on land except the bridge. Exits 1 on any failure. |

## Run

Needs Python 3.10 or later with `shapely` 2, `matplotlib` and `pillow`:

    python3 -m venv .venv
    .venv/bin/pip install shapely matplotlib pillow
    .venv/bin/python tools/sketch/generate.py
    .venv/bin/python tools/sketch/verify.py

Running `generate.py` on an unchanged config rewrites the world files byte for byte. A different `shapely` version may move district borders slightly; `git diff` shows it.
