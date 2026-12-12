"""Regenerate the seed world and the sketch map images from simta_options.py.

    python tools/sketch/generate.py

Writes world/map.geojson, world/transit.geojson, docs/images/sketch-map.png and
docs/images/sketch-map-downtown.png. Sketch tooling: the real world build described in specs/
replaces it.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from simta_build import build  # noqa: E402
from simta_options import option_a  # noqa: E402
import world_io  # noqa: E402

# Spacing of generated bus stops along each road chain, in km. Tuned once so the seed has about 100 stops.
BUS_STOP_SPACING_KM = 0.58
TRANSIT_KINDS = ("station", "stop", "line")


def split(features):
    transit = [f for f in features if f["id"].split("/")[0] in TRANSIT_KINDS]
    base = [f for f in features if f["id"].split("/")[0] not in TRANSIT_KINDS]
    return base, transit


def main():
    from simta_render import render_option
    cfg = option_a()
    fc = build(cfg, spacing=BUS_STOP_SPACING_KM)
    base, transit = split(fc["features"])
    world = os.path.join(ROOT, "world")
    os.makedirs(world, exist_ok=True)
    world_io.write(os.path.join(world, "map.geojson"), base)
    world_io.write(os.path.join(world, "transit.geojson"), transit)
    print(f"world: {len(base)} map features, {len(transit)} transit features")
    images = os.path.join(ROOT, "docs", "images")
    os.makedirs(images, exist_ok=True)
    render_option([os.path.join(world, "map.geojson"), os.path.join(world, "transit.geojson")], images,
                  title=cfg["title"], downtown_km=cfg["downtown"])
    print("images: docs/images/sketch-map.png, docs/images/sketch-map-downtown.png")


if __name__ == "__main__":
    main()
