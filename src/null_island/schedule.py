"""The schedule model: every trip, stop time and vehicle block that the service records imply.

The rules are in specs/world/service.md (trips, stop times, vehicle blocks) and the distance rule in
specs/world/format.md. The GTFS Schedule build writes this model; the realtime service reads the same one.

    from null_island import schedule, world
    s = schedule.build(world.load())
    s.trips[0].stop_times[0].departure   # seconds after midnight of the service date

The model assumes a world that passes the validator. It reads no clock and keeps no state.
"""
import math
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point

from . import disruptions

M_PER_DEG = 111_320   # the distance rule (specs/world/format.md#the-distance-rule)


def secs(hms):
    """'HH:MM:SS' as seconds. Hours may pass 24."""
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def hms(t, sep=":"):
    """Seconds as 'HH:MM:SS' (or 'HHMMSS' with sep=''). Hours may pass 24."""
    return f"{t // 3600:02d}{sep}{t % 3600 // 60:02d}{sep}{t % 60:02d}"


def round_half_up(x):
    return math.floor(x + 0.5)


@dataclass
class Stop:
    """A place a vehicle stops: a station's platform on one line, or a bus stop."""
    stop_id: str      # GTFS stop_id: station/<id>/<line id> or stop/<id>
    place: str        # the world id of the station or stop: station/<id> or stop/<id>
    name: str
    lat: float
    lon: float


@dataclass
class Pattern:
    """A line or route in one direction: its stops, where they are along its shape, and its shape."""
    route_id: str
    direction_id: int
    stops: list                   # Stop, in the order the vehicle visits them
    dist: list                    # metres along the shape of each stop, same order
    run_times: list               # running seconds of each segment, len(stops) - 1
    shape: list                   # (lon, lat) points in direction order
    shape_dist: list              # metres along the shape of each point
    headsign: str
    dwell_s: int = 0              # the mode's scheduled dwell at an intermediate stop
    speed_kmh: float = 0          # the mode's running speed

    @property
    def shape_id(self):
        return f"{self.route_id}/{self.direction_id}"

    def dwell(self, i):
        """The scheduled dwell at stop i: the mode's at an intermediate stop, none at the first and last."""
        return self.dwell_s if 0 < i < len(self.stops) - 1 else 0


@dataclass
class StopTime:
    stop: Stop
    arrival: int                  # seconds after midnight of the service date
    departure: int
    dist: float                   # metres along the shape


@dataclass
class Trip:
    route_id: str
    service_id: str
    direction_id: int
    pattern: Pattern
    stop_times: list
    block_id: str = ""

    @property
    def departure(self):
        return self.stop_times[0].departure

    @property
    def arrival(self):
        return self.stop_times[-1].arrival

    @property
    def trip_id(self):
        return f"{self.route_id}/{self.service_id}/{self.direction_id}/{hms(self.departure, '')}"

    @property
    def shape_id(self):
        return self.pattern.shape_id


@dataclass
class Route:
    route_id: str                 # line/<id> or route/<id>
    ident: str                    # the record's id, the key used in headway overrides
    mode: str
    record: dict
    loop: bool
    patterns: list = field(default_factory=list)   # one per direction, direction 0 first


@dataclass
class Schedule:
    routes: list                  # Route, sorted by route_id
    trips: list                   # Trip, sorted by trip_id
    services: list                # services records, sorted by id
    modes: dict                   # mode id -> modes record
    stations: list                # stations records, sorted by id
    platforms: list               # (station record, line record), sorted by stop_id
    bus_stops: list               # stops records, sorted by id
    disruptions: object = None    # disruptions.Disruptions: the records under world/disruptions/
    world: object = field(default=None, compare=False, repr=False)   # the world it was built from


def _metres(coords):
    return LineString([(x * M_PER_DEG, y * M_PER_DEG) for x, y in coords])


def _cumulative(coords):
    g = [(x * M_PER_DEG, y * M_PER_DEG) for x, y in coords]
    out = [0.0]
    for (x0, y0), (x1, y1) in zip(g, g[1:]):
        out.append(out[-1] + math.hypot(x1 - x0, y1 - y0))
    return out


def _patterns(route, stops, rows, coords, mode):
    """The patterns of a line or route: direction 0, and direction 1 unless it is a loop."""
    line = _metres(coords)
    length = _cumulative(coords)[-1]
    n = len(stops)
    # A stop's place along the alignment is the nearest point on it; a loop's last stop is its end.
    d0 = [line.project(Point(s.lon * M_PER_DEG, s.lat * M_PER_DEG)) for s in stops]
    if route.loop:
        d0[-1] = length
    speed = mode["speed_kmh"] / 3.6
    run0 = []
    for i in range(n - 1):
        given = rows[i].get("run_time_s")
        run0.append(given if given is not None else round_half_up((d0[i + 1] - d0[i]) / speed))
    name = route.record["name"]
    p0 = Pattern(route.route_id, 0, stops, d0, run0, list(coords), _cumulative(coords),
                 name if route.loop else stops[-1].name, mode["dwell_s"], mode["speed_kmh"])
    if route.loop:
        return [p0]
    rev = list(reversed(coords))
    p1 = Pattern(route.route_id, 1, list(reversed(stops)), [length - d for d in reversed(d0)],
                 list(reversed(run0)), rev, _cumulative(rev), stops[0].name, mode["dwell_s"], mode["speed_kmh"])
    return [p0, p1]


def _stop_times(pattern, departure):
    out, t = [], departure
    for i, stop in enumerate(pattern.stops):
        if i:
            t += pattern.run_times[i - 1]
        arrival = t
        t += pattern.dwell(i)
        out.append(StopTime(stop, arrival, t, pattern.dist[i]))
    return out


def _headway(record, route):
    over = record.get("overrides") or {}
    return over.get(route.ident, record.get(route.mode))


def _blocks(trips, layover):
    """Assign block ids to one line's or route's trips of one service (specs/world/service.md#vehicle-blocks)."""
    vehicles = []   # [block number, place where it finished, arrival]
    for trip in sorted(trips, key=lambda t: (t.departure, t.direction_id)):
        start = trip.stop_times[0].stop.place
        ready = [v for v in vehicles if v[1] == start and v[2] + layover <= trip.departure]
        if ready:
            v = min(ready, key=lambda v: (v[2], v[0]))
        else:
            v = [len(vehicles) + 1, None, None]
            vehicles.append(v)
        v[1], v[2] = trip.stop_times[-1].stop.place, trip.arrival
        trip.block_id = f"{trip.route_id}/{trip.service_id}/{v[0]}"


def build(w):
    """The schedule model of a world that passes the validator."""
    stations = {r["id"]: r for r in w.records("stations")}
    bus_stops = {r["id"]: r for r in w.records("stops")}
    lines = {r["id"]: r for r in w.records("lines")}
    modes = {r["id"]: r for r in w.records("modes")}
    periods = {r["id"]: r for r in w.records("periods")}
    services = sorted(w.records("services"), key=lambda r: r["id"].encode())
    headways = w.records("headways")
    alignments = {f["id"]: f["geometry"]["coordinates"] for f in w.alignments}

    routes, platforms = [], set()
    for sheet, rows_sheet, key, field_ in (("lines", "line-stations", "line", "station"),
                                           ("routes", "route-stops", "route", "stop")):
        for rec in w.records(sheet):
            ident = rec["id"]
            route_id = f"{key}/{ident}"
            rows = sorted((r for r in w.records(rows_sheet) if r[key] == ident), key=lambda r: r["sequence"])
            stops = []
            for r in rows:
                if key == "line":
                    s = stations[r["station"]]
                    platforms.add((s["id"], ident))
                    stops.append(Stop(f"station/{s['id']}/{ident}", f"station/{s['id']}", s["name"], s["lat"], s["lon"]))
                else:
                    s = bus_stops[r["stop"]]
                    stops.append(Stop(f"stop/{s['id']}", f"stop/{s['id']}", s["name"], s["lat"], s["lon"]))
            route = Route(route_id, ident, rec.get("mode", "bus"), rec, len(stops) > 2 and stops[0].place == stops[-1].place)
            route.patterns = _patterns(route, stops, rows, alignments[route_id], modes[route.mode])
            routes.append(route)
    routes.sort(key=lambda r: r.route_id.encode())

    trips = []
    for route in routes:
        mode = modes[route.mode]
        for service in services:
            these = []
            for rec in headways:
                if rec["service"] != service["id"]:
                    continue
                h = _headway(rec, route)
                if h is None:
                    continue
                period = periods[rec["period"]]
                start, end = secs(period["start"]), secs(period["end"])
                for dep in range(start, end, h * 60):
                    for p in route.patterns:
                        these.append(Trip(route.route_id, service["id"], p.direction_id, p,
                                          _stop_times(p, dep)))
            _blocks(these, mode["layover_s"])
            trips.extend(these)
    trips.sort(key=lambda t: t.trip_id.encode())

    return Schedule(
        routes=routes,
        trips=trips,
        services=services,
        modes=modes,
        stations=sorted(stations.values(), key=lambda r: r["id"].encode()),
        platforms=sorted(((stations[s], lines[l]) for s, l in platforms),
                         key=lambda p: f"station/{p[0]['id']}/{p[1]['id']}".encode()),
        bus_stops=sorted(bus_stops.values(), key=lambda r: r["id"].encode()),
        disruptions=disruptions.Disruptions.from_world(w, {r.route_id: r.patterns[0] for r in routes}),
        world=w,
    )
