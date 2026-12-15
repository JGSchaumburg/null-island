"""The fleet: each depot's size, its numbered units and their daily assignment to blocks
(specs/behaviors/non-revenue.md#the-fleet).

A depot's peak is the most blocks its lines or routes have on any one service, and its fleet is the peak plus a
fifth of it for spares, rounded up. Nothing here is written by hand: the depots sheet gives what a depot serves
and its first unit number, and the blocks come from the schedule.

On a service date a depot's blocks, in order of first departure and then block id by bytes, take its units in the
order of the SHA-256 of the key ("null-island/fleet/v1", depot id, service date, unit id), smallest first. The key
uses the encoding of null_island.keyed_random with its own domain, no seed and no factor name. The assignment is
world data: the same under every profile and seed, and any date is computed alone.

    from null_island import fleet, schedule, world
    w = world.load(".")
    f = fleet.build(w, schedule.build(w))
    f.assign("20270301")      # block id -> unit id for every block that runs that day
"""
import datetime
import hashlib
from dataclasses import dataclass, field

from .keyed_random import _field

DOMAIN = "null-island/fleet/v1"
SPARE_DIVISOR = 5   # a fifth of the peak, rounded up, is kept as spares
UNIT_MODE = {"bus": "bus", "train": "rail", "subway": "subway"}   # a depot site's `depot` tag -> its units' mode
SERVES_SHEET = {"bus": "routes", "rail": "lines", "subway": "lines"}
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def size(peak):
    """The fleet for a peak of blocks: peak + ceil(peak / 5)."""
    return peak + -(-peak // SPARE_DIVISOR)


def key(depot_id, service_date, unit_id):
    """The bytes hashed for one unit on one date: DOMAIN, the depot's world id, the date YYYYMMDD and the unit id."""
    if isinstance(service_date, datetime.date):
        service_date = service_date.strftime("%Y%m%d")
    for v in (depot_id, service_date, unit_id):
        if not isinstance(v, str):
            raise TypeError("a fleet key field is a string")
    return b"".join(_field(f) for f in (DOMAIN, depot_id, service_date, unit_id))


def digest(depot_id, service_date, unit_id):
    return hashlib.sha256(key(depot_id, service_date, unit_id)).digest()


def order(depot_id, service_date, units):
    """The units in the order they are handed out on a date: by the digest of their key, smallest first."""
    return sorted(units, key=lambda u: (digest(depot_id, service_date, u), u.encode()))


@dataclass
class Block:
    block_id: str
    route_id: str        # line/<id> or route/<id>
    service_id: str
    first_departure: int  # d_1, seconds after midnight of the service date
    last_arrival: int     # a_n


@dataclass
class Depot:
    id: str              # the world id of its map feature, depot/<slug>
    slug: str
    name: str
    mode: str            # its units' mode: bus, rail or subway
    capacity: int
    serves: tuple        # route ids, line/<id> or route/<id>, in the record's order
    report_s: int
    sign_off_s: int
    first_unit: int
    blocks: dict = field(default_factory=dict)   # service id -> [Block] in assignment order

    @property
    def peak(self):
        return max((len(b) for b in self.blocks.values()), default=0)

    @property
    def size(self):
        return size(self.peak)

    @property
    def numbers(self):
        """The unit numbers, first to last."""
        return range(self.first_unit, self.first_unit + self.size)

    @property
    def units(self):
        return [f"{self.mode}/{n}" for n in self.numbers]

    def assign(self, service_date, service_id):
        """block id -> unit id for this depot's blocks of a service on a date. Raises TooFewUnits when the blocks
        outnumber the units, rather than leave a block without one."""
        blocks = self.blocks.get(service_id, [])
        units = self.units
        if len(blocks) > len(units):
            raise TooFewUnits(f"{self.id} has {len(blocks)} blocks of {service_id} on {_ymd(service_date)} "
                              f"and {len(units)} units")
        return {b.block_id: u for b, u in zip(blocks, order(self.id, _ymd(service_date), units))}


class TooFewUnits(ValueError):
    """A depot's blocks on a date outnumber its units (specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds)."""


def label(unit_id):
    """A unit's fleet number, the label the realtime feeds give it: bus/1042 -> 1042."""
    return unit_id.rsplit("/", 1)[1]


def _ymd(d):
    if isinstance(d, datetime.date):
        return d.strftime("%Y%m%d")
    if isinstance(d, str) and len(d) == 10:
        return d.replace("-", "")
    return d


@dataclass
class Fleet:
    depots: list                         # Depot, by id bytes
    services: list                       # services records
    by_route: dict = field(default_factory=dict)   # route id -> Depot

    def depot(self, ident):
        """The depot by world id or slug."""
        return next((d for d in self.depots if ident in (d.id, d.slug)), None)

    def services_on(self, service_date):
        """The service ids that run on a date YYYYMMDD, YYYY-MM-DD or a datetime.date."""
        ymd = _ymd(service_date)
        d = datetime.date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:]))
        iso, day = d.isoformat(), DAYS[d.weekday()]
        return sorted(r["id"] for r in self.services if r.get(day) and r["start_date"] <= iso <= r["end_date"])

    def assign(self, service_date):
        """block id -> unit id for every block that runs on a service date. Raises TooFewUnits when a depot's
        blocks that day, over every service that runs, outnumber its units."""
        sids = self.services_on(service_date)
        if len(sids) == 1:
            return {b: u for d in self.depots for b, u in d.assign(service_date, sids[0]).items()}
        out = {}
        for d in self.depots:           # more than one service: one order over all their blocks, so no unit is shared
            blocks = sorted((b for s in sids for b in d.blocks.get(s, [])),
                            key=lambda b: (b.first_departure, b.block_id.encode()))
            units = d.units
            if len(blocks) > len(units):
                raise TooFewUnits(f"{d.id} has {len(blocks)} blocks on {_ymd(service_date)} and {len(units)} units")
            out.update({b.block_id: u for b, u in zip(blocks, order(d.id, _ymd(service_date), units))})
        return out

    def spares(self, service_date):
        """depot id -> the units left over on a service date, in hand-out order."""
        sids = self.services_on(service_date)
        out = {}
        for d in self.depots:
            used = sum(len(d.blocks.get(s, [])) for s in sids)
            out[d.id] = order(d.id, _ymd(service_date), d.units)[used:]
        return out


def blocks(sched):
    """route id -> service id -> [Block], each list in assignment order: first departure, then block id by bytes."""
    spans = {}
    for t in sched.trips:
        b = spans.get(t.block_id)
        if b is None:
            spans[t.block_id] = Block(t.block_id, t.route_id, t.service_id, t.departure, t.arrival)
        else:
            b.first_departure = min(b.first_departure, t.departure)
            b.last_arrival = max(b.last_arrival, t.arrival)
    out = {}
    for b in spans.values():
        out.setdefault(b.route_id, {}).setdefault(b.service_id, []).append(b)
    for by_service in out.values():
        for bs in by_service.values():
            bs.sort(key=lambda b: (b.first_departure, b.block_id.encode()))
    return out


def build(w, sched):
    """The fleet of a world that passes the validator, from its depots records, map and schedule."""
    sites = {f["id"]: f for f in w.map if f.get("id", "").startswith("depot/")}
    by_route_blocks = blocks(sched)
    depots = []
    for r in w.records("depots"):
        wid = f"depot/{r['id']}"
        props = (sites.get(wid) or {}).get("properties") or {}
        mode = UNIT_MODE.get(props.get("depot"))
        kind = "line" if SERVES_SHEET.get(mode) == "lines" else "route"
        d = Depot(wid, r["id"], props.get("name", r["id"]), mode, props.get("capacity"),
                  tuple(f"{kind}/{s}" for s in r["serves"]), r["report_s"], r["sign_off_s"], r["first_unit"])
        for route_id in d.serves:
            for sid, bs in by_route_blocks.get(route_id, {}).items():
                d.blocks.setdefault(sid, []).extend(bs)
        for bs in d.blocks.values():
            bs.sort(key=lambda b: (b.first_departure, b.block_id.encode()))
        depots.append(d)
    depots.sort(key=lambda d: d.id.encode())
    f = Fleet(depots, sorted(w.records("services"), key=lambda r: r["id"].encode()))
    for d in depots:
        for route_id in d.serves:
            f.by_route.setdefault(route_id, d)
    return f
