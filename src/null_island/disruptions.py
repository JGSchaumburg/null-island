"""Disruption records and the framework's shared rules: specs/behaviors/disruption.md.

Records live under world/disruptions/, one sheet per kind. A record's id is its factor name. It joins the
named profiles in its `profiles` field, and a custom profile that names its id, and applies on the service
dates of its effective window [start, end), where start defaults to `added`. This module reads the records
of a world that passes the validator, decides which ones a profile picks, and computes the alerts in force
at a moment. How a record changes the timeline is its kind's module (running_time, cancellations, detours)
and realtime.Model.runs.

    from null_island import disruptions, schedule, world
    d = schedule.build(world.load()).disruptions
    d.delays["r1-slow-zone"].start                     # "2026-12-14"
"""
import datetime
from dataclasses import dataclass

from . import cancellations, detours, running_time

SHEETS = ("delays", "cancellations", "detours", "slowdowns", "waits", "alerts")   # the record sheets, in validation order
TIMELINE_SHEETS = ("delays", "cancellations", "detours")    # the ones that change the timeline: an alert's parents
HORIZON = 7 * 86400                    # an alert lists its windows that start within this many seconds
DAY = 86400
EPOCH = datetime.date(1970, 1, 1).toordinal()


def _secs(hms):
    h, m, s = (int(p) for p in hms.split(":"))
    return h * 3600 + m * 60 + s


def _midnight(ymd):
    return (datetime.date.fromisoformat(ymd).toordinal() - EPOCH) * DAY


@dataclass(frozen=True)
class Window:
    """When a record applies: service dates in [start, end), services and periods (specs/behaviors/disruption.md#effective-windows)."""
    start: str                     # YYYY-MM-DD, the effective start: start, or added
    end: str | None                # YYYY-MM-DD, exclusive; None is open-ended
    services: frozenset | None     # service ids, or None for every service
    periods: tuple | None          # ((start s, end s), ...) after the service date's midnight, or None
    profiles: tuple                # named profiles it joins

    def applies(self, ymd):
        """Whether the window holds a service date written YYYY-MM-DD."""
        return self.start <= ymd and (self.end is None or ymd < self.end)


@dataclass(frozen=True)
class DelayRecord:
    id: str
    name: str
    added: str
    window: Window
    routes: frozenset             # GTFS route ids: line/<id> or route/<id>
    between: tuple | None         # the two station or stop slugs, as written
    direction: int | None
    low: int
    high: int

    @property
    def start(self):
        return self.window.start

    @property
    def end(self):
        return self.window.end

    @property
    def services(self):
        return self.window.services

    @property
    def periods(self):
        return self.window.periods

    def places(self, route_id):
        """The world ids of the `between` stops on a route: station/<slug> on a line, stop/<slug> on a bus route."""
        kind = "station" if route_id.startswith("line/") else "stop"
        return tuple(f"{kind}/{s}" for s in self.between)


@dataclass(frozen=True)
class CancelRecord:
    id: str
    name: str
    added: str
    window: Window
    routes: frozenset             # GTFS route ids: line/<id> or route/<id>
    direction: int | None
    rate: float                   # the share of matching trips picked; 1 is every one
    stops: tuple | None           # the station or stop slugs skipped, as written; None cancels whole trips

    @property
    def start(self):
        return self.window.start

    @property
    def end(self):
        return self.window.end

    @property
    def services(self):
        return self.window.services

    @property
    def periods(self):
        return self.window.periods

    def places(self, route_id):
        """The world ids of the skipped stops on a route: station/<slug> on a line, stop/<slug> on a bus route."""
        kind = "station" if route_id.startswith("line/") else "stop"
        return tuple(f"{kind}/{s}" for s in self.stops)


@dataclass(frozen=True)
class DetourRecord:
    id: str
    name: str
    added: str
    window: Window
    route: str                    # the GTFS route id: route/<id>
    direction: int | None
    leave: str                    # bus stop slugs, as written
    rejoin: str
    path: tuple                   # (lon, lat) points, in direction 0
    delay: int                    # delay_s: seconds added to every stop from the rejoin stop on
    replacements: tuple = ()      # (schedule.Stop, travel_s or None to derive it), in the order the trip serves them

    @property
    def temporary(self):
        """The schedule.Stop of each temporary stop, in the order the trip serves them."""
        return tuple(s for s, _ in self.replacements if s.stop_id.startswith(f"{detours.TEMPORARY}/"))

    @property
    def routes(self):
        return frozenset((self.route,))

    @property
    def start(self):
        return self.window.start

    @property
    def end(self):
        return self.window.end

    @property
    def services(self):
        return self.window.services

    @property
    def periods(self):
        return self.window.periods

    def not_served(self, pattern):
        """The stops of a direction 0 pattern strictly between leave and rejoin, in trip order."""
        places = [st.place for st in pattern.stops]
        i = places.index(f"stop/{self.leave}")
        j = places.index(f"stop/{self.rejoin}", i + 1)
        return pattern.stops[i + 1:j]


@dataclass(frozen=True)
class TrafficRecord:
    """A slowdowns or waits record (specs/behaviors/traffic.md#the-factor-inputs-slowdowns-and-waits). It does not
    change the timeline yet: traffic.Traffic resolves it, and an alert may be attached to it."""
    sheet: str                    # "slowdowns" or "waits"
    id: str
    name: str
    added: str
    window: Window
    period_ids: tuple | None      # the period ids it selects, as written, or None for the whole day
    place: tuple                  # (field, names): its one place field, as written
    low: int                      # low_kmh or low_s
    high: int                     # high_kmh or high_s
    frequency: float              # the share of passes affected; 1 when a slowdown gives none
    routes: frozenset             # the GTFS route ids that use it: an attached alert informs these

    @property
    def start(self):
        return self.window.start

    @property
    def end(self):
        return self.window.end

    @property
    def services(self):
        return self.window.services

    @property
    def periods(self):
        return self.window.periods


class OnStreets:
    """A slowdowns or waits record as a part of a profile: it acts on bus deadheads (specs/behaviors/non-revenue.md
    #factors-on-a-deadhead), resolved with the other records by traffic.Traffic. It does nothing to a trip yet."""

    def __init__(self, rec):
        self.rec = rec


@dataclass(frozen=True)
class AlertRecord:
    id: str
    attach: str | None
    cause: str
    effect: str
    header: str
    description: str
    url: str | None
    window: Window                # its own, or its record's when attached
    entities: tuple               # (route_id or "", stop_id or ""), in feed order
    added: str | None = None      # a standalone alert's added date; an attached one has its record's


def schedule_stop(r):
    """A bus stop record as the schedule model's Stop."""
    from .schedule import Stop
    return Stop(f"stop/{r['id']}", f"stop/{r['id']}", r["name"], r["lat"], r["lon"])


def temporary_stop(record_id, rep):
    """A detour's temporary stop as the schedule model's Stop. It is not a place of the world, so its place is its
    stop_id."""
    from .schedule import Stop
    sid = detours.temporary_stop_id(record_id, rep["temporary"])
    return Stop(sid, sid, rep["name"], rep["lat"], rep["lon"])


def route_id(slug):
    return f"route/{slug}" if slug.startswith("bus-") else f"line/{slug}"


def traffic_records(w, periods, places=None):
    """The slowdowns and waits records of a world that passes the validator, as two lists of TrafficRecord.
    places is a traffic.Places of the world, built here when there is a record and none is given."""
    from . import traffic
    raw = [(sheet, r) for sheet in ("slowdowns", "waits") if sheet in w.sheets for r in w.records(sheet)]
    if not raw:
        return [], []
    if places is None:
        places = traffic.Places(w)
    detour_routes = {r["id"]: route_id(r["route"]) for r in w.records("detours")} if "detours" in w.sheets else {}
    out = {"slowdowns": [], "waits": []}
    for sheet, r in raw:
        if sheet == "slowdowns":
            place = traffic.place_of(r, traffic.SLOWDOWN_PLACES)
            used = places.routes_using(segments=places.segments(*place), detour_routes=detour_routes)
            low, high, freq = r["low_kmh"], r["high_kmh"], r.get("frequency", 1)
        else:
            place = traffic.place_of(r, traffic.WAIT_PLACES)
            used = places.routes_using(intersections=places.intersections(*place), detour_routes=detour_routes)
            low, high, freq = r["low_s"], r["high_s"], r["frequency"]
        out[sheet].append(TrafficRecord(sheet, r["id"], r["name"], r["added"], _window(r, periods),
                                        tuple(r["periods"]) if r.get("periods") else None, place, low, high, freq,
                                        frozenset(used)))
    return out["slowdowns"], out["waits"]


def _window(rec, periods):
    ps = rec.get("periods")
    return Window(rec.get("start") or rec["added"], rec.get("end"),
                  frozenset(rec["services"]) if rec.get("services") else None,
                  tuple(sorted(periods[p] for p in ps)) if ps else None,
                  tuple(rec.get("profiles", ())))


class Disruptions:
    """Every disruption record of a world, read once."""

    def __init__(self, delays=(), alerts=(), span=DAY, cancels=(), detours_=(), slowdowns=(), waits=()):
        self.delays = {r.id: r for r in delays}           # id -> DelayRecord
        self.cancellations = {r.id: r for r in cancels}   # id -> CancelRecord
        self.detours = {r.id: r for r in detours_}        # id -> DetourRecord
        self.slowdowns = {r.id: r for r in slowdowns}     # id -> TrafficRecord
        self.waits = {r.id: r for r in waits}             # id -> TrafficRecord
        self.alerts = {a.id: a for a in alerts}           # id -> AlertRecord
        self.span = span                                  # the service day's length: the latest period end
        self.impls = {r.id: running_time.Delay(r) for r in delays}
        self.impls.update({r.id: cancellations.Cancel(r) for r in cancels})
        self.impls.update({r.id: detours.Detour(r) for r in detours_})
        self.impls.update({r.id: OnStreets(r) for r in [*slowdowns, *waits]})

    def timeline(self, rid):
        """The delays, cancellations, detours, slowdowns or waits record with this id, or None: the records that
        change the timeline. A slowdown or wait acts only on bus deadheads so far (null_island.vehicle_day)."""
        return (self.delays.get(rid) or self.cancellations.get(rid) or self.detours.get(rid)
                or self.slowdowns.get(rid) or self.waits.get(rid))

    def records(self):
        """Every record but an attached alert: the ones a profile picks."""
        return [*self.delays.values(), *self.cancellations.values(), *self.detours.values(),
                *self.slowdowns.values(), *self.waits.values(),
                *(a for a in self.alerts.values() if a.attach is None)]

    @classmethod
    def from_world(cls, w, patterns, places=None):
        """The records of a world that passes the validator. patterns maps route_id to its direction 0 Pattern.
        places is a traffic.Places of the world, for the slowdowns and waits records; built when needed."""
        periods = {p["id"]: (_secs(p["start"]), _secs(p["end"])) for p in w.records("periods")}
        span = max([DAY] + [b for _, b in periods.values()])
        delays = []
        for r in w.records("delays") if "delays" in w.sheets else ():
            delays.append(DelayRecord(
                r["id"], r["name"], r["added"], _window(r, periods), frozenset(route_id(s) for s in r["routes"]),
                tuple(r["between"]) if r.get("between") else None, r.get("direction"), r["low_s"], r["high_s"]))
        cancels = []
        for r in w.records("cancellations") if "cancellations" in w.sheets else ():
            cancels.append(CancelRecord(
                r["id"], r["name"], r["added"], _window(r, periods), frozenset(route_id(s) for s in r["routes"]),
                r.get("direction"), r.get("rate", 1), tuple(r["stops"]) if r.get("stops") else None))
        stops = {r["id"]: r for r in w.records("stops")}
        dets = []
        for r in w.records("detours") if "detours" in w.sheets else ():
            reps = []
            for rep in r.get("replacements", ()):
                if "stop" in rep:
                    st = schedule_stop(stops[rep["stop"]])
                else:
                    st = temporary_stop(r["id"], rep)
                reps.append((st, rep.get("travel_s")))
            dets.append(DetourRecord(
                r["id"], r["name"], r["added"], _window(r, periods), route_id(r["route"]), r.get("direction"),
                r["leave"], r["rejoin"], tuple(tuple(p) for p in r["path"]), r["delay_s"], tuple(reps)))
        slows, waits = traffic_records(w, periods, places)
        by_id = {d.id: d for d in [*delays, *cancels, *dets, *slows, *waits]}
        stations = {}                                      # station slug -> platform stop ids, sorted
        for rid, p in sorted(patterns.items()):
            for st in p.stops:
                if st.place.startswith("station/"):
                    stations.setdefault(st.place.split("/", 1)[1], set()).add(st.stop_id)
        alerts = []
        for a in w.records("alerts") if "alerts" in w.sheets else ():
            parent = by_id.get(a.get("attach"))
            window = parent.window if parent is not None else _window(a, periods)
            ents = []
            routes = [route_id(s) for s in a.get("routes", ())] or (sorted(parent.routes) if parent else [])
            own = a.get("routes") or a.get("stops")
            if own or getattr(parent, "stops", None) is None:
                # A route-only selector, except for a cancellation's skipped stops: the route still runs.
                for rid in sorted(set(routes), key=str.encode):
                    ents.append((rid, ""))
            if a.get("stops"):
                ids = set()
                for s in a["stops"]:
                    ids |= stations.get(s, {f"stop/{s}"})
                ents.extend(("", sid) for sid in sorted(ids, key=str.encode))
            elif parent is not None and not a.get("routes") and getattr(parent, "between", None) is not None:
                for rid in sorted(parent.routes, key=str.encode):
                    stops = patterns[rid].stops
                    places = [st.place for st in stops]
                    i, j = sorted(places.index(p) for p in parent.places(rid))
                    ents.extend((rid, st.stop_id) for st in stops[i:j + 1])
            elif parent is not None and not a.get("routes") and isinstance(parent, DetourRecord):
                rid = parent.route
                ents.extend((rid, st.stop_id) for st in parent.not_served(patterns[rid]))
            elif parent is not None and not a.get("routes") and getattr(parent, "stops", None) is not None:
                for rid in sorted(parent.routes, key=str.encode):
                    skipped = set(parent.places(rid))
                    ents.extend((rid, st.stop_id) for st in patterns[rid].stops if st.place in skipped)
            alerts.append(AlertRecord(a["id"], a.get("attach"), a["cause"], a["effect"], a["header"],
                                      a["description"], a.get("url"), window, tuple(ents),
                                      a.get("added") or (parent.added if parent is not None else None)))
        return cls(delays, alerts, span, cancels, dets, slows, waits)

    def factor_names(self):
        """The record ids a custom profile may name: every record but an attached alert."""
        return sorted((r.id for r in self.records()), key=str.encode)

    def picked(self, profile, named):
        """{record id: seed override or None} of the records a profile picks.

        named is the dict of named profiles: a named profile picks the records that list it; a custom profile
        the records it names."""
        if profile.canonical in named:
            return {r.id: None for r in self.records() if profile.canonical in r.window.profiles}
        out = {}
        for name, settings in profile.factors:
            if name in self.delays or name in self.cancellations or name in self.detours or name in self.alerts \
                    or name in self.slowdowns or name in self.waits:
                s = dict(settings).get("seed")
                out[name] = int(s) if s is not None else None
        return out

    def definitions(self, profile_name):
        """The records of a named profile, as /version reports them after its rule factors' entries."""
        recs = [r for r in self.records() if profile_name in r.window.profiles]
        return [{"factor": r.id, "settings": {}, "start": r.window.start, "end": r.window.end}
                for r in sorted(recs, key=lambda r: r.id.encode())]

    # -- alerts

    def alerts_at(self, t, picked, active):
        """[(AlertRecord, [(start, end or None), ...])] of the alerts in force or coming at t, sorted by id.

        picked is the set of record ids the profile picks; an attached alert follows its record. active(ordinal)
        gives the services running on a service date by the calendar."""
        out = []
        for a in sorted(self.alerts.values(), key=lambda a: a.id.encode()):
            on = a.attach in picked if a.attach is not None else a.id in picked
            if not on:
                continue
            periods = self.periods(a.window, t, active)
            if periods:
                out.append((a, periods))
        return out

    def periods(self, w, t, active):
        """The active periods of a window at t (specs/behaviors/disruption.md#service-alerts): [] when the
        alert is not in the feed."""
        first = _midnight(w.start)
        if t < first:
            return []
        if w.services is None and w.periods is None:
            if w.end is None:
                return [(first, None)]
            last = _midnight(w.end) - DAY + self.span
            return [(first, last)] if t < last else []
        out = []
        today = t // DAY + EPOCH
        back = -(-self.span // DAY)
        for ordinal in range(today - back, (t + HORIZON) // DAY + EPOCH + 1):
            ymd = datetime.date.fromordinal(ordinal).isoformat()
            if not w.applies(ymd):
                continue
            if w.services is not None and not (w.services & set(active(ordinal))):
                continue
            midnight = (ordinal - EPOCH) * DAY
            for a, b in (w.periods if w.periods is not None else ((0, self.span),)):
                if midnight + b > t and midnight + a < t + HORIZON:
                    out.append((midnight + a, midnight + b))
        return sorted(out)
