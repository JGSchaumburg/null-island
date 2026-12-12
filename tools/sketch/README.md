# Sketch tooling

These scripts draw the sketch map images in `docs/images/` from the world in `world/`. They are sketch tooling: the map viewer described in [`specs/`](../../specs/README.md) replaces them.

The world is read and checked by the `null_island` package in [`src/null_island`](../../src/null_island/). It replaces the sketch reader and the sketch checker (`verify.py`) that used to live here; they are in the git history.

| File | What it does |
|---|---|
| `render.py` | Reads the world through `null_island.world`, refuses to draw a world that fails `null-island validate`, and draws the two sketch images. |
| `simta_render.py` | The drawing code, with matplotlib. |

## Run

Needs Python 3.12 or later. Install the package with the `render` extra, then run the script:

    python3 -m venv .venv
    .venv/bin/pip install -e '.[render]'
    .venv/bin/python tools/sketch/render.py

`render.py` on an unchanged world rewrites the images byte for byte with the same `matplotlib` version. Run it after a change that moves something on the map, and commit the images.
