"""The GTFS Schedule build: files, fields, ids and times as specs/feeds/gtfs-schedule.md and
specs/world/service.md say, and the same bytes every time.

These tests read the committed world and never change it; tests that edit the world edit a copy.
"""
import csv
import hashlib
import io
import math
import shutil
import subprocess
import zipfile
from collections import Counter, defaultdict

import pytest

from conftest import ALIGNMENTS, REPO
from null_island import cli, gtfs, schedule, world

M = 111_320
ORDER = ["agency.txt", "stops.txt", "routes.txt", "trips.txt", "stop_times.txt", "calendar.txt",
         "shapes.txt", "feed_info.txt"]


def read_zip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {i.filename: z.read(i).decode("utf-8") for i in z.infolist()}


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def secs(t):
    return schedule.secs(t)


@pytest.fixture(scope="module")
def built():
    w = world.load(REPO)
    data = gtfs.build(w)
    texts = read_zip(data)
    return {"world": w, "zip": data, "texts": texts, **{n: rows(t) for n, t in texts.items()}}


@pytest.fixture(scope="module")
def recs(built):
    w = built["world"]
    return {s: w.records(s) for s in world.SHEETS}


def owner_stops(recs):
    """route_id -> (mode, [place world id in sequence order], [stop rows])."""
    out = {}
    for sheet, rows_sheet, key, field in (("lines", "line-stations", "line", "station"),
                                          ("routes", "route-stops", "route", "stop")):
        for r in recs[sheet]:
            rs = sorted((x for x in recs[rows_sheet] if x[key] == r["id"]), key=lambda x: x["sequence"])
            out[f"{key}/{r['id']}"] = (r.get("mode", "bus"), [f"{field}/{x[field]}" for x in rs], rs)
    return out


def headway(recs, service, period, route_id):
    ident = route_id.split("/", 1)[1]
    mode = owner_stops(recs)[route_id][0]
    for h in recs["headways"]:
        if h["service"] == service and h["period"] == period:
            return (h.get("overrides") or {}).get(ident, h.get(mode))
    return None


# ---------------------------------------------------------------- structure


def test_zip_holds_the_eight_files_in_order(built):
    with zipfile.ZipFile(io.BytesIO(built["zip"])) as z:
        infos = z.infolist()
    assert [i.filename for i in infos] == ORDER
    for i in infos:
        assert i.date_time == (1980, 1, 1, 0, 0, 0)
        assert i.compress_type == zipfile.ZIP_DEFLATED
        assert i.extra == b""
        assert i.create_system == 3
        assert i.external_attr >> 16 == 0o100644


def test_csv_form(built):
    for name, text in built["texts"].items():
        assert not text.startswith("﻿"), name
        assert "\r" not in text, name
        assert text.endswith("\n"), name
        assert text.splitlines()[0] == ",".join(gtfs.COLUMNS[name]), name


REQUIRED = {
    "agency.txt": ["agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"],
    "stops.txt": ["stop_id", "stop_name", "stop_lat", "stop_lon", "location_type"],
    "routes.txt": ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type",
                   "route_color", "route_text_color"],
    "trips.txt": ["route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "block_id", "shape_id"],
    "stop_times.txt": ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence",
                       "shape_dist_traveled", "timepoint"],
    "calendar.txt": list(gtfs.COLUMNS["calendar.txt"]),
    "shapes.txt": list(gtfs.COLUMNS["shapes.txt"]),
    "feed_info.txt": list(gtfs.COLUMNS["feed_info.txt"]),
}


def test_required_fields_are_filled(built):
    for name, cols in REQUIRED.items():
        assert built[name], name
        for r in built[name]:
            for c in cols:
                assert r[c] != "", f"{name} {c} empty in {r}"


KEYS = {
    "stops.txt": lambda r: (r["stop_id"].encode(),),
    "routes.txt": lambda r: (r["route_id"].encode(),),
    "trips.txt": lambda r: (r["trip_id"].encode(),),
    "stop_times.txt": lambda r: (r["trip_id"].encode(), int(r["stop_sequence"])),
    "calendar.txt": lambda r: (r["service_id"].encode(),),
    "shapes.txt": lambda r: (r["shape_id"].encode(), int(r["shape_pt_sequence"])),
}


def test_rows_are_sorted_by_primary_key_and_unique(built):
    for name, key in KEYS.items():
        keys = [key(r) for r in built[name]]
        assert keys == sorted(keys), name
        assert len(set(keys)) == len(keys), name


def test_agency_and_feed_info(built):
    assert built["agency.txt"] == [{"agency_id": "simta", "agency_name": "Sim Transit Authority",
                                    "agency_url": "https://github.com/JarvusInnovations/null-island",
                                    "agency_timezone": "Etc/UTC", "agency_lang": "en"}]
    fi, = built["feed_info.txt"]
    assert fi["feed_publisher_name"] == "Jarvus Innovations"
    assert fi["feed_contact_url"] == "https://github.com/JarvusInnovations/null-island/issues"
    assert (fi["feed_start_date"], fi["feed_end_date"]) == ("20260101", "20991231")


def test_feed_version_is_the_world_manifest_hash(built):
    fi, = built["feed_info.txt"]
    lines = []
    for top in ("world", ".gitsheets"):
        for p in sorted((REPO / top).rglob("*")):
            if p.is_file():
                rel = p.relative_to(REPO).as_posix()
                lines.append((rel.encode(), f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {rel}\n"))
    manifest = "".join(line for _, line in sorted(lines)).encode()
    assert fi["feed_version"] == hashlib.sha256(manifest).hexdigest()[:12]


@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="needs coreutils sha256sum")
def test_feed_version_matches_the_shell_command(built):
    out = subprocess.run("find world .gitsheets -type f | LC_ALL=C sort | xargs sha256sum | sha256sum",
                         shell=True, cwd=REPO, capture_output=True, text=True, check=True).stdout
    assert built["feed_info.txt"][0]["feed_version"] == out[:12]


# ---------------------------------------------------------------- stops and routes


def test_stops_come_from_stations_platforms_and_bus_stops(built, recs):
    stops = {r["stop_id"]: r for r in built["stops.txt"]}
    expected = set()
    for s in recs["stations"]:
        p = stops[f"station/{s['id']}"]
        assert (p["location_type"], p["parent_station"], p["stop_name"]) == ("1", "", s["name"])
        expected.add(f"station/{s['id']}")
    lines = {r["id"]: r for r in recs["lines"]}
    for ls in recs["line-stations"]:
        sid = f"station/{ls['station']}/{ls['line']}"
        p = stops[sid]
        st = stops[f"station/{ls['station']}"]
        assert p["location_type"] == "0" and p["parent_station"] == f"station/{ls['station']}"
        assert p["platform_code"] == lines[ls["line"]]["ref"]
        assert (p["stop_lat"], p["stop_lon"]) == (st["stop_lat"], st["stop_lon"])
        expected.add(sid)
    for s in recs["stops"]:
        p = stops[f"stop/{s['id']}"]
        assert (p["location_type"], p["parent_station"], p["stop_name"]) == ("0", "", s["name"])
        assert (float(p["stop_lat"]), float(p["stop_lon"])) == (s["lat"], s["lon"])
        expected.add(f"stop/{s['id']}")
    assert set(stops) == expected
    city_hall = stops["station/city-hall"]
    assert (city_hall["stop_lat"], city_hall["stop_lon"]) == ("0", "0")


def test_routes(built, recs):
    routes = {r["route_id"]: r for r in built["routes.txt"]}
    assert set(routes) == {f"line/{r['id']}" for r in recs["lines"]} | {f"route/{r['id']}" for r in recs["routes"]}
    types = {"subway": "1", "rail": "2", "bus": "3"}
    for r in recs["lines"] + recs["routes"]:
        g = routes[f"{'line' if 'mode' in r else 'route'}/{r['id']}"]
        assert g["route_type"] == types[r.get("mode", "bus")]
        assert (g["route_short_name"], g["route_long_name"]) == (r["ref"], r["name"])
        assert g["route_color"] == r["colour"][1:].upper()
    assert gtfs.text_colour("#ffffff") == "000000" and gtfs.text_colour("#2b2b2b") == "FFFFFF"


# ---------------------------------------------------------------- trips


def test_referential_integrity(built):
    routes = {r["route_id"] for r in built["routes.txt"]}
    services = {r["service_id"] for r in built["calendar.txt"]}
    shapes = {r["shape_id"] for r in built["shapes.txt"]}
    stops = {r["stop_id"]: r for r in built["stops.txt"]}
    trips = {r["trip_id"] for r in built["trips.txt"]}
    for t in built["trips.txt"]:
        assert t["route_id"] in routes and t["service_id"] in services and t["shape_id"] in shapes
        assert t["shape_id"] == f"{t['route_id']}/{t['direction_id']}"
        assert t["trip_id"].startswith(f"{t['route_id']}/{t['service_id']}/{t['direction_id']}/")
        assert t["block_id"].startswith(f"{t['route_id']}/{t['service_id']}/")
    for st in built["stop_times.txt"]:
        assert st["trip_id"] in trips
        assert stops[st["stop_id"]]["location_type"] == "0"
    assert {st["trip_id"] for st in built["stop_times.txt"]} == trips
    assert {t["shape_id"] for t in built["trips.txt"]} == shapes
    used = {st["stop_id"] for st in built["stop_times.txt"]}
    assert used == {s for s, r in stops.items() if r["location_type"] == "0"}


def by_trip(built):
    out = defaultdict(list)
    for st in built["stop_times.txt"]:
        out[st["trip_id"]].append(st)
    return out


def test_trip_ids_name_their_first_departure(built):
    times = by_trip(built)
    for t in built["trips.txt"]:
        first = times[t["trip_id"]][0]["departure_time"].replace(":", "")
        assert t["trip_id"].endswith("/" + first)


def test_trips_follow_the_headways(built, recs):
    """Each line's departures from its first stop are the period starts plus whole headways, per direction."""
    periods = {p["id"]: p for p in recs["periods"]}
    owners = owner_stops(recs)
    times = by_trip(built)
    got = defaultdict(list)
    for t in built["trips.txt"]:
        got[(t["route_id"], t["service_id"], t["direction_id"])].append(secs(times[t["trip_id"]][0]["departure_time"]))
    expected = defaultdict(list)
    for route_id, (mode, places, _) in owners.items():
        loop = places[0] == places[-1]
        for svc in recs["services"]:
            for pid, p in periods.items():
                h = headway(recs, svc["id"], pid, route_id)
                if h is None:
                    continue
                deps = list(range(secs(p["start"]), secs(p["end"]), h * 60))
                for d in (["0"] if loop else ["0", "1"]):
                    expected[(route_id, svc["id"], d)] += deps
    assert {k: sorted(v) for k, v in got.items()} == {k: sorted(v) for k, v in expected.items()}


def test_trip_counts_per_route_and_service(built, recs):
    periods = {p["id"]: p for p in recs["periods"]}
    counts = Counter((t["route_id"], t["service_id"]) for t in built["trips.txt"])
    for route_id, (_, places, _) in owner_stops(recs).items():
        directions = 1 if places[0] == places[-1] else 2
        for svc in recs["services"]:
            n = 0
            for pid, p in periods.items():
                h = headway(recs, svc["id"], pid, route_id)
                if h is not None:
                    n += math.ceil((secs(p["end"]) - secs(p["start"])) / (h * 60))
            assert counts[(route_id, svc["id"])] == n * directions, (route_id, svc["id"])


def test_first_and_last_departures(built):
    times = by_trip(built)
    span = defaultdict(list)
    for t in built["trips.txt"]:
        span[(t["route_id"], t["service_id"])].append(times[t["trip_id"]][0]["departure_time"])
    first_last = {k: (min(v), max(v)) for k, v in span.items()}
    # Weekday from the start of `early`; night runs to 25:00 every 12 (subway) or 30 (rail, bus) minutes.
    assert first_last[("line/subway-v", "weekday")] == ("05:00:00", "24:48:00")
    assert first_last[("line/rail-r1", "weekday")] == ("05:00:00", "24:30:00")
    assert first_last[("route/bus-7", "weekday")] == ("05:00:00", "24:30:00")
    # Weekend has no early period: from 07:00; night every 15 (subway) or 30 minutes.
    assert first_last[("line/subway-v", "weekend")] == ("07:00:00", "24:45:00")
    assert first_last[("route/bus-1", "weekend")] == ("07:00:00", "24:30:00")


def test_headsigns(built, recs):
    owners = owner_stops(recs)
    names = {f"station/{r['id']}": r["name"] for r in recs["stations"]} | \
            {f"stop/{r['id']}": r["name"] for r in recs["stops"]}
    long_names = {r["route_id"]: r["route_long_name"] for r in built["routes.txt"]}
    for t in built["trips.txt"]:
        places = owners[t["route_id"]][1]
        if places[0] == places[-1]:
            assert t["trip_headsign"] == long_names[t["route_id"]]
        else:
            assert t["trip_headsign"] == names[places[-1] if t["direction_id"] == "0" else places[0]]


# ---------------------------------------------------------------- stop times


def alignment_metres(rid):
    feats = {f["id"]: f for f in world.load(REPO).alignments}
    return [(x * M, y * M) for x, y in feats[rid]["geometry"]["coordinates"]]


def test_stop_times_follow_the_service_rules(built, recs):
    """Times increase, dwell is the mode's at intermediate stops only, and run times are distance over speed."""
    modes = {m["id"]: m for m in recs["modes"]}
    owners = owner_stops(recs)
    trips = {t["trip_id"]: t for t in built["trips.txt"]}
    for tid, sts in by_trip(built).items():
        t = trips[tid]
        mode, places, stop_rows = owners[t["route_id"]]
        m = modes[mode]
        assert [int(s["stop_sequence"]) for s in sts] == list(range(1, len(sts) + 1))
        visit = places if t["direction_id"] == "0" else list(reversed(places))
        assert [s["stop_id"].rsplit("/", 1)[0] if mode != "bus" else s["stop_id"] for s in sts] == visit
        run_given = [r.get("run_time_s") for r in stop_rows[:-1]]
        if t["direction_id"] == "1":
            run_given = list(reversed(run_given))
        for i, s in enumerate(sts):
            arr, dep = secs(s["arrival_time"]), secs(s["departure_time"])
            dwell = m["dwell_s"] if 0 < i < len(sts) - 1 else 0
            assert dep - arr == dwell, (tid, i)
            assert s["timepoint"] == "1"
            if i:
                prev = sts[i - 1]
                d = float(s["shape_dist_traveled"]) - float(prev["shape_dist_traveled"])
                assert d > 0, (tid, i)
                run = arr - secs(prev["departure_time"])
                if run_given[i - 1] is not None:
                    assert run == run_given[i - 1]
                else:
                    # Distances in the file are rounded to 0.1 m, so allow one second either way.
                    assert abs(run - d * 3.6 / m["speed_kmh"]) <= 1, (tid, i, run, d)


def test_run_times_add_up_without_drift(built):
    """Each trip takes the same time as every other trip of its line and direction."""
    durations = defaultdict(set)
    trips = {t["trip_id"]: t for t in built["trips.txt"]}
    for tid, sts in by_trip(built).items():
        t = trips[tid]
        durations[(t["route_id"], t["direction_id"])].add(
            secs(sts[-1]["arrival_time"]) - secs(sts[0]["departure_time"]))
    assert all(len(v) == 1 for v in durations.values())


def test_hand_check_one_bus_and_one_rail_departure(built):
    """Computed by hand from the records: positions on the alignment, the distance rule, speed and dwell.

    Bus 2 runs from bus-0008 (lat 0.02201, lon 0) to bus-0026 (lat 0.02875, lon 0.00054), which are the
    first two points of its alignment: 0.00054 and 0.00674 degrees apart, 752.70 m. At 20 km/h that is
    135.49 s, so 135 s: the 05:00 trip arrives at 05:02:15 and leaves after 20 s dwell at 05:02:35.

    R1 runs from Origin Terminal (lon 0.00719, lat -0.00162) through the alignment point (0.01213, 0.0018)
    to Farebox Lane (0.01976, 0.00791): 668.85 m plus 1088.14 m, 1756.99 m. At 50 km/h that is 126.50 s,
    so 127 s (126.503 rounds up): it arrives at 05:02:07 and leaves after 45 s dwell at 05:02:52.
    """
    bus = math.hypot(0.00054, 0.00674) * M
    assert schedule.round_half_up(bus / (20 / 3.6)) == 135
    rail = (math.hypot(0.01213 - 0.00719, 0.0018 + 0.00162) + math.hypot(0.01976 - 0.01213, 0.00791 - 0.0018)) * M
    assert schedule.round_half_up(rail / (50 / 3.6)) == 127
    sts = by_trip(built)
    b = sts["route/bus-2/weekday/0/050000"][1]
    assert (b["stop_id"], b["arrival_time"], b["departure_time"], b["shape_dist_traveled"]) == \
        ("stop/bus-0026", "05:02:15", "05:02:35", "752.7")
    r = sts["line/rail-r1/weekday/0/050000"][1]
    assert (r["stop_id"], r["arrival_time"], r["departure_time"], r["shape_dist_traveled"]) == \
        ("station/farebox-lane/rail-r1", "05:02:07", "05:02:52", "1757.0")


def test_blocks_never_overlap_and_respect_layover(built, recs):
    modes = {m["id"]: m for m in recs["modes"]}
    owners = owner_stops(recs)
    times = by_trip(built)
    blocks = defaultdict(list)
    for t in built["trips.txt"]:
        sts = times[t["trip_id"]]
        blocks[t["block_id"]].append((secs(sts[0]["departure_time"]), secs(sts[-1]["arrival_time"]),
                                      sts[0]["stop_id"], sts[-1]["stop_id"], t["route_id"]))
    for bid, trips in blocks.items():
        trips.sort()
        layover = modes[owners[trips[0][4]][0]]["layover_s"]
        for a, b in zip(trips, trips[1:]):
            assert a[3] == b[2], bid                 # the next trip starts where the last one ended
            assert b[0] - a[1] >= layover, bid       # after at least the layover
    numbers = defaultdict(set)
    for bid in blocks:
        prefix, n = bid.rsplit("/", 1)
        numbers[prefix].add(int(n))
    assert all(v == set(range(1, len(v) + 1)) for v in numbers.values())


# ---------------------------------------------------------------- shapes and calendar


def test_shapes_match_the_alignments(built, recs):
    feats = {f["id"]: f["geometry"]["coordinates"] for f in world.load(REPO).alignments}
    shapes = defaultdict(list)
    for r in built["shapes.txt"]:
        shapes[r["shape_id"]].append(r)
    owners = owner_stops(recs)
    expected = set()
    for rid, coords in feats.items():
        loop = owners[rid][1][0] == owners[rid][1][-1]
        for d, cs in (("0", coords),) + (() if loop else (("1", list(reversed(coords))),)):
            sid = f"{rid}/{d}"
            expected.add(sid)
            pts = shapes[sid]
            assert [(float(p["shape_pt_lon"]), float(p["shape_pt_lat"])) for p in pts] == [tuple(c) for c in cs]
            assert [int(p["shape_pt_sequence"]) for p in pts] == list(range(1, len(cs) + 1))
            total = 0.0
            for i, p in enumerate(pts):
                if i:
                    total += math.hypot(cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1]) * M
                assert p["shape_dist_traveled"] == f"{total:.1f}"
    assert set(shapes) == expected


def test_stop_distances_lie_on_the_shape(built):
    last = {}
    for r in built["shapes.txt"]:
        last[r["shape_id"]] = float(r["shape_dist_traveled"])
    trips = {t["trip_id"]: t for t in built["trips.txt"]}
    for tid, sts in by_trip(built).items():
        shape = trips[tid]["shape_id"]
        assert float(sts[0]["shape_dist_traveled"]) >= 0
        assert float(sts[-1]["shape_dist_traveled"]) <= last[shape]


def test_calendar_matches_the_services(built, recs):
    days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    expected = []
    for s in sorted(recs["services"], key=lambda s: s["id"]):
        row = {"service_id": s["id"], "start_date": s["start_date"].replace("-", ""),
               "end_date": s["end_date"].replace("-", "")}
        row.update({d: "1" if s[d] else "0" for d in days})
        expected.append(row)
    assert built["calendar.txt"] == expected


# ---------------------------------------------------------------- determinism and change


def copy_world(dest):
    dest.mkdir(parents=True)
    shutil.copytree(REPO / "world", dest / "world")
    shutil.copytree(REPO / ".gitsheets", dest / ".gitsheets")
    return dest


def test_two_builds_are_byte_identical(tmp_path, built):
    a = gtfs.build(world.load(copy_world(tmp_path / "a")))
    b = gtfs.build(world.load(copy_world(tmp_path / "elsewhere" / "b")))
    assert a == b == built["zip"]


def test_the_command_writes_the_zip(tmp_path, built, capsys):
    out = tmp_path / "out" / "schedule.zip"
    assert cli.main(["gtfs", "--root", str(REPO), "--out", str(out)]) == 0
    assert out.read_bytes() == built["zip"]
    assert "gtfs: wrote" in capsys.readouterr().out


def test_the_command_refuses_a_broken_world(w, tmp_path, capsys):
    w.edit_record("world/transit/stops/bus-0001.toml", lambda r: r["tags"].update(route_ref="1;4"))
    out = tmp_path / "schedule.zip"
    assert cli.main(["gtfs", "--root", str(w.root), "--out", str(out)]) == 1
    assert not out.exists()
    assert "gtfs: not built" in capsys.readouterr().out


def diff(before, after):
    """{file: (rows only before, rows only after)} for files that differ."""
    out = {}
    for name in ORDER:
        a, b = before[name].splitlines(), after[name].splitlines()
        if a != b:
            out[name] = (sorted(set(a) - set(b)), sorted(set(b) - set(a)))
    return out


def test_renaming_one_stop_changes_one_row(w, built):
    w.edit_record("world/transit/stops/bus-0026.toml", lambda r: r.update(name="Renamed Stop"))
    after = gtfs.files(world.load(w.root))
    d = diff(built["texts"], after)
    assert set(d) == {"stops.txt", "feed_info.txt"}
    (old,), (new,) = d["stops.txt"]
    assert old.startswith("stop/bus-0026,") and new.startswith("stop/bus-0026,Renamed Stop,")


def test_changing_one_headway_changes_only_that_service_and_mode(w, built):
    w.edit_record("world/service/headways/weekday/midday.toml", lambda r: r.update(bus=20))
    after = gtfs.files(world.load(w.root))
    d = diff(built["texts"], after)
    assert set(d) == {"trips.txt", "stop_times.txt", "feed_info.txt"}
    for name in ("trips.txt", "stop_times.txt"):
        for line in d[name][0] + d[name][1]:
            assert line.startswith("route/bus-") and "/weekday/" in line, line
    before_ids = {line.split(",")[2] for line in built["texts"]["trips.txt"].splitlines()[1:]}
    after_ids = {line.split(",")[2] for line in after["trips.txt"].splitlines()[1:]}
    # Trips added or removed all depart in the midday period, 09:30 to 15:30.
    for tid in before_ids ^ after_ids:
        assert "093000" <= tid.rsplit("/", 1)[1] < "153000", tid
    # Every bus route without its own midday headway went from every 15 to every 20 minutes for six hours:
    # 24 departures to 18, on seven two-way routes (2 to 6, 10 and 11) and three loops. Route 9 has an override.
    assert len(before_ids) - len(after_ids) == 6 * (2 * 7 + 3)


# ---------------------------------------------------------------- the validator (optional)


@pytest.mark.skipif("not config.getoption('--gtfs-validator')",
                    reason="runs the pinned GTFS validator; pass --gtfs-validator (needs Docker or GTFS_VALIDATOR_JAR)")
def test_pinned_validator_passes_the_gate(tmp_path, built):
    import json
    zip_path = tmp_path / "schedule.zip"
    zip_path.write_bytes(built["zip"])
    out = tmp_path / "validator"
    run = subprocess.run([str(REPO / "tools/gtfs-validator/run.sh"), str(zip_path), str(out)], cwd=REPO)
    assert run.returncode == 0
    report = json.loads((out / "report.json").read_text())
    errors = {n["code"] for n in report["notices"] if n["severity"] == "ERROR"}
    # point_near_origin is accepted by name: specs/feeds/gtfs-schedule.md, Points near 0, 0.
    assert errors <= {"point_near_origin"}, errors
