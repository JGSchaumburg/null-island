"""The vehicle day: each block's deadheads around and between its trips, and where a vehicle is on one
(specs/behaviors/non-revenue.md#the-vehicle-day).

A vehicle's day is its block's trips framed by deadheads. A pull-out leaves the depot to reach the first stop
`pull_out_s` before the first departure, a pull-in leaves the last stop at the last arrival, and each gap between
two trips that run is a turnaround, a mid-day pull-in and pull-out, a layover or a reposition by the gap rules.
The paths are the depots' (null_island.deadheads for buses, null_island.tracks for trains). The plan is world
data: the same under every profile and seed. Under a profile a deadhead takes the factors a trip on the same
street or track takes, with draws keyed by the deadhead (specs/behaviors/non-revenue.md#factors-on-a-deadhead).

The walk of a block's day is realtime.Model.walk; this module plans the deadheads and times one as it runs.

    from null_island import schedule, vehicle_day, world
    w = world.load(".")
    plan = vehicle_day.Plan(w, schedule.build(w))
    link = plan.link(trip_a, trip_b)          # how the vehicle gets from one trip to the next
"""
import bisect
import math
from dataclasses import dataclass

from . import deadheads as deadheads_
from . import disruptions
from . import fleet as fleet_
from . import keyed_random, running_time
from . import tracks as tracks_

M_PER_DEG = 111_320       # the distance rule (specs/world/format.md#the-distance-rule)
MAX_TURNAROUND = 1200     # max_turnaround_s: a gap at most this long at one place is a turnaround
MIN_LAYUP = 1800          # min_layup_s: a shorter stay at the depot is not worth the drive

PULL_OUT, PULL_IN, REPOSITION = "pull-out", "pull-in", "reposition"   # the kinds of deadhead
TURNAROUND, LAYOVER, DEPOT = "turnaround", "layover", "depot"         # how a gap is spent, with REPOSITION


def round_half_up(x):
    return math.floor(x + 0.5)


@dataclass(frozen=True)
class Piece:
    """A stretch of a deadhead's path at one speed: a bus's run on one segment, or a train's on one track."""
    s0: float             # metres along the path's points where it starts, and where it ends
    s1: float
    ident: str            # the segment id, or the track id (line/<id> or track/<id>)
    length: float         # its own length in metres, which its running time is taken from
    speed_kmh: float = 0  # a train's speed on it; a bus's comes from the typical day


@dataclass(frozen=True)
class Way:
    """A deadhead's path, the same under every profile: its points, its pieces and what it passes."""
    kind: str             # pull-out, pull-in or reposition
    depot: str            # depot/<slug>
    frm: str              # where it leaves: the depot id, or a stop's or station's world id
    to: str               # where it goes
    mode: str             # bus, rail or subway
    shape: tuple          # (lon, lat) points, in travel order: what realtime.point_along reads
    shape_dist: tuple     # metres along them by the distance rule
    pieces: tuple         # Piece, in travel order
    crossings: tuple      # (metres along, what): a bus's crossings mid-path (an intersection id), and a train's
                          # reversals ("reverse"), where it stands to change ends
    stations: tuple       # (station id, metres along, index of the first piece after it), a train's only
    reverse_s: int = 0    # a train's change-of-ends time at each reversal: its yard's reverse_s

    @property
    def key(self):
        return (self.kind, self.depot, self.frm, self.to)

    @property
    def runs(self):
        """A bus's (segment id, forward) of each piece, in order."""
        return tuple(p.ident for p in self.pieces)


@dataclass(frozen=True)
class Base:
    """A way's planned timing in a service and a period."""
    piece_s: tuple        # exact seconds of each piece
    hold_s: tuple         # exact seconds held at each crossing: the typical signal's expected wait
    exact: float
    planned: int          # whole seconds, rounded half up once


@dataclass(frozen=True)
class Link:
    """How a vehicle spends the gap between two trips that run, decided on scheduled times."""
    kind: str             # TURNAROUND, LAYOVER, DEPOT or REPOSITION
    ways: tuple = ()      # (pull-in, pull-out) for DEPOT, (reposition,) for REPOSITION
    planned: tuple = ()   # their planned whole seconds


@dataclass(frozen=True)
class Move:
    """A deadhead as it runs on a service date. Times are seconds after the service date's midnight."""
    kind: str
    way: Way
    trip: object          # the realtime.TripTimes it serves: the trip it leads to, or a pull-in's trip before it
    planned_dep: int
    planned_arr: int
    dep: int
    arr: int
    steps: tuple          # (t0, t1, s0, s1) in time order; a hold has s0 == s1
    planned_steps: tuple  # the same on the planned time, from planned_dep

    @property
    def late(self):
        """Arrival lateness against the plan."""
        return self.arr - self.planned_arr

    def at(self, s):
        """(metres along the path, speed in m/s) at s, from its departure to its arrival."""
        return _along(self.steps, s)

    def rest(self, s):
        """The planned seconds still to run from where it is at s: the rest of its path on the planned time."""
        dist, _ = self.at(s)
        steps = self.planned_steps
        for t0, t1, s0, s1 in steps:
            if s1 > s0 and s0 <= dist < s1:
                return self.planned_arr - (t0 + (t1 - t0) * (dist - s0) / (s1 - s0))
        return 0.0 if dist >= self.way.shape_dist[-1] else self.planned_arr - self.planned_dep


def _along(steps, s):
    if not steps:
        return 0.0, 0.0
    starts = [st[0] for st in steps]
    k = max(0, bisect.bisect_right(starts, s) - 1)
    t0, t1, s0, s1 = steps[k]
    if s >= t1:
        return s1, 0.0
    if t1 == t0 or s1 == s0:
        return s0, 0.0
    return s0 + (s1 - s0) * (s - t0) / (t1 - t0), (s1 - s0) / (t1 - t0)


def _cumulative(coords):
    out = [0.0]
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        out.append(out[-1] + math.hypot((x1 - x0) * M_PER_DEG, (y1 - y0) * M_PER_DEG))
    return tuple(out)


def _place(stop):
    """The world id of a schedule.Stop's place: station/<id> for a platform, stop/<id> for a bus stop."""
    return stop.place


class Plan:
    """The vehicle day's deadheads of a world, planned once and read only afterwards."""

    def __init__(self, w, sched):
        self.sched = sched
        self.fleet = fleet_.build(w, sched)
        self.bus = deadheads_.build(w, sched=sched)
        self.traffic = self.bus.traffic
        self.tracks = tracks_.build(w)
        self.routes = {r.route_id: r for r in sched.routes}
        self.pull_out_s = {m: r["pull_out_s"] for m, r in sched.modes.items()}
        self.periods = [p for _, _, p in self.bus.periods]
        self._ways, self._base, self._links, self._legs, self._blocks = {}, {}, {}, {}, {}
        self.memo = {}            # for the bound: values that depend only on the world and a part's impl

    def depot(self, route_id):
        """The fleet.Depot that serves a route or line, or None."""
        return self.fleet.by_route.get(route_id)

    def period_at(self, moment):
        return self.bus.period_at(moment)

    # -- ways

    def way(self, kind, depot, frm, to):
        """The Way of a pull-out (frm the depot), pull-in (to the depot) or reposition, or None without a path."""
        key = (kind, depot.id, frm, to)
        if key not in self._ways:
            self._ways[key] = self._way(kind, depot, frm, to)
        return self._ways[key]

    def _way(self, kind, depot, frm, to):
        if depot.mode == "bus":
            if kind == PULL_OUT:
                dh = self.bus.pull_out(depot.id, to)
            elif kind == PULL_IN:
                dh = self.bus.pull_in(depot.id, frm)
            else:
                dh = self.bus.reposition(frm, to)
            if dh is None:
                return None
            coords = dh.coords
            cum = _cumulative(coords)
            total = dh.path.length
            f = cum[-1] / total if total > 0 else 1.0
            pieces = tuple(Piece(r.start_m * f, r.end_m * f, (r.segment, r.forward), r.end_m - r.start_m)
                           for r in dh.path.runs)
            crossings = tuple((c.at_m * f, c.intersection) for c in dh.path.mid_trip())
            return Way(kind, depot.id, frm, to, "bus", coords, cum, pieces, crossings, ())
        if kind == PULL_OUT:
            dh = self.tracks.deadheads.get((depot.id, to))
        elif kind == PULL_IN:
            dh = self.tracks.deadheads.get((depot.id, frm))
            dh = dh.reverse() if dh is not None else None
        else:
            dh = self.tracks.between(depot.id, frm, to)
        if dh is None:
            return None
        coords = dh.coords
        cum = _cumulative(coords)
        total = math.fsum(p.length_m for p in dh.pieces)
        f = cum[-1] / total if total > 0 else 1.0
        pieces, at = [], 0.0
        for p in dh.pieces:
            pieces.append(Piece(at * f, (at + p.length_m) * f, p.track, p.length_m, p.speed_kmh))
            at += p.length_m
        stations = tuple((sid, math.fsum(p.length_m for p in dh.pieces[:k]) * f, k) for sid, k in dh.at)
        reversals = tuple((pieces[k].s0, "reverse") for k in dh.reversals)
        return Way(kind, depot.id, frm, to, depot.mode, coords, cum, tuple(pieces), reversals, stations, dh.reverse_s)

    def base(self, way, service, period):
        """The planned Base of a way in a service and a period. A bus's pieces run at the typical day's speed and
        it holds for each signal's expected wait, summed in the order null_island.deadheads sums them; a train's
        at its pieces' speeds, summed exactly."""
        key = (way.key, service, period)
        got = self._base.get(key)
        if got is None:
            if way.mode == "bus":
                piece_s = []
                for p in way.pieces:
                    sp = self.traffic.speed(p.ident[0], service, period)
                    # A world with no typical day (before traffic-records) runs at the bus mode's speed.
                    kmh = sp.kmh if sp is not None else self.sched.modes["bus"]["speed_kmh"]
                    piece_s.append(p.length / (kmh / 3.6))
                hold_s = [deadheads_.expected_wait(self.traffic.signal(i, service, period)) for _, i in way.crossings]
                exact = _bus_total(piece_s, hold_s)
            else:
                piece_s = [p.length / (p.speed_kmh / 3.6) for p in way.pieces]
                hold_s = [float(way.reverse_s)] * len(way.crossings)
                exact = math.fsum(piece_s + hold_s)
            got = self._base[key] = Base(tuple(piece_s), tuple(hold_s), exact, round_half_up(exact))
        return got

    def planned(self, way, service, moment):
        """The planned Base of a way whose period holds `moment`."""
        return self.base(way, service, self.period_at(moment))

    # -- the gap rules

    def link(self, a, b):
        """How a vehicle spends the gap from schedule.Trip a to schedule.Trip b, the next one of its block that
        runs: a turnaround, a mid-day pull-in and pull-out, a layover or a reposition (the gap rules)."""
        key = (id(a), id(b))                     # the schedule's trips live as long as the plan
        got = self._links.get(key)
        if got is None:
            got = self._links[key] = self._link(a, b)
        return got

    def _link(self, a, b):
        g = b.departure - a.arrival
        pa, pb = _place(a.stop_times[-1].stop), _place(b.stop_times[0].stop)
        if pa == pb and g <= MAX_TURNAROUND:
            return Link(TURNAROUND)
        depot = self.depot(a.route_id)
        if depot is None:
            return Link(LAYOVER)
        p = self.pull_out_s[self.routes[b.route_id].mode]
        win, wout = self.way(PULL_IN, depot, pa, depot.id), self.way(PULL_OUT, depot, depot.id, pb)
        if win is not None and wout is not None:
            tin = self.planned(win, a.service_id, a.arrival).planned
            tout = self.planned(wout, b.service_id, b.departure - p).planned
            if g >= tin + tout + p + MIN_LAYUP:
                return Link(DEPOT, (win, wout), (tin, tout))
        if pa == pb:
            return Link(LAYOVER)
        rep = self.way(REPOSITION, depot, pa, pb)
        if rep is None:
            return Link(LAYOVER)     # no path: it appears at the next trip's first stop, as before deadheads
        return Link(REPOSITION, (rep,), (self.planned(rep, a.service_id, a.arrival).planned,))

    # -- a block's possible deadheads, for the bound

    def block_ways(self, block):
        """Every Way the block's vehicle could run on some day: a pull-out to each trip's first stop, a pull-in
        from each trip's last stop, and a reposition between any two of those places."""
        got = self._blocks.get(block.block_id)
        if got is None:
            depot = self.depot(block.trips[0].route_id)
            ways = []
            if depot is not None:
                firsts = sorted({_place(t.stop_times[0].stop) for t in block.trips}, key=str.encode)
                lasts = sorted({_place(t.stop_times[-1].stop) for t in block.trips}, key=str.encode)
                ways += [self.way(PULL_OUT, depot, depot.id, s) for s in firsts]
                ways += [self.way(PULL_IN, depot, s, depot.id) for s in lasts]
                ways += [self.way(REPOSITION, depot, a, b) for a in lasts for b in firsts if a != b]
            ways = tuple(w for w in ways if w is not None)
            service = block.trips[0].service_id
            longest = max((self.base(w, service, p).planned for w in ways for p in self.periods or (None,)),
                          default=0)
            got = self._blocks[block.block_id] = (ways, longest)
        return got

    # -- delays on a deadhead

    def legs(self, delay, way):
        """((first stop's place, first piece, end piece), ...) of each leg of a delays record's stretch that the
        way runs end to end. A leg two of its routes share is listed once."""
        key = (delay.rec.id, way.key)
        got = self._legs.get(key)
        if got is None:
            got = self._legs[key] = tuple(self._delay_legs(delay.rec, way))
        return got

    def _delay_legs(self, rec, way):
        seen = set()
        for rid in sorted(rec.routes, key=str.encode):
            route = self.routes.get(rid)
            if route is None:
                continue
            for pattern in route.patterns:
                if rec.direction is not None and pattern.direction_id != rec.direction:
                    continue
                places = [st.place for st in pattern.stops]
                n = len(places)
                if rec.between is None:
                    ks = range(n - 1)
                else:
                    ends = rec.places(rid)
                    if not all(p in places for p in ends):
                        continue
                    i, j = sorted(places.index(p) for p in ends)
                    ks = range(i, j)
                for k in ks:
                    a, b = places[k], places[k + 1]
                    if (a, b) in seen:
                        continue
                    got = self._runs_leg(way, route, pattern, k)
                    if got is not None:
                        seen.add((a, b))
                        yield (a, *got)

    def _runs_leg(self, way, route, pattern, k):
        """(first piece, end piece) of the way's pieces that run leg k of a pattern end to end, or None."""
        a, b = pattern.stops[k].place, pattern.stops[k + 1].place
        if way.mode != "bus":
            names = [sid for sid, _, _ in way.stations]
            for i in range(len(names) - 1):
                if names[i] == a and names[i + 1] == b:
                    i0, i1 = way.stations[i][2], way.stations[i + 1][2]
                    if i1 > i0 and all(p.ident == route.route_id for p in way.pieces[i0:i1]):
                        return i0, i1
            return None
        path = self.bus.st.patterns.get(pattern.shape_id)
        if path is None:
            return None
        lo, hi = pattern.dist[k], pattern.dist[k + 1]
        leg = [(r.segment, r.forward) for r in path.runs if r.end_m > lo + 0.5 and r.start_m < hi - 0.5]
        runs = way.runs
        n = len(leg)
        if not n:
            return None
        for i in range(len(runs) - n + 1):
            if list(runs[i:i + n]) == leg:
                return i, i + n
        return None


def _bus_total(piece_s, hold_s):
    total = 0.0
    for t in piece_s:
        total += t
    for t in hold_s:
        total += t
    return total


def move(plan, kind, way, x, block_id, date_ymd, date_iso, service, moment, planned_dep, dep, on=None):
    """The Move of a way as it runs: leaving at dep, against its plan leaving at planned_dep. moment picks its
    period. x is the realtime.TripTimes it serves. on is (Perturbation, its parts active on the date), or None
    for the plan exactly (specs/behaviors/non-revenue.md#the-day-as-it-runs)."""
    period = plan.period_at(moment)
    base = plan.base(way, service, period)
    piece_s, hold_s = list(base.piece_s), list(base.hold_s)
    extra = [0.0] * len(piece_s)
    delayed = 0
    if on is not None:
        perturb, active = on
        trip_id = x.trip.trip_id
        streets, seeds = set(), {}
        for k in active:
            _, impl, _, seed = perturb.parts[k]
            if isinstance(impl, running_time.Delay):
                rec = impl.rec
                if rec.services is not None and service not in rec.services:
                    continue
                if rec.periods is not None and not any(a <= moment < b for a, b in rec.periods):
                    continue
                for place, i0, i1 in plan.legs(impl, way):
                    if rec.low == rec.high:
                        sec = rec.low
                    else:
                        u = keyed_random.uniform(seed, rec.id, block_id, date_ymd, kind, trip_id, place)
                        sec = running_time.seconds(u, rec.low, rec.high)
                    total = sum(p.length for p in way.pieces[i0:i1])
                    for i in range(i0, i1):
                        extra[i] += sec * (way.pieces[i].length / total) if total > 0 else sec / (i1 - i0)
                    delayed += sec
            elif isinstance(impl, disruptions.OnStreets):
                streets.add(impl.rec.id)
                seeds[impl.rec.id] = seed
        if streets and way.mode == "bus":
            passes = {}
            for i, p in enumerate(way.pieces):
                seg = p.ident[0]
                passes[seg] = passes.get(seg, 0) + 1
                sl = plan.traffic.slowdown(seg, service, period, date_iso, streets)
                if sl is None:
                    continue
                held, kmh = _draw(seeds[sl.record], sl.record, (block_id, date_ymd, kind, trip_id, seg, passes[seg]),
                                  sl.frequency, sl.low_kmh, sl.high_kmh)
                if held:
                    piece_s[i] = p.length / (kmh / 3.6)
            passes = {}
            for i, (_, iid) in enumerate(way.crossings):
                passes[iid] = passes.get(iid, 0) + 1
                wt = plan.traffic.wait(iid, service, period, date_iso, streets)
                if wt is None:
                    continue
                held, secs = _draw(seeds[wt.record], wt.record, (block_id, date_ymd, kind, trip_id, iid, passes[iid]),
                                   wt.frequency, wt.low, wt.high)
                hold_s[i] = secs if held else hold_s[i]
    exact = _bus_total(piece_s, hold_s) if way.mode == "bus" else math.fsum(piece_s + hold_s)
    actual = round_half_up(exact) + delayed
    times = [t + e for t, e in zip(piece_s, extra)]
    steps = _steps(way, times, hold_s, dep, actual - (exact + delayed))
    planned_steps = _steps(way, list(base.piece_s), list(base.hold_s), planned_dep, base.planned - base.exact)
    return Move(kind, way, x, planned_dep, planned_dep + base.planned, dep, dep + actual, steps, planned_steps)


def _draw(seed, record, fields, frequency, low, high):
    """(held, value) of one slowdown or wait pass: held when u0 < frequency, the value low + floor(u1 * (high -
    low + 1)). A record with frequency 1 and low equal to high makes no draw."""
    if frequency >= 1 and low == high:
        return True, low
    u0, u1, _, _ = keyed_random.uniforms(seed, record, *fields)
    if not (frequency >= 1 or u0 < frequency):
        return False, None
    return True, low + math.floor(u1 * (high - low + 1))


def _steps(way, piece_s, hold_s, dep, rounding):
    """(t0, t1, s0, s1) of each piece and hold in travel order from dep; the last piece takes the rounding."""
    if piece_s:
        piece_s[-1] += rounding
    holds = sorted(((s, k) for k, (s, _) in enumerate(way.crossings)), key=lambda h: h[0])
    out, t, h = [], float(dep), 0
    for i, p in enumerate(way.pieces):
        while h < len(holds) and holds[h][0] <= p.s0 + 1e-6:
            s, k = holds[h]
            out.append((t, t + hold_s[k], s, s))
            t += hold_s[k]
            h += 1
        out.append((t, t + piece_s[i], p.s0, p.s1))
        t += piece_s[i]
    while h < len(holds):
        s, k = holds[h]
        out.append((t, t + hold_s[k], s, s))
        t += hold_s[k]
        h += 1
    return tuple(out)


def way_bound(plan, way, perturb, active, service):
    """The most the active parts can make a way late: every delay leg at its high, every slowdown-matched piece
    at the slowest speed of any slowdown that can hold it, every wait-matched crossing at its longest."""
    b = 0.0
    for k in active:
        _, impl, _, _ = perturb.parts[k]
        if isinstance(impl, running_time.Delay):
            rec = impl.rec
            if rec.services is not None and service not in rec.services:
                continue
            b += rec.high * len(plan.legs(impl, way))
        elif isinstance(impl, disruptions.OnStreets) and way.mode == "bus":
            rec = impl.rec
            if rec.services is not None and service not in rec.services:
                continue
            places = plan.traffic.places
            if rec.sheet == "slowdowns":
                segs = places.segments(*rec.place)
                b += sum(p.length / (rec.low / 3.6) for p in way.pieces if p.ident[0] in segs)
            else:
                ints = places.intersections(*rec.place)
                b += rec.high * sum(1 for _, i in way.crossings if i in ints)
    return math.ceil(b)
