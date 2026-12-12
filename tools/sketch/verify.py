"""Check the world against the sketch rules. Exit 1 on any failure.

    python tools/sketch/verify.py

Reads world/map.geojson, world/alignments.geojson and every gitsheets record under world/
(see world.py). Sketch tooling: it covers part of specs/world/validation.md, names the rule code
of each failure, and is replaced by the real validator.
"""
import os
import re
import sys

from PIL import Image
from shapely.geometry import Point, shape
from shapely.ops import unary_union
import shapely

from world import ROOT, load

KM = 111.32
ID_RE = re.compile(r"^[a-z]+/[a-z0-9][a-z0-9+-]*$")
# The seed's counts (specs/world/transit-network.md#the-seed-network). Not validator rules: this sketch check
# fails on them so an accidental loss of a stop or station is caught while the seed is being converted.
SEED = {"subway stations": 14, "rail stations": 9, "bus stops": 99, "subway lines": 2, "rail lines": 2,
        "bus routes": 8}
IMAGES = ["docs/images/sketch-map.png", "docs/images/sketch-map-downtown.png"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ROUTE_TYPE = {"subway": 1, "rail": 2, "bus": 3}
STATION_TAGS = {"subway": {"railway": "station", "public_transport": "station", "station": "subway", "subway": "yes"},
                "rail": {"railway": "station", "public_transport": "station", "train": "yes"}}
LINE_TAGS = {"subway": {"type": "route", "route": "subway", "railway": "subway"},
             "rail": {"type": "route", "route": "train", "railway": "rail"}}


def secs(hms):
    h, m, s = (int(x) for x in hms.split(":"))
    return h * 3600 + m * 60 + s


def hms(t):
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def check_records(w, fail, notes):
    S = w.sheets
    st = {r["id"]: r for r in S["stations"]}
    sp = {r["id"]: r for r in S["stops"]}
    lines = {r["id"]: r for r in S["lines"]}
    routes = {r["id"]: r for r in S["routes"]}
    for r in S["stations"]:
        if r["tags"] != STATION_TAGS.get(r["mode"]):
            fail("F5", f"station/{r['id']} tags do not match mode {r['mode']}")
    for r in S["lines"]:
        if r["tags"] != LINE_TAGS.get(r["mode"]):
            fail("F5", f"line/{r['id']} tags do not match mode {r['mode']}")
        if r["id"] != f"{r['mode']}-{r['ref'].lower()}":
            fail("N6", f"line/{r['id']} should be {r['mode']}-{r['ref'].lower()}")
    for r in S["routes"]:
        if r["id"] != f"bus-{r['ref'].lower()}":
            fail("N6", f"route/{r['id']} should be bus-{r['ref'].lower()}")
    for group in (S["lines"], S["routes"]):
        refs = [(r.get("mode", "bus"), r["ref"]) for r in group]
        if len(refs) != len(set(refs)):
            fail("N6", "duplicate ref within a mode")
    for sheet, key, field, owners, targets in (("line-stations", "line", "station", lines, st),
                                               ("route-stops", "route", "stop", routes, sp)):
        for path, r in zip(w.paths[sheet], S[sheet]):
            if r[key] not in owners:
                fail("N3", f"{path}: no {key} {r[key]}")
            if r[field] not in targets:
                fail("N3", f"{path}: no {field} {r[field]}")
            elif key == "line" and r[key] in owners and targets[r[field]].get("mode") != owners[r[key]].get("mode"):
                fail("N3", f"{path}: {field} {r[field]} is not a {owners[r[key]]['mode']} station")
        for ident in owners:
            rows = sorted((r for r in S[sheet] if r[key] == ident), key=lambda r: r["sequence"])
            if len(rows) < 2:
                fail("N10", f"{key} {ident} has fewer than two stops")
            elif "run_time_s" in rows[-1]:
                fail("N11", f"{key} {ident}: run_time_s on its last stop")
    # N7: route_ref equals the refs of the routes that list the stop
    serving = {}
    for r in S["route-stops"]:
        if r["route"] in routes:
            serving.setdefault(r["stop"], set()).add(routes[r["route"]]["ref"])
    for r in S["stops"]:
        want = ";".join(sorted(serving.get(r["id"], ()), key=lambda x: (len(x), x)))
        if r["tags"]["route_ref"] != want:
            fail("N7", f"stop/{r['id']} route_ref is {r['tags']['route_ref']!r}, routes say {want!r}")
    # N8, N9
    for mode in ("subway", "rail"):
        names = [r["name"] for r in S["stations"] if r["mode"] == mode]
        if len(names) != len(set(names)):
            fail("N8", f"duplicate {mode} station name")
    names = [r["name"] for r in S["stops"]]
    if len(names) != len(set(names)):
        fail("N9", "duplicate bus stop name")

    # service
    services = {r["id"]: r for r in S["services"]}
    periods = {r["id"]: r for r in S["periods"]}
    modes = {r["id"]: r for r in S["modes"]}
    for m, rt in ROUTE_TYPE.items():
        if m not in modes or modes[m]["route_type"] != rt:
            fail("S5", f"modes/{m} missing or route_type not {rt}")
    for d in DAYS:
        n = sum(bool(s[d]) for s in S["services"])
        if n != 1:
            fail("S4", f"{d} is in {n} services")
    for s in S["services"]:
        if s["start_date"] > s["end_date"]:
            fail("S4", f"services/{s['id']} starts after it ends")
    spans = sorted((secs(p["start"]), secs(p["end"]), p["id"]) for p in S["periods"])
    for a, b, pid in spans:
        if a >= b:
            fail("S3", f"periods/{pid} does not start before it ends")
    for (a1, b1, p1), (a2, b2, p2) in zip(spans, spans[1:]):
        if a2 < b1:
            fail("S3", f"periods {p1} and {p2} overlap")
    runs = {}
    span = {}
    for path, h in zip(w.paths["headways"], S["headways"]):
        if h["service"] not in services or h["period"] not in periods:
            fail("S1", f"{path}: unknown service or period")
            continue
        for k in h.get("overrides", {}):
            if k not in lines and k not in routes:
                fail("S1", f"{path}: override for unknown line or route {k}")
        p = periods[h["period"]]
        for ident, rec in list(lines.items()) + list(routes.items()):
            mode = rec.get("mode", "bus")
            mins = h.get("overrides", {}).get(ident, h.get(mode))
            if mins is None:
                continue
            runs[ident] = True
            a, b = secs(p["start"]), secs(p["end"])
            last = a + ((b - 1 - a) // (mins * 60)) * mins * 60
            key = (h["service"], mode)
            lo, hi = span.get(key, (a, last))
            span[key] = (min(lo, a), max(hi, last))
    for ident in list(lines) + list(routes):
        if ident not in runs:
            fail("S2", f"{ident} never runs")
    for (svc, mode), (a, b) in sorted(span.items()):
        notes.append(f"service {svc} {mode}: first departure {hms(a)}, last {hms(b)}")


def check():
    w = load()
    fails, notes = [], []

    def fail(code, msg):
        fails.append(f"{code} {msg}")

    for code, msg in w.problems:
        fail(code, msg)
    notes.append(f"{w.record_files} record files in {len(w.sheets)} sheets: " +
                 ", ".join(f"{k} {len(v)}" for k, v in w.sheets.items()))
    check_records(w, fail, notes)

    F = w.features()
    for f in F:
        f["_g"] = shapely.transform(shape(f["geometry"]), lambda a: a * KM)
    byid = {}
    for f in F:
        if f["id"] in byid:
            fail("F3", f"duplicate id {f['id']}")
        byid[f["id"]] = f
        if not ID_RE.match(f["id"]):
            fail("F2", f"bad id {f['id']}")
        if f["properties"].get("id") != f["id"]:
            fail("F2", f"id mismatch {f['id']}")
        if not f["_g"].is_valid:
            fail("F7", f"invalid geometry {f['id']}")
    for f in w.alignments:
        kind = f["id"].split("/")[0]
        if kind not in ("line", "route") or f["id"] not in byid:
            fail("N10", f"alignment {f['id']} has no line or route record")
        if set(f["properties"]) != {"id"} or f["geometry"]["type"] != "LineString":
            fail("F5", f"alignment {f['id']} must be a LineString with only an id")
    for kind, recs in (("line", w.sheets["lines"]), ("route", w.sheets["routes"])):
        for r in recs:
            if f"{kind}/{r['id']}" not in {a["id"] for a in w.alignments}:
                fail("N10", f"{kind}/{r['id']} has no alignment")
    for c in [f["geometry"]["coordinates"] for f in F if f["geometry"]["type"] == "Point"]:
        if any(abs(v) > 0.1 or round(v, 5) != v for v in c):
            fail("F6", f"coordinate {c} out of range or over 5 decimals")
    ch = byid["poi/city-hall"]["geometry"]["coordinates"]
    chs = byid["station/city-hall"]["geometry"]["coordinates"]
    if ch != [0, 0] or chs != [0, 0]:
        fail("M1", f"City Hall not at 0,0: {ch} {chs}")
    notes.append(f"City Hall townhall at {ch}, City Hall station at {chs}")

    islands = [f["_g"] for f in F if f["id"].startswith("island/")]
    lakes = [f["_g"] for f in F if f["id"].startswith("water/") and f["properties"]["water"] == "lake"]
    land = unary_union(islands).difference(unary_union(lakes)) if lakes else unary_union(islands)
    for f in F:
        if f["geometry"]["type"] == "Polygon":
            for ring in f["geometry"]["coordinates"]:
                if ring[0] != ring[-1]:
                    fail("F7", f"unclosed ring {f['id']}")

    st = [f for f in F if f["id"].startswith("station/")]
    stops = [f for f in F if f["id"].startswith("stop/")]
    lines = [f for f in F if f["id"].split("/")[0] in ("line", "route")]
    n_sub = sum(f["properties"]["mode"] == "subway" for f in st)
    n_rail = sum(f["properties"]["mode"] == "rail" for f in st)
    off = [f["id"] for f in st + stops if not land.contains(f["_g"])]
    if off:
        fail("N1", f"points off land: {off}")
    notes.append(f"subway stations {n_sub}, rail stations {n_rail}, bus stops {len(stops)}; "
                 f"points off land: {len(off)}")
    got = {"subway stations": n_sub, "rail stations": n_rail, "bus stops": len(stops),
           "subway lines": sum(f["properties"]["mode"] == "subway" for f in lines),
           "rail lines": sum(f["properties"]["mode"] == "rail" for f in lines),
           "bus routes": sum(f["properties"]["mode"] == "bus" for f in lines)}
    for k, v in SEED.items():
        if got[k] != v:
            fail("seed", f"{k} {got[k]}, the seed has {v}")

    bridges = [f for f in F if f["id"].startswith("bridge/")]
    bridge_zone = unary_union([b["_g"].buffer(0.01) for b in bridges]) if bridges else None
    for b in bridges:
        wet = b["_g"].difference(land).length
        if wet <= 0:
            fail("M5", f"{b['id']} does not cross water")
        if b["properties"].get("carries") not in {a["id"] for a in w.alignments}:
            fail("M5", f"{b['id']} carries {b['properties'].get('carries')}, which is not an alignment")
        notes.append(f"{b['id']} {b['_g'].length:.2f} km, {wet:.2f} km of it over water, "
                     f"carries {b['properties'].get('carries')}")
    rail = [f for f in lines if f["properties"]["mode"] == "rail"]
    if rail:
        term = byid[rail[0]["properties"]["stops"][0]]["_g"]
        dsub = min(f["_g"].distance(term) for f in st if f["properties"]["mode"] == "subway")
        notes.append(f"rail terminal {dsub * 1000:.0f} m from nearest subway station")
        if dsub > 0.3:
            fail("N8", "rail terminal is not within 300 m of a subway station")
        if len({r_["properties"]["stops"][0] for r_ in rail}) != 1:
            fail("seed", "rail lines do not share a terminal")
    used = set()
    worst = 0.0
    for ln in lines:
        g = ln["_g"]
        rest = g.difference(land.buffer(0.002))
        if bridge_zone is not None:
            rest = rest.difference(bridge_zone)
        worst = max(worst, rest.length)
        if rest.length > 0.005:
            fail("N2", f"{ln['id']} has {rest.length:.3f} km off land outside the bridge")
        for v in g.coords:
            p = Point(v)
            if not land.buffer(0.002).contains(p) and not (bridge_zone and bridge_zone.contains(p)):
                fail("N2", f"{ln['id']} vertex off land {v}")
        ids = ln["properties"]["stops"]
        loop = len(ids) > 1 and ids[0] == ids[-1]
        if loop and g.coords[0] != g.coords[-1]:
            fail("N4", f"{ln['id']} is a loop but its alignment is not closed")
        last = -1.0
        for i, s in enumerate(ids):
            if s not in byid:
                continue  # reported as N3
            if byid[s]["_g"].distance(g) > 0.003:
                fail("N4", f"{ln['id']} does not pass {s} ({byid[s]['_g'].distance(g) * 1000:.0f} m)")
            d = g.length if (loop and i == len(ids) - 1) else g.project(byid[s]["_g"])
            if d < last:
                fail("N4", f"{ln['id']} stop {s} is out of order along the alignment")
            last = d
            used.add(s)
    unused = [s["id"] for s in stops + st if s["id"] not in used]
    if unused:
        fail("N5", f"unused stops {unused}")
    notes.append(f"lines and routes checked {len(lines)}; longest off-land run outside bridges {worst * 1000:.0f} m; "
                 f"all listed stops lie on their alignment within 3 m and in order")
    km = {}
    for ln in lines:
        km[ln["properties"]["mode"]] = km.get(ln["properties"]["mode"], 0) + ln["_g"].length
    notes.append("route km " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(km.items())) +
                 f", all {sum(km.values()):.1f}")
    notes.append(f"world ids unique: {len(byid) == len(F)} ({len(F)} ids)")
    for rel in IMAGES:
        p = os.path.join(ROOT, rel)
        with Image.open(p) as im:
            im.load()
            notes.append(f"{rel} opens, {im.size[0]} x {im.size[1]} px, {os.path.getsize(p) // 1024} KB")
    return fails, notes


def main():
    fails, notes = check()
    print(f"== world: {'PASS' if not fails else 'FAIL'}")
    for n in notes:
        print("  " + n)
    for f in fails:
        print("  FAIL " + f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
