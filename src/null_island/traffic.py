"""Traffic on the streets, as data: specs/behaviors/traffic.md.

Two layers. The typical day is world data under world/traffic/: `street-speeds` gives each street segment a
speed, `signals` gives an intersection a signal, by service and period. The factor inputs are disruption
records, `slowdowns` and `waits`, which replace the typical value where they match, for the passes they
affect, within their window and for the profiles that pick them.

The cascade: the most specific matching record wins, `segments` (or `intersections`), then `streets`, then
`areas`, then `class`, and between two at one level the first id by bytes. This module answers, for a segment
or an intersection, a period and a service date, what is in force and which record decided it. It never draws:
how a pass draws from a frequency and a range is the motion model's (plan traffic-motion).

    from null_island import traffic, world
    t = traffic.Traffic(world.load())
    t.segment("grid-y-4/grid-x-4/grid-x-3", "pm-peak", "2027-03-01").typical   # Speed(kmh=20, ...)
"""
import datetime
import math
from dataclasses import dataclass

from shapely.geometry import Point, shape

from . import streets as streets_

SEGMENT_LEVELS = ("segments", "streets", "areas", "class")             # most specific first
INTERSECTION_LEVELS = ("intersections", "streets", "areas", "class")
SLOWDOWN_PLACES = ("segments", "streets", "areas")
WAIT_PLACES = ("intersections", "streets", "areas")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


@dataclass(frozen=True)
class Speed:
    """A segment's typical speed and the street-speeds record that set it."""
    kmh: int
    record: str
    level: str


@dataclass(frozen=True)
class Signal:
    """An intersection's typical signal and the signals record that set it. A fixed cycle has cycle and offset
    and no low or high."""
    frequency: float
    low: int | None
    high: int | None
    cycle: int | None
    offset: int | None
    record: str
    level: str


@dataclass(frozen=True)
class Slowdown:
    """A slowdowns record in force on a segment: the slowed speed range for the share of passes it affects."""
    low_kmh: int
    high_kmh: int
    frequency: float
    record: str
    level: str


@dataclass(frozen=True)
class Wait:
    """A waits record in force at an intersection: the wait range for the share of passes it affects."""
    frequency: float
    low: int
    high: int
    record: str
    level: str


@dataclass(frozen=True)
class SegmentTraffic:
    segment: str
    service: str | None
    typical: Speed | None       # None only in a world that breaks T5
    slowdown: Slowdown | None   # the record that replaces it for the passes it affects


@dataclass(frozen=True)
class IntersectionTraffic:
    intersection: str
    service: str | None
    typical: Signal | None      # None: no signal
    wait: Wait | None


def place_of(rec, fields):
    """(field, names) of a record's place: the first of fields it gives, or (None, ()) when it gives none."""
    for f in fields:
        if f in rec:
            v = rec[f]
            return f, (tuple(v) if isinstance(v, list) else (v,))
    return None, ()


def midpoint(seg):
    """(lon, lat) of the point halfway along a segment's length (specs/behaviors/traffic.md#the-typical-day)."""
    xy = [streets_._xy(c) for c in seg.coords]
    cum = [0.0]
    for a, b in zip(xy, xy[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    half = cum[-1] / 2
    for i in range(len(xy) - 1):
        if half <= cum[i + 1] or i == len(xy) - 2:
            span = cum[i + 1] - cum[i]
            t = 0.0 if span == 0 else (half - cum[i]) / span
            x, y = xy[i][0] + t * (xy[i + 1][0] - xy[i][0]), xy[i][1] + t * (xy[i + 1][1] - xy[i][1])
            return x / streets_.M_PER_DEG, y / streets_.M_PER_DEG
    return seg.coords[0]


class Places:
    """Which segments and intersections a place field names, in a world's street model."""

    def __init__(self, w, st=None):
        self.st = st if st is not None else streets_.build(w)
        polys = []
        for f in w.map:
            fid = f.get("id") if isinstance(f, dict) else None
            if isinstance(fid, str) and fid.startswith("district/"):
                try:
                    g = shape(f["geometry"])
                except Exception:
                    continue
                if g.geom_type == "Polygon" and not g.is_empty:
                    polys.append((fid.split("/", 1)[1], g if g.is_valid else g.buffer(0)))
        self.districts = {d for d, _ in polys}

        def areas(lonlat):
            p = Point(lonlat)
            return frozenset(d for d, g in polys if g.covers(p))

        self.segment_areas = {s.id: areas(midpoint(s)) for s in self.st.segments.values()}
        self.intersection_areas = {i.id: areas(i.point) for i in self.st.intersections.values()}
        # The segments and intersections bus route patterns and detour paths use: run on, or cross mid-trip.
        self.used_segments, self.used_intersections = set(), set()
        self.route_segments, self.route_intersections = {}, {}       # GTFS route id -> set
        for sid, path in [*self.st.patterns.items()]:
            rid = sid.rsplit("/", 1)[0]
            self.route_segments.setdefault(rid, set()).update(path.segments)
            self.route_intersections.setdefault(rid, set()).update(c.intersection for c in path.mid_trip())
        for path in self.st.detours.values():
            self.used_segments.update(path.segments)
            self.used_intersections.update(c.intersection for c in path.mid_trip())
        for rid in self.route_segments:
            self.used_segments |= self.route_segments[rid]
            self.used_intersections |= self.route_intersections[rid]

    def segments(self, field, names):
        """The segment ids a place field of a street-speeds or slowdowns record names, as a frozenset."""
        names = set(names)
        segs = self.st.segments.values()
        if field == "segments":
            return frozenset(s.id for s in segs if s.id in names)
        if field == "streets":
            return frozenset(s.id for s in segs if s.road in names)
        if field == "areas":
            return frozenset(s.id for s in segs if self.segment_areas[s.id] & names)
        if field == "class":
            return frozenset(s.id for s in segs if s.highway in names)
        return frozenset()

    def intersections(self, field, names):
        """The intersection ids a place field of a signals or waits record names, as a frozenset. A signals
        record's class names one class of intersection: its roads' classes, in any order."""
        ints = self.st.intersections.values()
        if field == "class":
            want = sorted(map(str, names))
            return frozenset(i.id for i in ints if sorted(i.highway) == want)
        names = set(names)
        if field == "intersections":
            return frozenset(i.id for i in ints if i.id in names)
        if field == "streets":
            return frozenset(i.id for i in ints if set(i.roads) & names)
        if field == "areas":
            return frozenset(i.id for i in ints if self.intersection_areas[i.id] & names)
        return frozenset()

    def routes_using(self, segments=(), intersections=(), detour_routes=None):
        """The GTFS route ids whose patterns use any of the segments or intersections, and the routes of the
        detours whose path does (detour_routes maps a detour record id to its route id), sorted by bytes."""
        segments, intersections = set(segments), set(intersections)
        out = {rid for rid in self.route_segments
               if self.route_segments[rid] & segments or self.route_intersections[rid] & intersections}
        for did, path in self.st.detours.items():
            if (set(path.segments) & segments or {c.intersection for c in path.mid_trip()} & intersections) \
                    and detour_routes and did in detour_routes:
                out.add(detour_routes[did])
        return tuple(sorted(out, key=str.encode))


def _selects(rec, service, period):
    """Whether a record's services and periods hold a service and a period."""
    services, periods = rec.get("services"), rec.get("periods")
    return (services is None or service in services) and (periods is None or period in periods)


def _best(cands, levels):
    """The most specific candidate (level, id, value): by level, then the first id by bytes."""
    return min(cands, key=lambda c: (levels.index(c[0]), c[1].encode()), default=None)


class Traffic:
    """The typical day and the slowdowns and waits records of a world, matched to its streets once."""

    def __init__(self, w, st=None, d=None):
        """w is a world that passes the validator. d is its disruptions.Disruptions, for the slowdowns and
        waits records; without it, they are read from w."""
        self.places = Places(w, st)
        self.services = [r for r in w.records("services")]
        self.periods = {p["id"] for p in w.records("periods")}
        self.speeds = []           # (level, id, record, matched segment ids)
        for r in sorted(w.records("street-speeds"), key=lambda r: r["id"].encode()):
            field, names = place_of(r, SEGMENT_LEVELS)
            self.speeds.append((field, r["id"], r, self.places.segments(field, names)))
        self.signals = []
        for r in sorted(w.records("signals"), key=lambda r: r["id"].encode()):
            field, names = place_of(r, INTERSECTION_LEVELS)
            self.signals.append((field, r["id"], r, self.places.intersections(field, names)))
        if d is None:
            from . import disruptions
            periods = {p["id"]: (disruptions._secs(p["start"]), disruptions._secs(p["end"]))
                       for p in w.records("periods")}
            slows, waits = disruptions.traffic_records(w, periods, self.places)
        else:
            slows, waits = d.slowdowns.values(), d.waits.values()
        self.slowdowns = [(rec.place[0], rec.id, rec, self.places.segments(*rec.place))
                          for rec in sorted(slows, key=lambda r: r.id.encode())]
        self.waits = [(rec.place[0], rec.id, rec, self.places.intersections(*rec.place))
                      for rec in sorted(waits, key=lambda r: r.id.encode())]

    # -- the calendar

    def service_on(self, ymd):
        """The service that runs on a service date YYYY-MM-DD by the calendar, or None. Rule S4 keeps it to one."""
        day = DAYS[datetime.date.fromisoformat(ymd).weekday()]
        got = sorted(r["id"] for r in self.services if r.get(day) and r["start_date"] <= ymd <= r["end_date"])
        return got[0] if got else None

    # -- the typical day

    def speed(self, segment, service, period):
        """The typical Speed of a segment for a service and a period, or None in a world that breaks T5."""
        c = _best([(lv, rid, r) for lv, rid, r, segs in self.speeds
                   if segment in segs and _selects(r, service, period)], SEGMENT_LEVELS)
        return None if c is None else Speed(c[2]["speed_kmh"], c[1], c[0])

    def signal(self, intersection, service, period):
        """The typical Signal of an intersection for a service and a period, or None: no signal, no wait."""
        c = _best([(lv, rid, r) for lv, rid, r, ints in self.signals
                   if intersection in ints and _selects(r, service, period)], INTERSECTION_LEVELS)
        if c is None:
            return None
        r = c[2]
        return Signal(r["frequency"], r.get("low_s"), r.get("high_s"), r.get("cycle_s"), r.get("offset_s"), c[1], c[0])

    # -- the factor records

    @staticmethod
    def _in_force(rec, service, period, ymd, picked):
        w = rec.window
        return (rec.id in picked and w.applies(ymd) and (w.services is None or service in w.services)
                and (rec.period_ids is None or period in rec.period_ids))

    def slowdown(self, segment, service, period, ymd, picked):
        """The Slowdown in force on a segment, or None. picked is the set of record ids a profile picks."""
        c = _best([(lv, rid, rec) for lv, rid, rec, segs in self.slowdowns
                   if segment in segs and self._in_force(rec, service, period, ymd, picked)], SLOWDOWN_PLACES)
        return None if c is None else Slowdown(c[2].low, c[2].high, c[2].frequency, c[1], c[0])

    def wait(self, intersection, service, period, ymd, picked):
        """The Wait in force at an intersection, or None."""
        c = _best([(lv, rid, rec) for lv, rid, rec, ints in self.waits
                   if intersection in ints and self._in_force(rec, service, period, ymd, picked)], WAIT_PLACES)
        return None if c is None else Wait(c[2].frequency, c[2].low, c[2].high, c[1], c[0])

    # -- both layers

    def segment(self, segment, period, ymd, picked=frozenset()):
        """What is in force on a segment in a period on a service date YYYY-MM-DD, for the records picked."""
        service = self.service_on(ymd)
        return SegmentTraffic(segment, service, self.speed(segment, service, period),
                              self.slowdown(segment, service, period, ymd, picked))

    def intersection(self, intersection, period, ymd, picked=frozenset()):
        """What is in force at an intersection in a period on a service date YYYY-MM-DD, for the records picked."""
        service = self.service_on(ymd)
        return IntersectionTraffic(intersection, service, self.signal(intersection, service, period),
                                   self.wait(intersection, service, period, ymd, picked))
