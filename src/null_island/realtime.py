"""The realtime state of SimTA at a moment, and the three GTFS Realtime feeds that report it.

The rules are in specs/feeds/gtfs-realtime.md and specs/behaviors/determinism.md. The state is a pure
function of the schedule model (null_island.schedule), the effective time `t`, the profile
(null_island.profiles) and the seed. Nothing here reads the clock, does I/O or keeps state between calls: the same inputs give the
same bytes, in any order, on any machine.

    from null_island import realtime, schedule, world
    model = realtime.Model(schedule.build(world.load()))
    st = model.state(1803972600)                     # 2027-03-01T07:30:00Z
    data = realtime.encode(realtime.vehicle_positions(model, st))
"""
import bisect
import datetime
import math
from dataclasses import dataclass

from google.protobuf import json_format
from google.transit import gtfs_realtime_pb2 as rt

from . import profiles, schedule

STEP = 5                  # the update step, in seconds (specs/feeds/gtfs-realtime.md#common-to-all-three-feeds)
WINDOW = 3600             # TripUpdates reports trips that start no more than this many seconds after t
MAX_TURNAROUND = 1200     # max_turnaround_s: a longer wait between trips is a vehicle parked, out of the feed

# What a block's vehicle is doing at a moment. The model keeps all of them; only the GTFS Realtime
# serializers decide which are public (IN_SERVICE), so other outputs can later report the rest.
ON_TRIP = "on_trip"                 # running a trip: d_1 <= t < a_n
TURNAROUND = "turnaround"           # waiting at a terminal for its next trip, after a short gap
PULLING_OUT = "pulling_out"         # waiting at a trip's first stop, within pull_out_s of its departure
PARKED = "parked"                   # waiting for its next trip, after a long gap, before the pull-out
OUT_OF_SERVICE = "out_of_service"   # before its block's pull-out or after its last arrival
IN_SERVICE = (ON_TRIP, TURNAROUND, PULLING_OUT)
DAY = 86400
SEED_MAX = profiles.SEED_MAX
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
EPOCH = datetime.date(1970, 1, 1).toordinal()

STOPPED_AT = rt.VehiclePosition.STOPPED_AT
IN_TRANSIT_TO = rt.VehiclePosition.IN_TRANSIT_TO


def effective(seconds):
    """A simulated time rounded down to a whole multiple of the update step."""
    return math.floor(seconds) // STEP * STEP


def day_midnight(ordinal):
    """Unix seconds of 00:00:00Z on a date given as its proleptic ordinal."""
    return (ordinal - EPOCH) * DAY


@dataclass(frozen=True)
class Block:
    """One vehicle: a block's trips on one service, in order of first departure."""
    block_id: str
    label: str
    trips: tuple          # schedule.Trip
    deps: tuple           # first departure of each trip
    start: int            # first departure minus the mode's pull_out_s, seconds after service midnight
    end: int              # last arrival
    pull_out: int         # the mode's pull_out_s


@dataclass(frozen=True)
class TripTimes:
    """What the state needs of one trip: its times, its stops' distances as published, its block."""
    trip: schedule.Trip
    block: Block
    arr: tuple
    dep: tuple
    dist: tuple           # shape_dist_traveled of each stop, as written in stop_times.txt


@dataclass(frozen=True)
class Vehicle:
    """A block's vehicle at a moment. Out of service, it has no trip and no position."""
    block: Block
    date: int             # service date, proleptic ordinal
    activity: str         # ON_TRIP, TURNAROUND, PULLING_OUT, PARKED or OUT_OF_SERVICE
    trip: TripTimes = None
    stop: int = None      # index of the stop in current_stop_sequence (0-based)
    status: int = None    # STOPPED_AT or IN_TRANSIT_TO
    dist: float = None    # metres along the shape
    lat: float = None
    lon: float = None
    bearing: float = None
    speed: float = None

    @property
    def in_service(self):
        """Whether the vehicle is in service, and so in the GTFS Realtime feed (specs/feeds/gtfs-realtime.md)."""
        return self.activity in IN_SERVICE


@dataclass(frozen=True)
class Prediction:
    trip: TripTimes
    date: int
    first: int            # index of the first stop not yet departed
    vehicle: Vehicle = None   # the block's vehicle, when it is on this trip (in service or parked)


@dataclass(frozen=True)
class State:
    t: int
    vehicles: tuple       # Vehicle of every block between its pull-out and its last arrival, any activity, by id
    trips: tuple          # Prediction, sorted by entity id


def _published(d):
    """Metres with one decimal, as stop_times.txt writes them, back as a number."""
    return float(f"{d:.1f}")


class Model:
    """The schedule indexed for random access by time. Built once; read only afterwards."""

    def __init__(self, s):
        self.schedule = s
        routes = {r.route_id: r for r in s.routes}
        self.services = s.services
        self.first_day = min(datetime.date.fromisoformat(r["start_date"]).toordinal() for r in s.services)
        self.last_day = max(datetime.date.fromisoformat(r["end_date"]).toordinal() for r in s.services)

        by_block = {}
        for trip in s.trips:
            by_block.setdefault(trip.block_id, []).append(trip)
        self.blocks = {}          # service id -> [Block], sorted by block id
        self.times = {}           # service id -> [TripTimes], sorted by first departure then trip id
        self.deps = {}            # service id -> first departures, same order
        self.longest = 0          # longest trip, seconds
        lo, hi = 0, 0             # earliest block start and latest block end, seconds after midnight
        for block_id in sorted(by_block, key=str.encode):
            trips = sorted(by_block[block_id], key=lambda t: (t.departure, t.trip_id.encode()))
            route = routes[trips[0].route_id]
            n = block_id.rsplit("/", 1)[1]
            pull_out = s.modes[route.mode]["pull_out_s"]
            block = Block(block_id, f"{route.record['ref']} #{n}", tuple(trips),
                          tuple(t.departure for t in trips), trips[0].departure - pull_out, trips[-1].arrival, pull_out)
            self.blocks.setdefault(trips[0].service_id, []).append(block)
            lo, hi = min(lo, block.start), max(hi, block.end)
            for t in trips:
                self.times.setdefault(t.service_id, []).append(TripTimes(
                    t, block, tuple(st.arrival for st in t.stop_times), tuple(st.departure for st in t.stop_times),
                    tuple(_published(st.dist) for st in t.stop_times)))
                self.longest = max(self.longest, t.arrival - t.departure)
        self.trip_times = {}
        for sid, tts in self.times.items():
            tts.sort(key=lambda x: (x.trip.departure, x.trip.trip_id.encode()))
            self.deps[sid] = [x.trip.departure for x in tts]
            for x in tts:
                self.trip_times[x.trip.trip_id] = x
        # Service dates whose blocks can be on the road at a moment: from `back` days before it to `ahead` after.
        self.back = hi // DAY
        self.ahead = -(lo // DAY) if lo < 0 else 0

    # -- the calendar

    def in_range(self, t):
        """Whether t falls inside the calendar: from the first service date's 00:00 to the day after the last."""
        return day_midnight(self.first_day) <= t < day_midnight(self.last_day + 1)

    def active(self, ordinal):
        """The services running on a service date."""
        if not self.first_day <= ordinal <= self.last_day:
            return []
        day = DAYS[datetime.date.fromordinal(ordinal).weekday()]
        iso = datetime.date.fromordinal(ordinal).isoformat()
        return [r["id"] for r in self.services if r[day] and r["start_date"] <= iso <= r["end_date"]]

    def dates(self, t):
        """(service date ordinal, seconds after its midnight, service id) for every service that may be running at t."""
        today = t // DAY + EPOCH
        out = []
        for ordinal in range(today - self.back, today + self.ahead + 1):
            for sid in self.active(ordinal):
                out.append((ordinal, t - day_midnight(ordinal), sid))
        return out

    # -- the state

    def state(self, t, profile="baseline", seed=None):
        """The state of SimTA at the effective time t (specs/behaviors/determinism.md).

        profile is a profiles.Profile or a profile string. Only profiles with no factors exist yet; they
        make no draws and so ignore the seed."""
        if isinstance(profile, str):
            profile = profiles.parse(profile)
        if profile.factors:
            raise NotImplementedError(f"no disruption factor is built yet: {profile.canonical}")
        if t % STEP:
            raise ValueError(f"t={t} is not a multiple of the update step")
        vehicles, trips, on = [], {}, {}
        for date, s, sid in self.dates(t):
            for block in self.blocks.get(sid, ()):
                if block.start <= s < block.end:
                    v = self.vehicle_at(block, date, s)
                    vehicles.append(v)
                    on[(v.trip.trip.trip_id, date)] = v
            deps = self.deps.get(sid, [])
            tts = self.times.get(sid, [])
            i = bisect.bisect_left(deps, s - self.longest)
            j = bisect.bisect_right(deps, s + WINDOW)
            for x in tts[i:j]:
                if x.dep[0] <= s < x.arr[-1] or s < x.dep[0]:
                    trips[(x.trip.trip_id, date)] = x
        preds = []
        for (trip_id, date), x in trips.items():
            s = t - day_midnight(date)
            preds.append(Prediction(x, date, bisect.bisect_right(x.dep, s), on.get((trip_id, date))))
        vehicles.sort(key=lambda v: v.block.block_id.encode())
        preds.sort(key=lambda p: trip_entity_id(p).encode())
        return State(t, tuple(vehicles), tuple(preds))

    def vehicle_at(self, block, date, s):
        """What a block's vehicle is doing at s seconds after its service date's midnight, whether or not
        it is in service (specs/feeds/gtfs-realtime.md#vehicles-in-service)."""
        if not block.start <= s < block.end:
            return Vehicle(block, date, OUT_OF_SERVICE)
        # Its trip: the first whose last arrival is after s. Either in progress or the next one, waiting.
        k = 0
        while block.trips[k].arrival <= s:
            k += 1
        x = self.trip_times[block.trips[k].trip_id]
        if s < x.dep[0]:
            if k and x.dep[0] - block.trips[k - 1].arrival <= MAX_TURNAROUND:
                activity = TURNAROUND
            elif x.dep[0] - block.pull_out <= s:
                activity = PULLING_OUT
            else:
                activity = PARKED
            i, status, dist, speed = 0, STOPPED_AT, x.dist[0], 0.0
        else:
            i = bisect.bisect_right(x.arr, s) - 1      # the last stop arrived at
            if s < x.dep[i]:
                status, dist, speed = STOPPED_AT, x.dist[i], 0.0
            else:
                span = x.arr[i + 1] - x.dep[i]
                speed = (x.dist[i + 1] - x.dist[i]) / span
                dist = x.dist[i] + (x.dist[i + 1] - x.dist[i]) * (s - x.dep[i]) / span
                i, status = i + 1, IN_TRANSIT_TO
            activity = ON_TRIP
        lon, lat, bearing = point_along(x.trip.pattern, dist)
        return Vehicle(block, date, activity, x, i, status, dist, lat, lon, bearing, speed)


def point_along(pattern, dist):
    """(lon, lat, bearing) at dist metres along a pattern's shape, by the distance rule.

    The point is interpolated linearly within the segment that contains it. Bearing is that segment's
    direction in degrees clockwise from north. At a shape point the segment leaving it counts; at the
    end of the shape, the last segment.
    """
    pts, cum = pattern.shape, pattern.shape_dist
    dist = min(max(dist, 0.0), cum[-1])
    j = min(bisect.bisect_right(cum, dist) - 1, len(pts) - 2)
    while j < len(pts) - 2 and cum[j + 1] == cum[j]:
        j += 1                                   # skip a zero-length segment
    (x0, y0), (x1, y1) = pts[j], pts[j + 1]
    seg = cum[j + 1] - cum[j]
    f = (dist - cum[j]) / seg if seg else 0.0
    lon, lat = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
    bearing = math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360.0
    return lon, lat, bearing


# -- encoding


def start_date(ordinal):
    return datetime.date.fromordinal(ordinal).strftime("%Y%m%d")


def trip_entity_id(p):
    return f"{p.trip.trip.trip_id}@{start_date(p.date)}"


def _header(msg, t):
    msg.header.gtfs_realtime_version = "2.0"
    msg.header.incrementality = rt.FeedHeader.FULL_DATASET
    msg.header.timestamp = t


def _trip(desc, x, date):
    trip = x.trip
    desc.trip_id = trip.trip_id
    desc.route_id = trip.route_id
    desc.direction_id = trip.direction_id
    desc.start_time = schedule.hms(trip.departure)
    desc.start_date = start_date(date)
    desc.schedule_relationship = rt.TripDescriptor.SCHEDULED


def _vehicle_desc(desc, block):
    desc.id = block.block_id
    desc.label = block.label


def vehicle_positions(model, st):
    msg = rt.FeedMessage()
    _header(msg, st.t)
    for v in st.vehicles:
        if not v.in_service:
            continue                     # the feed is public service only; the state keeps the rest
        e = msg.entity.add()
        e.id = v.block.block_id
        vp = e.vehicle
        _trip(vp.trip, v.trip, v.date)
        _vehicle_desc(vp.vehicle, v.block)
        vp.position.latitude = v.lat
        vp.position.longitude = v.lon
        vp.position.bearing = v.bearing
        vp.position.speed = v.speed
        vp.current_stop_sequence = v.stop + 1
        vp.stop_id = v.trip.trip.stop_times[v.stop].stop.stop_id
        vp.current_status = v.status
        vp.timestamp = st.t
    return msg


def trip_updates(model, st):
    msg = rt.FeedMessage()
    _header(msg, st.t)
    for p in st.trips:
        x = p.trip
        e = msg.entity.add()
        e.id = trip_entity_id(p)
        tu = e.trip_update
        _trip(tu.trip, x, p.date)
        if p.vehicle is not None and p.vehicle.in_service:
            _vehicle_desc(tu.vehicle, x.block)
        tu.timestamp = st.t
        tu.delay = 0
        midnight = day_midnight(p.date)
        for i in range(p.first, len(x.arr)):
            u = tu.stop_time_update.add()
            u.stop_sequence = i + 1
            u.stop_id = x.trip.stop_times[i].stop.stop_id
            u.arrival.time = midnight + x.arr[i]
            u.arrival.delay = 0
            u.departure.time = midnight + x.dep[i]
            u.departure.delay = 0
            u.schedule_relationship = rt.TripUpdate.StopTimeUpdate.SCHEDULED
    return msg


def alerts(model, st):
    msg = rt.FeedMessage()
    _header(msg, st.t)
    return msg


FEEDS = {"vehicle-positions": vehicle_positions, "trip-updates": trip_updates, "alerts": alerts}


def encode(msg, fmt="pb"):
    """The feed as bytes: deterministic protobuf, or the protobuf JSON mapping with the proto's field names."""
    if fmt == "json":
        return (json_format.MessageToJson(msg, preserving_proto_field_name=True, indent=1) + "\n").encode()
    return msg.SerializeToString(deterministic=True)


def feed(model, name, t, profile="baseline", seed=None, fmt="pb"):
    """The bytes of one feed at effective time t: the pure function the service calls."""
    return encode(FEEDS[name](model, model.state(t, profile, seed)), fmt)
