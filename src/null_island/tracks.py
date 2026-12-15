"""Rail and subway deadheads: each mode's track graph and the paths from a yard to the terminals of its lines
(specs/behaviors/non-revenue.md#the-vehicle-day).

The graph of a mode is its lines' alignments, joined where two of them share a point within 1 m, and each yard's
lead, joined to the line it `joins` at the point of that line nearest the lead's end. A deadhead starts or ends at
the lead's yard end, the end away from the line, and runs the shortest path by length to or from a terminal
station of a line the yard serves. It passes stations without stopping. Its running time is each piece's length
at its speed, the mode's `speed_kmh` on a line and 15 km/h on the lead, plus the yard's `reverse_s` wherever the
path reverses (its heading turns by more than 135 degrees where two pieces meet), summed and rounded half up once
to whole seconds. A pull-in runs the pull-out's path backwards in the same time.

Paths are world data: the same under every profile and seed. Build once per world and keep the result.

    from null_island import tracks, world
    t = tracks.build(world.load("."))
    t.pull_out("depot/bearing-yard", "station/headway-heights").time_s
    t.longest("depot/antipode-yard")     # (D_out, D_in) in seconds
"""
import heapq
import math
from dataclasses import dataclass, field

from shapely.geometry import Point, Polygon

M_PER_DEG = 111_320   # the distance rule (specs/world/format.md#the-distance-rule)
YARD_KMH = 15         # depot track, the lead included
JOIN_M = 1            # two alignments join where they come this near, and a lead ends this near its line
REVERSE_DEG = 135     # a path whose heading turns by more than this where two pieces meet reverses there
UNIT_MODE = {"train": "rail", "subway": "subway"}   # a yard site's `depot` tag -> the mode of its track


def _xy(c):
    return (c[0] * M_PER_DEG, c[1] * M_PER_DEG)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def round_half_up(x):
    return math.floor(x + 0.5)


class _Polyline:
    """An alignment or a track in metres, with distance along it."""

    def __init__(self, coords):
        self.coords = [tuple(c) for c in coords]
        self.xy = [_xy(c) for c in self.coords]
        self.s = [0.0]
        for a, b in zip(self.xy, self.xy[1:]):
            self.s.append(self.s[-1] + _dist(a, b))

    @property
    def length(self):
        return self.s[-1]

    def project(self, p):
        """(distance along, distance off) of the point of the line nearest p, a point in metres."""
        best = None
        for i, (a, b) in enumerate(zip(self.xy, self.xy[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ll))
            off = _dist(p, (a[0] + t * dx, a[1] + t * dy))
            if best is None or off < best[1]:
                best = (self.s[i] + t * (self.s[i + 1] - self.s[i]), off)
        return best

    def point(self, s):
        """(lon, lat) at distance s along the line."""
        for i in range(len(self.s) - 1):
            if s <= self.s[i + 1] or i == len(self.s) - 2:
                seg = self.s[i + 1] - self.s[i]
                t = 0.0 if seg == 0 else min(1.0, max(0.0, (s - self.s[i]) / seg))
                a, b = self.coords[i], self.coords[i + 1]
                return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))

    def between(self, s0, s1):
        """The coordinates from distance s0 to s1 along the line, in that order."""
        lo, hi = min(s0, s1), max(s0, s1)
        inner = [c for c, s in zip(self.coords, self.s) if lo < s < hi]
        out = [self.point(lo)] + inner + [self.point(hi)]
        return tuple(out if s0 <= s1 else reversed(out))


@dataclass(frozen=True)
class Piece:
    """A stretch of one track, in the direction of travel."""
    track: str          # line/<id> for a line's alignment, track/<id> for a lead
    coords: tuple       # ((lon, lat), ...) in travel order
    length_m: float
    speed_kmh: float

    @property
    def running_s(self):
        return self.length_m / (self.speed_kmh / 3.6)


@dataclass(frozen=True)
class Deadhead:
    """A pull-out from a yard to a terminal station, or a pull-in from it."""
    depot: str          # depot/<slug>
    kind: str           # pull-out or pull-in
    station: str        # station/<id>, the terminal
    pieces: tuple       # Piece, in travel order
    at: tuple           # (station/<id>, pieces before it) for each station the path passes or ends at
    reverse_s: int = 0  # the yard's change-of-ends time, taken at each reversal

    @property
    def stations(self):
        """(station/<id>, metres from the start) for each station the path passes or ends at, in order."""
        return tuple((sid, math.fsum(p.length_m for p in self.pieces[:k])) for sid, k in self.at)

    @property
    def length_m(self):
        return math.fsum(p.length_m for p in self.pieces)

    @property
    def lead_m(self):
        return math.fsum(p.length_m for p in self.pieces if p.track.startswith("track/"))

    @property
    def reversals(self):
        """The index of each piece at whose start the path reverses: its heading turns by more than REVERSE_DEG
        degrees from the end of the piece before. The train stands there for reverse_s while the driver changes
        ends."""
        out = []
        for k in range(1, len(self.pieces)):
            a, b = _heading(self.pieces[k - 1].coords, True), _heading(self.pieces[k].coords, False)
            if a is not None and b is not None and abs((b - a + 180) % 360 - 180) > REVERSE_DEG:
                out.append(k)
        return tuple(out)

    @property
    def time_s(self):
        """The planned running time in whole seconds, rounded half up once: the pieces at their speeds and the
        change of ends at each reversal. An exact sum, so a pull-in, the same pieces in the other order, takes the
        same time."""
        return round_half_up(math.fsum([p.running_s for p in self.pieces] + [self.reverse_s] * len(self.reversals)))

    @property
    def coords(self):
        out = []
        for p in self.pieces:
            out.extend(p.coords if not out else p.coords[1:])
        return tuple(out)

    def reverse(self):
        pieces = tuple(Piece(p.track, tuple(reversed(p.coords)), p.length_m, p.speed_kmh)
                       for p in reversed(self.pieces))
        n = len(self.pieces)
        return Deadhead(self.depot, "pull-in" if self.kind == "pull-out" else "pull-out", self.station, pieces,
                        tuple((sid, n - k) for sid, k in reversed(self.at)), self.reverse_s)


def _heading(coords, end):
    """Degrees clockwise from north of a piece at its end (end) or its start, or None for a piece of no length."""
    pts = [_xy(c) for c in (reversed(coords) if end else coords)]
    for q in pts[1:]:
        if q != pts[0]:
            a, b = (q, pts[0]) if end else (pts[0], q)
            return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360
    return None


@dataclass
class Tracks:
    deadheads: dict     # (depot id, station id) -> the pull-out Deadhead
    nets: dict = field(default=None, compare=False, repr=False)   # depot id -> (_Graph, {station: node},
                                                                  # {node: station}, reverse_s)

    def pull_out(self, depot, station):
        return self.deadheads[(depot, station)]

    def between(self, depot, a, b):
        """A reposition: the shortest path over a yard's track graph from the terminal station a to the terminal
        station b, by the rule of a yard's path, or None when no track joins them. kind is "reposition"."""
        net = (self.nets or {}).get(depot)
        if net is None or a not in net[1] or b not in net[1]:
            return None
        g, terms, names, reverse_s = net
        got = g.shortest(terms[a]).get(terms[b])
        if got is None:
            return None
        passed = [(a, 0)] + [(names[n], k) for k, (_, n) in enumerate(got[2], 1) if n in names]
        return Deadhead(depot, "reposition", b, tuple(p for p, _ in got[2]), tuple(passed), reverse_s)

    def pull_in(self, depot, station):
        return self.deadheads[(depot, station)].reverse()

    def of(self, depot):
        """A yard's pull-outs, by terminal station id bytes."""
        return [d for (dep, _), d in sorted(self.deadheads.items(), key=lambda kv: kv[0][1].encode())
                if dep == depot]

    def longest(self, depot):
        """(D_out, D_in): the running times in seconds of a yard's longest pull-out and pull-in, 0 for none."""
        times = [d.time_s for d in self.of(depot)]
        m = max(times, default=0)
        return m, m


class _Graph:
    """Nodes are (track id, distance along it) cut points, merged where lines join. Edges are pieces."""

    def __init__(self):
        self.parent = {}
        self.edges = {}     # node -> [(other node, Piece)]

    def node(self, n):
        self.parent.setdefault(n, n)
        while self.parent[n] != n:
            self.parent[n] = self.parent[self.parent[n]]
            n = self.parent[n]
        return n

    def merge(self, a, b):
        a, b = self.node(a), self.node(b)
        if a != b:
            lo, hi = sorted((a, b), key=_node_key)
            self.parent[hi] = lo

    def add(self, a, b, piece):
        """An edge both ways. Call after every merge."""
        a, b = self.node(a), self.node(b)
        back = Piece(piece.track, tuple(reversed(piece.coords)), piece.length_m, piece.speed_kmh)
        self.edges.setdefault(a, []).append((b, piece))
        self.edges.setdefault(b, []).append((a, back))

    def shortest(self, start):
        """node -> (length, tie key, [(Piece, node reached)]) of the shortest path from start: by length, then by
        the bytes of its list of track ids."""
        start = self.node(start)
        best = {start: (0.0, b"", [])}
        heap = [(0.0, b"", _node_key(start), start)]
        done = set()
        while heap:
            length, key, _, n = heapq.heappop(heap)
            if n in done:
                continue
            done.add(n)
            for m, piece in self.edges.get(n, []):
                if m in done:
                    continue
                cand = (length + piece.length_m, key + piece.track.encode() + b"\x00")
                if m not in best or cand < best[m][:2]:
                    best[m] = (*cand, best[n][2] + [(piece, m)])
                    heapq.heappush(heap, (*cand, _node_key(m), m))
        return best


def _node_key(n):
    return (n[0].encode(), n[1])


def build(w):
    """The rail and subway deadheads of a world that passes the validator: every yard's pull-out to each terminal
    station of each line it serves. A terminal it cannot reach has no deadhead, and rule M21 says why."""
    modes = {r["id"]: r for r in w.records("modes")}
    lines = {r["id"]: r for r in w.records("lines")}
    stations = {r["id"]: r for r in w.records("stations")}
    geo = {f["id"]: f for f in w.alignments}
    sites = {f["id"]: f for f in w.map if f.get("id", "").startswith("depot/")}
    leads = [f for f in w.map if f.get("id", "").startswith("track/") and (f.get("properties") or {}).get("joins")]
    out, nets = {}, {}
    for r in sorted(w.records("depots"), key=lambda r: r["id"].encode()):
        wid = f"depot/{r['id']}"
        mode = UNIT_MODE.get(((sites.get(wid) or {}).get("properties") or {}).get("depot"))
        if mode is None:
            continue
        paths, nets[wid] = _yard(w, wid, r, mode, modes, lines, stations, geo, leads)
        out.update(paths)
    return Tracks(out, nets)


def _yard(w, wid, record, mode, modes, lines, stations, geo, leads):
    speed = modes[mode]["speed_kmh"]
    mine = {f"line/{i}": _Polyline(geo[f"line/{i}"]["geometry"]["coordinates"])
            for i, r in sorted(lines.items()) if r.get("mode") == mode and f"line/{i}" in geo}
    cuts = {a: {0.0, pl.length} | set(pl.s) for a, pl in mine.items()}
    joins = []
    # Lines join where two of them share a point.
    names = sorted(mine, key=str.encode)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for k, p in enumerate(mine[a].xy):
                s_b, off = mine[b].project(p)
                if off <= JOIN_M:
                    cuts[a].add(mine[a].s[k])
                    cuts[b].add(s_b)
                    joins.append(((a, mine[a].s[k]), (b, s_b)))
            for k, p in enumerate(mine[b].xy):
                s_a, off = mine[a].project(p)
                if off <= JOIN_M:
                    cuts[a].add(s_a)
                    cuts[b].add(mine[b].s[k])
                    joins.append(((a, s_a), (b, mine[b].s[k])))
    # Every station on a line is a cut, so a path can end at a terminal and name what it passes.
    at = {}   # (line id, s) -> station/<id>
    serves = [f"line/{s}" for s in record["serves"] if f"line/{s}" in mine]
    terminals = {}
    for lid in mine:
        ids = w.stop_list("line-stations", "line", lid.partition("/")[2])
        for sid in ids:
            st = stations.get(sid)
            if st is None:
                continue
            s, off = mine[lid].project(_xy((st["lon"], st["lat"])))
            cuts[lid].add(s)
            at[(lid, s)] = f"station/{sid}"
        if lid in serves and ids:
            for sid in dict.fromkeys((ids[0], ids[-1])):
                if sid in stations:
                    st = stations[sid]
                    terminals.setdefault(f"station/{sid}", (lid, mine[lid].project(_xy((st["lon"], st["lat"])))[0]))
    # The yard's leads, each joined at the point of its line nearest its line end.
    found = []
    for f in leads:
        props = f["properties"]
        if props.get("joins") not in mine or props.get("railway") != mode:
            continue
        lead = _Polyline(f["geometry"]["coordinates"])
        line = mine[props["joins"]]
        ends = [line.project(lead.xy[0]), line.project(lead.xy[-1])]
        j = 0 if ends[0][1] <= ends[1][1] else 1
        if ends[j][1] > JOIN_M or not _in_yard(w, wid, lead.coords[-1 if j == 0 else 0]):
            continue
        cuts[props["joins"]].add(ends[j][0])
        coords = tuple(lead.coords if j == 1 else reversed(lead.coords))
        found.append(((f["id"], 0.0), (props["joins"], ends[j][0]), Piece(f["id"], coords, lead.length, YARD_KMH)))
    g = _Graph()
    for a, b in joins:
        g.merge(a, b)
    for yard_end, join, piece in found:
        g.add(yard_end, join, piece)
    for lid, pl in mine.items():
        cs = sorted(cuts[lid])
        for s0, s1 in zip(cs, cs[1:]):
            if s1 > s0:
                g.add((lid, s0), (lid, s1), Piece(lid, pl.between(s0, s1), s1 - s0, speed))
    names_at = {g.node(n): sid for n, sid in sorted(at.items(), key=lambda kv: _node_key(kv[0]))}
    out = {}
    for yard_end, _, _ in sorted(found, key=lambda x: _node_key(x[0])):
        best = g.shortest(yard_end)
        for sid, (lid, s) in sorted(terminals.items(), key=lambda kv: kv[0].encode()):
            got = best.get(g.node((lid, s)))
            if got is None:
                continue
            pieces = tuple(p for p, _ in got[2])
            if (wid, sid) in out and out[(wid, sid)].length_m <= got[0]:
                continue
            passed = [(names_at[g.node(yard_end)], 0)] if g.node(yard_end) in names_at else []
            for k, (_, n) in enumerate(got[2], 1):
                if n in names_at:
                    passed.append((names_at[n], k))
            out[(wid, sid)] = Deadhead(wid, "pull-out", sid, pieces, tuple(passed), record.get("reverse_s", 0))
    return out, (g, {sid: g.node(n) for sid, n in terminals_at(terminals)}, names_at, record.get("reverse_s", 0))


def terminals_at(terminals):
    """(station id, graph node) of each terminal station, by id bytes."""
    return [(sid, (lid, s)) for sid, (lid, s) in sorted(terminals.items(), key=lambda kv: kv[0].encode())]


def _in_yard(w, wid, c):
    """Whether a point (lon, lat) lies inside a depot site, within 1 m."""
    site = next(f for f in w.map if f.get("id") == wid)
    ring = site["geometry"]["coordinates"][0]
    poly = Polygon([_xy(p) for p in ring])
    return poly.buffer(JOIN_M).covers(Point(_xy(c)))
