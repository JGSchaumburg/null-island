"""The realtime state of SimTA at a moment, and the three GTFS Realtime feeds that report it.

The rules are in specs/feeds/gtfs-realtime.md and specs/behaviors/determinism.md, and each factor's
own spec (specs/behaviors/dwell-scatter.md). The state is a pure function of the schedule model
(null_island.schedule), the effective time `t`, the profile (null_island.profiles) and the seed. Nothing
here reads the clock, does I/O or keeps state between calls: the same inputs give the same bytes, in any
order, on any machine.

Factors change how long vehicles dwell and how long they take between stops, cancel trips, skip stops and
send trips on detours (specs/behaviors/disruption.md). Model.runs walks a block's trips on a service date and
gives each one as it actually runs (Run); a detoured trip runs as its modified trip, a TripTimes of its own.
The vehicle and the predictions at `t` are read from those runs. Alerts and the detours' TripModifications are
read from the records alone.

    from null_island import realtime, schedule, world
    model = realtime.Model(schedule.build(world.load()))
    st = model.state(1803886200)                     # 2027-03-01T07:30:00Z
    data = realtime.encode(realtime.vehicle_positions(model, st))
"""
import bisect
import datetime
import math
from dataclasses import dataclass

from google.protobuf import json_format
from google.transit import gtfs_realtime_pb2 as rt

from . import detours, profiles, schedule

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
HORIZON = 7 * 86400       # TripModifications list service dates that start within this many seconds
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
    mode: str = ""        # subway, rail or bus
    # A detoured trip's modified trip (specs/behaviors/disruption.md#detours) has its own stops, times,
    # distances and shape. orig maps each of its stops to the original trip's stop index, or None for a
    # replacement stop; base is the original TripTimes and mod the detour (detours.Mod). None otherwise.
    stops: tuple = None
    shape: object = None
    orig: tuple = None
    base: object = None
    mod: object = None

    def stop(self, i):
        """The schedule.Stop of stop i."""
        return self.stops[i] if self.stops is not None else self.trip.stop_times[i].stop

    @property
    def path(self):
        """What point_along reads: the modified shape, or the trip's pattern."""
        return self.shape if self.shape is not None else self.trip.pattern


@dataclass(frozen=True)
class Run:
    """A trip as it actually runs on a service date under a profile (specs/behaviors/dwell-scatter.md).

    Times are seconds after the service date's midnight. Under the baseline they are the schedule's."""
    x: TripTimes
    arr: tuple            # actual arrival at each stop; at the first stop, its departure
    dep: tuple            # actual departure from each stop; at the last stop, its arrival
    late: tuple           # dep minus scheduled departure at each stop; at the last, the arrival lateness
    cancelled: bool = False   # cancelled whole: no timeline, and arr, dep and late are the schedule's
    skip: tuple = None    # a boolean per stop, True where the trip passes without stopping; None for none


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
    delay: int = 0        # the predicted delay of the stops not yet departed
    arr: tuple = None     # predicted arrival at each stop, seconds after midnight (from `first` on)
    dep: tuple = None     # predicted departure at each stop
    cancelled: bool = False   # the trip is cancelled whole: no times
    skip: tuple = None    # a boolean per stop, True where it is skipped


class Perturbation:
    """The factors of a profile, ready to apply to trips (specs/behaviors/disruption.md#composition).

    parts holds one (entry, impl, settings, seed) per factor: each rule factor's dated entry, and each
    disruption record the profile picks, as an entry with the record's effective window. An impl may change
    dwell (extra and cap, per stop), running time (running and bound, per segment) or the trip's status
    (cancels and skips). A part applies to a trip when the trip's service date is in its entry's [start, end);
    the impl checks the rest."""

    def __init__(self, profile, seed, registry=None, records=None):
        registry = profiles.FACTORS if registry is None else registry
        self.parts = []
        picked = records.picked(profile, profiles.NAMED) if records is not None else {}
        for e in profile.entries:
            if e.factor in picked:
                continue                         # a record, added below with its own window
            factor = registry.get(e.factor)
            if factor is None or factor.impl is None:
                raise NotImplementedError(f"the factor {e.factor} is not built")
            self.parts.append((e, factor.impl, dict(e.settings), profile.factor_seed(e.factor, seed)))
        for rid in sorted(picked, key=str.encode):
            rec = records.timeline(rid)
            if rec is None:
                continue                         # an alert: no part of the timeline
            own = picked[rid]
            self.parts.append((profiles.Entry(rid, (), rec.start, rec.end), records.impls[rid], {},
                               seed if own is None else own))
        self.picked = frozenset(picked)
        self._active = {}
        self._bounds = {}

    def active(self, date):
        """The parts that apply on a service date (ordinal), as a tuple of indices into parts."""
        got = self._active.get(date)
        if got is None:
            ymd = datetime.date.fromordinal(date).isoformat()
            got = self._active[date] = tuple(k for k, (e, *_) in enumerate(self.parts) if e.applies(ymd))
        return got

    def detour(self, x, active):
        """The detour impl that applies to a trip among the active parts, or None. Validation keeps it to one."""
        for k in active:
            impl = self.parts[k][1]
            if hasattr(impl, "modified") and impl.applies(x):
                return impl
        return None

    def trip(self, x, date, active):
        """(cancelled, skip, y) for one trip on a service date (YYYYMMDD), by composition steps 2 to 4: y is the
        trip as it runs, its modified trip when a detour applies, and skip is a boolean per stop of y, or None."""
        cancelled, skip = self.status(x, date, active)
        if cancelled:
            return True, None, x
        det = self.detour(x, active)
        if det is None:
            return False, skip, x
        y = det.modified(x, lambda **kw: TripTimes(x.trip, x.block, mode=x.mode, **kw))
        if skip is not None:
            skip = tuple(o is not None and skip[o] for o in y.orig)
            skip = skip if any(skip) else None
        return False, skip, y

    def status(self, x, date, active):
        """(cancelled, skip) for one trip on a service date (YYYYMMDD): whether any active cancellation cancels
        it whole, and else the stops any of them skips, a boolean per stop, or None when none is skipped
        (specs/behaviors/disruption.md#composition, steps 2 and 3)."""
        skip = None
        for k in active:
            _, impl, _, seed = self.parts[k]
            if not hasattr(impl, "cancels"):
                continue
            if impl.cancels(x, date, seed):
                return True, None
            got = impl.skips(x, date, seed)
            if got is not None:
                skip = got if skip is None else tuple(a or b for a, b in zip(skip, got))
        return False, skip

    def extra(self, x, date, active):
        """Seconds added to each stop's dwell by the active factors together; date is YYYYMMDD."""
        out = [0] * len(x.arr)
        for k in active:
            _, impl, settings, seed = self.parts[k]
            if hasattr(impl, "extra"):
                for i, e in enumerate(impl.extra(x, date, seed, settings)):
                    out[i] += e
        return out

    def running(self, x, date, active):
        """Seconds added to each segment's running time by the active factors together, n - 1 of them."""
        out = [0] * (len(x.arr) - 1)
        for k in active:
            _, impl, _, seed = self.parts[k]
            if hasattr(impl, "running"):
                for i, e in enumerate(impl.running(x, date, seed)):
                    out[i] += e
        return out

    def cap(self, x, active):
        """The most the active factors together add to any one dwell of the trip."""
        return sum(self.parts[k][1].cap(x, self.parts[k][2]) for k in active if hasattr(self.parts[k][1], "cap"))

    def bound(self, x, active):
        """The most the active factors together add to the trip's lateness: dwell caps at every intermediate
        stop, and every running-time bound."""
        return self.cap(x, active) * (len(x.arr) - 2) + sum(
            self.parts[k][1].bound(x) for k in active if hasattr(self.parts[k][1], "bound"))

    def bounds(self, model, block, active):
        """(bound, resets) for a block under the active parts, every draw taken at its cap.

        bound is the most its vehicle can be late arriving at the end of its last trip. resets are the
        indices of the trips that certainly start on time whatever the draws: the first, and each one
        whose turnaround is at least the most the trip before it can be late. A walk may start at any of
        them with no lateness carried in, and gives the same times as a walk from the first trip."""
        got = self._bounds.get((block.block_id, active))
        if got is None:
            b, prev, resets = 0, None, []
            for k, trip in enumerate(block.trips):
                x = model.trip_times[trip.trip_id]
                carry = 0 if prev is None else max(0, b - (x.dep[0] - prev.arr[-1]))
                if carry == 0:
                    resets.append(k)
                b = carry + self.bound(x, active)
                prev = x
            got = self._bounds[(block.block_id, active)] = (b, tuple(resets))
        return got


@dataclass(frozen=True)
class DetourAt:
    """One detour in one direction in the trip updates feed at a moment (specs/behaviors/disruption.md#detours)."""
    record: object        # disruptions.DetourRecord
    plan: object          # detours.Plan
    dates: tuple          # service dates, YYYYMMDD
    trip_ids: tuple       # sorted by bytes
    alert: str = None     # the attached alert's id


@dataclass(frozen=True)
class State:
    t: int
    vehicles: tuple       # Vehicle of every block between its pull-out and its last arrival, any activity, by id
    trips: tuple          # Prediction, sorted by entity id
    alerts: tuple = ()    # (disruptions.AlertRecord, [(start, end or None), ...]) in force or coming, by id
    detours: tuple = ()   # DetourAt in force or coming within seven days


def _published(d):
    """Metres with one decimal, as stop_times.txt writes them, back as a number."""
    return float(f"{d:.1f}")


class Model:
    """The schedule indexed for random access by time. Built once; read only afterwards."""

    def __init__(self, s):
        self.schedule = s
        routes = {r.route_id: r for r in s.routes}
        self.services = s.services
        self.disruptions = s.disruptions  # disruptions.Disruptions, or None
        # The factors a profile string may name: the rule factors and the disruption records.
        self.factors = dict(profiles.FACTORS)
        for name in (s.disruptions.factor_names() if s.disruptions is not None else ()):
            self.factors[name] = profiles.Factor(name)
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
                    tuple(_published(st.dist) for st in t.stop_times), route.mode))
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

    def dates(self, t, back=None):
        """(service date ordinal, seconds after its midnight, service id) for every service that may be running at t.

        back is how many days before t's date to look; by default enough for the schedule's latest arrival."""
        today = t // DAY + EPOCH
        out = []
        for ordinal in range(today - (self.back if back is None else back), today + self.ahead + 1):
            for sid in self.active(ordinal):
                out.append((ordinal, t - day_midnight(ordinal), sid))
        return out

    # -- the state

    def state(self, t, profile="baseline", seed=None):
        """The state of SimTA at the effective time t (specs/behaviors/determinism.md).

        profile is a profiles.Profile or a profile string; seed defaults to the profile's pinned seed.
        A profile with no factors makes no draws and ignores the seed."""
        if isinstance(profile, str):
            profile = profiles.parse(profile, self.factors)
        if t % STEP:
            raise ValueError(f"t={t} is not a multiple of the update step")
        seed = profile.pinned_seed if seed is None else seed
        perturb = self.perturbation(profile, seed)
        back = None
        if perturb is not None:
            # Late vehicles can still be on the road after the schedule's last arrival.
            every = tuple(range(len(perturb.parts)))
            latest = max(b.end + perturb.bounds(self, b, every)[0] for bs in self.blocks.values() for b in bs)
            back = max(self.back, latest // DAY)
        vehicles, preds = [], []
        for date, s, sid in self.dates(t, back):
            # The factors whose entries apply on this service date; none is the schedule exactly.
            on = (perturb, perturb.active(date)) if perturb is not None and perturb.active(date) else None
            for block in self.blocks.get(sid, ()):
                if block.start > s + WINDOW:
                    continue                     # no trip of it starts within the window, and it is not out yet
                if block.end + (on[0].bounds(self, block, on[1])[0] if on else 0) <= s:
                    continue                     # done for certain, without walking it
                v, ps = self.block_at(block, date, s, on)
                if v is not None:
                    vehicles.append(v)
                preds.extend(ps)
        vehicles.sort(key=lambda v: v.block.block_id.encode())
        preds.sort(key=lambda p: trip_entity_id(p).encode())
        alerts, dets = (), ()
        if perturb is not None and self.disruptions is not None:
            alerts = tuple(self.disruptions.alerts_at(t, perturb.picked, self.active))
            dets = tuple(self.detours_at(t, perturb, self.back if back is None else back))
        return State(t, tuple(vehicles), tuple(preds), alerts, dets)

    def detours_at(self, t, perturb, back):
        """The detours of the profile in force or coming at t, one per record and direction
        (specs/behaviors/disruption.md#detours): service dates from the earliest whose blocks can still be on
        the road to the last that starts within seven days, and the trips detoured on them."""
        d = self.disruptions
        today = t // DAY + EPOCH
        out = []
        for rid in sorted(perturb.picked, key=str.encode):
            rec = d.detours.get(rid)
            if rec is None or t < day_midnight(datetime.date.fromisoformat(rec.start).toordinal()):
                continue
            impl = d.impls[rid]
            dates = []
            for ordinal in range(today - back, (t + HORIZON - 1) // DAY + EPOCH + 1):
                ymd = datetime.date.fromordinal(ordinal).isoformat()
                if day_midnight(ordinal) >= t + HORIZON or not rec.window.applies(ymd):
                    continue
                sids = [sid for sid in self.active(ordinal) if rec.services is None or sid in rec.services]
                if sids:
                    dates.append((ordinal, sids))
            alert = next((a.id for a in d.alerts.values() if a.attach == rid), None)
            for route in self.schedule.routes:
                for pattern in route.patterns:
                    plan = impl.plan(pattern)
                    if plan is None:
                        continue
                    ids, used = set(), []
                    for ordinal, sids in dates:
                        got = set().union(*(impl.trip_ids(pattern, sid, self.times.get(sid, ())) for sid in sids))
                        if got:
                            ids |= got
                            used.append(start_date(ordinal))
                    if ids:
                        out.append(DetourAt(rec, plan, tuple(used), tuple(sorted(ids, key=str.encode)), alert))
        return out

    def perturbation(self, profile, seed):
        """The profile's factors ready to apply, or None for a profile with none (baseline): no draws at all."""
        records = self.disruptions
        if not profile.entries and (records is None or not records.picked(profile, profiles.NAMED)):
            return None
        return Perturbation(profile, seed, records=records)

    def runs(self, block, date, on=None, start=0):
        """A block's trips as they actually run on a service date, in order (specs/behaviors/dwell-scatter.md).

        Lateness grows by the extra running time on each segment and the extra dwell at each intermediate
        stop, and shrinks by a short dwell, never below zero: no vehicle leaves a stop before its scheduled
        departure (specs/behaviors/disruption.md#the-actual-timeline). The turnaround before the next trip
        absorbs lateness up to the scheduled gap; the rest carries into it. on is (Perturbation, its parts active on the date), or None for the schedule.
        A cancelled trip is given with cancelled set and the schedule's times: it has no timeline, and the
        next trip that runs takes its carry from the last one that ran, over the whole gap. A skipped stop
        has no dwell: the vehicle passes it at its arrival, and its lateness may be below zero until the next
        stop it serves.
        start is the index of the first trip to give, which must be a reset (Perturbation.bounds): it
        starts with no lateness carried in."""
        ymd = start_date(date)
        prev = None                              # the last trip that ran
        for trip in block.trips[start:]:
            x = self.trip_times[trip.trip_id]
            if on is None:
                yield Run(x, x.arr, x.dep, (0,) * len(x.arr))
                continue
            n = len(x.arr)
            cancelled, skip, y = on[0].trip(x, ymd, on[1])
            if cancelled:
                yield Run(x, x.arr, x.dep, (0,) * n, True)
                continue
            extra = on[0].extra(x, ymd, on[1])
            run = on[0].running(x, ymd, on[1])
            if y is not x:
                # The modified trip: draws by original stop, delays on original segments only.
                o = y.orig
                extra = [extra[i] if i is not None else 0 for i in o]
                run = [run[o[k]] if o[k] is not None and o[k + 1] == o[k] + 1 else 0 for k in range(len(o) - 1)]
                x, n = y, len(y.arr)
            late = [0 if prev is None else max(0, prev.late[-1] - (x.dep[0] - prev.x.arr[-1]))]
            alpha = [late[0]]                    # lateness arriving at each stop
            for i in range(1, n - 1):
                alpha.append(late[-1] + run[i - 1])
                if skip is not None and skip[i]:
                    late.append(alpha[-1] - (x.dep[i] - x.arr[i]))     # passes without stopping
                else:
                    late.append(max(0, alpha[-1] + max(extra[i], x.arr[i] - x.dep[i])))
            alpha.append(late[-1] + run[n - 2])
            late.append(alpha[-1])
            arr = tuple(x.arr[i] + alpha[i] for i in range(n))
            dep = tuple(x.dep[i] + late[i] for i in range(n))
            prev = Run(x, arr, dep, tuple(late), False, skip)
            yield prev

    def block_at(self, block, date, s, on=None):
        """The block's vehicle at s seconds after its service date's midnight (None before its pull-out or
        after its last arrival), and the predictions for its trips not yet finished that start within the
        window. A cancelled trip is predicted while s is before its scheduled last arrival."""
        prev = run = None
        preds = []
        k = self.walk_start(block, s, on)
        for r in self.runs(block, date, on, k):
            if r.cancelled:
                if r.x.arr[-1] > s and r.x.dep[0] <= s + WINDOW:
                    preds.append(Prediction(r.x, date, 0, cancelled=True))
                prev = None                      # no turnaround across a cancelled trip
            elif r.arr[-1] > s:
                run = r
                break
            else:
                prev = r
            k += 1
        if run is None:
            return None, preds
        vehicle = self._vehicle(block, date, s, run, prev) if block.start <= s else None
        x = run.x
        n = len(x.arr)
        first = bisect.bisect_right(run.dep, s)
        stopped = 0 < first < n and run.arr[first] <= s
        if first == 0:
            delay = run.late[0]                  # waiting at the first stop: it leaves when it is ready
        elif stopped:
            # Stopped at an intermediate stop: the scheduled dwell from its arrival, never before the
            # scheduled departure, and never before now.
            delay = max(x.dep[first], run.arr[first] + x.dep[first] - x.arr[first], s) - x.dep[first]
        else:
            # In transit: its lateness leaving the last stop plus the extra running time of the segment it
            # is on, which its speed shows: the actual arrival at the next stop.
            delay = run.arr[first] - x.arr[first]
        if x.dep[0] <= s + WINDOW:
            arr, dep, end = project(x, run.skip, first, delay)
            if stopped:
                arr[first] = run.arr[first]      # it has arrived: the actual time
            preds.append(Prediction(x, date, first, vehicle, delay, tuple(arr), tuple(dep), skip=run.skip))
        else:
            end = project(x, run.skip, first, delay)[2]
        ymd = start_date(date)
        for trip in block.trips[k + 1:]:
            nx = self.trip_times[trip.trip_id]
            if nx.dep[0] > s + WINDOW:
                break
            cancelled, skip, nx = on[0].trip(nx, ymd, on[1]) if on is not None else (False, None, nx)
            if cancelled:
                preds.append(Prediction(nx, date, 0, cancelled=True))
                continue
            delay = max(0, end - (nx.dep[0] - x.arr[-1]))
            arr, dep, end = project(nx, skip, 0, delay)
            preds.append(Prediction(nx, date, 0, None, delay, tuple(arr), tuple(dep), skip=skip))
            x = nx
        return vehicle, preds

    def vehicle_at(self, block, date, s, on=None):
        """What a block's vehicle is doing at s seconds after its service date's midnight, whether or not
        it is in service (specs/feeds/gtfs-realtime.md#vehicles-in-service)."""
        if s < block.start:
            return Vehicle(block, date, OUT_OF_SERVICE)
        prev = None
        for run in self.runs(block, date, on, self.walk_start(block, s, on)):
            if run.cancelled:
                prev = None
            elif run.arr[-1] > s:
                return self._vehicle(block, date, s, run, prev)
            else:
                prev = run
        return Vehicle(block, date, OUT_OF_SERVICE)

    def walk_start(self, block, s, on=None):
        """Where a walk of the block for the moment s may start: the last reset that departs by s.

        Every trip before it has certainly finished by s, and the vehicle cannot be waiting at its first
        stop, so nothing earlier is needed. Under the baseline every trip is a reset."""
        if on is None:
            return max(0, bisect.bisect_right(block.deps, s) - 1)
        resets = on[0].bounds(self, block, on[1])[1]
        k = 0
        for r in resets:
            if block.deps[r] > s:
                break
            k = r
        return k

    def _vehicle(self, block, date, s, run, prev):
        """The vehicle on run, the first trip of its block whose actual last arrival is after s; prev is the
        trip before it, if any."""
        x = run.x
        if s < run.dep[0]:
            if prev is not None and run.dep[0] - prev.arr[-1] <= MAX_TURNAROUND:
                activity = TURNAROUND
            elif run.dep[0] - block.pull_out <= s:
                activity = PULLING_OUT
            else:
                activity = PARKED
            i, status, dist, speed = 0, STOPPED_AT, x.dist[0], 0.0
        else:
            i = bisect.bisect_right(run.arr, s) - 1      # the last stop arrived at
            if s < run.dep[i]:
                status, dist, speed = STOPPED_AT, x.dist[i], 0.0
            else:
                span = run.arr[i + 1] - run.dep[i]
                speed = (x.dist[i + 1] - x.dist[i]) / span
                dist = x.dist[i] + (x.dist[i + 1] - x.dist[i]) * (s - run.dep[i]) / span
                i, status = i + 1, IN_TRANSIT_TO
            activity = ON_TRIP
        lon, lat, bearing = point_along(x.path, dist)
        return Vehicle(block, date, activity, x, i, status, dist, lat, lon, bearing, speed)


def project(x, skip, first, delay):
    """Predicted ([arrival], [departure], lateness at the last stop) of a trip from the stop `first` on,
    from the delay it has there (specs/behaviors/disruption.md#cancellations): scheduled dwells and running
    times, except that a skipped stop has no dwell, and a served stop never departs before its schedule.
    Entries before `first` are the scheduled times plus the delay, and are never reported."""
    n = len(x.arr)
    arr = [a + delay for a in x.arr]
    dep = [d + delay for d in x.dep]
    late = delay
    for i in range(first, n):
        arr[i] = x.arr[i] + late
        if skip is not None and skip[i]:
            late -= x.dep[i] - x.arr[i]          # passes without stopping
        elif i < n - 1:
            late = max(0, late)                  # a served stop holds it to its scheduled departure
        dep[i] = x.dep[i] + late
    return arr, dep, late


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
        i, status = v.stop, v.status
        if v.trip.orig is not None:
            # A detoured vehicle reports its original trip's stops: on the path, in transit to the rejoin stop.
            i = v.trip.orig[v.stop]
            if i is None:
                i, status = v.trip.mod.plan.last, IN_TRANSIT_TO
        vp.current_stop_sequence = i + 1
        vp.stop_id = v.trip.trip.stop_times[i].stop.stop_id
        vp.current_status = status
        vp.timestamp = st.t
    return msg


def _stop_update(tu, seq, stop_id, p, i, arr, dep, midnight):
    """One stop time update: p's prediction at stop i of its trip, against the scheduled arr and dep."""
    u = tu.stop_time_update.add()
    u.stop_sequence = seq
    u.stop_id = stop_id
    if p.skip is not None and p.skip[i]:
        u.schedule_relationship = rt.TripUpdate.StopTimeUpdate.SKIPPED
        return                           # passes without stopping: no times
    u.arrival.time = midnight + p.arr[i]
    u.arrival.delay = p.arr[i] - arr
    u.departure.time = midnight + p.dep[i]
    u.departure.delay = p.dep[i] - dep
    u.schedule_relationship = rt.TripUpdate.StopTimeUpdate.SCHEDULED


def _trip_update(tu, p, t):
    """The TripUpdate of a trip as scheduled; for a detoured trip, the fallback on its own trip id, with the
    stops it does not serve SKIPPED until it leaves its shape (specs/behaviors/disruption.md#detours)."""
    x = p.trip
    _trip(tu.trip, x, p.date)
    if p.cancelled:
        tu.trip.schedule_relationship = rt.TripDescriptor.CANCELED
        tu.timestamp = t
        return                           # no vehicle, no delay and no stop time updates
    if p.vehicle is not None and p.vehicle.in_service:
        _vehicle_desc(tu.vehicle, x.block)
    tu.timestamp = t
    midnight = day_midnight(p.date)
    if x.mod is None:
        tu.delay = p.delay
        for i in range(p.first, len(x.arr)):
            _stop_update(tu, i + 1, x.stop(i).stop_id, p, i, x.arr[i], x.dep[i], midnight)
        return
    base, plan, rejoin = x.base, x.mod.plan, x.mod.rejoin
    tu.delay = p.delay + (x.mod.record.delay if p.first >= rejoin else 0)
    where = {o: k for k, o in enumerate(x.orig) if o is not None}
    for i in range(len(base.arr)):
        stop_id = base.trip.stop_times[i].stop.stop_id
        if plan.first < i < plan.last:
            if p.first <= plan.first:    # not served, and listed until it leaves its shape
                u = tu.stop_time_update.add()
                u.stop_sequence = i + 1
                u.stop_id = stop_id
                u.schedule_relationship = rt.TripUpdate.StopTimeUpdate.SKIPPED
            continue
        k = where[i]
        if k >= p.first:
            _stop_update(tu, i + 1, stop_id, p, k, base.arr[i], base.dep[i], midnight)


def _modified_update(tu, p, t):
    """The modified trip's TripUpdate: selected by modified_trip, numbered 1 to m over the modified trip."""
    x = p.trip
    sel = tu.trip.modified_trip
    sel.modifications_id = x.mod.plan.entity_id
    sel.affected_trip_id = x.trip.trip_id
    sel.start_date = start_date(p.date)
    tu.trip.schedule_relationship = rt.TripDescriptor.SCHEDULED
    if p.vehicle is not None and p.vehicle.in_service:
        _vehicle_desc(tu.vehicle, x.block)
    tu.timestamp = t
    tu.delay = p.delay
    midnight = day_midnight(p.date)
    for i in range(p.first, len(x.arr)):
        _stop_update(tu, i + 1, x.stop(i).stop_id, p, i, x.arr[i], x.dep[i], midnight)


def _trip_modifications(tm, d):
    sel = tm.selected_trips.add()
    sel.trip_ids.extend(d.trip_ids)
    sel.shape_id = d.plan.shape.shape_id
    tm.service_dates.extend(d.dates)
    m = tm.modifications.add()
    rec, plan = d.record, d.plan
    m.start_stop_selector.stop_sequence = plan.first + 2
    m.start_stop_selector.stop_id = plan.not_served[0].stop_id
    m.end_stop_selector.stop_sequence = plan.last
    m.end_stop_selector.stop_id = plan.not_served[-1].stop_id
    m.propagated_modification_delay = rec.delay
    for st, travel in zip(plan.rep_stops, plan.rep_travel):
        r = m.replacement_stops.add()
        r.travel_time_to_stop = travel
        r.stop_id = st.stop_id
    if d.alert is not None:
        m.service_alert_id = d.alert
    m.last_modified_time = day_midnight(datetime.date.fromisoformat(rec.added).toordinal())


def _stop(e, stop):
    """A temporary stop's Stop entity: the fields stops.txt gives a bus stop (specs/behaviors/disruption.md#detours)."""
    e.stop_id = stop.stop_id
    _text(e.stop_name, stop.name)
    e.stop_lat = stop.lat
    e.stop_lon = stop.lon


def trip_updates(model, st):
    """TripUpdates, with the TripModifications, Shape and Stop entities of the detours in force or coming, all
    sorted by entity id (specs/feeds/gtfs-realtime.md)."""
    msg = rt.FeedMessage()
    _header(msg, st.t)
    out = []                             # (entity id, kind, item)
    for p in st.trips:
        out.append((trip_entity_id(p), "tu", p))
        if p.trip.mod is not None:
            out.append((f"{trip_entity_id(p)}/{p.trip.mod.record.id}", "modified", p))
    stops = {}
    for d in st.detours:
        out.append((d.plan.entity_id, "tm", d))
        out.append((d.plan.shape.shape_id, "shape", d))
        for s in d.record.temporary:
            stops[s.stop_id] = s
    out.extend((sid, "stop", s) for sid, s in stops.items())
    for eid, kind, item in sorted(out, key=lambda o: o[0].encode()):
        e = msg.entity.add()
        e.id = eid
        if kind == "tu":
            _trip_update(e.trip_update, item, st.t)
        elif kind == "modified":
            _modified_update(e.trip_update, item, st.t)
        elif kind == "tm":
            _trip_modifications(e.trip_modifications, item)
        elif kind == "stop":
            _stop(e.stop, item)
        else:
            e.shape.shape_id = item.plan.shape.shape_id
            e.shape.encoded_polyline = detours.encode_polyline(item.plan.shape.shape)
    return msg


def _text(ts, text):
    tr = ts.translation.add()
    tr.text = text
    tr.language = "en"


def alerts(model, st):
    """One entity per alert in force or coming at t (specs/behaviors/disruption.md#service-alerts)."""
    msg = rt.FeedMessage()
    _header(msg, st.t)
    for a, periods in st.alerts:
        e = msg.entity.add()
        e.id = a.id
        al = e.alert
        for start, end in periods:
            p = al.active_period.add()
            p.start = start
            if end is not None:
                p.end = end
        for route_id, stop_id in a.entities:
            sel = al.informed_entity.add()
            if route_id:
                sel.route_id = route_id
            if stop_id:
                sel.stop_id = stop_id
        al.cause = rt.Alert.Cause.Value(a.cause)
        al.effect = rt.Alert.Effect.Value(a.effect)
        if a.url:
            _text(al.url, a.url)
        _text(al.header_text, a.header)
        _text(al.description_text, a.description)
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
