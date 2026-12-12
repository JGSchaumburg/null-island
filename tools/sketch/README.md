# Sketch tooling

These scripts check the world in `world/` and draw the sketch map images in `docs/images/`. They are sketch tooling. The world build and validator described in [`specs/`](../../specs/README.md) replace them.

The seed world was first generated from a layout config by a generator that lived here. Since the transit network moved into gitsheets records, the world files themselves are the source and are edited directly, so the generator is gone; it is in the git history.

| File | What it does |
|---|---|
| `world.py` | Reads the whole world: `world/map.geojson`, `world/alignments.geojson` and every gitsheets record from the working tree. Checks each record through the `gitsheets` Python package: canonical bytes, its sheet's schema, its path. |
| `world_io.py` | Reads and writes the one-feature-per-line GeoJSON form of [`specs/world/format.md`](../../specs/world/format.md). |
| `verify.py` | Checks the world: canonical files and records, schemas, unique ids, City Hall at 0, 0, the seed counts, every reference between records, every stop on land and on its alignment in order, alignments on land except the bridge, `route_ref`, the service records. Prints route km and the first and last departure per service and mode. Names the rule code of each failure and exits 1 on any. |
| `render.py` | Draws the two sketch images from the world. |
| `simta_render.py` | The drawing code, with matplotlib. |

## Run

Needs Python 3.10 or later:

    python3 -m venv .venv
    .venv/bin/pip install -r tools/sketch/requirements.txt
    .venv/bin/python tools/sketch/verify.py
    .venv/bin/python tools/sketch/render.py

`render.py` on an unchanged world rewrites the images byte for byte with the same `matplotlib` version. Run it after a change that moves something on the map, and commit the images.
