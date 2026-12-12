"""The Null Island seed sketch (option A, "compact grid") as a config in local km (x east, y north),
City Hall at (0, 0).

Sketch tooling: edit coordinates and names here, then run generate.py. It will be replaced by the real
world build described in specs/.
"""
import math

from shapely.geometry import LineString, Point

from simta_build import blob, circle, ellipse, rect

BUS_COLOURS = ["#8e44ad", "#d35400", "#16a085", "#c0392b", "#2c7bb6", "#7f8c2b", "#b5527a", "#6d4c41"]

SECOND_ISLAND = "Epsilon Isle"
MAIN_ISLAND = "Null Island"
SEA = "Gulf of Origin"


def ray_hit(poly, origin, deg, inset, farthest=False):
    """Point where a ray from origin at bearing deg (math angle) meets poly inset by `inset` km
    (the nearest crossing, or the farthest one with farthest=True)."""
    ring = poly.buffer(-inset).exterior
    ox, oy = origin
    a = math.radians(deg)
    far = LineString([(ox, oy), (ox + 60 * math.cos(a), oy + 60 * math.sin(a))])
    hit = far.intersection(ring)
    pts = [hit] if hit.geom_type == "Point" else list(hit.geoms)
    pick = max if farthest else min
    p = pick(pts, key=lambda q: q.distance(Point(ox, oy)))
    return (round(p.x, 4), round(p.y, 4))


def ell_pt(cx, cy, a, b, rot, t_deg, inset=0.0):
    t = math.radians(t_deg)
    r = math.radians(rot)
    x, y = (a - inset) * math.cos(t), (b - inset) * math.sin(t)
    return (round(cx + x * math.cos(r) - y * math.sin(r), 4), round(cy + x * math.sin(r) + y * math.cos(r), 4))


def S(slug, name, x, y, mode, label=None):
    d = {"slug": slug, "name": name, "x": x, "y": y, "mode": mode}
    if label:
        d["label"] = label
    return d


def D(name, x, y, landuse="residential", place="suburb", lx=None, ly=None):
    d = {"name": name, "x": x, "y": y, "landuse": landuse, "place": place}
    if lx is not None:
        d["lx"], d["ly"] = lx, ly
    return d


def ordinal(n):
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


def option_a():
    main = blob(0.8, 0.8, 4.4, terms=[(0.25, 3, 0.0), (0.15, 5, 1.0)], bumps=[(1.4, 45, 35)])
    eps = (-4.3, -4.15, 1.7, 1.1, 45)
    second = ellipse(*eps, terms=[(0.04, 3, 0.4)])

    stations = [
        S("northing", "Northing", 0.0, 3.2, "subway"),
        S("almanac", "Almanac", 0.0, 2.4, "subway"),
        S("plumb-street", "Plumb Street", 0.0, 1.6, "subway"),
        S("north-meridian", "North Meridian", 0.0, 0.8, "subway"),
        S("city-hall", "City Hall", 0.0, 0.0, "subway"),
        S("south-meridian", "South Meridian", 0.0, -0.8, "subway"),
        S("datum-park", "Datum Park", 0.0, -1.6, "subway"),
        S("southing", "Southing", 0.0, -2.4, "subway"),
        S("westing", "Westing", -2.4, 0.0, "subway"),
        S("longitude", "Longitude", -1.6, 0.0, "subway"),
        S("west-equator", "West Equator", -0.8, 0.0, "subway"),
        S("origin-terminal-subway", "Origin Terminal", 0.8, 0.0, "subway"),
        S("compass-row", "Compass Row", 1.6, 0.0, "subway"),
        S("easting", "Easting", 2.4, 0.0, "subway"),
        S("origin-terminal", "Origin Terminal", 0.8, -0.18, "rail"),
        S("farebox-lane", "Farebox Lane", 2.2, 0.88, "rail"),
        S("transfer-hill", "Transfer Hill", 3.0, 2.0, "rail"),
        S("peak-hour", "Peak Hour", 3.75, 3.25, "rail"),
        S("headway-heights", "Headway Heights", 4.6, 4.6, "rail"),
        S("zero-market", "Zero Market", 0.45, -0.95, "rail"),
        S("bridgehead", "Bridgehead", -1.77, -1.77, "rail"),
        S("epsilon-landing", "Epsilon Landing", -3.65, -3.6, "rail"),
        S("epsilon-point", "Epsilon Point", -5.0, -4.75, "rail"),
    ]
    subway = [
        {"ref": "V", "name": "Vermilion Line", "colour": "#e2492f",
         "path": ["northing", "almanac", "plumb-street", "north-meridian", "city-hall", "south-meridian",
                  "datum-park", "southing"]},
        {"ref": "C", "name": "Cerulean Line", "colour": "#2a7ab9",
         "path": ["westing", "longitude", "west-equator", "city-hall", "origin-terminal-subway", "compass-row",
                  "easting"]},
    ]
    rail = [
        {"ref": "R1", "name": "Headway Line",
         "path": ["origin-terminal", (1.35, 0.2), "farebox-lane", "transfer-hill", "peak-hour", "headway-heights"]},
        {"ref": "R2", "name": "Epsilon Line", "bridge": "Epsilon Bridge",
         "path": ["origin-terminal", (0.78, -0.62), "zero-market", "bridgehead", "epsilon-landing", "epsilon-point"]},
    ]

    nodes = {}
    # Radius Road: ring at 2.45 km round City Hall
    ring = []
    near = {0: ("easting", 0.05, 0.0), 1: ("farebox-lane", 0.06, 0.06), 4: ("almanac", 0.0, 0.05),
            8: ("westing", -0.05, 0.0), 10: ("bridgehead", 0.04, 0.04), 12: ("southing", 0.0, -0.05)}
    for k in range(16):
        a = math.radians(22.5 * k)
        if k in near:
            name = f"rk{k}"
            nodes[name] = ("near",) + near[k]
        else:
            name = f"rk{k}" if k % 2 == 0 else f"_rk{k}"
            nodes[name] = (round(2.45 * math.cos(a), 4), round(2.45 * math.sin(a), 4))
        ring.append(name)
    rk = {int(n.lstrip("_rk")): n for n in ring}
    # Shore Road: rays from City Hall to 0.6 km inside the coast
    sh = {}
    for deg in [0, 22.5, 67.5, 90, 112.5, 135, 157.5, 180, 202.5, 225, 247.5, 270, 292.5, 315, 337.5]:
        nm = f"sh{deg:g}"
        nodes[nm] = ray_hit(main, (0, 0), deg, 0.6)
        sh[deg] = nm
    nodes["hh"] = ("near", "headway-heights", 0.06, -0.06)
    sh[45] = "hh"
    nodes["mn"] = ("near", "northing", 0.06, 0.0)
    nodes["th"] = ("near", "transfer-hill", -0.06, 0.05)
    nodes["ph"] = ("near", "peak-hour", -0.06, 0.05)
    # downtown circulator on the 4th streets
    nodes.update({
        "c_ne": (0.8, 0.8), "c_nw": (-0.8, 0.8), "c_sw": (-0.8, -0.8), "c_se": (0.8, -0.8),
        "c_n": ("near", "north-meridian", 0.06, 0.0), "c_w": ("near", "west-equator", 0.0, 0.06),
        "c_s": ("near", "south-meridian", -0.06, 0.0), "c_e": ("near", "origin-terminal", 0.0, 0.08),
    })
    # Epsilon Isle loop
    nodes["el"] = ("near", "epsilon-landing", 0.05, 0.05)
    nodes["ep"] = ("near", "epsilon-point", 0.05, -0.05)
    nodes["e_n"] = ell_pt(*eps, 95, 0.35)
    nodes["e_s"] = ell_pt(*eps, 265, 0.35)

    shore_loop = [sh[d] for d in [0, 22.5, 45, 67.5, 90, 112.5, 135, 157.5, 180, 202.5, 225, 247.5, 270, 292.5,
                                  315, 337.5]] + [sh[0]]
    roads = [
        {"name": "Radius Road", "highway": "primary", "nodes": ring + [ring[0]]},
        {"name": "Shore Road", "highway": "primary", "nodes": shore_loop},
        {"name": "Meridian Avenue North", "highway": "primary", "nodes": [rk[4], "mn", sh[90]]},
        {"name": "Meridian Avenue South", "highway": "primary", "nodes": [rk[12], sh[270]]},
        {"name": "Equator Street East", "highway": "primary", "nodes": [rk[0], sh[0]]},
        {"name": "Equator Street West", "highway": "primary", "nodes": [rk[8], sh[180]]},
        {"name": "Northeast Boulevard", "highway": "primary", "nodes": [rk[2], "th", "ph", "hh"]},
        {"name": "North 4th Street", "highway": "secondary", "nodes": ["c_nw", "c_n", "c_ne"]},
        {"name": "East 4th Avenue", "highway": "secondary", "nodes": ["c_ne", "c_e", "c_se"]},
        {"name": "South 4th Street", "highway": "secondary", "nodes": ["c_se", "c_s", "c_sw"]},
        {"name": "West 4th Avenue", "highway": "secondary", "nodes": ["c_sw", "c_w", "c_nw"]},
        {"name": "Epsilon Loop Road", "highway": "secondary", "nodes": ["el", "e_n", "ep", "e_s", "el"]},
    ]
    minor = []
    for k in range(-8, 9):
        v = round(0.2 * k, 2)
        if k == 0:
            nx, ny = "Meridian Avenue", "Equator Street"
        else:
            nx = f"{'East' if k > 0 else 'West'} {ordinal(abs(k))} Avenue"
            ny = f"{'North' if k > 0 else 'South'} {ordinal(abs(k))} Street"
        minor.append({"id": f"grid-x{k:+d}", "name": nx, "highway": "residential", "coords": [(v, -1.6), (v, 1.6)]})
        minor.append({"id": f"grid-y{k:+d}", "name": ny, "highway": "residential", "coords": [(-1.6, v), (1.6, v)]})

    bus = [
        {"ref": "1", "name": "Radius Loop", "nodes": ring + [ring[0]]},
        {"ref": "2", "name": "North Shore", "nodes": [rk[4], "mn", sh[90], sh[112.5], sh[135], sh[157.5], sh[180], rk[8]]},
        {"ref": "3", "name": "South Shore", "nodes": [rk[8], sh[180], sh[202.5], sh[225], sh[247.5], sh[270], rk[12]]},
        {"ref": "4", "name": "Eastport", "nodes": [rk[12], sh[270], sh[292.5], sh[315], sh[337.5], sh[0], rk[0]]},
        {"ref": "5", "name": "Heights Shore", "nodes": [rk[0], sh[0], sh[22.5], "hh", sh[67.5], sh[90], "mn", rk[4]]},
        {"ref": "6", "name": "Northeast Boulevard", "nodes": [rk[2], "th", "ph", "hh"]},
        {"ref": "7", "name": "Downtown Circulator",
         "nodes": ["c_ne", "c_n", "c_nw", "c_w", "c_sw", "c_s", "c_se", "c_e", "c_ne"]},
        {"ref": "8", "name": "Epsilon Shuttle", "nodes": ["el", "e_n", "ep", "e_s", "el"]},
    ]
    for i, b in enumerate(bus):
        b["colour"] = BUS_COLOURS[i]

    return {
        "key": "a",
        "title": "Null Island seed sketch",
        "idea": "A round island with a tight 200 m street grid downtown, where two subway lines cross at City Hall "
                "in a plus sign. Two rail lines run from Origin Terminal out to Headway Heights and over a short "
                "bridge to Epsilon Isle, and a ring-road bus ties the four subway ends together.",
        "islands": [{"name": MAIN_ISLAND, "poly": main, "role": "main"},
                    {"name": SECOND_ISLAND, "poly": second, "role": "second"}],
        "lakes": [{"name": "Zero Lake", "poly": ellipse(2.75, -1.55, 0.42, 0.3, 30)}],
        "waters": [{"name": "Epsilon Sound", "water": "strait", "poly": circle(-2.75, -2.75, 1.5),
                    "lx": -2.95, "ly": -2.45}],
        "sea": {"name": SEA, "x": 4.5, "y": -4.6},
        "districts": [
            D("Origin", 0.25, 0.25, "commercial", lx=-0.45, ly=1.25),
            D("Northing", -0.7, 3.6), D("Transfer Hill", 2.3, 2.8), D("Headway Heights", 4.4, 4.9),
            D("Eastport", 3.9, 0.3, "industrial"), D("Southing", 1.0, -2.8),
            D("Bridgehead", -1.9, -2.1, "industrial", lx=-1.55, ly=-2.75), D("Westing", -2.9, 1.0),
            D(SECOND_ISLAND.split()[0], -4.3, -4.15, lx=-4.75, ly=-3.75),
        ],
        "parks": [
            {"name": "Datum Park", "poly": rect(0.15, -2.0, 0.6, -1.45)},
            {"name": "Polaris Park", "poly": circle(-1.0, 3.75, 0.5)},
            {"name": "Headland Park", "poly": circle(5.3, 1.7, 0.55)},
            {"name": "Epsilon Dunes", "poly": circle(-4.55, -4.75, 0.42)},
        ],
        "stations": stations, "subway": subway, "rail": rail,
        "nodes": nodes, "roads": roads, "minor_roads": minor, "bus": bus,
        "downtown": [-2.9, 2.9, -2.8, 3.6],
    }

