"""Check the seed world files and sketch images against the sketch rules. Exit 1 on any failure.

    python tools/sketch/verify.py

Sketch tooling: it covers part of specs/world/validation.md and is replaced by the real validator.
"""
import json
import os
import re
import sys

from PIL import Image
from shapely.geometry import Point, shape
from shapely.ops import unary_union
import shapely

import world_io

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KM = 111.32
ID_RE = re.compile(r"^[a-z]+/[a-z0-9][a-z0-9+-]*$")
FILES = ["world/map.geojson", "world/transit.geojson"]
IMAGES = ["docs/images/sketch-map.png", "docs/images/sketch-map-downtown.png"]


def check():
    fails, notes = [], []
    F = []
    for rel in FILES:
        feats, text = world_io.read(os.path.join(ROOT, rel))
        if world_io.dumps(feats) != text:
            fails.append(f"{rel} is not in canonical line form (one feature per line, sorted, 5 decimals)")
        F += feats
    for f in F:
        f["_g"] = shapely.transform(shape(f["geometry"]), lambda a: a * KM)
    byid = {}
    for f in F:
        if f["id"] in byid:
            fails.append(f"duplicate id {f['id']}")
        byid[f["id"]] = f
        if not ID_RE.match(f["id"]):
            fails.append(f"bad id {f['id']}")
        if f["properties"].get("id") != f["id"]:
            fails.append(f"id mismatch {f['id']}")
        if not f["_g"].is_valid:
            fails.append(f"invalid geometry {f['id']}")
    ch = byid["poi/city-hall"]["geometry"]["coordinates"]
    chs = byid["station/city-hall"]["geometry"]["coordinates"]
    if ch != [0, 0] or chs != [0, 0]:
        fails.append(f"City Hall not at 0,0: {ch} {chs}")
    notes.append(f"City Hall townhall at {ch}, City Hall station at {chs}")

    islands = [f["_g"] for f in F if f["id"].startswith("island/")]
    lakes = [f["_g"] for f in F if f["id"].startswith("water/") and f["properties"]["water"] == "lake"]
    land = unary_union(islands).difference(unary_union(lakes)) if lakes else unary_union(islands)
    for f in F:
        if f["geometry"]["type"] == "Polygon":
            for ring in f["geometry"]["coordinates"]:
                if ring[0] != ring[-1]:
                    fails.append(f"unclosed ring {f['id']}")

    st = [f for f in F if f["id"].startswith("station/")]
    stops = [f for f in F if f["id"].startswith("stop/")]
    lines = [f for f in F if f["id"].startswith("line/")]
    n_sub = sum(f["properties"]["mode"] == "subway" for f in st)
    n_rail = sum(f["properties"]["mode"] == "rail" for f in st)
    if n_sub != 14:
        fails.append(f"subway stations {n_sub}, expected 14")
    off = [f["id"] for f in st + stops if not land.contains(f["_g"])]
    if off:
        fails.append(f"points off land: {off}")
    notes.append(f"subway stations {n_sub}, rail stations {n_rail}, bus stops {len(stops)}; "
                 f"points off land: {len(off)}")
    if not 90 <= len(stops) <= 110:
        fails.append(f"bus stops {len(stops)}, expected about 100")

    bridges = [f["_g"] for f in F if f["id"].startswith("bridge/")]
    bridge_zone = unary_union([b.buffer(0.01) for b in bridges]) if bridges else None
    for b in bridges:
        wet = b.difference(land).length
        if wet <= 0:
            fails.append("bridge does not cross water")
        notes.append(f"bridge {b.length:.2f} km, {wet:.2f} km of it over water")
    rail = [f for f in lines if f["properties"]["mode"] == "rail"]
    buses = [f for f in lines if f["properties"]["mode"] == "bus"]
    if len(rail) != 2:
        fails.append("need two rail lines")
    for r in rail:
        if len(r["properties"]["stops"]) != 5:
            fails.append(f"{r['id']} has {len(r['properties']['stops'])} stations")
    if rail and rail[0]["properties"]["stops"][0] != rail[1]["properties"]["stops"][0]:
        fails.append("rail lines do not share a terminal")
    term = byid[rail[0]["properties"]["stops"][0]]["_g"]
    dsub = min(f["_g"].distance(term) for f in st if f["properties"]["mode"] == "subway")
    notes.append(f"rail terminal {dsub * 1000:.0f} m from nearest subway station")
    if dsub > 0.3:
        fails.append("rail terminal is not a subway transfer")
    if len(buses) != 8:
        fails.append(f"{len(buses)} bus routes, expected 8")
    used = set()
    worst = 0.0
    for ln in lines:
        g = ln["_g"]
        rest = g.difference(land.buffer(0.002))
        if bridge_zone is not None:
            rest = rest.difference(bridge_zone)
        worst = max(worst, rest.length)
        if rest.length > 0.005:
            fails.append(f"{ln['id']} has {rest.length:.3f} km off land outside the bridge")
        for v in g.coords:
            p = Point(v)
            if not land.buffer(0.002).contains(p) and not (bridge_zone and bridge_zone.contains(p)):
                fails.append(f"{ln['id']} vertex off land {v}")
        ids = ln["properties"]["stops"]
        loop = len(ids) > 1 and ids[0] == ids[-1]
        last = -1.0
        for i, s in enumerate(ids):
            if s not in byid:
                fails.append(f"{ln['id']} unknown stop {s}")
                continue
            if byid[s]["_g"].distance(g) > 0.003:
                fails.append(f"{ln['id']} does not pass {s} ({byid[s]['_g'].distance(g) * 1000:.0f} m)")
            d = g.length if (loop and i == len(ids) - 1) else g.project(byid[s]["_g"])
            if d < last:
                fails.append(f"{ln['id']} stop {s} is out of order along the line")
            last = d
            used.add(s)
    unused = [s["id"] for s in stops + st if s["id"] not in used]
    if unused:
        fails.append(f"unused stops {unused}")
    notes.append(f"lines checked {len(lines)}; longest off-land run outside bridges {worst * 1000:.0f} m; "
                 f"all line stops lie on their line within 3 m and in order")
    km = {}
    for ln in lines:
        km[ln["properties"]["mode"]] = km.get(ln["properties"]["mode"], 0) + ln["_g"].length
    notes.append("route km " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(km.items())) +
                 f", all {sum(km.values()):.1f}")
    notes.append(f"ids unique: {len(byid) == len(F)} ({len(F)} features)")
    for rel in IMAGES:
        p = os.path.join(ROOT, rel)
        with Image.open(p) as im:
            im.load()
            notes.append(f"{rel} opens, {im.size[0]} x {im.size[1]} px, {os.path.getsize(p) // 1024} KB")
    return fails, notes


def main():
    fails, notes = check()
    print(f"== seed world: {'PASS' if not fails else 'FAIL'}")
    for n in notes:
        print("  " + n)
    for f in fails:
        print("  FAIL " + f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
