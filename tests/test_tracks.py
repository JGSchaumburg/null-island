"""Rail and subway deadheads over the alignments and the leads (specs/behaviors/non-revenue.md#the-vehicle-day)."""
import math
import re

import pytest

from conftest import REPO
from null_island import tracks, validate, world

SPEC = REPO / "specs" / "behaviors" / "non-revenue.md"
YARDS = {"depot/bearing-yard": "track/bearing-yard-lead", "depot/antipode-yard": "track/antipode-yard-lead"}
# The planned running times in whole seconds, as the spec gives them.
SECONDS = {
    ("depot/bearing-yard", "station/origin-terminal"): 103,
    ("depot/bearing-yard", "station/headway-heights"): 688,   # 388 s running and 300 s changing ends
    ("depot/bearing-yard", "station/epsilon-point"): 655,
    ("depot/antipode-yard", "station/easting"): 119,
    ("depot/antipode-yard", "station/westing"): 659,
    ("depot/antipode-yard", "station/southing"): 659,
    ("depot/antipode-yard", "station/northing"): 749,
}


@pytest.fixture(scope="module")
def real():
    return world.load(REPO)


@pytest.fixture(scope="module")
def t(real):
    return tracks.build(real)


def deadheads_today():
    text = SPEC.read_text(encoding="utf-8")
    start = text.index("**Deadheads today**")
    return text[start:text.index("\n### ", start)]


def table_rows(text, first_cell):
    return [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines()
            if line.startswith(f"| {first_cell}")]


def test_every_terminal_of_every_yard_has_a_deadhead(t):
    assert sorted(t.deadheads) == sorted(SECONDS)


def test_times_match_the_spec(t):
    assert {k: d.time_s for k, d in t.deadheads.items()} == SECONDS
    text = deadheads_today()
    for (_, _), s in SECONDS.items():
        assert f"{s} s" in text


@pytest.mark.parametrize("yard", ["Bearing Yard", "Antipode Yard"])
def test_paths_match_the_spec_table(real, t, yard):
    names = {r["name"]: f"station/{r['id']}" for r in real.records("stations")}
    wid = f"depot/{yard.lower().replace(' ', '-')}"
    rows = [r for r in table_rows(deadheads_today(), yard) if len(r) == 4]
    seen = set()
    longest = max(d.time_s for d in t.of(wid))
    for _, to, path, time in rows:
        stations = [sid for name, sid in names.items() if re.search(rf"\b{name}\b", to.split(" through ")[0])]
        assert stations, to
        for sid in stations:
            d = t.pull_out(wid, sid)
            assert path.startswith(f"{round(d.length_m):,} m"), (to, d.length_m)
            assert time == f"{d.time_s / 60:.1f} min", (to, d.time_s)
            assert ("the longest" in to) == (d.time_s == longest), to
            if " on the lead" in path:
                assert f"{round(d.lead_m):,} m of it on the lead" in path or "all of it on the lead" in path
            seen.add(sid)
    assert seen == {s for (dep, s) in SECONDS if dep == wid}


def test_time_is_the_line_at_the_mode_speed_and_the_lead_at_yard_speed(real, t):
    speeds = {r["id"]: r["speed_kmh"] for r in real.records("modes")}
    for (wid, _), d in t.deadheads.items():
        mode = "rail" if wid == "depot/bearing-yard" else "subway"
        line_m = d.length_m - d.lead_m
        turns = 300 * len(d.reversals)
        assert d.time_s == math.floor(line_m / (speeds[mode] / 3.6) + d.lead_m / (15 / 3.6) + turns + 0.5)
        assert {p.speed_kmh for p in d.pieces if p.track.startswith("line/")} <= {speeds[mode]}
        assert {p.speed_kmh for p in d.pieces if p.track.startswith("track/")} == {15}


def test_a_pull_out_starts_at_the_lead_yard_end_and_ends_at_the_terminal(real, t):
    feats = {f["id"]: f for f in real.map}
    stations = {f"station/{r['id']}": r for r in real.records("stations")}
    for (wid, sid), d in t.deadheads.items():
        lead = feats[YARDS[wid]]["geometry"]["coordinates"]
        first = d.pieces[0]
        assert first.track == YARDS[wid]
        assert sum(p.track == YARDS[wid] for p in d.pieces) == 1
        assert list(first.coords[0]) in (lead[0], lead[-1])
        assert tracks._in_yard(real, wid, first.coords[0])
        st = stations[sid]
        end = d.pieces[-1].coords[-1]
        assert math.dist(tracks._xy(end), tracks._xy((st["lon"], st["lat"]))) < 1e-6
        assert d.stations[-1] == (sid, pytest.approx(d.length_m))
        for a, b in zip(d.pieces, d.pieces[1:]):
            assert math.dist(tracks._xy(a.coords[-1]), tracks._xy(b.coords[0])) <= tracks.JOIN_M


def test_the_lead_joins_its_line_at_the_nearest_point(real, t):
    feats = {f["id"]: f for f in real.map}
    for wid, lead_id in YARDS.items():
        lead = feats[lead_id]
        line = tracks._Polyline(next(f for f in real.alignments if f["id"] == lead["properties"]["joins"])
                                ["geometry"]["coordinates"])
        d = t.of(wid)[0]
        join = d.pieces[1].coords[0] if len(d.pieces) > 1 else d.pieces[0].coords[-1]
        s, off = line.project(tracks._xy(join))
        assert off < 1e-6
        line_end = d.pieces[0].coords[-1]
        assert line.project(tracks._xy(line_end))[1] <= tracks.JOIN_M


def test_subway_trains_of_both_lines_reach_their_yard_through_city_hall(t):
    for sid in ("station/northing", "station/southing"):         # the Vermilion Line's terminals
        d = t.pull_in("depot/antipode-yard", sid)
        assert "station/city-hall" in [s for s, _ in d.stations]
        tracks_run = [p.track for p in d.pieces]
        assert tracks_run[0] == "line/subway-v" and "line/subway-c" in tracks_run
        assert tracks_run[-1] == "track/antipode-yard-lead"
    d = t.pull_in("depot/antipode-yard", "station/westing")       # the Cerulean Line's far end
    assert "station/city-hall" in [s for s, _ in d.stations]
    assert t.pull_in("depot/antipode-yard", "station/easting").stations == (("station/easting", 0.0),)


def test_rail_trains_reach_the_epsilon_line_at_origin_terminal(t):
    d = t.pull_out("depot/bearing-yard", "station/epsilon-point")
    names = [s for s, _ in d.stations]
    assert names[0] == "station/origin-terminal"
    assert [p.track for p in d.pieces][:3] == ["track/bearing-yard-lead", "line/rail-r1", "line/rail-r1"]
    assert {p.track for p in d.pieces[3:]} == {"line/rail-r2"}


def test_a_pull_in_is_the_pull_out_backwards(t):
    for (wid, sid), out in t.deadheads.items():
        back = t.pull_in(wid, sid)
        assert back.kind == "pull-in" and out.kind == "pull-out"
        assert back.time_s == out.time_s
        assert [p.track for p in back.pieces] == [p.track for p in reversed(out.pieces)]
        assert all(b.coords == tuple(reversed(o.coords)) for b, o in zip(back.pieces, reversed(out.pieces)))
        assert [s for s, _ in back.stations] == [s for s, _ in reversed(out.stations)]
        assert [m for _, m in back.stations] == pytest.approx([out.length_m - m for _, m in reversed(out.stations)])
        assert back.reverse() == out


def test_longest_is_each_yards_longest_deadhead(t):
    assert t.longest("depot/bearing-yard") == (688, 688)
    assert t.longest("depot/antipode-yard") == (749, 749)
    assert t.longest("depot/waypoint-garage") == (0, 0)


def test_the_same_on_every_build(real, t):
    again = tracks.build(world.load(REPO))
    assert again == t
    assert again.deadheads == tracks.build(real).deadheads


def test_m23_counts_the_yards_deadheads(real):
    ctx = validate.Context(real)
    assert validate._yard_deadheads(ctx) == {"depot/bearing-yard": (688, 688), "depot/antipode-yard": (749, 749)}


def test_only_the_path_to_headway_heights_reverses(t):
    """Bearing Yard's lead faces Origin Terminal: a train for Headway Heights runs off it onto the line and reverses
    at the join. The subway's turn at City Hall is 90 degrees, not a reversal (decision 6, 2026-12-15)."""
    rev = {k: d.reversals for k, d in t.deadheads.items() if d.reversals}
    assert rev == {("depot/bearing-yard", "station/headway-heights"): (1,)}
    d = t.pull_out("depot/bearing-yard", "station/headway-heights")
    a, b = tracks._heading(d.pieces[0].coords, True), tracks._heading(d.pieces[1].coords, False)
    assert 170 < abs((b - a + 180) % 360 - 180) < 175
    assert d.reverse_s == 300 and t.pull_in("depot/bearing-yard", "station/headway-heights").reversals == (len(d.pieces) - 1,)
    for sid in ("station/northing", "station/southing"):
        n = t.pull_out("depot/antipode-yard", sid)
        k = next(i for i, p in enumerate(n.pieces) if p.track == "line/subway-v")
        a, b = tracks._heading(n.pieces[k - 1].coords, True), tracks._heading(n.pieces[k].coords, False)
        assert abs((b - a + 180) % 360 - 180) == pytest.approx(90, abs=1)
    assert t.between("depot/bearing-yard", "station/origin-terminal", "station/headway-heights").reversals == ()


def test_the_change_of_ends_is_the_yards_reverse_s(w):
    w.edit_record("world/transit/depots/bearing-yard.toml", lambda r: r.update(reverse_s=0))
    assert w.problems() == []
    t0 = tracks.build(world.load(w.root))
    assert t0.pull_out("depot/bearing-yard", "station/headway-heights").time_s == 388
    assert t0.longest("depot/bearing-yard") == (655, 655)
    w.edit_record("world/transit/depots/bearing-yard.toml", lambda r: r.pop("reverse_s"))
    assert w.problems() == []
    assert tracks.build(world.load(w.root)).pull_out("depot/bearing-yard", "station/headway-heights").time_s == 388


def test_the_seconds_table_matches(real, t):
    names = {r["name"]: f"station/{r['id']}" for r in real.records("stations")}
    got = {}
    for yard in ("Bearing Yard", "Antipode Yard"):
        wid = f"depot/{yard.lower().replace(' ', '-')}"
        for _, to, running, turns, time in [r for r in table_rows(deadheads_today(), yard) if len(r) == 5]:
            d = t.pull_out(wid, names[to])
            run = tracks.round_half_up(math.fsum(p.running_s for p in d.pieces))
            got[(wid, names[to])] = (running, turns, time)
            assert (running, turns, time) == (f"{run} s", str(len(d.reversals)), f"{d.time_s} s")
    assert sorted(got) == sorted(SECONDS)
