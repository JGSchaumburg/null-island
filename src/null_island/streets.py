"""The street model: the base map's roads as segments and intersections (specs/world/streets.md).

Derived from `world/map.geojson`, never stored. An intersection is where two or more roads meet within 1 m. A
segment is a road between two consecutive intersections, or between an intersection and the road's end. Ids
come from road slugs, so they stay put when an unrelated feature changes. Every bus route pattern and every
detour path is matched to the segments it runs on and the intersections it crosses, exactly, by geometry.

    from null_island import streets, world
    s = streets.build(world.load())
    s.patterns["route/bus-7/0"].segments      # ('grid-y+4/grid-x+4/grid-x+3', ...)
    s.intersections["grid-x+3--grid-y+4"]     # Intersection(...)

Only exact float operations on the committed coordinates, in a fixed order, so every machine derives the same
ids, order and lengths.
"""
import math
from dataclasses import dataclass, field

from . import geojson

M_PER_DEG = 111_320   # the distance rule (specs/world/format.md#the-distance-rule)
MEET_M = 1            # two roads meet where they come within this of each other
ALONG_M = 2           # a bus path's edge lies along a road when all of it is within this of the road (T3, D16)
STOP_M = 5            # a bus stop lies within this of a road (T4)
EPS = 1e-9


class NotOnStreets(ValueError):
    """A path with an edge that lies along no road."""


@dataclass(frozen=True)
class Road:
    slug: str
    name: str
    highway: str
    coords: tuple          # (lon, lat) in degrees, as committed
    xy: tuple              # the same in metres
    cum: tuple             # metres along the road at each vertex
    closed: bool

    @property
    def length(self):
        return self.cum[-1]


@dataclass(frozen=True)
class Intersection:
    id: str
    roads: tuple           # road slugs, sorted by bytes
    highway: tuple         # one class per road, sorted
    point: tuple           # (lon, lat), rounded to 5 decimals


@dataclass(frozen=True)
class Segment:
    id: str
    road: str
    name: str
    highway: str
    start: str | None      # intersection id at its first point, in the road's coordinate order, or None at a road end
    end: str | None
    length: float          # metres
    coords: tuple          # (lon, lat)


@dataclass(frozen=True)
class Run:
    """A stretch of one segment that a path runs along."""
    segment: str
    forward: bool          # in the road's coordinate order
    start_m: float         # metres along the path
    end_m: float


@dataclass(frozen=True)
class Crossing:
    intersection: str
    at_m: float            # metres along the path


@dataclass(frozen=True)
class Path:
    length: float
    runs: tuple            # Run, in path order
    crossings: tuple       # Crossing, in path order

    @property
    def segments(self):
        return tuple(r.segment for r in self.runs)

    @property
    def intersections(self):
        return tuple(c.intersection for c in self.crossings)

    def mid_trip(self):
        """The crossings strictly inside the path, not at its two ends."""
        return tuple(c for c in self.crossings if MEET_M < c.at_m < self.length - MEET_M)


@dataclass
class Streets:
    roads: dict = field(default_factory=dict)          # slug -> Road, by slug bytes
    intersections: dict = field(default_factory=dict)  # id -> Intersection, by id bytes
    segments: dict = field(default_factory=dict)       # id -> Segment, by id bytes
    patterns: dict = field(default_factory=dict)       # shape id -> Path, for every bus route and direction
    detours: dict = field(default_factory=dict)        # detour record id -> Path of its path, in direction 0
    unmatched: dict = field(default_factory=dict)      # shape id or record id -> why it could not be matched
    cuts: dict = field(default_factory=dict)           # road slug -> [(metres along, intersection id)]

    def match(self, coords):
        """The segments and intersections of a path of (lon, lat) points. Raises NotOnStreets."""
        return _match(self, coords)

    def features(self):
        """Every segment as a LineString and every intersection as a Point, for /world/streets.geojson."""
        out = []
        for i in self.intersections.values():
            out.append({"type": "Feature", "id": f"intersection/{i.id}",
                        "properties": {"id": f"intersection/{i.id}", "roads": [f"road/{r}" for r in i.roads],
                                       "highway": list(i.highway)},
                        "geometry": {"type": "Point", "coordinates": list(i.point)}})
        for s in self.segments.values():
            props = {"id": f"segment/{s.id}", "road": f"road/{s.road}", "name": s.name, "highway": s.highway,
                     "length_m": round(s.length, 1)}
            if s.start:
                props["from"] = f"intersection/{s.start}"
            if s.end:
                props["to"] = f"intersection/{s.end}"
            out.append({"type": "Feature", "id": f"segment/{s.id}", "properties": props,
                        "geometry": {"type": "LineString", "coordinates": [list(c) for c in s.coords]}})
        return out

    def geojson(self):
        return geojson.dumps(self.features())


# ---------------------------------------------------------------- plane geometry, in metres


def _xy(c):
    return (c[0] * M_PER_DEG, c[1] * M_PER_DEG)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _project(p, a, b):
    """(t in [0, 1], distance) of the point of segment ab nearest p."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ll))
    q = (a[0] + t * dx, a[1] + t * dy)
    return t, _dist(p, q)


def _cross(a, b, c, d):
    """The parameters (t, u) where segments ab and cd cross, or None when they do not or are parallel."""
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if den == 0:
        return None
    qp = (c[0] - a[0], c[1] - a[1])
    t = (qp[0] * s[1] - qp[1] * s[0]) / den
    u = (qp[0] * r[1] - qp[1] * r[0]) / den
    if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
        return max(0.0, min(1.0, t)), max(0.0, min(1.0, u))
    return None


def _on_road(road, p):
    """(metres along the road, distance) of the point of the road nearest p. The first nearest wins."""
    best = None
    for i in range(len(road.xy) - 1):
        t, d = _project(p, road.xy[i], road.xy[i + 1])
        s = road.cum[i] + t * (road.cum[i + 1] - road.cum[i])
        if best is None or d < best[1] - EPS:
            best = (s, d)
    return best


def _distance_to_road(road, p):
    return _on_road(road, p)[1]


def _capsule_interval(p, q, a, b, r):
    """The interval of t in [0, 1] where p + t(q - p) is within r of segment ab, or None. It is one interval,
    because the set of points within r of a segment is convex."""
    lo, hi = None, None

    def take(t0, t1):
        nonlocal lo, hi
        t0, t1 = max(0.0, t0), min(1.0, t1)
        if t0 <= t1:
            lo = t0 if lo is None else min(lo, t0)
            hi = t1 if hi is None else max(hi, t1)

    d = (q[0] - p[0], q[1] - p[1])
    # The two discs at a and b.
    for c in (a, b):
        f = (p[0] - c[0], p[1] - c[1])
        A = d[0] * d[0] + d[1] * d[1]
        B = 2 * (f[0] * d[0] + f[1] * d[1])
        C = f[0] * f[0] + f[1] * f[1] - r * r
        if A == 0:
            if C <= 0:
                take(0.0, 1.0)
            continue
        disc = B * B - 4 * A * C
        if disc >= 0:
            sq = math.sqrt(disc)
            take((-B - sq) / (2 * A), (-B + sq) / (2 * A))
    # The rectangle along ab, in ab's own frame: 0 <= along <= |ab|, |across| <= r.
    L = _dist(a, b)
    if L > 0:
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        t0, t1 = 0.0, 1.0
        for start, slope, low, high in (
                ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, d[0] * ux + d[1] * uy, 0.0, L),
                (-(p[0] - a[0]) * uy + (p[1] - a[1]) * ux, -d[0] * uy + d[1] * ux, -r, r)):
            if slope == 0:
                if not (low <= start <= high):
                    t0, t1 = 1.0, 0.0
            else:
                ta, tb = (low - start) / slope, (high - start) / slope
                t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
        take(t0, t1)
    return None if lo is None else (lo, hi)


def edge_along_road(p, q, road, r=ALONG_M):
    """True when every point of segment pq (in metres) is within r of the road."""
    spans = []
    for i in range(len(road.xy) - 1):
        iv = _capsule_interval(p, q, road.xy[i], road.xy[i + 1], r)
        if iv:
            spans.append(iv)
    spans.sort()
    reach = 0.0
    for lo, hi in spans:
        if lo > reach + EPS:
            return False
        reach = max(reach, hi)
    return reach >= 1 - EPS


# ---------------------------------------------------------------- roads


def roads(w):
    """The base map's road features as Roads, by slug bytes. Features that are not a LineString of at least two
    points are left out (F5 and F6 report them)."""
    out = {}
    for f in w.map:
        fid = f.get("id") if isinstance(f, dict) else None
        if not isinstance(fid, str) or not fid.startswith("road/"):
            continue
        g = f.get("geometry") or {}
        coords = g.get("coordinates")
        if g.get("type") != "LineString" or not isinstance(coords, list) or len(coords) < 2:
            continue
        try:
            coords = tuple((float(c[0]), float(c[1])) for c in coords)
        except (TypeError, ValueError, IndexError):
            continue
        xy = tuple(_xy(c) for c in coords)
        cum = [0.0]
        for i in range(len(xy) - 1):
            cum.append(cum[-1] + _dist(xy[i], xy[i + 1]))
        props = f.get("properties") or {}
        slug = fid.split("/", 1)[1]
        out[slug] = Road(slug, str(props.get("name", "")), str(props.get("highway", "")), coords, xy, tuple(cum),
                         coords[0] == coords[-1] and len(coords) > 2)
    return dict(sorted(out.items(), key=lambda kv: kv[0].encode()))


def _bbox(road, pad):
    xs = [p[0] for p in road.xy]
    ys = [p[1] for p in road.xy]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _boxes_meet(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def overlaps(a, b, allowance=MEET_M):
    """The metres of road b that run along road a, within MEET_M of it, edge by edge. More than the allowance
    means the two share more than a point (T1)."""
    total = 0.0
    for i in range(len(b.xy) - 1):
        p, q = b.xy[i], b.xy[i + 1]
        L = _dist(p, q)
        if L == 0:
            continue
        for j in range(len(a.xy) - 1):
            c, d = a.xy[j], a.xy[j + 1]
            # Both ends of a's edge near the line of b's edge, and the two edges parallel: measure the overlap.
            if _line_distance(c, p, q) > MEET_M or _line_distance(d, p, q) > MEET_M:
                continue
            ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
            s0 = (c[0] - p[0]) * ux + (c[1] - p[1]) * uy
            s1 = (d[0] - p[0]) * ux + (d[1] - p[1]) * uy
            lo, hi = max(0.0, min(s0, s1)), min(L, max(s0, s1))
            if hi > lo:
                total += hi - lo
    return total if total > allowance else 0.0


def _line_distance(p, a, b):
    L = _dist(a, b)
    return abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L


def _meetings(a, b):
    """The points (in metres) where roads a and b come within MEET_M of each other, one per place they meet."""
    contacts = []
    for i in range(len(a.xy) - 1):
        p, q = a.xy[i], a.xy[i + 1]
        for j in range(len(b.xy) - 1):
            c, d = b.xy[j], b.xy[j + 1]
            x = _cross(p, q, c, d)
            if x is not None:
                t = x[0]
                contacts.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
                continue
            for v, (s, e) in ((p, (c, d)), (q, (c, d)), (c, (p, q)), (d, (p, q))):
                if _project(v, s, e)[1] <= MEET_M:
                    contacts.append(v)
    # One meeting per cluster of contacts within MEET_M, in a's coordinate order; a vertex of either road wins.
    contacts = sorted(set(contacts), key=lambda pt: (_on_road(a, pt)[0], pt))
    vertices = set(a.xy) | set(b.xy)
    out = []
    for pt in contacts:
        for group in out:
            if any(_dist(pt, g) <= MEET_M for g in group):
                group.append(pt)
                break
        else:
            out.append([pt])
    return [next((g for g in group if g in vertices), group[0]) for group in out]


def _round_point(p):
    return (round(p[0] / M_PER_DEG, 5) + 0.0, round(p[1] / M_PER_DEG, 5) + 0.0)


def build(w):
    """The street model of a world (specs/world/streets.md)."""
    st = Streets(roads=roads(w))
    rs = list(st.roads.values())
    boxes = {r.slug: _bbox(r, MEET_M) for r in rs}
    # Pairwise meetings, then meetings within MEET_M of each other that share a road join into one intersection.
    meets = []
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            if not _boxes_meet(boxes[a.slug], boxes[b.slug]) or overlaps(a, b):
                continue
            for pt in _meetings(a, b):
                meets.append(({a.slug, b.slug}, pt))
    parent = list(range(len(meets)))

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for i in range(len(meets)):
        for j in range(i + 1, len(meets)):
            if meets[i][0] & meets[j][0] and _dist(meets[i][1], meets[j][1]) <= MEET_M:
                parent[find(j)] = find(i)
    groups = {}
    for k, m in enumerate(meets):
        groups.setdefault(find(k), []).append(m)
    places = []
    for members in groups.values():
        slugs = tuple(sorted(set().union(*(m[0] for m in members)), key=str.encode))
        pt = min((m[1] for m in members), key=lambda p: (p[0], p[1]))
        places.append((slugs, pt))
    # Ids: the road slugs joined by "--"; a second meeting of the same roads adds "--2", in the first road's order.
    by_roads = {}
    for slugs, pt in places:
        by_roads.setdefault(slugs, []).append(pt)
    found = {}
    for slugs, pts in by_roads.items():
        first = st.roads[slugs[0]]
        pts.sort(key=lambda p: (_on_road(first, p)[0], p))
        for n, pt in enumerate(pts, start=1):
            iid = "--".join(slugs) + ("" if n == 1 else f"--{n}")
            found[iid] = (slugs, pt)
            hw = tuple(sorted(st.roads[s].highway for s in slugs))
            st.intersections[iid] = Intersection(iid, slugs, hw, _round_point(pt))
    st.intersections = dict(sorted(st.intersections.items(), key=lambda kv: kv[0].encode()))
    # Cut each road at its intersections.
    for r in rs:
        cuts = sorted(((_on_road(r, pt)[0], iid) for iid, (slugs, pt) in found.items() if r.slug in slugs),
                      key=lambda c: (c[0], c[1].encode()))
        st.cuts[r.slug] = cuts
        for seg in _cut(r, cuts, st.intersections):
            st.segments[seg.id] = seg
    st.segments = dict(sorted(st.segments.items(), key=lambda kv: kv[0].encode()))
    _match_world(st, w)
    return st


def _bound(road, iid):
    """What a segment's id calls the intersection at one of its ends: the intersection id without the road."""
    if iid is None:
        return "end"
    parts = iid.split("--")
    suffix = ""
    if parts[-1].isdigit():
        suffix, parts = f"--{parts[-1]}", parts[:-1]
    return "--".join(p for p in parts if p != road) + suffix


def _point_at(road, s):
    """(lon, lat) of the point s metres along the road, rounded to 5 decimals."""
    for i in range(len(road.cum) - 1):
        if s <= road.cum[i + 1] or i == len(road.cum) - 2:
            span = road.cum[i + 1] - road.cum[i]
            t = 0.0 if span == 0 else (s - road.cum[i]) / span
            a, b = road.xy[i], road.xy[i + 1]
            return _round_point((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return road.coords[-1]


def _piece(road, s0, s1, p0, p1):
    """The road's coordinates from s0 to s1 metres along it (s1 may pass the end of a closed road), with the
    given end points."""
    out = [p0]
    L = road.length
    for k in range(1, len(road.cum) - 1):
        s = road.cum[k]
        for loop in ((0.0, L) if road.closed else (0.0,)):
            if s0 + EPS < s + loop < s1 - EPS:
                out.append((s + loop, road.coords[k]))
    if road.closed and s0 + EPS < L < s1 - EPS:
        out.append((L, road.coords[0]))
    pts = [p0] + [c for _, c in sorted(out[1:], key=lambda sc: sc[0])] + [p1]
    return tuple(pts[i] for i in range(len(pts)) if i == 0 or pts[i] != pts[i - 1])


def _cut(road, cuts, intersections):
    L = road.length
    ends = []
    if road.closed:
        if not cuts:
            return [Segment(f"{road.slug}/end/end", road.slug, road.name, road.highway, None, None, L, road.coords)]
        for k, (s, iid) in enumerate(cuts):
            s2, iid2 = cuts[(k + 1) % len(cuts)]
            if k + 1 == len(cuts):
                s2 += L
            ends.append((s, iid, s2, iid2))
    else:
        bounds = [(s, iid) for s, iid in cuts]
        if not bounds or bounds[0][0] > MEET_M:
            bounds.insert(0, (0.0, None))
        if bounds[-1][0] < L - MEET_M:
            bounds.append((L, None))
        for k in range(len(bounds) - 1):
            ends.append((*bounds[k], *bounds[k + 1]))
    out = []
    for s0, i0, s1, i1 in ends:
        p0 = intersections[i0].point if i0 else _point_at(road, s0)
        p1 = intersections[i1].point if i1 else _point_at(road, s1 if s1 <= L else s1 - L)
        sid = f"{road.slug}/{_bound(road.slug, i0)}/{_bound(road.slug, i1)}"
        out.append(Segment(sid, road.slug, road.name, road.highway, i0, i1, s1 - s0, _piece(road, s0, s1, p0, p1)))
    return out


# ---------------------------------------------------------------- matching paths


def road_under(st, p, q):
    """The road a path edge pq (in metres) runs along, or None. When more than one road holds it (a very short
    edge at a corner), the nearest by the edge's middle wins, then the first slug."""
    m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    best = None
    for r in st.roads.values():
        if edge_along_road(p, q, r):
            key = (_distance_to_road(r, m), r.slug.encode())
            if best is None or key < best[0]:
                best = (key, r)
    return None if best is None else best[1]


def _segment_of(st, road, s):
    """The segment of the road that holds the point s metres along it (s strictly inside it)."""
    cuts = st.cuts[road.slug]
    L = road.length
    for seg in (x for x in st.segments.values() if x.road == road.slug):
        s0 = 0.0 if seg.start is None else next(c for c, i in cuts if i == seg.start)
        if seg.start is None and seg.end is None:
            return seg
        s1 = L if seg.end is None else next(c for c, i in cuts if i == seg.end)
        if road.closed and s1 <= s0:
            if s >= s0 or s <= s1:
                return seg
        elif s0 - EPS <= s <= s1 + EPS:
            return seg
    raise NotOnStreets(f"no segment of {road.slug} at {s:.1f} m")


def _match(st, coords):
    pts = [_xy(c) for c in coords]
    runs, crossings = [], []
    at = 0.0
    for k in range(len(pts) - 1):
        p, q = pts[k], pts[k + 1]
        L = _dist(p, q)
        if L == 0:
            continue
        road = road_under(st, p, q)
        if road is None:
            raise NotOnStreets(f"the edge from {coords[k]} to {coords[k + 1]} lies along no road")
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L

        def along(pt):
            return at + max(0.0, min(L, (pt[0] - p[0]) * ux + (pt[1] - p[1]) * uy))

        # Points of the road's intersections on this edge, and the cut points between its segments.
        marks = []
        for _, iid in st.cuts[road.slug]:
            ip = _xy(st.intersections[iid].point)
            if _project(ip, p, q)[1] <= ALONG_M:
                marks.append((along(ip), iid))
        marks.sort(key=lambda m: (m[0], m[1].encode()))
        for m_at, iid in marks:
            if not any(c.intersection == iid and abs(c.at_m - m_at) <= MEET_M for c in crossings):
                crossings.append(Crossing(iid, m_at))
        # The edge's pieces between marks, each on one segment.
        bounds = [at] + [m for m, _ in marks if at + MEET_M < m < at + L - MEET_M] + [at + L]
        for a0, a1 in zip(bounds, bounds[1:]):
            if a1 - a0 <= EPS:
                continue
            mid = (p[0] + ux * ((a0 + a1) / 2 - at), p[1] + uy * ((a0 + a1) / 2 - at))
            s_mid, _ = _on_road(road, mid)
            seg = _segment_of(st, road, s_mid)
            s_a, _ = _on_road(road, (p[0] + ux * (a0 - at), p[1] + uy * (a0 - at)))
            s_b, _ = _on_road(road, (p[0] + ux * (a1 - at), p[1] + uy * (a1 - at)))
            forward = _forward(road, s_a, s_mid, s_b)
            if runs and runs[-1].segment == seg.id and runs[-1].forward == forward and abs(runs[-1].end_m - a0) < EPS:
                runs[-1] = Run(seg.id, forward, runs[-1].start_m, a1)
            else:
                runs.append(Run(seg.id, forward, a0, a1))
        at += L
    crossings.sort(key=lambda c: (c.at_m, c.intersection.encode()))
    return Path(at, tuple(runs), tuple(crossings))


def _forward(road, s_a, s_mid, s_b):
    if not road.closed:
        return s_b >= s_a
    L = road.length
    return (s_mid - s_a) % L < (s_a - s_mid) % L


def _match_world(st, w):
    """Match every bus route pattern and every detour path."""
    geom = {f.get("id"): f.get("geometry") for f in w.alignments if isinstance(f, dict)}
    for r in sorted(w.records("routes"), key=lambda r: str(r.get("id")).encode()):
        g = geom.get(f"route/{r.get('id')}") or {}
        coords = g.get("coordinates")
        if g.get("type") != "LineString" or not coords:
            continue
        loop = coords[0] == coords[-1]
        for direction, cs in ((0, coords),) + (() if loop else ((1, list(reversed(coords))),)):
            sid = f"route/{r['id']}/{direction}"
            try:
                st.patterns[sid] = _match(st, cs)
            except (NotOnStreets, StopIteration) as e:
                st.unmatched[sid] = str(e)
    for rec in sorted(w.records("detours"), key=lambda r: str(r.get("id")).encode()):
        path = rec.get("path")
        if not isinstance(path, list) or len(path) < 2:
            continue
        try:
            st.detours[rec["id"]] = _match(st, [tuple(p) for p in path])
        except (NotOnStreets, StopIteration, TypeError, ValueError) as e:
            st.unmatched[rec["id"]] = str(e)


def nearest_road(st, lon, lat):
    """(distance in metres, road slug) of the road nearest a point."""
    p = _xy((lon, lat))
    return min(((_distance_to_road(r, p), r.slug) for r in st.roads.values()), default=(math.inf, None))
