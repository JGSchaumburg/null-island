"""Bus deadhead paths and their planned running times (specs/behaviors/non-revenue.md#the-vehicle-day)."""
import hashlib
import json
import math
import re
import subprocess
import sys

import pytest

from conftest import REPO, WorldCopy
from null_island import deadheads, fleet, schedule, streets, traffic, validate, world

SPEC = REPO / "specs" / "behaviors" / "non-revenue.md"
GARAGE, OUTSTATION = "depot/waypoint-garage", "depot/epsilon-outstation"

# Every deadhead of the committed world, as `_canonical` writes it: kind, depot, gate, stop, segments with their
# direction, length in millimetres and the planned time in every service and period. Paths and times are the same
# on every run and machine (specs/behaviors/determinism.md). A change to the roads, the stops, the depots or the
# typical day moves it, and the spec's table is measured again then.
# Moved on 2026-12-17 by Maeve's Crossing (plans/maeves-crossing.md): Waypoint Garage's pull-out to and pull-in from
# stop/bus-0020 pass the crossing's T on Radius Road, so the block they run is now two segments with new ids. Their
# paths, lengths and planned times are as before, and the spec's table did not move.
DIGEST = "a045c722786127dcdc78d6e1da5f9143da7fdb38b9fcbf3a432fce92491ca21c"


@pytest.fixture(scope="module")
def wo():
    return world.load(REPO)


@pytest.fixture(scope="module")
def sched(wo):
    return schedule.build(wo)


@pytest.fixture(scope="module")
def dh(wo, sched):
    return deadheads.build(wo, sched=sched)


def half_up(x, places=0):
    k = 10 ** places
    return math.floor(x * k + 0.5) / k


def _canonical(d):
    services = [s["id"] for s in d.traffic.services]
    periods = [p for _, _, p in d.periods]
    out = []
    for depot, stops in d.terminals.items():
        for stop in stops:
            for x in (d.pull_out(depot, stop), d.pull_in(depot, stop)):
                out.append([x.kind, x.depot, x.gate, x.stop, [[r.segment, r.forward] for r in x.path.runs],
                            deadheads._mm(x.length), [d.running_time(x, s, p) for s in services for p in periods]])
    return json.dumps(out, separators=(",", ":")).encode()


# -- the spec's table


def table():
    """(depot name, stop name, metres, minutes) of each bus row of the table under "Deadheads today"."""
    text = SPEC.read_text(encoding="utf-8")
    start = text.index("**Deadheads today**")
    rows = []
    for line in text[start:text.index("### The fleet", start)].splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if line.startswith("| Waypoint Garage") or line.startswith("| Epsilon Outstation"):
            stop = re.sub(r" \(.*$", "", cells[1])
            rows.append((cells[0], stop, int(cells[2].split()[0].replace(",", "")), float(cells[3].split()[0])))
    return rows


def first_stops(sched, f, depot):
    """The stop of each block's first trip, for a depot's blocks of every service: where its pull-outs go."""
    blocks = {b.block_id for bs in f.depot(depot).blocks.values() for b in bs}
    first = {}
    for t in sorted(sched.trips, key=lambda t: (t.departure, t.trip_id.encode())):
        if t.block_id in blocks:
            first.setdefault(t.block_id, t.stop_times[0].stop)
    return {s.place: s.name for s in first.values()}


def test_paths_and_times_match_the_spec_table_at_20_kmh(wo, sched, dh):
    """Waypoint Garage's rows, the downtown routes' over the roads of more-depots included, and Epsilon
    Outstation's: every block's first stop has a row, and each row is the pull-out the module computes."""
    f = fleet.build(wo, sched)
    rows = table()
    names = {"Waypoint Garage": GARAGE, "Epsilon Outstation": OUTSTATION}
    want = {}
    for depot_name, stop_name, metres, minutes in rows:
        want[(names[depot_name], stop_name)] = (metres, minutes)
    got = {}
    for depot in (GARAGE, OUTSTATION):
        for stop, name in first_stops(sched, f, depot).items():
            out = dh.pull_out(depot, stop)
            times = {dh.running_time(out, s, p) for s in ("weekday", "weekend") for _, _, p in dh.periods}
            assert len(times) == 1, "the neutral typical day: one time in every service and period"
            t = times.pop()
            assert t == half_up(out.length / (20 / 3.6)), "20 km/h and no signals"
            got[(depot, name)] = (int(half_up(out.length)), half_up(t / 60, 1))
    assert got == want
    assert len(rows) == 12


def test_every_pull_out_leaves_by_the_west_gate_and_pull_ins_match(dh):
    for depot, stops in dh.terminals.items():
        for stop in stops:
            out, back = dh.pull_out(depot, stop), dh.pull_in(depot, stop)
            assert out.gate == back.gate
            if depot == GARAGE:
                assert out.gate == "gate/waypoint-garage-west"
            assert deadheads._mm(out.length) == deadheads._mm(back.length)
            assert dh.running_time(out, "weekday", "midday") == dh.running_time(back, "weekday", "midday")
            assert (out.start.ident, out.end.ident) == (out.gate, stop)
            assert (back.start.ident, back.end.ident) == (stop, back.gate)


def test_terminals_are_the_ends_of_every_pattern(wo, dh, sched):
    f = fleet.build(wo, sched)
    for depot in (GARAGE, OUTSTATION):
        want = set()
        for r in sched.routes:
            if r.route_id in f.depot(depot).serves:
                for p in r.patterns:
                    want |= {p.stops[0].place, p.stops[-1].place}
        assert dh.terminals[depot] == sorted(want, key=str.encode)
    assert len(dh.terminals[GARAGE]) == 11 and dh.terminals[OUTSTATION] == ["stop/bus-0092"]
    assert set(dh.gates) == {GARAGE, OUTSTATION}, "rail and subway yards have no gates"


def test_longest_deadheads(dh):
    assert dh.longest(GARAGE) == (1152, 1152)
    assert dh.longest(OUTSTATION) == (70, 70)
    assert dh.longest("depot/bearing-yard") == (0, 0)
    assert half_up(dh.pull_out(GARAGE, "stop/bus-0067").length) == 6401   # Headway Heights Station


# -- the ends and the match


def test_a_paths_ends_are_within_15_m_of_the_gate_and_the_stop(dh):
    for depot, stops in dh.terminals.items():
        for stop in stops:
            for x in (dh.pull_out(depot, stop), dh.pull_in(depot, stop)):
                gate, place = (x.start, x.end) if x.kind == "pull-out" else (x.end, x.start)
                assert gate.offset <= 15 and place.offset <= 5
                for end, pt in ((gate, x.coords[0] if x.kind == "pull-out" else x.coords[-1]),
                                (place, x.coords[-1] if x.kind == "pull-out" else x.coords[0])):
                    assert streets._dist(streets._xy(end.lonlat), streets._xy(pt)) <= 15


def test_a_path_is_matched_to_the_streets_like_a_detour_path(dh):
    """The path's points, matched by the street model as a detour path is, give its own runs and crossings."""
    for depot, stops in dh.terminals.items():
        for stop in stops:
            for x in (dh.pull_out(depot, stop), dh.pull_in(depot, stop)):
                m = dh.st.match(x.coords)
                assert m.segments == x.path.segments
                assert [r.forward for r in m.runs] == [r.forward for r in x.path.runs]
                assert [c.intersection for c in m.mid_trip()] == [c.intersection for c in x.path.mid_trip()]
                assert abs(m.length - x.length) < 1


def test_the_path_is_the_shortest_by_road(dh):
    """Against an independent search of the street model: the same length, to a millimetre per piece."""
    from test_roads import _road_distance
    for depot, stops in dh.terminals.items():
        gate = dict(dh.gates[depot])
        for stop in stops:
            x = dh.pull_out(depot, stop)
            road = min(_road_distance(dh.st, gate[g], dh.stops[stop]) for g in gate)
            assert abs(road - x.length) < 0.05


def test_ties_go_to_the_first_list_of_segment_ids(dh):
    """Two blocks east and two north on the grid: six paths of one length. The one whose segment ids are first by
    bytes wins, whichever end the search grows from."""
    st = dh.st
    a = dh.place("a", st.intersections["grid-x+1--grid-y+1"].point)
    b = dh.place("b", st.intersections["grid-x+3--grid-y+3"].point)
    steps, _ = dh.between(a, b)
    back, _ = dh.between(b, a, toward=True)
    ids = [s.segment for s in steps if s.length > 0]
    # Every monotone path of four blocks, by brute force.
    def walks(x, y, path):
        if (x, y) == (3, 3):
            yield path
            return
        if x < 3:
            yield from walks(x + 1, y, path + [f"grid-y+{y}/grid-x+{x}/grid-x+{x + 1}"])
        if y < 3:
            yield from walks(x, y + 1, path + [f"grid-x+{x}/grid-y+{y}/grid-y+{y + 1}"])
    every = list(walks(1, 1, []))
    assert len(every) == 6 and all(all(s in st.segments for s in p) for p in every)
    lengths = {sum(deadheads._mm(st.segments[s].length) for s in p) for p in every}
    assert len(lengths) == 1, "the grid's blocks are the same length to the millimetre"
    assert ids == min(every, key=lambda p: [s.encode() for s in p])
    assert [s.segment for s in back if s.length > 0] == min((list(reversed(p)) for p in every),
                                                             key=lambda p: [s.encode() for s in p])
    fresh = deadheads.build(world.load(REPO))
    assert fresh.between(b, a)[0] == back, "the search from either end gives the same path"


def test_a_loop_road_with_no_intersection_goes_the_short_way_round(dh):
    x = dh.pull_out(OUTSTATION, "stop/bus-0092")
    road = dh.st.roads["epsilon-loop-road"]
    assert x.path.segments == ("epsilon-loop-road/end/end",)
    assert x.length < road.length / 2
    assert half_up(x.length) == 392


# -- running times


def test_period_of_a_moment(dh):
    assert dh.period_at(4 * 3600 + 50 * 60) == "early"          # before the first period
    assert dh.period_at(7 * 3600) == "am-peak"
    assert dh.period_at(7 * 3600 - 1) == "early"
    assert dh.period_at(25 * 3600 + 600) == "night"              # after the last


def test_a_pull_out_takes_the_period_of_its_arrival(tmp_path):
    """A slower am-peak on every street: a pull-out that reaches its stop at 07:00 runs at it, one that reaches it
    at 06:59:59 does not, and a pull-in leaving at 07:00 does."""
    w = _copy(tmp_path)
    w.write_record("world/traffic/street-speeds/am-peak-slow.toml", {
        "areas": sorted({f["id"].split("/", 1)[1] for f in w.features("world/map.geojson")
                         if f["id"].startswith("district/")}),
        "id": "am-peak-slow", "name": "Every street slower in the morning peak", "periods": ["am-peak"],
        "speed_kmh": 10})
    d = deadheads.build(world.load(w.root))
    stop = "stop/bus-0014"
    out = d.pull_out(GARAGE, stop)
    slow, usual = d.running_time(out, "weekday", "am-peak"), d.running_time(out, "weekday", "early")
    assert slow == half_up(out.length / (10 / 3.6)) and usual == half_up(out.length / (20 / 3.6))
    assert d.pull_out_time(GARAGE, stop, "weekday", 7 * 3600) == slow
    assert d.pull_out_time(GARAGE, stop, "weekday", 7 * 3600 - 1) == usual
    assert d.pull_in_time(GARAGE, stop, "weekday", 7 * 3600) == slow
    assert d.longest(GARAGE) == (half_up(d.pull_out(GARAGE, "stop/bus-0067").length / (10 / 3.6)),) * 2


def test_a_signal_adds_its_expected_wait(tmp_path, dh):
    """A signal at every intersection where a residential street meets a primary road: each one Westing Station's
    pull-out crosses mid-path adds its frequency times its mean wait, once rounded."""
    w = _copy(tmp_path)
    w.write_record("world/traffic/signals/test-signal.toml", {
        "class": ["primary", "residential"], "frequency": 0.4, "high_s": 40, "id": "test-signal", "low_s": 10,
        "name": "A test signal"})
    d = deadheads.build(world.load(w.root))
    out = d.pull_out(GARAGE, "stop/bus-0014")
    held = [c for c in out.path.mid_trip()
            if sorted(d.st.intersections[c.intersection].highway) == ["primary", "residential"]]
    assert held
    assert d.running_time(out, "weekday", "midday") == half_up(out.length / (20 / 3.6) + len(held) * 0.4 * 25)


def test_a_fixed_cycle_waits_half_its_red_on_average():
    sig = traffic.Signal(0.5, None, None, 90, 0, "x", "class")
    assert deadheads.expected_wait(sig) == 0.5 * 45 / 2
    assert deadheads.expected_wait(None) == 0


# -- determinism


def test_paths_and_times_are_the_same_on_every_run(wo, dh, sched):
    again = deadheads.build(wo, sched=sched)
    assert _canonical(again) == _canonical(dh)
    assert hashlib.sha256(_canonical(dh)).hexdigest() == DIGEST


def test_paths_are_the_same_in_another_process():
    code = ("import hashlib, sys; sys.path.insert(0, 'tests'); from test_deadheads import _canonical; "
            "from null_island import deadheads, world; "
            "print(hashlib.sha256(_canonical(deadheads.build(world.load('.')))).hexdigest())")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO,
                         env={"PYTHONHASHSEED": "12345", "PATH": ""})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == DIGEST


# -- the command


def test_streets_depot_prints_each_deadhead():
    out = subprocess.run([sys.executable, "-m", "null_island.cli", "streets", "--depot", "waypoint-garage"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    assert "depot/waypoint-garage: 2 gates, 11 terminals; longest pull-out 1152 s, longest pull-in 1152 s" in out.stdout
    assert ("pull-out gate/waypoint-garage-west to stop/bus-0014 (Westing Station): 5111 m, 920 s in every service "
            "and period; 25 segments, 24 intersections mid-path") in out.stdout
    assert "segment equator-street-west/grid-x-11/radius-road" in out.stdout
    assert out.stdout.count("\npull-out ") == 11 and out.stdout.count("\npull-in ") == 11


def test_streets_depot_refuses_a_yard():
    out = subprocess.run([sys.executable, "-m", "null_island.cli", "streets", "--depot", "bearing-yard"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 2 and "no bus depot" in out.stderr


# -- M23


def test_m23_counts_the_longest_deadheads(tmp_path):
    """Operators who report 10,161 s before the pull-out leave a margin of 1,000 s with no deadheads, which passed
    before, and fail once Waypoint Garage's longest pull-out and pull-in, 1,152 s each, are counted."""
    w = _copy(tmp_path)
    w.edit_record("world/transit/depots/waypoint-garage.toml", lambda r: r.update(report_s=900 + 11161 - 1000))
    wl = world.load(w.root)
    problems = validate.run(wl)
    assert {p.code for p in problems} == {"M23"}
    assert "with its longest pull-in of 1152 s and pull-out of 1152 s" in str(problems[0])
    s = schedule.build(wl)
    g = fleet.build(wl, s).depot(GARAGE)
    sign_off = max(b.last_arrival for b in g.blocks["weekday"]) + g.sign_off_s
    report = 86400 + min(b.first_departure for b in g.blocks["weekday"]) - 300 - g.report_s
    assert report - sign_off == 1000


def test_m23_margin_today(wo, sched, dh):
    """The tightest depot across dates, with its deadheads: Waypoint Garage, 8,857 s."""
    f = fleet.build(wo, sched)
    g = f.depot(GARAGE)
    d_out, d_in = dh.longest(GARAGE)
    sign_off = max(b.last_arrival for b in g.blocks["weekday"]) + d_in + g.sign_off_s
    report = 86400 + min(b.first_departure for b in g.blocks["weekday"]) - 300 - d_out - g.report_s
    assert report - sign_off == 8857


def _copy(tmp_path):
    import shutil
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copytree(REPO / "world", root / "world")
    shutil.copytree(REPO / ".gitsheets", root / ".gitsheets")
    return WorldCopy(root)
