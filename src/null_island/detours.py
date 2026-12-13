"""Detours as GTFS Realtime trip modifications: specs/behaviors/disruption.md#detours.

A `detours` record sends the trips of one bus route off their shape after the stop where they leave it, along
a street path, to the stop where they rejoin it. Each detoured trip becomes a modified trip: the stops between
are taken out, the replacement stops are put in at their travel times after the arrival at the leave stop,
and every stop from the rejoin stop on is later by the record's delay. A replacement stop is an existing bus
stop or a temporary stop, which the trip updates feed carries as a realtime Stop entity. A record makes no
draws.

    from null_island import detours
    detours.encode_polyline([(0.00719, -0.00719), (0.01078, -0.00359)])     # '...'

How the modified trip runs is the framework's (realtime.Model.runs); this module only says which trips a
record detours and what each one's modified trip is.
"""
import bisect
import math
from dataclasses import dataclass

from shapely.geometry import LineString, Point

M_PER_DEG = 111_320   # the distance rule (specs/world/format.md#the-distance-rule)


# -- the encoded polyline (https://developers.google.com/maps/documentation/utilities/polylinealgorithm)


def _e5(v):
    """A coordinate in units of 1e-5 degrees, rounded half away from zero."""
    n = math.floor(abs(v) * 1e5 + 0.5)
    return -n if v < 0 else n


def _chunk(n):
    n = ~(n << 1) if n < 0 else n << 1
    out = []
    while n >= 0x20:
        out.append(chr((0x20 | (n & 0x1F)) + 63))
        n >>= 5
    out.append(chr(n + 63))
    return "".join(out)


def encode_polyline(points):
    """Google's encoded polyline of (lon, lat) points at precision 5, with consecutive equal points written once."""
    out, last, prev = [], None, (0, 0)
    for lon, lat in points:
        p = (_e5(lat), _e5(lon))
        if p == last:
            continue
        out.append(_chunk(p[0] - prev[0]) + _chunk(p[1] - prev[1]))
        prev = last = p
    return "".join(out)


def decode_polyline(text):
    """The (lon, lat) points of an encoded polyline at precision 5."""
    vals, n, shift, i = [], 0, 0, 0
    for c in text:
        b = ord(c) - 63
        n |= (b & 0x1F) << shift
        shift += 5
        if b < 0x20:
            vals.append(~(n >> 1) if n & 1 else n >> 1)
            n, shift = 0, 0
    out, lat, lon = [], 0, 0
    for i in range(0, len(vals), 2):
        lat += vals[i]
        lon += vals[i + 1]
        out.append((lon / 1e5, lat / 1e5))
    return out


# -- replacement stops


TEMPORARY = "temporary"     # the first part of every temporary stop's stop_id, which no schedule stop_id has


def temporary_stop_id(record_id, slug):
    """The stop_id of a temporary stop: temporary/<record id>/<slug> (specs/behaviors/disruption.md#replacement-stops)."""
    return f"{TEMPORARY}/{record_id}/{slug}"


def round_half_up(x):
    return math.floor(x + 0.5)


def derived_travel(path, lon, lat, dwell, speed_kmh):
    """A replacement stop's travel_s when the record gives none: the dwell at the stop where the trip leaves its
    shape, plus the metres along the path (in the direction's order) to the point nearest the stop at the mode's
    speed, rounded to the nearest second, halves up, as the schedule rounds its running times."""
    line = LineString([(x * M_PER_DEG, y * M_PER_DEG) for x, y in path])
    m = line.project(Point(lon * M_PER_DEG, lat * M_PER_DEG))
    return dwell + round_half_up(m / (speed_kmh / 3.6))


# -- the modified trip


def _cumulative(coords):
    out = [0.0]
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        out.append(out[-1] + math.hypot((x1 - x0) * M_PER_DEG, (y1 - y0) * M_PER_DEG))
    return out


def _at(shape, cum, dist):
    """The (lon, lat) point at dist metres along a polyline."""
    dist = min(max(dist, 0.0), cum[-1])
    j = min(bisect.bisect_right(cum, dist) - 1, len(shape) - 2)
    (x0, y0), (x1, y1) = shape[j], shape[j + 1]
    seg = cum[j + 1] - cum[j]
    f = (dist - cum[j]) / seg if seg else 0.0
    return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)


def _published(d):
    """Metres with one decimal, as stop_times.txt writes them, back as a number."""
    return float(f"{d:.1f}")


@dataclass(frozen=True)
class ModShape:
    """A modified shape, read as a schedule.Pattern's shape is read (realtime.point_along)."""
    shape_id: str
    shape: tuple          # (lon, lat) points, the trip's shape to leave, the path, the trip's shape from rejoin
    shape_dist: tuple     # metres along it of each point


@dataclass(frozen=True)
class Plan:
    """What one record does to the trips of one pattern: the same for every trip of it."""
    direction: int
    first: int            # index of the stop where the trip leaves its shape, the reference stop (L)
    last: int             # index of the stop where it rejoins (R)
    shape: ModShape
    rep_stops: tuple      # schedule.Stop of each replacement stop, in trip order; a temporary one's place is its id
    rep_dist: tuple       # published metres along the modified shape of each replacement stop
    rep_travel: tuple     # travel_s of each replacement stop, given or derived
    offset: float         # metres added to the distance of every stop from R on
    not_served: tuple     # schedule.Stop of the stops strictly between L and R
    entity_id: str        # the TripModifications entity id: <record id>/<direction>


@dataclass(frozen=True)
class Mod:
    """What a modified TripTimes carries besides its times (realtime.TripTimes.mod)."""
    record: object        # disruptions.DetourRecord
    plan: Plan
    rejoin: int           # index of R in the modified trip


class Detour:
    """One detours record, ready to apply to trips. rec is a disruptions.DetourRecord."""

    def __init__(self, rec):
        self.rec = rec
        self._plans = {}          # pattern shape id -> Plan or None
        self._mods = {}           # trip id -> the modified TripTimes
        self._ids = {}            # (pattern shape id, service id) -> ids of the trips it detours

    def plan(self, pattern):
        """The Plan for a pattern, or None when the record does not touch it (route or direction)."""
        key = pattern.shape_id
        if key not in self._plans:
            self._plans[key] = self._make_plan(pattern)
        return self._plans[key]

    def _make_plan(self, pattern):
        rec = self.rec
        if pattern.route_id != rec.route or (rec.direction is not None and pattern.direction_id != rec.direction):
            return None
        d = pattern.direction_id
        leave, rejoin = (rec.leave, rec.rejoin) if d == 0 else (rec.rejoin, rec.leave)
        places = [s.place for s in pattern.stops]
        if f"stop/{leave}" not in places:
            return None
        first = places.index(f"stop/{leave}")
        if f"stop/{rejoin}" not in places[first + 1:]:
            return None
        last = places.index(f"stop/{rejoin}", first + 1)
        path = list(rec.path) if d == 0 else list(reversed(rec.path))
        pts, cum = list(pattern.shape), list(pattern.shape_dist)
        s_l, s_r = pattern.dist[first], pattern.dist[last]
        prefix = [p for p, c in zip(pts, cum) if c < s_l] + [_at(pts, cum, s_l)]
        suffix = [_at(pts, cum, s_r)] + [p for p, c in zip(pts, cum) if c > s_r]
        shape = prefix + path + suffix
        mcum = _cumulative(shape)
        start = mcum[len(prefix)]                          # the path's first point
        offset = mcum[len(prefix) + len(path)] - s_r       # the point at the rejoin stop, less its old distance
        line = LineString([(x * M_PER_DEG, y * M_PER_DEG) for x, y in path])
        reps = list(rec.replacements)                      # in the order the trip serves them (one direction)
        rep_dist = tuple(_published(start + line.project(Point(s.lon * M_PER_DEG, s.lat * M_PER_DEG)))
                         for s, _ in reps)
        rep_travel = tuple(t if t is not None else
                           derived_travel(path, s.lon, s.lat, pattern.dwell(first), pattern.speed_kmh)
                           for s, t in reps)
        return Plan(d, first, last, ModShape(f"{pattern.shape_id}/{rec.id}", tuple(shape), tuple(mcum)),
                    tuple(s for s, _ in reps), rep_dist, rep_travel, offset, tuple(pattern.stops[first + 1:last]),
                    f"{rec.id}/{d}")

    def applies(self, x):
        """Whether the record detours a trip (realtime.TripTimes), before the date: its route, direction,
        service, and the period of its scheduled departure from the stop where it leaves its shape."""
        rec = self.rec
        if rec.services is not None and x.trip.service_id not in rec.services:
            return False
        p = self.plan(x.trip.pattern)
        if p is None:
            return False
        return rec.periods is None or any(a <= x.dep[p.first] < b for a, b in rec.periods)

    def trip_ids(self, pattern, service_id, times):
        """The ids of the trips of a pattern and service, among times (realtime.TripTimes), that it detours."""
        key = (pattern.shape_id, service_id)
        got = self._ids.get(key)
        if got is None:
            got = self._ids[key] = frozenset(x.trip.trip_id for x in times
                                             if x.trip.pattern is pattern and self.applies(x))
        return got

    def modified(self, x, make):
        """The modified trip of a trip this record detours. make(**fields) builds a TripTimes from x."""
        got = self._mods.get(x.trip.trip_id)
        if got is None:
            p = self.plan(x.trip.pattern)
            rec = self.rec
            stops = [st.stop for st in x.trip.stop_times]
            delay = rec.delay
            travel = p.rep_travel
            ref = x.arr[p.first]
            keep_a, keep_b = range(0, p.first + 1), range(p.last, len(stops))
            orig = [*keep_a, *(None for _ in p.rep_stops), *keep_b]
            arr = [*(x.arr[i] for i in keep_a), *(ref + t for t in travel), *(x.arr[i] + delay for i in keep_b)]
            dep = [*(x.dep[i] for i in keep_a), *(ref + t for t in travel), *(x.dep[i] + delay for i in keep_b)]
            dist = [*(x.dist[i] for i in keep_a), *p.rep_dist,
                    *(_published(x.trip.pattern.dist[i] + p.offset) for i in keep_b)]
            all_stops = [*(stops[i] for i in keep_a), *p.rep_stops, *(stops[i] for i in keep_b)]
            got = self._mods[x.trip.trip_id] = make(
                arr=tuple(arr), dep=tuple(dep), dist=tuple(dist), stops=tuple(all_stops), shape=p.shape,
                orig=tuple(orig), base=x, mod=Mod(rec, p, p.first + 1 + len(p.rep_stops)))
        return got

    def bound(self, x):
        """The most this record adds to one trip's lateness against its original schedule: delay_s."""
        return self.rec.delay if self.applies(x) else 0

    def day_stats(self, runs):
        """A column for tools/factor_stats.py: trips detoured among a mode's runs."""
        return {"Trips detoured": f"{sum(1 for r in runs if r.x.mod is not None and r.x.mod.record is self.rec):,}"}
