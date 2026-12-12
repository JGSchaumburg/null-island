"""Redraw the sketch map images from the world.

    python tools/sketch/render.py

Reads the base map, the alignments and the transit records (see world.py) and writes
docs/images/sketch-map.png and docs/images/sketch-map-downtown.png. Sketch tooling: the map viewer
described in specs/screens/map-viewer.md replaces it.
"""
import os
import sys

from simta_render import render_option
from world import ROOT, load

TITLE = "Null Island seed sketch"
DOWNTOWN_KM = [-2.9, 2.9, -2.8, 3.6]  # x0, x1, y0, y1 of the downtown image, km from City Hall


def main():
    w = load()
    if w.problems:
        for code, msg in w.problems:
            print(f"{code} {msg}")
        sys.exit("world has problems; run tools/sketch/verify.py")
    images = os.path.join(ROOT, "docs", "images")
    render_option(w.features(), images, title=TITLE, downtown_km=DOWNTOWN_KM)
    print("images: docs/images/sketch-map.png, docs/images/sketch-map-downtown.png")


if __name__ == "__main__":
    main()
