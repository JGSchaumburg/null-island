"""The TODS 2.1.0 export: the vehicle day, the depots and the fleet as Transit Operational Data Standard files
(specs/behaviors/non-revenue.md#the-operations-feeds).

The export adds to the GTFS Schedule feed and never changes it: every supplement row adds a row whose primary key
the schedule does not have. Deadheads are trips on one non-public route per mode, the depots and the points where
their vehicles join the network are non-public stops, and each block's planned day is one run. Everything but
`vehicle_assignments.txt` is the same for every date. That file covers the seven service dates from a start date.

    from null_island import realtime, schedule, tods, world
    w = world.load(".")
    export = tods.Export(realtime.Model(schedule.build(w)))
    data = export.zip("2027-03-01")           # the zip as bytes, the same on any machine
    texts = export.files("2027-03-01")        # {name: text}, in the zip's order
    merged = tods.apply(gtfs.files(w), texts) # the schedule with the supplements applied

Nothing here reads the clock.
"""
import csv as csv_
import datetime
import io
import math

from shapely.geometry import shape

from . import fleet, gtfs, schedule, vehicle_day
from .geojson import number

VERSION = "2.1.0"
WINDOW_DAYS = 7          # vehicle_assignments.txt covers this many service dates from its start date

# The files in the order of the standard's table of files, each with its columns in order.
COLUMNS = {
    "trips_supplement.txt": ("route_id", "service_id", "trip_id", "trip_headsign", "block_id", "TODS_trip_type"),
    "stops_supplement.txt": ("stop_id", "stop_name", "stop_lat", "stop_lon", "location_type", "TODS_location_type"),
    "stop_times_supplement.txt": ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "timepoint"),
    "routes_supplement.txt": ("route_id", "agency_id", "route_long_name", "route_type"),
    "run_events.txt": ("service_id", "run_id", "event_sequence", "block_id", "job_type", "event_type", "trip_id",
                       "start_location", "start_time", "start_mid_trip", "end_location", "end_time", "end_mid_trip"),
    "vehicles.txt": ("vehicle_id", "vehicle_label"),
    "vehicle_assignments.txt": ("date", "service_id", "block_id", "vehicle_id"),
}

# The TODS_trip_type of each kind of deadhead. The standard leaves the field free text; these are the values its
# examples use, so a deadhead's pull-in is a "pull-back" here.
TRIP_TYPE = {vehicle_day.PULL_OUT: "pull-out", vehicle_day.PULL_IN: "pull-back", vehicle_day.REPOSITION: "deadhead"}
# The run_events.txt event_type of each kind of deadhead, as the standard's first example writes them.
EVENT_TYPE = {vehicle_day.PULL_OUT: "Pull-Out", vehicle_day.PULL_IN: "Pull-Back", vehicle_day.REPOSITION: "Deadhead"}
REPORT, OPERATOR, SIGN_OFF = "Report Time", "Operator", "Sign-Off"
JOB_TYPE = "Operator"
DEPOT_TYPE = {"bus": "garage", "rail": "yard", "subway": "yard"}   # TODS_location_type of a depot by its mode
MODE_NAME = {"bus": "Bus", "rail": "Rail", "subway": "Subway"}
NOT_MID_TRIP = 2         # start_mid_trip and end_mid_trip: the event does not start or end mid-trip
SEQUENCE_STEP = 10       # event_sequence counts in tens, as the standard's examples do

# The primary key of each GTFS file a supplement may change (the GTFS reference, "Dataset Attributes").
PRIMARY_KEYS = {
    "trips.txt": ("trip_id",),
    "stops.txt": ("stop_id",),
    "stop_times.txt": ("trip_id", "stop_sequence"),
    "routes.txt": ("route_id",),
    "calendar.txt": ("service_id",),
    "calendar_dates.txt": ("service_id", "date"),
}


def route_id(mode):
    """The non-public route that a mode's deadheads belong to: deadheads/bus, deadheads/rail, deadheads/subway."""
    return f"deadheads/{mode}"


def run_id(block_id):
    """The run of a block. The world has no operators, so each block is one run, and its id says so."""
    return f"block-run/{block_id}"


def trip_id(block_id, kind, departure):
    """A deadhead's trip id: its block, its TODS_trip_type and its departure, deadhead/<block>/pull-out/044512."""
    return f"deadhead/{block_id}/{TRIP_TYPE[kind]}/{schedule.hms(departure, '')}"


def junction_id(lead):
    """The stop where a yard's lead meets its line: junction/<lead slug>."""
    return f"junction/{lead.split('/', 1)[1]}"


def _round(x):
    return math.floor(x + 0.5)


def _csv(name, rows):
    cols = COLUMNS[name]
    lines = [",".join(cols)] + [",".join(gtfs._field(r.get(c, "")) for c in cols) for r in rows]
    return "\n".join(lines) + "\n"


def _ymd(d):
    if isinstance(d, datetime.date):
        return d
    return datetime.date.fromisoformat(d if "-" in d else f"{d[:4]}-{d[4:6]}-{d[6:]}")


class Export:
    """The TODS files of a world, from its realtime.Model: planned once, read only afterwards."""

    def __init__(self, model):
        self.model = model
        self.plan = model.plan
        s = model.schedule
        self.routes = {r.route_id: r for r in s.routes}
        self.route_type = {m: r["route_type"] for m, r in s.modes.items()}
        self.block_service = {b.block_id: sid for sid, bs in model.blocks.items() for b in bs}
        self._static = self._names = None

    # -- the places

    def _stops(self, used):
        """stops_supplement.txt: each depot, each bus gate a deadhead uses and each yard lead's junction with its
        line."""
        w = self.model.schedule.world
        by_id = {f["id"]: f for f in w.map}
        rows = []
        for depot in self.plan.fleet.depots:
            c = shape(by_id[depot.id]["geometry"]).centroid
            rows.append({"stop_id": depot.id, "stop_name": depot.name, "stop_lat": number(round(c.y, 7)),
                         "stop_lon": number(round(c.x, 7)), "location_type": 0,
                         "TODS_location_type": DEPOT_TYPE[depot.mode]})
            if depot.mode == "bus":
                for gate, (lon, lat) in self.plan.bus.gates.get(depot.id, ()):
                    if gate not in used:
                        continue
                    rows.append({"stop_id": gate, "stop_name": by_id[gate]["properties"]["name"],
                                 "stop_lat": number(lat), "stop_lon": number(lon), "location_type": 0})
            else:
                lead, (lon, lat) = self._junction(depot)
                rows.append({"stop_id": junction_id(lead), "stop_name": f"{by_id[lead]['properties']['name']} junction",
                             "stop_lat": number(round(lat, 7)), "stop_lon": number(round(lon, 7)), "location_type": 0})
        rows.sort(key=lambda r: r["stop_id"].encode())
        return rows

    def _junction(self, depot):
        """(lead track id, (lon, lat)) of the point where a yard's lead meets its line: the end of the lead piece
        that every pull-out of the yard starts with."""
        first = self.plan.tracks.of(depot.id)[0].pieces[0]
        return first.track, first.coords[-1]

    # -- the deadheads

    def _deadhead_stops(self, move, block):
        """[(stop id, arrival, departure)] of a deadhead as planned: the depot, its gate or its lead's junction,
        and the stop at the other end. A move inside the depot is not modelled, so the depot and the gate share a
        time, and a train stands at the junction while the driver changes ends where its path reverses there."""
        way = move.way
        depot = self.plan.fleet.depot(way.depot)
        dep, arr = move.planned_dep, move.planned_arr
        x = move.trip
        out = move.kind == vehicle_day.PULL_OUT
        if move.kind == vehicle_day.REPOSITION:
            return [(self._place_stop(way.frm, block), dep, dep), (x.trip.stop_times[0].stop.stop_id, arr, arr)]
        end = x.trip.stop_times[0].stop.stop_id if out else x.trip.stop_times[-1].stop.stop_id
        if depot.mode == "bus":
            dh = self.plan.bus.pull_out(depot.id, way.to) if out else self.plan.bus.pull_in(depot.id, way.frm)
            if out:
                return [(depot.id, dep, dep), (dh.gate, dep, dep), (end, arr, arr)]
            return [(end, dep, dep), (dh.gate, arr, arr), (depot.id, arr, arr)]
        lead, _ = self._junction(depot)
        js = way.pieces[0].s1 if out else way.pieces[-1].s0
        ja = jd = None
        for t0, t1, s0, s1 in move.planned_steps:     # the junction is where two pieces meet
            if s1 > s0 and ja is None and s0 - 1e-6 <= js <= s1 + 1e-6:
                ja = t0 if js <= s0 + 1e-6 else t1
            if s0 == s1 and abs(s0 - js) < 1e-6:
                jd = t1
        ja = _round(ja)
        jd = _round(jd) if jd is not None else ja
        jd = min(jd, arr)
        ja = min(ja, jd)
        j = junction_id(lead)
        if out:
            return [(depot.id, dep, dep), (j, ja, jd), (end, arr, arr)]
        return [(end, dep, dep), (j, ja, jd), (depot.id, arr, arr)]

    def _place_stop(self, place, block):
        """The GTFS stop id of a block's trip end at a place: a reposition leaves the last stop of a trip."""
        for t in block.trips:
            for st in (t.stop_times[0], t.stop_times[-1]):
                if st.stop.place == place:
                    return st.stop.stop_id
        return place

    def _day(self, block):
        """The planned day of a block, as items of its walk with no profile: schedule.Trip runs and Moves."""
        service = self.block_service[block.block_id]
        ordinal = _first_date(self.model, service)
        return list(self.model.walk(block, ordinal))

    def _name(self, stop_id):
        """The name of a stop a deadhead runs to: a depot's, a platform's station or a bus stop."""
        if self._names is None:
            s = self.model.schedule
            self._names = {d.id: d.name for d in self.plan.fleet.depots}
            self._names.update({st.stop.stop_id: st.stop.name for t in s.trips for st in t.stop_times})
        return self._names[stop_id]

    def _build_static(self):
        trips, stop_times, runs, used = [], [], [], set()
        for service in sorted(self.model.blocks, key=str.encode):
            for block in self.model.blocks[service]:
                depot = self.plan.depot(block.trips[0].route_id)
                rid = run_id(block.block_id)
                events = []
                first_move = last_move = None
                for it in self._day(block):
                    if isinstance(it, vehicle_day.Move):
                        tid = trip_id(block.block_id, it.kind, it.planned_dep)
                        stops = self._deadhead_stops(it, block)
                        trips.append({"route_id": route_id(depot.mode), "service_id": service, "trip_id": tid,
                                      "trip_headsign": self._name(stops[-1][0]), "block_id": block.block_id,
                                      "TODS_trip_type": TRIP_TYPE[it.kind]})
                        for i, (sid, a, d) in enumerate(stops, 1):
                            stop_times.append({"trip_id": tid, "arrival_time": schedule.hms(a),
                                               "departure_time": schedule.hms(d), "stop_id": sid, "stop_sequence": i,
                                               "timepoint": 1})
                            used.add(sid)
                        events.append((EVENT_TYPE[it.kind], tid, stops[0][0], stops[0][2], stops[-1][0], stops[-1][1]))
                        first_move = first_move or it
                        last_move = it
                    else:
                        t = it.x.trip
                        events.append((OPERATOR, t.trip_id, t.stop_times[0].stop.stop_id, t.departure,
                                       t.stop_times[-1].stop.stop_id, t.arrival))
                if depot is not None and first_move is not None and first_move.kind == vehicle_day.PULL_OUT:
                    at = first_move.planned_dep - depot.report_s
                    events.insert(0, (REPORT, None, depot.id, at, depot.id, at))
                if depot is not None and last_move is not None and last_move.kind == vehicle_day.PULL_IN:
                    at = last_move.planned_arr + depot.sign_off_s
                    events.append((SIGN_OFF, None, depot.id, at, depot.id, at))
                for k, (etype, tid, sl, st, el, et) in enumerate(events, 1):
                    on_trip = tid is not None
                    runs.append({"service_id": service, "run_id": rid, "event_sequence": k * SEQUENCE_STEP,
                                 "block_id": block.block_id, "job_type": JOB_TYPE, "event_type": etype,
                                 "trip_id": tid or "", "start_location": sl, "start_time": schedule.hms(st),
                                 "start_mid_trip": NOT_MID_TRIP if on_trip else "", "end_location": el,
                                 "end_time": schedule.hms(et), "end_mid_trip": NOT_MID_TRIP if on_trip else ""})
        trips.sort(key=lambda r: r["trip_id"].encode())
        stop_times.sort(key=lambda r: (r["trip_id"].encode(), r["stop_sequence"]))
        runs.sort(key=lambda r: (r["service_id"].encode(), r["run_id"].encode(), r["event_sequence"]))

        modes = sorted({d.mode for d in self.plan.fleet.depots}, key=str.encode)
        routes = [{"route_id": route_id(m), "agency_id": gtfs.AGENCY_ID, "route_long_name": f"{MODE_NAME[m]} deadheads",
                   "route_type": self.route_type[m]} for m in modes]
        units = [u for d in self.plan.fleet.depots for u in d.units]
        vehicles = [{"vehicle_id": u, "vehicle_label": fleet.label(u)} for u in sorted(units, key=str.encode)]
        return {
            "trips_supplement.txt": _csv("trips_supplement.txt", trips),
            "stops_supplement.txt": _csv("stops_supplement.txt", self._stops(used)),
            "stop_times_supplement.txt": _csv("stop_times_supplement.txt", stop_times),
            "routes_supplement.txt": _csv("routes_supplement.txt", routes),
            "run_events.txt": _csv("run_events.txt", runs),
            "vehicles.txt": _csv("vehicles.txt", vehicles),
        }

    @property
    def static(self):
        """Every file but vehicle_assignments.txt: the same for every date."""
        if self._static is None:
            self._static = self._build_static()
        return self._static

    # -- the dates

    def in_range(self, start):
        """Whether a start date lies in the calendar."""
        o = _ymd(start).toordinal()
        return self.model.first_day <= o <= self.model.last_day

    def assignments(self, start):
        """vehicle_assignments.txt rows for the seven service dates from start that lie in the calendar."""
        rows = []
        first = _ymd(start).toordinal()
        for o in range(first, first + WINDOW_DAYS):
            if not self.model.first_day <= o <= self.model.last_day:
                continue
            d = datetime.date.fromordinal(o)
            for block_id, unit in self.plan.fleet.assign(d).items():
                rows.append({"date": d.strftime("%Y%m%d"), "service_id": self.block_service[block_id],
                             "block_id": block_id, "vehicle_id": unit})
        rows.sort(key=lambda r: (r["date"], r["block_id"].encode(), r["service_id"].encode()))
        return rows

    def files(self, start):
        """{file name: text} in the zip's order, with vehicle assignments for the seven dates from start."""
        out = dict(self.static)
        out["vehicle_assignments.txt"] = _csv("vehicle_assignments.txt", self.assignments(start))
        return out

    def zip(self, start):
        """The TODS zip as bytes, written the way the schedule zip is."""
        return gtfs.zip_bytes(self.files(start))


def _first_date(model, service):
    """The first service date, as an ordinal, on which a service runs: the planned day is the same on every one."""
    for o in range(model.first_day, model.first_day + 7):
        if service in model.active(o):
            return o
    raise ValueError(f"service {service} never runs in its first week")


# -- applying the supplements


def _read(text):
    rows = list(csv_.reader(io.StringIO(text)))
    return rows[0], rows[1:]


def _key(name, header, row):
    cols = PRIMARY_KEYS[name]
    out = []
    for c in cols:
        v = row[header.index(c)] if c in header and header.index(c) < len(row) else ""
        out.append(str(int(v)) if c == "stop_sequence" and v.strip() else v)
    return tuple(out)


def apply(gtfs_texts, tods_texts):
    """The GTFS files with the TODS supplements applied by the standard's evaluation rules ("Supplement Files,
    Evaluation"): a supplement row whose primary key the GTFS file has deletes that row when TODS_delete is 1, and
    otherwise sets each of its non-empty fields; a row whose key the file lacks is added whole. Columns the
    supplement adds come after the file's own; TODS_delete is not kept. TODS-specific files are left out.
    {name: text} in, {name: text} out, in the GTFS files' order and then any file only a supplement has."""
    out = dict(gtfs_texts)
    for sname, stext in tods_texts.items():
        if not sname.endswith("_supplement.txt"):
            continue
        name = sname.replace("_supplement.txt", ".txt")
        sheader, srows = _read(stext)
        header, rows = _read(out[name]) if name in out else ([c for c in sheader if c != "TODS_delete"], [])
        for c in sheader:
            if c != "TODS_delete" and c not in header:
                header.append(c)
        rows = [r + [""] * (len(header) - len(r)) for r in rows]
        index = {_key(name, header, r): i for i, r in enumerate(rows)}
        deleted, added = set(), []
        for sr in srows:
            values = dict(zip(sheader, sr))
            k = _key(name, sheader, sr)
            if k in index:
                if values.get("TODS_delete") == "1":
                    deleted.add(index[k])
                    continue
                row = rows[index[k]]
                for c, v in values.items():      # the key matched, so its fields stay as the file wrote them
                    if c != "TODS_delete" and c not in PRIMARY_KEYS[name] and v != "":
                        row[header.index(c)] = v
            else:
                added.append([values.get(c, "") for c in header])
        rows = [r for i, r in enumerate(rows) if i not in deleted] + added
        lines = [",".join(gtfs._field(v) for v in header)] + [",".join(gtfs._field(v) for v in r) for r in rows]
        out[name] = "\n".join(lines) + "\n"
    return out
