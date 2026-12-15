"""Bus deadhead paths and their planned running times (specs/behaviors/non-revenue.md#the-vehicle-day).

A bus deadhead runs on the street model: the shortest path by length over segments from the point on its road
nearest a garage's gate to the point on its road nearest a stop, or the reverse. It may turn at any intersection
and run a segment either way. Lengths are compared in whole millimetres, each piece rounded half up, so two paths
the same on paper are equal; of two equal paths the one whose list of segment ids is first by bytes wins. A
garage with two gates uses the gate whose path is shorter, then the first gate id by bytes.

Its planned running time runs each piece at its segment's typical speed for the period of the deadhead, plus the
expected wait at each signal it crosses mid-path, rounded half up once. It never draws: a profile's factors act
on it in the vehicle day (plan vehicle-day).

    from null_island import deadheads, world
    d = deadheads.build(world.load())
    out = d.pull_out("depot/waypoint-garage", "stop/bus-0014")   # Westing Station
    out.path.length, out.path.segments, d.running_time(out, "weekday", "am-peak")
"""
import heapq
import math
from dataclasses import dataclass, field

from shapely.geometry import Point, shape

from . import streets as streets_
from . import traffic as traffic_

GATE_ON_OUTLINE_M = 1   # a gate lies on its depot's outline (M16), within this of it


def _mm(metres):
    """Whole millimetres, rounded half up: how path lengths are compared."""
    return math.floor(metres * 1000 + 0.5)


@dataclass(frozen=True)
class Place:
    """Where a deadhead joins or leaves the streets: the point on a road nearest a gate or a stop."""
    ident: str            # gate/<slug> or stop/<id>
    lonlat: tuple         # the gate or stop itself
    road: str             # the road nearest it
    at: float             # metres along that road
    point: tuple          # (lon, lat) of the point on the road
    offset: float         # metres from the gate or stop to that point


@dataclass(frozen=True)
class Step:
    """One piece of a deadhead: all or part of one segment."""
    segment: str
    forward: bool         # in the road's coordinate order
    length: float         # metres
    reaches: str | None   # the intersection at its far end, or None at the path's last point
    s_from: float = 0.0   # metres along the road where it starts, and where it ends: s_to - s_from is
    s_to: float = 0.0     # +length forward and -length against the road's coordinates


@dataclass(frozen=True)
class Deadhead:
    kind: str             # pull-out or pull-in
    depot: str            # depot/<slug>
    gate: str             # gate/<slug>
    stop: str             # stop/<id>
    start: Place
    end: Place
    steps: tuple          # Step, in path order
    path: streets_.Path   # runs and crossings, as for a bus route pattern
    coords: tuple         # (lon, lat), in path order

    @property
    def length(self):
        return self.path.length


@dataclass
class Deadheads:
    st: streets_.Streets
    traffic: traffic_.Traffic
    periods: list                                   # (start s, end s, id), by start
    gates: dict = field(default_factory=dict)       # bus depot id -> [(gate id, (lon, lat))], by gate id
    terminals: dict = field(default_factory=dict)   # bus depot id -> [stop id], by bytes
    stops: dict = field(default_factory=dict)       # stop id -> (lon, lat)
    _spans: dict = field(default_factory=dict)      # segment id -> (road slug, s0, s1), s1 past L on a loop
    _adj: dict = field(default_factory=dict)        # intersection -> [(segment id, forward, other end)]
    _cache: dict = field(default_factory=dict)

    # -- places

    def place(self, ident, lonlat):
        """The point on the road nearest a gate or stop."""
        p = streets_._xy(lonlat)
        best = None
        for r in self.st.roads.values():
            s, d = streets_._on_road(r, p)
            if best is None or (d, r.slug.encode()) < (best[2], best[0].encode()):
                best = (r.slug, s, d)
        slug, s, d = best
        return Place(ident, tuple(lonlat), slug, s, streets_._point_at(self.st.roads[slug], s), d)

    def _segment_at(self, place):
        """(segment id, position along the segment in road metres) of a place."""
        road = self.st.roads[place.road]
        seg = streets_._segment_of(self.st, road, place.at)
        _, s0, s1 = self._spans[seg.id]
        s = place.at
        if road.closed and s < s0 - streets_.EPS:
            s += road.length
        return seg.id, min(max(s, s0), s1)

    # -- paths

    def between(self, a, b, toward=False):
        """(steps, coords) of the shortest path from Place a to Place b by the rule above, or None when no road
        joins them. The search runs out from a, or with toward from b back to a, and is kept for the next call:
        either way gives the same path, since both find the least (length, segment ids) over every path."""
        key = ("path", a, b)
        if key not in self._cache:
            self._cache[key] = self._shortest(a, b, toward)
        return self._cache[key]

    def _ends(self, place):
        """(segment id, position, segment start, segment end) of a place, in road metres."""
        sid, s = self._segment_at(place)
        _, s0, s1 = self._spans[sid]
        return sid, s, s0, s1

    def _tree(self, place, toward):
        """intersection -> (mm, segment ids as bytes, steps) of the least path from a place to every intersection
        it reaches, or with toward from every intersection to the place. Comparing (length, ids) is kept by adding
        the same segments at either end of two paths, so the search may grow from either end."""
        key = ("tree", place, toward)
        if key in self._cache:
            return self._cache[key]
        sid, s, s0, s1 = self._ends(place)
        seg = self.st.segments[sid]
        heap, done, n = [], {}, 0   # n: the order pushed, so equal entries never compare their steps
        for node, length, far in ((seg.start, s - s0, s0), (seg.end, s1 - s, s1)):
            if node is None:
                continue
            if toward:
                step = _step(sid, far < s, length, None, far, s)
            else:
                step = _step(sid, far > s, length, node, s, far)
            n += 1
            heapq.heappush(heap, (_mm(length), _ids(sid, length), node, n, (step,)))
        while heap:
            mm, ids, node, _, steps = heapq.heappop(heap)
            if node in done:
                continue
            done[node] = (mm, ids, steps)
            for nid, fwd, other in self._adj.get(node, ()):
                if other in done:
                    continue
                _, n0, n1 = self._spans[nid]
                n_len = n1 - n0
                if toward:   # from other to node, then on to the place
                    step = Step(nid, not fwd, n_len, node, *((n1, n0) if fwd else (n0, n1)))
                    n += 1
                    heapq.heappush(heap, (mm + _mm(n_len), (nid.encode(),) + ids, other, n, (step,) + steps))
                else:
                    step = Step(nid, fwd, n_len, other, *((n0, n1) if fwd else (n1, n0)))
                    n += 1
                    heapq.heappush(heap, (mm + _mm(n_len), ids + (nid.encode(),), other, n, steps + (step,)))
        self._cache[key] = done
        return done

    def _shortest(self, a, b, toward):
        seg_a, sa, a0, a1 = self._ends(a)
        seg_b, sb, b0, b1 = self._ends(b)
        sega, segb = self.st.segments[seg_a], self.st.segments[seg_b]
        best = []   # (mm, ids as bytes, steps)
        # On the same segment: straight along it, and for a loop with no intersection, either way round.
        if seg_a == seg_b:
            d = sb - sa
            best.append((_mm(abs(d)), _ids(seg_a, abs(d)), (_step(seg_a, d >= 0, abs(d), None, sa, sb),)))
            road = self.st.roads[sega.road]
            if sega.start is None and sega.end is None and road.closed:
                other = sb - road.length if d >= 0 else sb + road.length
                best.append((_mm(road.length - abs(d)), (seg_a.encode(),),
                             (Step(seg_a, d < 0, road.length - abs(d), None, sa, other),)))
        if toward:   # out of a's segment to one of its ends, then the tree back to b
            tree = self._tree(b, True)
            for node, length, far in ((sega.start, sa - a0, a0), (sega.end, a1 - sa, a1)):
                if node is not None and node in tree:
                    mm, ids, steps = tree[node]
                    best.append((_mm(length) + mm, _ids(seg_a, length) + ids,
                                 (_step(seg_a, far > sa, length, node, sa, far),) + steps))
        else:        # the tree out from a, then into b's segment from one of its ends
            tree = self._tree(a, False)
            for node, length, far in ((segb.start, sb - b0, b0), (segb.end, b1 - sb, b1)):
                if node is not None and node in tree:
                    mm, ids, steps = tree[node]
                    best.append((mm + _mm(length), ids + _ids(seg_b, length),
                                 steps + (_step(seg_b, sb > far, length, None, far, sb),)))
        if not best:
            return None
        _, _, steps = min(best, key=lambda c: (c[0], c[1]))   # the first of equal candidates, in the order above
        return steps, self._coords(a, b, steps)

    def _coords(self, a, b, steps):
        """The path's points, from a's point on its road to b's."""
        out = [a.point]
        for step in steps:
            road = self.st.roads[self._spans[step.segment][0]]
            p0 = out[-1]
            p1 = b.point if step.reaches is None else self.st.intersections[step.reaches].point
            lo, hi = sorted((step.s_from, step.s_to))
            shift = road.length if lo < 0 else (-road.length if lo >= road.length else 0.0)
            if step.s_to >= step.s_from:
                piece = streets_._piece(road, lo + shift, hi + shift, p0, p1)
            else:
                piece = tuple(reversed(streets_._piece(road, lo + shift, hi + shift, p1, p0)))
            out.extend(piece[1:])
        return tuple(pt for i, pt in enumerate(out) if i == 0 or pt != out[i - 1])

    def _deadhead(self, kind, depot, gate, stop):
        g = dict(self.gates[depot])[gate]
        gp, sp = self.place(gate, g), self.place(stop, self.stops[stop])
        a, b = (gp, sp) if kind == "pull-out" else (sp, gp)
        got = self.between(a, b, toward=kind == "pull-in")   # one search per gate serves every stop
        if got is None:
            return None
        steps, coords = got
        return Deadhead(kind, depot, gate, stop, a, b, steps, _path(steps), coords)

    def _best(self, kind, depot, stop):
        key = (kind, depot, stop)
        if key not in self._cache:
            got = [d for gate, _ in self.gates.get(depot, ())
                   if (d := self._deadhead(kind, depot, gate, stop)) is not None]
            self._cache[key] = min(got, key=lambda d: (_mm(d.length), d.gate.encode()), default=None)
        return self._cache[key]

    def pull_out(self, depot, stop):
        """The Deadhead from a bus depot to a stop, by the gate whose path is shortest, or None when no road joins
        them."""
        return self._best("pull-out", depot, stop)

    def pull_in(self, depot, stop):
        """The Deadhead from a stop back to a bus depot, by the gate whose path is shortest, or None."""
        return self._best("pull-in", depot, stop)

    def reposition(self, a, b):
        """The Deadhead from the stop a to the stop b, between two trips (plan vehicle-day), or None when no road
        joins them. It has no depot and no gate."""
        key = ("reposition", a, b)
        if key not in self._cache:
            pa, pb = self.place(a, self.stops[a]), self.place(b, self.stops[b])
            got = self.between(pa, pb)
            self._cache[key] = None if got is None else Deadhead("reposition", "", "", b, pa, pb, got[0],
                                                                  _path(got[0]), got[1])
        return self._cache[key]

    # -- running times

    def period_at(self, t):
        """The period that holds a moment, seconds from the service date's midnight. Before the first period, the
        first; after the last, the last; in a gap between two, the one before it."""
        if not self.periods:
            return None
        held = [p for a, b, p in self.periods if a <= t]
        return held[-1] if held else self.periods[0][2]

    def seconds(self, deadhead, service, period):
        """The exact planned running time of a deadhead in a service and period, before rounding."""
        total = 0.0
        for run in deadhead.path.runs:
            sp = self.traffic.speed(run.segment, service, period)
            if sp is None:
                raise ValueError(f"segment {run.segment} has no typical speed (rule T5)")
            total += (run.end_m - run.start_m) / (sp.kmh / 3.6)
        for c in deadhead.path.mid_trip():
            total += expected_wait(self.traffic.signal(c.intersection, service, period))
        return total

    def running_time(self, deadhead, service, period):
        """The planned running time in whole seconds, rounded half up once."""
        return math.floor(self.seconds(deadhead, service, period) + 0.5)

    def pull_out_time(self, depot, stop, service, arrival):
        """D_out of a pull-out that reaches a stop at `arrival` (d_1 - pull_out_s). A pull-out is timed back from
        its arrival, so its period is the one that holds its arrival."""
        d = self.pull_out(depot, stop)
        return None if d is None else self.running_time(d, service, self.period_at(arrival))

    def pull_in_time(self, depot, stop, service, departure):
        """D_in of a pull-in that leaves a stop at `departure` (a_n): its period holds its departure."""
        d = self.pull_in(depot, stop)
        return None if d is None else self.running_time(d, service, self.period_at(departure))

    def longest(self, depot, services=None):
        """(D_out, D_in): a bus depot's longest pull-out and pull-in in whole seconds, over every terminal it
        serves, every service and every period. 0 where it has none."""
        services = services if services is not None else [s["id"] for s in self.traffic.services]
        periods = [p for _, _, p in self.periods]
        out = inn = 0
        for stop in self.terminals.get(depot, ()):
            for kind, fn in (("pull-out", self.pull_out), ("pull-in", self.pull_in)):
                d = fn(depot, stop)
                if d is None:
                    continue
                t = max(self.running_time(d, s, p) for s in services for p in periods)
                if kind == "pull-out":
                    out = max(out, t)
                else:
                    inn = max(inn, t)
        return out, inn


def _ids(sid, length):
    """A piece's part of a path's list of segment ids: none for a piece of no length, where a stop or a gate's
    point lies on an intersection and so at the end of two segments."""
    return () if length <= streets_.EPS else (sid.encode(),)


def _step(sid, forward, length, reaches, s_from, s_to):
    return Step(sid, forward or length <= streets_.EPS, length, reaches, s_from, s_to)


def expected_wait(signal):
    """A signal's expected wait in seconds: its frequency times its mean duration. A fixed cycle is red for the
    first frequency x cycle seconds of each cycle, so a bus arriving at any moment is held with that frequency
    for half the red on average."""
    if signal is None:
        return 0.0
    f = float(signal.frequency)
    if signal.cycle is not None:
        return f * (f * signal.cycle) / 2
    return f * (signal.low + signal.high) / 2


def _path(steps):
    """The streets.Path of a deadhead's steps: its runs and the intersections it reaches, in path order."""
    runs, crossings, at = [], [], 0.0
    for step in steps:
        if step.length > streets_.EPS:
            runs.append(streets_.Run(step.segment, step.forward, at, at + step.length))
        at += step.length
        if step.reaches is not None:
            crossings.append(streets_.Crossing(step.reaches, at))
    return streets_.Path(at, tuple(runs), tuple(crossings))


def _spans(st):
    """segment id -> (road slug, s0, s1): where it lies along its road, s1 past the road's length for the
    segment of a loop that passes its first coordinate."""
    out = {}
    for seg in st.segments.values():
        road = st.roads[seg.road]
        pos = {iid: s for s, iid in st.cuts[road.slug]}
        s0 = 0.0 if seg.start is None else pos[seg.start]
        s1 = road.length if seg.end is None else pos[seg.end]
        if road.closed and (s1 < s0 or (seg.start is not None and s1 == s0)):
            s1 += road.length
        if seg.start is None and seg.end is None:
            s0, s1 = 0.0, road.length
        out[seg.id] = (road.slug, s0, s1)
    return out


def _depot_gates(w):
    """bus depot id -> [(gate id, (lon, lat))]: the gates on each bus depot's outline, by gate id."""
    sites = [(f["id"], shape(f["geometry"]))
             for f in w.map if str(f.get("id", "")).startswith("depot/")
             and (f.get("properties") or {}).get("depot") == "bus"]
    out = {}
    for f in w.map:
        if not str(f.get("id", "")).startswith("gate/") or (f.get("geometry") or {}).get("type") != "Point":
            continue
        lonlat = tuple(f["geometry"]["coordinates"])
        p = Point(lonlat)
        for sid, g in sites:
            if g.exterior.distance(p) * streets_.M_PER_DEG <= GATE_ON_OUTLINE_M:
                out.setdefault(sid, []).append((f["id"], lonlat))
    return {k: sorted(v, key=lambda x: x[0].encode()) for k, v in sorted(out.items(), key=lambda kv: kv[0].encode())}


def build(w, st=None, tr=None, sched=None):
    """The deadheads of a world that passes the validator."""
    from . import schedule as schedule_
    tr = tr if tr is not None else traffic_.Traffic(w, st)
    st = tr.places.st
    sched = sched if sched is not None else schedule_.build(w)
    periods = sorted((schedule_.secs(p["start"]), schedule_.secs(p["end"]), p["id"]) for p in w.records("periods"))
    d = Deadheads(st, tr, periods)
    d._spans = _spans(st)
    for sid, (road, s0, s1) in d._spans.items():
        seg = st.segments[sid]
        if seg.start is not None and seg.end is not None:
            d._adj.setdefault(seg.start, []).append((sid, True, seg.end))
            d._adj.setdefault(seg.end, []).append((sid, False, seg.start))
    for adj in d._adj.values():
        adj.sort(key=lambda e: (e[0].encode(), e[1]))
    d.gates = _depot_gates(w)
    d.stops = {f"stop/{r['id']}": (float(r["lon"]), float(r["lat"])) for r in w.records("stops")}
    served = {}
    for r in w.records("depots"):
        for ident in r.get("serves", ()):
            served[f"route/{ident}"] = f"depot/{r['id']}"
    for route in sched.routes:
        depot = served.get(route.route_id)
        if depot is None or depot not in d.gates:
            continue
        for p in route.patterns:
            for s in (p.stops[0], p.stops[-1]):
                d.terminals.setdefault(depot, set()).add(s.place)
    d.terminals = {k: sorted(v, key=str.encode) for k, v in sorted(d.terminals.items(), key=lambda kv: kv[0].encode())}
    return d
