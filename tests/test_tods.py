"""The TODS 2.1.0 export: its files, field by field, the standard's supplement rules, one run per block, the fleet,
byte determinism and the endpoint (specs/behaviors/non-revenue.md#the-operations-feeds,
specs/api/endpoints.md#the-tods-export).
"""
import calendar
import csv
import datetime
import io
import shutil
import subprocess
import zipfile

import pytest
from starlette.testclient import TestClient

from conftest import REPO
from null_island import cli, fleet, gtfs, realtime, schedule, service, tods, world

START = "2027-03-01"     # a Monday: five weekdays and a weekend
FILES = ["trips_supplement.txt", "stops_supplement.txt", "stop_times_supplement.txt", "routes_supplement.txt",
         "run_events.txt", "vehicles.txt", "vehicle_assignments.txt"]
HEADERS = {
    "trips_supplement.txt": "route_id,service_id,trip_id,trip_headsign,block_id,TODS_trip_type",
    "stops_supplement.txt": "stop_id,stop_name,stop_lat,stop_lon,location_type,TODS_location_type",
    "stop_times_supplement.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence,timepoint",
    "routes_supplement.txt": "route_id,agency_id,route_long_name,route_type",
    "run_events.txt": "service_id,run_id,event_sequence,block_id,job_type,event_type,trip_id,start_location,"
                      "start_time,start_mid_trip,end_location,end_time,end_mid_trip",
    "vehicles.txt": "vehicle_id,vehicle_label",
    "vehicle_assignments.txt": "date,service_id,block_id,vehicle_id",
}
COUNTS = {"trips_supplement.txt": 696, "stops_supplement.txt": 8, "stop_times_supplement.txt": 2088,
          "routes_supplement.txt": 3, "run_events.txt": 6035, "vehicles.txt": 108, "vehicle_assignments.txt": 577}


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def model(w):
    return realtime.Model(schedule.build(w))


@pytest.fixture(scope="module")
def export(model):
    return tods.Export(model)


@pytest.fixture(scope="module")
def texts(export):
    return export.files(START)


@pytest.fixture(scope="module")
def rows(texts):
    return {name: list(csv.DictReader(io.StringIO(text))) for name, text in texts.items()}


@pytest.fixture(scope="module")
def gtfs_texts(w):
    return gtfs.files(w)


def secs(hms):
    return schedule.secs(hms)


# ---------------------------------------------------------------- the files


def test_the_files_in_the_standards_order_with_their_headers(texts):
    assert list(texts) == FILES
    for name, text in texts.items():
        assert text.splitlines()[0] == HEADERS[name], name
        assert text.endswith("\n") and "\r" not in text


def test_the_counts_for_a_week_from_a_monday(texts):
    assert {name: text.count("\n") - 1 for name, text in texts.items()} == COUNTS


def test_rows_are_sorted_by_primary_key(rows):
    def check(name, key):
        got = [key(r) for r in rows[name]]
        assert got == sorted(got), name
        assert len(set(got)) == len(got), f"{name} repeats a primary key"
    check("trips_supplement.txt", lambda r: r["trip_id"].encode())
    check("stops_supplement.txt", lambda r: r["stop_id"].encode())
    check("routes_supplement.txt", lambda r: r["route_id"].encode())
    check("stop_times_supplement.txt", lambda r: (r["trip_id"].encode(), int(r["stop_sequence"])))
    check("run_events.txt", lambda r: (r["service_id"].encode(), r["run_id"].encode(), int(r["event_sequence"])))
    check("vehicles.txt", lambda r: r["vehicle_id"].encode())
    check("vehicle_assignments.txt", lambda r: (r["date"], r["block_id"].encode(), r["service_id"].encode()))


def test_supplements_only_add(rows, gtfs_texts):
    """No TODS_delete column, and no supplement row shares a primary key with the schedule: the export adds rows and
    never changes or deletes one."""
    for name in FILES:
        assert "TODS_delete" not in HEADERS[name]
    have = {name: list(csv.DictReader(io.StringIO(gtfs_texts[name]))) for name in ("trips.txt", "stops.txt",
                                                                                     "routes.txt", "stop_times.txt")}
    for sname, gname, key in (("trips_supplement.txt", "trips.txt", ("trip_id",)),
                              ("stops_supplement.txt", "stops.txt", ("stop_id",)),
                              ("routes_supplement.txt", "routes.txt", ("route_id",)),
                              ("stop_times_supplement.txt", "stop_times.txt", ("trip_id", "stop_sequence"))):
        theirs = {tuple(r[k] for k in key) for r in have[gname]}
        ours = {tuple(r[k] for k in key) for r in rows[sname]}
        assert not theirs & ours, sname


def test_routes_one_per_mode(rows):
    assert rows["routes_supplement.txt"] == [
        {"route_id": "deadheads/bus", "agency_id": "simta", "route_long_name": "Bus deadheads", "route_type": "3"},
        {"route_id": "deadheads/rail", "agency_id": "simta", "route_long_name": "Rail deadheads", "route_type": "2"},
        {"route_id": "deadheads/subway", "agency_id": "simta", "route_long_name": "Subway deadheads", "route_type": "1"},
    ]


def test_stops_the_depots_the_gates_used_and_the_junctions(rows):
    got = {r["stop_id"]: (r["stop_name"], r["location_type"], r["TODS_location_type"]) for r in rows["stops_supplement.txt"]}
    assert got == {
        "depot/antipode-yard": ("Antipode Yard", "0", "yard"),
        "depot/bearing-yard": ("Bearing Yard", "0", "yard"),
        "depot/epsilon-outstation": ("Epsilon Outstation", "0", "garage"),
        "depot/waypoint-garage": ("Waypoint Garage", "0", "garage"),
        "gate/epsilon-outstation-north": ("Epsilon Outstation north gate", "0", ""),
        "gate/waypoint-garage-west": ("Waypoint Garage west gate", "0", ""),
        "junction/antipode-yard-lead": ("Antipode Yard lead junction", "0", ""),
        "junction/bearing-yard-lead": ("Bearing Yard lead junction", "0", ""),
    }
    for r in rows["stops_supplement.txt"]:
        assert r["stop_lat"] and r["stop_lon"], "an added stop has the fields GTFS requires"
    used = {r["stop_id"] for r in rows["stop_times_supplement.txt"]}
    assert {r["stop_id"] for r in rows["stops_supplement.txt"]} <= used, "every added stop is on a deadhead"


def test_trips_the_deadheads_of_each_planned_day(rows, model):
    trips = rows["trips_supplement.txt"]
    kinds = {}
    for r in trips:
        kinds[(r["service_id"], r["TODS_trip_type"])] = kinds.get((r["service_id"], r["TODS_trip_type"]), 0) + 1
        assert r["trip_id"] == f"deadhead/{r['block_id']}/{r['TODS_trip_type']}/{r['trip_id'].rsplit('/', 1)[1]}"
        assert r["route_id"].startswith("deadheads/") and r["trip_headsign"]
    # 89 weekday blocks: each pulls out and in once, and 146 gaps send the vehicle home in the middle of the day.
    assert kinds == {("weekday", "pull-out"): 235, ("weekday", "pull-back"): 235,
                     ("weekend", "pull-out"): 113, ("weekend", "pull-back"): 113}
    assert len(model.blocks["weekday"]) == 89 and len(model.blocks["weekend"]) == 66
    blocks = {b.block_id for bs in model.blocks.values() for b in bs}
    assert {r["block_id"] for r in trips} == blocks, "every block pulls out and in"


def test_stop_times_three_stops_on_planned_times(rows, model):
    by_trip = {}
    for r in rows["stop_times_supplement.txt"]:
        by_trip.setdefault(r["trip_id"], []).append(r)
        assert r["timepoint"] == "1"
    trips = {r["trip_id"]: r for r in rows["trips_supplement.txt"]}
    assert set(by_trip) == set(trips)
    sched = {t.trip_id: t for t in model.schedule.trips}
    pull_out_s = {m: r["pull_out_s"] for m, r in model.schedule.modes.items()}
    for tid, sts in by_trip.items():
        assert [int(r["stop_sequence"]) for r in sts] == [1, 2, 3], tid
        times = [t for r in sts for t in (secs(r["arrival_time"]), secs(r["departure_time"]))]
        assert times == sorted(times) and times[0] >= 0, tid
        trip = trips[tid]
        if trip["TODS_trip_type"] == "pull-out":
            assert sts[0]["stop_id"].startswith("depot/")
            # It reaches the stop pull_out_s before a trip of its block leaves from it.
            nxt = [t for t in sched.values() if t.block_id == trip["block_id"]
                   and t.departure - pull_out_s[_mode(trip["route_id"])] == secs(sts[2]["arrival_time"])]
            assert len(nxt) == 1 and nxt[0].stop_times[0].stop.stop_id == sts[2]["stop_id"], tid
        else:
            assert sts[2]["stop_id"].startswith("depot/")
            prev = [t for t in sched.values() if t.block_id == trip["block_id"]
                    and t.arrival == secs(sts[0]["departure_time"])]
            assert len(prev) == 1 and prev[0].stop_times[-1].stop.stop_id == sts[0]["stop_id"], tid


def _mode(route_id):
    return route_id.split("/", 1)[1]


def test_a_bus_pull_out_leaves_by_its_gate(rows):
    sts = [r for r in rows["stop_times_supplement.txt"] if r["trip_id"] == "deadhead/route/bus-8/weekday/1/pull-out/045350"]
    assert [(r["stop_id"], r["arrival_time"], r["departure_time"]) for r in sts] == [
        ("depot/epsilon-outstation", "04:53:50", "04:53:50"),
        ("gate/epsilon-outstation-north", "04:53:50", "04:53:50"),
        ("stop/bus-0092", "04:55:00", "04:55:00"),
    ]


def test_a_train_changes_ends_at_the_junction(rows, model):
    """Bearing Yard's path to Headway Heights reverses where its lead meets the Headway Line: the train stands at
    the junction for the yard's reverse_s."""
    sts = [r for r in rows["stop_times_supplement.txt"]
           if r["trip_id"] == "deadhead/line/rail-r1/weekday/2/pull-out/044332"]
    assert [(r["stop_id"], r["arrival_time"], r["departure_time"]) for r in sts] == [
        ("depot/bearing-yard", "04:43:32", "04:43:32"),
        ("junction/bearing-yard-lead", "04:43:55", "04:48:55"),
        ("station/headway-heights/rail-r1", "04:55:00", "04:55:00"),
    ]
    depot = model.plan.fleet.depot("depot/bearing-yard")
    assert depot is not None
    plan = model.plan
    way = plan.way("pull-out", depot, depot.id, "station/headway-heights")
    assert plan.planned(way, "weekday", secs("04:55:00")).planned == secs("04:55:00") - secs("04:43:32")


def test_run_events_one_run_per_block(rows, model):
    runs = {}
    for r in rows["run_events.txt"]:
        runs.setdefault((r["service_id"], r["run_id"]), []).append(r)
        assert r["run_id"] == f"block-run/{r['block_id']}" and r["job_type"] == "Operator"
    blocks = {(sid, b.block_id) for sid, bs in model.blocks.items() for b in bs}
    assert {(sid, rid.split("/", 1)[1]) for sid, rid in runs} == blocks
    worked = {}
    for (sid, rid), events in runs.items():
        assert [int(e["event_sequence"]) for e in events] == list(range(10, 10 * len(events) + 1, 10))
        assert events[0]["event_type"] == "Report Time" and events[-1]["event_type"] == "Sign-Off"
        assert events[1]["event_type"] == "Pull-Out" and events[-2]["event_type"] == "Pull-Back"
        on = [e for e in events if e["trip_id"]]
        assert len(on) == len(events) - 2
        for e in events:
            assert (e["start_mid_trip"], e["end_mid_trip"]) == (("2", "2") if e["trip_id"] else ("", ""))
        for a, b in zip(on, on[1:]):
            assert secs(a["end_time"]) <= secs(b["start_time"]), "events with a trip never overlap"
            assert a["end_location"] == b["start_location"], "each event starts where the one before it ended"
        for e in on:
            if e["event_type"] == "Operator":
                worked[e["trip_id"]] = worked.get(e["trip_id"], 0) + 1
    assert worked == {t.trip_id: 1 for t in model.schedule.trips}, "every trip is in exactly one run"


def test_report_and_sign_off(rows, model):
    events = [r for r in rows["run_events.txt"] if r["run_id"] == "block-run/route/bus-8/weekday/1"]
    depot = model.plan.fleet.depot("depot/epsilon-outstation")
    report, pull_out = events[0], events[1]
    assert report["start_location"] == report["end_location"] == "depot/epsilon-outstation"
    assert report["start_time"] == report["end_time"]
    assert secs(pull_out["start_time"]) - secs(report["start_time"]) == depot.report_s == 900
    sign_off, pull_in = events[-1], events[-2]
    assert secs(sign_off["start_time"]) - secs(pull_in["end_time"]) == depot.sign_off_s == 600


def test_vehicles_every_unit_with_its_fleet_number(rows, model):
    units = sorted((u for d in model.plan.fleet.depots for u in d.units), key=str.encode)
    assert [(r["vehicle_id"], r["vehicle_label"]) for r in rows["vehicles.txt"]] == [(u, fleet.label(u)) for u in units]
    assert len(units) == 71 + 3 + 10 + 24


def test_vehicle_assignments_are_the_realtime_units(rows, model):
    got = {(r["date"], r["block_id"]): r["vehicle_id"] for r in rows["vehicle_assignments.txt"]}
    # The test vectors of specs/behaviors/non-revenue.md#test-vectors.
    assert got[("20270301", "route/bus-8/weekday/1")] == "bus/8002"
    assert got[("20270301", "route/bus-8/weekday/2")] == "bus/8003"
    assert got[("20270306", "route/bus-8/weekend/1")] == "bus/8003"
    assert got[("20270306", "route/bus-8/weekend/2")] == "bus/8002"
    assert sorted({d for d, _ in got}) == [f"202703{d:02d}" for d in range(1, 8)]
    for (d, block_id), unit in got.items():
        o = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).toordinal()
        block = next(b for bs in model.blocks.values() for b in bs if b.block_id == block_id)
        assert model.unit(block, o)[0] == unit
    for r in rows["vehicle_assignments.txt"]:
        assert r["service_id"] == r["block_id"].split("/")[2]


def test_the_window_stops_at_the_end_of_the_calendar(export):
    rows = export.assignments("2099-12-29")
    assert sorted({r["date"] for r in rows}) == ["20991229", "20991230", "20991231"]
    assert export.files("2099-12-29")["trips_supplement.txt"] == export.files(START)["trips_supplement.txt"]


# ---------------------------------------------------------------- the standard's supplement rules


def test_apply_follows_the_standards_example():
    """The example of the reference's "Supplement Files" section, row for row."""
    gtfs_stops = "stop_id,stop_name,stop_desc,stop_url\n1,One,Unmodified in TODS,example.com/1\n" \
                 "2,Two,Deleted in TODS,example.com/2\n3,Three,Will be modified in TODS,example.com/3\n"
    supplement = "stop_id,stop_name,stop_desc,TODS_delete\n2,,,1\n3,,Has been modified by TODS,\n4,Four,New in TODS,\n"
    got = tods.apply({"stops.txt": gtfs_stops}, {"stops_supplement.txt": supplement})
    assert got == {"stops.txt": "stop_id,stop_name,stop_desc,stop_url\n1,One,Unmodified in TODS,example.com/1\n"
                                "3,Three,Has been modified by TODS,example.com/3\n4,Four,New in TODS,\n"}


def test_apply_matches_stop_times_by_trip_and_sequence():
    st = "trip_id,arrival_time,stop_id,stop_sequence\na,10:00:00,s1,1\na,10:05:00,s2,2\n"
    sup = "trip_id,stop_sequence,arrival_time\na,02,10:06:00\nb,1,11:00:00\n"
    got = tods.apply({"stop_times.txt": st}, {"stop_times_supplement.txt": sup, "vehicles.txt": "vehicle_id\nx\n"})
    assert got == {"stop_times.txt": "trip_id,arrival_time,stop_id,stop_sequence\na,10:00:00,s1,1\na,10:06:00,s2,2\n"
                                     "b,11:00:00,,1\n"}


def test_the_applied_schedule_holds_together(gtfs_texts, texts):
    """The schedule with the supplements applied: every reference resolves, and no two trips of a block overlap."""
    merged = tods.apply(gtfs_texts, texts)
    assert list(merged) == list(gtfs_texts)
    for name in ("agency.txt", "calendar.txt", "shapes.txt", "feed_info.txt"):
        assert merged[name] == gtfs_texts[name]
    read = {n: list(csv.DictReader(io.StringIO(t))) for n, t in merged.items()}
    assert len(read["trips.txt"]) == 5029 + 696 and len(read["stop_times.txt"]) == len(
        list(csv.DictReader(io.StringIO(gtfs_texts["stop_times.txt"])))) + 2088
    routes = {r["route_id"] for r in read["routes.txt"]}
    stops = {r["stop_id"] for r in read["stops.txt"]}
    services = {r["service_id"] for r in read["calendar.txt"]}
    span = {}
    for r in read["trips.txt"]:
        assert r["route_id"] in routes and r["service_id"] in services
    for r in read["stop_times.txt"]:
        assert r["stop_id"] in stops
        a, b = span.get(r["trip_id"], (None, None))
        t0, t1 = secs(r["arrival_time"]), secs(r["departure_time"])
        span[r["trip_id"]] = (t0 if a is None else min(a, t0), t1 if b is None else max(b, t1))
    blocks = {}
    for r in read["trips.txt"]:
        blocks.setdefault((r["service_id"], r["block_id"]), []).append(span[r["trip_id"]])
    for key, spans in blocks.items():
        spans.sort()
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            assert a1 <= b0, f"{key}: two trips overlap"


# ---------------------------------------------------------------- byte determinism and the command


def copy_world(dest):
    dest.mkdir(parents=True)
    shutil.copytree(REPO / "world", dest / "world")
    shutil.copytree(REPO / ".gitsheets", dest / ".gitsheets")
    return dest


def test_two_builds_are_byte_identical(tmp_path, export):
    other = tods.Export(realtime.Model(schedule.build(world.load(copy_world(tmp_path / "elsewhere" / "b")))))
    a, b = export.zip(START), other.zip(START)
    assert a == b
    with zipfile.ZipFile(io.BytesIO(a)) as z:
        assert z.namelist() == FILES
        for info in z.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0)


def test_the_public_schedule_is_unchanged(w, gtfs_texts):
    """The export adds a file beside the schedule. It changes no byte of the schedule zip."""
    assert "TODS" not in "".join(gtfs_texts.values())
    assert gtfs.build(w) == gtfs.zip_bytes(gtfs_texts)


def test_the_command_writes_the_zip_and_the_applied_feed(tmp_path, export, gtfs_texts, texts, capsys):
    out, applied = tmp_path / "out" / "tods.zip", tmp_path / "applied.zip"
    assert cli.main(["tods", "--root", str(REPO), "--out", str(out), "--applied", str(applied)]) == 0
    assert out.read_bytes() == export.zip(START)
    assert applied.read_bytes() == gtfs.zip_bytes(tods.apply(gtfs_texts, texts))
    said = capsys.readouterr().out
    assert "tods: TODS 2.1.0" in said and "vehicle_assignments.txt 577" in said
    other = tmp_path / "other.zip"
    assert cli.main(["tods", "--root", str(REPO), "--out", str(other), "--date", "2027-03-08"]) == 0
    with zipfile.ZipFile(other) as z:
        assert z.read("vehicle_assignments.txt").decode().splitlines()[1].startswith("20270308,")


def test_the_command_refuses_a_bad_date(tmp_path, capsys):
    out = tmp_path / "tods.zip"
    assert cli.main(["tods", "--root", str(REPO), "--out", str(out), "--date", "2025-12-31"]) == 2
    assert not out.exists()


# ---------------------------------------------------------------- the endpoint


AT_S = calendar.timegm((2027, 3, 1, 7, 30, 0))


class Clock:
    def __init__(self, seconds):
        self.ns = int(seconds * 1_000_000_000)

    def __call__(self):
        return self.ns


@pytest.fixture(scope="module")
def app():
    return service.create_app(REPO, clock=Clock(AT_S))


@pytest.fixture
def client(app):
    app.app.state.service.clock.ns = AT_S * 1_000_000_000
    return TestClient(app)


def test_the_endpoint_serves_the_build(client, export):
    svc = client.app.app.state.service
    r = client.get(f"/gtfs/tods.zip?date={START}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert r.content == export.zip(START)
    assert r.headers["etag"] == f'"{svc.feed_version}-{svc.service_version}-tods-20270301"'
    assert r.headers["cache-control"] == "public, max-age=86400"
    assert "content-encoding" not in r.headers
    h = client.head(f"/gtfs/tods.zip?date={START}")
    assert h.status_code == 200 and h.content == b"" and h.headers["content-length"] == r.headers["content-length"]


def test_without_a_date_it_starts_today(client, export):
    svc = client.app.app.state.service
    svc.clock.ns = (AT_S + 2 * 86400) * 1_000_000_000          # Wednesday 2027-03-03, 07:30
    r = client.get("/gtfs/tods.zip")
    assert r.status_code == 200 and r.content == export.zip("2027-03-03")
    assert r.headers["etag"].endswith('-tods-20270303"')
    assert r.headers["cache-control"] == "public, max-age=300"
    svc.clock.ns = (AT_S + 16 * 3600 + 25 * 60) * 1_000_000_000   # 23:55: five minutes to midnight
    assert client.get("/gtfs/tods.zip").headers["cache-control"] == "public, max-age=300"
    svc.clock.ns = (AT_S + 16 * 3600 + 28 * 60 + 20) * 1_000_000_000   # 23:58:20
    assert client.get("/gtfs/tods.zip").headers["cache-control"] == "public, max-age=100"


def test_the_profile_prefix_gives_the_same_bytes(client):
    plain = client.get(f"/gtfs/tods.zip?date={START}")
    under = client.get(f"/p/baseline/gtfs/tods.zip?date={START}")
    assert under.status_code == 200 and under.content == plain.content
    assert under.headers["etag"] == plain.headers["etag"]
    assert client.get(f"/p/nope/gtfs/tods.zip?date={START}").status_code == 400
    assert client.get(f"/gtfs/tods.zip?date={START}&profile=nope").content == plain.content


@pytest.mark.parametrize("query", ["date=2027-3-1", "date=20270301", "date=", "date=2027-02-30",
                                   "date=2025-12-31", "date=2100-01-01", f"date={START}&date={START}"])
def test_a_bad_date_is_a_400(client, query):
    r = client.get(f"/gtfs/tods.zip?{query}")
    assert r.status_code == 400, query
    body = r.json()
    assert body["error"] == "bad_parameter" and body["parameter"] == "date" and body["message"]


@pytest.mark.skipif("not config.getoption('--gtfs-validator')",
                    reason="runs the pinned GTFS validator; pass --gtfs-validator (needs Docker or GTFS_VALIDATOR_JAR)")
def test_the_applied_schedule_passes_the_validator_gate(tmp_path, gtfs_texts, texts):
    import json
    zip_path = tmp_path / "applied.zip"
    zip_path.write_bytes(gtfs.zip_bytes(tods.apply(gtfs_texts, texts)))
    out = tmp_path / "validator"
    run = subprocess.run([str(REPO / "tools/gtfs-validator/run.sh"), str(zip_path), str(out)], cwd=REPO)
    assert run.returncode == 0
    report = json.loads((out / "report.json").read_text())
    errors = {n["code"] for n in report["notices"] if n["severity"] == "ERROR"}
    assert errors <= {"point_near_origin"}, errors
