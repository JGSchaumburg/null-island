"""Build the Null Island seed sketch (a GeoJSON FeatureCollection) from the config in simta_options.py.

Configs work in local kilometres (x east, y north) with City Hall at (0, 0).
Output is WGS84 lon/lat, 1 degree = 111.32 km, rounded to 5 decimals.
"""
import math
import re

from shapely.geometry import LineString, MultiPoint, Point, Polygon, mapping
from shapely.geometry.polygon import orient
from shapely.ops import substring, unary_union
import shapely

KM_PER_DEG = 111.32


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ---------- shape helpers (km) ----------

def blob(cx, cy, r, terms=(), bumps=(), n=240):
    """Closed polygon: r(t) = r + sum(a*sin(k*t+p)) + sum(h*exp(-((t-c)/w)^2))."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r
        for a, k, p in terms:
            rr += a * math.sin(k * t + p)
        for h, c, w in bumps:
            c = math.radians(c)
            w = math.radians(w)
            d = (t - c + math.pi) % (2 * math.pi) - math.pi
            rr += h * math.exp(-(d / w) ** 2)
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    return Polygon(pts)


def ellipse(cx, cy, a, b, rot_deg=0.0, terms=(), n=200):
    pts = []
    ro = math.radians(rot_deg)
    for i in range(n):
        t = 2 * math.pi * i / n
        s = 1.0
        for amp, k, p in terms:
            s += amp * math.sin(k * t + p)
        x, y = a * s * math.cos(t), b * s * math.sin(t)
        pts.append((cx + x * math.cos(ro) - y * math.sin(ro), cy + x * math.sin(ro) + y * math.cos(ro)))
    return Polygon(pts)


def rect(x0, y0, x1, y1):
    return Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def circle(x, y, r):
    return Point(x, y).buffer(r, 48)


# ---------- conversion ----------

def ll(x, y):
    return [round(x / KM_PER_DEG, 5), round(y / KM_PER_DEG, 5)]


def geom_ll(g):
    """Shapely km geometry -> GeoJSON dict in rounded lon/lat."""
    m = mapping(shapely.transform(g, lambda a: a / KM_PER_DEG))

    def rnd(c):
        if isinstance(c[0], (int, float)):
            return [round(c[0], 5), round(c[1], 5)]
        return [rnd(x) for x in c]

    return {"type": m["type"], "coordinates": rnd(m["coordinates"])}


def line_ll(pts):
    out = []
    for x, y in pts:
        p = ll(x, y)
        if not out or out[-1] != p:
            out.append(p)
    return {"type": "LineString", "coordinates": out}


def feat(fid, props, geometry):
    return {"type": "Feature", "id": fid, "properties": {"id": fid, **props}, "geometry": geometry}


# ---------- builder ----------

def build(cfg, spacing=None):
    feats = []
    islands = cfg["islands"]
    lakes = cfg.get("lakes", [])
    lake_union = unary_union([l["poly"] for l in lakes]) if lakes else Polygon()
    land = unary_union([i["poly"] for i in islands]).difference(lake_union)

    # islands and coastlines
    for isl in islands:
        poly = orient(isl["poly"], 1.0)
        feats.append(feat(f"island/{slug(isl['name'])}", {"place": "island", "name": isl["name"]}, geom_ll(poly)))
        feats.append(feat(f"coastline/{slug(isl['name'])}", {"natural": "coastline", "name": isl["name"]},
                          line_ll(list(poly.exterior.coords))))

    # districts: per-island Voronoi of seeds, clipped to the island minus lakes
    for isl in islands:
        seeds = [d for d in cfg["districts"] if isl["poly"].contains(Point(d["x"], d["y"]))]
        area = isl["poly"].difference(lake_union)
        if len(seeds) == 1:
            cells = [area]
        else:
            vor = shapely.voronoi_polygons(MultiPoint([(d["x"], d["y"]) for d in seeds]),
                                           extend_to=area.buffer(5))
            cells = []
            for d in seeds:
                p = Point(d["x"], d["y"])
                cell = next(c for c in vor.geoms if c.contains(p))
                cells.append(cell.intersection(area))
        for d, c in zip(seeds, cells):
            if c.geom_type == "MultiPolygon":
                c = max(c.geoms, key=lambda g: g.area)
            props = {"place": d.get("place", "suburb"), "landuse": d["landuse"], "name": d["name"],
                     "label_point": ll(d.get("lx", d["x"]), d.get("ly", d["y"]))}
            feats.append(feat(f"district/{slug(d['name'])}", props, geom_ll(orient(c, 1.0))))

    # water bodies
    for lk in lakes:
        feats.append(feat(f"water/{slug(lk['name'])}", {"natural": "water", "water": "lake", "name": lk["name"]},
                          geom_ll(orient(lk["poly"], 1.0))))
    for w in cfg.get("waters", []):
        poly = w["poly"].difference(unary_union([i["poly"] for i in islands]))
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda g: g.area)
        props = {"natural": "water", "water": w["water"], "name": w["name"]}
        if "lx" in w:
            props["label_point"] = ll(w["lx"], w["ly"])
        feats.append(feat(f"water/{slug(w['name'])}", props, geom_ll(orient(poly, 1.0))))
    sea = cfg["sea"]
    feats.append(feat(f"place/{slug(sea['name'])}", {"place": "sea", "name": sea["name"]}, {"type": "Point", "coordinates": ll(sea["x"], sea["y"])}))

    # parks
    for pk in cfg.get("parks", []):
        poly = pk["poly"].intersection(land)
        feats.append(feat(f"park/{slug(pk['name'])}", {"leisure": "park", "name": pk["name"]}, geom_ll(orient(poly, 1.0))))

    # city hall
    feats.append(feat("poi/city-hall", {"amenity": "townhall", "name": "City Hall", "townhall:type": "city"},
                      {"type": "Point", "coordinates": [0.0, 0.0]}))

    # stations
    st = {}
    for s in cfg["stations"]:
        sid = f"station/{s['slug']}"
        st[s["slug"]] = s
        if s["mode"] == "subway":
            props = {"railway": "station", "public_transport": "station", "station": "subway", "subway": "yes"}
        else:
            props = {"railway": "station", "public_transport": "station", "train": "yes"}
        props.update({"name": s["name"], "mode": s["mode"]})
        if s.get("label"):
            props["label_offset"] = s["label"]
        feats.append(feat(sid, props, {"type": "Point", "coordinates": ll(s["x"], s["y"])}))

    def resolve(p):
        if isinstance(p, str):
            return (st[p]["x"], st[p]["y"])
        return p

    # subway and rail lines
    bridge_geoms = []
    for kind, lines in (("subway", cfg["subway"]), ("rail", cfg["rail"])):
        for ln in lines:
            pts = [resolve(p) for p in ln["path"]]
            stops = [f"station/{p}" for p in ln["path"] if isinstance(p, str)]
            if kind == "subway":
                props = {"type": "route", "route": "subway", "railway": "subway", "mode": "subway",
                         "ref": ln["ref"], "name": ln["name"], "colour": ln["colour"]}
                fid = f"line/subway-{slug(ln['ref'])}"
            else:
                props = {"type": "route", "route": "train", "railway": "rail", "mode": "rail",
                         "ref": ln["ref"], "name": ln["name"], "colour": "#2b2b2b"}
                fid = f"line/rail-{slug(ln['ref'])}"
            props["stops"] = stops
            feats.append(feat(fid, props, line_ll(pts)))
            if ln.get("bridge"):
                g = LineString(pts)
                wet = g.difference(land)
                d0 = min(g.project(Point(c)) for gg in getattr(wet, "geoms", [wet]) for c in gg.coords)
                d1 = max(g.project(Point(c)) for gg in getattr(wet, "geoms", [wet]) for c in gg.coords)
                b = substring(g, max(0, d0 - 0.08), min(g.length, d1 + 0.08))
                bridge_geoms.append(b)
                feats.append(feat(f"bridge/{slug(ln['bridge'])}",
                                  {"railway": "rail", "bridge": "yes", "layer": "1", "name": ln["bridge"],
                                   "carries": fid},
                                  line_ll(list(b.coords))))

    # ---- road network and buses ----
    nodes = {}
    node_label = {}
    for name, v in cfg["nodes"].items():
        if v[0] == "near":
            s = st[v[1]]
            nodes[name] = (s["x"] + v[2], s["y"] + v[3])
            node_label[name] = s["name"] + " Station"
        else:
            nodes[name] = (v[0], v[1])
            if len(v) > 2:
                node_label[name] = v[2]

    edge_road = {}
    for rd in cfg["roads"]:
        for a, b in zip(rd["nodes"], rd["nodes"][1:]):
            edge_road[frozenset((a, b))] = rd["name"]
        feats.append(feat(f"road/{slug(rd['name'])}", {"highway": rd["highway"], "name": rd["name"]},
                          line_ll([nodes[n] for n in rd["nodes"]])))
    for rd in cfg.get("minor_roads", []):
        feats.append(feat(f"road/{rd.get('id', slug(rd['name']))}", {"highway": rd["highway"], "name": rd["name"]},
                          line_ll(rd["coords"])))

    for r in cfg["bus"]:
        for a, b in zip(r["nodes"], r["nodes"][1:]):
            if frozenset((a, b)) not in edge_road:
                raise ValueError(f"bus {r['ref']}: no road between {a} and {b}")

    def district_at(x, y):
        best, bd = None, 1e9
        for d in cfg["districts"]:
            dd = math.hypot(d["x"] - x, d["y"] - y)
            if dd < bd:
                best, bd = d["name"], dd
        return best

    def node_name(n):
        if n in node_label:
            return node_label[n]
        roads = sorted({rn for e, rn in edge_road.items() if n in e})
        x, y = nodes[n]
        if len(roads) >= 2:
            return f"{roads[0]} & {roads[1]}"
        return f"{roads[0]} at {district_at(x, y)}"

    sp = spacing or cfg.get("bus_spacing", 0.45)
    stop_ids = {}       # key -> stop id
    stop_info = {}      # id -> dict
    counter = [0]

    def new_stop(key, x, y, name):
        if key in stop_ids:
            return stop_ids[key]
        counter[0] += 1
        sid = f"stop/bus-{counter[0]:04d}"
        stop_ids[key] = sid
        stop_info[sid] = {"x": x, "y": y, "name": name, "routes": []}
        return sid

    route_stops = []
    for r in cfg["bus"]:
        seq = r["nodes"]
        stops = []
        anchors = [i for i, n in enumerate(seq) if not n.startswith("_")]
        if anchors[0] != 0 or anchors[-1] != len(seq) - 1:
            raise ValueError(f"bus {r['ref']} must start and end at a stop node")
        for ai, (i, j) in enumerate(zip(anchors, anchors[1:])):
            chain = seq[i:j + 1]
            a, b = chain[0], chain[-1]
            if ai == 0:
                stops.append(new_stop(("n", a), *nodes[a], node_name(a)))
            fwd = tuple(chain)
            key = min(fwd, tuple(reversed(fwd)))
            g = LineString([nodes[n] for n in key])
            k = max(0, int(round(g.length / sp)) - 1)
            road = edge_road[frozenset((chain[0], chain[1]))]
            ids = []
            for m in range(1, k + 1):
                p = g.interpolate(g.length * m / (k + 1))
                ids.append(new_stop(("c", key, m), p.x, p.y, f"{road} at {district_at(p.x, p.y)}"))
            if key != fwd:
                ids.reverse()
            stops.extend(ids)
            stops.append(new_stop(("n", b), *nodes[b], node_name(b)))
        route_stops.append(stops)
        for s in set(stops):
            stop_info[s]["routes"].append(r["ref"])

    # dedupe stop names
    seen = {}
    for sid, inf in stop_info.items():
        nm = inf["name"]
        seen[nm] = seen.get(nm, 0) + 1
        if seen[nm] > 1:
            inf["name"] = f"{nm} ({seen[nm]})"
    for sid, inf in stop_info.items():
        feats.append(feat(sid, {"highway": "bus_stop", "public_transport": "platform", "bus": "yes",
                                "name": inf["name"], "route_ref": ";".join(sorted(inf["routes"], key=int))},
                          {"type": "Point", "coordinates": ll(inf["x"], inf["y"])}))
    for r, stops in zip(cfg["bus"], route_stops):
        feats.append(feat(f"line/bus-{r['ref']}",
                          {"type": "route", "route": "bus", "mode": "bus", "ref": r["ref"], "name": r["name"],
                           "colour": r["colour"], "stops": stops},
                          line_ll([nodes[n] for n in r["nodes"]])))

    fc = {"type": "FeatureCollection",
          "properties": {"title": cfg["title"], "downtown_km": cfg["downtown"]},
          "features": feats}
    return fc
