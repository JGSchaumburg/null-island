"""The fleet: depot records, fleet sizes, units and their daily assignment (specs/behaviors/non-revenue.md#the-fleet,
specs/behaviors/determinism.md#the-key)."""
import datetime
import hashlib
import inspect
import io
import re
import shutil
import zipfile

import pytest

from conftest import REPO
from null_island import fleet, gtfs, profiles, schedule, world

SPEC = REPO / "specs" / "behaviors" / "non-revenue.md"


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def sched(w):
    return schedule.build(w)


@pytest.fixture(scope="module")
def f(w, sched):
    return fleet.build(w, sched)


def spec_section(heading):
    text = SPEC.read_text(encoding="utf-8")
    start = text.index(heading)
    return text[start:text.index("\n#", start + len(heading))]


def table_rows(text, first_cell):
    return [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines()
            if line.startswith(f"| {first_cell}")]


# -- the records and the sizes


def test_every_depot_has_a_record(w):
    sites = sorted(f["id"] for f in w.map if f["id"].startswith("depot/"))
    assert sorted(f"depot/{r['id']}" for r in w.records("depots")) == sites
    assert w.sheets["depots"].root == "world/transit/depots"


def test_every_line_and_route_has_one_depot(w, f):
    ids = [f"line/{r['id']}" for r in w.records("lines")] + [f"route/{r['id']}" for r in w.records("routes")]
    assert sorted(f.by_route) == sorted(ids)
    assert sum(len(d.serves) for d in f.depots) == len(ids)


def test_size_is_peak_plus_a_fifth_rounded_up():
    assert [fleet.size(p) for p in (0, 1, 2, 5, 8, 20, 59, 60)] == [0, 2, 3, 6, 10, 24, 71, 72]


def test_fleet_sizes_match_the_spec_table(f):
    """Every figure of the spec's table follows from the blocks: nothing is written by hand."""
    rows = {}
    for name in ("Waypoint Garage", "Epsilon Outstation", "Bearing Yard", "Antipode Yard"):
        (row,) = table_rows(spec_section("### The fleet"), name)
        rows[name] = row
    assert len(rows) == len(f.depots) == 4
    for d in f.depots:
        _, _, peak, size, units, capacity = rows[d.name]
        assert int(peak.split(":")[0]) == d.peak
        assert int(size) == d.size == fleet.size(d.peak)
        assert units == f"`{d.units[0]}` to `{d.units[-1]}`"
        assert int(capacity) == d.capacity >= d.size
    got = {d.slug: (d.peak, d.size, d.units[0], d.units[-1]) for d in f.depots}
    assert got == {"waypoint-garage": (59, 71, "bus/1001", "bus/1071"),
                   "epsilon-outstation": (2, 3, "bus/8001", "bus/8003"),
                   "bearing-yard": (8, 10, "rail/201", "rail/210"),
                   "antipode-yard": (20, 24, "subway/301", "subway/324")}


def test_peak_per_route_matches_the_spec(f, sched):
    """Waypoint Garage's peak row names each route's weekday blocks."""
    (row,) = table_rows(spec_section("### The fleet"), "Waypoint Garage")
    named = {f"route/bus-{n}": int(c) for n, c in re.findall(r"route (\d+) (\d+)", row[2])}
    counts = {}
    for t in sched.trips:
        if t.service_id == "weekday" and t.route_id in named:
            counts.setdefault(t.route_id, set()).add(t.block_id)
    assert {k: len(v) for k, v in counts.items()} == named
    assert sum(named.values()) == f.depot("waypoint-garage").peak


def test_weekend_counts_match_the_spec(f):
    text = spec_section("### The fleet")
    m = re.search(r"At weekends Waypoint Garage has (\d+) blocks, Epsilon Outstation (\d+), Bearing Yard (\d+) and "
                  r"Antipode Yard (\d+)", text)
    assert m
    got = [len(f.depot(s).blocks["weekend"]) for s in ("waypoint-garage", "epsilon-outstation", "bearing-yard",
                                                        "antipode-yard")]
    assert got == [int(x) for x in m.groups()]


def test_records_give_report_and_sign_off(w):
    assert {(r["report_s"], r["sign_off_s"]) for r in w.records("depots")} == {(900, 600)}


def test_three_hours_between_days(f, w):
    """The spec says every depot has more than three hours between its last sign-off and its next first report."""
    pull_out = {r["id"]: r["pull_out_s"] for r in w.records("modes")}
    for d in f.depots:
        last = max(b.last_arrival for bs in d.blocks.values() for b in bs) + d.sign_off_s
        first = 86400 + min(b.first_departure for bs in d.blocks.values() for b in bs) - pull_out[d.mode] - d.report_s
        assert first - last > 3 * 3600, d.id


# -- the key and its test vectors


def spec_vectors():
    return [(dep.strip("`"), date.strip("`"), unit.strip("`"), sha.strip("`"))
            for dep, date, unit, sha in table_rows(spec_section("#### Test vectors"), "`depot/")]


def test_key_bytes_of_the_first_vector():
    text = spec_section("#### Test vectors")
    block = re.search(r"\n\n((?:    [0-9a-f ]+\n)+)", text)[1]
    hexed = "".join(block.split())
    assert fleet.key("depot/epsilon-outstation", "20270301", "bus/8001").hex() == hexed
    assert len(bytes.fromhex(hexed)) == 80


def test_digests_match_the_spec():
    vectors = spec_vectors()
    assert len(vectors) == 6
    for dep, date, unit, sha in vectors:
        assert fleet.digest(dep, date, unit).hex() == sha


def test_key_by_hand():
    """The key is the draw encoding with its own domain: each field a type tag, a 4-byte length and UTF-8 bytes."""
    def s(x):
        b = x.encode()
        return b"s" + len(b).to_bytes(4, "big") + b
    want = s("null-island/fleet/v1") + s("depot/bearing-yard") + s("20270301") + s("rail/201")
    assert fleet.key("depot/bearing-yard", "20270301", "rail/201") == want
    assert fleet.key("depot/bearing-yard", datetime.date(2027, 3, 1), "rail/201") == want
    with pytest.raises(TypeError):
        fleet.key("depot/bearing-yard", "20270301", 201)


def test_assignments_in_the_spec(f):
    assert f.depot("epsilon-outstation").assign("20270301", "weekday") == {
        "route/bus-8/weekday/1": "bus/8002", "route/bus-8/weekday/2": "bus/8003"}
    assert f.spares("20270301")["depot/epsilon-outstation"] == ["bus/8001"]
    assert f.depot("epsilon-outstation").assign("20270306", "weekend") == {
        "route/bus-8/weekend/1": "bus/8003", "route/bus-8/weekend/2": "bus/8002"}
    assert f.spares("20270306")["depot/epsilon-outstation"] == ["bus/8001"]


def test_assignment_follows_the_rule(f):
    """Blocks in order of first departure and then block id by bytes take units in order of their digest."""
    date = "20270302"
    got = f.assign(date)
    for d in f.depots:
        blocks = d.blocks["weekday"]
        assert blocks == sorted(blocks, key=lambda b: (b.first_departure, b.block_id.encode()))
        units = sorted(d.units, key=lambda u: hashlib.sha256(fleet.key(d.id, date, u)).digest())
        assert [got[b.block_id] for b in blocks] == units[:len(blocks)]
        assert f.spares(date)[d.id] == units[len(blocks):]


# -- no unit on two blocks


def test_every_block_has_a_unit_and_no_unit_two(f, sched):
    for date, service in (("20270301", "weekday"), ("20270306", "weekend"), ("20270307", "weekend")):
        got = f.assign(date)
        blocks = {t.block_id for t in sched.trips if t.service_id == service}
        assert set(got) == blocks
        assert len(set(got.values())) == len(got)
        for unit in got.values():
            d = next(d for d in f.depots if unit in d.units)
            assert f.by_route[next(t.route_id for t in sched.trips if got.get(t.block_id) == unit)] is d


def test_too_few_units_is_refused_never_invented(w, sched):
    """A depot whose blocks on a date outnumber its units is an error: no block goes without a unit and no unit
    is made up (specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds). With two services on one
    date, the depot's blocks of both share one order, so no unit works two blocks."""
    f = fleet.build(w, sched)
    d = f.depot("epsilon-outstation")
    weekday = next(r for r in f.services if r["id"] == "weekday")
    f.services.append(dict(weekday, id="extra"))
    d.blocks["extra"] = [fleet.Block("route/bus-8/extra/1", "route/bus-8", "extra", 6 * 3600, 7 * 3600)]
    got = f.assign("20270301")
    assert {b: u for b, u in got.items() if u.startswith("bus/8")} == {
        "route/bus-8/weekday/1": "bus/8002", "route/bus-8/extra/1": "bus/8003", "route/bus-8/weekday/2": "bus/8001"}
    d.blocks["extra"].append(fleet.Block("route/bus-8/extra/2", "route/bus-8", "extra", 8 * 3600, 9 * 3600))
    with pytest.raises(fleet.TooFewUnits, match="depot/epsilon-outstation has 4 blocks on 20270301 and 3 units"):
        f.assign("20270301")


def test_a_label_is_the_fleet_number():
    assert fleet.label("bus/1042") == "1042" and fleet.label("subway/301") == "301"


def test_units_differ_by_day(f):
    """The hash spreads the work: the same block does not take the same unit every day."""
    days = [f"202703{d:02d}" for d in range(1, 6)]
    assert len({f.assign(d)["route/bus-5/weekday/1"] for d in days}) > 1


# -- determinism


def test_any_date_computes_alone(w, sched):
    dates = ["20270301", "20270306", "20261214", "20991231"]
    alone = {d: fleet.build(w, sched).assign(d) for d in dates}
    shared = fleet.build(w, sched)
    for d in reversed(dates):
        assert shared.assign(d) == alone[d]
    for d in dates:
        assert shared.assign(d) == alone[d]


def test_twice_the_same(w):
    a = fleet.build(w, schedule.build(w)).assign("20270301")
    b = fleet.build(world.load(REPO), schedule.build(world.load(REPO))).assign("20270301")
    assert a == b


def test_same_for_every_profile_and_seed(w, sched, f):
    """The fleet is world, not a factor: nothing it reads comes from a profile or a seed. The schedule is the same
    under every profile, and the assignment takes nothing but the date."""
    assert list(inspect.signature(fleet.Fleet.assign).parameters) == ["self", "service_date"]
    assert list(inspect.signature(fleet.build).parameters) == ["w", "sched"]
    assert not hasattr(fleet, "profiles") and not hasattr(fleet, "kr")
    want = f.assign("20270301")
    for name in profiles.NAMED:
        assert fleet.build(w, sched).assign("20270301") == want, name


# -- feeds


def test_no_feed_byte_changes_but_feed_version(tmp_path, w):
    """The depots sheet feeds nothing: without it every GTFS file is the same but feed_info.txt's feed_version."""
    root = tmp_path / "repo"
    shutil.copytree(REPO / "world", root / "world")
    shutil.copytree(REPO / ".gitsheets", root / ".gitsheets")
    shutil.rmtree(root / "world" / "transit" / "depots")
    (root / ".gitsheets" / "depots.toml").unlink()
    with_depots = zipfile.ZipFile(io.BytesIO(gtfs.build(w)))
    without = zipfile.ZipFile(io.BytesIO(gtfs.build(world.load(root))))
    assert with_depots.namelist() == without.namelist()
    for name in with_depots.namelist():
        a, b = with_depots.read(name), without.read(name)
        if name == "feed_info.txt":
            va, vb = gtfs.feed_version(REPO), gtfs.feed_version(root)
            assert va != vb and a.replace(va.encode(), vb.encode()) == b
        else:
            assert a == b, name
