"""Redraw the sketch map images from the world.

    python tools/sketch/render.py

Reads the world through the null_island package (install it with the render extra), refuses to
draw a world that fails validation, and writes docs/images/sketch-map.png and
docs/images/sketch-map-downtown.png. Sketch tooling: the map viewer described in
specs/screens/map-viewer.md replaces it.
"""
import os
import sys

from null_island import validate, world
from simta_render import render_option

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "Null Island seed sketch"
DOWNTOWN_KM = [-2.9, 2.9, -2.8, 3.6]  # x0, x1, y0, y1 of the downtown image, km from City Hall


def main():
    w = world.load(world.find_root(HERE))
    problems = validate.run(w)
    if problems:
        for p in problems:
            print(p)
        sys.exit("the world fails validation; run: null-island validate")
    images = os.path.join(w.root, "docs", "images")
    render_option(w.features(), images, title=TITLE, downtown_km=DOWNTOWN_KM)
    print("images: docs/images/sketch-map.png, docs/images/sketch-map-downtown.png")


if __name__ == "__main__":
    main()
